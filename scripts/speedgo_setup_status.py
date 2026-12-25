#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 «처음 세팅» 1단계 — 읽기 전용 상태 스크립트.

용도
- 냥아모 «스피드고 처음 세팅» 화면의 «연결 상태 카드»와
  «준비물 체크»에 그대로 실을 JSON 한 덩어리를 stdout 으로 낸다.
- 스피드고에 아무것도 쓰지 않는다. 마켓계정 저장·템플릿 등록·스위치 변경은 다음 단계 스크립트의 몫이다.

읽는 곳
1. GET  /market/mkt_setConfig.php            스위치 6개(`*Switch` checked) · 마켓 칸이 채워졌나(값은 내보내지 않음)
                                              · 도매매 API 키(`api_key`) 등록 여부 · `autoDel`
2. POST /ajax/ajax_sgoConnect.php            [상태체크] — 스위치가 켜지고 칸이 찬 마켓의 1번 계정만.
                                              저장된 칸 값을 그대로 실어 보낸다(화면 `connectStatus()` 와 같은 모양).
                                              `msg` 에 «연결성공» / «연동실패»(span 으로 싸여 올 수 있다).
                                              실패 이유는 `market2.message`(쿠팡 «Hmac key is expired.» → expired).
3. GET  /template/template_list.php?types=<m>                 템플릿 수(«템플릿목록 (총 N건)») + 폼의 드롭다운
   GET  /template/template_list.php?types=<m>&defaultSetSearch=Yes   대표 템플릿 수 · 행 체크박스 qq1 = 템플릿 번호
   GET  /template/template_list.php?types=<m>&no=<번호>            수정 화면(값이 채워진 폼) → 대표의 판매가요율
        `rate`·추가금액 `addPrice`·차감금액 `delPrice`. ⚠ `types` 를 빼면 스스 새 폼(기본값)이 온다(실측).
        드롭다운(출고지·반품지·정책)은 서버가 마켓 API 로 채운다 → 값 있는 option 수 = 배송정책 완료 판정.
        스스만 AJAX: POST /ajax/ajax_get_ss_address.php sstore=0 → bookList(주소록) 개수.
4. GET  /order/order_list.php                «도매꾹 e-money» 잔액(숫자).

마켓 상태 (설계 §4 다섯 가지)
- off            값이 있는데 스위치 꺼짐 — 실패와 구분한다(사용자가 꺼 둔 것). 상태체크를 보내지 않는다.
- not_connected  스위치도 칸도 빈 처음 연결 전(not_set_up), 칸이 비었거나(missing_fields)
                 상태체크 실패(expired · connect_failed · 잠깐 뒤 다시 볼 temporary·check_error).
- needs_human    연결은 됐는데 마켓 셀러센터에서 사람이 할 일이 남음 — 출고지·반품지·정책 드롭다운이 빔
                 (no_shipping_place · no_return_place · no_policy).
- waiting        연결·배송정책은 됐고 대표 템플릿만 없다(no_default_template) — 세팅 스크립트가 만들 차례.
- connected      스위치 켬 + 연결성공 + 배송정책 드롭다운 있음 + 대표 템플릿 있음.

지키는 선
- ⛔ 쓰기 요청 없음: 요청은 `_get`/`_post` 에서 허용 경로(READ_GET_PATHS·READ_POST_PATHS·로그인 4단계)만
  통과시키고, `mkt_marketIng.php`·`/template/action/*Ing.php`·`mode=setMarketInfo|setTemplate|templateDel`
  은 보내기 전에 막는다(SpeedgoError 종료코드 2). 물려받은 `delete()` 도 막았다.
- ⛔ 키·비번·쿠키·전화·주소 원문을 출력하지 않는다 — 칸은 «채워짐/모양 맞음»만, 드롭다운은 개수만.
  판매자 식별값(로그인 ID·업체/거래처 코드) 하나만 앞뒤 일부를 남기고 가려 `seller_id` 로 낸다(어느 계정인지 알아보기용).
  출력 직전에 폼에서 읽은 값이 섞였는지 한 번 더 검사하고, 섞였으면 그 자리를 가린다.
- 로그인은 `speedgo_mybox_delete.py` 의 `Speedgo.login()`(4단계)·세션 캐시를 그대로 물려받는다.

자격증명 — `DOMEGGOOK_ID` / `DOMEGGOOK_PW` 환경변수(삭제 스크립트와 같음). 세션 캐시가 살아 있으면 로그인하지 않는다.

쓰는 법
    DOMEGGOOK_ID=… DOMEGGOOK_PW="$DOMEGGOOK_PW" python3 scripts/speedgo_setup_status.py
    python3 scripts/speedgo_setup_status.py --no-connect-check     # [상태체크] 생략(마켓 API 안 부름)
    python3 scripts/speedgo_setup_status.py --from-dir <폴더>      # 저장해 둔 페이지로만 판정(네트워크 없음)
        폴더 파일 이름: mkt_setConfig.html · template_<types>.html · template_<types>_default.html
                        · template_<types>_edit.html(대표 수정 화면) · order_list.html · connect_<ss|cp|es|lo|iac|gmkt>.json · ss_address.json

출력(JSON, stdout) — 모양
    {"ok":true, "domeme_api_key":{"filled":true,"shape_ok":true}, "emoney":14988, "auto_delete":"1",
     "markets":[{"market":"smartstore","label":"스마트스토어","switch":true,"status":"connected",
                 "reason":null,"reason_text":"","accounts_filled":1,"account_slots":[1],
                 "fields":{"apiSellerId":{"filled":true,"shape_ok":true},…},
                 "connect":{"checked":true,"ok":true},
                 "seller_id":"nc*********45",
                 "templates":{"count":9,"default_count":1,"default":{"rate":2.0,"add_price":1000,"del_price":0,"discount":5,"free":false}},
                 "dropdowns":{"shipping":3,"return":3}}, …],
     "summary":{"connected":4,"needs_human":0,"waiting":0,"off":1,"not_connected":1}}

종료코드
    0  읽기 끝(마켓 상태가 무엇이든)
    2  사용법 오류 · 자격증명 없음 · 막힌 쓰기 요청 시도
    3  연결·응답 실패(예상 밖 HTML)
    4  로그인 필요/실패(본인확인 요구 · 세션 만료)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from html.parser import HTMLParser
from typing import Callable
from urllib.parse import parse_qs, urlparse

# 같은 폴더의 삭제 스크립트에서 로그인·세션·오류 타입을 그대로 가져다 쓴다(중복 구현 방지).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from speedgo_mybox_delete import (  # noqa: E402  (경로 설정 뒤 import)
    AJAX_LOGIN_PATH,
    DEFAULT_JS_LOGIN,
    DEFAULT_LOGIN,
    DEFAULT_SESSION_CACHE,
    login_id,
    DEFAULT_SPEEDGO,
    EXIT_AUTH,
    EXIT_NETWORK,
    EXIT_OK,
    EXIT_USAGE,
    LOGIN_FORM_PATH,
    LOGIN_POST_PATH,
    Speedgo,
    SpeedgoError,
)

# ---- 확인된 상수 (실측) ----------------------------------
CONFIG_PATH = "/market/mkt_setConfig.php"
CONNECT_PATH = "/ajax/ajax_sgoConnect.php"
SS_ADDRESS_PATH = "/ajax/ajax_get_ss_address.php"
TEMPLATE_LIST_PATH = "/template/template_list.php"
ORDER_LIST_PATH = "/order/order_list.php"
JS_LOGIN_PATH = urlparse(DEFAULT_JS_LOGIN).path

# 허용 목록 — 이 밖의 요청은 보내기 전에 막는다.
DOMEGGOOK = "https://mobile.domeggook.com"
ISSUED_PAGE_PATH = "/openAPI/management"          # 도매꾹 «OPEN API 키 관리»
ISSUED_LIST_PATH = "/api/v1/key/management"      # 그 화면의 발급내역(응답에 키가 그대로 실려 온다 — 개수만 세고 꺼내거나 찍지 않는다) · ⛔ 같은 주소의 POST 는 새 발급이라 보내지 않는다
READ_GET_PATHS = frozenset({"/", LOGIN_FORM_PATH, JS_LOGIN_PATH, CONFIG_PATH,
                            TEMPLATE_LIST_PATH, ORDER_LIST_PATH, ISSUED_PAGE_PATH, ISSUED_LIST_PATH})
READ_POST_PATHS = frozenset({LOGIN_POST_PATH, AJAX_LOGIN_PATH, CONNECT_PATH, SS_ADDRESS_PATH})
RETRY_POST_PATHS = frozenset({CONNECT_PATH, SS_ADDRESS_PATH})
LOGIN_MODES = {LOGIN_POST_PATH: "mongoLogin", AJAX_LOGIN_PATH: "login"}
FORBIDDEN_PATH_RE = re.compile(r"(mkt_marketIng\.php|/template/action/|Ing\.php$)")
FORBIDDEN_MODES = frozenset({"setMarketInfo", "setTemplate", "templateDel", "deleteItem",
                             "editProduct"})

STATUSES = ("connected", "needs_human", "waiting", "off", "not_connected")

_HEX = r"[0-9a-f]"
# market: 표시 이름 · 스위치 · 1번 계정 칸(모양) · 상태체크 market 값 · 템플릿 types · 드롭다운
MARKETS: list[dict] = [
    {"key": "smartstore", "seller": "apiSellerId", "label": "스마트스토어", "switch": "ssSwitch", "connect": "ss_1",
     "fields": {"ssShopID": r".+", "apiSellerId": r"ncp_[0-9A-Za-z_]+", "sstoreID": r"[0-9A-Za-z_.\-]+"},
     "connect_fields": ["apiSellerId"], "slots": ["apiSellerId", "apiSellerId2", "apiSellerId3",
                                                  "apiSellerId4", "apiSellerId5"],
     "dropdowns": {}},
    {"key": "coupang", "seller": "cpVendorUserId", "label": "쿠팡", "switch": "cpSwitch", "connect": "cp_1",
     "fields": {"cpVendorId": r"A\d{8}",
                "cpAccessKey": rf"{_HEX}{{8}}-{_HEX}{{4}}-{_HEX}{{4}}-{_HEX}{{4}}-{_HEX}{{12}}",
                "cpSecretKey": rf"{_HEX}{{40}}", "cpVendorUserId": r".+"},
     "connect_fields": ["cpVendorId", "cpAccessKey", "cpSecretKey", "cpVendorUserId"],
     "slots": ["cpVendorId", "cpVendorId2", "cpVendorId3", "cpVendorId4"],
     "dropdowns": {"shipping": "outboundShippingPlaceCode", "return": "returnCenterCode"}},
    {"key": "elevenst", "seller": "esUserId", "label": "11번가", "switch": "esSwitch", "connect": "es_1",
     "fields": {"esUserId": r".+", "esApiKey": rf"{_HEX}{{32}}"},
     "connect_fields": ["esUserId", "esApiKey"],
     "slots": ["esUserId", "esUserId2", "esUserId3", "esUserId4"],
     "dropdowns": {"shipping": "outboundShippingPlaceCode", "return": "returnCenterCode",
                   "policy": "dlvSendCloseTmpltNo"}},
    {"key": "gmkt", "seller": "gmarketId", "label": "G마켓", "switch": "gmktSwitch", "connect": "gmkt_1",
     "fields": {"gmarketId": r".+"}, "connect_fields": ["gmarketId"], "extra": {"marketType": "Gmkt"},
     "slots": ["gmarketId", "gmarketId2", "gmarketId3", "gmarketId4"],
     "dropdowns": {"shipping": "outboundShippingPlaceCode", "return": "returnCenterCode",
                   "policy": "whoutShppcstId"}},
    {"key": "iac", "seller": "auctionId", "label": "옥션", "switch": "iacSwitch", "connect": "iac_1",
     "fields": {"auctionId": r".+"}, "connect_fields": ["auctionId"], "extra": {"marketType": "Iac"},
     "slots": ["auctionId", "auctionId2", "auctionId3", "auctionId4"],
     "dropdowns": {"shipping": "outboundShippingPlaceCode", "return": "returnCenterCode",
                   "policy": "whoutShppcstId"}},
    {"key": "lotteon", "seller": "loTrNo", "label": "롯데ON", "switch": "loSwitch", "connect": "lo",
     "fields": {"loTrNo": r"LO\d{8}", "loAdminAppKey": r"[0-9a-z]{56}"},
     "connect_fields": ["loTrNo", "loAdminAppKey"], "slots": ["loTrNo"],
     "dropdowns": {"shipping": "outboundShippingPlaceCode", "return": "returnCenterCode",
                   "policy": "dvCstPolNo"}},
]
CONNECT_FILE_KEY = {"smartstore": "ss", "coupang": "cp", "elevenst": "es", "gmkt": "gmkt",
                    "iac": "iac", "lotteon": "lo"}

REASON_TEXT = {
    "switch_off": "스위치가 꺼져 있어요(다시 켜지 않아요)",
    "not_set_up": "아직 연결하지 않았어요",
    "missing_fields": "계정 칸이 비어 있어요",
    "expired": "마켓 API 키가 만료됐어요 — 마켓에서 새로 발급해야 해요",
    "connect_failed": "상태체크 연동실패",
    "temporary": "마켓이 지금 응답하지 않아요(잠시 뒤 다시)",
    "check_error": "상태체크 응답을 읽지 못했어요",
    "not_checked": "상태체크를 하지 않았어요",
    "no_shipping_place": "마켓에 출고지가 없어요",
    "no_return_place": "마켓에 반품지가 없어요",
    "no_policy": "마켓 배송 정책(템플릿)이 없어요",
    "no_default_template": "대표 템플릿이 아직 없어요",
}
POLICY_TEXT = {"elevenst": "11번가 발송예정일 템플릿이 없어요(셀러오피스)",
               "lotteon": "롯데ON 배송비 정책이 없어요",
               "gmkt": "ESM 발송정책이 없어요", "iac": "ESM 발송정책이 없어요"}


# ---- HTML 해석 (순수 함수 — 실데이터·가짜 서버 모두 같은 함수로 판정) ----------
class _FormReader(HTMLParser):
    """input/textarea/select 를 이름별로 모은다. 값은 이 모듈 안에서만 쓴다(출력 금지)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inputs: dict[str, list[dict]] = {}
        self.selects: dict[str, list[str]] = {}   # name -> option value 목록
        self._select: str | None = None

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag == "input" and a.get("name"):
            self.inputs.setdefault(a["name"], []).append(a)
        elif tag == "select" and a.get("name"):
            self._select = a["name"]
            self.selects.setdefault(self._select, [])
        elif tag == "option" and self._select is not None:
            self.selects[self._select].append(a.get("value", ""))

    def handle_endtag(self, tag):
        if tag == "select":
            self._select = None


def read_form(html: str) -> _FormReader:
    p = _FormReader()
    p.feed(html)
    p.close()
    return p


def has_config_form(html: str) -> bool:
    return bool(re.search(r'id=["\']mkForm["\']', html)) and 'name="api_key"' in html.replace("'", '"')


def looks_logged_out(html: str) -> bool:
    return ("로그인후 이용하세요" in html) or ("mem_formLogin.php" in html and "로그아웃" not in html)


def text_value(form: _FormReader, name: str) -> str:
    for a in form.inputs.get(name, []):
        if (a.get("type") or "text").lower() in ("text", "password", "hidden", "tel", "number", ""):
            return (a.get("value") or "").strip()
    return ""


def is_checked(form: _FormReader, name: str) -> bool:
    return any("checked" in a for a in form.inputs.get(name, []))


def radio_value(form: _FormReader, name: str) -> str | None:
    for a in form.inputs.get(name, []):
        if "checked" in a:
            return a.get("value")
    return None


def parse_config(html: str) -> dict:
    """마켓계정관리 페이지 → 스위치·칸 채움·모양. 반환값의 `_values` 는 상태체크용 내부 값(출력 금지)."""
    form = read_form(html)
    api_key = text_value(form, "api_key")
    out = {"domeme_api_key": {"filled": bool(api_key),
                              "shape_ok": bool(re.fullmatch(rf"{_HEX}{{32}}", api_key)) if api_key else None},
           "auto_delete": radio_value(form, "autoDel"), "markets": {}, "_values": {}}
    for m in MARKETS:
        fields = {}
        for name, pattern in m["fields"].items():
            v = text_value(form, name)
            out["_values"][name] = v
            fields[name] = {"filled": bool(v),
                            "shape_ok": bool(re.fullmatch(pattern, v)) if v else None}
        for name in [*m["slots"], *(["ssShopID%d" % n for n in range(2, 6)] if m["key"] == "smartstore" else [])]:      # 둘째부터의 계정 — 어느 상점들인지 보일 때만 쓴다
            if name not in out["_values"] and text_value(form, name):
                out["_values"][name] = text_value(form, name)
        out["markets"][m["key"]] = {
            "switch": is_checked(form, m["switch"]),
            "fields": fields,
            "account_slots": [n for n, s in enumerate(m["slots"], 1) if text_value(form, s)],
        }
    return out


_TPL_TOTAL_RE = re.compile(r"템플릿목록\s*(?:</[^>]+>\s*)*(?:<[^>]+>\s*)*\(\s*총\s*([\d,]+)\s*건", re.S)


def parse_template_total(html: str) -> int | None:
    m = _TPL_TOTAL_RE.search(html)
    return int(m.group(1).replace(",", "")) if m else None


def count_choices(html: str, select_name: str) -> int | None:
    """그 select 의 «값 있는» option 수. select 가 아예 없으면 None."""
    form = read_form(html)
    if select_name not in form.selects:
        return None
    return sum(1 for v in form.selects[select_name] if (v or "").strip())


def mask_id(value: str) -> str:
    """판매자 식별값을 앞뒤 일부만 남기고 가린다 — 4자 미만은 첫 글자만."""
    v = (value or "").strip()
    if not v:
        return ""
    if len(v) < 4:
        return v[0] + "*" * (len(v) - 1)
    keep = min(3, max(1, len(v) // 4))
    return v[:keep] + "*" * (len(v) - 2 * keep) + v[-keep:]


def parse_default_no(html: str) -> str | None:
    """대표 템플릿 목록(defaultSetSearch=Yes) → 첫 행의 템플릿 번호(qq1)."""
    for a in read_form(html).inputs.get("qq1", []):
        v = (a.get("value") or "").strip()
        if v.isdigit():
            return v
    return None


def _num(text: str, cast):
    try:
        return cast(text)
    except (TypeError, ValueError):
        return None


def parse_template_values(html: str) -> dict | None:
    """대표 템플릿 수정 화면 → {rate, add_price, del_price, discount(%), free(배송비를 판매가에 넣나)}. 대표 체크가 없으면(엉뚱한 폼) None."""
    form = read_form(html)
    if not is_checked(form, "defaultSet"):
        return None
    rate = _num(text_value(form, "rate"), float)
    if rate is None:
        return None
    add = _num(text_value(form, "addPrice") or "0", float)
    dele = _num(text_value(form, "delPrice") or "0", float)
    return {"rate": round(rate, 2), "add_price": int(add) if add is not None else None,
            "del_price": int(dele) if dele is not None else None,
            "free": is_checked(form, "freeDelivery"), "discount": _num(text_value(form, "sellerDiscount"), float)}         # 칸이 없거나 비면 모름 — 0% 로 치지 않는다


def parse_emoney(html: str) -> int | None:
    m = re.search(r'class="cont_text1 red1[^"]*"[^>]*>\s*(?:<img[^>]*>\s*)?([\d,]+)\s*<span[^>]*>\s*원', html)
    return int(m.group(1).replace(",", "")) if m else None


def _strip_tags(s: str) -> str:
    return re.sub(r"<[^>]+>", "", s or "").strip()


_TOKEN_RE = re.compile(r"[0-9A-Za-z_\-]{16,}")
_TEMPORARY_RE = re.compile(r"timed? ?out|시간 ?초과|점검 ?(?:중|시간)|(?:시스템|서버|정기) ?점검|잠시 ?(?:후|뒤)|요청 ?한도"
                           r"|too many requests|(?:service|temporarily) unavailable|maintenance|bad gateway|internal server error"
                           r"|connection (?:refused|reset)|네트워크 ?오류|(?:HTTP|status|code)\W{0,3}(?:429|5\d\d)\b", re.I)


def parse_connect(payload) -> dict:
    """상태체크 응답 → {ok, reason, detail}. detail 은 마켓 오류 문구 한 줄(긴 토큰은 가림)."""
    if not isinstance(payload, dict) or "msg" not in payload:
        return {"ok": False, "reason": "check_error", "detail": ""}
    msg = _strip_tags(str(payload.get("msg") or ""))
    if "연결성공" in msg:
        return {"ok": True, "reason": None, "detail": ""}
    m2 = payload.get("market2")
    raw = ""
    if isinstance(m2, dict):
        raw = str(m2.get("message") or m2.get("returnMessage") or m2.get("resultMessage") or "")
    elif isinstance(m2, str):
        raw = m2
    detail = _TOKEN_RE.sub("…", _strip_tags(raw))[:80]
    reason = "expired" if "expired" in raw.lower() or "만료" in raw \
        else "temporary" if _TEMPORARY_RE.search(msg + " " + raw) else "connect_failed"
    return {"ok": False, "reason": reason, "detail": detail}


def parse_ss_address(payload) -> int | None:
    if not isinstance(payload, dict) or (payload.get("status") or "") != "success":
        return None
    book = payload.get("bookList")
    if isinstance(book, dict):
        return len(book)
    if isinstance(book, list):
        return len(book)
    return 0


# ---- 판정 -------------------------------------------------------------------
def turned_off(cfg_m: dict) -> bool:
    """사용자가 꺼 둔 마켓인가 — 값이 있는데 꺼져 있을 때만. 전부 비어 있으면 아직 세팅하지 않은 마켓이다."""
    return not cfg_m["switch"] and (bool(cfg_m["account_slots"]) or any(f["filled"] for f in cfg_m["fields"].values()))


def decide(m: dict, cfg_m: dict, connect: dict | None, templates: dict, dropdowns: dict) -> tuple[str, str | None, str]:
    key = m["key"]
    if turned_off(cfg_m):
        return "off", "switch_off", REASON_TEXT["switch_off"]
    if not cfg_m["switch"]:
        return "not_connected", "not_set_up", REASON_TEXT["not_set_up"]
    missing = [n for n, f in cfg_m["fields"].items() if not f["filled"]]
    if missing:
        return "not_connected", "missing_fields", REASON_TEXT["missing_fields"] + f"({', '.join(missing)})"
    if connect is None:
        return "not_connected", "not_checked", REASON_TEXT["not_checked"]
    if not connect["ok"]:
        text = REASON_TEXT.get(connect["reason"], REASON_TEXT["connect_failed"])
        if connect.get("detail") and connect["reason"] != "expired":
            text += f" — {connect['detail']}"
        return "not_connected", connect["reason"], text
    for slot, reason in (("shipping", "no_shipping_place"), ("return", "no_return_place"),
                         ("policy", "no_policy")):
        if slot in dropdowns and not dropdowns[slot]:
            return "needs_human", reason, POLICY_TEXT.get(key, REASON_TEXT[reason]) if slot == "policy" \
                else REASON_TEXT[reason]
    if not templates.get("default_count"):
        return "waiting", "no_default_template", REASON_TEXT["no_default_template"]
    return "connected", None, ""


def build_status(pages: dict) -> dict:
    """읽어 온 페이지들 → 출력 JSON. pages 키: config · template:<m> · template_default:<m>
    · connect:<m>(dict 또는 None) · ss_address(dict 또는 None) · order_list."""
    cfg = parse_config(pages["config"])
    markets = []
    for m in MARKETS:
        key = m["key"]
        cfg_m = cfg["markets"][key]
        tpl_html = pages.get(f"template:{key}") or ""
        tpl_def = pages.get(f"template_default:{key}") or ""
        tpl_edit = pages.get(f"template_edit:{key}") or ""
        templates = {"count": parse_template_total(tpl_html) if tpl_html else None,
                     "default_count": parse_template_total(tpl_def) if tpl_def else None,
                     "default": parse_template_values(tpl_edit) if tpl_edit else None}
        dropdowns: dict[str, int | None] = {}
        if key == "smartstore":
            if f"ss_address" in pages and pages["ss_address"] is not None:
                n = parse_ss_address(pages["ss_address"])
                dropdowns = {"shipping": n, "return": n}
        else:
            for slot, name in m["dropdowns"].items():
                dropdowns[slot] = count_choices(tpl_html, name) if tpl_html else None
        raw_connect = pages.get(f"connect:{key}")
        connect = parse_connect(raw_connect) if raw_connect is not None else None
        status, reason, text = decide(m, cfg_m, connect, templates,
                                      {k: v for k, v in dropdowns.items() if v is not None})
        markets.append({
            "market": key, "label": m["label"], "switch": cfg_m["switch"], "status": status,
            "reason": reason, "reason_text": text, "accounts_filled": len(cfg_m["account_slots"]),
            "account_slots": cfg_m["account_slots"],
            "seller_id": mask_id(cfg["_values"].get(m["seller"], "")),
            "fields": cfg_m["fields"],
            "connect": {"checked": connect is not None,
                        "ok": connect["ok"] if connect is not None else None},
            "templates": templates, "dropdowns": dropdowns,
        })
    summary = {s: sum(1 for x in markets if x["status"] == s) for s in STATUSES}
    order_html = pages.get("order_list") or ""
    out = {"ok": True, "domeme_api_key": cfg["domeme_api_key"],
           "emoney": parse_emoney(order_html) if order_html else None,
           "auto_delete": cfg["auto_delete"], "markets": markets, "summary": summary}
    return scrub(out, cfg["_values"])


def scrub(out: dict, secrets: dict) -> dict:
    """출력에 폼 값(키·아이디)이 섞였으면 그 자리를 가린다 — 마지막 안전망."""
    text = json.dumps(out, ensure_ascii=False)
    leaked = False
    for v in sorted({v for v in secrets.values() if v and len(v) >= 4}, key=len, reverse=True):
        enc = json.dumps(v, ensure_ascii=False)[1:-1]
        if enc in text:
            text = text.replace(enc, "[가림]")
            leaked = True
    res = json.loads(text)
    if leaked:
        res["scrubbed"] = True
    return res


# ---- 읽기 전용 클라이언트 ------------------------------------------------------
class StatusReader(Speedgo):
    """삭제 스크립트의 로그인·세션을 물려받고, 허용된 읽기 요청만 보낸다."""

    retry_wait = 2.0

    @staticmethod
    def _guard(method: str, url: str, data=None, params=None) -> None:
        path = urlparse(url).path or "/"
        allowed = READ_GET_PATHS if method == "GET" else READ_POST_PATHS
        if FORBIDDEN_PATH_RE.search(path) and path not in LOGIN_MODES:
            raise SpeedgoError(EXIT_USAGE, f"쓰기 요청은 이 스크립트에서 막혀 있습니다: {method} {path}")
        if path not in allowed:
            raise SpeedgoError(EXIT_USAGE, f"허용 목록에 없는 요청입니다: {method} {path}")
        modes = set()
        for src in (data, params):
            if isinstance(src, dict):
                if "mode" in src:
                    modes.add(str(src["mode"]))
            elif isinstance(src, (list, tuple)):
                modes.update(str(v) for k, v in src if k == "mode")
        for v in parse_qs(urlparse(url).query).get("mode", []):
            modes.add(v)
        if modes & FORBIDDEN_MODES:
            raise SpeedgoError(EXIT_USAGE, f"쓰기 mode 는 이 스크립트에서 막혀 있습니다: {sorted(modes)}")
        if modes and LOGIN_MODES.get(path) not in modes:
            raise SpeedgoError(EXIT_USAGE, f"허용되지 않은 mode 입니다: {method} {path} {sorted(modes)}")

    def _read(self, send):
        """읽기 요청 — 연결이 한 번 끊긴 것이면 잠깐 뒤 한 번만 다시 보낸다."""
        try:
            return send()
        except SpeedgoError as exc:
            if exc.code != EXIT_NETWORK:
                raise
            time.sleep(self.retry_wait)
            return send()

    def _get(self, url, **kw):
        self._guard("GET", url, params=kw.get("params"))
        return self._read(lambda: super(StatusReader, self)._get(url, **kw))

    def _post(self, url, data, **kw):
        self._guard("POST", url, data=data)
        send = lambda: super(StatusReader, self)._post(url, data, **kw)
        return self._read(send) if urlparse(url).path in RETRY_POST_PATHS else send()      # 로그인·저장은 다시 보내지 않는다

    def delete(self, *a, **kw):  # noqa: D401 — 물려받은 쓰기 기능을 막는다
        raise SpeedgoError(EXIT_USAGE, "이 스크립트는 읽기 전용입니다(삭제 없음).")

    # --- 읽기 -------------------------------------------------------------
    def _html(self, url: str, what: str, params: dict | None = None) -> str:
        r = self._get(url, params=params)
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"{what} 응답 {r.status_code}")
        r.encoding = "utf-8"
        if looks_logged_out(r.text):
            raise SpeedgoError(EXIT_AUTH, f"{what}이(가) 로그아웃 상태로 응답했습니다.")
        return r.text

    def issued_keys(self) -> int | None:
        """도매꾹에서 이미 발급받은 키가 몇 개인지만. 볼 수 없으면(로그인이 안 이어짐·모양이 다름) None — 없다고 하지 않는다."""
        try:
            page = self._get(DOMEGGOOK + ISSUED_PAGE_PATH).text
            ids = {n: re.search(rf"""\b{n}["']?\s*[:=]\s*["']([^"'<>]{{1,300}})["']""", page) for n in ("cId", "sId")}
            if not all(ids.values()):
                return None
            got = self._get(DOMEGGOOK + ISSUED_LIST_PATH, params={n: m.group(1) for n, m in ids.items()},
                            headers={"X-Requested-With": "XMLHttpRequest"}).json()
            return len(got["data"]) if got.get("result") in (True, "true") and isinstance(got.get("data"), list) else None
        except (SpeedgoError, ValueError, KeyError, AttributeError):
            return None

    def config_page(self) -> str:
        html = self._html(self.speedgo + CONFIG_PATH, "마켓계정관리")
        if not has_config_form(html):
            raise SpeedgoError(EXIT_NETWORK, "마켓계정관리 폼을 찾지 못했습니다(예상 밖 HTML).")
        return html

    def config_with_login(self) -> str:
        """마켓계정관리를 연다. 로그아웃이면 한 번 로그인하고 다시 연다(재시도는 이 한 번뿐)."""
        try:
            return self.config_page()
        except SpeedgoError as exc:
            if exc.code != EXIT_AUTH:
                raise
        self.login()
        return self.config_page()

    def template_page(self, types: str, default_only: bool = False) -> str:
        params = {"types": types}
        if default_only:
            params["defaultSetSearch"] = "Yes"
        return self._html(self.speedgo + TEMPLATE_LIST_PATH, f"템플릿관리({types})", params=params)

    def template_list(self, types: str, page: int) -> str:
        return self._html(self.speedgo + TEMPLATE_LIST_PATH, f"템플릿관리({types})", params={"types": types, "pagenum": page})

    def template_edit(self, types: str, no: str) -> str:
        return self._html(self.speedgo + TEMPLATE_LIST_PATH, f"대표 템플릿({types})",
                          params={"types": types, "no": no})

    def order_page(self) -> str:
        return self._html(self.speedgo + ORDER_LIST_PATH, "주문관리")

    def _ajax(self, path: str, data: dict):
        r = self._post(self.speedgo + path, data=data,
                       headers={"Referer": self.speedgo + CONFIG_PATH,
                                "X-Requested-With": "XMLHttpRequest"})
        if r.status_code >= 400:
            return {}
        r.encoding = "utf-8"
        if looks_logged_out(r.text):
            raise SpeedgoError(EXIT_AUTH, "상태체크가 로그아웃 상태로 응답했습니다.")
        try:
            return r.json()
        except ValueError:
            return {}

    def connect_check(self, m: dict, values: dict) -> dict:
        data = {"market": m["connect"]}
        data.update(m.get("extra") or {})
        for name in m["connect_fields"]:
            data[name] = values.get(name, "")
        if m["key"] == "smartstore":
            data["sstore"] = "0"
        return self._ajax(CONNECT_PATH, data)

    def ss_address(self) -> dict:
        return self._ajax(SS_ADDRESS_PATH, {"sstore": "0"})


def collect(reader: StatusReader, connect_check: bool = True,
            log: Callable[[str], None] = lambda s: print(s, file=sys.stderr)) -> dict:
    pages: dict = {"config": reader.config_with_login()}
    cfg = parse_config(pages["config"])
    for m in MARKETS:
        key = m["key"]
        cfg_m = cfg["markets"][key]
        pages[f"template:{key}"] = reader.template_page(key)
        pages[f"template_default:{key}"] = reader.template_page(key, default_only=True)
        no = parse_default_no(pages[f"template_default:{key}"])
        if no:
            pages[f"template_edit:{key}"] = reader.template_edit(key, no)
        filled = all(f["filled"] for f in cfg_m["fields"].values())
        if connect_check and cfg_m["switch"] and filled:
            log(f"· {m['label']} 상태체크")
            pages[f"connect:{key}"] = reader.connect_check(m, cfg["_values"])
            if key == "smartstore" and parse_connect(pages[f"connect:{key}"])["ok"]:
                pages["ss_address"] = reader.ss_address()
    pages["order_list"] = reader.order_page()
    return pages


def load_dir(path: str) -> dict:
    def rd(name):
        p = os.path.join(path, name)
        if not os.path.exists(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    def rj(name):
        t = rd(name)
        if t is None:
            return None
        try:
            return json.loads(t)
        except ValueError:
            return {}

    config = rd("mkt_setConfig.html")
    if config is None:
        raise SpeedgoError(EXIT_USAGE, "폴더에 mkt_setConfig.html 이 없습니다.")
    pages: dict = {"config": config, "order_list": rd("order_list.html"),
                   "ss_address": rj("ss_address.json")}
    for m in MARKETS:
        key = m["key"]
        pages[f"template:{key}"] = rd(f"template_{key}.html")
        pages[f"template_default:{key}"] = rd(f"template_{key}_default.html")
        pages[f"template_edit:{key}"] = rd(f"template_{key}_edit.html")
        c = rj(f"connect_{CONNECT_FILE_KEY[key]}.json")
        if c is not None:
            pages[f"connect:{key}"] = c
    return pages


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="스피드고 «처음 세팅» 읽기 전용 상태(JSON)")
    parser.add_argument("--no-connect-check", action="store_true",
                        help="[상태체크](ajax_sgoConnect)를 보내지 않는다")
    parser.add_argument("--from-dir", help="저장해 둔 페이지 폴더로만 판정(네트워크 없음)")
    parser.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    parser.add_argument("--login-base", default=DEFAULT_LOGIN)
    parser.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
    parser.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    parser.add_argument("--no-session-cache", action="store_true")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):   # JSON 은 UTF-8 로(윈도 cp949 콘솔에서도 같은 바이트)
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        if args.from_dir:
            pages = load_dir(args.from_dir)
        else:
            reader = StatusReader(speedgo_base=args.speedgo_base, login_base=args.login_base,
                                  session_cache=None if args.no_session_cache else args.session_cache,
                                  js_login_url=args.js_login_url)
            if login_id():
                reader.require_own()
            pages = collect(reader, connect_check=not args.no_connect_check)
        out = build_status(pages)
        if login_id() and not args.from_dir:
            out["domeme_id"] = login_id()             # 앱이 이 아이디로 냥허브 사업자를 맞춘다(비밀번호는 싣지 않는다)
    except SpeedgoError as exc:
        print(exc.message, file=sys.stderr)
        print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code
    print(json.dumps(out, ensure_ascii=False))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
