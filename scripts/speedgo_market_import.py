#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""처음 세팅 — 마켓별로 할 일을 정하고(--plan), 냥허브에 없는 마켓 API 정보를 이 사람의 스피드고에 등록된 값으로 채운다.

    python3 scripts/speedgo_market_import.py --plan /tmp/sg_status.json          읽기만 — 스피드고 상태 + 냥허브 상태 → 마켓별 할 일
        skip 됨 · issue 마켓에서 값 확인·저장 · hub_only 냥허브에 넣기만 · template 대표 템플릿만 · off 사용자가 끔 · human 사람이 할 일 · later 잠시 뒤
    python3 scripts/speedgo_market_import.py                 확인만 — 무엇을 넣을 수 있는지(보내지 않는다)
    python3 scripts/speedgo_market_import.py --biz <사업자 ID> --consent       사용자가 동의한 뒤에만 — 빠진 마켓만 냥허브로 보낸다
        --biz <사업자 ID>          어느 냥허브 사업자에 넣을지(보낼 때는 꼭 · 확인만 할 때는 사업자가 여럿이면)
        --only coupang,lotteon     사용자가 동의한 마켓만(--plan 에서는 이번에 한 마켓)
        --account coupang=2        그 마켓의 계정이 스피드고에 여럿일 때(몇 번째인지 · 여러 번 적을 수 있다)

- 쿠팡·11번가·롯데ON 만 옮긴다. 스마트스토어·옥션·G마켓은 스피드고에 API 값이 없어 «사람이 할 일»로 알린다.
- 냥허브에 이미 있는 마켓은 덮지 않는다. 사업자·계정이 여럿이면 고르지 않고 멈춘다(종료코드 2).
- 스피드고는 금고에 있는 계정으로만 읽는다 — 저장된 로그인이 다른 계정 것이면 버리고 다시 로그인한다.
- 값은 스피드고 응답 → 메모리 → 냥허브(HTTPS)로만 간다. 출력·파일·명령 인자·오류 문구에 남기지 않는다.
- 로그인 = `DOMEGGOOK_ID`/`DOMEGGOOK_PW`, 냥허브 = `NYANGAMO_AI_TOKEN`(둘 다 금고 주입).

종료코드: 0 정상 · 2 골라야 할 것이 있음·사용법 · 3 연결·응답 실패 · 4 로그인 필요 · 6 일부 마켓을 넣지 못함
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_api_client import API_BASE_DEFAULT, EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_USAGE, NyangamoClient, NyangamoError  # noqa: E402
from speedgo_mybox_delete import SpeedgoError, account_key, login_id  # noqa: E402
from speedgo_setup_status import MARKETS, StatusReader, read_form, text_value  # noqa: E402

EXIT_PARTIAL = 6
# 스피드고 칸 → 냥허브 값 이름
CRED = {"coupang": {"cpVendorId": "vendor_id", "cpAccessKey": "access_key", "cpSecretKey": "secret_key", "cpVendorUserId": "wing_id"},
        "elevenst": {"esApiKey": "api_key", "esUserId": "login_id"},
        "lotteon": {"loAdminAppKey": "api_key", "loTrNo": "vendor_no"}}
OPTIONAL = {"cpVendorUserId"}                 # 비어 있으면 빼고 보낸다
HUB_IP = "203.245.30.175"
BY_HAND = {"smartstore": "smartstore", "gmkt": "esm", "iac": "esm"}          # 스피드고에 API 값이 없는 마켓 → 냥허브 마켓 이름
LATER = ("temporary", "check_error", "not_checked")                          # «미연결»이 아니라 지금 못 본 것
VISIT_ORDER = ("smartstore", "gmkt", "iac", "elevenst", "lotteon", "coupang")  # 쿠팡은 탭만 옮겨도 로그아웃돼 맨 뒤
FAIL_TEXT = {"ip": f"마켓 API 관리 화면에 냥허브 서버 IP {HUB_IP} 를 등록해야 해요", "expired": "API 키가 만료됐어요 — 마켓에서 새로 발급해 주세요",
             "invalid": "마켓이 이 값을 받지 않았어요 — 마켓에서 API 정보를 확인해 주세요",
             "temporary": "마켓이 지금 응답하지 않아요 — 잠시 뒤 다시 실행해 주세요"}
RESULT_TEXT = {"saved": "냥허브에 넣었음(셀러센터 로그인은 냥허브에서 직접 넣어 주세요)", "exists": "냥허브에 이미 있음(그대로 둠)",
               "exists_login_only": "넣지 못함: 로그인만 저장된 연동이 이미 있어요 — 냥허브 주문허브에서 그 연동을 열어 API 키를 넣어 주세요",
               "need_login": "넣지 못함: 이 마켓은 API 키만으로 연결할 수 없어요 — 냥허브에서 셀러센터 로그인으로 연결해 주세요"}


def hub_error(exc: NyangamoError) -> str:
    """냥허브 오류 → 안내 한 줄. 서버 문구는 옮기지 않고 코드만 — 보낸 값이 섞일 수 있다."""
    if exc.http == 429 or exc.http == 503:
        return "냥허브가 잠시 바빠요 — 몇 분 뒤 다시 실행해 주세요"
    return f"냥허브 응답 오류({re.sub(r'[^A-Z0-9_]', '', exc.code)[:40]}) — 잠시 뒤 다시 실행해 주세요"


class Stop(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def biz_rows(client: NyangamoClient) -> dict[str, str]:
    return {str(b["id"]): str(b.get("name") or "이름 없음") for b in client.biz_list().get("businesses") or [] if isinstance(b, dict) and b.get("id")}


def hub_state(client: NyangamoClient, biz: str) -> dict[str, dict]:
    return {r.get("market"): r for r in client.biz_market_status(biz).get("markets") or [] if isinstance(r, dict)}


def pick_biz(rows: dict[str, str], wanted: str | None, consent: bool) -> tuple[str, str]:
    """→ (사업자 ID, 이름). 보낼 때는 --biz 로 정한 것만."""
    if wanted:
        if wanted not in rows:
            raise Stop(EXIT_USAGE, "--biz 의 사업자가 이 계정에 없습니다.")
        return wanted, rows[wanted]
    if not rows:
        raise Stop(EXIT_USAGE, "냥허브에 사업자가 없습니다 — 사업자부터 등록해 주세요.")
    if consent or len(rows) > 1:
        raise Stop(EXIT_USAGE, "어느 사업자에 넣을지 --biz 로 정해 주세요: " + ", ".join(f"{i}({name})" for i, name in rows.items()))
    return next(iter(rows.items()))


def need_account(m: dict, filled: list[int]) -> Stop:
    return Stop(EXIT_USAGE, f"스피드고에 {m['label']} 계정이 {len(filled)}개입니다 — --account {m['key']}=<{'|'.join(map(str, filled))}> 로 정해 주세요.")


def by_hand(state: dict, skip=(), unknown: bool = True) -> str:
    """냥허브에서 직접 연결해야 하는 마켓 한 줄. 연결돼 있으면 말하지 않고, 냥허브가 알려 주지 않은 마켓은 단정하지 않는다."""
    todo, maybe = [], []
    for m in MARKETS:
        row = state.get(BY_HAND.get(m["key"]))
        if m["key"] not in BY_HAND or m["key"] in skip:
            continue
        if row is None:
            maybe.append(m["label"])
        elif row.get("status") != "ok" and (row.get("status") in (None, "", "none") or row.get("need")):
            todo.append(m["label"])
    parts = (["·".join(todo)] if todo else []) + (["·".join(maybe) + "(아직이면)"] if maybe and unknown else [])
    return f"냥허브에서 직접 연결: {' · '.join(parts)} — 스피드고에 API 값이 없어 옮길 수 없어요. 냥허브 사업자 설정에서 연결해 주세요." if parts else ""


def plan_row(key: str, sg: dict, hub: dict | None) -> dict:
    """마켓 하나의 할 일 — {do, put(냥허브에 넣나), template(대표 템플릿), say}. hub 가 None 이면 사업자가 없는 것."""
    status, reason, text = sg.get("status"), sg.get("reason"), str(sg.get("reason_text") or "")
    if status == "off":
        return {"do": "off", "put": False, "template": False, "say": ["꺼 두신 마켓이라 그대로 둠"]}
    if status not in ("connected", "waiting", "needs_human", "not_connected") or reason in LATER:
        return {"do": "later", "put": False, "template": False, "say": ["지금은 확인할 수 없어요 — 잠시 뒤 [세팅 시작]을 다시 눌러 주세요"]}
    human, note, put = [], [], False
    if key in CRED and hub is not None:
        has, need = hub.get("has_key"), hub.get("need") or []
        put = has is False and hub.get("status") in (None, "", "none")
        if has is False and not put:
            human.append(RESULT_TEXT["exists_login_only"].partition(": ")[2])
        elif has is True and "서버 IP 등록" in need:
            human.append("냥허브에 넣어 둔 키가 막혀 있어요 — " + FAIL_TEXT["ip"])
        elif has is True and "API 키 다시 넣기" in need:
            human.append("냥허브에 넣어 둔 키가 맞지 않아요 — 냥허브 주문허브에서 다시 넣어 주세요")
        elif has not in (True, False):
            note.append("냥허브 상태를 몰라 냥허브에는 넣지 않음")
    if status == "needs_human":
        human.append(text)
    if status == "waiting" and key == "coupang":             # 저장 스크립트가 쿠팡 템플릿은 만들지 못한다
        human.append("스피드고 템플릿관리에서 쿠팡 대표 템플릿을 직접 만들어 주세요")
    template = status == "waiting" and key != "coupang"
    do = "issue" if status == "not_connected" else "hub_only" if put else "template" if template else "human" if human else "skip"
    work = ([f"마켓에서 API 정보 확인 → 스피드고 저장({text})"] if do == "issue" else []) + (["냥허브에 넣기"] if put else []) + (["대표 템플릿 만들기"] if template else [])
    return {"do": do, "put": put, "template": template, "say": work + ["사람이 할 일: " + t for t in human] + note}


def load_status(path: str) -> dict:
    """speedgo_setup_status.py 가 낸 JSON → {마켓: 상태} 가 든 원본. 실패한 상태는 그 종료코드로 멈춘다."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        data = None
    if not isinstance(data, dict) or not data.get("ok") or not isinstance(data.get("markets"), list):
        code = data.get("code") if isinstance(data, dict) else None
        raise Stop(code if code in (EXIT_USAGE, EXIT_AUTH) else EXIT_NETWORK, "스피드고 상태를 읽지 못했습니다 — 미연결이 아닙니다. 잠시 뒤 상태부터 다시 읽어 주세요.")
    return data


def run_plan(args, client: NyangamoClient, only: list[str], accounts: dict[str, int]) -> int:
    status = load_status(args.plan)
    sg = {r.get("market"): r for r in status["markets"] if isinstance(r, dict)}
    markets = {m["key"]: m for m in MARKETS}
    names = biz_rows(client)

    def rows_for(state):
        return {key: plan_row(key, sg.get(key) or {}, None if state is None else state.get(key) or {}) for key in VISIT_ORDER}

    if not names:
        biz, name, state = "", "", None
        rows = rows_for(None)
    elif args.biz or len(names) == 1:
        biz, name = pick_biz(names, args.biz, False)
        state = hub_state(client, biz)
        rows = rows_for(state)
    else:                       # 여럿이어도 전부 되어 있으면 물을 것이 없다
        if len(names) > 5:      # shortcut: 분당 조회 한도 — 사업자가 많으면 바로 고르게 한다
            pick_biz(names, None, False)
        for biz, name in names.items():
            state = hub_state(client, biz)
            rows = rows_for(state)
            if any(r["do"] not in ("skip", "off") for r in rows.values()):
                pick_biz(names, None, False)
    key_missing = (status.get("domeme_api_key") or {}).get("filled") is False
    hand = by_hand(state or {}, [k for k, r in rows.items() if r["do"] == "off"], unknown=state is not None)
    if state is not None and not key_missing and not only and all(r["do"] in ("skip", "off") for r in rows.values()):
        off = [markets[k]["label"] for k, r in rows.items() if r["do"] == "off"]
        print("이미 다 되어 있어요" + (f"(꺼 두신 {'·'.join(off)}은(는) 그대로 뒀어요)" if off else ""))
        hand = by_hand(state, [k for k, r in rows.items() if r["do"] == "off"], unknown=False)
        if hand:
            print(hand)
        return EXIT_OK
    for key, row in rows.items():
        done = "새로 됨" if key in only else "이미 되어 있음"
        outside = only and key not in only and row["do"] in ("issue", "hub_only", "template")
        print(f"{markets[key]['label']} [{row['do']}] — " + (" · ".join(row["say"]) or done) + (" · 동의받지 않은 마켓이라 이번에는 하지 않음" if outside else ""))
    if key_missing:
        print("사람이 할 일: 스피드고 마켓계정관리에 도매매 Open API 키를 넣어 주세요")
    if state is None:
        print("사람이 할 일: 냥허브에 사업자가 없어요 — 사업자를 등록한 뒤 [세팅 시작]을 다시 누르면 냥허브까지 넣어요")
    if hand:
        print(hand)
    mine = {k: r for k, r in rows.items() if not only or k in only}
    issue = [k for k, r in mine.items() if r["do"] == "issue"]
    template, put = ([k for k, r in mine.items() if r[work]] for work in ("template", "put"))
    if not (issue or template or put):
        print("지금 자동으로 할 일은 없어요")
        return EXIT_OK
    for key in put:
        slots = sg[key].get("account_slots") or []
        if len(slots) > 1 and key not in accounts:
            raise need_account(markets[key], slots)
    if not login_id():
        raise Stop(EXIT_AUTH, "금고의 도매매 계정(DOMEGGOOK_ID)이 없어 어느 스피드고 계정인지 확인할 수 없습니다.")

    def label(keys):
        return "·".join(markets[k]["label"] for k in keys)
    if not only:
        steps = ([f"{label(issue)}: 마켓에서 API 정보를 확인해(없거나 만료됐을 때만 발급) 스피드고에 저장하고 대표 템플릿 만들기"] if issue else []) \
            + ([f"{label(template)}: 스피드고 대표 템플릿 만들기"] if template else []) \
            + ([f"{label(put)}: API 정보를 냥허브 사업자 «{name}»에 넣기(막히면 그 마켓에 냥허브 IP {HUB_IP} 추가)"] if put else [])
        print(f"물어볼 말: «스피드고 계정 {login_id()[:3]}*** 로 " + " / ".join(steps) + " — 이대로 할까요?»")
    agreed = [k for k in VISIT_ORDER if k in issue + template + put]
    print("동의 범위: " + import_command(biz, agreed, args.account).removesuffix(" --consent"))
    if issue:
        print("마켓 화면: " + ",".join(issue))
    if template:
        print("대표 템플릿: " + ",".join(template))
    if put:
        print("냥허브 넣기: " + import_command(biz, put, args.account))
    return EXIT_OK


def import_command(biz: str, markets: list[str], accounts: list[str]) -> str:
    return (f"--biz {biz} " if biz else "") + f"--only {','.join(markets)}" + "".join(f" --account {a}" for a in accounts) + " --consent"


def read_creds(html: str, markets: list[dict], accounts: dict[str, int]) -> dict[str, dict]:
    """마켓계정관리 페이지 → {마켓: 값들}. 값이 비었거나 모양이 다르면 {} — 계정이 여럿인데 안 정했으면 Stop."""
    form, out = read_form(html), {}
    for m in markets:
        filled = [n for n, slot in enumerate(m["slots"], 1) if text_value(form, slot)]
        if len(filled) > 1 and m["key"] not in accounts:
            raise need_account(m, filled)
        number = accounts.get(m["key"]) or (filled[0] if filled else 1)
        tail = "" if number == 1 else str(number)
        values = {field: text_value(form, field + tail) for field in CRED[m["key"]]}
        values = {field: value for field, value in values.items() if value or field not in OPTIONAL}
        good = all(re.fullmatch(m["fields"][field], value) for field, value in values.items())
        out[m["key"]] = {CRED[m["key"]][field]: value for field, value in values.items()} if good else {}
    return out


def run(args, client: NyangamoClient, reader) -> int:
    accounts = {}
    for text in args.account:
        market, _, number = text.partition("=")
        if market not in CRED or not re.fullmatch(r"[1-4]", number):
            raise Stop(EXIT_USAGE, f"--account 는 {'|'.join(CRED)} 중 하나 뒤에 =1~4 로 적어 주세요.")
        accounts[market] = int(number)
    only = [k for k in args.only.split(",") if k]
    if set(only) - {m["key"] for m in MARKETS}:
        raise Stop(EXIT_USAGE, "--only 는 " + ",".join(m["key"] for m in MARKETS) + " 를 쉼표로 이어 적어 주세요.")
    if args.plan:
        return run_plan(args, client, only, accounts)
    biz, name = pick_biz(biz_rows(client), args.biz, args.consent)
    state = hub_state(client, biz)
    labels = {m["key"]: m["label"] for m in MARKETS}
    # has_key 가 분명히 false 인 마켓만 — 모르면 건드리지 않는다
    todo = [m for m in MARKETS if m["key"] in CRED and (not only or m["key"] in only) and (state.get(m["key"]) or {}).get("has_key") is False]
    for key in CRED:
        if key not in [m["key"] for m in todo] and (not only or key in only):
            print(f"{labels[key]} — " + ("냥허브에 이미 있음(그대로 둠)" if (state.get(key) or {}).get("has_key") else "냥허브 상태를 몰라 건너뜀"))
    if todo:
        if not login_id():
            raise Stop(EXIT_AUTH, "금고의 도매매 계정(DOMEGGOOK_ID)이 없어 어느 스피드고 계정인지 확인할 수 없습니다.")
        print(f"스피드고 계정 {login_id()[:3]}*** → 냥허브 사업자 «{name}»")
        sg = reader()
        if sg.account != account_key():
            raise Stop(EXIT_AUTH, "저장된 스피드고 로그인이 어느 계정 것인지 확인할 수 없습니다 — 금고의 DOMEGGOOK_ID·DOMEGGOOK_PW 를 함께 넣어 다시 로그인하게 해 주세요.")
    creds = read_creds(sg.config_with_login(), todo, accounts) if todo else {}
    failed, blocked = 0, []
    for key, cred in creds.items():
        if not cred:
            print(f"{labels[key]} — 스피드고에 쓸 수 있는 값이 없음(비었거나 모양이 다름)")
        elif not args.consent:
            print(f"{labels[key]} — 넣을 수 있음(스피드고에 값 있음 · 냥허브에 없음)")
        else:
            res, text = {}, ""
            try:
                res = client.biz_market_import(biz, key, cred)
            except NyangamoError as exc:
                if exc.exit_code == EXIT_AUTH:
                    raise Stop(EXIT_AUTH, "냥허브 연결이 필요합니다 — 다시 연결한 뒤 실행해 주세요.") from None
                text = "넣지 못함: " + hub_error(exc)
            result = res.get("result")
            if result == "verify_failed":
                text = "넣지 못함: " + FAIL_TEXT.get(res.get("reason"), "마켓 확인에 실패했어요")
                if res.get("reason") == "ip":
                    blocked.append(key)
            failed += result not in ("saved", "exists")
            print(f"{labels[key]} — " + (text or RESULT_TEXT.get(result, "넣지 못함: 냥허브 응답이 예상과 달라요 — 잠시 뒤 다시 실행해 주세요"))
                  + (" · 거래처번호는 확인하지 못했어요 — 롯데ON 판매자센터의 번호와 같은지 봐 주세요" if res.get("unverified") else ""))
    if blocked:
        print(f"[ip_only] {','.join(blocked)} — 그 마켓 실행서의 IP 단계만 하고(키 발급·저장은 건너뜀) 한 번만 다시 넣기: {import_command(biz, blocked, args.account)}")
    if not only and by_hand(state):
        print(by_hand(state))
    if any(creds.values()) and not args.consent:
        print(f"아직 보내지 않았습니다 — 사용자에게 «위 스피드고 계정의 마켓 API 정보를 냥허브 사업자 «{name}»에 넣어도 될까요?» 를 묻고, 동의하면 `--biz {biz} --consent` 를 붙여 다시 실행하세요.")
    return EXIT_PARTIAL if failed else EXIT_OK


def main(argv=None, client=None, reader=StatusReader) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--biz")
    ap.add_argument("--plan", metavar="상태.json", help="speedgo_setup_status.py 결과로 마켓별 할 일만 정한다(쓰기 없음)")
    ap.add_argument("--only", default="", metavar="마켓,마켓", help="이 마켓만")
    ap.add_argument("--account", action="append", default=[], metavar="마켓=번호")
    ap.add_argument("--consent", action="store_true", help="사용자가 동의했다 — 실제로 냥허브에 보낸다")
    args = ap.parse_args(argv)
    try:
        # 주소는 환경변수를 따르지 않는다 — 시험 주소가 남아 있어도 키가 그리로 가지 않게
        return run(args, client or NyangamoClient(base_url=API_BASE_DEFAULT, timeout=25), reader)
    except Stop as exc:
        code, text = exc.code, str(exc)
    except SpeedgoError as exc:
        code, text = exc.code, exc.message
    except NyangamoError as exc:
        code, text = exc.exit_code, hub_error(exc) if exc.exit_code != EXIT_AUTH else "냥허브 연결이 필요합니다 — 다시 연결한 뒤 실행해 주세요."
    except Exception as exc:          # 추적 출력에 값이 실리지 않게 종류만 알린다
        code, text = EXIT_NETWORK, f"예상하지 못한 오류({type(exc).__name__}) — 보낸 것이 있는지는 다시 실행하면 확인됩니다."
    print(text, file=sys.stderr)
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
