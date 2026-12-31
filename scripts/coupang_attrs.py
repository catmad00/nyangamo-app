#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쿠팡 속성(검색옵션)을 냥허브 창구로 넣는다 — 브라우저 없이. precise_run.py fill --market coupang 이 윙을 열기 전에 먼저 부른다.

put(app, no, product_no, rows, nap) → (what, 값)
  ("wing", 까닭)          이 회원에게 안 열렸거나 사진 때문에 못 쓴다 — 윙 화면으로
  ("key", 까닭)           본인 쿠팡 키가 없거나 죽었다(none·expired·invalid·ip) — 윙에서 더듬지 않고 키 세팅으로
  ("done", {attrs, skip})  다시 읽어 확인했다 — attrs 들어간 이름 · skip {이름: 비운 까닭}
  ("later", 초)            쿠팡이 심사 중이거나 답이 늦다 — 그 뒤에 같은 것을 다시
  ("failed", 까닭)         회원에게 보일 글
승인된 뒤에는 바꾸거나 지울 수 없다 → 옵션이 둘 이상이면 옵션마다 값을 보내고, 옵션마다 다를 수 있는 칸은 옵션 이름에서 읽힌 것만 넣는다."""
from __future__ import annotations

import re

from coupang_options import CUT_RE, SHADE_RE, _flat, measured, only_colors

KEY_CODES = {"no_key": "none", "key_expired": "expired", "key_invalid": "invalid", "ip": "ip"}
TO_WING = ("off", "no_consent", "image_recheck", "product_rejected")      # 반려된 상품의 사진은 윙에서 고친다
SIZE = re.compile(r"X{0,4}[SML]|\d{1,2}X{1,4}[SL]|FREE", re.I)      # 창구로 보낼 때는 이 꼴만 사이즈로 — 숫자뿐이거나 숫자+L·M(3M = 3미터)이면 사이즈인지 모른다
UNSURE = "옵션마다 달라 비움"
SHOWN = 20                          # 한 칸에 보일 값의 수
SHORT, ROUNDS = 60, 3               # 초 — 이만큼까지는 명령 안에서 기다린다 · 한 번에 묻는 횟수


def _read(option: str) -> dict:
    """옵션 이름의 말이 모두 설명될 때만 {size, color} — 하나라도 모르는 말이 있으면 빈 것."""
    parts = [p.strip() for p in CUT_RE.split(option) if p.strip()]
    sizes, colors = [p for p in parts if SIZE.fullmatch(p)], [p for p in parts if SHADE_RE.fullmatch(p)]
    if len(sizes) > 1 or len(colors) > 1 or len(sizes) + len(colors) != len(parts):
        return {}
    return {**({"size": sizes[0]} if sizes else {}), **({"color": colors[0]} if colors else {})}


def _of(option: str, name: str) -> str:
    """이 옵션의 그 칸 값 — 옵션 이름에서 확실히 읽힌 것만."""
    size = measured(option)
    if "용량" in name or re.search("중량|무게", name):
        return size["value"] if size.get("kind") == ("용량" if "용량" in name else "중량") and (size["pieces"] == 1 or "개당" in name) else ""
    said = size or _read(option)
    return said.get("color", "") if re.search("색|컬러", name) else said.get("size", "") if "사이즈" in name else ""


def spread(rows: list, options: list) -> tuple:
    """적어 둔 속성을 옵션마다의 값으로 → (보낼 것, {이름: 비운 까닭}).
    자료의 값 하나를 모든 옵션에 넣는 것은 옵션이 색만 다를 때뿐이다 — 재질·단수처럼 무엇이 옵션마다 다를지 칸 이름으로는 다 알 수 없다."""
    out, skip = [], {}
    plain = only_colors([o["name"] for o in options])
    for r in rows:
        if len(options) < 2:
            out.append({"name": r["name"], "value": r["value"], "from": r["from"]})
            continue
        same = plain and not re.search("색|컬러|향|맛", r["name"])
        values = {str(o["id"]): r["value"] if same else _of(o["name"], r["name"]) for o in options}
        if all(values.values()):
            out.append({"name": r["name"], "values": values, "from": r["from"]})
        else:
            skip[r["name"]] = UNSURE
    return out, skip


def form(app, no: str) -> list | None:
    """이 상품이 갈 쿠팡 카테고리의 칸들 — 시트를 보기 전에 받아 한 번에 다 찾게 한다. 못 받으면 None(만들기를 멈추지 않는다)."""
    got = app("POST", "api/precise/cp-form", {"item_no": no})
    rows = got.get("form") if got.get("ok") and got.get("state") == "ready" else None
    return [r for r in rows if isinstance(r, dict) and r.get("name")] or None if isinstance(rows, list) else None      # 빈 목록 = 칸을 모름(필수가 없다는 뜻이 아니다)


def tell(rows: list) -> str:
    """칸들을 한 줄로 — 필수 먼저. 고를 값이 많으면 앞의 것만."""
    def one(r):
        values, units = [str(v) for v in r.get("values") or []], r.get("units") or []
        left = max(0, len(values) - SHOWN) + int(r.get("left") or 0)
        return "%s%s%s%s" % (r["name"], "(필수)" if r.get("need") == "required" else "", "[%s%s]" % ("/".join(values[:SHOWN]), " 외 %d개" % left if left > 0 else "") if values else "", "(단위 %s)" % "/".join(map(str, units)) if units else "")
    return " · ".join(one(r) for r in rows)


def fits(rows: list | None, attrs: list) -> tuple:
    """적은 쿠팡 속성을 칸과 견준다 → (남길 것, 뺀 까닭들). rows 가 None 이면 칸을 모른다 — 그대로 둔다. 목록을 다 못 받은 칸(left)은 값을 가리지 않는다."""
    if rows is None:
        return attrs, []
    keep, off = [], []
    for a in attrs:
        box = next((r for r in rows if _flat(r["name"]) == _flat(a["name"])), None) if a["market"] == "coupang" else {}
        values, units = [str(v) for v in (box or {}).get("values") or []], (box or {}).get("units") or []
        why = "그 이름의 칸이 없음" if box is None else "목록에 없음 — 고를 것: " + "/".join(values[:SHOWN]) if values and not box.get("left") and _flat(a["value"]) not in map(_flat, values) \
            else "단위가 없음 — " + "/".join(map(str, units)) if units and not any(str(a["value"]).rstrip().endswith(str(u)) for u in units) else ""
        if why:
            off.append("%s=%s(%s)" % (a["name"], a["value"], why))
        else:
            keep.append(a)
    return keep, off


PHOTO_PATH = "items.images.vendorPath"      # 쿠팡이 저장할 때마다 다시 적는 사진의 원본 경로 — 보이는 사진은 그대로다(12-28 윙에서 확인)


def changed(got: dict) -> list:
    """넣지 않았는데 달라졌다고 창구가 알린 칸들."""
    said = got.get("also_changed") or []
    return [str(x.get("name") or x.get("path") if isinstance(x, dict) else x) for x in (said if isinstance(said, list) else [said])]


def put(app, no: str, product_no: str, rows: list, nap) -> tuple:
    ask = lambda attrs, write: app("POST", "api/precise/cp-attrs/run", {"item_no": no, "product_no": product_no, "attrs": attrs, "write": write})
    attrs, skip, write = [{k: r[k] for k in ("name", "value", "from")} for r in rows], {}, False
    dropped = False
    for turn in range(ROUNDS + 2):
        got = ask(attrs, write)
        state, code = got.get("state") if got.get("ok") else "blocked", got.get("code") or ""
        if not got.get("ok") and (write or got.get("code") == "NETWORK_ERROR"):      # 쿠팡에 들어갔을 수 있다 — 윙에서 또 넣지 않고 나중에 읽는다
            return "later", 600
        if state == "later":
            wait = got.get("retry_after") or 600
            if wait > SHORT or turn >= ROUNDS:
                return "later", wait
            nap(wait)
            continue
        if state == "blocked":
            if code in KEY_CODES:                   # fix 를 모르는 앞 판 서버
                got = dict(got, fix=got.get("fix") or {"do": "coupang_key", "why": KEY_CODES[code]})
            fix = got.get("fix") if isinstance(got.get("fix"), dict) else {}
            if fix.get("do") == "coupang_key":
                return "key", str(fix.get("why") or "none")
            if not got.get("ok") or code in TO_WING:
                return "wing", code or str(got.get("code") or "app")
            named = [a["name"] for a in attrs if a["name"] in str(got.get("message") or "")]
            if code == "refused" and not dropped and named and len(named) < len(attrs):      # 걸린 값만 빼고 한 번 더
                dropped, attrs = True, [a for a in attrs if a["name"] not in named]
                skip.update(dict.fromkeys(named, "쿠팡이 받지 않은 값"))
                continue
            return "failed", str(got.get("message") or "쿠팡이 속성을 받지 않았어요")
        if not write and state in ("ready", "nothing", "done"):      # done = 앞서 보낸 것이 이미 들어가 있다
            attrs, more = spread(rows, (got.get("product") or {}).get("options") or [])
            skip.update(more)
            if not attrs:
                return "done", {"attrs": [], "skip": skip}
            write = True
            continue
        other = [n for n in changed(got) if n != PHOTO_PATH]
        if write and state in ("done", "nothing") and other:      # 넣지 않은 칸까지 달라졌다 — 다 넣은 것으로 적지 않는다
            return "failed", "넣지 않은 칸도 바뀌었어요: " + " · ".join(other)[:60]
        if write and state in ("done", "nothing"):
            went = {x["name"] for x in (got.get("filled") or []) + (got.get("kept") or [])}
            blank = {x["name"]: str(x.get("why") or "비움") for x in got.get("blank") or []}
            names = [r["name"] for r in rows]
            return "done", {"kept": {k: got[k] for k in ("state", "filled", "kept", "blank", "also_changed") if got.get(k)}, "sent": attrs, "attrs": [n for n in names if n in went and n not in blank], "skip": {n: skip.get(n) or blank.get(n) or "들어가지 않음" for n in names if n not in went or n in blank}}
        return "wing", "answer"
    return "later", 600
