#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 전송 템플릿 — 기본·정밀이 함께 쓰는 «준비» 한 단계와, 전송 창에서 «고르고 다시 읽어 맞춰 보기».

판매가 배수는 스피드고 템플릿이 정한다. 그래서 배수가 다른 묶음은 템플릿을 따로 두고 나눠 보낸다.

    go      [--apply]                        보내기 직전 — 앱에서 보낼 묶음의 값을 받아 준비하고 앱에 올리는 것까지 한 번에(정밀은 이것 하나로 끝)
    ahead   [--apply]                        보내기 전에 미리 — 앱에 물어 이 회원이 쓸 단계만 준비하고 앱에 알린다. 만들 것이 없으면 아무것도 하지 않는다
    report  --input out.json                 prepare 의 출력을 앱에 올린다(앱은 이것을 보고 보낼 템플릿을 정한다)
    coupang [--step 단계] [--apply]          쿠팡 템플릿 하나만 — 눈으로 확인하며 만들 때. 단계를 안 주면 앱이 지금 쓸 첫 단계
    prepare --input plan.json [--apply]     마켓마다 맞는 템플릿이 있으면 건너뛰고, 없으면 만들고 다시 읽어 확인한다
    window  --input group.json [--pick]     전송 창에서 실행할 JS — --pick 이면 그 묶음 템플릿을 고르고, 늘 지금 값을 읽어 돌려준다
    check   --input group.json --window read.json    읽은 값이 그 묶음 것인지. 종료코드 0 일 때만 전송한다

plan.json  = GET api/precise/templates 의 plan 그대로
  {"groups":[{"kind":"basic","markets":{"smartstore":{"rate":1.8,"add_price":1000},…}},
             {"kind":"nyang","id":"nyang-t24-25-200000","markets":{"smartstore":{"title":"[냥아모] 권장가 2.4배+2,000원","rate":2.4,"add_price":2000,"discount":5,"free":true},…}}],
   "contact":{"shop_name","as_phone","as_content"}}      contact 는 기본 템플릿을 새로 만들 때만 쓴다
group.json = POST api/precise/send 답의 group — {"kind","markets":{"smartstore":{"title","rate","add_price","discount"},…}}
출력(stdout 한 줄) = {"ok", "groups":{묶음:{마켓:{status, title, rate, add_price, discount, reason}}}}
  status  own 회원이 쓰던 대표 템플릿 · exists 이미 있음 · would_create · created · off 꺼 둔 마켓 · needs_ai 못 만듦(reason)
  shops 켠 마켓마다 {match, name, fp, ids} — 스피드고에 적힌 상점이 이 사업자 것인가. match = same 냥허브에 적힌 상점과 같음 · mine 어긋나는 것이 없음(회원이 이 도매매 계정에 직접 이은 상점이다) ·
        check 냥허브에 적힌 상점과 다르거나 냥허브에 물어보지 못함 · other 다른 사업자의 상점. check·other 만 회원이 [내 상점이 맞아요]를 누를 때까지 멈춘다. 한 마켓에 상점이 여럿이면 가장 걸리는 것
        name 은 스토어 이름이나 가린 번호, fp 는 그 상점의 지문(번호가 바뀌면 달라진다), ids 는 도매매 계정과 상관없는 상점 지문(앱이 앞서 다른 사업자에서 본 상점인지 가린다). 번호 원문은 냥허브에 «같은 가게인가»를 물을 때만 간다
  own·exists·created 만 보낼 수 있다. 그 밖의 마켓이 하나라도 있으면 그 묶음은 보내지 않는다

지키는 것
- 회원 것(제목이 [냥아모]·[피클AI] 로 시작하지 않는 템플릿)은 읽기만 한다. 우리 것도 지우거나 값을 고치지 않는다 — 값이 다르면 새 제목으로 하나 더 만든다. 하나만 예외: 앞 판이 [냥아모] 템플릿에 베껴 둔 회원의 옛 판매 글은 그 칸만 비운다(clear_ours).
- 기본: 회원의 대표 템플릿이 있으면 그대로 쓴다. 템플릿은 있는데 대표가 없으면 만들지 않고 choose_default. 하나도 없을 때만 앱의 기본 배수로 만든다.
- 권장가격 단계(nyang, 기본·정밀 공용 — 값은 앱의 app/nyangamo_price.py 가 정한다): 그 마켓의 대표 템플릿을 베껴 배수·추가금·할인·배송비 포함·제목을 바꾼다(배송지·반품지·정책·연락처를 지어내지 않는다). 상품에 붙는 글 칸은 가져오지 않는다(OPS_TEXT 에 있는 글 칸만 가져온다). 대표로 지정하지 않는다.
- 저장하면 목록과 값을 다시 읽는다. 다르면 needs_ai — 그 템플릿으로 보내지 않는다.
🔴 쿠팡에 문제가 보이면 app/nyangamo_price.py COUPANG_OPEN 을 닫는다 — 저절로 만들지 않고(coupang_identity_unknown) 회원의 대표 템플릿으로 보낸다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from decimal import Decimal
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import speedgo_setup_apply as sap  # noqa: E402
import speedgo_setup_status as sst  # noqa: E402
from speedgo_mybox_delete import (  # noqa: E402
    DEFAULT_JS_LOGIN, DEFAULT_LOGIN, DEFAULT_SESSION_CACHE, DEFAULT_SPEEDGO, EXIT_OK, EXIT_USAGE, SpeedgoError, login_id)
import speedgo_who as who  # noqa: E402
from nyangamo_api_client import API_BASE_DEFAULT, NyangamoClient, NyangamoError  # noqa: E402
from nyangamo_biz import match_biz  # noqa: E402
from offer_words import offers, promises  # noqa: E402
from nyangamo_price import PRICE_CAP, PRICE_MARGIN, price_tiers, price_title  # noqa: E402

TAG = sap.TAG
KINDS = ("basic", "nyang")
READY = ("own", "exists", "created")
LIST_PAGES = 20                     # 목록을 끝까지 못 읽으면 «없다»고 하지 않는다
PREFIX = {"smartstore": "sm", "coupang": "cp", "elevenst": "es", "lotteon": "lo", "iac": "iac", "gmkt": "gmkt"}     # 전송 창 칸 이름의 앞글자
NEED = {"smartstore": ("shippingAddress", "returnAddress", "DeliveryCompany"),                                      # 비면 저장이 막히는 칸
        "coupang": ("outboundShippingPlaceCode", "returnCenterCode"),
        "elevenst": ("outboundShippingPlaceCode", "returnCenterCode", "dlvSendCloseTmpltNo"),
        "lotteon": ("outboundShippingPlaceCode", "returnCenterCode", "dvCstPolNo"),
        "gmkt": ("outboundShippingPlaceCode", "returnCenterCode", "whoutShppcstId"),
        "iac": ("outboundShippingPlaceCode", "returnCenterCode", "whoutShppcstId")}
KEPT = {"coupang": NEED["coupang"] + ("asPhone", "asContent", "shopName", "attributeUse", "outboundShippingTimeDay", "overseUseYn", "brands", "saleEndedAt")}      # 저장 뒤 그대로 남았는지 다시 읽는 칸

# 대표 템플릿에서 가져오는 글 칸은 이것뿐이다 — 여기 없는 글 칸(상품명 앞뒤·상세 위아래·옵션명·홍보 문구, 스피드고가 새로 만드는 칸도)은 비운다. 회원이 예전에 다른 상품을 팔며 쓴 글이라 우리 상품에는 거짓이 된다.
OPS_TEXT = ("mode", "no", "solution", "subject", "asPhone", "asContent", "shopName", "buyerMsg", "saleStartedAt", "saleEndedAt", "file_path", "brands", "models", "manufactur", "coupangIdentityMpn", "coupangIdentityGtin",
            "rate", "op_rate", "fee", "sellerDiscount", "addPrice", "delPrice", "outboundShippingTimeDayNumber", "minPurQty")
SALE_CHECKS = ("productNameRemoveChk1", "productNameRemoveChk2")      # 상품명에서 말을 지우는 칸 — 우리가 지은 이름이 달라진다
SALE_SAY = {"productStartName": "상품명 앞 문구", "productEndName": "상품명 뒤 문구", "productContentsStart": "상세 위 글", "productContentsEnd": "상세 아래 글", "channelProductName": "옵션명 문구",
            "producNameRemove": "상품명에서 지울 말", "advrtStmt": "홍보 문구", "beapath": "상세에 넣는 회원 그림"}
NOTICE = re.compile(r"반품|교환|환불|청약\s*철회|배송|제3자|개인정보|수입|병행|인증")      # 비운 글에 이런 안내가 있었으면 회원에게 한 번 알린다


# ---- 템플릿 목록 ------------------------------------------------------------
class _Rows(HTMLParser):
    """목록 표의 행 → [(번호, 행 글자)]."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.no, self.text, self.inside = [], "", "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr":
            self.no, self.text, self.inside = "", "", True
        elif self.inside and tag == "input" and a.get("name") == "qq1" and (a.get("value") or "").isdigit():
            self.no = a["value"]

    def handle_data(self, data):
        if self.inside:
            self.text += data

    def handle_endtag(self, tag):
        if tag == "tr" and self.inside:
            if self.no:
                self.rows.append((self.no, " ".join(self.text.split())))
            self.inside = False


def all_templates(client, key: str) -> list[tuple[str, str]]:
    """그 마켓의 템플릿 전부. 총 개수만큼 못 읽으면 NeedsAI — 있는 것을 «없다»고 보고 또 만들지 않게."""
    found: dict = {}
    for page in range(LIST_PAGES):
        html = client.template_list(key, page)
        total = sst.parse_template_total(html)
        if total is None:
            raise sap.NeedsAI("template_list_unreadable")
        p = _Rows()
        p.feed(html)
        p.close()
        before = len(found)
        found.update(p.rows)
        if len(found) >= total:
            return list(found.items())
        if len(found) == before:
            break
    raise sap.NeedsAI("template_list_unreadable")


def read_values(pairs: list) -> dict:
    num = lambda name, blank=None: sap._dec(sap.pair_value(pairs, name) or (blank if blank is not None else ""))
    add, cut = num("addPrice", "0"), num("delPrice", "0")
    return {"title": sap.pair_value(pairs, "subject").strip(), "rate": num("rate"), "op_rate": num("op_rate"),
            "add_price": None if add is None or cut is None else add - cut, "discount": num("sellerDiscount"), "free": sap.pair_value(pairs, "freeDelivery") != "", "fee": num("fee", "0"), "round": num("money100", "0")}


def same_price(got: dict, want: dict) -> bool:
    return got["free"] is want["free"] and all(got[k] is not None and got[k] == Decimal(str(v)) for k, v in
               (("rate", want["rate"]), ("op_rate", want["rate"]), ("add_price", want["add_price"]), ("discount", want["discount"]), ("fee", 0), ("round", 0)))      # round 1 = 100원 올림 — 셈한 값과 달라진다


def sale_text(form, pairs: list) -> dict:
    """이 템플릿에서 상품에 붙거나 상품명을 바꾸는 글 {칸: 값} — 비어 있으면 {}."""
    kind = {f["name"]: f["tag"] if f["tag"] != "input" else f["type"] for f in form.fields}
    return {n: v for n, v in pairs if str(v).strip() and (kind.get(n) in ("text", "textarea") and n not in OPS_TEXT or n in SALE_CHECKS or n == "beapath")}


def drop_sale_text(form, pairs: list) -> dict:
    """그 글을 비운다 → 비운 것. 제3자 정보제공 동의 그림(third…)과 A/S 안내·반품지·배송 칸은 그대로 둔다."""
    out = sale_text(form, pairs)
    for n in out:
        sap.set_field(form, pairs, n, False if n in SALE_CHECKS else "")
    if "beapath" in out:                                    # 회원이 올린 그림 — 무엇이 적혀 있는지 모른다
        sap.set_field(form, pairs, "beayn", "2")
    return out


def said_drop(out: dict) -> dict:
    """보고에 싣는 것 — 글 원문이 아니라 칸 이름만."""
    return {"left_out": [SALE_SAY.get(n, n) for n in out], **({"notice": True} if any(NOTICE.search(str(v)) for v in out.values()) else {})} if out else {}


def outline(values: dict) -> dict:
    """보고에 싣는 값 — 연락처·주소는 싣지 않는다."""
    out = {"title": values["title"], "free": values["free"]}
    for k in ("rate", "add_price", "discount"):
        if values[k] is not None:
            out[k] = float(values[k]) if k == "rate" else int(values[k])
    return out


# ---- 준비 -------------------------------------------------------------------
def prepare_basic(client, key: str, want: dict | None, contact: dict) -> dict:
    no = sst.parse_default_no(client.template_page(key, default_only=True))
    made = False
    if not no:
        if all_templates(client, key):
            raise sap.NeedsAI("choose_default")            # 쓰시던 것이 있다 — 어느 것으로 보낼지는 회원이 정한다
        if not want:
            raise sap.NeedsAI("no_basic_rate")
        missing = [k for k in ("shop_name", "as_phone", "as_content") if not str(contact.get(k) or "").strip()]
        if missing:
            raise sap.NeedsAI("need_" + missing[0])
        r = sap.template_create(client, {**{k: contact[k] for k in ("shop_name", "as_phone", "as_content")}, "markets": {key: want}})["results"][key]
        if r["status"] == "needs_ai":
            raise sap.NeedsAI(r["reason"])
        if r["status"] != "created":
            return {"status": r["status"], "title": r.get("subject", ""), "rate": float(want["rate"]), "add_price": want["add_price"], "discount": sap.DISCOUNT[key], "free": key in sap.FREE_DELIVERY}
        made, no = True, sst.parse_default_no(client.template_page(key, default_only=True))
    form, pairs = sap.edit_form(client.template_edit(key, no), key, no)
    got = read_values(pairs)
    if any(offers(v) for v in sale_text(form, pairs).values()) or promises(sap.pair_value(pairs, "asContent")):
        raise sap.NeedsAI("sale_promise")                   # 회원의 대표는 고치지 않는다 — 우리 상품에 거짓이 붙으니 이 마켓만 멈추고 알린다
    return {"status": "created" if made else "exists" if got["title"].startswith(sap.OURS) else "own", **outline(got)}


def clear_ours(client, key: str, no: str, form, pairs: list) -> dict:
    """앞 판이 회원의 판매 글까지 베낀 우리 템플릿 — 그 칸만 비워 다시 저장하고 읽어 확인한다 → 비운 것. 값이 같은 것을 하나 더 만들지 않는다."""
    title = sap.pair_value(pairs, "subject").strip()
    if not title.startswith(TAG):
        raise sap.NeedsAI("save_unverified")
    was = {n: v for n, v in pairs}
    out = drop_sale_text(form, pairs)
    if not out or not client.apply:
        return out
    sap.log(f"· {sap.BY_KEY[key]['label']} 템플릿의 옛 판매 글 비우기")
    client.write(sap.TEMPLATE_ACTION.format(key), pairs, f"{client.speedgo}{sst.TEMPLATE_LIST_PATH}?types={key}&no={no}",
                 "multipart" in (form.attrs.get("enctype") or "").lower(), sap.file_names(form))
    now_form, after = sap.edit_form(client.template_edit(key, no), key, no, need_default=False)
    now, mine = {n: v for n, v in after}, set(out) | ({"beayn"} if "beapath" in out else set())
    if sale_text(now_form, after) or any(now.get(n, "") != v for n, v in was.items() if n not in mine):
        raise sap.NeedsAI("save_unverified")
    return out


def prepare_ours(client, key: str, want: dict) -> dict:
    rows = sorted(all_templates(client, key), key=lambda r: want["title"] not in r[1])      # 제목이 같은 것부터 열어 본다
    stem, titles = want["title"].rsplit(" ", 1)[0], set()
    for no, text in rows:
        if not any(tag in text for tag in sap.OURS):
            continue                                        # 회원 것 — 열어 보지도 않는다
        form, pairs = sap.edit_form(client.template_edit(key, no), key, no, need_default=False)
        got = read_values(pairs)
        titles.add(got["title"])
        if got["title"].startswith(stem) and same_price(got, want) and all(sap.pair_value(pairs, n).strip() for n in NEED[key]):
            if promises(sap.pair_value(pairs, "asContent")):
                continue                                    # 회원이 대표의 글을 고쳤을 수 있다 — 옛것은 두고 지금 대표에서 새로 만든다(대표에도 있으면 아래에서 멈춘다)
            if sale_text(form, pairs):
                sap.coupang_gate(client, key)
            out = clear_ours(client, key, no, form, pairs)
            return {"status": "would_create" if out and not client.apply else "exists", **outline(got), **said_drop(out)}
    no = sst.parse_default_no(client.template_page(key, default_only=True))
    if not rows:
        raise sap.NeedsAI("no_basic_template")
    # 대표가 없으면 회원이 가장 나중에 만든 것부터 — 출고지·반품지가 채워진 것을 베낀다(대표로 바꾸지는 않는다)
    said = False
    for base in [no] if no else sorted((n for n, _ in rows), key=int, reverse=True):
        form, pairs = sap.edit_form(client.template_edit(key, base), key, base, need_default=bool(no))
        old = sap.pair_value(pairs, "subject").strip().startswith(sap.OURS) and bool(promises(sap.pair_value(pairs, "asContent")))      # 앞 판이 거짓 글까지 베낀 우리 것 — 회원이 제 글을 지워도 여기서 되살아난다
        said = said or old
        if not old and all(sap.pair_value(pairs, n).strip() for n in NEED[key]):
            break
    else:
        raise sap.NeedsAI("sale_promise" if said else "basic_blank")
    title = next(t for t in [want["title"]] + ["%s (%d)" % (want["title"], i) for i in range(2, 99)] if t not in titles)
    for name, value in (("no", "0"), ("subject", title), ("defaultSet", False), ("freeDelivery", want["free"]), ("rate", _num(want["rate"])), ("op_rate", _num(want["rate"])),
                        ("fee", "0"), ("sellerDiscount", str(want["discount"])), ("addPrice", str(want["add_price"])), ("delPrice", "0"), ("money100", "0")):
        sap.set_field(form, pairs, name, value)
    out = drop_sale_text(form, pairs)
    if promises(sap.pair_value(pairs, "asContent")):      # 그대로 가져오는 단 하나의 글 — 여기에 «1+1»이 있으면 회원이 고친다
        raise sap.NeedsAI("sale_promise")
    if key == "coupang":
        sap.set_field(form, pairs, "attributeUse", sap.MARKET_FIELDS[key]["attributeUse"])
        sap.set_field(form, pairs, "asPhone", re.sub(r"\D", "", sap.pair_value(pairs, "asPhone")))
    plan = {"title": title, "rate": float(want["rate"]), "add_price": want["add_price"], "discount": want["discount"], "free": want["free"]}
    sap.coupang_gate(client, key)
    if not client.apply:
        return {"status": "would_create", **plan, **said_drop(out)}
    sap.log(f"· {sap.BY_KEY[key]['label']} 템플릿 등록")
    client.write(sap.TEMPLATE_ACTION.format(key), pairs, f"{client.speedgo}{sst.TEMPLATE_LIST_PATH}?types={key}",
                 "multipart" in (form.attrs.get("enctype") or "").lower(), sap.file_names(form))
    old = {n for n, _ in rows}
    new = [n for n, _ in all_templates(client, key) if n not in old]
    if len(new) != 1:
        raise sap.NeedsAI("save_unverified")
    form, after = sap.edit_form(client.template_edit(key, new[0]), key, new[0], need_default=False)
    got = read_values(after)
    if got["title"] != title or not same_price(got, want) or sale_text(form, after) or any(sap.pair_value(after, n) != sap.pair_value(pairs, n) for n in KEPT.get(key, NEED[key])):
        raise sap.NeedsAI("save_unverified")
    if sst.parse_default_no(client.template_page(key, default_only=True)) != no:
        raise sap.NeedsAI("default_changed")                # 회원의 대표가 바뀌었다 — 바로 알린다
    return {"status": "created", **outline(got), **said_drop(out)}


def sale_price(m: dict, cost: int, ship: int | None) -> int | None:
    """이 템플릿으로 보내면 전송 목록에 찍힐 판매가(원) — 스피드고와 같은 순서·같은 소수 셈으로(전송 목록 320줄과 원 단위까지 맞춰 봄. 정수로 세면 10원 어긋나는 줄이 있다). 배송비를 모르면 None."""
    if m.get("free") is None or m["free"] and ship is None:
        return None
    base = math.ceil((cost * float(m["rate"]) + m["add_price"]) / 10) * 10
    return math.ceil(base * (100 - m["discount"]) / 100 / 10) * 10 + (ship if m["free"] else 0)


def _num(value) -> str:
    return "%g" % float(value)


def read_plan(data) -> tuple[list, dict]:
    groups = data.get("groups") if isinstance(data, dict) else None
    ok = isinstance(groups, list) and groups and all(isinstance(g, dict) and g.get("kind") in KINDS for g in groups)
    for g in groups if ok else []:
        rows = list((g.get("markets") or {}).values())
        ok = ok and all(isinstance(r, dict) and isinstance(r.get("rate"), (int, float)) and 1 <= r["rate"] <= 5 and isinstance(r.get("add_price"), int) for r in rows)
        if g["kind"] != "basic":
            ok = ok and rows and all(str(r.get("title") or "").startswith(TAG) and isinstance(r.get("discount"), int) and isinstance(r.get("free"), bool) for r in rows)
    if not ok:
        raise SpeedgoError(EXIT_USAGE, "입력은 GET api/precise/templates 의 plan 그대로입니다.")
    return groups, data.get("contact") if isinstance(data.get("contact"), dict) else {}


# ---- 어느 상점으로 가나 ------------------------------------------------------
SELLER = {"coupang": "cpVendorId", "elevenst": "esUserId", "lotteon": "loTrNo", "gmkt": "gmarketId", "iac": "auctionId"}      # 냥허브가 견줄 수 있는 번호 칸
HUB = {"gmkt": "esm", "iac": "esm"}


def hub_match(hub, biz_id: str, sellers: dict) -> dict:
    """{스피드고 마켓: 번호} → {스피드고 마켓: same·mine·check·other}. 물어보지 못한 마켓은 없다. 옥션·G마켓은 냥허브에서 한 마켓이라 따로 묻는다."""
    out = {}
    for ask in ({k: v for k, v in sellers.items() if k != "iac"}, {k: v for k, v in sellers.items() if k == "iac"}):
        if not ask:
            continue
        for _ in range(2):                          # 한 번 끊긴 것으로 회원에게 묻지 않는다
            try:
                rows = {r.get("market"): r for r in hub.biz_market_status(biz_id, {HUB.get(k, k): v for k, v in ask.items()}).get("markets") or [] if isinstance(r, dict)}
                break
            except NyangamoError:
                rows = None
        if rows is None:
            continue
        for k in ask:
            row = rows.get(HUB.get(k, k)) or {}
            say = {"same": "same", "other": "check"}.get(row.get("seller_match"), "mine")
            out[k] = "other" if row.get("seller_biz") == "other" and say != "same" else say
    return out


WORST = ("same", "mine", "check", "other")


def read_shops(cfg: dict, hub, domeme_id: str) -> dict:
    """켠 마켓마다 {match, name, fp, ids}. 이 도매매 로그인에 이어진 상점은 회원이 직접 넣은 것이라 어긋나는 것이 없으면 이 사업자 것으로 본다. 상점이 여럿인데 모두 이 사업자 것인지 모르거나, 냥허브에 물어보지 못했으면 check."""
    vals, on = cfg["_values"], [m for m in sst.MARKETS if cfg["markets"][m["key"]]["switch"]]
    try:
        all_biz = [b for b in (hub.biz_list().get("businesses") or []) if isinstance(b, dict)] if hub and domeme_id else []
    except NyangamoError:
        all_biz = []
    biz = match_biz(all_biz, domeme_id)[0] if all_biz else None
    names = lambda rows: {s for b in rows for m in b.get("markets") or [] if isinstance(m, dict) and m.get("market") == "smartstore" for s in [_shop(m.get("shop"))] if s}
    mine, theirs = names([biz] if biz else []), names(b for b in all_biz if b is not biz)
    slots = {m["key"]: cfg["markets"][m["key"]]["account_slots"] or [1] for m in on}
    found = {m["key"]: [] for m in on}
    for n in range(1, max([max(v) for v in slots.values()] or [0]) + 1) if biz else ():
        here = {m["key"]: vals.get(m["slots"][n - 1]) or "" for m in on if n in slots[m["key"]]}
        got = hub_match(hub, biz["id"], {k: v for k, v in here.items() if v and k != "smartstore"})
        for k in here:
            if k == "smartstore":                           # 번호 종류가 달라 이름으로만 견준다
                name = _shop(vals.get("ssShopID" + ("" if n == 1 else str(n))))
                got[k] = "same" if name and name in mine else "other" if name and name in theirs else "check" if mine else "mine"
            found[k].append(got.get(k, "check"))
    out = {}
    for m in on:
        key, name = m["key"], str(vals.get("ssShopID") or "").strip() if m["key"] == "smartstore" else ""
        if len(slots[key]) > 1:
            name = " · ".join(str((vals.get("ssShopID" + ("" if n == 1 else str(n))) if key == "smartstore" else "") or sst.mask_id(vals.get(m["slots"][n - 1], ""))) for n in slots[key])
        raw = "|".join([key, domeme_id.lower()] + [str(vals.get(f) or "") for f in dict.fromkeys([*m["fields"], *m["slots"]]) if "Key" not in f] + [str(n) for n in cfg["markets"][key]["account_slots"]])
        worst = max(found[key] or ["check"], key=WORST.index)
        out[key] = {"match": "check" if worst == "mine" and len(slots[key]) > 1 else worst, "name": name or sst.mask_id(vals.get(SELLER.get(key) or m["seller"], "")), "fp": _mark(raw),
                    "ids": [_mark("%s|%s" % (key, vals[f])) for f in (m["slots"][n - 1] for n in slots[key]) if vals.get(f)]}
    return out


def _mark(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _shop(name) -> str:
    return re.sub(r"\s+", "", str(name or "")).lower()


class Once:
    """한 번 준비하는 동안 같은 화면을 다시 읽지 않는다 — 묶음마다 같은 목록·템플릿을 또 열던 것. 저장하면 모두 잊고 새로 읽는다."""
    READS = ("template_list", "template_page", "template_edit")

    def __init__(self, client):
        self.client, self.have = client, {}

    def __getattr__(self, name):
        real = getattr(self.client, name)
        if name not in self.READS:
            return real

        def read(*args, **more):
            key = (name, args, tuple(sorted(more.items())))
            if key not in self.have:
                self.have[key] = real(*args, **more)
            return self.have[key]
        return read

    def write(self, *args, **more):
        self.have.clear()
        try:
            return self.client.write(*args, **more)
        finally:
            self.have.clear()


def prepare(client, data, hub=None) -> dict:
    client = Once(client)
    groups, contact = read_plan(data)
    cfg = sst.parse_config(client.config_with_login())
    out: dict = {g.get("id") or g["kind"]: {} for g in groups}
    for g in sorted(groups, key=lambda g: KINDS.index(g["kind"])):      # 기본 먼저 — 나머지는 그 대표를 베낀다
        for key in sap.MARKET_KEYS:
            box = out[g.get("id") or g["kind"]]
            if not cfg["markets"][key]["switch"]:
                box[key] = {"status": "off", "reason": "switch_off"}
                continue
            try:
                want = (g.get("markets") or {}).get(key)
                own = g["kind"] == "basic" or not want      # 권장가격 단계에 값이 없는 마켓(쿠팡)은 회원의 대표 템플릿 그대로
                box[key] = prepare_basic(client, key, want, contact) if own else prepare_ours(client, key, want)
            except sap.NeedsAI as exc:
                box[key] = {"status": "needs_ai", "reason": exc.reason}
    return {"groups": out, "shops": read_shops(cfg, hub, login_id()), "_secrets": {**cfg["_values"], **{k: str(v) for k, v in contact.items()}}}


def coupang(client, step: str) -> dict:
    """쿠팡 템플릿 하나 — 회원의 대표를 베껴 만들고 대표는 바꾸지 않는다. step = nyang-<단계>-<최소 마진>-<한도>."""
    m = re.fullmatch(r"nyang-([a-z0-9+]+)-(\d+)-(\d+)", step)
    tiers = price_tiers("coupang", int(m[2]), int(m[3])) if m else {}
    if not m or m[1] not in tiers:
        raise SpeedgoError(EXIT_USAGE, "단계는 nyang-t18-%d-%d 꼴입니다." % (PRICE_MARGIN, PRICE_CAP))
    if not sst.parse_config(client.config_with_login())["markets"]["coupang"]["switch"]:
        return {"status": "off", "reason": "switch_off"}
    client.coupang, want = True, tiers[m[1]]
    try:
        out = prepare_ours(client, "coupang", {"title": price_title(want), **want})
    except sap.NeedsAI as exc:
        return {"status": "needs_ai", "reason": exc.reason}
    return {**out, "default": False, "step": step}


# ---- 전송 창 ----------------------------------------------------------------
FIELDS = (("rate", "rate"), ("op_rate", "op_rate"), ("add", "addPrice"), ("cut", "delPrice"), ("discount", "sellerDiscount"))
# 마켓을 켜는 체크 칸(실제 전송 창에서 읽음, 12-24 — 창의 bulkProductMarkets 와 같다). sstore·cstore… 는 체크 칸이 아니라 «어느 상점 계정으로» 고르는 칸이다
BOXES = {"smartstore": "we1", "coupang": "we2", "elevenst": "we3", "lotteon": "we6", "iac": "we9", "gmkt": "we10"}


def window_js(group: dict) -> str:
    """전송 창에서 실행할 JS — 마켓마다 지금 고른 템플릿과 값을 읽어 JSON 으로 돌려준다. 읽기만 한다."""
    want = {k: {"p": PREFIX[k], "box": BOXES.get(k, ""), "title": (group["markets"].get(k) or {}).get("title", "")} for k in sap.MARKET_KEYS}
    return who.one_line("""(function(W,F){var q=function(n){return document.querySelector('[name="'+n+'"]')},t=function(o){return o?(o.textContent||'').trim():''},out={};
Object.keys(W).forEach(function(m){var w=W[m],s=q(w.p+'_template'),b=w.box?q(w.box):null,r;if(!s){out[m]=null;return}
r={options:[].filter.call(s.options,function(o){return w.title&&t(o)===w.title}).length,title:t(s.options[s.selectedIndex]),checked:b?!!b.checked:null};F.forEach(function(f){var e=q(w.p+'_'+f[1]);r[f[0]]=e?String(e.value).trim():''});out[m]=r});
return JSON.stringify({markets:out})})(%s,%s)""" % (who.lit(want), who.lit(FIELDS)))


def picks(group: dict) -> str:
    """전송 창에서 고를 것 — 브라우저 도구 한 번으로."""
    name = lambda k: "%s(%s)" % (BOXES[k], sap.BY_KEY[k]["label"])
    return "전송 창에서 템플릿 고르기 — browser_fill_form 한 번으로. 제목이 글자까지 같은 것만, 목록에 없으면 고르지 않고 다음으로 간다. 한 번에 안 들어간 칸만 browser_click 으로 하나씩 고친다. 상점 계정 칸(sstore·cstore …)은 건드리지 않는다.\n%s\n     켠다: %s · 끈다: %s" % (
        "\n".join("     %s(%s 템플릿) → %s" % (PREFIX[k] + "_template", sap.BY_KEY[k]["label"], m["title"]) for k, m in group["markets"].items()),
        " ".join(name(k) for k in group["markets"] if k in BOXES), " ".join(name(k) for k in BOXES if k not in group["markets"]) or "없음")


def window_steps(group: dict, tick: dict, pick: bool) -> str:
    """전송 창에서 할 일 — 고르는 것은 브라우저 도구로(JS 는 읽기만 된다), 읽는 것은 JS 로."""
    out = [picks(group)] if pick else []             # 고르는 데 시간이 걸린다 — 5분만 쓰는 계정 확인은 고른 다음에
    out.append("어느 계정인지 — " + who.steps(tick["nonce"]))
    out.append("%s전송 창에서 이 JS 를 한 번 실행하고 답을 파일에 그대로 둔다(읽기만). 전송은 아직 누르지 않는다.\n%s" % ("고른 값이 다 바뀌었는지 보게 " if pick else "", window_js(group)))
    return "\n".join("%d. %s" % (i, s) for i, s in enumerate(out, 1))


def check_window(group: dict, window) -> list[dict]:
    """읽은 전송 창 ↔ 보낼 묶음 → 틀린 것 [{market, reason}] (빈 목록 = 보내도 됨). 못 읽은 값은 «맞음»이 아니다."""
    wins, bad = (window or {}).get("markets") if isinstance(window, dict) else None, []
    wins = wins if isinstance(wins, dict) else {}
    dec = lambda v: sap._dec(str(v)) if v is not None and str(v).strip() else None
    for key in sap.MARKET_KEYS:
        want, got = group["markets"].get(key), wins.get(key)
        if not want:
            if isinstance(got, dict) and got.get("checked"):
                bad.append({"market": key, "reason": "extra_market"})      # 이번에 안 보낼 마켓이 켜져 있다
            continue
        title = str(got.get("title") or "").strip() if isinstance(got, dict) else ""
        if not isinstance(got, dict):
            why = "unread"
        elif title != want["title"]:
            why = "leftover" if title.startswith(sap.OURS) else "missing" if not got.get("options") else "not_selected"
        elif got.get("options") != 1:
            why = "same_title"                                          # 같은 제목이 둘 — 어느 것인지 모른다
        elif got.get("checked") is not True:
            why = "unchecked" if got.get("checked") is False else "check_unread"
        elif any(dec(got.get(k)) is None for k in ("rate", "op_rate", "add", "discount")):
            why = "blank"
        elif dec(got["rate"]) != Decimal(str(want["rate"])) or want["title"].startswith(sap.OURS) and dec(got["op_rate"]) != Decimal(str(want["rate"])):      # 옵션 요율도 — 회원 템플릿은 둘을 다르게 둘 수 있다
            why = "rate"
        elif dec(got["add"]) - (dec(got.get("cut")) or 0) != want["add_price"] or dec(got["discount"]) != want["discount"]:
            why = "price"
        else:
            continue
        bad.append({"market": key, "reason": why})
    return bad if group["markets"] else [{"market": "", "reason": "no_market"}]


def read_group(data) -> dict:
    markets = data.get("markets") if isinstance(data, dict) else None
    if not isinstance(markets, dict) or set(markets) - set(sap.MARKET_KEYS) or not all(
            isinstance(m, dict) and m.get("title") and all(isinstance(m.get(k), (int, float)) for k in ("rate", "add_price", "discount")) for m in markets.values()):
        raise SpeedgoError(EXIT_USAGE, "입력은 POST api/precise/send 답의 group 그대로입니다.")
    return data


def reader(args):
    return sap.ApplyClient(speedgo_base=args.speedgo_base, login_base=args.login_base, session_cache=args.session_cache,
                           js_login_url=args.js_login_url, apply=args.apply, delay=tuple(args.delay))


def who_file() -> str:
    """기본 전송에서 «누구 창인가» 표를 두는 곳 — window --pick 이 쓰고 check 가 한 번 쓰고 지운다."""
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".nyangamo", "send_who.json")


def group_key(group: dict) -> str:
    return hashlib.sha256(json.dumps(group, sort_keys=True).encode()).hexdigest()[:16]


def give_ticket(group: dict) -> dict:
    tick = dict(who.ticket(), group=group_key(group))
    os.makedirs(os.path.dirname(who_file()), exist_ok=True)
    with open(who_file(), "w", encoding="utf-8") as fh:
        json.dump(tick, fh)
    return tick


def take_ticket(group: dict) -> dict | None:
    """한 번 쓰면 없어진다 — 앞 묶음에서 확인한 것을 다음 묶음에 쓰지 않게."""
    try:
        with open(who_file(), encoding="utf-8") as fh:
            tick = json.load(fh)
        os.remove(who_file())
    except (OSError, ValueError):
        return None
    return tick if tick.get("group") == group_key(group) else None


AHEAD_SAY = {"would_create": "만들 것", "created": "새로 만듦", "exists": "이미 있음", "own": "쓰시던 대표 템플릿"}


def _todo(res: dict) -> None:
    """보낼 때 막힐 것 — 지금 한 번 알린다."""
    if res.get("todo"):
        print("사용자에게 이렇게 말하기(그대로): «보내기 전에 이것만 해 두면 멈추지 않아요. 지금 하실 일: %s.»" % " · ".join(res["todo"]))


def states(groups: dict) -> list:
    return [r["status"] for g in groups.values() for r in g.values()]


def told(groups: dict) -> str:
    """준비한 것 한 줄 + 못 만든 마켓마다 한 줄."""
    have = states(groups)
    lines = [" · ".join("%s %d" % (say, have.count(k)) for k, say in AHEAD_SAY.items() if k in have)]
    dropped = [r for g in groups.values() for r in g.values() if r.get("left_out")]
    if dropped:
        lines.append("- 사용자에게 이렇게 말하기(그대로): «대표 템플릿에 있던 판매 글(%s)은 상품마다 맞지 않아 냥아모 템플릿에는 넣지 않았어요. 쓰시던 대표 템플릿은 그대로예요.%s»" % (
            " · ".join(dict.fromkeys(n for r in dropped for n in r["left_out"])), " 그 글에 배송·반품 같은 안내가 있었다면 설정의 A/S 안내에 넣어 주세요." if any(r.get("notice") for r in dropped) else ""))
    lost = dict.fromkeys((sap.BY_KEY[key]["label"], r["reason"]) for g in groups.values() for key, r in g.items() if r["status"] == "needs_ai")
    return "\n".join(lines + ["- %s: 못 만듦(%s) — guides/playbooks/speedgo-send.md 1 의 그 이유대로 한 줄만 알린다. 같은 명령을 되풀이하지 않는다." % x for x in lost])


def go(app, client, hub=None) -> tuple:
    """보내기 직전 준비를 한 번에 — 앱의 plan 받기 → 준비 → 앱에 올리기 → (모두 됐나, 글). 연락처와 긴 JSON 은 찍지 않는다."""
    res = app("GET", "api/precise/templates")
    if not res.get("ok"):
        raise SpeedgoError(EXIT_USAGE, "앱에서 준비할 값을 받지 못했습니다: %s" % (res.get("error") or res.get("code")))
    got = prepare(client, res["plan"], hub)
    text = "전송 템플릿 %d묶음: %s" % (len(got["groups"]), told(got["groups"]))
    if client.apply:
        back = app("POST", "api/curation/template", {"groups": got["groups"], "shops": got["shops"]})
        if not back.get("ok"):
            raise SpeedgoError(EXIT_USAGE, "앱에 올리지 못했습니다: %s — 만든 템플릿은 그대로 있습니다." % (back.get("error") or back.get("code")))
    return "needs_ai" not in states(got["groups"]), text


def ahead(args) -> int:
    """미리 준비. 전송 직전의 확인(prepare)은 그대로 따로 한다 — 여기서 만든 것은 그때 «이미 있음»이 된다."""
    from nyangamo_set import app_call
    res = app_call("GET", "api/curation/template?ahead=1")
    if not res.get("ok"):
        print("앱에서 준비할 값을 받지 못했습니다(%s) — 나중에 다시 해도 됩니다. 보내기 직전에 한 번 더 확인합니다." % (res.get("error") or res.get("code")))
        return EXIT_USAGE
    if not res.get("ahead"):
        print("미리 만들 템플릿이 없습니다.")
        if res.get("look"):                                 # 정밀을 쓰면 어느 상점으로 가는지는 읽어 둔다
            try:
                cfg = sst.parse_config(reader(args).config_with_login())
            except SpeedgoError as exc:
                print(exc.message)
                return exc.code
            res = app_call("POST", "api/curation/template", {"groups": {}, "shops": read_shops(cfg, NyangamoClient(base_url=API_BASE_DEFAULT, timeout=25), login_id()), "ahead": True})
        _todo(res)
        return EXIT_OK
    try:
        got = prepare(reader(args), res["plan"], NyangamoClient(base_url=API_BASE_DEFAULT, timeout=25))
    except SpeedgoError as exc:
        print(exc.message)
        return exc.code
    print("전송 템플릿 미리 준비: " + told(got["groups"]))
    if args.apply:
        back = app_call("POST", "api/curation/template", {"groups": got["groups"], "shops": got["shops"], "ahead": True})
        if not back.get("ok"):
            print("앱에 알리지 못했습니다(%s). 만든 템플릿은 그대로 쓸 수 있습니다." % (back.get("error") or back.get("code")))
            return EXIT_USAGE
        _todo(back)
    return sap.EXIT_NEEDS_AI if "needs_ai" in states(got["groups"]) else EXIT_OK


def first_coupang(args) -> int:
    from nyangamo_set import app_call
    try:
        step = args.step or next((g["id"] for g in (app_call("GET", "api/precise/templates").get("plan") or {}).get("groups", []) if g["kind"] == "nyang"), "nyang-t18-%d-%d" % (PRICE_MARGIN, PRICE_CAP))
        out = coupang(reader(args), step)
    except SpeedgoError as exc:
        sap.log(exc.message)
        return exc.code
    print(json.dumps({"ok": out["status"] in ("would_create", "created", "exists"), "account": login_id(), **out}, ensure_ascii=False))
    return sap.EXIT_NEEDS_AI if out["status"] == "needs_ai" else EXIT_OK


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="스피드고 전송 템플릿 준비 · 전송 창 대조(기본 dry-run)")
    ap.add_argument("command", choices=["go", "ahead", "coupang", "prepare", "report", "window", "check"])
    ap.add_argument("--input", help="입력 JSON 경로 · - = stdin")
    ap.add_argument("--window", help="check: window 가 읽어 온 JSON 파일")
    ap.add_argument("--who", action="append", default=[], help="check: 계정 읽기 JS 의 답(두 번)")
    ap.add_argument("--step", default="", help="coupang: 만들 단계(안 주면 앱에 묻는다)")
    ap.add_argument("--pick", action="store_true", help="window: 그 묶음 템플릿을 고른다")
    ap.add_argument("--apply", action="store_true", help="go·prepare·ahead: 실제로 만든다(없으면 dry-run)")
    ap.add_argument("--delay", nargs=2, type=float, default=[0.8, 2.5], metavar=("MIN", "MAX"))
    ap.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    ap.add_argument("--login-base", default=DEFAULT_LOGIN)
    ap.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
    ap.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    if args.command == "ahead":
        return ahead(args)
    if args.command == "go":
        from nyangamo_set import app_call
        try:
            good, text = go(app_call, reader(args), NyangamoClient(base_url=API_BASE_DEFAULT, timeout=25))
        except SpeedgoError as exc:
            print(exc.message)
            return exc.code
        print(text)
        return EXIT_OK if good else sap.EXIT_NEEDS_AI
    if args.command == "coupang":
        return first_coupang(args)
    if not args.input:
        ap.error("--input 에 입력 JSON 경로가 필요합니다.")
    try:
        data = sap.read_input(args.input)
        if args.command == "report":
            from nyangamo_set import app_call
            res = app_call("POST", "api/curation/template", data)
            print(json.dumps(res, ensure_ascii=False))
            return EXIT_OK if res.get("ok") else EXIT_USAGE
        if args.command == "window":
            group = read_group(data)
            print(window_steps(group, give_ticket(group), args.pick))
            return EXIT_OK
        if args.command == "check":
            if not args.window:
                raise SpeedgoError(EXIT_USAGE, "--window 에 전송 창에서 읽은 JSON 이 필요합니다.")
            group, look = read_group(data), sap.read_input(args.window)
            tick, bad = take_ticket(group), check_window(group, look)
            if not bad:                                     # 창이 맞을 때만 묻는다 — 스피드고를 한 번 더 읽는 일이다
                reason = who.why(who.look(args.who, tick), tick, who.mine(reader(args)))
                bad = [{"market": "", "reason": reason}] if reason else []
                if reason:
                    sap.log(who.WHY[reason] + " — " + who.HOW)
            print(json.dumps({"ok": not bad, "bad": bad}, ensure_ascii=False))
            return sap.EXIT_NEEDS_AI if bad else EXIT_OK
        res = prepare(reader(args), data, NyangamoClient(base_url=API_BASE_DEFAULT, timeout=25))
    except SpeedgoError as exc:
        sap.log(exc.message)
        print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code
    bad = any(r["status"] == "needs_ai" for g in res["groups"].values() for r in g.values())
    out = sst.scrub({"ok": not bad, "dry_run": not args.apply, "groups": res["groups"], "shops": res["shops"]}, {k: v for k, v in res["_secrets"].items() if not k.startswith("ssShopID")})      # 스토어 이름은 회원이 보고 확인한다
    print(json.dumps(out, ensure_ascii=False))
    return sap.EXIT_NEEDS_AI if bad else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
