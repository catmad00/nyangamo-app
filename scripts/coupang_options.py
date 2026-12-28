#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 «쿠팡옵션정보수정» 칸을 도매매 옵션 이름과 자료에 적어 둔 값으로 채운다(기본·정밀 공용, AI 없이).
정밀은 보내기 전에 ahead() 로 채운다(precise_run.py save — 창은 거절되기 전에도 열린다). 아래 명령은 그래도 거절됐을 때의 안전망이다.

    python3 scripts/coupang_options.py --item-no N                 # 미리보기 — 채울 값만 보여 준다
    python3 scripts/coupang_options.py --item-no N [--count 개수] [--set "단 수=3단"] --apply   # 저장하고 다시 읽어 확인한 뒤, 재전송하는 순서를 찍는다
    python3 scripts/coupang_options.py --item-no N --press --who A --who B   # 누르기 직전 — 계정이 맞으면 한 번 허락한다
    python3 scripts/coupang_options.py --item-no N --result        # 재전송 뒤 — 쿠팡에 올라갔는지 전송 목록에서 읽는다

스크립트는 전송하지 않는다 — 피클이 전송실패리스트 화면의 «선택상품재전송» 단추를 한 번 누른다(재전송 주소를 직접 부르면 무엇이 나가는지 확인하지 못했다).
누르기 전에 화면이 이 상품 한 줄뿐이고 옵션 링크가 있는지(ROW_JS), 금고의 계정인지(--press), 창이 «해당마켓에서만» 1개인지(POPUP_JS) 본다. JS 는 모두 읽기만 한다. --press 는 한 번만 허락한다.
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
from speedgo_mybox_edit import _attrs  # noqa: E402
from speedgo_mybox_delete import EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, SpeedgoError, account_key, looks_logged_out  # noqa: E402

EXIT_DONE = 10
VALUE_SAID = "허용되지 않는 구매옵션"            # 옵션 이름이 겹친 거절과 달리 고치는 칸이 생기지 않는다
POPUP = "/popup_market/popup_editCoupangItem.php"
ONCE = 86400
NAME_RE = re.compile(r"\[(\d+(?:_\d+)*)\]\s*</span>\s*([^<]+)")
BOX_RE = re.compile(r"^(\d+(?:_\d+)*)___(inputValues|usableUnits)(\d+)$")
SIZE_RE = re.compile(r"^(?:\d{0,2}X{0,4}[SML]|FREE|프리(?:사이즈)?|(?:특?대|중|소)형?|\d{2,3}(?:\.\d)?(?:mm|cm|호)?(?:\s*[-~]\s*\d{2,3}(?:\.\d)?(?:mm|cm|호)?)?)(?:\s*\([^)]*\))?$", re.I)
COLOR_RE = re.compile(r"블랙|화이트|그레이|네이비|베이지|브라운|레드|블루|그린|옐로우?|핑크|퍼플|오렌지|아이보리|카키|와인|민트|스카이|실버|골드|차콜|크림|라벤더|버건디|투명|검정|흰색|회색|남색|갈색|빨강|파랑|초록|노랑|분홍|보라|주황")
QTY_RE = re.compile(r"(\d+)\s*(개입|개|입|P|박스|세트)(?![가-힣A-Za-z])", re.I)
QTY_UNIT = {"개입": "개", "입": "개", "P": "개"}
NUM_RE = re.compile(r"\d+\s*(?:개(?!월)|입|매|장(?![가-힣])|켤레|족|쌍|팩|롤|봉|병|캔|포(?![가-힣])|자루|묶음|박스|세트|pcs|P(?![A-Za-z0-9]))", re.I)      # 개수로 보이는 글 — QTY_RE 가 못 읽는 꼴(5개입·10매)이면 하나로 치지 않고 묻는다
MEASURE_RE = re.compile(r"(?<![\w.,])(\d+(?:\.\d+)?)(ml|cc|l|kg|mg|g)(?![A-Za-z0-9])", re.I)      # 숫자에 붙은 단위만 — «13L»은 사이즈가 아니라 용량이다(12-28 13L(블랙)). 대문자 G 는 무게로 읽지 않는다(5G)
PIECES_RE = re.compile(r"(?:[x*×]\s*)?(\d+)\s*(?:개입|개|입|매|장|팩|세트|P)(?![가-힣A-Za-z0-9])", re.I)
FILLER_RE = re.compile(r"리뉴얼|신형|구형|신상(?:품)?|new|색상|컬러|colou?r", re.I)      # 값을 바꾸지 않는 말
SHADE_RE = re.compile(r"(?:연|진|다크|라이트|딥|소프트)?\s*(?:%s)(?:색|칼라|컬러)?" % COLOR_RE.pattern, re.I)
CUT_RE = re.compile(r"[/,|·()\[\]]")
ASIDE_RE = re.compile(r"([^()\[\]/]+?)\s*[(\[]([^()\[\]/]+)[)\]]")


class No(Exception):
    """채울 수 없다 — 까닭 한 줄. lack = 값을 못 찾은 칸들."""

    def __init__(self, why, lack=()):
        super().__init__(why)
        self.lack = list(lack)


def read_popup(html: str) -> tuple:
    """팝업 → (보낼 칸 전부 [(이름, 값)], [{code, name, cells: [{label, name, value, unit, units, group}]}]).
    옵션이 없는 상품·세트에는 «옵션명» 줄이 없다(name = '') — 줄이 아니라 칸 이름에서 옵션을 센다. group = 그 가운데 하나만 채우는 묶음."""
    parser = _ItemGoForm(form_id="coupangForm")
    parser.feed(html)
    parser.close()
    now, rows, names = dict(parser.fields), {}, {c: _html.unescape(n).strip() for c, n in NAME_RE.findall(html)}
    held = next((_attrs(t).get("value") for t in re.findall(r"<input\b[^>]*>", html) if _attrs(t).get("id") == "groups"), "")
    try:
        groups = {box: key for key, boxes in json.loads(held or "{}").items() for box in boxes}
    except (ValueError, AttributeError, TypeError):
        raise No("옵션 묶음을 읽지 못했습니다") from None
    for part in re.split(r"<th\b", html)[1:]:
        label = re.match(r"[^>]*>\s*([^<]+)", part)
        for name in re.findall(r'\bname="([^"]+)"', part):
            m = BOX_RE.match(name)
            if m and m[2] == "inputValues" and name in now:
                unit = "%s___usableUnits%s" % (m[1], m[3])
                rows.setdefault(m[1], {"code": m[1], "name": names.get(m[1], ""), "cells": []})["cells"].append({
                    "label": " ".join(_html.unescape(label[1]).split()) if label else "", "name": name, "value": now[name].strip(), "group": groups.get(name, ""),
                    "unit": unit if unit in now else "", "units": parser.options.get(unit, []), "picks": parser.options.get(name)})
    if not rows or set(names) - set(rows):
        raise No("쿠팡API 가 답하지 않았습니다" if "쿠팡API" in html else "옵션 칸을 읽지 못했습니다")
    return parser.fields, list(rows.values())


def _color(part: str) -> str:
    """«라이딩네오프렌장갑(블랙)» → «블랙». 괄호 안이 색이면 그것만, 아니면 적힌 그대로."""
    inside = [t.strip() for t in re.findall(r"\(([^)]*)\)", part) if COLOR_RE.search(t)]
    return inside[0] if len(inside) == 1 else part


def measured(name: str) -> dict:
    """옵션 이름의 용량·무게 → {kind: 용량·중량, value, pieces, color}. 숫자와 말이 모두 설명될 때만 — 하나라도 모르면 빈 것(쿠팡 창구의 가르기 표와 같은 기준)."""
    found = MEASURE_RE.findall(name)
    if len(found) != 1 or found[0][1] == "G" or re.search(r"\d,\d{3}", name):
        return {}
    rest = MEASURE_RE.sub(" / ", name)
    pieces = PIECES_RE.findall(rest)
    words = [w.strip() for w in CUT_RE.split(FILLER_RE.sub(" ", PIECES_RE.sub(" / ", rest))) if w.strip()]
    if len(pieces) > 1 or len(words) > 1 or not all(SHADE_RE.fullmatch(w) for w in words):
        return {}
    number, unit = found[0]
    return {"kind": "용량" if unit.lower() in ("ml", "cc", "l") else "중량", "value": number + ("L" if unit in "lL" else unit.lower()), "pieces": int(pieces[0]) if pieces else 1, **({"color": words[0]} if words else {})}


def only_colors(names: list) -> bool:
    """옵션이 색만 다른가 — 그럴 때만 자료의 한 값을 모든 옵션에 쓸 수 있다."""
    return all(SHADE_RE.fullmatch(n.strip()) for n in names)


def split_name(name: str) -> dict:
    """옵션 이름 → {size, color}. 어느 쪽인지 확실하지 않은 것은 넣지 않는다."""
    if (got := measured(name)):                     # 숫자+L 을 사이즈 칸에 적는 것은 용량 칸이 없을 때뿐이다(_value)
        return {**({"size": got["value"]} if got["value"].endswith("L") and got["pieces"] == 1 else {}), **({"color": got["color"]} if "color" in got else {})}
    aside = ASIDE_RE.fullmatch(name.strip())        # «화이트 [M]» · «XL(블랙)» — 하나는 사이즈, 하나는 색일 때만 가른다
    if aside and any(SIZE_RE.match(a) and SHADE_RE.fullmatch(b) for a, b in (aside.groups(), aside.groups()[::-1])):
        name = "/".join(aside.groups())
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


def _quantity(name: str, count: int) -> str:
    """옵션 이름에 적힌 개수, 없으면 보내는 개수."""
    found = QTY_RE.findall(name)
    if len(found) > 1:
        raise No("«%s»에 개수가 둘 이상입니다" % name)
    if not found and NUM_RE.search(name):
        raise No("«%s»의 개수를 확실히 읽지 못했습니다 — «수량» 값이 필요합니다" % name)
    if not found and not count:
        raise No("한 번에 보내는 낱개가 모두 몇 개인지 «수량» 값이 필요합니다")
    return "".join(found[0]).replace("개입", "개") if found else "%d개" % count


def _flat(text: str) -> str:
    return re.sub(r"\s+", "", str(text or ""))


def _said(label: str, values: dict) -> str:
    """자료에 적어 둔 값 — 이름이 같거나, 창의 이름이 그 말로 끝나는 것(패션의류/잡화 사이즈 ← 사이즈)."""
    want = _flat(label)
    return next((str(v).strip() for k, v in values.items() if _flat(k) == want), "") or next((str(v).strip() for k, v in values.items() if _flat(k) and want.endswith("/잡화" + _flat(k))), "")


def _fit(cell: dict, value: str) -> tuple:
    """그 칸에 들어갈 (값, 단위) — 단위가 있는 칸은 숫자와 화면에 있는 단위로 나뉠 때만."""
    if cell["units"]:
        m = re.fullmatch(r"(\d[\d,]*(?:\.\d+)?)\s*(\D*)", value)
        unit = (m[2].strip() or (cell["units"][0] if len(cell["units"]) == 1 else "")) if m else ""
        unit = unit if unit in cell["units"] else QTY_UNIT.get(unit.upper(), "") or next((u for u in cell["units"] if u.lower() == {"cc": "ml"}.get(unit.lower(), unit.lower())), "")
        if not m or unit not in cell["units"]:
            raise No("«%s» 칸에 «%s» 는 맞지 않습니다(숫자와 단위 %s)" % (cell["label"], value, "·".join(cell["units"])))
        return m[1].replace(",", ""), unit
    value = next((p for p in cell["picks"] or () if _flat(p) == _flat(value)), value)      # «다크그레이»와 목록의 «다크 그레이»는 같은 값
    if cell["picks"] is not None and value not in cell["picks"]:
        raise No("«%s» 목록에 «%s»가 없습니다" % (cell["label"], value))
    return value, ""


def _value(row: dict, cell: dict, count: int, values: dict, title: str) -> tuple:
    """빈 칸 하나 → (값, 단위, 적힌 값인가). 옵션 이름에 있으면 그것(옵션마다 다르다), 없으면 자료에 적어 둔 값. 어디에도 없으면 No."""
    got, said = split_name(row["name"]), _said(cell["label"], values)
    own = got.get("size", "") if "사이즈" in cell["label"] else got.get("color", "") if "색상" in cell["label"] else ""
    kind = "용량" if "용량" in cell["label"] else "중량" if re.search("중량|무게", cell["label"]) else ""
    if "사이즈" in cell["label"] and re.fullmatch(r"\d+(?:\.\d+)?L", own, re.I) and any("용량" in c["label"] for c in row["cells"]):
        own = ""
    if kind:
        size = measured(row["name"])
        if size.get("kind") == kind and (size["pieces"] == 1 or "개당" in cell["label"]):
            own = size["value"]
    if cell["label"] == "수량" or not said and "수량" in cell["label"]:
        if said and row.get("many") and NUM_RE.search(row["name"]) and not QTY_RE.search(row["name"]):
            raise No("«%s»의 개수를 확실히 읽지 못했습니다 — 옵션마다 개수가 달라 한 값으로 채울 수 없습니다" % row["name"])
        if said and not QTY_RE.search(row["name"]):
            own = said
        elif not row["name"] and NUM_RE.search(title):
            raise No("상품 이름에 개수가 있습니다 — 보내는 낱개가 모두 몇 개인지 «수량» 값이 필요합니다")
        else:
            own = _quantity(row["name"], count)
    if not own and row.get("many") and not row.get("plain"):      # 무엇이 옵션마다 다를지 칸 이름으로는 모른다(길이·재질도) — 한 값으로 모두 채우지 않는다(12-28 «용량=13L»을 다른 용량에도 넣을 뻔했다)
        raise No("«%s»에서 «%s» 값을 확실히 읽지 못했습니다 — 옵션마다 다를 수 있어 한 값으로 채울 수 없습니다" % (row["name"], cell["label"]))
    value = own or said
    if not value:
        raise No("«%s»에서 «%s» 값을 확실히 읽지 못했습니다" % (row["name"] or "이 상품", cell["label"]))
    return (*_fit(cell, value), bool(said))


def plan(rows: list, count: int = 0, values: dict | None = None, title: str = "") -> dict:
    """빈 칸에 넣을 값 {칸 이름: 값}. 하나라도 확실하지 않으면 No(lack = 값이 없는 칸들)."""
    out, seen, lack, why = {}, set(), [], ""
    for r in rows:
        full, boxes = [], {}
        for c in r["cells"]:
            boxes.setdefault(c["group"] or c["name"], []).append(c)
        for cells in boxes.values():
            if any(c["value"] for c in cells):                      # 이미 찼다 — 묶음이면 하나로 넉넉하다
                full += [(c["label"], c["value"]) for c in cells]
                continue
            good = []
            for c in cells:
                try:
                    good.append((c, _value(dict(r, many=len(rows) > 1, plain=only_colors([x["name"] for x in rows])), c, count, values or {}, title)))
                except No as exc:
                    why = why or str(exc)
            if not good:
                lack += [c for c in cells if c["label"] not in [x["label"] for x in lack]]
                continue
            c, (value, unit, _) = next((g for g in good if g[1][2]), good[0])
            out[c["name"]] = value
            if c["unit"]:
                out[c["unit"]] = unit
            full.append((c["label"], value + unit))
        if not lack and tuple(full) in seen:
            raise No("채워도 옵션끼리 값이 같습니다: %s" % r["name"])
        seen.add(tuple(full))
    if lack:
        raise No(why, lack)
    return out


def shown(rows: list, put: dict) -> dict:
    """채운 것을 사람이 읽게 {칸 이름: 값+단위} — 옵션이 여럿이면 첫 옵션 것."""
    return {c["label"]: put[c["name"]] + put.get(c["unit"], "") for c in rows[0]["cells"] if c["name"] in put}


def ask(cells: list) -> str:
    """값이 필요한 칸들 한 줄."""
    return " · ".join(dict.fromkeys("%s%s%s" % (c["label"], "(단위 %s)" % "/".join(c["units"]) if c["units"] else "", "(%s 중)" % "/".join(c["picks"][:12]) if c["picks"] else "") for c in cells))


def _store(sg: Cleaner, params: dict, fields: list, put: dict) -> bool:
    """채워 저장하고 다시 열어 그대로 남았는지 본다."""
    sg.pause()
    r = sg._post(sg.speedgo + POPUP, data=[(k, put.get(k, v)) for k, v in fields], params=params)
    if r.status_code != 200:
        raise SpeedgoError(EXIT_NETWORK, "HTTP %s" % r.status_code)
    sg.pause()
    after = dict(read_popup(_popup(sg, params))[0])
    return all(after.get(k) == v for k, v in put.items())


def form(sg: Cleaner, no: str) -> list:
    """이 상품을 쿠팡에 보낼 때 꼭 채울 칸 가운데 옵션 이름에서 알 수 없는 것 — 그림을 보기 전에 무엇을 찾을지 알려 준다(읽기만, 마이박스에 없어도 열린다). 못 읽으면 No."""
    _, rows = read_popup(_popup(sg, {"itemNo": no, "errorDetail": ""}))
    try:
        plan(rows, 0)
    except No as exc:
        return exc.lack
    return []


def ahead(sg: Cleaner, no: str, count: int, values: dict, apply: bool = False, title: str = "") -> dict:
    """보내기 전에 쿠팡 필수 옵션을 채운다 → {state, put:{칸: 값}, lack:[칸], why}.
    state = ok 다 찼다 · lack 자료에 없는 칸이 있다(저장하지 않는다) · unread 창을 못 읽었거나 저장이 남지 않았다. errorDetail 을 비우면 스피드고가 보낼 때 고르는 카테고리로 열린다."""
    params = {"itemNo": no, "errorDetail": ""}
    out = {"state": "unread", "put": {}, "lack": [], "why": ""}
    try:
        fields, rows = read_popup(_popup(sg, params))
    except No as exc:
        return dict(out, why=str(exc))
    try:
        put = plan(rows, count, values, title)
    except No as exc:
        return dict(out, state="lack", lack=exc.lack, why=str(exc))
    try:
        kept = not (apply and put) or _store(sg, params, fields, put)
    except No as exc:
        return dict(out, why=str(exc))
    return dict(out, state="ok", put=shown(rows, put)) if kept else dict(out, why="저장한 값이 그대로 남지 않았습니다")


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


ROW_JS = who.one_line("""(function(N){var box=document.querySelectorAll('input[name="item[]"]');
if(!/status=ERROR/.test(location.search)||!/types=coupang/.test(location.search))return 'page';
if(box.length!==1||box[0].value!==N)return 'rows';
if(![].some.call(document.querySelectorAll('[onclick],a[href]'),function(e){return ((e.getAttribute('onclick')||'')+(e.getAttribute('href')||'')).replace(/[^!-&(-~¡-￮]/g,'').indexOf('editCoupangItem('+N+',')>=0}))return 'link';
return 'ok'})(%s)""")
POPUP_JS = who.one_line("""(function(N){var box=document.querySelectorAll('input[name="item[]"]'),pop=document.querySelector('#pup_pup_update1'),cur=pop?pop.querySelectorAll('.layer10_btn a.cur'):[],cnt=pop&&pop.querySelector('.itemCnt');
if(box.length!==1||box[0].value!==N||!box[0].checked)return 'rows';
return pop&&pop.getClientRects().length&&cur.length===1&&cur[0].getAttribute('data-update-scope')==='current'&&cnt&&cnt.textContent.trim()==='1'&&pop.querySelectorAll('.pup_update').length===1?'ok':'popup'})(%s)""")


def _press_file(no: str) -> str:
    return os.path.join(ROOT, "coupang-press-%s.json" % no)


def press(no: str, said, own: dict) -> tuple:
    """재전송 단추를 눌러도 되나 — 계정이 맞을 때 한 번만 허락한다 → (종료코드, 글)."""
    path = _press_file(no)
    tick = read_json(path)
    if not tick:
        return EXIT_DONE, "이 상품의 재전송은 이미 한 번 허락했거나 준비한 적이 없습니다 — 누르지 말고 --result 로 결과를 읽으세요."
    reason = who.why(who.look(said, tick), tick, own)
    if reason == "who_unread" and tick.get("tries", 0) < 1:      # 오래됐거나 덜 읽혔다 — 한 번만 다시
        tick = dict(who.ticket(), tries=1)
        write_json(path, tick)
        return EXIT_PARTIAL, "아직 누르지 마세요 — 계정 확인이 오래됐거나 덜 읽혔습니다. 한 번만 다시 읽습니다: %s\n  python3 scripts/coupang_options.py --item-no %s --press --who <답> --who <답>" % (who.steps(tick["nonce"]), no)
    os.remove(path)
    if reason:
        return EXIT_AUTH, "%s — 누르지 않습니다. guides/playbooks/start-ready.md «피클 브라우저 로그인 맞추기»를 한 뒤 거절된 그대로 적습니다." % who.WHY[reason]
    return EXIT_OK, "\n".join((
        "계정이 맞습니다. 전송실패리스트에서 이어서 한 번만:",
        "1) 그 한 줄의 체크 칸을 켜고 «선택상품재전송» 단추를 누른다 → 창이 뜨면 이 JS 를 실행한다(읽기만).\n%s" % (POPUP_JS % json.dumps(no)),
        "2) 답이 ok 일 때만 그 창의 [확인](.pup_update)을 한 번 누른다. ok 가 아니면 창을 닫고 거절된 그대로 적는다 — 창의 다른 것을 고르지 않는다.",
        "3) 1분쯤 뒤 python3 scripts/coupang_options.py --item-no %s --result. ⛔ 단추를 또 누르거나 실패 줄을 지우지 않습니다." % no))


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


def fix(sg: Cleaner, no: str, count: int, apply: bool, own=None, values=None) -> tuple:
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
        put = plan(rows, count, values)
    except No as exc:
        return EXIT_PARTIAL, "채우지 않았습니다: %s.%s 거절된 그대로 적으세요." % (exc, " 값이 필요한 칸: %s — 상세나 사진에서 본 값이 있으면 --set \"이름=값\" 을 붙여 한 번 더, 없으면 지어내지 말고" % ask(exc.lack) if exc.lack else "")
    lines = ["  %s → %s" % (r["name"] or "이 상품", " · ".join("%s %s%s" % (c["label"], put.get(c["name"], c["value"]), put.get(c["unit"], "") if c["unit"] else "") for c in r["cells"])) for r in rows]
    if not apply:
        return EXIT_OK, "\n".join(["미리보기 — 채울 칸 %d개(--apply 로 저장)" % len(put)] + lines)
    me = (own or _own)()                                   # 저장하기 전에 — 계정을 모르면 재전송을 맞대 볼 수 없다
    if not me["id"] or not me["shop"]:
        return EXIT_PARTIAL, "금고 계정의 상점을 읽지 못해 채우지 않았습니다 — 거절된 그대로 적으세요."
    if put:
        if not _store(sg, params, fields, put):
            return EXIT_PARTIAL, "저장한 값이 그대로 남지 않았습니다 — 재전송하지 말고 거절된 그대로 적으세요."
    tick = who.ticket()
    write_json(_press_file(no), tick)
    _mark(no)                                              # 누르라고 하기 «전에» 적는다 — 끊겨도 두 번 누르게 하지 않는다
    return EXIT_OK, "\n".join(["채워 저장하고 다시 읽어 확인했습니다."] + lines + [
        "이어서 이 상품만 다시 보냅니다.",
        "1. 피클 브라우저에서 이 주소를 열고 JS 를 한 번 실행합니다(읽기만). 답이 ok 가 아니면 주소를 한 번만 다시 열고, 그래도면 거절된 그대로 적습니다: %s\n%s" % (again_url(sg, no), ROW_JS % json.dumps(no)),
        "2. " + who.steps(tick["nonce"]),
        "3. python3 scripts/coupang_options.py --item-no %s --press --who <답> --who <답> → 종료코드 0 일 때만 찍힌 대로 단추를 누릅니다." % no])


def _own() -> dict:
    import speedgo_setup_apply as sap
    return who.mine(sap.ApplyClient())


def main(argv=None, sg=None, own=None) -> int:
    ap = argparse.ArgumentParser(description="쿠팡 옵션 거절 — 옵션 칸 채우기")
    ap.add_argument("--item-no", required=True)
    ap.add_argument("--count", type=int, default=0, help="한 번에 보내는 개수(옵션 이름에 없을 때)")
    ap.add_argument("--set", action="append", default=[], metavar="이름=값", help="상세나 사진에서 본 값 — 창의 칸 이름 그대로")
    how = ap.add_mutually_exclusive_group()
    how.add_argument("--apply", action="store_true")
    how.add_argument("--result", action="store_true", help="재전송 뒤 쿠팡 결과만 읽는다")
    how.add_argument("--press", action="store_true", help="재전송 단추를 눌러도 되는지 — 계정을 맞대 본다")
    ap.add_argument("--who", action="append", default=[], help="press: 계정 읽기 JS 의 답")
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
        code, said = result(sg, a.item_no) if a.result else press(a.item_no, a.who, (own or _own)()) if a.press else fix(sg, a.item_no, a.count, a.apply, own, dict((v.split("=", 1) + [""])[:2] for v in a.set))
    except SpeedgoError as exc:
        code, said = exc.code, exc.message
    print(said)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
