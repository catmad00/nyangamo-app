#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 «처음 세팅» 2단계 — 쓰기 스크립트(마켓계정 저장 · 대표 템플릿 등록).

🔴 미확인 → 첫 `--apply` 는 사용자 확인 뒤.
   저장 응답 모양 · 안 보낸 칸을 서버가 비우는지 · 대표 지정 시 기존 대표가 풀리는지 ·
   쿠팡 `prepareCoupangTemplateIdentity()` hidden 값은 아직 모른다.
   그래서 추측으로 채우지 않는다: 응답이 예상 밖이거나 저장 뒤 다시 읽은 값이 보낸 값과 다르면
   `needs_ai` 로 멈추고, 쿠팡 템플릿은 항상 `needs_ai`(identity 규칙을 폼 JS 로 확인하기 전까지).

하위 명령
- market-save      GET /market/mkt_setConfig.php 로 form#mkForm 전체를 브라우저가 보낼 모양 그대로 읽고,
                   입력으로 받은 칸만 고쳐 POST /market/mkt_marketIng.php 로 «전체» 재전송한다
                   (체크 안 된 스위치·범위 밖 마켓 칸까지 읽은 그대로). 바꾸는 마켓은 먼저
                   POST /ajax/ajax_sgoConnect.php [상태체크]를 «새 값»으로 보내 통과해야 저장에 넣는다.
                   ⛔ 꺼둔 마켓(스위치 꺼짐 + 칸에 값 있음)은 다시 켜지 않는다 → status off.
                   스위치 꺼짐 + 칸이 전부 빈 마켓(처음 연결)은 새 값과 함께 스위치를 켠다.
- template-rate    이미 있는 대표 템플릿의 판매가요율·추가금만 미니앱 값으로 고친다(«배수 반영»).
                   대표 목록(defaultSetSearch=Yes)의 qq1 번호 → GET template_list.php?types=<m>&no=<번호>
                   (값이 채워진 수정 폼 · `no` hidden 에 번호) → 그 폼 전체를 브라우저처럼 읽어
                   rate·addPrice·delPrice(=0)만 바꿔 같은 POST /template/action/<types>Ing.php (mode=setTemplate).
                   op_rate 는 원래 rate 와 같았을 때만 따라 바꾸고, 템플릿명은 우리가 지은 이름(«[냥아모] 기본 · 2.1배», 옛 판 «2.1 / 6% / +1000 / …»)일
                   때만 새 값으로 바꾼다. 저장 뒤 다시 읽어 바꾼 칸 = 새 값 · 나머지 칸 = 그대로 를 확인(아니면 needs_ai).
                   (실측: 화면 [수정] = Save() 검사 뒤 같은 폼 submit · 쿠팡은 identity 미확인이라 needs_ai)
- template-create  마켓마다 대표 템플릿이 없으면 form#checkPostSave 를 GET 해 기본값으로 채우고
                   POST /template/action/<types>Ing.php (defaultSet=1). 이미 대표가 있으면 건너뜀(멱등).
                   대표는 없지만 회원이 만든 템플릿이 있으면 만들지 않고 needs_ai(choose_default).
                   rate = 스스 입력값, 나머지 5마켓 = 스스+0.1 · op_rate = rate · addPrice 6마켓 공통 (markets 객체면 마켓별 값).
                   출고지·반품지·정책 드롭다운은 첫 유효 option — 없으면 needs_ai(사람이 셀러센터에서 만들 것).

입력(JSON 파일 또는 `-` = stdin — 키 원문은 여기로만 들어오고 출력·로그·파일에 남기지 않는다)
  market-save:     {"api_key": "<32hex · 없어도 됨>",
                    "markets": {"coupang": {"cpVendorId": "...", "cpAccessKey": "...",
                                            "cpSecretKey": "...", "cpVendorUserId": "..."}, ...}}
                   마켓별 칸 이름은 1번 계정 칸(speedgo_setup_status.MARKETS[*].fields)만 받는다.
  template-rate:   {"markets": {"elevenst": {"rate": 2.0, "add_price": 1000}, ...}}
                   (api/setup/status 의 effective 에서 바꿀 마켓만 — 마켓마다 rate·add_price 둘 다)
  template-create: {"rate": "1.8", "add_price": 1000, "as_phone": "...", "as_content": "...",
                    "shop_name": "...", "markets": ["smartstore", ...]   # markets 는 없으면 6마켓}
                   markets 는 {"coupang": {"rate": 2.0, "add_price": 1500}, ...} 객체도 된다(마켓마다 그 값)

쓰는 법
    DOMEGGOOK_ID=… DOMEGGOOK_PW="$DOMEGGOOK_PW" python3 scripts/speedgo_setup_apply.py market-save --input keys.json
    … template-create --input tpl.json            # 기본 = dry-run: 보낼 본문 요약만, 쓰기 POST 없음
    … template-create --input tpl.json --apply    # 실제 쓰기
    --delay 0.8 2.5   모든 요청 사이 랜덤 지연(초)

출력: stdout 마지막 줄 = 요약 JSON 하나(마켓별 status·reason). 진행 로그는 stderr.
  market-save status:     would_save · saved · unchanged · off · failed · needs_ai
  template-create status: would_create · created · exists · off · needs_ai
  template-rate status:   would_update · updated · unchanged · no_default · off · needs_ai
종료코드: 0 완료(failed 는 ok:false 로만) · 3 needs_ai(하나라도)·연결 실패 · 2 사용법·가드 오류 · 4 로그인 필요/실패
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from datetime import date
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
from nyangamo_price import COUPANG_OPEN  # noqa: E402
import speedgo_setup_status as sst  # noqa: E402
from speedgo_mybox_delete import (  # noqa: E402
    DEFAULT_JS_LOGIN, DEFAULT_LOGIN, DEFAULT_SESSION_CACHE, DEFAULT_SPEEDGO,
    EXIT_OK, EXIT_USAGE, SpeedgoError, alerts_in,
)

EXIT_NEEDS_AI = 3
SAVE_PATH = "/market/mkt_marketIng.php"
TEMPLATE_ACTION = "/template/action/{}Ing.php"
MARKET_KEYS = [m["key"] for m in sst.MARKETS]
BY_KEY = {m["key"]: m for m in sst.MARKETS}
WRITE_MODES = {SAVE_PATH: "setMarketInfo", **{TEMPLATE_ACTION.format(k): "setTemplate" for k in MARKET_KEYS}}
NO_SUBMIT_TYPES = {"button", "submit", "reset", "image", "file"}

# 설계 §2 — 마켓마다 다른 기본값.
DISCOUNT = {"smartstore": 5, "coupang": 5, "elevenst": 6, "gmkt": 4, "iac": 4, "lotteon": 5}
BEAIMG = {"smartstore": "2", "gmkt": "2", "iac": "2", "coupang": "1", "elevenst": "1", "lotteon": "1"}
THIRDIMG = {"smartstore": "5", "coupang": "4", "elevenst": "4", "gmkt": "4", "iac": "4", "lotteon": "4"}
FREE_DELIVERY = {"coupang"}
NO_BRAND = {"brands": "", "coupangIdentityAllowedUIDTypes": "", "coupangIdentityUidRequired": "0", "coupangIdentityGtin": "", "coupangIdentityMpn": ""}      # 화면이 «브랜드 없음»일 때 채우는 값(docs/speedgo-coupang-template.md §5)
MARKET_FIELDS = {
    "smartstore": {"priceCompareSite": True, "sellerTags": True, "manufacturer": False,
                   "channelProductName": False, "regularMemb": "N", "optionDesc": "CRE",
                   "DeliveryCompany": "CJGLS"},
    # attributeUse = 쿠팡옵션정보수정 — «사용»이면 상품 수정 화면에 적은 쿠팡 옵션정보가 나간다. 그 칸이 아예 없는 상품이 있어(값이 빈 채로 나가 «중복된 옵션값이 있습니다» 거절) 끈다
    "coupang": {"attributeUse": "0", "outboundShippingTimeDay": "Y", "overseUseYn": "N"},
    "elevenst": {"prcCmpExpYn": "N"},
    "lotteon": {"prcCmprEpsrYn": "Y", "dvRgsprGrpCd": "GN101", "hdcCd": "0002"},
    "gmkt": {"retShppcstId": "Y", "ismtarAddShppcstId": "Y", "jejuAddShppcstId": "Y"},
    "iac": {"retShppcstId": "Y", "ismtarAddShppcstId": "Y", "jejuAddShppcstId": "Y"},
}
ESM = {"gmkt", "iac"}
SELLER_FIRST = {"coupang": ("cpVendorId",)}   # 윙 로그인 아이디는 한 업체에 여럿일 수 있다
ESM_RETURN_BAD = "[기본만선택가능]"   # 뜻 미확인 — 고르지 않는다(screens §3 함정)


class NeedsAI(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# ---- 폼 읽기: 브라우저가 submit 할 때와 같은 (name, value) 순서 -------------------
VOID = {"input", "br", "img", "hr", "meta", "link", "col", "area", "base", "embed", "source", "track", "wbr", "param"}
TABLE = {"table", "caption", "thead", "tbody", "tfoot", "tr", "td", "th"}


class _Form(HTMLParser):
    """브라우저처럼 — 표 안에서 만난 </form> 은 표 밖에서 연 폼을 닫지 못한다(쿠팡 폼 한가운데에 짝 없는 </form> 이 있다). 그 뒤로 폼은 바깥 태그가 닫힐 때까지 이어진다."""
    def __init__(self, form_id: str):
        super().__init__(convert_charrefs=True)
        self.form_id, self.inside, self.found = form_id, False, False
        self.attrs: dict = {}
        self.fields: list[dict] = []
        self._cur: dict | None = None      # 열린 textarea / option
        self._open: list[str] = []         # 열린 태그 — 폼이 어디서 끝나는지 볼 때만 쓴다
        self._at = -1                      # 그 안에서 우리 폼의 자리

    def handle_starttag(self, tag, attrs):
        a = {k: (v if v is not None else "") for k, v in attrs}
        if tag not in VOID:
            self._open.append(tag)
        if tag == "form":
            self.inside = a.get("id") == self.form_id
            if self.inside:
                self.found, self.attrs, self._at = True, a, len(self._open) - 1
            return
        if not self.inside:
            return
        if tag == "input" and a.get("name"):
            self.fields.append({"tag": "input", "type": (a.get("type") or "text").lower(), "name": a["name"],
                                "value": a.get("value", ""), "checked": "checked" in a,
                                "disabled": "disabled" in a})
        elif tag == "textarea" and a.get("name"):
            self._cur = {"tag": "textarea", "name": a["name"], "value": "", "disabled": "disabled" in a}
            self.fields.append(self._cur)
        elif tag == "select" and a.get("name"):
            self.fields.append({"tag": "select", "name": a["name"], "options": [],
                                "disabled": "disabled" in a})
        elif tag == "option" and self.fields and self.fields[-1]["tag"] == "select":
            self._cur = {"value": a.get("value"), "text": "", "selected": "selected" in a}
            self.fields[-1]["options"].append(self._cur)

    def handle_data(self, data):
        if self._cur is not None:
            self._cur["value" if "tag" in self._cur else "text"] += data

    def handle_endtag(self, tag):
        if tag in ("textarea", "option"):
            self._cur = None
        for i in range(len(self._open) - 1, -1, -1):
            if self._open[i] == tag:
                del self._open[i:]
                if self.inside and i <= self._at:
                    self.inside = False
                return
            if self._open[i] in ("table", "td", "th", "caption") and tag not in TABLE:      # 표 밖의 것은 여기서 닫지 못한다
                return


def read_form(html: str, form_id: str) -> _Form:
    f = _Form(form_id)
    f.feed(html)
    f.close()
    for fld in f.fields:   # value 속성 없는 option 은 글자가 값(브라우저 규칙)
        for o in fld.get("options", []):
            o["text"] = o["text"].strip()
            if o["value"] is None:
                o["value"] = o["text"]
    return f


def form_pairs(form: _Form) -> list[list[str]]:
    out = []
    for f in form.fields:
        if f.get("disabled"):
            continue
        if f["tag"] == "select":
            opts = f["options"]
            sel = [o for o in opts if o["selected"]] or opts[:1]
            out += [[f["name"], o["value"]] for o in sel]
        elif f["tag"] == "textarea":
            out.append([f["name"], f["value"]])
        elif f["type"] in ("checkbox", "radio"):
            if f["checked"]:
                out.append([f["name"], f["value"] or "on"])
        elif f["type"] not in NO_SUBMIT_TYPES:
            out.append([f["name"], f["value"]])
    return out


def set_field(form: _Form, pairs: list, name: str, value, check_options: bool = True) -> None:
    """pairs 안의 name 값을 바꾼다. 폼에 없는 칸·없는 선택지는 추측하지 않고 NeedsAI."""
    decl = [f for f in form.fields if f["name"] == name]
    if not decl:
        raise NeedsAI(f"form_field_missing:{name}")
    kind = decl[0]["tag"] if decl[0]["tag"] != "input" else decl[0]["type"]
    if kind == "checkbox":
        if not isinstance(value, bool):
            raise NeedsAI(f"form_field_type:{name}")
        pairs[:] = [p for p in pairs if p[0] != name]
        if value:
            pairs.append([name, decl[0]["value"] or "on"])
        return
    if isinstance(value, bool):
        raise NeedsAI(f"form_field_type:{name}")
    value = str(value)
    if kind == "radio":
        if value not in {f["value"] for f in decl}:
            raise NeedsAI(f"form_choice_missing:{name}")
        pairs[:] = [p for p in pairs if p[0] != name]
        pairs.append([name, value])
        return
    if kind == "select" and check_options and value not in {o["value"] for o in decl[0]["options"]}:
        raise NeedsAI(f"form_choice_missing:{name}")
    hit = [p for p in pairs if p[0] == name]
    if hit:
        hit[0][1] = value
        pairs[:] = [p for p in pairs if p[0] != name or p is hit[0]]
    else:
        pairs.append([name, value])


def file_names(form: _Form) -> list:
    return [f["name"] for f in form.fields if f.get("type") == "file" and not f.get("disabled")]


def pair_value(pairs: list, name: str) -> str:
    return next((v for n, v in pairs if n == name), "")


def as_dict(pairs: list) -> dict:
    d: dict = {}
    for n, v in pairs:
        d.setdefault(n, []).append(v)
    return d


# ---- 클라이언트: 읽기 가드는 상태 스크립트 것 + 쓰기 2곳만 --apply 일 때 ---------------
class ApplyClient(sst.StatusReader):
    def __init__(self, *a, apply: bool = False, delay=(0.8, 2.5), **kw):
        super().__init__(*a, **kw)
        self.apply, self.delay, self._sent = apply, delay, False

    def _guard(self, method, url, data=None, params=None):
        path = urlparse(url).path or "/"
        want = WRITE_MODES.get(path)
        if want is None:
            return sst.StatusReader._guard(method, url, data=data, params=params)
        if not self.apply:
            raise SpeedgoError(EXIT_USAGE, f"--apply 없이 쓰기 요청은 보내지 않습니다: {path}")
        modes = {v for k, v in (data.items() if isinstance(data, dict) else data or []) if k == "mode"}
        if method != "POST" or urlparse(url).query or params or modes != {want}:
            raise SpeedgoError(EXIT_USAGE, f"허용되지 않은 쓰기 요청입니다: {method} {path} {sorted(modes)}")

    def _pause(self):
        if self._sent and self.delay[1] > 0:
            time.sleep(random.uniform(*self.delay))
        self._sent = True

    def _get(self, url, **kw):
        self._pause()
        return super()._get(url, **kw)

    def _post(self, url, data, **kw):
        self._pause()
        return super()._post(url, data, **kw)

    def write(self, path: str, pairs: list, referer: str, multipart: bool = False, file_names=()):
        """쓰기 POST. 응답 코드가 4xx·5xx 거나 로그아웃 껍데기면 NeedsAI."""
        kw = {"headers": {"Referer": referer}}
        if multipart:   # 브라우저처럼 빈 파일 칸도 함께
            kw["files"] = [(n, ("", b"", "application/octet-stream")) for n in file_names] or None
        r = self._post(self.speedgo + path, [tuple(p) for p in pairs], **kw)
        r.encoding = "utf-8"
        if r.status_code >= 400:
            raise NeedsAI(f"save_http_{r.status_code}")
        if sst.looks_logged_out(r.text):
            raise NeedsAI("save_logged_out")
        return r


def log(msg: str) -> None:
    print(msg, file=sys.stderr)


# ---- market-save ------------------------------------------------------------
def validate_market_input(data) -> tuple[str | None, dict]:
    if not isinstance(data, dict) or set(data) - {"api_key", "markets"}:
        raise SpeedgoError(EXIT_USAGE, "입력은 {\"api_key\":…, \"markets\":{…}} 꼴이어야 합니다.")
    api_key = data.get("api_key")
    if api_key is not None and not (isinstance(api_key, str) and re.fullmatch(r"[0-9a-f]{32}", api_key)):
        raise SpeedgoError(EXIT_USAGE, "api_key 모양이 아닙니다(32자 16진수).")
    markets = data.get("markets") or {}
    if not isinstance(markets, dict):
        raise SpeedgoError(EXIT_USAGE, "markets 는 {마켓: {칸: 값}} 이어야 합니다.")
    for key, vals in markets.items():
        if key not in BY_KEY or not isinstance(vals, dict) or not vals:
            raise SpeedgoError(EXIT_USAGE, f"모르는 마켓이거나 칸이 비었습니다: {key}")
        extra = set(vals) - set(BY_KEY[key]["fields"])
        if extra:
            raise SpeedgoError(EXIT_USAGE, f"{key} 에 받지 않는 칸: {sorted(extra)}")
        if not all(isinstance(v, str) and v.strip() for v in vals.values()):
            raise SpeedgoError(EXIT_USAGE, f"{key} 칸 값은 빈 문자열이 아닌 문자열이어야 합니다.")
    return api_key, {k: {n: v.strip() for n, v in vals.items()} for k, vals in markets.items()}


def market_save(client: ApplyClient, data) -> dict:
    api_key, wanted = validate_market_input(data)
    html = client.config_with_login()
    form = read_form(html, "mkForm")
    action = urlparse(form.attrs.get("action", "")).path
    if not form.found or not action.endswith(SAVE_PATH.rsplit("/", 1)[1]):
        raise NeedsAI("form_action_changed")
    cfg = sst.parse_config(html)
    pairs = form_pairs(form)
    results: dict = {}
    changed_names: list[str] = []

    if api_key is not None:
        if api_key == pair_value(pairs, "api_key"):
            results["domeme_api_key"] = {"status": "unchanged"}
        elif pair_value(pairs, "api_key"):
            results["domeme_api_key"] = {"status": "needs_ai", "reason": "key_exists", "detail": "다른 키가 이미 있음 — 덮지 않음, 사용자가 직접 바꾼다"}
        else:
            set_field(form, pairs, "api_key", api_key)
            changed_names.append("api_key")
            results["domeme_api_key"] = {"status": "pending"}

    for key, vals in wanted.items():
        m, cfg_m = BY_KEY[key], cfg["markets"][key]
        current = {n: cfg["_values"].get(n, "") for n in m["fields"]}
        if sst.turned_off(cfg_m):
            results[key] = {"status": "off", "reason": "switch_off"}   # ⛔ 꺼둔 마켓은 다시 켜지 않는다
            continue
        bad = [n for n, v in vals.items() if not re.fullmatch(m["fields"][n], v)]
        if bad:
            results[key] = {"status": "failed", "reason": "bad_shape", "fields": bad}
            continue
        # 업체코드가 있으면 그것으로, 없으면 로그인 아이디로 — 다른 사업자의 셀러센터에서 읽은 값으로 덮지 않는다
        seller = next((n for n in (*SELLER_FIRST.get(key, ()), m["seller"]) if current[n] and vals.get(n)), None)
        if not seller and any(current[n] for n in (*SELLER_FIRST.get(key, ()), m["seller"])):
            results[key] = {"status": "needs_ai", "reason": "seller_missing", "detail": "판매자 식별값 없이는 같은 계정인지 확인할 수 없음"}
            continue
        if seller and current[seller].lower() != vals[seller].lower():
            results[key] = {"status": "needs_ai", "reason": "other_seller", "detail": "다른 판매자 계정"}
            continue
        new = {**current, **vals}
        diff = [n for n in vals if vals[n] != current[n]]
        if not diff and cfg_m["switch"]:
            results[key] = {"status": "unchanged"}
            continue
        missing = [n for n in m["fields"] if not new[n]]
        if missing:
            results[key] = {"status": "failed", "reason": "missing_fields", "fields": missing}
            continue
        log(f"· {m['label']} 상태체크(새 값)")
        raw = client.connect_check(m, new)
        check = sst.parse_connect(raw)
        if not check["ok"]:
            st = "needs_ai" if check["reason"] == "check_error" else "failed"
            results[key] = {"status": st, "reason": check["reason"], "detail": check["detail"]}
            continue
        try:
            for n in diff:
                set_field(form, pairs, n, vals[n])
            if not cfg_m["switch"]:
                set_field(form, pairs, m["switch"], True)
        except NeedsAI as exc:
            results[key] = {"status": "needs_ai", "reason": exc.reason}
            continue
        changed_names += diff
        results[key] = {"status": "pending", "changed": diff, "switch_on": not cfg_m["switch"]}

    pending = [k for k, r in results.items() if r["status"] == "pending"]
    request = {"path": SAVE_PATH, "fields": len(pairs), "changed": changed_names} if pending else None
    if pending and client.apply:
        log("· 마켓계정 저장(폼 전체 재전송)")
        try:
            r = client.write(SAVE_PATH, pairs, client.speedgo + sst.CONFIG_PATH)
            after = form_pairs(read_form(client.config_page(), "mkForm"))
            sent, got = as_dict(pairs), as_dict(after)
            mismatch = sorted(n for n in set(sent) | set(got) if n != "mode" and sent.get(n) != got.get(n))
            if mismatch:
                alert = (alerts_in(r.text) or [""])[0][:60]
                raise NeedsAI("save_unverified:" + ",".join(mismatch[:8]) + (f" ({alert})" if alert else ""))
            done = "saved"
        except NeedsAI as exc:
            for k in pending:
                results[k] = {"status": "needs_ai", "reason": exc.reason}
            done = None
        if done:
            for k in pending:
                results[k]["status"] = done
    else:
        for k in pending:
            results[k]["status"] = "would_save"
    return {"results": results, "request": request,
            "_secrets": {**{f"{k}.{n}": v for k, vals in wanted.items() for n, v in vals.items()},
                         "api_key": api_key or "", **cfg["_values"]}}


# ---- template-create --------------------------------------------------------
def _rate(rate) -> Decimal:
    try:
        base = Decimal(str(rate))
    except InvalidOperation:
        raise SpeedgoError(EXIT_USAGE, "rate 는 숫자여야 합니다.") from None
    if not (Decimal("1") <= base <= Decimal("10")) or base.as_tuple().exponent < -2:
        raise SpeedgoError(EXIT_USAGE, "rate 는 1~10, 소수 둘째 자리까지입니다.")
    return base


def market_rates(rate) -> dict:
    """스스 = rate, 나머지 5마켓 = rate + 0.1 (설계 §3 결정). Decimal 로 0.1 오차 없이."""
    base = _rate(rate)
    return {k: str(base if k == "smartstore" else base + Decimal("0.1")) for k in MARKET_KEYS}


def _add_price(add) -> int:
    if not isinstance(add, int) or isinstance(add, bool) or not 0 <= add <= 100000:
        raise SpeedgoError(EXIT_USAGE, "add_price 는 0~100000 정수입니다.")
    return add


TAG = "[냥아모]"                 # 우리가 만드는 템플릿의 표시
OURS = (TAG, "[피클AI]")          # 이것으로 시작하지 않으면 회원 것(뒤는 앞 판이 지은 이름)


def template_subject(rate) -> str:
    return f"{TAG} 기본 · {float(rate):g}배"


def validate_template_input(data) -> dict:
    if not isinstance(data, dict):
        raise SpeedgoError(EXIT_USAGE, "입력은 JSON 객체여야 합니다.")
    for n in ("as_phone", "as_content", "shop_name"):
        if not isinstance(data.get(n), str) or not data[n].strip():
            raise SpeedgoError(EXIT_USAGE, f"{n} 가 비었습니다.")
    add = _add_price(data.get("add_price", 1000))
    markets = data.get("markets") or MARKET_KEYS
    if isinstance(markets, dict):
        # 마켓별 최종값(api/setup/status 의 effective) — 빠진 rate·add_price 만 기본 규칙으로 채운다
        if set(markets) - set(MARKET_KEYS) or not all(isinstance(v, dict) for v in markets.values()):
            raise SpeedgoError(EXIT_USAGE, f"markets 는 {{마켓: {{rate, add_price}}}} 이고 마켓은 {MARKET_KEYS} 중에서 고릅니다.")
        base = market_rates(data.get("rate")) if any("rate" not in v for v in markets.values()) else {}
        rates = {k: str(_rate(v["rate"])) if "rate" in v else base[k] for k, v in markets.items()}
        adds = {k: _add_price(v.get("add_price", add)) for k, v in markets.items()}
    elif isinstance(markets, list) and not set(markets) - set(MARKET_KEYS):
        rates, adds = market_rates(data.get("rate")), {k: add for k in MARKET_KEYS}
    else:
        raise SpeedgoError(EXIT_USAGE, f"markets 는 {MARKET_KEYS} 중에서 고릅니다.")
    return {"rates": rates, "adds": adds,
            "as_phone": data["as_phone"].strip(), "as_content": data["as_content"].strip(),
            "shop_name": data["shop_name"].strip(), "markets": [k for k in MARKET_KEYS if k in markets]}


def pick_option(form: _Form, name: str, avoid: str = "", prefer: str = "") -> str | None:
    decl = next((f for f in form.fields if f["name"] == name and f["tag"] == "select"), None)
    if decl is None:
        return None
    opts = [o for o in decl["options"] if (o["value"] or "").strip() and not (avoid and avoid in o["text"])]
    best = [o for o in opts if prefer and prefer in o["text"]] or opts
    return best[0]["value"] if best else None


def build_template(key: str, html: str, inp: dict, ss_address: dict | None) -> tuple[list, bool, list]:
    """대표 템플릿 폼 본문(pairs) · multipart 여부 · 파일 칸 이름. 막히면 NeedsAI."""
    form = read_form(html, "checkPostSave")
    if not form.found:
        raise NeedsAI("template_form_missing")
    if urlparse(form.attrs.get("action", "")).path != TEMPLATE_ACTION.format(key):
        raise NeedsAI("form_action_changed")
    pairs = form_pairs(form)
    if pair_value(pairs, "mode") != "setTemplate":
        raise NeedsAI("form_mode_changed")
    rate, disc, free = inp["rates"][key], DISCOUNT[key], key in FREE_DELIVERY
    fields: dict = {
        "subject": template_subject(rate),
        "defaultSet": True, "sameChk": True, "freeDelivery": free, "propType": False, "diffType": False,
        "shopName": inp["shop_name"], "rate": rate, "op_rate": rate, "fee": "0",
        "sellerDiscount": str(disc), "addPrice": str(inp["adds"][key]), "delPrice": "0", "money100": "0",
        "beayn": "2", "beaimg": BEAIMG[key], "thirdyn": "2", "thirdimg": THIRDIMG[key],
        **MARKET_FIELDS[key],
    }
    if key not in ESM:
        fields.update(asPhone=inp["as_phone"], asContent=inp["as_content"])
    if key == "coupang":                 # 전화번호에 하이픈이 있으면 쿠팡이 받지 않는다
        fields.update(NO_BRAND, saleStartedAt=date.today().isoformat(), asPhone=re.sub(r"\D", "", inp["as_phone"]))
    for name, value in fields.items():
        set_field(form, pairs, name, value)

    if key == "smartstore":   # 출고지·반품지·반품택배사는 AJAX 로만 채워진다(screens §3-3)
        book = (ss_address or {}).get("bookList") if (ss_address or {}).get("status") == "success" else None
        if not book or not isinstance(book, dict):
            raise NeedsAI("no_shipping_place")
        first = next(iter(book))
        comp = ss_address.get("compList")
        codes = list(comp) if isinstance(comp, dict) else []
        if not codes:
            raise NeedsAI("no_delivery_company")
        for name, value in (("shippingAddress", first), ("returnAddress", first),
                            ("returnDeliCompany", "CJGLS" if "CJGLS" in codes else codes[0])):
            set_field(form, pairs, name, value, check_options=False)
    else:
        policy = BY_KEY[key]["dropdowns"].get("policy")
        picks = [("outboundShippingPlaceCode", "no_shipping_place", "", ""),
                 ("returnCenterCode", "no_return_place", ESM_RETURN_BAD if key in ESM else "", "")]
        if policy:
            picks.append((policy, "no_policy", "", "[기본]" if key in ESM else ""))
        for name, reason, avoid, prefer in picks:
            v = pick_option(form, name, avoid, prefer)
            if v is None:
                raise NeedsAI(reason)
            if key == "coupang" and len({o["value"] for f in form.fields if f["name"] == name for o in f["options"] if o["value"].strip()}) > 1:
                raise NeedsAI("choose_place")          # 어느 출고지·반품지를 쓰는지 모른다 — 첫 것으로 정하지 않는다
            set_field(form, pairs, name, v)
    multipart = "multipart" in (form.attrs.get("enctype") or "").lower()
    files = file_names(form)
    return pairs, multipart, files


def coupang_gate(client, key: str) -> None:
    """app/nyangamo_price.py COUPANG_OPEN 을 닫으면 쿠팡 템플릿을 저절로 만들거나 고치지 않는다. 닫혀 있어도 speedgo_templates.py coupang 은 만든다."""
    if key == "coupang" and not (COUPANG_OPEN or getattr(client, "coupang", False)):
        raise NeedsAI("coupang_identity_unknown")


def template_create(client: ApplyClient, data) -> dict:
    inp = validate_template_input(data)
    cfg = sst.parse_config(client.config_with_login())
    results: dict = {}
    for key in inp["markets"]:
        m = BY_KEY[key]
        if not cfg["markets"][key]["switch"]:
            results[key] = {"status": "off", "reason": "switch_off"}
            continue
        try:
            n = sst.parse_template_total(client.template_page(key, default_only=True))
            if n is None:
                raise NeedsAI("template_list_unreadable")
            if n > 0:
                results[key] = {"status": "exists"}
                continue
            html = client.template_page(key)
            own = sst.parse_template_total(html)
            if own is None:
                raise NeedsAI("template_list_unreadable")
            if own > 0:
                raise NeedsAI("choose_default")     # 회원이 만들어 둔 것이 있다 — 새로 만들지 않고 어느 것을 대표로 쓸지 묻는다
            ss = client.ss_address() if key == "smartstore" else None
            pairs, multipart, files = build_template(key, html, inp, ss)
            coupang_gate(client, key)
            summary = {"subject": pair_value(pairs, "subject"), "rate": inp["rates"][key],
                       "fields": len(pairs)}
            if not client.apply:
                results[key] = {"status": "would_create", **summary}
                continue
            log(f"· {m['label']} 대표 템플릿 등록")
            client.write(TEMPLATE_ACTION.format(key), pairs,
                         f"{client.speedgo}{sst.TEMPLATE_LIST_PATH}?types={key}", multipart, files)
            if not sst.parse_template_total(client.template_page(key, default_only=True)):
                raise NeedsAI("save_unverified")
            results[key] = {"status": "created", **summary}
        except NeedsAI as exc:
            results[key] = {"status": "needs_ai", "reason": exc.reason}
    secrets = {"as_phone": inp["as_phone"], "as_content": inp["as_content"],
               "shop_name": inp["shop_name"], **cfg["_values"]}
    return {"results": results, "request": None, "_secrets": secrets}


# ---- template-rate (배수 반영) ------------------------------------------------
AUTO_SUBJECT_RE = re.compile(r"^(?:\[(?:냥아모|피클AI)\] 기본 · \d+(?:\.\d+)?배|\d+(?:\.\d+)? / \d+% / \+\d+ / (?:배송비포함|배송비별도))$")     # 뒤는 옛 판이 지은 이름
RATE_FIELDS = ("rate", "op_rate", "addPrice", "delPrice", "subject")


def validate_rate_input(data) -> dict:
    markets = data.get("markets") if isinstance(data, dict) else None
    if not isinstance(markets, dict) or not markets or set(markets) - set(MARKET_KEYS) \
            or not all(isinstance(v, dict) and "rate" in v and "add_price" in v for v in markets.values()):
        raise SpeedgoError(EXIT_USAGE, f"입력은 {{\"markets\": {{마켓: {{rate, add_price}}}}}} 이고 마켓은 {MARKET_KEYS} 중에서 고릅니다.")
    return {k: {"rate": _rate(v["rate"]), "add": _add_price(v["add_price"])}
            for k, v in markets.items()}


def _dec(text: str):
    try:
        return Decimal(str(text).strip())
    except InvalidOperation:
        return None


def edit_form(html: str, key: str, no: str, need_default: bool = True) -> tuple[_Form, list]:
    """수정 화면 → (폼, 브라우저가 보낼 pairs). 엉뚱한 폼이면 NeedsAI."""
    form = read_form(html, "checkPostSave")
    if not form.found:
        raise NeedsAI("template_form_missing")
    if urlparse(form.attrs.get("action", "")).path != TEMPLATE_ACTION.format(key):
        raise NeedsAI("form_action_changed")
    pairs = form_pairs(form)
    if pair_value(pairs, "mode") != "setTemplate":
        raise NeedsAI("form_mode_changed")
    if pair_value(pairs, "no") != no:
        raise NeedsAI("edit_no_mismatch")          # 새 폼(기본값)이 왔다 — 저장하면 템플릿이 하나 더 생긴다
    if need_default and pair_value(pairs, "defaultSet") == "":
        raise NeedsAI("not_default_template")
    if _dec(pair_value(pairs, "rate")) is None:
        raise NeedsAI("rate_unreadable")
    return form, pairs


def template_rate(client: ApplyClient, data) -> dict:
    want = validate_rate_input(data)
    cfg = sst.parse_config(client.config_with_login())
    results: dict = {}
    for key in [k for k in MARKET_KEYS if k in want]:
        m = BY_KEY[key]
        if not cfg["markets"][key]["switch"]:
            results[key] = {"status": "off", "reason": "switch_off"}
            continue
        try:
            no = sst.parse_default_no(client.template_page(key, default_only=True))
            if not no:
                results[key] = {"status": "no_default"}
                continue
            form, pairs = edit_form(client.template_edit(key, no), key, no)
            before = [list(p) for p in pairs]
            old_rate = _dec(pair_value(pairs, "rate"))
            old_add = int(_dec(pair_value(pairs, "addPrice") or "0") or 0) - int(_dec(pair_value(pairs, "delPrice") or "0") or 0)
            rate, add = want[key]["rate"], want[key]["add"]
            summary = {"from": {"rate": str(old_rate), "add_price": old_add},
                       "to": {"rate": str(rate), "add_price": add}}
            if old_rate == rate and old_add == add:
                results[key] = {"status": "unchanged", **summary}
                continue
            coupang_gate(client, key)
            changes = {"rate": str(rate), "addPrice": str(add), "delPrice": "0"}
            if _dec(pair_value(pairs, "op_rate")) == old_rate:
                changes["op_rate"] = str(rate)
            if AUTO_SUBJECT_RE.match(pair_value(pairs, "subject")):
                changes["subject"] = template_subject(rate)
            for name, value in changes.items():
                set_field(form, pairs, name, value)
            if not client.apply:
                results[key] = {"status": "would_update", **summary, "fields": sorted(changes)}
                continue
            log(f"· {m['label']} 대표 템플릿 배수 반영")
            multipart = "multipart" in (form.attrs.get("enctype") or "").lower()
            files = file_names(form)
            client.write(TEMPLATE_ACTION.format(key), pairs,
                         f"{client.speedgo}{sst.TEMPLATE_LIST_PATH}?types={key}&no={no}", multipart, files)
            _, after = edit_form(client.template_edit(key, no), key, no)
            got = as_dict(after)
            if any(got.get(n, [""])[0] != v for n, v in changes.items()):
                raise NeedsAI("save_unverified")
            others = lambda ps: sorted([n, v] for n, v in ps if n not in changes)
            if others(after) != others(before):
                raise NeedsAI("other_fields_changed")
            results[key] = {"status": "updated", **summary, "fields": sorted(changes)}
        except NeedsAI as exc:
            results[key] = {"status": "needs_ai", "reason": exc.reason}
    return {"results": results, "request": None, "_secrets": dict(cfg["_values"])}


# ---- 진입점 -----------------------------------------------------------------
def read_input(path: str):
    try:
        if path == "-":
            return json.load(sys.stdin)
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        raise SpeedgoError(EXIT_USAGE, f"입력 JSON 을 읽지 못했습니다: {type(exc).__name__}") from None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="스피드고 «처음 세팅» 쓰기(기본 dry-run)")
    parser.add_argument("command", choices=["market-save", "template-create", "template-rate"])
    parser.add_argument("--input", required=True, help="입력 JSON 경로 · - = stdin")
    parser.add_argument("--apply", action="store_true", help="실제로 저장한다(없으면 dry-run)")
    parser.add_argument("--delay", nargs=2, type=float, default=[0.8, 2.5], metavar=("MIN", "MAX"))
    parser.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    parser.add_argument("--login-base", default=DEFAULT_LOGIN)
    parser.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
    parser.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    parser.add_argument("--no-session-cache", action="store_true")
    args = parser.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    head = {"cmd": args.command, "dry_run": not args.apply}
    try:
        if not 0 <= args.delay[0] <= args.delay[1]:
            raise SpeedgoError(EXIT_USAGE, "--delay MIN MAX 는 0 ≤ MIN ≤ MAX 여야 합니다.")
        data = read_input(args.input)
        client = ApplyClient(speedgo_base=args.speedgo_base, login_base=args.login_base,
                             session_cache=None if args.no_session_cache else args.session_cache,
                             js_login_url=args.js_login_url, apply=args.apply, delay=tuple(args.delay))
        run = {"market-save": market_save, "template-create": template_create,
               "template-rate": template_rate}[args.command]
        try:
            res = run(client, data)
        except NeedsAI as exc:
            out = {"ok": False, **head, "status": "needs_ai", "reason": exc.reason}
            print(json.dumps(out, ensure_ascii=False))
            return EXIT_NEEDS_AI
    except SpeedgoError as exc:
        log(exc.message)
        print(json.dumps({"ok": False, **head, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code
    results = res["results"]
    bad = {r["status"] for r in results.values()} & {"needs_ai", "failed"}
    out = {"ok": not bad, **head, "markets": results}
    if res["request"]:
        out["request"] = res["request"]
    out = sst.scrub(out, res["_secrets"])
    print(json.dumps(out, ensure_ascii=False))
    return EXIT_NEEDS_AI if "needs_ai" in bad else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
