#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""판매자센터에서 읽는 JS — 어느 스토어인지(store_js) · 맞는 상품인지(product_js) · 속성 칸이 어떤지(form_js) · 쿠팡 윙이 이 사업자의 것인지(wing_js). precise_run.py 의 store·fill 이 찍는다.

피클 브라우저의 JS 는 읽기만 된다(docs/pickle-runtime.md «browser_evaluate») — 요청·저장소·클릭·이동은 하지 않는다. 고르고 누르는 것은 브라우저 도구가 하고, JS 는 무엇을 고를지와 들어갔는지를 말한다.
화면 모양은 실제 화면에서 읽었다(docs/speedgo-send-facts.md «스마트스토어센터»).
지키는 선
- 스토어가 맞다고 확인되기 전에는 상품을 열지도 저장하지도 않는다. 맞는지는 화면 위 «내 스토어» 주소의 이름으로, 상품은 상품 정보의 스토어 주소(없으면 판매자 번호의 셈값)와 판매자상품코드로 본다.
- 스토어 이름은 이번 한 번만 쓰는 표를 섞은 셈값으로만 찍고 견준다 — 피클은 금고에 있는 글자를 «[secret]» 으로 가려서, 이름을 그대로 넣으면 늘 «다른 스토어»가 된다.
- 팝업은 닫기만 한다. 동의·인증·확인은 누르지 않는다. 2단계 인증과 보안문자는 넘지 않는다.
- 목록에 똑같은 값이 있을 때만, 비어 있는 칸만 고른다. 저장은 상품마다 하루 한 번(precise_run.py 가 센다) — 저장한 뒤 화면을 새로 열어 읽은 것만 «넣었다»고 적는다.
"""
from __future__ import annotations

import speedgo_who as who

LOGIN = "https://accounts.commerce.naver.com/login?url=https%3A%2F%2Fsell.smartstore.naver.com%2F%23%2Flogin-callback"
LOGOUT = "https://accounts.commerce.naver.com/logout"
WING = "https://wing.coupang.com/"
WING_EDIT = WING + "tenants/seller-web/vendor-inventory/modify?vendorInventoryId=%s"      # 마켓상품번호로 바로 열린다(12-27 실제 화면) — 상품을 찾지 않는다
CENTER = "https://sell.smartstore.naver.com"
HOME = CENTER + "/#/home/dashboard"
STATES = ("ok", "login", "cert", "other", "later")      # later = 판매자 번호로만 알 수 있어 상품을 넣기 전에 본다
SHOPS = """shops=[].map.call(document.querySelectorAll('a[href]'),function(e){var m=/^https:[/][/](?:m[.])?(?:smartstore|brand)[.]naver[.]com[/]([A-Za-z0-9_.-]+)[/]?$/.exec(e.href);return m?m[1].toLowerCase():''}).filter(function(v,i,a){return v&&a.indexOf(v)===i})"""

STORE_JS = """(function(C){var N=C.nonce,%s,%s;
return JSON.stringify({state:location.hostname!=='sell.smartstore.naver.com'||/^[/]home[/]?$/.test(location.pathname)?'login':shops.length!==1?'wait':!C.slug?'later':H(shops[0])===C.slug?'ok':'other'})})(%%s)""" % (who.HASH_JS, SHOPS)

PRODUCT_JS = """(function(C){var N=C.nonce,%s,j=null,end=function(s,o){return JSON.stringify(Object.assign({state:s},o))};
try{j=JSON.parse(document.body.textContent)}catch(e){return end(/(^|[.])accounts[.]/.test(location.hostname)||/[/]home/.test(location.pathname)?'login':'stop',{why:'상품 정보 화면이 아님'})}
var c=j.singleChannelProduct,a=j.simpleAccountInfo||{},p=(c||{}).product||{};if(!c||!c.productNo)return end(/AUTH|LOGIN|SESSION/i.test(String(j.code))?'login':'stop',{why:'이 스토어에 그 상품번호가 없음'});
var own=(a.ownerChannelInfoList||[]).map(function(x){return String(x.fullUrl||x.url||'').replace(/[/]+$/,'').split('/').pop().toLowerCase()});
if(C.slug?own.map(H).indexOf(C.slug)<0:C.ids.indexOf(H(String(a.accountId)))<0)return end('other');
var code=String(((p.detailAttribute||{}).sellerCodeInfo||{}).sellerManagementCode||'');if(code!==C.no&&code.indexOf(C.no+'||')!==0)return end('stop',{why:'다른 상품임(판매자상품코드 '+code.slice(0,20)+')'});
return end('ok',{edit:'%s/#/products/edit/'+c.productNo})})(%%s)""" % (who.HASH_JS, CENTER)

FORM_JS = """(function(W){var t=function(v){return String(v==null?'':v).replace(/[^!-~¡-￮]+/g,' ').trim()},see=function(e){return e.getClientRects().length},J=function(s,o){return JSON.stringify(Object.assign({state:s},o))},K='ncp-product-attribute-table',
f=[].find.call(document.querySelectorAll('iframe'),function(x){return /[/]products[/]edit[/]/.test(x.src)}),D=f&&f.contentDocument;if(!D||!D.body)return J('wait');
var A=function(q,p){return [].slice.call((p||D).querySelectorAll(q))},X=function(l){return l.map(function(e){return t(e.textContent)}).filter(Boolean)},Q='.modal-dialog,[role=dialog],[class*=layer_popup],[class*=popup_wrap]',
o=A(Q,document).concat(A(Q)).filter(see),b=o.filter(function(m){return m.querySelector(K)}),p=o.filter(function(m){return b.indexOf(m)<0})[0];if(p)return J('popup',{why:t(p.innerText).slice(0,80)});
if(W[0]&&A('*').some(function(e){return !e.children.length&&/입력할 상품속성이 없습니다/.test(e.textContent)&&see(e)})){var z={};W.forEach(function(w){z[w[0]]='이 카테고리에는 속성 칸이 없음'});return J('ready',{s:z,box:!!b[0],fold:false})}
var R=A(K+' tr'),M=!b[0]&&A('button').some(function(e){return see(e)&&/속성 더 입력하기/.test(e.innerText)}),s={},n=0,
C=function(x){var z=x.selectize;return z?Object.keys(z.options).map(function(k){var q=z.options[k];return t(q.text||q.attributeValueText||q.name)}):X(A('option',x))},
g=function(r,v){var S=A('select',r),x=S.filter(function(e){return C(e).indexOf(v)>=0})[0]||S[0],z=x&&x.selectize,c,w,L=A('label',r);var T=x?[]:A('input,textarea',r).filter(function(e){return !/checkbox|radio|hidden/.test(e.type)});if(T[0])return T.some(function(e){return t(e.value)===v})?'ok':T.some(function(e){return /[^0.,]/.test(t(e.value))})?'이미 다른 값':'직접 적는 칸';
if(x){c=C(x);w=S[1]?[]:X(A('.selectize-input .item',r));if(S[1]&&z)w=[].concat(z.items||[]).map(function(k){var q=z.options[k]||{};return t(q.text||q.attributeValueText||q.name)}).filter(Boolean);if(!w[0]&&x.value)w=X([x.options[x.selectedIndex]])}
else{c=X(L);w=X(L.filter(function(l){var i=l.querySelector('input');return i&&i.checked}))}
return w.indexOf(v)>=0?'ok':!c[0]?'late':c.indexOf(v)<0?'목록에 없음':w[0]?'이미 다른 값':'pick'};
W.forEach(function(w){var h=R.filter(function(r){var e=r.querySelector('th');return e&&t(e.textContent)===w[0]}).map(function(r){return g(r,w[1])});
s[w[0]]=['ok','late','pick','이미 다른 값','목록에 없음','직접 적는 칸'].filter(function(k){return h.indexOf(k)>=0})[0]||'lack'});
var is=function(k){return Object.keys(s).some(function(n){return s[n]===k})};
return is('late')||W[0]&&!R[0]&&!M?J('wait'):J(is('pick')?'pick':is('lack')&&M?'more':'ready',{s:s,box:!!b[0],fold:is('lack')&&M})})(%s)"""

WING_JS = """(function(C){var N=C.nonce,%s,c=(document.documentElement.outerHTML.match(/(?:^|[^A-Za-z0-9_])A0[0-9]{7}(?![A-Za-z0-9_])/g)||[]).map(function(v){return v.slice(-9)}).filter(function(v,i,a){return a.indexOf(v)===i});
return JSON.stringify({state:!/^wing[.]/.test(location.hostname)?'login':!c[0]?'unread':c.some(function(v){return C.ids.indexOf(H(v))>=0})?'ok':'other'})})(%%s)""" % who.HASH_JS


def _fill(js: str, want) -> str:
    return who.one_line(js.replace("%s", who.lit(want)))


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


def form_js(rows=()) -> str:
    """속성 칸마다 지금 어떤지 — 어느 스토어의 어느 상품인지는 product_js 가 먼저 가렸다."""
    return _fill(FORM_JS, [[" ".join(str(r["name"]).split()), " ".join(str(r["value"]).split())] for r in rows])


def wing_js(codes: list, clock) -> str:
    """쿠팡 윙이 이 사업자의 것인가 — 업체코드는 셈한 값으로만 나간다."""
    nonce = who.ticket(clock)["nonce"]
    return _fill(WING_JS, {"nonce": nonce, "ids": [who.digest(nonce, c) for c in codes]})


def told(seen: dict) -> tuple:
    """저장한 뒤 다시 읽은 form_js 의 답 → (들어간 속성 이름들, {이름: 못 넣은 까닭})."""
    rows = seen.get("s") if isinstance(seen, dict) and seen.get("state") in ("ready", "pick") and isinstance(seen.get("s"), dict) else None
    if rows is None:
        raise ValueError("속성 칸을 다 읽은 답(state 가 ready·pick)이 아닙니다")
    return [n for n, v in rows.items() if v == "ok"], {n: {"pick": "넣지 못함", "lack": "접힌 속성을 펼치지 않아 못 봄" if seen.get("fold") else "목록에 없음"}.get(v, v) for n, v in rows.items() if v != "ok"}


def signin(market: str, names: tuple, other: bool) -> str:
    """로그인을 한 번 하는 법. names = 금고의 (아이디, 비밀번호) 이름 — 없으면 사이트에 저장된 로그인. other = 다른 사업자로 들어가 있다."""
    out, at = (LOGOUT, LOGIN) if market == "smartstore" else ("윙 오른쪽 위 메뉴의 [로그아웃]", WING)
    return "\n".join((
        "지금 한 번만 로그인합니다.",
        *(["  먼저 %s 로 끝낸다(열린 채 다른 아이디로 들어가면 옛 계정으로 튕긴다)." % out] if other else []),
        "  %s 에서%s %s 한 번. 값은 읽거나 적지 않는다." % (at, " «이메일/판매자 아이디로 로그인» 칸에" if market == "smartstore" else "", "금고 «%s»·«%s» 로" % names if names else "사이트에 저장된 로그인으로"),
        "  열었는데 이미 판매자 화면이면 로그인하지 않고 확인 JS 부터 다시 실행한다. 아이디·비밀번호 두 칸이 찬 것을 본 뒤에 [로그인]을 한 번만 누른다 — 비어 있으면 누르지 않는다. 안 들어가지면 화면의 까닭 글을 읽고 그대로 적는다.",
        "  들어간 뒤 어느 화면에 떨어지든 앞에서 받은 확인 JS 를 그 주소에서 다시 실행한다. ok 가 아니면 다시 로그인하지 않고 이 마켓은 못 넣은 것으로 적는다.",
        "  2단계 인증·인증번호·보안문자 → 넘어가지 않고 회원에게 알린다."))
