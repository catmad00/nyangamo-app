#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""마켓이 요구하는 속성 양식 — 그림을 보기 «전에» 무엇을 찾을지 알려 주고, 적은 값이 양식에 맞는지 코드가 먼저 본다. precise_run.py 가 부른다.

- 스마트스토어: 카테고리마다 GET 주소 하나. 판매자센터에 로그인된 피클 브라우저에서만 읽힌다 → 읽기 JS 가 짧게 줄여 준 답을 앱에 두 달 둔다(api/precise/form).
- 쿠팡: 스피드고의 옵션 창이 상품마다 필수 칸을 준다(coupang_options.form) — 스크립트가 직접 읽는다.
"""
from __future__ import annotations

import json
import re

import coupang_options as cop
from smartstore_fill import CENTER
from speedgo_who import one_line

URL = CENTER + "/api/category-attribute/attribute-group?leafCategoryId=%s"
NO_BOX = "이 카테고리에는 속성 칸이 없음"
SHOWN = 14                     # 한 칸에서 AI 에게 보일 값의 수 — 넘으면 «외 n» 으로 알리고, 적은 값은 전체와 견준다

# 피클이 답을 손으로 옮겨 적는다 — 이름·고르는 방식·값만, 4천 자 안쪽으로 줄이고 뺀 수를 같이 준다
JS = one_line("""(function(){var j,c=new URLSearchParams(location.search).get('leafCategoryId')||'',end=function(s){return JSON.stringify({c:c,state:s})},t=function(v){return String(v==null?'':v).replace(/[^!-~¡-￮]+/g,' ').trim()};
if(!/^sell[.]smartstore[.]/.test(location.hostname))return end('login');
try{j=JSON.parse(document.body.textContent)}catch(e){return end('login')}
if(!Array.isArray(j))return j&&j.productAttributeUsable===false?JSON.stringify({c:c,a:[]}):end(/AUTH|LOGIN|SESSION/i.test(String((j||{}).code))?'login':'stop');
var by=function(x,y){return (+x.exposureOrder||0)-(+y.exposureOrder||0)},K={SINGLE_SELECT:'one',MULTI_SELECT:'many',RANGE:'range'},
L=j.filter(function(d){return d&&d.attribute&&K[d.attribute.attributeClassificationType]&&!d.attribute.deleted}).sort(by).slice(0,30);
if(j.length&&!L.length)return j.every(function(d){return d&&(d.productAttributeUsable===false||(d.attribute||{}).productAttributeUsable===false)})?JSON.stringify({c:c,a:[]}):end('stop');
var cut=function(n){return JSON.stringify({c:c,a:L.map(function(d){var v=(d.attribute.attributeValues||[]).filter(function(x){return x&&x.valid!==false&&x.attributeValueText}).sort(by).map(function(x){return t(x.attributeValueText).slice(0,40)});
return [t(d.attribute.attributeName),K[d.attribute.attributeClassificationType],v.slice(0,n),Math.max(0,v.length-n)]})})};
var n=60,s=cut(n);while(s.length>4000&&n>5){n-=5;s=cut(n)}return s})()""")


def read(line: str) -> tuple:
    """JS 의 답 한 줄 → (카테고리 번호, 양식 | None, 못 읽은 까닭 login·stop)."""
    got = json.loads(line)
    cat = str(got.get("c") or "")
    if not re.fullmatch(r"\d{4,12}", cat):
        raise ValueError("카테고리 번호가 없습니다")
    return (cat, None, got["state"]) if "a" not in got else (cat, got["a"], "")


def _same(a, b) -> bool:
    return " ".join(str(a).split()) == " ".join(str(b).split())


def tell(rows: list) -> str:
    """양식 한 줄 — «종류[a/b/c 외 3]»."""
    if not rows:
        return "스마트스토어 속성: 칸이 없는 카테고리 — 적지 않는다(건너뜀으로 적힌다)"
    return "스마트스토어 속성 칸(이름과 값을 글자까지 똑같이): " + " · ".join("%s%s[%s%s]" % (
        n, {"many": "(여럿)", "range": "(범위)"}.get(kind, ""), "/".join(v[:SHOWN]), " 외 %d" % (len(v) - SHOWN + left) if len(v) > SHOWN or left else "") for n, kind, v, left in rows)


NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _within(choices: list, value) -> str:
    """범위 칸 — 적은 값 «12자리»가 드는 구간 «10자리 ~ 15자리». 숫자가 하나가 아니거나 단위가 다르거나 경계에 걸리면 고르지 않는다."""
    unit = lambda v: re.sub(r"\s", "", NUM.sub("", v)).lower()
    got, hit = NUM.findall(str(value)), []
    if len(got) != 1:
        return ""
    n = float(got[0].replace(",", ""))
    for c in choices:
        ends = c.split("~")
        if len(ends) != 2 or any(e.strip() and unit(e) != unit(str(value)) for e in ends):
            return ""
        low, high = [float(NUM.search(e)[0].replace(",", "")) if NUM.search(e) else None for e in ends]
        if n in (low, high):
            return ""
        if (low is None or n > low) and (high is None or n < high):
            hit.append(c)
    return hit[0] if len(hit) == 1 else ""


def fits(rows: list, attrs: list) -> tuple:
    """스마트스토어 속성을 양식과 견준다 → (남길 것, 뺀 까닭들). rows 가 None 이면 양식을 모른다 — 그대로 둔다."""
    keep, off = [], []
    for a in attrs:
        box = next((r for r in rows or [] if isinstance(a, dict) and _same(r[0], a.get("name"))), None)
        if box and box[1] == "range" and isinstance(a, dict) and a.get("market") == "smartstore" and box[2] and not box[3] and not any(_same(v, a.get("value")) for v in box[2]):
            hit = _within(box[2], a.get("value"))
            if hit:
                keep.append({**a, "value": hit})
            else:
                off.append("%s=%s(구간을 하나로 정할 수 없음 — 고를 것: %s)" % (a.get("name"), a.get("value"), "/".join(box[2][:SHOWN])))
            continue
        if rows is None or not isinstance(a, dict) or a.get("market") != "smartstore" or box and (not box[2] or box[3] or any(_same(v, a.get("value")) for v in box[2])):      # 직접 적는 칸은 목록으로 가릴 수 없다
            keep.append(a)
        else:
            off.append("%s=%s(%s)" % (a.get("name"), a.get("value"), NO_BOX if not rows else "그 이름의 칸이 없음" if not box else "목록에 없음 — 고를 것: " + "/".join(box[2][:SHOWN])))
    return keep, off


def coupang(nos, sg=None) -> dict:
    """쿠팡 필수 칸 {상품번호: [칸]} — 읽지 못한 상품은 넣지 않는다(보내기 전에 다시 본다). 읽기만."""
    out = {}
    try:
        sg = sg or cop.Cleaner(delay=(0, 0))
        sg.ensure_login()
        sg.require_own()
        for no in nos:
            try:
                out[no] = cop.form(sg, no)
            except cop.No:
                continue
    except (cop.SpeedgoError, OSError, ValueError):
        pass
    return out


def fill(no, count, values, title="", sg=None) -> dict:
    """보내기 전에 쿠팡 필수 옵션을 저장한다 — coupang_options.ahead 의 답."""
    try:
        sg = sg or cop.Cleaner(delay=(0, 0))
        sg.ensure_login()
        sg.require_own()
        return cop.ahead(sg, no, count, values, True, title)
    except cop.SpeedgoError as exc:
        if exc.code == cop.EXIT_AUTH:
            raise
        return {"state": "unread", "put": {}, "lack": [], "why": exc.message}
