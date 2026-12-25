#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도매꾹 발주 키 자동세팅 — 키 발급 → 구매 권한 신청 → 승인 확인 → 맞는 사업자에 저장. 몇 번을 실행해도 지금 단계부터 이어 간다.

    DOMEGGOOK_ID="$DOMEGGOOK_ID" DOMEGGOOK_PW="$DOMEGGOOK_PW" python3 scripts/domeggook_order_key.py
    … DOMEGGOOK_ORDER_KEY="$DOMEGGOOK_ORDER_KEY" python3 scripts/domeggook_order_key.py      # 승인된 뒤, 보안 카드로 받은 키를 저장

지키는 선
- 발급·신청은 회원이 앱에서 [동의하고 신청]을 누른 기록이 있을 때만(api/order-key 의 agree.apply). 한 번 실행에 한 번씩만 보내고, 답을 못 받아도 다시 보내지 않는다.
- 있는 키를 지우거나 고치지 않는다. 냥마드허브용 키나 심사 중인 신청이 있으면 새로 만들지 않는다. 스피드고용 키로는 신청하지 않는다.
- 키 값은 도매꾹 화면에서 비밀번호를 다시 넣어야 보인다. 목록 응답에 키가 실려 와도 꺼내 쓰지 않는다 — 회원이 직접 확인해 보안 카드로 넣는다.
- 자동발주를 켜지 않는다. 이미 켜진 사업자는 agree.auto, 비밀번호 저장은 agree.password 가 있을 때만.
- 키·비밀번호·담당자 정보는 출력하지 않는다. 앱에는 단계 이름만 알린다.

종료코드: 0 단계를 알림 · 2 사용법 · 3 연결 실패
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import login_sets  # noqa: E402
from nyangamo_api_client import EXIT_FEATURE_OFF, EXIT_NETWORK, EXIT_OK, NyangamoClient, NyangamoError, follow_account  # noqa: E402
from nyangamo_set import app_call  # noqa: E402
from speedgo_mybox_delete import EXIT_AUTH, EXIT_USAGE, Speedgo, SpeedgoError, login_id, login_password  # noqa: E402
from speedgo_setup_status import DOMEGGOOK, ISSUED_LIST_PATH, ISSUED_PAGE_PATH, StatusReader  # noqa: E402

SERVICE, PURPOSE, KIND = "냥마드허브", "냥마드허브를 통해 발주 및 주문", "shop_mall_com"      # 승인된 신청의 값 그대로(docs/speedgo-setup-screens.md §2-1)
FREE_PATH, APPLY_PATH, APIS_PATH = "/api/v1/key/withoutPrivate", "/api/v1/private/key/management", "/api/v1/private/api"
GET_PATHS = frozenset({ISSUED_PAGE_PATH, ISSUED_LIST_PATH, FREE_PATH, APPLY_PATH, APIS_PATH})
NEED = {"setOrder", "setLogin"}
KEY_LIMIT = 5
KEY_NAME = "DOMEGGOOK_ORDER_KEY"
KEY_PAGE, APPLY_PAGE = DOMEGGOOK + ISSUED_PAGE_PATH, DOMEGGOOK + "/privateAPI/management"
HUB_PAGE = "https://catmad.kr/pages/tools/order-hub.php"
STATUS = {"DONE": "approved", "승인됨": "approved", "WAIT": "wait", "심사중": "wait", "DENY": "deny", "반려됨": "deny"}
ME = "python3 scripts/domeggook_order_key.py"


class Desk(StatusReader):
    """도매꾹 키 화면 — 읽기와, 동의받은 발급·신청 두 요청만."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.ids, self.me, self.csrf, self.sent = {}, {}, "", set()

    @staticmethod
    def _guard(method: str, url: str, data=None, params=None) -> None:
        path = urlparse(url).path
        if method == "GET" and (path in GET_PATHS or re.fullmatch(re.escape(APPLY_PATH) + r"/\d+", path)):
            return
        StatusReader._guard(method, url, data, params)

    def enter(self) -> str:
        """키 화면에 들어간다 → '' | login(로그인이 이어지지 않음) | other(다른 아이디로 로그인돼 있음)."""
        for again in (False, True):
            page = self._get(KEY_PAGE).text
            found = re.search(r"window\.domeggook\s*=\s*window\.domeggook\s*\|\|\s*(\{.*?\})\s*\|\|", page)
            ids = {n: m.group(1) for n in ("id", "sId", "cId") if (m := re.search(rf"""\b{n}\s*:\s*["']([^"'<>]{{1,300}})["']""", page))}
            if len(ids) == 3:
                break
            if again or not (login_id() and login_password()):
                return "login"
            self.login()
        if ids["id"].lower() != login_id().lower():
            return "other"
        try:
            self.me = json.loads(found.group(1)) if found else {}
        except ValueError:
            self.me = {}
        csrf = re.search(r"""<meta[^>]*name=["']csrf-token["'][^>]*content=["']([^"']+)["']""", page)
        self.ids, self.csrf = {"cId": ids["cId"], "sId": ids["sId"]}, csrf.group(1) if csrf else ""
        return ""

    def _data(self, response):
        try:
            got = response.json()
        except ValueError:
            got = None
        if not isinstance(got, dict) or got.get("result") not in (True, "true"):
            raise SpeedgoError(EXIT_NETWORK, "도매꾹이 예상과 다르게 답했어요.")
        return got.get("data")

    def ask(self, path: str, **params):
        return self._data(self._get(DOMEGGOOK + path, params={**self.ids, **params}, headers={"X-Requested-With": "XMLHttpRequest"}))

    def send(self, path: str, body: dict) -> None:
        if path not in (ISSUED_LIST_PATH, APPLY_PATH) or path in self.sent:
            raise SpeedgoError(EXIT_USAGE, "허용하지 않은 요청입니다.")
        self.sent.add(path)
        self._data(Speedgo._post(self, DOMEGGOOK + path, None, json={**self.ids, **body}, headers={"X-CSRF-TOKEN": self.csrf, "X-Requested-With": "XMLHttpRequest"}))

    def look(self) -> dict:
        """지금 단계 {state, no?, reason?} — approved · wait · deny · key(키는 있고 신청 전) · none · full · unknown"""
        listed = self.ask(APPLY_PATH).get("privateApiList") or []
        ours = [r for r in listed if SERVICE in str(r.get("application"))]
        rows = [(STATUS.get(str(r.get("status")).replace(" ", ""), "unknown"), r) for r in ours]
        rows += [("approved", r) for r in listed if r not in ours and STATUS.get(str(r.get("status")).replace(" ", "")) == "approved" and "스피드고" not in str(r.get("application"))]
        for want in ("approved", "wait", "deny", "unknown"):
            for state, row in rows:
                if state != want:
                    continue
                if state in ("wait", "unknown"):
                    return {"state": state}
                more = self.ask(f"{APPLY_PATH}/{int(row['no'])}", **({"apiKeyNo": row["apiKeyNo"]} if row.get("apiKeyNo") else {}))
                if state == "deny":
                    if any(self._ours(k) for k in self.ask(FREE_PATH) or []):       # 새 키를 이미 받아 두었다 — 그 키로 다시 신청할 수 있다
                        return {"state": "key", "reason": _plain(more.get("denyReason"))}
                    return {"state": "deny", "reason": _plain(more.get("denyReason"))}
                if NEED <= _apis(more.get("authorizedApiList")):
                    return {"state": "approved", "service": _plain(row.get("application"))[:40]}
        if any(self._ours(k) for k in self.ask(FREE_PATH) or []):
            return {"state": "key"}
        return {"state": "full" if len(self.ask(ISSUED_LIST_PATH) or []) >= KEY_LIMIT else "none"}

    @staticmethod
    def _ours(key: dict) -> bool:
        return key.get("purpose") == KIND and SERVICE in str(key.get("application"))

    def apply(self, state: str, phone: str) -> str:
        """발급(없을 때만) → 구매 권한 신청. → '' | contact(담당자 정보를 도매꾹에서 못 읽음) | unknown(권한 목록이 다름)"""
        contact = {"name": str(self.me.get("name") or "").strip(), "email": str(self.me.get("mail") or "").strip()}
        if not re.fullmatch(r"[가-힣A-Za-z ]+", contact["name"]) or not re.fullmatch(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", contact["email"]) or not phone:
            return "contact"
        apis = self.ask(APIS_PATH) or {}
        mode = [k for part in ("buyOnly", "common") for k in _keys(apis.get(part))]
        if not NEED <= set(mode):
            return "unknown"
        if state == "none":
            self.send(ISSUED_LIST_PATH, {"purpose": KIND, "application": SERVICE, "url": "", **contact})
        key = next((k for k in self.ask(FREE_PATH) or [] if self._ours(k)), None)
        if not key:
            return "unknown"
        self.send(APPLY_PATH, {"type": "INTEGRATION", "access": "PURCHASE", "mode": json.dumps(mode),
                               "info": json.dumps({"apiNo": key["no"], "url": "", "purpose": PURPOSE}, ensure_ascii=False),
                               "contact": json.dumps([{"type": "N", **contact, "phone": _hyphen(phone)}], ensure_ascii=False)})
        return ""


def _plain(text) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", str(text or "")))).strip()[:300]


def _hyphen(phone: str) -> str:
    return re.sub(r"^(02|\d{3})(\d{3,4})(\d{4})$", r"\1-\2-\3", phone)


def _walk(node, name: str) -> list:
    if isinstance(node, list):
        return [v for n in node for v in _walk(n, name)]
    if isinstance(node, dict):
        return ([node[name]] if isinstance(node.get(name), str) else []) + [v for n in node.values() for v in _walk(n, name)]
    return []


def _keys(node) -> list:
    return _walk(node, "key")


def _apis(node) -> set:
    return set(_walk(node, "api"))


def tell(call, state: str, reason: str = "") -> None:
    call("POST", "api/order-key/report", {"state": state, "reason": reason})


def show(head: str, do: list[str], say: str) -> int:
    print("이번 단계: " + head)
    login_sets._do(*do)
    login_sets._say(say)
    return EXIT_OK


NO_VALUE = "키·비밀번호를 채팅에 쓰게 하지 않는다. 도매꾹 키 화면을 대신 열거나 읽지 않는다."
STOP = "여기서 멈춘다. 스스로 되풀이하지 않는다."


def explain(state: str, reason: str = "") -> int:
    """도매꾹에서 읽은 단계를 회원에게 할 말로."""
    say = {
        "wait": "구매 권한을 신청했어요. 도매꾹이 영업일 3일 안에 심사해요. 결과는 도매꾹 알림과 메일로 와요. 승인되면 앱의 «자동 발주 준비»에서 [승인 확인]을 눌러 주세요.",
        "deny": f"도매꾹이 신청을 돌려보냈어요. 까닭: {reason or '도매꾹 화면에 적혀 있지 않아요'}. 도매꾹에서 [상세보기]를 누르면 고쳐서 다시 신청할 수 있어요. {APPLY_PAGE}",
        "full": f"도매꾹 키가 {KEY_LIMIT}개로 꽉 차서 새로 받을 수 없어요. 제가 지우지는 않아요. 키를 지우면 그 키의 권한도 함께 없어지니, 안 쓰는 키인지 확인하고 직접 정리해 주세요. {KEY_PAGE}",
        "login": "도매꾹 로그인이 필요해요. 도매꾹에서 본인 확인을 한 번 마친 뒤 앱에서 다시 눌러 주세요.",
        "other": "지금 도매꾹에 다른 아이디로 로그인돼 있어서 멈췄어요. 쓰는 사업자가 맞는지 확인해 주세요.",
        "contact": f"도매꾹 회원 정보의 이름이나 이메일을 읽지 못했어요. 도매꾹에서 직접 신청해 주세요. 연동대상은 쇼핑몰통합관리플랫폼, 연동서비스는 {SERVICE}, 권한은 구매용이에요. {KEY_PAGE}",
        "unknown": f"도매꾹이 평소와 다르게 답해서 멈췄어요. 신청이 들어갔는지 도매꾹에서 확인해 주세요. {APPLY_PAGE}",
    }[state]
    return show("도매꾹 발주 키", [STOP], say)


def need_agree(state: str, reason: str) -> int:
    first = f"지난 신청은 «{reason}» 때문에 돌아왔어요. " if reason else ""
    return show("도매꾹 발주 키 — 회원의 동의를 기다림", ["동의를 채팅으로 대신 받지 않는다. 앱의 단추만 동의다.", STOP],
                first + "앱의 톱니바퀴 설정에서 «자동 발주 준비»를 열고, 무엇에 동의하는지 읽은 뒤 [동의하고 신청]을 눌러 주세요.")


def save(now: dict, call, client=None, env=os.environ) -> int:
    """승인된 키를 맞는 사업자에 — 값은 보안 카드로 받아 환경변수로만 들어온다."""
    slot = login_sets.load()["now"] or login_sets.BASE
    name, key = login_sets.name(KEY_NAME, slot), env.get(KEY_NAME, "").strip()
    if not now["save"]:
        tell(call, "by_hand")
        return show("발주 키 저장", [NO_VALUE, STOP],
                    f"구매 권한이 승인됐어요. 도매꾹 {KEY_PAGE} 에서 [키 확인]으로 키를 복사한 뒤, 주문허브의 사업자 «도매꾹 키»에 붙여 넣고 저장해 주세요. {HUB_PAGE}")
    if not now["biz"]["id"]:
        return show("발주 키 저장", [STOP], "승인됐어요. 그런데 어느 사업자에 넣을지 아직 정해지지 않았어요. 앱 첫 화면에서 사업자를 먼저 연결해 주세요.")
    if not re.fullmatch(r"[0-9a-fA-F]{32}", key):
        return show("발주 키 받기", [NO_VALUE, f"보안(secret) 카드 하나로 키를 받아 금고 «이름 있는 비밀» `{name}` 에만 저장한다.",
                                    f'받으면 바로: {login_sets.prefix(slot)} {KEY_NAME}="${name}" {ME}'],
                    ("넣은 값이 키 모양이 아니에요. " if key else "구매 권한이 승인됐어요. ")
                    + f"도매꾹 {KEY_PAGE} 에서 {SERVICE} 줄의 [키 확인]을 누르고 비밀번호를 넣으면 키가 보여요. 그 키를 복사해 보안 카드에 붙여 넣어 주세요. 채팅에는 쓰지 마세요.")
    if client is None:
        follow_account()
        client = NyangamoClient(timeout=40)
    agree, body = now["agree"], {"biz_id": now["biz"]["id"], "domeme_id": login_id(), "order_key": key, "start": now["agree"]["auto"]}
    try:
        got = client.biz_order_key(**body)
        if got.get("result") == "need_password" and agree["password"] and login_password():
            got = client.biz_order_key(**body, password=login_password())
    except NyangamoError as exc:
        got = {"result": "by_hand" if exc.exit_code == EXIT_FEATURE_OFF else "temporary"}
    result = got.get("result") if got.get("result") in ("saved", "exists", "need_password", "confirm", "invalid", "by_hand") else "temporary"
    if result == "by_hand":
        return save({**now, "save": False}, call)
    result = "saved" if result == "exists" else result
    tell(call, result)
    biz = f"«{now['biz']['name']}»"
    if got["result"] == "exists":
        return show("발주 키가 이미 있음", [f"금고에서 `{name}` 이름 하나만 지운다. 다른 비밀은 건드리지 않는다."],
                    f"{biz} 사업자에는 이미 쓸 수 있는 발주 키가 있어서 그대로 두었어요. 다른 키로 바꾸려면 주문허브의 사업자 설정에서 바꿔 주세요. {HUB_PAGE}")
    if result == "saved":
        return show("발주 키 저장 끝", [f"금고에서 `{name}` 이름 하나만 지운다. 다른 비밀은 건드리지 않는다."],
                    f"{biz} 사업자에 발주 키를 저장했어요. 자동발주를 켜고 끄는 것은 주문허브에서 직접 하시면 돼요.")
    again = f'동의했다고 하면: {login_sets.prefix(slot)} {KEY_NAME}="${name}" {ME}'
    if result == "confirm":
        pending = got.get("pending")
        return show("발주 키 저장 — 자동 결제 동의를 기다림", ["동의를 채팅으로 대신 받지 않는다.", again],
                    f"{biz} 사업자는 자동발주가 켜져 있어요. 저장하면 새 주문부터 자동으로 결제됩니다." + (f" 지금 밀린 주문 {pending}건은 자동으로 결제되지 않아요." if isinstance(pending, int) and pending else "")
                    + " 괜찮으면 앱의 «자동 발주 준비»에서 그 칸을 켜 주세요. 켜지 않으면 저장하지 않아요.")
    if result == "need_password":
        return show("발주 키 저장 — 비밀번호 저장 동의를 기다림", ["비밀번호를 말없이 서버로 보내지 않는다. 동의를 채팅으로 대신 받지 않는다.", again],
                    f"{biz} 사업자로 발주하려면 도매매 비밀번호가 냥허브 서버에도 있어야 해요. 지금은 피클 금고에만 있어요. 괜찮으면 앱의 «자동 발주 준비»에서 비밀번호 저장 칸을 켜 주세요. 켜지 않으면 저장하지 않아요.")
    if result == "invalid":
        return show("발주 키 저장", [NO_VALUE, STOP], {
            "other_account": f"{biz} 사업자와 이 도매매 아이디가 서로 맞지 않아 저장하지 않았어요. 둘 중 하나가 이미 다른 쪽에 연결돼 있어요. 주문허브에서 사업자의 도매꾹 아이디를 확인해 주세요. {HUB_PAGE}",
            "full": f"냥허브에 넣어 둔 도매꾹 키가 10개로 꽉 차서 저장하지 못했어요. 주문허브에서 안 쓰는 키를 직접 정리해 주세요. {HUB_PAGE}",
        }.get(got.get("reason"), "도매꾹이 이 키를 받지 않았어요. 이 아이디로 받은 냥마드허브 키인지, 승인된 키인지, 도매매 비밀번호가 바뀌지 않았는지 확인하고 다시 넣어 주세요."))
    return show("발주 키 저장", [STOP], "지금은 저장하지 못했어요. 잠시 뒤 앱에서 다시 눌러 주세요.")


def run(call=app_call, desk=Desk, client=None, env=os.environ) -> int:
    now = call("GET", "api/order-key")
    if not now.get("ok"):
        print(f"막힌 까닭: {now.get('error') or '앱이 대답하지 않아요'}")
        return EXIT_NETWORK
    if not (login_id() and login_password()):
        print(f"이 말은 전하지 말고 바로 다시 실행한다: {login_sets.prefix()} {ME}")
        return EXIT_USAGE
    if now["state"] == "saved":
        return show("도매꾹 발주 키", [STOP], "발주 키는 이미 저장돼 있어요. 더 하실 일은 없어요.")
    try:
        dome = desk()
        bad = dome.enter()
        if bad:
            tell(call, bad)
            return explain(bad)
        got = dome.look()
        if got["state"] in ("none", "key"):
            if not now["agree"]["apply"]:
                tell(call, got["state"], got.get("reason", ""))
                return need_agree(got["state"], got.get("reason", ""))
            if not now["live"]:
                print("막힌 까닭: 실제 발급·신청은 아직 잠겨 있습니다. 아무것도 보내지 않았습니다.")
                return EXIT_USAGE
            try:
                bad = dome.apply(got["state"], now["phone"])
            except SpeedgoError:                       # 보냈는지 모른다 — 다시 보내지 않고 아래에서 읽어 본다
                bad = "unknown"
            if bad:
                seen = dome.look()
                got = seen if seen["state"] in ("wait", "approved") else {"state": bad}
            else:
                got = dome.look()
                got = got if got["state"] in ("wait", "approved") else {"state": "unknown"}
        tell(call, got["state"], got.get("reason", ""))
    except SpeedgoError as exc:
        state = "login" if exc.code == EXIT_AUTH else "temporary"
        tell(call, state)
        return explain("login") if state == "login" else show("도매꾹 발주 키", [STOP], "지금은 도매꾹에 연결하지 못했어요. 잠시 뒤 앱에서 다시 눌러 주세요.")
    return save(now, call, client, env) if got["state"] == "approved" else explain(got["state"], got.get("reason", ""))


if __name__ == "__main__":
    sys.exit(run())
