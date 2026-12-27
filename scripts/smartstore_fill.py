#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스마트스토어센터에서 돌리는 JS 하나 — 어느 스토어인지 보고, 맞는 상품의 수정 화면을 열어, 속성을 넣고 저장한 뒤 다시 읽어 확인한다. precise_run.py 의 store·fill 이 찍는다.

같은 JS 를 답의 state 가 go 인 동안 되풀이한다. 화면 모양은 12-27 실제 화면에서 읽었다(docs/speedgo-send-facts.md «스마트스토어센터»).
  ok    스토어가 맞다(store) · done 다 됨(told 를 filled 에 붙인다) · go 화면을 옮겼다 → 3초 뒤 같은 JS · film 동영상 파일을 붙일 차례
  login 로그인 안 됨 · cert 2단계 인증이 안 끝남 · other 다른 스토어 · stop 사람 눈이 필요함(why)
지키는 선
- 스토어가 맞다고 확인되기 전에는 상품을 찾지도 저장하지도 않는다. 맞는지는 주소 이름(스피드고 설정의 상점 ID)으로, 없으면 판매자 번호의 셈값으로 본다.
- 팝업은 닫는 단추만 누른다. 동의·인증·확인은 누르지 않는다. 2단계 인증과 보안문자는 넘지 않는다.
- 목록에 똑같은 값이 있을 때만, 비어 있는 칸만 고른다. 넣은 것이 하나도 없으면 저장하지 않는다(덜 뜬 화면). 저장은 상품마다 하루 한 번 — 다시 돌리면 확인만 한다.
"""
from __future__ import annotations

import json

import speedgo_who as who

LOGIN = "https://accounts.commerce.naver.com/login?url=https%3A%2F%2Fsell.smartstore.naver.com%2F%23%2Flogin-callback"
LOGOUT = "https://accounts.commerce.naver.com/logout"
HOME = "https://sell.smartstore.naver.com/#/home/dashboard"
STATES = ("ok", "login", "cert", "other")

JS = r"""(async function(C){
var W=window,old=W.__nyFill;if(old&&old.busy&&Date.now()-old.at<60000)return old;
var R=W.__nyFill={busy:true,state:'busy',at:Date.now()},end=function(s,o){return W.__nyFill=Object.assign({state:s,at:Date.now()},o||{})},z=function(ms){return new Promise(function(r){setTimeout(r,ms)})},
H=function(t){var a=0xdeadbeef,b=0x41c6ce57,s=C.nonce+'|'+t;for(var i=0;i<s.length;i++){a=Math.imul(a^s.charCodeAt(i),2654435761);b=Math.imul(b^s.charCodeAt(i),1597334677)}
a=Math.imul(a^(a>>>16),2246822507)^Math.imul(b^(b>>>13),3266489909);b=Math.imul(b^(b>>>16),2246822507)^Math.imul(a^(a>>>13),3266489909);return ('0000000'+(b>>>0).toString(16)).slice(-8)+('0000000'+(a>>>0).toString(16)).slice(-8)},
J={Accept:'application/json','Content-Type':'application/json'},t=function(v){return String(v==null?'':v).replace(/\s+/g,' ').trim()},
ask=async function(u,b){var r=await fetch(u,{method:b?'POST':'GET',credentials:'include',headers:J,body:b?JSON.stringify(b):undefined});if(r.status===401||r.status===403)throw Error('login');if(r.status===459)throw Error('cert');if(!r.ok)throw Error('HTTP '+r.status);return r.json()},
me=async function(){var r=await fetch('/api/login/init?needLoginInfoForAngular=true&stateName=home',{credentials:'include',headers:{Accept:'application/json'}}),i=null;try{i=JSON.parse(decodeURIComponent(r.headers.get('x-ncp-login-info')||''))}catch(e){}return r.headers.get('x-ses-valid')==='1'&&i&&i.accountId?i:null},
slug=function(u){return String(u||'').split('?')[0].replace(/\/+$/,'').split('/').pop().toLowerCase()},
mine=function(x){return C.slug?slug(x.fullUrl||x.url)===C.slug:C.ids.indexOf(H(String(x.accountId)))>=0};
try{
if(location.hostname!=='sell.smartstore.naver.com')return end(/(^|\.)naver\.com$/.test(location.hostname)?'login':'stop',{why:'스마트스토어센터 화면이 아님'});
var now=await me(),moved=false;if(!now)return end('login');
if(!mine(now)){var ch=[];try{ch=(await ask('/api/login/channels')).filter(mine)}catch(e){}
if(ch.length!==1)return end('other',{now:slug(now.fullUrl)});
var home=location.origin+'/#/home/dashboard';await fetch('/api/login/change-channel?channelNo='+ch[0].channelNo+'&roleNo='+ch[0].roleNo+'&url='+encodeURIComponent(home),{method:'POST',credentials:'include',headers:Object.assign({'x-to-stateName':'work.channel-select','x-current-state':home},J),body:JSON.stringify({channelNo:ch[0].channelNo,roleNo:ch[0].roleNo,url:home})});
now=await me();moved=true;if(!now||!mine(now))return end('other',{now:now?slug(now.fullUrl):''})}
if((await fetch('/api/seller/notification/new-notification',{credentials:'include',headers:{Accept:'application/json','X-Requested-With':'XMLHttpRequest'}})).status===459)return end('cert');
if(!C.shop)return end('ok',{now:slug(now.fullUrl)});
var s=await ask('/api/products/list/search',{searchKeywordType:'CHANNEL_PRODUCT_NO',searchKeyword:C.shop,productName:'',modelName:'',manufacturerName:'',brandName:'',searchDynamicPricingType:'ALL',searchPeriodType:'PROD_REG_DAY',deliveryAttributeType:'',productKindType:'',etcCondition:'',subscriptionType:'',logisticsCompanyNo:'',deliveryCompanyId:'',useDeliveryCompany:true,evaluateSkuStatusType:'',dynamicPricingAvailabilityType:null,unitPriceObligationType:null,useSizeType:'',groupProductSearchType:'',searchOrderType:'REG_DATE',productStatusTypes:[],channelServiceTypes:['STOREFARM','WINDOW'],page:0,size:10,sort:[]});
var row=(s.content||[]).find(function(r){return String(r.storefarmChannelProductNo)===C.shop});if(!row)return end('stop',{why:'이 스토어에 그 상품번호가 없음'});
var look=async function(){var p=(await ask('/api/products/'+row.id)).product,d=p.detailAttribute||{},on={};(d.productAttributes||[]).forEach(function(a){var v=a.attributeValue||(a.id&&a.id.attributeValueId)||a;(on[v.attributeSeq]=on[v.attributeSeq]||[]).push(String(v.attributeValueSeq))});
return {p:p,on:on,code:String((d.sellerCodeInfo||{}).sellerManagementCode||''),film:!!((p.videos||[]).length||p.videoRegisterYn)}},
P=await look();if(P.code!==C.no&&P.code.indexOf(C.no+'||')!==0)return end('stop',{why:'다른 상품임(판매자상품코드 '+P.code.slice(0,20)+')'});
var defs=C.want.length?await ask('/api/category-attribute/attribute-group?leafCategoryId='+P.p.category.id):[];
if(!Array.isArray(defs)||C.want.length&&!defs.some(function(x){return x&&x.attribute&&Array.isArray(x.attribute.attributeValues)}))return end('stop',{why:'속성표 모양이 바뀜'});
var plan=function(on){var o={put:[],skip:[],pick:[]};C.want.forEach(function(w){var a=(defs.find(function(x){return x&&x.attribute&&t(x.attribute.attributeName)===w[0]})||{}).attribute;if(!a)return o.skip.push([w[0],'목록에 없음']);
var v=(a.attributeValues||[]).find(function(x){return t(x.attributeValueText)===w[1]&&x.valid!==false}),one=(a.attributeValues||[])[0]||{},had=on[a.attributeSeq||one.attributeSeq||a.id]||[];
if(!v)o.skip.push([w[0],'목록에 없음']);else if(had.indexOf(String(v.attributeValueSeq))>=0)o.put.push(w[0]);else if(had.length)o.skip.push([w[0],'이미 다른 값']);else o.pick.push([w[0],w[1],String(v.attributeValueSeq)])});return o},
told=function(L,q){return (q.put.length?' --attrs "'+q.put.filter(function(n,i,a){return a.indexOf(n)===i}).join(',')+'"':'')+q.skip.concat(q.pick.map(function(w){return [w[0],'넣지 못함']})).filter(function(w){return q.put.indexOf(w[0])<0}).map(function(w){return ' --skip "'+w[0]+'='+w[1]+'"'}).join('')+(C.film&&L.film?' --shorts':'')},
q=plan(P.on),film=C.film&&!P.film&&W.__nyFilm!=='no',key='nySave:'+row.id,saved=function(){return Date.now()-(+localStorage.getItem(key)||0)<864e5};
if(!q.pick.length&&!film)return end('done',{told:told(P,q)});
if(saved())return end('stop',{why:'저장은 이미 한 번 눌렀는데 값이 덜 들어갔음',told:told(P,q)});
var path='/products/edit/'+row.id;
if(moved||location.pathname!==path){W.onbeforeunload=null;setTimeout(function(){location.href=location.origin+'/#'+path},300);return end('go')}
var D=null,see=function(e){return e.getClientRects().length>0},btn=function(re,box){return [].filter.call((box||D).querySelectorAll('button'),function(b){return re.test(t(b.innerText))&&see(b)&&!b.disabled})[0]};
for(var i=0;i<50&&!D;i++){var f=[].find.call(document.querySelectorAll('iframe'),function(x){return x.src.indexOf(path)>=0}),d=f&&f.contentDocument;if(d&&d.querySelector('ncp-product-attribute-table')||d&&d.querySelector('a.btn-add-img'))D=d;else await z(500)}
if(!D)return end('stop',{why:'수정 화면이 열리지 않음'});
var boxes=function(){return [document,D].reduce(function(a,d){return a.concat([].filter.call(d.querySelectorAll('.modal-dialog,[role=dialog],[class*=layer_popup],[class*=popup_wrap]'),see))},[])},
shut=async function(){for(var n=0;n<6;n++){var b=boxes().map(function(m){return [].find.call(m.querySelectorAll('button,a'),function(e){return see(e)&&/^(닫기|×|x|나중에( 하기)?|다음에( 하기)?)$/i.test(t(e.innerText)||t(e.getAttribute('aria-label')))})}).filter(Boolean)[0];if(!b)return;b.click();await z(500)}};
var rowOf=function(n,box){return [].find.call((box||D).querySelectorAll('ncp-product-attribute-table tr'),function(r){var h=r.querySelector('th');return h&&t(h.textContent)===n})},
put=function(w,box){var r=rowOf(w[0],box);if(!r)return false;var s=r.querySelector('select');if(s&&s.selectize){if(!s.selectize.options[w[2]])return false;s.selectize.setValue(w[2]);return s.selectize.getValue()===w[2]}
var l=[].find.call(r.querySelectorAll('label'),function(e){return t(e.textContent)===w[1]}),c=l&&l.querySelector('input[type=checkbox],input[type=radio]');if(!c||c.disabled)return false;if(!c.checked)c.click();return c.checked};
var did={},gone=function(){return q.pick.filter(function(w){return !rowOf(w[0])})},left0=function(){return q.pick.filter(function(w){return !did[w[0]]})},more=null;
for(i=0;i<24&&gone().length;i++){more=btn(/속성 더 입력하기/);if(more&&i>=6&&D.querySelector('ncp-product-attribute-table tr'))break;await z(500)}
if(W.__nyFilm!==1)await shut();
if(gone().length){more=btn(/속성 더 입력하기/);if(more){more.click();await z(1500);var m=boxes().find(function(b){return b.querySelector('ncp-product-attribute-table')});if(m){for(i=0;i<4&&left0().length;i++){left0().forEach(function(w){if(put(w,m))did[w[0]]=1});await z(300)}var ok=btn(/^저장$/,m);if(ok)ok.click();await z(800)}}}
for(i=0;i<6&&left0().some(function(w){return rowOf(w[0])});i++){left0().forEach(function(w){if(put(w))did[w[0]]=1});await z(400)}
var lost=left0().map(function(w){return w[0]});
if(lost.length===q.pick.length&&q.pick.length&&!film)return end('stop',{why:'속성 칸에 넣지 못함: '+lost.join(','),told:told(P,q)});
if(film&&W.__nyFilm!==1){if(!D.querySelector('input[type=file][accept*=video]')){var v=[].find.call(D.querySelectorAll('a.btn-add-img'),function(e){return /uploadVideo/.test(e.getAttribute('ng-click')||'')});if(!v)return end('stop',{why:'동영상 등록 단추가 없음'});v.click();await z(1500)}
return end('film',{file:'안쪽 틀(iframe)의 input[type=file][accept*=video]'})}
var left=boxes().map(function(m){return t(m.innerText).slice(0,160)}).filter(Boolean);if(left.length)return end('stop',{why:'열린 창이 남아 저장하지 않음: '+left[0]});
var go=btn(/^저장하기$/);if(!go)return end('stop',{why:'저장 단추가 없음'});
var again=await me();if(!again||!mine(again))return end('other',{now:again?slug(again.fullUrl):''});
localStorage.setItem(key,String(Date.now()));if(!saved())return end('stop',{why:'저장 표시를 남기지 못함'});
go.click();var L=P,Q=q;for(i=0;i<12;i++){await z(1500);L=await look();Q=plan(L.on);if(Q.pick.length<=lost.length&&(!film||L.film))break}
var says=boxes().map(function(m){return t(m.innerText).slice(0,160)}).filter(Boolean)[0]||'';
if(Q.pick.length>lost.length||film&&!L.film)return end('stop',{why:'저장을 눌렀지만 값이 다 들어가지 않음'+(says?': '+says:''),told:told(L,Q)});
return end('done',{told:told(L,Q)})
}catch(e){var why=String(e.message||e);return end(why==='login'||why==='cert'?why:'stop',{why:why})}})(%s)"""


def js(store: dict, clock, shop: str = "", no: str = "", rows=(), film: bool = False) -> str:
    """store = {slug, ids:[판매자 번호]}. shop 이 없으면 어느 스토어인지만 본다."""
    nonce = who.ticket(clock)["nonce"]
    want = {"nonce": nonce, "slug": (store.get("slug") or "").lower(), "ids": [] if store.get("slug") else [who.digest(nonce, i) for i in store.get("ids") or []],
            "shop": str(shop), "no": str(no), "want": [[" ".join(str(r["name"]).split()), " ".join(str(r["value"]).split())] for r in rows], "film": bool(film)}
    return JS.replace("%s", json.dumps(want, ensure_ascii=False))


def signin(slot_id: str, slot_pw: str) -> str:
    """답이 login·cert·other 일 때 할 일."""
    return "\n".join((
        "   login → %s 의 «이메일/판매자 아이디로 로그인» 칸에 금고 «%s»·«%s» 로 한 번. 로그인한 뒤 /home 으로 떨어져도 실패가 아니다 — 곧바로 %s 를 열고 같은 JS 로 확인한다." % (LOGIN, slot_id, slot_pw, HOME),
        "   other → 다른 스토어다(상품을 찾거나 저장하지 않는다). 로그인이 열린 채 다른 아이디로 들어가면 옛 스토어로 튕기므로 먼저 %s 로 끝낸 뒤 login 과 같이. 이것도 한 번만." % LOGOUT,
        "   cert·인증번호·보안문자 → 넘어가지 않는다."))
