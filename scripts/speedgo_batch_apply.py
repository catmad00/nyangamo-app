#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""가공 결과 여러 건 → 검사 → 스피드고 상품 수정 저장(한 번 로그인, 건별 결과). 검사 규칙·순서는 docs/script-rules.md.

기본은 미리보기 — `--apply` 일 때만 담고 저장한다.

입력 items.json = [{item_no, supplier_id?, biz_id?, name:{4필드}, tags:[10],
                    pool:<parse 출력 경로 또는 객체 · 네이버 검색이 막혔으면 {supplier:{title, keywords}}>, category?:{code,name}|{path,ids},
                    banner_color?, gift_item_no?·gift_title?·gift_price?·gift_thumb?·gift_why?·gift_opt_code?·gift_opt_name?·gift_opt_count?}]   # 가공 기록에 그대로 싣는다
출력: 끝에 건마다 JSON 한 줄 {item_no, ok, stage, reason, changed, saved, verified, ss_cate, logged, unchecked?(검색 확인 못 함)}, 그다음 {summary:{…}}
  stage: input|name|tags|ban|category|mybox(담기 실패·저장 뒤 목록에 없음)|edit|verify|log
종료코드: 0 전부 성공 · 2 사용법 · 3 연결 실패 · 4 로그인 실패(전체 중단) · 5 일부 건 실패
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from naver_shop_parse import check_tags  # noqa: E402
from nyangamo_api_client import NyangamoClient, NyangamoError  # noqa: E402
from install_config import app_id  # noqa: E402
from live_signal import Live  # noqa: E402
from nyangamo_set import app_call, synced, warn_outside  # noqa: E402
from speedgo_mybox_add import run as add_run  # noqa: E402
from speedgo_mybox_delete import run_cmd, unwrap_mini_app  # noqa: E402
from speedgo_mybox_edit import (  # noqa: E402
    ADD_FAILED, NOT_IN_BOX,
    DEFAULT_DOMEME, DEFAULT_JS_LOGIN, DEFAULT_SESSION_CACHE, DEFAULT_SPEEDGO,
    EXIT_AUTH, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, MAX_KEYWORDS, SS_SWITCH,
    Editor, Edits, SpeedgoError, our_upload, recall_before, run as edit_run, ss_category_from_parse,
)

NAME_FIELDS = ("anchor_narrow", "anchor_broad", "best_category_query", "final_product_name")
MIN_WORDS, MAX_WORDS = 10, 14
NAME_BYTES_DEF = 60                    # app.py SETTINGS_DEFAULTS name_out_bytes
ALLOW_FIELDS = ({"itemName", "keywordVal", "ogkeywordVal", "ssCateVal", "ssCateName", SS_SWITCH}
                | {f"keyword_input_{i}" for i in range(MAX_KEYWORDS)})
SS_CATE_RE = re.compile(r"^\d{6,10}$")     # app.py SS_CATE_RE 와 같다
LOG_EXTRA = ("banner_color", "gift_item_no", "gift_title", "gift_price", "gift_thumb", "gift_why",
             "gift_opt_code", "gift_opt_name", "gift_opt_count")
LIST_PAGE, LIST_MAX_PAGES = 50, 4          # 가공 기록은 사람당 최대 200건(app.py CURATION_KEEP_MAX)


class ItemFail(Exception):
    def __init__(self, stage: str, reason: str):
        super().__init__(reason)
        self.stage, self.reason = stage, reason


def euc_bytes(text: str) -> int:
    """app.py `_euc_bytes` 와 같은 셈 — 한쪽을 고치면 둘 다."""
    try:
        return len(text.encode("euc-kr"))
    except UnicodeEncodeError:
        return len(text.encode("utf-8"))


def validate_name(name, max_bytes: int = NAME_BYTES_DEF) -> list[str]:
    """상품명 생성 결과 검사. 문제 목록(비면 통과)."""
    if not isinstance(name, dict):
        return ["name 이 객체가 아닙니다"]
    errors = [f"{k} 없음" for k in NAME_FIELDS if not isinstance(name.get(k), str) or not name[k].strip()]
    if errors:
        return errors
    if name["anchor_narrow"].strip() == name["anchor_broad"].strip():
        errors.append("anchor_narrow 와 anchor_broad 가 같습니다")
    final = name["final_product_name"].strip()
    words = len(final.split())
    if not MIN_WORDS <= words <= MAX_WORDS:
        errors.append(f"어절 {words}개(허용 {MIN_WORDS}~{MAX_WORDS})")
    if euc_bytes(final) > max_bytes:
        errors.append(f"{euc_bytes(final)}byte(상한 {max_bytes} — 한글은 한 글자가 2, 띄어쓰기도 1. {euc_bytes(final) - max_bytes}byte 를 줄인다)")
    return errors


def reword(name, ask) -> tuple:
    """회원이 기억시킨 제한 단어를 이름에 댄다 → (이름 4필드, 고칠 것). ask(이름) = 앱의 답 {name, left} — 앱에 묻지 못하면 그대로 둔다."""
    final = name.get("final_product_name") if isinstance(name, dict) else None
    got = ask(final) if ask and isinstance(final, str) and final.strip() else None
    if not got:
        return name, []
    return dict(name, final_product_name=got["name"]), ["마켓이 막는 말 «%s»가 «%s»에 들어 있습니다 — 다른 말로 바꾸세요" % (x["word"], x["old"]) for x in got.get("left") or []]


def ask_words(call):
    """제한 단어를 앱에 묻는 함수 — call(method, path, body) 는 앱 호출."""
    def ask(final):
        got = call("POST", "api/words/check", {"names": [final]})
        return got["names"][0] if got.get("ok") and got.get("names") else None
    return ask


def _load_pool(pool) -> dict:
    if isinstance(pool, str):
        try:
            with open(pool, encoding="utf-8-sig") as fh:
                pool = json.load(fh)
        except (OSError, ValueError) as exc:
            raise ItemFail("tags", f"풀 파일을 읽지 못함: {exc}") from None
    if not isinstance(pool, dict):
        raise ItemFail("tags", "pool 이 없습니다(parse 출력 경로 또는 객체)")
    return pool


def check_item_tags(pool: dict, tags, final_name: str) -> list[str]:
    if not isinstance(tags, list):
        raise ItemFail("tags", "tags 는 배열이어야 합니다")
    res = check_tags(pool, tags)
    problems = []
    if res["rejected"]:
        problems.append("풀 밖: " + ", ".join(res["rejected"]))
    if res["duplicates"]:
        problems.append("중복: " + ", ".join(res["duplicates"]))
    words = set(final_name.split())
    same = [t for t in res["allowed"] if t in words]
    if same:
        problems.append("상품명 어절과 같은 태그: " + ", ".join(same))
    if len(res["allowed"]) != MAX_KEYWORDS and not problems:
        problems.append(f"태그 {len(res['allowed'])}개(정확히 {MAX_KEYWORDS}개)")
    if problems:
        usable = [t["tag"] for t in pool.get("tags") or [] if isinstance(t, dict) and t.get("tag")
                  and t["tag"] not in words]
        if len(usable) < MAX_KEYWORDS:
            problems.append(f"pool_short — 쓸 수 있는 풀 태그 {len(usable)}개, --merge 로 넓혀라")
        else:                                              # 다시 고를 때 풀을 또 읽지 않게
            left = [t for t in usable if t not in res["allowed"]][:12]
            problems.append(f"맞는 것 {len([t for t in res['allowed'] if t not in words])}개 · 바꿔 넣을 수 있는 것: " + ", ".join(left))
        raise ItemFail("tags", " / ".join(problems))
    return res["allowed"]


def supplier_tags(supplier: dict, tags, final_name: str) -> list[str]:
    """네이버 검색이 막힌 상품 — 공급사가 준 키워드와 원본 상품명의 낱말(한 개나 두 개를 붙인 것)만 태그로 받는다. 억지로 10개를 채우지 않는다."""
    flat = lambda t: re.sub(r"\s+", "", str(t))
    words, given = str(supplier.get("title") or "").split(), supplier.get("keywords") or []
    if not words or not isinstance(given, list) or not isinstance(tags, list):
        raise ItemFail("tags", "supplier 는 {title: 공급사 원본 상품명, keywords: [공급사 키워드]}, tags 는 배열입니다")
    known = {flat(t) for t in given} | set(words) | {a + b for a in words for b in words if a != b}
    used = set(final_name.split())
    bad = [t for t in tags if not isinstance(t, str) or flat(t) not in known or t in used]
    if bad or not 1 <= len(tags) <= MAX_KEYWORDS or len({flat(t) for t in tags}) != len(tags):
        raise ItemFail("tags", "공급사 자료에 없거나 상품명 어절과 같은 태그: " + ", ".join(map(str, bad)) if bad else f"태그는 겹치지 않게 1~{MAX_KEYWORDS}개")
    return list(tags)


def ban_check(client, texts: list[str], biz_id: str | None):
    try:
        data = client.ban_check(texts, biz_id=biz_id or None)
    except (NyangamoError, ValueError) as exc:
        raise ItemFail("ban", f"금칙어 검사 실패: {exc}") from None
    if not data.get("ok"):
        hits = [f"{texts[r['text_index']] if isinstance(r.get('text_index'), int) and r['text_index'] < len(texts) else '?'}"
                f"({', '.join(str(h.get('word') if isinstance(h, dict) else h) for h in r.get('hits') or [])})" for r in data.get("results") or [] if not r.get("ok", True)]
        raise ItemFail("ban", "금칙어: " + "; ".join(hits)[:300] + " — 괄호 안 낱말은 다른 말 속에 들어 있어도 거절된다(필라 → 필라테스). 그 말을 빼고 이 상품에 맞는 다른 검색어로 바꾼다(띄어 쓰거나 글자를 바꾸지 않는다)")


def pick_category(item: dict, pool: dict) -> tuple[str, str]:
    cat = item.get("category")
    try:
        if isinstance(cat, dict) and cat.get("code"):
            code, label = str(cat["code"]).strip(), str(cat.get("name") or "").strip()
            if not SS_CATE_RE.match(code) or not label:
                raise ItemFail("category", "category 는 {code: 숫자 6~10자리, name: \"A>B>C\"} 입니다")
            return code, label
        if isinstance(cat, dict) and cat.get("path"):
            return ss_category_from_parse({"top_category": cat})
        return ss_category_from_parse(pool)
    except SpeedgoError as exc:
        raise ItemFail("category", exc.message) from None


def record_curation(item: dict, final: str, tags: list[str], category, brand: str, cmd_base: str) -> None:
    """냥아모 가공 기록을 저장한 값으로 맞춘다 — `POST api/curation/log`(biz_id+item_no 기준 덮어쓰기).
    상품명·태그 10개·ss_cate_code·brand(폼의 brands 칸, 비면 안 보냄). 실패는 ItemFail('log')."""
    try:
        biz_id = str(item.get("biz_id") or "").strip()
        if not biz_id:       # 기록의 키는 biz_id+item_no — 안 주면 기존 기록에서 찾는다
            for page in range(LIST_MAX_PAGES):
                body = unwrap_mini_app(run_cmd(
                    f"{cmd_base} GET api/curation/list?include_sent=1&limit={LIST_PAGE}&offset={page * LIST_PAGE}"))
                biz_id = next((str(r.get("biz_id") or "") for r in body.get("items") or [] if isinstance(r, dict)
                               and str(r.get("item_no")) == str(item["item_no"])), "")
                if biz_id or not body.get("has_more"):
                    break
        if not biz_id:
            raise ItemFail("log", "냥아모 가공 기록에서 이 상품을 찾지 못함(biz_id 를 넘겨 주세요)")
        payload = {"biz_id": biz_id, "item_no": str(item["item_no"]), "after_title": final,
                   "keywords": tags, **({"ss_cate_code": category[0]} if category else {})}
        if brand:
            payload["brand"] = brand
        for key in LOG_EXTRA:              # AI 가 고른 강조색·사은품 — 준 칸만(안 준 칸은 서버가 그대로 둔다)
            if key in item:
                payload[key] = item[key]
        # 원본명·원본 대표이미지 — 입력에 있으면 그것, 없으면 수정 화면을 처음 읽을 때 남긴 값(서버는 빈 칸만 채운다)
        before = recall_before(item["item_no"])
        for key, alt in (("before_title", "title"), ("before_image", "image"), ("after_image", "after")):
            value = str(item.get(key) or before.get(alt) or "").strip()
            if key == "before_image" and our_upload(value):
                value = str(before.get(alt) or "").strip()
            if value:
                payload[key] = value
        data = shlex.quote(json.dumps(payload, ensure_ascii=False))
        body = unwrap_mini_app(run_cmd(f"{cmd_base} POST api/curation/log --data {data}"))
    except SpeedgoError as exc:
        raise ItemFail("log", exc.message) from None
    if body.get("ok") is False:
        raise ItemFail("log", str(body.get("error") or body.get("code") or "기록 실패"))


def fill_before(cmd_base: str) -> None:
    """원본 사진이 빈 지난 기록을 남겨 둔 주소로 채운다 — 빈칸만. 실패하면 다음 저장 때 다시 한다."""
    def post(body):
        return unwrap_mini_app(run_cmd(f"{cmd_base} POST api/curation/before --data {shlex.quote(json.dumps(body))}"))
    try:
        for no in post({"missing": True}).get("item_nos") or []:
            image = recall_before(no).get("image")
            if image:
                post({"item_no": no, "before_image": image})
    except SpeedgoError as exc:
        print(f"! 지난 기록의 원본 사진을 다 채우지 못했습니다({exc.message})", file=sys.stderr)


def new_row(item: dict) -> dict:
    return {"item_no": str(item.get("item_no") or ""), "supplier_id": item.get("supplier_id"),
            "ok": False, "stage": "", "reason": "", "changed": [], "saved": False, "verified": None,
            "ss_cate": None, "logged": False}


def attempt(row: dict, step, *args):
    """step(row, …) — ItemFail 이면 그 건의 실패로 적고 None."""
    try:
        return step(row, *args)
    except ItemFail as exc:
        row["ok"], row["stage"], row["reason"] = False, exc.stage, exc.reason
        return None


def check(row: dict, item: dict, client, args) -> dict:
    """스피드고를 부르지 않는 검사(상품명·태그·금칙어·카테고리) → 저장할 값."""
    if not row["item_no"].isdigit():
        raise ItemFail("input", "item_no 가 숫자가 아닙니다")
    name, fails, tags, pool, supplier = item.get("name"), [], [], {}, None      # 틀린 것을 한 번에 모두 알린다 — 하나 고치고 또 막히지 않게
    name, left = reword(name, getattr(args, "words", None))
    problems = validate_name(name, args.name_bytes)
    if getattr(args, "reworded", False):                 # 회원이 고른 대로 고친 이름 — 낱말이 줄었다고 막지 않는다
        problems = [p for p in problems if not p.startswith("어절 ")]
    problems += left
    if problems:
        fails.append(ItemFail("name", " / ".join(problems)))
    final = str((name if isinstance(name, dict) else {}).get("final_product_name") or "").strip()
    beside = "" if getattr(args, "reworded", False) else final      # 바꾼 말이 태그와 겹친다고 막지 않는다
    try:
        pool = _load_pool(item.get("pool"))
        supplier = pool.get("supplier")
        tags = supplier_tags(supplier, item.get("tags"), beside) if isinstance(supplier, dict) else check_item_tags(pool, item.get("tags"), beside)
    except ItemFail as exc:
        fails.append(exc)
    given = item.get("tags") if isinstance(item.get("tags"), list) else []
    seen = [t for t in [final] + (tags or [t for t in given if isinstance(t, str)]) if t]
    if seen:
        try:
            ban_check(client, seen, item.get("biz_id"))
        except ItemFail as exc:
            if not fails or exc.reason.startswith("금칙어: "):
                fails.append(exc)
    if fails:
        raise ItemFail(fails[0].stage, "\n  ".join(([fails[0].reason] if len(fails) == 1 else [f"{e.stage}: {e.reason}" for e in fails])))
    if isinstance(supplier, dict) and not item.get("category"):      # 카테고리는 스피드고에 이미 들어 있는 공급사 것을 그대로 둔다
        row["unchecked"] = True
        return {"final": final, "tags": tags, "category": None}
    code, label = pick_category(item, pool)
    row["ss_cate"] = {"code": code, "name": label}
    return {"final": final, "tags": tags, "category": (code, label)}


def need_category(before: dict) -> None:
    """검색으로 정하지 못한 카테고리 — 스피드고에도 비어 있으면 마켓에 보낼 수 없다."""
    if not str(before.get("ssCateVal") or "").strip():
        raise ItemFail("category", "네이버 검색이 막혔고 스피드고에도 스마트스토어 카테고리가 비어 있음")


def save(row: dict, job: dict, editor: Editor, args) -> None:
    try:
        res = edit_run(editor, row["item_no"],
                       Edits(name=job["final"], keywords=job["tags"], ss_category=job["category"]),
                       confirm=args.apply, upload_only_file=None, extra_file=None, allow=ALLOW_FIELDS)
    except SpeedgoError as exc:
        if exc.code == EXIT_AUTH:
            raise
        raise ItemFail("edit", exc.message) from None
    row.update(changed=[c["field"] for c in res.changed], saved=res.saved, verified=res.verified)
    if res.mismatches:
        raise ItemFail("verify", "저장 뒤 반영 안 됨: " + ", ".join(m["field"] for m in res.mismatches))
    if not job["category"]:
        need_category(res.before)
    job["brand"] = res.before.get("brands", "").strip()
    row["ok"] = True


def confirm_saved(rows: list[dict], editor: Editor) -> None:
    """저장까지 된 건을 마이박스 목록으로 한 번에 확인 — 없거나 확인하지 못하면 실패로 바꾼다."""
    saved = [r for r in rows if r["ok"]]
    try:
        editor.ensure_login()
        found, reason = editor.present(list(dict.fromkeys(r["item_no"] for r in saved))).present, NOT_IN_BOX
    except SpeedgoError as exc:
        found, reason = [], f"other 마이박스 목록 확인 실패: {exc.message}"
    for row in saved:
        if row["item_no"] not in found:
            row.update(ok=False, stage="mybox", reason=reason)


def log_saved(row: dict, item: dict, job: dict, args) -> None:
    record_curation(item, job["final"], job["tags"], job["category"], job["brand"], args.log_cmd_base)
    row["logged"] = True


def tell_live(live, item: dict, row: dict) -> None:
    """작업 화면 — 목록 확인까지 끝난 뒤 건마다 상품 카드(기록이 그 일을 못 했을 때만 직접)."""
    if not row["ok"]:
        live.item("name", row["item_no"], state="fail")
    elif not row["logged"]:                # 기록(curation/log)이 오면 서버가 스스로 상품명 끝남으로 본다
        live.item("image", row["item_no"], after_title=str((item.get("name") or {}).get("final_product_name") or "").strip())


def main(argv=None, client=None, live=None, words=None) -> int:
    ap = argparse.ArgumentParser(description="가공 결과 여러 건 검사 → 스피드고 수정 저장(기본 미리보기)")
    ap.add_argument("--input", required=True, help="items JSON 파일, - 는 stdin")
    ap.add_argument("--apply", action="store_true", help="실제로 저장한다(없으면 미리보기)")
    ap.add_argument("--delay", nargs=2, type=float, default=[0.8, 2.5], metavar=("MIN", "MAX"))
    ap.add_argument("--name-bytes", type=int, default=NAME_BYTES_DEF, help="상품명 byte 상한(설정 name_out_bytes)")
    ap.add_argument("--no-log", action="store_true", help="냥아모 가공 기록 갱신을 건너뛴다")
    ap.add_argument("--log-cmd-base", help="기본 mini-app call <이 설치본의 미니앱 ID>")
    ap.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    ap.add_argument("--login-base", default=DEFAULT_DOMEME)
    ap.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
    ap.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    ap.add_argument("--no-session-cache", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_USAGE if e.code else EXIT_OK
    lo, hi = args.delay
    if lo < 0 or hi < lo:
        print("--delay MIN MAX 는 0 ≤ MIN ≤ MAX 입니다.", file=sys.stderr)
        return EXIT_USAGE
    try:
        if args.input == "-":
            raw = sys.stdin.read()
        else:
            with open(args.input, encoding="utf-8-sig") as fh:
                raw = fh.read()
        items = json.loads(raw)
    except (OSError, ValueError) as exc:
        print(f"items 를 읽지 못했습니다: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        print("items 는 객체 배열이어야 합니다.", file=sys.stderr)
        return EXIT_USAGE

    if args.apply:
        args.log_cmd_base = args.log_cmd_base or f"mini-app call {app_id()}"
        warn_outside(str(i.get("item_no") or "") for i in items)
    editor = Editor(speedgo_base=args.speedgo_base, login_base=args.login_base,
                    session_cache=None if args.no_session_cache else args.session_cache,
                    js_login_url=args.js_login_url)
    client, args.words = client or NyangamoClient(), words or ask_words(app_call)
    live = live or (Live() if args.apply else None)       # 미리보기는 화면에 신호를 보내지 않는다
    rows = [new_row(item) for item in items]
    jobs = [attempt(row, check, item, client, args) for row, item in zip(rows, items)]
    todo = list(dict.fromkeys(row["item_no"] for row, job in zip(rows, jobs) if job))
    missing, error = [], None
    try:
        if todo:
            box = add_run(editor, todo, confirm=args.apply, keyword="")      # 로그인 확인 1회 + 없는 것만 한 번에 담기
            editor.login_checked = True
            missing = box.requested
            for row, job in zip(rows, jobs):
                if job and row["item_no"] in box.not_saved:
                    row.update(stage="mybox", reason=ADD_FAILED)
        opened = 0
        for idx, (row, job) in enumerate(zip(rows, jobs)):
            if job and not row["stage"]:
                if opened and hi > 0:
                    time.sleep(random.uniform(lo, hi))
                opened += 1
                attempt(row, save, job, editor, args)
            if live:
                live.detail("상품명 저장", idx + 1, len(items))
    except SpeedgoError as exc:      # 로그인·연결 실패 — 남은 건은 하지 않는다(이미 저장한 건은 아래에서 확인한다)
        error = exc
    if args.apply and any(r["ok"] for r in rows):
        confirm_saved(rows, editor)
        for row, item, job in zip(rows, items, jobs):
            if row["ok"] and not args.no_log:
                attempt(row, log_saved, item, job, args)
        if not args.no_log:
            fill_before(args.log_cmd_base)
    done = [(row, item) for row, item in zip(rows, items) if row["ok"] or row["stage"]]
    for row, item in done:
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if live:
            tell_live(live, item, row)
    if error:
        print(error.message, file=sys.stderr)
        print(json.dumps({"summary": {"aborted": True, "code": error.code, "error": error.message,
                                      "done": len(done), "total": len(items)}}, ensure_ascii=False))
        return error.code
    failed = [r["item_no"] for r in rows if not r["ok"]]
    print(json.dumps({"summary": {"total": len(items), "ok": len(rows) - len(failed), "failed": failed,
                                  "added" if args.apply else "to_add": missing,
                                  "dry_run": not args.apply}}, ensure_ascii=False))
    return EXIT_PARTIAL if failed else EXIT_OK


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(synced(main, speedgo="save"))
