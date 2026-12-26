#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡이 «중복된 옵션값»으로 거절한 상품의 «쿠팡옵션정보수정» 칸을 도매매 옵션 이름으로 채운다(기본·정밀 공용, AI 없이).

    python3 scripts/coupang_options.py --item-no N                 # 미리보기 — 채울 값만 보여 준다
    python3 scripts/coupang_options.py --item-no N [--count 개수] --apply   # 저장하고 다시 읽어 확인한 뒤, 재전송 단추를 누르는 순서를 찍는다

스크립트는 전송하지 않는다 — 재전송 창은 여는 것만으로 무엇이 나가는지 확인하지 못해, 채우고 저장하는 데까지만 하고 «선택상품재전송»은 화면에서 한 번 누른다.
지키는 선
- 전송실패 목록에 있고 옵션 때문에 거절된 상품만. 이미 올라가 있으면 아무것도 하지 않고 알린다.
- 빈 칸만 채운다. 어느 칸의 값인지 확실하지 않거나, 다 못 채우거나, 채운 값이 옵션끼리 겹치면 저장하지 않는다(지어내지 않는다).
- 상품마다 하루에 한 번. 또 거절되면 되풀이하지 않고 결과로 적는다.
- 화면 모양은 12-26 실제 팝업에서 읽었다(docs/speedgo-send-facts.md «쿠팡 옵션정보»).

종료코드: 0 정상(이미 올라가 있음 포함) · 2 사용법 · 3 연결 실패 · 4 로그인 실패 · 5 채울 수 없음 → 거절된 그대로 적는다 · 10 오늘 이미 한 번 했음
"""
from __future__ import annotations

import argparse
import html as _html
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import ROOT, read_json, take_turn, write_json  # noqa: E402
from speedgo_cleanup import Cleaner, _ItemGoForm, unblock  # noqa: E402
from speedgo_mybox_delete import EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, SpeedgoError, account_key, looks_logged_out  # noqa: E402

EXIT_DONE = 10
POPUP = "/popup_market/popup_editCoupangItem.php"
SAID = "중복된 옵션값"                     # 쿠팡이 이 까닭으로 거절한 것만
ONCE = 86400
LINK_RE = re.compile(r"editCoupangItem\(\s*'?(\d+)'?\s*,\s*'([^']*)'")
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


def fix(sg: Cleaner, no: str, count: int, apply: bool) -> tuple:
    """→ (종료코드, 글)."""
    state = unblock(sg, "coupang", [no], False)            # 읽기만
    if no in state["live"]:
        return EXIT_OK, "쿠팡에 이미 올라가 있습니다 — 다시 보내지 말고 ok:true 로 적으세요."
    if no not in state["cleared"]:
        return EXIT_PARTIAL, "쿠팡 전송실패 목록에 이 상품이 없습니다 — 단추를 누르지 않습니다."
    if tried(no):
        return EXIT_DONE, "오늘 이미 한 번 채웠습니다 — 되풀이하지 않습니다. 재전송을 눌렀으면 그 결과를, 누르지 않았거나 모르겠으면 거절된 그대로 적으세요."
    html = sg.send_list("ERROR", "coupang", "", 10, item_nos=[no])
    link = next((_html.unescape(d) for n, d in LINK_RE.findall(html) if n == no), None)
    if link is None or SAID not in html:
        return EXIT_PARTIAL, "옵션 때문에 거절된 줄이 아닙니다 — 거절된 그대로 적으세요."
    params = {"itemNo": no, "errorDetail": link}
    try:
        fields, rows = read_popup(_popup(sg, params))
        put = plan(rows, count)
    except No as exc:
        return EXIT_PARTIAL, "채우지 않았습니다: %s. 거절된 그대로 적으세요." % exc
    lines = ["  %s → %s" % (r["name"], " · ".join("%s %s%s" % (c["label"], put.get(c["name"], c["value"]), put.get(c["unit"], "") if c["unit"] else "") for c in r["cells"])) for r in rows]
    if not apply:
        return EXIT_OK, "\n".join(["미리보기 — 채울 칸 %d개(--apply 로 저장)" % len(put)] + lines)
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
        "이제 스피드고 [전송관리 › 전송실패리스트](쿠팡)에서 상품번호 %s 한 줄만 고르고 «선택상품재전송» → «해당마켓에서만»인지 보고 한 번만 확정합니다." % no,
        "끝나면 전송 목록을 보고 쿠팡 결과를 적습니다. 또 거절되면 되풀이하지 않고 그 문구를 적습니다. ⛔ 실패 줄을 지우지 않습니다."])


def main(argv=None, sg=None) -> int:
    ap = argparse.ArgumentParser(description="쿠팡 옵션 거절 — 옵션 칸 채우기")
    ap.add_argument("--item-no", required=True)
    ap.add_argument("--count", type=int, default=0, help="한 번에 보내는 개수(옵션 이름에 없을 때)")
    ap.add_argument("--apply", action="store_true")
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
        code, said = fix(sg, a.item_no, a.count, a.apply)
    except SpeedgoError as exc:
        code, said = exc.code, exc.message
    print(said)
    return code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
