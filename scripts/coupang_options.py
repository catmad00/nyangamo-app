#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡이 옵션 때문에 거절한 상품의 «쿠팡옵션정보수정» 칸을 도매매 옵션 이름으로 채운다(기본·정밀 공용, AI 없이).

    python3 scripts/coupang_options.py --item-no N                 # 미리보기 — 채울 값만 보여 준다
    python3 scripts/coupang_options.py --item-no N [--count 개수] --apply   # 저장하고 다시 읽어 확인한 뒤, 재전송까지 하는 JS 하나를 찍는다
    python3 scripts/coupang_options.py --item-no N --result        # 재전송 뒤 — 쿠팡에 올라갔는지 전송 목록에서 읽는다

스크립트는 전송하지 않는다 — 찍은 JS 가 피클 브라우저의 전송실패리스트에서 화면의 «선택상품재전송» 단추를 한 번 누른다(재전송 주소를 직접 부르면 무엇이 나가는지 확인하지 못했다).
JS 는 그 화면이 금고의 계정이고, 이 상품 한 줄뿐이고, 옵션 링크가 있고, «해당마켓에서만»일 때만 누른다. 같은 JS 를 또 돌려도 두 번 누르지 않고 지금 상태만 알린다.
지키는 선
- 전송실패 줄에 «쿠팡옵션정보수정» 링크가 있는 상품만(거절 글은 그때그때 달라 글로 가리지 않는다). 이미 올라가 있으면 아무것도 하지 않고 알린다.
- 빈 칸만 채운다. 어느 칸의 값인지 확실하지 않거나, 다 못 채우거나, 채운 값이 옵션끼리 겹치면 저장하지 않는다(지어내지 않는다).
- 상품마다 하루에 한 번. 또 거절되면 되풀이하지 않고 결과로 적는다.
- 화면 모양은 12-26 실제 팝업에서 읽었다(docs/speedgo-send-facts.md «쿠팡 옵션정보»).

종료코드: 0 정상(이미 올라가 있음 포함) · 2 사용법 · 3 연결 실패 · 4 로그인 실패 · 5 채울 수 없음 → 거절된 그대로 적는다 · 10 오늘 이미 한 번 했음
"""
from __future__ import annotations

import argparse
import html as _html
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import ROOT, read_json, take_turn, write_json  # noqa: E402
import speedgo_who as who  # noqa: E402
from speedgo_cleanup import SEND_LIST_PATH, Cleaner, _ItemGoForm, results  # noqa: E402
from speedgo_mybox_delete import EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, SpeedgoError, account_key, looks_logged_out  # noqa: E402

EXIT_DONE = 10
VALUE_SAID = "허용되지 않는 구매옵션"            # 옵션 이름이 겹친 거절과 달리 고치는 칸이 생기지 않는다
POPUP = "/popup_market/popup_editCoupangItem.php"
ONCE = 86400
NAME_RE = re.compile(r"\[(\d+(?:_\d+)*)\]\s*</span>\s*([^<]+)")
BOX_RE = re.compile(r"^(\d+(?:_\d+)*)___(inputValues|usableUnits)(\d+)$")
SIZE_RE = re.compile(r"^(?:\d{0,2}X{0,4}[SML]|FREE|프리(?:사이즈)?|(?:특?대|중|소)형?|\d{2,3}(?:\.\d)?(?:mm|cm|호)?(?:\s*[-~]\s*\d{2,3}(?:\.\d)?(?:mm|cm|호)?)?)(?:\s*\([^)]*\))?$", re.I)
COLOR_RE = re.compile(r"블랙|화이트|그레이|네이비|베이지|브라운|레드|블루|그린|옐로우?|핑크|퍼플|오렌지|아이보리|카키|와인|민트|스카이|실버|골드|차콜|크림|라벤더|버건디|투명|검정|흰색|회색|남색|갈색|빨강|파랑|초록|노랑|분홍|보라|주황")
QTY_RE = re.compile(r"(\d+)\s*(개|입|P|박스|세트)(?![가-힣A-Za-z])", re.I)
QTY_UNIT = {"입": "개", "P": "개"}


class No(Exception):
    """채울 수 없다 — 까닭 한 줄."""


def read_popup(html: str) -> tuple:
    """팝업 → (보낼 칸 전부 [(이름, 값)], [{code, name, cells: [{label, name, value, unit, units}]}])."""
    parser = _ItemGoForm(form_id="coupangForm")
    parser.feed(html)
    parser.close()
    now, rows = dict(parser.fields), {}
    for code, name in NAME_RE.findall(html):
        rows[code] = {"code": code, "name": _html.unescape(name).strip(), "cells": []}
    for part in re.split(r"<th\b", html)[1:]:
        label = re.match(r"[^>]*>\s*([^<]+)", part)
        for name in re.findall(r'\bname="([^"]+)"', part):
            m = BOX_RE.match(name)
            if m and m[2] == "inputValues" and m[1] in rows and name in now:
                unit = "%s___usableUnits%s" % (m[1], m[3])
                rows[m[1]]["cells"].append({"label": _html.unescape(label[1]).strip() if label else "", "name": name, "value": now[name].strip(),
                                            "unit": unit if unit in now else "", "units": parser.options.get(unit, []), "picks": parser.options.get(name)})
    if not rows or not all(r["cells"] for r in rows.values()):
        raise No("옵션 칸을 읽지 못했습니다")
    return parser.fields, list(rows.values())


def _color(part: str) -> str:
    """«라이딩네오프렌장갑(블랙)» → «블랙». 괄호 안이 색이면 그것만, 아니면 적힌 그대로."""
    inside = [t.strip() for t in re.findall(r"\(([^)]*)\)", part) if COLOR_RE.search(t)]
    return inside[0] if len(inside) == 1 else part


def split_name(name: str) -> dict:
    """옵션 이름 → {size, color}. 어느 쪽인지 확실하지 않은 것은 넣지 않는다."""
    parts = [p.strip() for p in name.split("/") if p.strip()]
    sizes, rest = [p for p in parts if SIZE_RE.match(p)], [p for p in parts if not SIZE_RE.match(p)]
    out = {}
    if len(sizes) == 1:
        out["size"] = sizes[0]
    if len(rest) == 1 and (sizes or COLOR_RE.search(rest[0])):
        out["color"] = _color(rest[0])
    elif len(rest) == 2 and not sizes and sum(bool(COLOR_RE.search(p)) for p in rest) == 1:
        rest.sort(key=lambda p: not COLOR_RE.search(p))
        out = {"color": _color(rest[0]), "size": rest[1]}
    return out


def _quantity(name: str, units: list, count: int) -> tuple:
    found = QTY_RE.findall(name)
    if len(found) > 1:
        raise No("«%s»에 개수가 둘 이상입니다" % name)
    if not found and not count:
        raise No("한 번에 보내는 개수를 모릅니다 — 상세에 적힌 개수를 --count 로 주세요")
    n, unit = (found[0][0], QTY_UNIT.get(found[0][1].upper(), found[0][1])) if found else (str(count), "개")
    if units and unit not in units:
        raise No("단위 «%s»가 화면에 없습니다" % unit)
    return n, unit


def plan(rows: list, count: int = 0) -> dict:
    """빈 칸에 넣을 값 {칸 이름: 값}. 하나라도 확실하지 않으면 No."""
    out, seen = {}, set()
    for r in rows:
        got, full = split_name(r["name"]), []
        for c in r["cells"]:
            value = c["value"]
            if not value:
                if "사이즈" in c["label"]:
                    value = got.get("size", "")
                elif "색상" in c["label"]:
                    value = got.get("color", "")
                elif "수량" in c["label"]:
                    value, unit = _quantity(r["name"], c["units"], count)
                    if c["unit"]:
                        out[c["unit"]] = unit
                if not value:
                    raise No("«%s»에서 «%s» 값을 확실히 읽지 못했습니다" % (r["name"], c["label"]))
                if c["picks"] is not None and value not in c["picks"]:
                    raise No("«%s» 목록에 «%s»가 없습니다" % (c["label"], value))
                out[c["name"]] = value
            full.append((c["label"], value))
        if tuple(full) in seen:
            raise No("채워도 옵션끼리 값이 같습니다: %s" % r["name"])
        seen.add(tuple(full))
    return out


def _marks() -> tuple:
    path = os.path.join(ROOT, "coupang-options.json")
    return path, read_json(path) or {}


def tried(no: str, clock=time.time) -> bool:
    """이 계정에서 오늘 이미 채워 재전송하게 했나."""
    return clock() - _marks()[1].get("%s:%s" % (account_key(), no), 0) < ONCE


def fresh(no: str, clock=time.time) -> bool:
    """방금 재전송하게 했나 — 전송 목록의 실패 줄이 아직 옛 것일 수 있다."""
    return clock() - _marks()[1].get("%s:%s" % (account_key(), no), 0) < 240


def _mark(no: str) -> None:
    path, have = _marks()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_json(path, {**{k: t for k, t in have.items() if time.time() - t < ONCE}, "%s:%s" % (account_key(), no): int(time.time())})


def _popup(sg: Cleaner, params: dict) -> str:
    r = sg._get(sg.speedgo + POPUP, params=params)
    if r.status_code != 200:
        raise SpeedgoError(EXIT_NETWORK, "HTTP %s" % r.status_code)
    r.encoding = "utf-8"
    if looks_logged_out(r.text):
        raise SpeedgoError(EXIT_AUTH, "스피드고가 로그아웃 상태로 응답했습니다.")
    return r.text


AGAIN_JS = """(async function(N,K,ID,SHOP){var key='nyAgain:'+N,w=window.__nyAgain;
if(w&&w.n===N&&w.state!=='stop')return w;w=window.__nyAgain={n:N,state:'check',why:''};
var stop=function(t){w.state='stop';w.why=t;return w},wait=function(ms){return new Promise(function(r){setTimeout(r,ms)})},old=+(localStorage.getItem(key)||0);
if(Date.now()-old<864e5){w.state='clicked';w.why='already';return w}
var box=document.querySelectorAll('input[name="item[]"]');
if(!/status=ERROR/.test(location.search)||!/types=coupang/.test(location.search))return stop('page');
if(box.length!==1||box[0].value!==N)return stop('rows');
if(!Array.prototype.some.call(document.querySelectorAll('[onclick],a[href]'),function(e){return ((e.getAttribute('onclick')||'')+(e.getAttribute('href')||'')).replace(/[\\s']/g,'').indexOf('editCoupangItem('+N+',')>=0}))return stop('link');
WHO
for(var i=0;i<40&&!(window.__nyWho&&window.__nyWho.n===K&&window.__nyWho.id&&window.__nyWho.shop);i++)await wait(250);
var me=window.__nyWho||{};if(me.n!==K||!me.id||!me.shop)return stop('who_unread');if(me.id!==ID)return stop('who_other');if(me.shop!==SHOP)return stop('who_left');
if(typeof window.itemUpdate!=='function')return stop('button');
if(!box[0].checked)box[0].click();if(!box[0].checked)return stop('check');
window.itemUpdate();await wait(400);
var pop=document.querySelector('#pup_pup_update1'),cur=pop&&pop.querySelectorAll('.layer10_btn a.cur'),cnt=pop&&pop.querySelector('.itemCnt'),go=pop&&pop.querySelectorAll('.pup_update');
if(!pop||cur.length!==1||cur[0].getAttribute('data-update-scope')!=='current'||!cnt||cnt.textContent.trim()!=='1'||!go||go.length!==1)return stop('popup');
localStorage.setItem(key,String(Date.now()));if(!localStorage.getItem(key))return stop('storage');
w.state='clicked';go[0].click();return w})(%s,%s,%s,%s)"""
STOPS = "page·rows = 위 주소를 새로 열고 다시 · who_… = start-ready.md «피클 브라우저 로그인 맞추기» 뒤 다시 · 그 밖 = 누르지 말고 거절된 그대로 적기"


def again_js(no: str, own: dict, tick: dict) -> str:
    """전송실패리스트에서 이 상품 한 줄만 다시 보내는 JS — 계정까지 브라우저 안에서 맞대 보고 단추를 한 번 누른다."""
    n = tick["nonce"]
    return (AGAIN_JS % tuple(json.dumps(v) for v in (no, n, who.digest(n, own["id"]), who.digest(n, own["shop"])))).replace("WHO\n", who.load_js(n) + "\n", 1)


def again_url(sg: Cleaner, no: str) -> str:
    return "%s%s?status=ERROR&types=coupang&dateType=7&pageLimit=10&b2bStatus=0&itemNos=%s" % (sg.speedgo, SEND_LIST_PATH, no)


def result(sg: Cleaner, no: str) -> tuple:
    """재전송 뒤 쿠팡 목록을 읽는다 → (종료코드, 글)."""
    got = results(sg, "coupang", [no])
    if no in got["live"]:
        return EXIT_OK, "쿠팡에 올라갔습니다 — ok:true 로 적으세요."
    if no in got["failed"]:
        return EXIT_PARTIAL, "아직 실패 줄뿐입니다: %s\n  재전송하고 2분이 안 됐으면 조금 뒤 같은 명령을 한 번만 더, 그래도 이러면 이 까닭 그대로 ok:false 로 적습니다. 다시 채우거나 누르지 않습니다." % (got["notes"].get(no) or "까닭은 그 줄에서")
    return EXIT_PARTIAL, "성공 줄도 실패 줄도 없습니다 — 보내는 중일 수 있으니 조금 뒤 같은 명령을 한 번만 더."


def fix(sg: Cleaner, no: str, count: int, apply: bool, own=None) -> tuple:
    """→ (종료코드, 글)."""
    state = results(sg, "coupang", [no])
    if no in state["live"]:
        return EXIT_OK, "쿠팡에 이미 올라가 있습니다 — 다시 보내지 말고 ok:true 로 적으세요."
    if no not in state["failed"]:
        return EXIT_PARTIAL, "쿠팡 전송실패 목록에 이 상품이 없습니다 — 단추를 누르지 않습니다."
    if tried(no):
        return EXIT_DONE, "오늘 이미 한 번 채웠습니다 — 되풀이하지 않습니다. 재전송을 눌렀으면 그 결과를, 누르지 않았거나 모르겠으면 거절된 그대로 적으세요."
    if no not in state["options"]:
        why = state["notes"].get(no, "")
        return EXIT_PARTIAL, ("쿠팡이 이 카테고리에서 옵션 값을 받지 않았습니다: %s\n  고치는 칸(«쿠팡옵션정보수정» 링크)이 없는 거절이라 이 명령으로 채울 수 없습니다. 값을 바꿔 가며 다시 보내지 말고 이 까닭 그대로 적으세요 — 회원에게는 «쿠팡은 이 까닭으로 빠졌고, 올라간 다른 마켓은 그대로 팔립니다»." % why
                              if VALUE_SAID in why else "옵션 때문에 거절된 줄이 아닙니다(«쿠팡옵션정보수정» 링크 없음)%s — 거절된 그대로 적으세요." % (": " + why if why else ""))
    params = {"itemNo": no, "errorDetail": state["options"][no]}
    try:
        fields, rows = read_popup(_popup(sg, params))
        put = plan(rows, count)
    except No as exc:
        return EXIT_PARTIAL, "채우지 않았습니다: %s. 거절된 그대로 적으세요." % exc
    lines = ["  %s → %s" % (r["name"], " · ".join("%s %s%s" % (c["label"], put.get(c["name"], c["value"]), put.get(c["unit"], "") if c["unit"] else "") for c in r["cells"])) for r in rows]
    if not apply:
        return EXIT_OK, "\n".join(["미리보기 — 채울 칸 %d개(--apply 로 저장)" % len(put)] + lines)
    me = (own or _own)()                                   # 저장하기 전에 — 계정을 모르면 재전송을 맞대 볼 수 없다
    if not me["id"] or not me["shop"]:
        return EXIT_PARTIAL, "금고 계정의 상점을 읽지 못해 채우지 않았습니다 — 거절된 그대로 적으세요."
    if put:
        sg.pause()
        r = sg._post(sg.speedgo + POPUP, data=[(k, put.get(k, v)) for k, v in fields], params=params)
        if r.status_code != 200:
            raise SpeedgoError(EXIT_NETWORK, "HTTP %s" % r.status_code)
        sg.pause()
        after = dict(read_popup(_popup(sg, params))[0])
        if any(after.get(k) != v for k, v in put.items()):
            return EXIT_PARTIAL, "저장한 값이 그대로 남지 않았습니다 — 재전송하지 말고 거절된 그대로 적으세요."
    _mark(no)                                              # 누르라고 하기 «전에» 적는다 — 끊겨도 두 번 누르게 하지 않는다
    return EXIT_OK, "\n".join(["채워 저장하고 다시 읽어 확인했습니다."] + lines + [
        "이어서 두 번이면 끝납니다. 1) 피클 브라우저에서 이 주소를 열고 아래 JS 를 한 번 실행합니다(이 상품 한 줄을 골라 단추까지 누른다): %s" % again_url(sg, no),
        again_js(no, me, who.ticket()),
        "   답의 state 가 clicked = 눌렀음(check 나 빈 답이면 3초 뒤 window.__nyAgain 을 읽는다). stop = 누르지 않았음: %s." % STOPS,
        "2) 1분쯤 뒤 python3 scripts/coupang_options.py --item-no %s --result. ⛔ 단추를 손으로 또 누르거나 실패 줄을 지우지 않습니다." % no])


def _own() -> dict:
    import speedgo_setup_apply as sap
    return who.mine(sap.ApplyClient())


def main(argv=None, sg=None, own=None) -> int:
    ap = argparse.ArgumentParser(description="쿠팡 옵션 거절 — 옵션 칸 채우기")
    ap.add_argument("--item-no", required=True)
    ap.add_argument("--count", type=int, default=0, help="한 번에 보내는 개수(옵션 이름에 없을 때)")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--apply", action="store_true")
    how.add_argument("--result", action="store_true", help="재전송 뒤 쿠팡 결과만 읽는다")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    if not a.item_no.isdigit() or a.count < 0:
        print("--item-no 는 상품번호 하나, --count 는 1 이상입니다.")
        return EXIT_USAGE
    if a.apply and not take_turn():
        print("다른 스피드고 작업이 도는 중입니다 — 잠시 뒤 같은 명령을 다시 하세요.")
        return EXIT_NETWORK
    sg = sg or Cleaner()
    try:
        sg.ensure_login()
        sg.require_own()
        code, said = result(sg, a.item_no) if a.result else fix(sg, a.item_no, a.count, a.apply, own)
    except SpeedgoError as exc:
        code, said = exc.code, exc.message
    print(said)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
