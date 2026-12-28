#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""처음 쓰는 사람을 끝까지 이끈다 — 지금 할 단계 하나만 찍는다. 단계가 끝날 때마다 다시 실행한다(몇 번 돌려도 안전).

    python3 scripts/nyangamo_next.py                     지금 단계: AI 가 할 일 · 사용자에게 그대로 할 말
    python3 scripts/nyangamo_next.py invite <코드|none>  받은 추천 코드 넣기(none = 없다고 함)
    python3 scripts/nyangamo_next.py pick-supplier       첫 공급사 후보 5곳까지 — AI 가 한 곳을 고른다
    python3 scripts/nyangamo_next.py add-supplier <ID>   고른 곳을 대기열에 담기(못 쓸 곳이면 다음 후보를 보여 준다)
    python3 scripts/nyangamo_next.py booking             앱에 켜 둔 예약을 피클 예약에 맞추기 → booking done --basic HH:MM --precise HH:MM | booking fail "까닭"
    python3 scripts/nyangamo_next.py flow                Google Flow 가입 안내만(앱 설정의 Flow 가입 시트에서 부른다)
    python3 scripts/nyangamo_next.py key                 앱의 [스피드고에서 가져오기] — 스피드고에 있는 도매꾹 키를 냥허브에 바로 넣는다(--hand = 금고에 계정이 없다 → 사용자가 스피드고에 직접 로그인)
    python3 scripts/nyangamo_next.py ack <단계>          사용자가 확인했거나 나중에 하겠다고 함: shipping · filter · flow · result · send · auto

앱 ID·신뢰·스크립트용 토큰·지침은 이 컴퓨터에서 보고, 나머지는 미니앱 GET api/next 가 정한다.
종료코드: 0 정상 · 2 사용법 · 3 연결 실패(잠시 뒤 같은 명령을 다시)
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import install_config as cfg  # noqa: E402
import live_signal  # noqa: E402
import login_sets  # noqa: E402
import nyangamo_api_client as client  # noqa: E402
from nyangamo_set import NEXT_GUIDE, app_call  # noqa: E402
from nyangamo_update import TRUST  # noqa: E402

ME = "python3 scripts/nyangamo_next.py"
CLI = "python3 scripts/nyangamo_api_client.py"
APP = 'mini-app call "$(python3 scripts/install_config.py)"'
RULES = "guides/speedgo-curation-rules.md"
READY = "guides/playbooks/start-ready.md"
KEY_ASK = "상품 목록을 받아 오려면 도매꾹 키가 필요해요. 스피드고에 저장된 키를 찾아 냥허브에 넣을게요. 없으면 새로 발급해서 스피드고와 냥허브에 넣어요. 발급할 때 약관 동의와 비밀번호 확인은 직접 하시게 돼요. 지금 하실 일: 괜찮으면 «네»라고 해 주세요."
KEY_ORDER = "이 키는 상품 찾기에 바로 쓰여요. 자동 발주는 주문허브에서 사업자에 연결하면 시작돼요. 도매꾹의 주문 허락(구매용)이 먼저 필요해요(2~3영업일)."
KEY_FIRST = f"아래 말 대신 «{KEY_ASK}»로 한 번만 묻고, 동의하면 `{ME} key`. 아래 말은 거절했을 때만."
KEY_HEAD = "도매꾹 키"
KEY_SAVE = "스피드고 https://speedgo.domeggook.com/market/mkt_setConfig.php 의 «도매매 API KEY» 칸에 붙여 넣고 저장"
KEY_WHY = {"none": "스피드고에서 키를 찾지 못했어요.", "fresh": "스피드고에도 도매꾹에도 키가 없어서 새로 발급받을 차례예요.",
           "issued": "도매꾹에 이미 발급된 키가 있어요. 새로 만들지 않고 그 키를 써요.", "invalid": "스피드고에 있는 키를 도매꾹이 받지 않았어요. 쓸 수 있는 키로 직접 바꿔 주세요."}
KEY_BAD = "등록된 키가 도매꾹에서 안 돼요. 냥허브에서 확인해 주세요. 주소는 https://catmad.kr/mypage.php#connections 이에요. 지금 하실 일: 키를 확인하고 «했어요»라고 알려 주세요."
KEY_OLD = {"issue_url": "https://openapi.domeggook.com/ko", "steps": ["[API 발급/관리]로 키를 받아 복사"]}      # 안내를 안 주는 옛 서버
SUPPLIER_RE = re.compile(r"[A-Za-z0-9_.-]{1,40}")
ONE_SET, MANY = 20, 600                # 한 세트를 채우고도 남되, 첫 목록을 받느라 오래 걸리지 않을 만큼
BUNDLE = {"y": "묶음배송 가능", "c": "묶음배송 조건부", "n": "묶음배송 안 됨"}
HUB = "https://catmad.kr/"
FLOW_URL = "https://labs.google/fx/tools/flow"
START_FLOW = "Google Flow 가입"
EXIT_OK, EXIT_USAGE, EXIT_NETWORK = 0, 2, 3


def local_path() -> str:
    return cfg.state_path("next.json")             # {tries: 추천 코드 되물은 수, skip: [못 쓰는 공급사], why: {공급사: 고른 이유}}


def note(**values) -> None:
    cfg.write_json(local_path(), {**cfg.read_json(local_path()), **values})


def show(head: str, do: list[str], say: str, again: bool = True, block: str = "") -> None:
    print("이번 단계: " + head)
    if block:
        print("막힌 까닭: " + block)
    for i, line in enumerate(do, 1):
        print(f"AI 가 할 일 {i}. {line}")
    if say:
        print(f"사용자에게 이렇게 말하기(그대로): «{say}»")
    if again:
        print(f"끝나면 바로: {ME}")


def local_step(call) -> bool:
    """앱을 부르기 전에 이 컴퓨터에서 막힌 것 — 있으면 찍고 True."""
    try:
        cfg.app_id()
    except SystemExit:
        show("앱 찾기", ["`mini-app list` 에서 냥아모의 id 를 찾아 설치 폴더 `.nyangamo/install.json` 에 {\"mini_app_id\": \"<id>\"} 로 적는다. 목록에 없으면 설치부터 다시 한다."], "")
        return True
    if not live_signal.reachable():
        show("앱 부르기", ["여기서는 `mini-app` 명령을 쓸 수 없다 — 피클 셸에서 다시 실행한다."], "")
        return True
    if not call("GET", "api/load").get("ok"):
        show("앱 신뢰하기", ["사용자가 눌렀다고 할 때까지 기다린다. 대신 누르거나 피해 가지 않는다."],
             f"{TRUST}. 설치하거나 업데이트한 뒤에 한 번 누르면 앱이 켜져요. 눌렀는데도 그대로면 앱을 닫았다 다시 열어 주세요. 지금 하실 일: 신뢰하기를 누르고 «했어요»라고 알려 주세요.",
             block="앱이 아직 대답하지 않아요(새로 올린 앱은 «이 미니앱 신뢰하기»를 눌러야 켜져요)")
        return True
    return False


def worker_step(call) -> bool:
    """앱이 연결된 뒤 스크립트 쪽 준비 — 작업용 연결은 앱의 연결로 스스로 받는다. 사용자가 할 일이 남았을 때만 찍고 True."""
    try:
        client.auth_app(call)                          # 토큰이 있어도 앱과 다른 계정이면 새로 받는다
    except client.NyangamoError as exc:
        if exc.exit_code == client.EXIT_NETWORK:
            print_next({"error": exc.message})
        else:
            show("AI 작업용 연결", [f"`{CLI} auth-start` 로 코드와 주소를 받아 아래 말에 넣는다.", f"승인했다고 하면 `{CLI} auth-poll <기기 코드>` — 토큰은 설치 폴더에 저장된다. 채팅에 찍지 않는다."],
                 "코드가 하나 더 필요해요. 앞의 것은 앱 화면용이고, 이번 것은 제가 대신 일할 때 쓰는 거예요. <주소> 를 앱에 연결한 것과 같은 계정으로 열어 코드 <코드> 를 넣고 승인해 주세요. 지금 하실 일: 승인하고 «했어요»라고 알려 주세요.")
        return True
    if not os.path.isfile(NEXT_GUIDE):
        show("가공 지침 받기", [f"`{CLI} guides`"], "")
        return True
    return False


def key_words(notice: dict) -> str:
    """도매꾹 키 등록 안내를 사용자에게 할 말로 — 문구는 서버(notice) 것 그대로."""
    steps = " ".join(f"{i}) {text}." for i, text in enumerate(notice.get("steps") or [], 1))
    return " ".join(w for w in (f"{notice['title']}.", f"키 발급 화면: {notice['issue_url']}" if notice.get("issue_url") else "", steps,
                                f"키를 넣는 곳은 {notice['register_url']} 의 «연결»이에요.", notice.get("note") or "",
                                "키는 채팅에 쓰지 마세요. 지금 하실 일: 키를 넣고 «했어요»라고 알려 주세요.") if w)


def key_issue(got: str, notice: dict) -> str:
    """스피드고에 키가 없을 때 — 동의·비밀번호는 회원이 직접, 받은 키는 스피드고 한 곳에만 붙여 넣으면 냥허브에는 key 가 넣는다."""
    steps = ["도매꾹 아이디로 로그인", "발급내역의 [키 확인]을 누르고 비밀번호를 넣은 뒤 키를 복사"] if got == "issued" else notice.get("steps") or []
    return " ".join([KEY_WHY[got], f"키 발급 화면: {notice['issue_url']}" if notice.get("issue_url") else "",
                     *(f"{i}) {text}." for i, text in enumerate([*steps, KEY_SAVE], 1)), "같은 키를 냥허브에는 제가 넣어요.", KEY_ORDER,
                     "키와 비밀번호는 채팅에 쓰지 마세요. 지금 하실 일: 저장하고 «했어요»라고 알려 주세요."])


def key_needed(res: dict, again: str) -> bool:
    """본인 도매꾹 키가 없어 멈춘 답이면 등록 안내를 찍고 True. again = 넣은 뒤 이어서 할 명령."""
    if res.get("code") != "DOMEGGOOK_KEY_REQUIRED" or not res.get("notice"):
        return False
    bad = res["notice"].get("bad")
    show(KEY_HEAD, ["있는 키를 지우거나 바꾸거나 새로 넣지 않는다 — 냥허브에서 사용자가 직접 본다." if bad else KEY_FIRST, "키를 채팅에 쓰게 하지 않는다. 고장이 아니라 키를 확인할 차례라고 알린다."],
         KEY_BAD if bad else key_words(res["notice"]), again=False)
    print(f"넣었다고 하면 바로: {again}")
    return True


def run_key(hand: bool, call=app_call, env=os.environ, pull=None) -> int:
    """사용자가 [스피드고에서 가져오기]를 눌렀다(= 동의). 값은 pull 안에서만 다루고 여기엔 결과 이름만 온다."""
    if local_step(call) or worker_step(call):
        return EXIT_OK
    now = call("GET", "api/domeggook-key")
    if not now.get("ok"):
        print(f"막힌 까닭: {now.get('error') or '앱이 대답하지 않아요'} — 잠시 뒤 {ME} key 를 다시 실행한다. 사용자에게 시킬 일은 없다.")
        return EXIT_NETWORK
    bad = bool((now.get("notice") or {}).get("bad"))
    if bad:
        show(KEY_HEAD, ["있는 키를 지우거나 바꾸거나 새로 넣지 않는다 — 냥허브에서 사용자가 직접 본다."], KEY_BAD, again=False)
        return EXIT_OK
    again = f"{ME} key"
    if not now.get("has_key") and not hand and not (env.get("DOMEGGOOK_ID") and env.get("DOMEGGOOK_PW")):
        show(KEY_HEAD, [f'이 말은 전하지 말고 바로 `{login_sets.prefix()} {again}` 로 다시 실행한다 — 앞부분이 있어야 금고의 도매매 계정이 들어간다.',
                        f"그래도 이 줄이 또 나오면 금고에 그 두 이름이 없는 것 → `{again} --hand`."], "", again=False)
        return EXIT_OK
    if pull is None:
        from speedgo_market_import import pull_dome as pull
    got = "exists" if now.get("has_key") else "login" if hand else pull()
    call("POST", "api/domeggook-key", {"result": "saved" if got == "exists" else got})
    if got in ("saved", "exists"):
        show(KEY_HEAD, ["더 할 일은 없다 — 하던 일은 앱 화면이 스스로 잇는다."], ("등록됐어요." if got == "saved" else "쓸 수 있는 키가 이미 있어요.") + (f" {KEY_ORDER}" if got == "saved" else "") + " 앱으로 돌아가면 하던 일을 이어서 할 수 있어요.", again=False)
    elif got in KEY_WHY:
        show(KEY_HEAD, ["약관 동의·[발급 신청]·비밀번호 입력을 대신하지 않는다. 이미 있는 키를 지우거나 다시 발급하게 하지 않는다.",
                        "🔴 도매꾹 키 화면과 스피드고 마켓계정관리를 대신 열거나 읽지 않는다 — 키가 그대로 보이는 화면이라 대화에 남는다.",
                        f"앱 화면에도 같은 순서가 보인다. «했어요»라고 하면 바로 `{again}`."], key_issue(got, now.get("notice") or KEY_OLD), again=False)
    elif got == "login":
        show(KEY_HEAD, ["아이디·비밀번호를 묻거나 받지 않는다. 다시 로그인을 시도하지 않는다.", "🔴 스피드고 마켓계정관리 화면을 대신 열거나 읽지 않는다 — 키가 그대로 보이는 화면이라 대화에 남는다."],
             "스피드고 로그인이 필요해요. 앱 화면의 [스피드고 열기]로 직접 로그인해서 «도매매 API KEY»를 복사한 뒤, 냥허브 «연결»에 붙여 넣어 주세요. 앱으로 돌아오면 하던 일이 이어져요. 아이디·비밀번호·키는 채팅에 쓰지 마세요.", again=False)
    else:
        show(KEY_HEAD, ["스스로 되풀이하지 않는다."], "지금은 가져오지 못했어요. 잠시 뒤 앱에서 다시 누르거나 [직접 등록하기]로 넣어 주세요.", again=False)
    return EXIT_OK


def guide(step: dict) -> tuple[list[str], str]:
    """단계 → (AI 가 할 일, 사용자에게 할 말)."""
    key, sub = step["step"], step.get("sub")
    ack = lambda name: f"`{ME} ack {name}`"
    if key == "connect":
        return ["사용자가 앱에서 직접 승인한다. 승인은 이 한 번뿐이다.", "«했어요»라고 해도 믿지 말고 이 스크립트를 다시 실행한다 — 같은 단계가 또 나오면 아직 안 된 것이니 어디까지 했는지 물어 그 다음부터 안내한다."], \
            "냥아모를 냥허브에 연결할게요. 1) 앱 첫 화면에서 [로그인 코드 받기]를 눌러요. 2) [catmad.kr에서 로그인 승인하기]로 열린 페이지에서 구글로 로그인해요(처음이면 바로 가입돼요). 3) 앱에 보이는 코드를 그 페이지에 넣고 승인해요. 4) 앱으로 돌아와 [승인 확인]을 눌러요. 지금 하실 일: 여기까지 하고 «했어요»라고 알려 주세요."
    if key == "invite":
        return [f"처음 보낸 설치 문장에 추천 코드가 있었으면 묻지 말고 바로 `{ME} invite <코드>`.", f"없었으면 아래 말로 한 번만 묻고, 코드를 주면 `{ME} invite <코드>`, 없다고 하면 `{ME} invite none`."], \
            "받은 추천 코드가 있으면 알려 주세요. 없으면 «없어요»라고 해 주세요."
    if key == "account":
        login_bad = "로그인" in (step.get("block") or "")
        lines = ["금고 «이름 있는 비밀»에 `DOMEGGOOK_ID` 와 `DOMEGGOOK_PW` 가 있는지 따로따로 본다. " + ("로그인이 거절됐으니 둘 다 다시 받는다."
                 if login_bad else "둘 다 있으면 묻지 말고, 그 값을 환경변수로 넣은 셸에서 이 스크립트를 다시 실행한다."),
                 f"없는 것만 {READY} «1. 도매매 계정» 대로 보안 카드로 받는다 — 이미 있는 비밀번호는 다시 받지 않는다. 채팅에 비밀번호를 치게 하지 않는다."]
        only_id = "비밀번호는 이미 금고에 있어요. 도매매 아이디는 로그인 칸에만 있고 제가 읽을 수 있는 자리에는 없어서 한 번만 더 필요해요. 지금 하실 일: 방금 띄운 보안 카드에 도매매 아이디 넣기."
        if login_bad:
            return lines[:1] + ["채팅에 비밀번호를 치게 하지 않는다."], "도매매 로그인이 되지 않았어요. 아이디와 비밀번호를 다시 받을게요. 보안 카드에 넣으면 금고에만 저장돼요. 지금 하실 일: 방금 띄운 보안 카드 채우기."
        if os.environ.get("DOMEGGOOK_PW") and not os.environ.get("DOMEGGOOK_ID"):
            return lines, only_id
        return [*lines, f"비밀번호는 있고 아이디만 없으면 아래 말 대신: «{only_id}»"], \
            "스피드고에 들어가려면 도매매 아이디와 비밀번호가 필요해요. 보안 카드에 넣으면 금고에만 저장되고 채팅에는 남지 않아요. 도매매 아이디 하나에는 사업자 하나만 연결해 주세요. 한 아이디에 여러 사업자의 마켓이 있으면 다른 상점으로 올라갈 수 있어요. 지금 하실 일: 방금 띄운 보안 카드 채우기."
    if key == "check":
        return [f"{READY} «2. 스피드고 점검» 대로(읽기만)."], "스피드고에 마켓이 어디까지 연결됐는지 읽어 볼게요. 2분쯤 걸려요. 지금 하실 일: 없어요. 끝나면 알려 드릴게요."
    if key == "market":
        if sub == "contact":
            return ["답을 받으면 `" + APP + " POST api/setup/prefs --data '{\"rate\":1.8,\"add_price\":1000,\"contact\":{\"as_phone\":\"…\",\"as_content\":\"상품 문의는 남겨 주시면 차례로 답해 드려요\"}}'`(판매가를 바꿔 달라고 하면 rate·add_price 를 그 값으로)."], \
                "상품 페이지에 넣을 고객 문의 전화번호를 알려 주세요. 상점 이름은 연결된 상점 이름으로 넣을게요. 판매가는 공급가의 1.8배에 1,000원을 더해 정할게요. 다르게 하고 싶으면 같이 말씀해 주세요. 지금 하실 일: 전화번호 알려 주기."
        return ["guides/playbooks/speedgo-setup-run.md 대로 [세팅 시작]을 한다 — 이미 된 마켓은 건너뛰고, 동의는 한 번만 받는다.", "사람이 할 일로 남은 마켓이 있어도 한 곳이라도 되면 다음 단계로 간다."], \
            "이제 마켓을 연결할게요. 마켓 로그인이 필요하면 그때마다 한 곳씩 알려 드릴게요. 도매매 아이디 하나에는 사업자 하나만 연결해 주세요. 한 아이디에 여러 사업자의 마켓이 있으면 다른 상점으로 올라갈 수 있어요. 한 곳만 돼도 시작할 수 있어요. 지금 하실 일: 없어요. 물어볼 게 생기면 하나씩 여쭤볼게요."
    if key == "shipping":
        if step.get("hold_start"):
            return ["아래 말 뒤에 «막힌 까닭»의 첫 마켓 하나만 그 마켓 실행서(guides/playbooks/speedgo-setup-*.md)의 배송 부분대로 같이 본다.", f"고쳤다고 하면 {READY} «2. 스피드고 점검» 을 다시 한다."], \
                "마켓에 상품을 보내는 곳과 반품받는 곳 주소가 아직 없어요. 마켓 판매자 화면에서 한 번만 넣으면 돼요. 어디를 누르는지 한 곳씩 알려 드릴게요. 지금 하실 일: 마켓 판매자 화면에 로그인하기."
        return [f"괜찮다고 하면 {ack('shipping')}.", "고치고 싶다고 하면 그 마켓의 판매자 화면에서 같이 고친 뒤 " + ack("shipping") + ". 막힌 마켓은 나중에 해도 된다."], \
            "따로 정해 두신 게 없으면 배송비는 손님이 따로 내고, 출고지·반품지는 마켓에 등록된 첫 주소를 써요. 지금 하실 일: 이대로 괜찮으면 «네», 바꿀 게 있으면 알려 주세요."
    if key == "domeggook":
        return [f"동의하면 `{ME} key` 를 실행해 출력대로 한다. 키를 채팅에 쓰게 하지 않는다."], KEY_ASK
    if key == "filter":
        return [f"그대로 좋다고 하면 {ack('filter')}.", "바꾸면 `" + APP + " POST api/sourcing/filter --data '{\"price_min\":<최저가>,\"price_max\":<최고가>}'`(0 = 제한 없음 · 저장하면 확인한 것으로 친다). 한 번만 묻는다."], \
            f"{step['what'].replace(' · ', '. ')}. 바꿀까요? 지금 하실 일: 괜찮으면 «그대로», 가격대를 정하고 싶으면 «5천 원부터 3만 원»처럼 알려 주세요."
    if key == "flow":
        return [f"피클 브라우저로 {FLOW_URL} 를 연다. 구글 로그인·약관 동의는 사용자가 직접 한다 — 비밀번호를 채팅으로 받지 않는다.",
                f"이미 로그인돼 Flow 첫 화면(새 프로젝트)이 보이면 묻지 않고 {ack('flow')}. 로그인했다고 하면 화면을 확인하고 {ack('flow')}.",
                "Flow 를 안 쓰겠다고 하면 `" + APP + " POST api/settings --data '{\"use_flow\":false}'` 로 끄고 " + ack('flow') + " — 대표이미지는 피클이 직접 그린다."], \
            "대표이미지는 구글 Flow 로 그려요. 그림은 본인 구글 계정으로 만들어지고, Flow 크레딧도 그 계정 것이에요(냥아모 요금과 따로예요). 제가 피클 브라우저에 Flow 를 열면 구글 로그인만 직접 해 주세요. 처음이면 약관 동의까지 1~2분이에요. 지금 하실 일: 열린 화면에서 구글 로그인하고 «했어요»라고 알려 주세요."
    if key == "supplier":
        return [f"`{ME} pick-supplier` 로 후보를 보고 AI 가 한 곳을 고른다. 사용자에게 고르라고 하지 않는다.", f"`{ME} add-supplier <ID>` 로 담고, 그 출력의 말을 전한다."], \
            "첫 상품을 가져올 공급사를 제가 한 곳 골라 볼게요. 지금 하실 일: 없어요."
    if key == "set":
        if sub == "running":
            return ["이미 도는 세트를 이어서 끝낸다 — `python3 scripts/nyangamo_set.py status`. 새 세트를 열지 않는다."], "첫 세트를 만들고 있어요. 앱의 [작업 화면 보기]에서 어디까지 됐는지 볼 수 있어요. 지금 하실 일: 없어요."
        if sub == "no_sets":
            return ["대신 사지 않는다. 샀다고 하면 이 스크립트를 다시 실행한다."], "세트권이 0장이라 지금은 시작할 수 없어요. 앱 오른쪽 위 세트권 표시를 누르면 포인트로 살 수 있어요. 1장이면 상품 20개예요. 지금 하실 일: 세트권을 사고 «샀어요»라고 알려 주세요."
        return [f"시작하자고 하면 `python3 scripts/nyangamo_set.py start` — 출력된 순서대로 정산까지 끝낸다({RULES} §7.3)."], \
            "준비가 끝났어요. 첫 세트를 만들면 세트권 1장으로 상품 20개의 이름·사진·상세가 나와요. 40분쯤 걸리고 그동안 다른 일을 하셔도 돼요. 지금 하실 일: «시작해 줘»라고 말해 주세요."
    if key == "result":
        return [f"봤다고 하면 {ack('result')}. 고칠 점을 말하면 그 상품만 고친다({RULES} §6.2)."], \
            "첫 세트가 끝났어요. 앱의 [오늘 작업] 아래 «가공내역»에서 상품을 누르면 바뀌기 전과 후를 나란히 볼 수 있어요. 지금 하실 일: 두세 개 눌러 보고 어떤지 알려 주세요."
    if key == "send":
        if sub == "running":
            return ["전송이 끝날 때까지 이어서 한다. 새로 보내지 않는다."], "마켓에 보내는 중이에요. 지금 하실 일: 없어요. 끝나면 알려 드릴게요."
        return ["🔴 분명히 «네»라고 한 때만 보낸다. 보낼 상품은 `" + APP + " GET api/curation/list` 의 아직 안 보낸 것, 쌓기는 `" + APP + " POST api/curation/send-queue --data '{\"ids\":[<그 목록의 id>]}'`, 그다음은 " + RULES + " §6.1 순서대로.",
                f"나중에 하겠다고 하면 {ack('send')}. 다시 권하지 않는다."], \
            "마켓에 보낼까요? 보내면 실제로 판매가 시작돼요. 지금 하실 일: 보내려면 «네», 더 보고 싶으면 «나중에»라고 해 주세요."
    if key == "auto":
        return ["한다고 하면 `" + APP + " POST api/schedule --data '{\"enabled\":true,\"start_time\":\"<HH:MM>\",\"goal_sets\":1,\"rest_min\":10}'` 로 저장하고 `" + ME + " booking` 의 출력대로 피클 예약을 만든다.",
                f"나중에 하겠다고 하면 {ack('auto')}."], \
            "매일 정한 시각에 제가 알아서 다음 상품을 만들어 둘 수 있어요. 하루 1세트(상품 20개, 세트권 1장)부터 해요. 지금 하실 일: 하려면 «매일 아침 5시»처럼 시각을, 안 하려면 «나중에»라고 해 주세요."
    return ["이 앱 판이 모르는 단계다 — 앱 [업데이트]를 안내한다."], ""


def print_next(step: dict, head: str = "") -> int:
    """앱이 정한 단계 하나를 찍는다. head = 방금 끝난 일을 알리는 말."""
    if head:
        print(f"사용자에게 먼저 알리기: «{head}»")
    if not step.get("ok"):
        print(f"막힌 까닭: {step.get('error') or '앱이 대답하지 않아요'} — 잠시 뒤 {ME} 를 다시 실행한다. 사용자에게 시킬 일은 없다.")
        return EXIT_NETWORK
    if step["step"] == "done":
        print("이번 단계: 처음 세팅 끝 — 남은 일이 없다.")
        print("사용자에게 이렇게 말하기(그대로): «처음 세팅이 모두 끝났어요. 상품을 더 만들고 싶으면 «한 세트 더 해 줘», 궁금한 게 있으면 편하게 물어보세요. 지금 하실 일: 없어요.»")
        return EXIT_OK
    do, say = guide(step)
    show(f"{step['n']}/{step['total']} {step['title']}", do, say, block=step.get("block") or "")
    return EXIT_OK


def run_next(call=app_call, env=os.environ, head: str = "") -> int:
    if head:
        print(f"사용자에게 먼저 알리기: «{head}»")
    if local_step(call):
        return EXIT_OK
    step = call("GET", "api/next")
    if step.get("step") == "connect" and call("POST", "api/auth/poll", {}).get("status") == "approved":      # 승인은 했는데 [승인 확인]을 안 눌렀다
        step = call("GET", "api/next")
    if step.get("ok") and step.get("step") != "connect" and worker_step(call):
        return EXIT_OK
    if step.get("step") == "account" and env.get("DOMEGGOOK_ID") and env.get("DOMEGGOOK_PW") and not step.get("block"):
        call("POST", "api/setup/stage", {"step": "status", "state": "running"})      # 금고에 계정이 있다 → 점검 단계로
        step = call("GET", "api/next")
    if step.get("step") in ("domeggook", "filter", "supplier", "set"):     # 새 회원은 사업자가 없다 — 키를 넣고 상품을 저장할 자리가 여기 달린다
        biz = call("GET", "api/biz/list?refresh=1")
        why = (biz.get("current") or {}).get("why")
        if biz.get("ok") and biz.get("businesses") and why:
            said = {"many": ("사업자가 둘 이상이에요", "하나만 남겨 주세요"), "choose": ("를 어느 사업자에 연결할지 정해야 해요", "맞는 사업자를 골라 주세요")}.get(why, ("사업자가 없어요", "사업자를 연결해 주세요"))
            show("냥허브 사업자 맞추기", ["대신 고치지 않는다. 고쳤다고 하면 이 스크립트를 다시 실행한다.", f"도매매 계정이 잘못 들어간 것이면 {READY} «사업자 바꾸기»."],
                 f"냥허브에 도매매 아이디 {login_sets.domeme_mask(biz['current']['domeme_id'])} {said[0]}. 냥아모 첫 화면의 안내대로 {said[1]}. 지금 하실 일: 고치고 «했어요»라고 알려 주세요.",
                 block="도매매 계정과 맞는 냥허브 사업자를 찾지 못했어요")
            return EXIT_OK
        if biz.get("ok") and not biz.get("businesses"):
            show("냥허브 사업자 만들기", ["대신 만들지 않는다. 만들었다고 하면 이 스크립트를 다시 실행한다."],
                 f"냥허브에 사업자 이름을 하나만 만들어 주세요. {(step.get('hub_url') or HUB)}pages/tools/order-hub.php 의 설정에서 이름을 적고 [추가]를 누르면 돼요. 지금 하실 일: 추가하고 «했어요»라고 알려 주세요.",
                 block="냥허브에 사업자가 아직 없어요")
            return EXIT_OK
    return print_next(step)


def run_invite(code: str, call=app_call) -> int:
    """앱만 냥허브에 연결돼 있으면 된다 — 작업용 연결·지침은 그다음 run_next 가 챙긴다."""
    def passed(head: str = "") -> int:
        res = call("POST", "api/next", {"ack": "invite"})
        return run_next(call, head=head) if res.get("ok") else print_next(res, head)
    if code.lower() == "none":
        return passed()
    res = call("POST", "api/invite/redeem", {"code": code})
    if res.get("ok"):
        sets = res.get("invite_sets")
        got = ((call("GET", "api/sets").get("invite") or {}).get("redeem_rewarded")) if sets else False      # 세팅을 이미 마친 사람은 바로 받는다
        head = "추천 코드를 넣었어요." + ("" if not sets else f" 세트권 {sets}장을 받았어요." if got else f" 세팅을 마치면 두 분 모두 {sets}장을 받아요.")
        return run_next(call, head=head)
    if res.get("code") == "INVITE_ALREADY":
        return passed("추천 코드는 이미 들어가 있어요.")
    if res.get("code") == "NOT_CONNECTED":
        return run_next(call)                                     # 앱 연결이 먼저 — 코드는 «추천 코드» 단계에서 다시 넣는다
    if res.get("code") not in ("INVITE_NOT_FOUND", "INVITE_SELF", "BAD_INPUT"):
        return print_next({"error": res.get("error")})            # 연결 실패 — 코드 탓으로 돌리지 않는다
    tries = int(cfg.read_json(local_path()).get("tries") or 0) + 1
    note(tries=tries)
    mine = res["code"] == "INVITE_SELF"
    if tries >= 2:
        return passed("이 코드도 맞지 않아서 추천 코드 없이 계속할게요. 앱의 세트권 화면에서 언제든 다시 넣을 수 있어요.")
    show("추천 코드", [f"다시 받으면 `{ME} invite <코드>`, 없다고 하면 `{ME} invite none`."],
         ("이건 내 추천 코드라 넣을 수 없어요. 친구에게 받은 코드를 알려 주세요." if mine else "그런 추천 코드를 찾지 못했어요. 영문·숫자 6자가 맞는지 한 번만 더 봐 주세요.") + " 없으면 «없어요»라고 해 주세요.", again=False)
    return EXIT_OK


def supplier_stats(item: dict) -> dict:
    out = {}
    for part in ("item_seller", "seller_preview", "supplier_summary"):
        out.update({k: v for k, v in (item.get(part) or {}).items() if v not in (None, "", 0)})
    return out


def supplier_rank(item: dict) -> tuple:
    """앞일수록 첫 공급사로 좋다 — 모르는 값은 뒤로."""
    s = supplier_stats(item)
    count, days = s.get("item_count"), s.get("ship_days")
    size = 3 if count is None else 0 if ONE_SET * 2 <= count <= MANY else 1 if count >= ONE_SET else 4
    grade = str(s.get("grade") or "")
    return (size == 4, {"y": 0, "c": 1, "n": 3}.get(s.get("bundle"), 2) + size + (2 if days is None else 0 if days <= 1 else 1 if days <= 2 else 3)
            + (0 if grade in ("1", "2", "3") else 1), item.get("rank") or 999)


def supplier_line(item: dict) -> str:
    s = supplier_stats(item)
    return " · ".join([BUNDLE.get(s.get("bundle"), "묶음배송 모름"), f"출고 {s['ship_days']}일" if s.get("ship_days") else "출고일 모름",
                       f"상품 {s['item_count']:,}개" if s.get("item_count") else "상품 수 모름", f"등급 {s['grade']}" if s.get("grade") else "등급 모름",
                       f"평균 {s['avg_price']:,}원" if s.get("avg_price") else "평균가 모름"])


def need_supplier(call) -> bool:
    """공급사를 고를 차례인가 — 이미 할 곳이 있거나 다른 단계면 지금 단계를 찍고 False."""
    step = call("GET", "api/next")
    if step.get("step") == "supplier":
        return True
    print_next(step)
    return False


def candidates(call) -> list[dict] | None:
    res = call("GET", "api/sourcing/best100?exclude_registered=1&exclude_queued=1&dedupe_supplier=1")
    if key_needed(res, f"{ME} pick-supplier"):
        return None
    if not res.get("ok"):
        print(f"막힌 까닭: {res.get('error') or '인기 상품을 받지 못했어요'} — 잠시 뒤 {ME} pick-supplier 를 다시 실행한다.")
        return None
    skip = set(cfg.read_json(local_path()).get("skip") or [])
    rows = [i for i in res.get("items") or [] if i.get("seller_id") and i["seller_id"] not in skip and not i.get("already_in_queue")]
    return sorted({i["seller_id"]: i for i in reversed(rows)}.values(), key=supplier_rank)[:5]


def run_pick(call=app_call) -> int:
    if not need_supplier(call):
        return EXIT_OK
    rows = candidates(call)
    if rows is None:
        return EXIT_NETWORK
    if not rows:
        show("첫 공급사", [], "지금은 추천할 공급사를 찾지 못했어요. 앱의 [대기열 · 상품결합] → [키워드 / 카테고리]에서 팔고 싶은 물건을 검색해 공급사 한 곳을 담아 주세요. 지금 하실 일: 한 곳 담고 «했어요»라고 알려 주세요.")
        return EXIT_OK
    print("첫 공급사 후보(앞일수록 조건이 좋다) — 하나를 골라 바로 담는다. 사용자에게 고르라고 하지 않는다.")
    note(why={i["seller_id"]: supplier_line(i) for i in rows})
    for item in rows:
        print(f"- {item['seller_id']} ({item.get('seller_nick') or '이름 모름'}): {supplier_line(item)} · 인기 상품 «{(item.get('title') or '')[:30]}»")
    print(f"고르는 기준: 묶음배송 가능 · 출고 빠름 · 상품 {ONE_SET * 2}~{MANY}개 · 이름이 생활용품처럼 두루 팔리는 것. 식품·의료·브랜드 상품만 파는 곳은 뒤로.")
    print(f"다음: {ME} add-supplier <ID>")
    return EXIT_OK


def run_add(supplier: str, call=app_call) -> int:
    if not SUPPLIER_RE.fullmatch(supplier):
        print("공급사 ID 를 확인한다 — pick-supplier 출력의 맨 앞 글자다.", file=sys.stderr)
        return EXIT_USAGE
    if not need_supplier(call):
        return EXIT_OK
    res = call("POST", "api/sourcing/quick-add", {"supplier_id": supplier})
    queue = res.get("queue") or {}
    if key_needed(res, f"{ME} add-supplier {supplier}"):
        return EXIT_OK
    if not res.get("ok"):
        print(f"막힌 까닭: {res.get('error') or '공급사를 담지 못했어요'} — 같은 명령을 한 번만 다시, 또 안 되면 다른 후보로.")
        return EXIT_NETWORK
    bad = queue.get("judge") == "bad" or queue.get("reason") == "JUDGE_BAD"
    if bad and queue.get("added") and not call("POST", "api/sourcing/queue/status", {"queue_id": queue.get("id"), "status": "paused", "lite": 1}).get("ok"):
        print(f"막힌 까닭: 신뢰 점수가 낮은 곳인데 대기열에서 끄지 못했다 — 앱 대기열에서 이 공급사({supplier})를 끈 뒤 {ME} pick-supplier.")
        return EXIT_NETWORK
    if bad or not (queue.get("added") or queue.get("reason") == "EXISTS"):
        note(skip=sorted({*(cfg.read_json(local_path()).get("skip") or []), supplier}))
        print(f"이 공급사는 쓰지 않는다({'판매자 판정이 나쁘다' if bad else queue.get('message') or '대기열에 담기지 않았다'}) — 다음 후보에서 고른다. 사용자에게 말하지 않아도 된다.")
        return run_pick(call)
    name = (res.get("supplier") or {}).get("supplierNick") or supplier
    why = " · ".join(w for w in (cfg.read_json(local_path()).get("why") or {}).get(supplier, "").split(" · ") if w and "모름" not in w)
    return print_next(call("GET", "api/next"), f"첫 공급사로 «{name}» 한 곳을 골랐어요. {f'이유: {why}. ' if why else ''}마음에 안 들면 바꿔 드릴게요.")


BOOK_SAY = {"basic": "냥아모 남은 세트 이어서 돌려 줘 — scripts/nyangamo_set.py start --scheduled 로 시작하고 출력대로",
            "precise": "냥아모 정밀 예약 — scripts/precise_run.py brief --begin 출력대로"}


def run_booking(args, call=app_call) -> int:
    """앱의 예약을 피클 예약에 맞춘다. 앱은 done 이 온 예약만 켜짐으로 보인다."""
    names = {"basic": "기본", "precise": "정밀"}
    if args.what == "fail" or args.what == "done" and (args.basic or args.precise):
        body = {"fail": args.why or "피클이 예약을 만들지 못했어요"} if args.what == "fail" else {k: v for k in names if (v := getattr(args, k))}
        res = call("POST", "api/schedule/booked", body)
        if not res.get("ok"):
            print(f"막힌 까닭: {res.get('error') or '앱이 대답하지 않아요'}")
            return EXIT_NETWORK
        left = [names[k] for k, b in res["book"].items() if b["state"] not in ("off", "on")]
        show("예약 맞추기 끝", ["앱의 시각이 그새 바뀌었다 — `" + ME + " booking` 을 다시 실행한다."] if left and args.what == "done" else [],
             "예약을 걸지 못했어요. 앱의 예약 창에서 [다시 예약하기]를 눌러 주세요." if args.what == "fail" else "" if left else "예약을 걸었어요. 매일 그 시각에 저절로 시작해요. 앱에서 언제든 끌 수 있어요.", again=False)
        return EXIT_OK
    res = call("GET", "api/schedule")
    if not res.get("ok"):
        print(f"막힌 까닭: {res.get('error') or '앱이 대답하지 않아요'}")
        return EXIT_NETWORK
    view = res["schedule"]
    want = {k: start for k, on, start in (("basic", view["enabled"], view["start_time"]),
                                          ("precise", (view.get("precise") or {}).get("on"), (view.get("precise") or {}).get("start_time"))) if on}
    if not want:
        show("예약 맞추기", ["피클 예약을 새로 만들지 않는다."], "앱에 켜진 예약이 없어요. 앱의 «오늘 작업»에서 예약을 켜 주세요.", again=False)
        return EXIT_OK
    show("예약 맞추기", ["피클에 이미 있는 예약을 먼저 본다. 할 말이 아래와 같은 일을 시키는 것(`nyangamo_set.py start` · `precise_run.py auto` 나 `brief`)이 있으면 시각과 할 말을 아래대로 고친다. 같은 것이 둘이면 하나만 남긴다.",
                        *(f"{names[k]}: 매일 {at}(한국 시각)에 되풀이 — 할 말 «{BOOK_SAY[k]}»." for k, at in want.items()),
                        "예약 목록을 다시 읽어 시각과 할 말이 맞는 것을 본 뒤에만 알린다: `" + ME + " booking done " + " ".join(f"--{k} {at}" for k, at in want.items()) + "`. 보지 않고 알리지 않는다.",
                        "만들지 못했으면 `" + ME + " booking fail \"까닭 한 줄\"`."], "", again=False)
    return EXIT_OK


def main(argv=None, call=app_call) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("invite").add_argument("code")
    sub.add_parser("pick-supplier")
    sub.add_parser("add-supplier").add_argument("supplier")
    sub.add_parser("flow")
    key = sub.add_parser("key")
    key.add_argument("--hand", action="store_true")
    book = sub.add_parser("booking")
    book.add_argument("what", nargs="?", choices=("done", "fail"))
    book.add_argument("why", nargs="?")
    book.add_argument("--basic")
    book.add_argument("--precise")
    sub.add_parser("ack").add_argument("step", choices=("shipping", "filter", "flow", "result", "send", "auto"))
    args = ap.parse_args(argv)
    if args.cmd == "invite":
        return run_invite(args.code.strip(), call)
    if args.cmd == "pick-supplier":
        return run_pick(call)
    if args.cmd == "add-supplier":
        return run_add(args.supplier.strip(), call)
    if args.cmd == "flow":
        show(START_FLOW, *guide({"step": "flow"}))
        return EXIT_OK
    if args.cmd == "booking":
        return run_booking(args, call)
    if args.cmd == "key":
        return run_key(args.hand, call)
    if args.cmd == "ack":
        return print_next(call("POST", "api/next", {"ack": args.step}))
    return run_next(call)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
