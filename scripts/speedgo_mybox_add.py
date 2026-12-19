#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도매매 상품을 스피드고 마이박스에 «담기» (HTTP, 브라우저 없이).

무엇을 하나
- 스피드고 화면의 「마이박스 담기」 버튼과 **같은 요청**을 보낸다.
  POST {speedgo}/ajax/myBoxSave.php
       kwd=<해시태그(없으면 빈 값)>&itemNos[]=<상품번호>…&type=itDown&fno=0&townNo=0
- 응답은 `{"msgs":"N"}` 로 오는데, 이 값은 «정상·이미 담김·로그아웃» 모두 요청 개수와 같다.
  그래서 성공 판정은 응답이 아니라 **마이박스 목록(`mb_saveList.php?itemNos=…`)의 총계**로 한다
  (`speedgo_mybox_delete.py` 의 `Speedgo.present()` 재사용).

지키는 선
- 기본이 `--dry-run`(미리보기) — 실제 담기는 `--confirm` 이 필요하다.
- 이 스크립트에는 «전송»·«결제»·«삭제» 요청이 없다. mode 는 쓰지 않고 myBoxSave 한 주소만 부른다.
- 이미 마이박스에 있는 상품은 담지 않고 건너뛴다(중복 담기 요청을 보내지 않는다).
- 한 요청 1,000건 상한(화면 확장과 같은 값 — 2,000건을 넘기면 서버가 나머지를 조용히 버린다).

쓰는 법
    # 1) 지금 마이박스에 있는지 + 담으면 무엇이 담길지만 확인
    python3 scripts/speedgo_mybox_add.py --item-no 12345678,12345679 --dry-run

    # 2) 실제로 담기 (+ 담은 뒤 목록으로 확인)
    python3 scripts/speedgo_mybox_add.py --item-no 12345678,12345679 --confirm

종료코드
    0  전부 성공(미리보기 포함)        2  사용법·입력 오류
    3  연결·응답 실패                  4  로그인 필요/실패
    5  일부만 담김                    6  담기 요청은 갔지만 목록에 없음
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import synced  # noqa: E402
from speedgo_mybox_delete import (  # noqa: E402
    DEFAULT_JS_LOGIN,
    DEFAULT_LOGIN,
    DEFAULT_SESSION_CACHE,
    DEFAULT_SPEEDGO,
    EXIT_AUTH,
    EXIT_MISSING,
    EXIT_NETWORK,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_USAGE,
    Speedgo,
    SpeedgoError,
    parse_total,
)

MYBOX_SAVE_PATH = "/ajax/myBoxSave.php"
SAVE_CHUNK = 1000
UA_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


@dataclass
class AddResult:
    dry_run: bool = True
    total_before: int | None = None
    total_after: int | None = None
    already: list[str] = field(default_factory=list)
    requested: list[str] = field(default_factory=list)
    saved: list[str] = field(default_factory=list)
    not_saved: list[str] = field(default_factory=list)
    responses: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"ok": not self.not_saved, "dry_run": self.dry_run,
                "total_before": self.total_before, "total_after": self.total_after,
                "already": self.already, "requested": self.requested,
                "saved": self.saved, "not_saved": self.not_saved,
                "responses": self.responses}


def save_items(speedgo: Speedgo, item_nos: Sequence[str], keyword: str = "") -> str:
    """화면 「마이박스 담기」와 같은 요청. 응답 본문을 돌려준다(성공 판정에는 쓰지 않는다)."""
    data: list[tuple[str, str]] = [("kwd", keyword)]
    data += [("itemNos[]", no) for no in item_nos]
    data += [("type", "itDown"), ("fno", "0"), ("townNo", "0")]
    r = speedgo._post(speedgo.speedgo + MYBOX_SAVE_PATH, data=data,
                      headers={**UA_HEADERS, "Referer": speedgo.speedgo + "/mybox/mb_saveList.php"})
    if r.status_code >= 400:
        raise SpeedgoError(EXIT_NETWORK, f"마이박스 담기 응답 {r.status_code}")
    r.encoding = "utf-8"
    if "로그인후 이용하세요" in r.text:
        raise SpeedgoError(EXIT_AUTH, "담기 요청이 로그아웃 상태로 응답했습니다 — 담기지 않았습니다.")
    return r.text.strip()[:200]


def run(speedgo: Speedgo, item_nos: list[str], *, confirm: bool, keyword: str) -> AddResult:
    res = AddResult(dry_run=not confirm)
    speedgo.ensure_login()
    found = speedgo.present(item_nos)
    res.already = list(found.present)
    todo = list(found.missing)
    res.requested = todo
    res.total_before = speedgo.total()
    print(f"· 마이박스 현재 총계 {res.total_before}건", file=sys.stderr)
    if res.already:
        print(f"· 이미 마이박스에 있음 {len(res.already)}건: {', '.join(res.already)}", file=sys.stderr)
    if not todo:
        print("· 담을 것이 없습니다(모두 이미 마이박스에 있음).", file=sys.stderr)
        res.total_after = res.total_before
        return res
    print(f"· 담을 상품 {len(todo)}건: {', '.join(todo)}", file=sys.stderr)
    if not confirm:
        print(f"· [미리보기] 위 {len(todo)}건을 마이박스에 담습니다 — 실제 담기는 --confirm", file=sys.stderr)
        return res

    for i in range(0, len(todo), SAVE_CHUNK):
        chunk = todo[i:i + SAVE_CHUNK]
        body = save_items(speedgo, chunk, keyword)
        res.responses.append(body)
        print(f"· 담기 요청 {i // SAVE_CHUNK + 1}묶음({len(chunk)}건) 응답: {body}", file=sys.stderr)

    after = speedgo.present(todo)
    res.saved = list(after.present)
    res.not_saved = list(after.missing)
    res.total_after = speedgo.total()
    print(f"· 마이박스 총계 {res.total_before} → {res.total_after}건", file=sys.stderr)
    for no in res.saved:
        print(f"✔ {no} 담김 확인", file=sys.stderr)
    for no in res.not_saved:
        print(f"✘ {no} 는 담긴 뒤에도 목록에 없습니다", file=sys.stderr)
    return res


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="도매매 상품 → 스피드고 마이박스 담기(HTTP). 기본은 미리보기.",
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="실제 담기는 --confirm 이 필요합니다.")
    p.add_argument("--item-no", required=True, help="상품번호 콤마 구분")
    p.add_argument("--keyword", default="", help="마이박스 해시태그(선택, 예: 3번칸)")
    p.add_argument("--confirm", action="store_true", help="실제로 담는다")
    p.add_argument("--dry-run", action="store_true", help="미리보기(기본)")
    p.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    p.add_argument("--login-base", default=DEFAULT_LOGIN)
    p.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
    p.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    p.add_argument("--no-session-cache", action="store_true")
    p.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    if args.dry_run and args.confirm:
        print("--dry-run 과 --confirm 은 함께 쓸 수 없습니다.", file=sys.stderr)
        return EXIT_USAGE
    nos: list[str] = []
    for raw in args.item_no.split(","):
        raw = raw.strip()
        if not raw:
            continue
        if not raw.isdigit():
            print(f"상품번호가 숫자가 아닙니다: {raw}", file=sys.stderr)
            return EXIT_USAGE
        if raw not in nos:
            nos.append(raw)
    if not nos:
        print("--item-no 에 상품번호가 없습니다.", file=sys.stderr)
        return EXIT_USAGE
    if len(nos) > SAVE_CHUNK:
        print(f"한 번에 {SAVE_CHUNK}건까지만 담습니다(요청 {len(nos)}건) — 나눠서 실행하세요.", file=sys.stderr)
        return EXIT_USAGE

    speedgo = Speedgo(speedgo_base=args.speedgo_base, login_base=args.login_base,
                      session_cache=None if args.no_session_cache else args.session_cache,
                      js_login_url=args.js_login_url)
    try:
        res = run(speedgo, nos, confirm=args.confirm and not args.dry_run, keyword=args.keyword)
    except SpeedgoError as exc:
        print(exc.message, file=sys.stderr)
        if args.json:
            print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code

    if args.json:
        print(json.dumps(res.as_dict(), ensure_ascii=False))
    else:
        print(f"이미 있음 {len(res.already)} · 담음 {len(res.saved)} · 못 담음 {len(res.not_saved)}"
              + (" (미리보기)" if res.dry_run else ""))
    if res.not_saved:
        return EXIT_MISSING if not res.saved else EXIT_PARTIAL
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(synced(main, speedgo="add"))
