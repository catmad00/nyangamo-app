#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""전송 단추를 누르기 직전 — 피클 브라우저의 스피드고가 금고의 도매매 계정 것인지 맞대 본다.

저장은 스크립트가 금고 계정으로 하지만 마켓 전송은 피클 브라우저에서 누른다. 그 브라우저에 옛 계정이 남아 있으면 다른 상점으로 간다.
그래서 두 가지를 본다. 둘 다 같아야 하고, 하나라도 못 읽으면 «같음»이 아니다.
  id    도매매에 로그인한 아이디 (js_login.php 의 회원 정보)
  shop  그 스피드고 세션의 [마켓계정관리]에 적힌 판매자 번호들 — 도매매만 새 계정이고 스피드고에 옛 로그인이 남은 것을 잡는다
브라우저는 원문을 내보내지 않는다. 이번 한 번만 쓰는 표(nonce)를 섞은 값만 돌려주고, 견주는 것은 여기서 한다. 표는 묶음마다 새로 만들고 5분 뒤 버린다.
speedgo_templates.py(기본)와 precise_run.py(정밀)가 부른다. 읽기만 한다.
"""
from __future__ import annotations

import json
import re
import secrets
import time

import speedgo_setup_status as sst
from speedgo_mybox_delete import DEFAULT_JS_LOGIN, login_id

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


def load_js(nonce: str) -> str:
    """전송 창에서 읽기 시작 — 결과는 잠깐 뒤 read_js 가 가져온다. 페이지의 회원 정보 함수는 부르지 않는다(부르면 스피드고 세션이 바뀔 수 있다)."""
    return """(function(N,U,S){var w=window.__nyWho={n:N,id:null,shop:null},c=function(t){return String(t||'').replace(/[^\\x21-\\x7e]/g,'')},
H=function(t){var a=0xdeadbeef,b=0x41c6ce57,s=N+'|'+t;for(var i=0;i<s.length;i++){a=Math.imul(a^s.charCodeAt(i),2654435761);b=Math.imul(b^s.charCodeAt(i),1597334677)}
a=Math.imul(a^(a>>>16),2246822507)^Math.imul(b^(b>>>13),3266489909);b=Math.imul(b^(b>>>16),2246822507)^Math.imul(a^(a>>>13),3266489909);
return ('0000000'+(b>>>0).toString(16)).slice(-8)+('0000000'+(a>>>0).toString(16)).slice(-8)};
var old=window.gettingMemberInfo,s=document.createElement('script'),back=function(){window.gettingMemberInfo=old;s.remove()};
window.gettingMemberInfo=function(m){if(m&&m.logged&&c(m.id))w.id=H(c(m.id).toLowerCase())};s.onload=s.onerror=back;s.src=U+'?callback=gettingMemberInfo&_='+N;document.head.appendChild(s);
fetch('%s',{credentials:'same-origin',cache:'no-store'}).then(function(r){return r.ok?r.text():''}).then(function(t){
if(t.indexOf('로그인후 이용하세요')>=0)return;var d=new DOMParser().parseFromString(t,'text/html'),v=S.map(function(n){var e=d.querySelector('input[name="'+n+'"]');return e?c(e.getAttribute('value')):''});
if(v.join(''))w.shop=H(v.join('|'))}).catch(function(){})})(%s,%s,%s);""" % (sst.CONFIG_PATH, json.dumps(nonce), json.dumps(DEFAULT_JS_LOGIN), json.dumps(SLOTS))


READ_JS = "(window.__nyWho||null)"


def mine(client) -> dict:
    """금고 계정의 {id, shop} — 스피드고에 금고 계정으로 들어가 읽는다."""
    html = client.config_with_login()
    client.require_own()
    form = sst.read_form(html)
    vals = [_clean(sst.text_value(form, n)) for n in SLOTS]
    return {"id": _clean(login_id()).lower(), "shop": "|".join(vals) if any(vals) else ""}


def why(look, tick, own: dict, clock=time.time) -> str:
    """'' = 같은 계정 · who_other · who_left · who_unread. look = 전송 창이 돌려준 who, tick = 이 묶음에 만들어 둔 표."""
    if not isinstance(look, dict) or not tick or look.get("n") != tick.get("nonce") or not 0 <= clock() - tick.get("at", 0) <= FRESH:
        return "who_unread"
    if not look.get("id") or not own["id"]:
        return "who_unread"
    if look["id"] != digest(tick["nonce"], own["id"]):
        return "who_other"
    if not look.get("shop") or not own["shop"]:
        return "who_unread"
    return "" if look["shop"] == digest(tick["nonce"], own["shop"]) else "who_left"
