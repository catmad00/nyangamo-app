#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전송 단추를 누르기 직전 — 피클 브라우저의 스피드고가 금고의 도매매 계정 것인지 맞대 본다.

저장은 스크립트가 금고 계정으로 하지만 마켓 전송은 피클 브라우저에서 누른다. 그 브라우저에 옛 계정이 남아 있으면 다른 상점으로 간다.
그래서 두 가지를 본다. 둘 다 같아야 하고, 하나라도 못 읽으면 «같음»이 아니다.
  id    도매매에 로그인한 아이디 (js_login.php 의 회원 정보)
  shop  그 스피드고 세션의 [마켓계정관리]에 적힌 판매자 번호들 — 도매매만 새 계정이고 스피드고에 옛 로그인이 남은 것을 잡는다
피클 브라우저의 JS 는 읽기만 된다(docs/pickle-runtime.md «browser_evaluate») — 그래서 두 화면을 직접 열어 화면에 있는 것만 읽는다.
브라우저는 원문을 내보내지 않는다. 이번 한 번만 쓰는 표(nonce)를 섞은 값만 돌려주고, 견주는 것은 여기서 한다. 표는 묶음마다 새로 만들고 5분 뒤 버린다.
speedgo_templates.py(기본)와 precise_run.py(정밀)가 부른다. 읽기만 한다.
"""
from __future__ import annotations

import json
import re
import secrets
import time

import speedgo_setup_status as sst
from speedgo_mybox_delete import DEFAULT_JS_LOGIN, DEFAULT_SPEEDGO, JS_LOGIN_CALLBACK, login_id

FRESH = 300                    # 초 — 읽은 지 이만큼 지난 확인은 쓰지 않는다
SLOTS = list(dict.fromkeys(n for m in sst.MARKETS for n in [*m["slots"], m["seller"]]))
WHY = {
    "who_other": "피클 브라우저의 스피드고가 지금 쓰는 도매매 계정이 아닙니다",
    "who_left": "피클 브라우저의 스피드고에 옛 계정의 로그인이 남아 있습니다",
    "who_unread": "피클 브라우저의 스피드고가 어느 계정인지 읽지 못했습니다",
}
HOW = "전송 단추를 누르지 말고 guides/playbooks/start-ready.md «피클 브라우저 로그인 맞추기»를 한 뒤 전송 창을 새로 열어 처음부터 다시 합니다."


def _clean(text) -> str:
    return re.sub(r"[^\x21-\x7e]", "", str(text or ""))


def one_line(js: str) -> str:
    """찍을 JS 한 줄 — 피클은 글로 옮겨 적는다. 줄이 나뉘거나 백슬래시가 있으면 옮기다 깨져 코드를 다시 읽는다(0.1.24 에서 여섯 번).
    그래서 우리 JS 는 정규식에도 백슬래시를 쓰지 않는다: 빈칸 = [^!-~¡-￮] · 점 = [.] · 빗금 = [/]. test_browser_js.py 가 지킨다."""
    return " ".join(js.split("\n"))


def lit(value) -> str:
    """값 → JS 에 넣을 글. 큰따옴표가 든 글(15")은 작은따옴표로 감싸 백슬래시를 만들지 않는다."""
    if isinstance(value, dict):
        return "{%s}" % ",".join("%s:%s" % (lit(k), lit(v)) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return "[%s]" % ",".join(map(lit, value))
    out = json.dumps(value, ensure_ascii=False)
    return "'%s'" % value if isinstance(value, str) and '"' in value and not re.search(r"['\\\x00-\x1f]", value) else out


def digest(nonce: str, text: str) -> str:
    """브라우저의 H 와 같은 셈(cyrb53) — 전송 창 안에서 기다림 없이 끝나야 해서 crypto.subtle 을 쓰지 않는다."""
    a, b, mask = 0xDEADBEEF, 0x41C6CE57, 0xFFFFFFFF
    for ch in nonce + "|" + text:
        a = ((a ^ ord(ch)) * 2654435761) & mask
        b = ((b ^ ord(ch)) * 1597334677) & mask
    a = (((a ^ (a >> 16)) * 2246822507) & mask) ^ (((b ^ (b >> 13)) * 3266489909) & mask)
    b = (((b ^ (b >> 16)) * 2246822507) & mask) ^ (((a ^ (a >> 13)) * 3266489909) & mask)
    return "%08x%08x" % (b, a)


def ticket(clock=time.time) -> dict:
    return {"nonce": secrets.token_hex(12), "at": int(clock())}


PAGES = (DEFAULT_JS_LOGIN + "?callback=" + JS_LOGIN_CALLBACK, DEFAULT_SPEEDGO + sst.CONFIG_PATH)
HASH_JS = """H=function(t){var a=0xdeadbeef,b=0x41c6ce57,s=N+'|'+t;for(var i=0;i<s.length;i++){a=Math.imul(a^s.charCodeAt(i),2654435761);b=Math.imul(b^s.charCodeAt(i),1597334677)}
a=Math.imul(a^(a>>>16),2246822507)^Math.imul(b^(b>>>13),3266489909);b=Math.imul(b^(b>>>16),2246822507)^Math.imul(a^(a>>>13),3266489909);
return ('0000000'+(b>>>0).toString(16)).slice(-8)+('0000000'+(a>>>0).toString(16)).slice(-8)}"""


def read_js(nonce: str) -> str:
    """PAGES 의 두 화면에서 하나씩 돌린다(같은 JS) — 화면에 이미 있는 것만 읽어 «id.표.셈값» 이나 «shop.표.셈값» 을 준다. 못 읽으면 빈 글. 원문은 내보내지 않는다."""
    return one_line("""(function(N,S){var c=function(t){return String(t||'').replace(/[^!-~]/g,'')},%s,
b=document.body?document.body.textContent:'',m=/gettingMemberInfo[^!-￮]*[(][^!-￮]*([{][^]*[}])[^!-￮]*[)]/.exec(b),v;
if(m){try{m=JSON.parse(m[1])}catch(e){return ''}return m.logged&&c(m.id)?'id.'+N.slice(0,8)+'.'+H(c(m.id).toLowerCase()):''}
if(b.indexOf('로그인후 이용하세요')>=0)return '';
v=S.map(function(n){var e=document.querySelector('input[name="'+n+'"]');return e?c(e.getAttribute('value')):''});
return v.join('')?'shop.'+N.slice(0,8)+'.'+H(v.join('|')):''})(%s,%s)""" % (HASH_JS, lit(nonce), lit(SLOTS)))


def steps(nonce: str) -> str:
    """피클에게 — 어느 계정인지 읽는 법."""
    return "새 탭 하나에서(열려 있는 전송 창은 그대로 둔다) 아래 두 주소를 차례로 열고, 열 때마다 이 JS 를 한 번 실행한다(읽기만). 답 두 개를 --who 에 하나씩 그대로 붙인다. 빈 답이면 그 화면을 한 번만 다시. 둘째 주소가 «도매매 로그인을 해주세요»로 튕기면 %s 을 열어 왼쪽 [마켓계정관리]로 들어간다.\n  %s\n  %s\n%s" % (DEFAULT_SPEEDGO + "/", *PAGES, read_js(nonce))


def look(said, tick) -> dict | None:
    """--who 로 받은 답들 → {n, id, shop}. 이번 표가 아닌 것은 버린다."""
    if not tick:
        return None
    rows = [str(s).strip().strip("\"'").split(".") for s in said or []]
    return {"n": tick["nonce"], "id": None, "shop": None, **{r[0]: r[2] for r in rows if len(r) == 3 and r[0] in ("id", "shop") and r[1] == tick["nonce"][:8]}}


def mine(client) -> dict:
    """금고 계정의 {id, shop} — 스피드고에 금고 계정으로 들어가 읽는다."""
    html = client.config_with_login()
    client.require_own()
    form = sst.read_form(html)
    vals = [_clean(sst.text_value(form, n)) for n in SLOTS]
    return {"id": _clean(login_id()).lower(), "shop": "|".join(vals) if any(vals) else ""}


def why(look, tick, own: dict, clock=time.time) -> str:
    """'' = 같은 계정 · who_other · who_left · who_unread. look = look() 이 모은 것, tick = 이 묶음에 만들어 둔 표."""
    if not isinstance(look, dict) or not tick or look.get("n") != tick.get("nonce") or not 0 <= clock() - tick.get("at", 0) <= FRESH:
        return "who_unread"
    if not look.get("id") or not own["id"]:
        return "who_unread"
    if look["id"] != digest(tick["nonce"], own["id"]):
        return "who_other"
    if not look.get("shop") or not own["shop"]:
        return "who_unread"
    return "" if look["shop"] == digest(tick["nonce"], own["shop"]) else "who_left"
