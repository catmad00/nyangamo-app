#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""처음 세팅 — 냥허브에 없는 마켓 API 정보를 이 사람의 스피드고에 등록된 값으로 채운다.

    python3 scripts/speedgo_market_import.py                 확인만 — 무엇을 넣을 수 있는지(보내지 않는다)
    python3 scripts/speedgo_market_import.py --biz <사업자 ID> --consent       사용자가 동의한 뒤에만 — 빠진 마켓만 냥허브로 보낸다
        --biz <사업자 ID>          어느 냥허브 사업자에 넣을지(보낼 때는 꼭 · 확인만 할 때는 사업자가 여럿이면)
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
BY_HAND = "스마트스토어·옥션·G마켓은 스피드고에 API 값이 없어요 — 냥허브 사업자 설정에서 직접 연결해 주세요."
FAIL_TEXT = {"ip": "마켓 API 관리 화면에 냥허브 서버 IP 를 등록해야 해요", "expired": "API 키가 만료됐어요 — 마켓에서 새로 발급해 주세요",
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


def pick_biz(client: NyangamoClient, wanted: str | None, consent: bool) -> tuple[str, str]:
    """→ (사업자 ID, 이름). 보낼 때는 --biz 로 정한 것만."""
    rows = {str(b["id"]): str(b.get("name") or "이름 없음") for b in client.biz_list().get("businesses") or [] if isinstance(b, dict) and b.get("id")}
    if wanted:
        if wanted not in rows:
            raise Stop(EXIT_USAGE, "--biz 의 사업자가 이 계정에 없습니다.")
        return wanted, rows[wanted]
    if not rows:
        raise Stop(EXIT_USAGE, "냥허브에 사업자가 없습니다 — 사업자부터 등록해 주세요.")
    if consent or len(rows) > 1:
        raise Stop(EXIT_USAGE, "어느 사업자에 넣을지 --biz 로 정해 주세요: " + ", ".join(f"{i}({name})" for i, name in rows.items()))
    return next(iter(rows.items()))


def read_creds(html: str, markets: list[dict], accounts: dict[str, int]) -> dict[str, dict]:
    """마켓계정관리 페이지 → {마켓: 값들}. 값이 비었거나 모양이 다르면 {} — 계정이 여럿인데 안 정했으면 Stop."""
    form, out = read_form(html), {}
    for m in markets:
        filled = [n for n, slot in enumerate(m["slots"], 1) if text_value(form, slot)]
        if len(filled) > 1 and m["key"] not in accounts:
            raise Stop(EXIT_USAGE, f"스피드고에 {m['label']} 계정이 {len(filled)}개입니다 — --account {m['key']}=<{'|'.join(map(str, filled))}> 로 정해 주세요.")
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
    biz, name = pick_biz(client, args.biz, args.consent)
    state = {r.get("market"): r for r in client.biz_market_status(biz).get("markets") or [] if isinstance(r, dict)}
    labels = {m["key"]: m["label"] for m in MARKETS}
    # has_key 가 분명히 false 인 마켓만 — 모르면 건드리지 않는다
    todo = [m for m in MARKETS if m["key"] in CRED and (state.get(m["key"]) or {}).get("has_key") is False]
    for key in CRED:
        if key not in [m["key"] for m in todo]:
            print(f"{labels[key]} — " + ("냥허브에 이미 있음(그대로 둠)" if (state.get(key) or {}).get("has_key") else "냥허브 상태를 몰라 건너뜀"))
    if todo:
        if not login_id():
            raise Stop(EXIT_AUTH, "금고의 도매매 계정(DOMEGGOOK_ID)이 없어 어느 스피드고 계정인지 확인할 수 없습니다.")
        print(f"스피드고 계정 {login_id()[:3]}*** → 냥허브 사업자 «{name}»")
        sg = reader()
        if sg.account != account_key():
            raise Stop(EXIT_AUTH, "저장된 스피드고 로그인이 어느 계정 것인지 확인할 수 없습니다 — 금고의 DOMEGGOOK_ID·DOMEGGOOK_PW 를 함께 넣어 다시 로그인하게 해 주세요.")
    creds = read_creds(sg.config_with_login(), todo, accounts) if todo else {}
    failed = 0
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
            failed += result not in ("saved", "exists")
            print(f"{labels[key]} — " + (text or RESULT_TEXT.get(result, "넣지 못함: 냥허브 응답이 예상과 달라요 — 잠시 뒤 다시 실행해 주세요"))
                  + (" · 거래처번호는 확인하지 못했어요 — 롯데ON 판매자센터의 번호와 같은지 봐 주세요" if res.get("unverified") else ""))
    print(BY_HAND)
    if any(creds.values()) and not args.consent:
        print(f"아직 보내지 않았습니다 — 사용자에게 «위 스피드고 계정의 마켓 API 정보를 냥허브 사업자 «{name}»에 넣어도 될까요?» 를 묻고, 동의하면 `--biz {biz} --consent` 를 붙여 다시 실행하세요.")
    return EXIT_PARTIAL if failed else EXIT_OK


def main(argv=None, client=None, reader=StatusReader) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--biz")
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
