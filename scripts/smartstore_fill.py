#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스마트스토어센터에서 읽는 JS 셋 — 어느 스토어인지(store_js) · 맞는 상품인지(product_js) · 속성 칸이 어떤지(form_js). precise_run.py 의 store·fill 이 찍는다.

피클 브라우저의 JS 는 읽기만 된다(docs/pickle-runtime.md «browser_evaluate») — 요청·저장소·클릭·이동은 하지 않는다. 고르고 누르는 것은 브라우저 도구가 하고, JS 는 무엇을 고를지와 들어갔는지를 말한다.
화면 모양은 실제 화면에서 읽었다(docs/speedgo-send-facts.md «스마트스토어센터»).
지키는 선
- 스토어가 맞다고 확인되기 전에는 상품을 열지도 저장하지도 않는다. 맞는지는 화면 위 «내 스토어» 주소의 이름으로, 상품은 상품 정보의 스토어 주소(없으면 판매자 번호의 셈값)와 판매자상품코드로 본다.
- 스토어 이름은 이번 한 번만 쓰는 표를 섞은 셈값으로만 찍고 견준다 — 피클은 금고에 있는 글자를 «[secret]» 으로 가려서, 이름을 그대로 넣으면 늘 «다른 스토어»가 된다.
- 팝업은 닫기만 한다. 동의·인증·확인은 누르지 않는다. 2단계 인증과 보안문자는 넘지 않는다.
- 목록에 똑같은 값이 있을 때만, 비어 있는 칸만 고른다. 저장은 상품마다 하루 한 번(precise_run.py 가 센다) — 저장한 뒤 화면을 새로 열어 읽은 것만 «넣었다»고 적는다.
"""
from __future__ import annotations

import json

import speedgo_who as who

LOGIN = "https://accounts.commerce.naver.com/login?url=https%3A%2F%2Fsell.smartstore.naver.com%2F%23%2Flogin-callback"
LOGOUT = "https://accounts.commerce.naver.com/logout"
CENTER = "https://sell.smartstore.naver.com"
HOME = CENTER + "/#/home/dashboard"
STATES = ("ok", "login", "cert", "other", "later")      # later = 판매자 번호로만 알 수 있어 상품을 넣기 전에 본다
SHOPS = """shops=[].map.call(document.querySelectorAll('a[href]'),function(e){var m=/^https:\\/\\/(?:m\\.)?(?:smartstore|brand)\\.naver\\.com\\/([\\w.-]+)\\/?$/.exec(e.href);return m?m[1].toLowerCase():''}).filter(function(v,i,a){return v&&a.indexOf(v)===i})"""

STORE_JS = """(function(C){var N=C.nonce,%s,%s;
return JSON.stringify({state:location.hostname!=='sell.smartstore.naver.com'||/^\\/home\\/?$/.test(location.pathname)?'login':shops.length!==1?'wait':!C.slug?'later':H(shops[0])===C.slug?'ok':'other'})})(%%s)""" % (who.HASH_JS, SHOPS)

PRODUCT_JS = """(function(C){var N=C.nonce,%s,j=null,end=function(s,o){return JSON.stringify(Object.assign({state:s},o))};
try{j=JSON.parse(document.body.textContent)}catch(e){return end(/(^|\\.)accounts\\./.test(location.hostname)||/\\/home/.test(location.pathname)?'login':'stop',{why:'상품 정보 화면이 아님'})}
var c=j.singleChannelProduct,a=j.simpleAccountInfo||{},p=(c||{}).product||{};if(!c||!c.productNo)return end(/AUTH|LOGIN|SESSION/i.test(String(j.code))?'login':'stop',{why:'이 스토어에 그 상품번호가 없음'});
var own=(a.ownerChannelInfoList||[]).map(function(x){return String(x.fullUrl||x.url||'').replace(/\\/+$/,'').split('/').pop().toLowerCase()});
if(C.slug?own.map(H).indexOf(C.slug)<0:C.ids.indexOf(H(String(a.accountId)))<0)return end('other');
var code=String(((p.detailAttribute||{}).sellerCodeInfo||{}).sellerManagementCode||'');if(code!==C.no&&code.indexOf(C.no+'||')!==0)return end('stop',{why:'다른 상품임(판매자상품코드 '+code.slice(0,20)+')'});
return end('ok',{edit:'%s/#/products/edit/'+c.productNo,film:!!((c.videos||[]).length||c.videoRegisterYn||(p.videos||[]).length||p.videoRegisterYn)})})(%%s)""" % (who.HASH_JS, CENTER)

FORM_JS = """(function(C){var N=C.nonce,%s,t=function(v){return String(v==null?'':v).replace(/\\s+/g,' ').trim()},see=function(e){return e.getClientRects().length>0},%s,end=function(s,o){return JSON.stringify(Object.assign({state:s},o))};
if(location.pathname.indexOf('/products/edit/')!==0)return end('wait',{why:'수정 화면이 아직 아님'});
if(C.slug&&(shops.length!==1||H(shops[0])!==C.slug))return end(shops.length?'other':'wait');
var f=[].find.call(document.querySelectorAll('iframe'),function(x){return x.src.indexOf('/products/edit/')>=0}),D=f&&f.contentDocument;if(!D||!D.body)return end('wait',{why:'폼이 아직 안 뜸'});
var docs=[document,D],all=function(q){return docs.reduce(function(a,d){return a.concat([].slice.call(d.querySelectorAll(q)))},[])},
open=all('.modal-dialog,[role=dialog],[class*=layer_popup],[class*=popup_wrap]').filter(see),table=open.filter(function(m){return m.querySelector('ncp-product-attribute-table')})[0],
popup=open.filter(function(m){return m!==table}).map(function(m){return t(m.innerText).slice(0,120)}).filter(Boolean)[0]||'';
if(popup)return end('popup',{why:popup});
var rows=all('ncp-product-attribute-table tr'),more=!table&&[].some.call(D.querySelectorAll('button'),function(b){return /속성 더 입력하기/.test(t(b.innerText))&&see(b)}),
put=[],skip=[],pick=[],lack=[],late=[];
if(C.want.length&&!rows.length&&!more)return end('wait',{why:'속성 칸이 아직 안 뜸'});
var read=function(r){var s=r.querySelector('select'),now,can,it,own=s?[]:[].filter.call(r.querySelectorAll('input,textarea'),function(e){return !/checkbox|radio|hidden/.test(e.type)});
if(own.length)return {own:1,now:own.map(function(e){return t(e.value)}).filter(Boolean),can:[]};
if(s){var o=s.selectize?s.selectize.options:null;can=o?Object.keys(o).map(function(k){return t(o[k].text||o[k].attributeValueText||o[k].name||([].filter.call(s.options,function(e){return e.value===k})[0]||{}).textContent)}):[].map.call(s.options,function(e){return t(e.textContent)});
it=[].filter.call(r.querySelectorAll('.selectize-input .item'),see).map(function(e){return t(e.textContent)});now=it.length?it:s.value&&s.selectedIndex>=0?[t(s.options[s.selectedIndex].textContent)]:[]}
else{var L=[].slice.call(r.querySelectorAll('label')),on=function(l){var i=l.querySelector('input');return !!(i&&i.checked)};can=L.map(function(l){return t(l.textContent)});now=L.filter(on).map(function(l){return t(l.textContent)})}
return {now:now,can:can.filter(Boolean)}};
C.want.forEach(function(w){var hit=rows.filter(function(x){var h=x.querySelector('th');return h&&t(h.textContent)===w[0]}).map(read);
if(!hit.length)return lack.push(w[0]);
if(hit.some(function(h){return h.now.indexOf(w[1])>=0}))return put.push(w[0]);
if(hit.every(function(h){return h.own}))return skip.push([w[0],'직접 적는 칸']);
if(hit.some(function(h){return !h.own&&!h.can.length}))return late.push(w[0]);
if(!hit.some(function(h){return h.can.indexOf(w[1])>=0}))return skip.push([w[0],'목록에 없음']);
if(hit.some(function(h){return h.now.length}))return skip.push([w[0],'이미 다른 값']);
pick.push(w.slice(0,2))});
if(late.length)return end('wait',{why:'고를 값이 아직 안 뜸: '+late.join(',')});
var left=lack.filter(function(n){return put.indexOf(n)<0});
if(left.length&&more&&!pick.length)return end('more',{why:left.join(',')});
if(!more)left.forEach(function(n){skip.push([n,'목록에 없음'])});
return end(pick.length?'pick':'ready',{pick:pick,box:!!table,told:(put.length?' --attrs "'+put.filter(function(n,i,a){return a.indexOf(n)===i}).join(',')+'"':'')
+skip.concat(pick.map(function(w){return [w[0],'넣지 못함']})).filter(function(w){return put.indexOf(w[0])<0}).map(function(w){return ' --skip "'+w[0]+'='+w[1]+'"'}).join('')})})(%%s)""" % (who.HASH_JS, SHOPS)


def _fill(js: str, want: dict) -> str:
    return js.replace("%s", json.dumps(want, ensure_ascii=False))


def product_url(shop: str) -> str:
    """상품 정보만 나오는 주소 — 마켓상품번호로 수정 화면 번호와 스토어·판매자상품코드를 읽는다."""
    return "%s/api/channel-products/%s" % (CENTER, shop)


def _mine(store: dict, clock) -> dict:
    """견줄 값 {nonce, slug, ids} — 스토어 이름도 판매자 번호도 셈한 값으로만 나간다."""
    nonce, slug = who.ticket(clock)["nonce"], (store.get("slug") or "").lower()
    return {"nonce": nonce, "slug": who.digest(nonce, slug) if slug else "", "ids": [] if slug else [who.digest(nonce, i) for i in store.get("ids") or []]}


def store_js(store: dict, clock) -> str:
    """store = {slug, ids:[판매자 번호]}."""
    return _fill(STORE_JS, _mine(store, clock))


def product_js(store: dict, clock, no: str) -> str:
    return _fill(PRODUCT_JS, {**_mine(store, clock), "no": str(no)})


def form_js(store: dict, clock, rows=()) -> str:
    return _fill(FORM_JS, {**_mine(store, clock), "want": [[" ".join(str(r["name"]).split()), " ".join(str(r["value"]).split())] for r in rows]})


def signin(slot_id: str, slot_pw: str) -> str:
    """로그인이 안 됐거나 다른 스토어일 때 할 일."""
    return "\n".join((
        "   로그인 안 됨 → %s 의 «이메일/판매자 아이디로 로그인» 칸에 금고 «%s»·«%s» 로 한 번. 로그인한 뒤 /home 으로 떨어져도 실패가 아니다 — 곧바로 %s 를 열고 같은 JS 로 확인한다." % (LOGIN, slot_id, slot_pw, HOME),
        "   다른 스토어 → 상품을 열거나 저장하지 않는다. 로그인이 열린 채 다른 아이디로 들어가면 옛 스토어로 튕기므로 먼저 %s 로 끝낸 뒤 위와 같이. 이것도 한 번만." % LOGOUT,
        "   2단계 인증·인증번호·보안문자 → 넘어가지 않는다."))
