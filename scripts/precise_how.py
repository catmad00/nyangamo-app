#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정밀에서 하나를 만드는 법 — precise_run.py kit·start 가 그때 찍는다. 스크립트가 바뀌면 만드는 법도 여기서 같이 바꾼다."""
from __future__ import annotations

import json
import os
import re
import shutil

import make_shorts as ms

ANY_COLOR = False      # 추가 상품을 재고 있는 색으로 발주할 수 있나 — 색 하나로 고정돼 발주되는 동안은 «랜덤»이라고 적지 않고 실제로 보내는 색을 적는다. 열면 «색상 랜덤 발송»이 붙는다
INTRO_FROM = (("base.jpg", "main.jpg"), ("photo-gift.jpg", "gift.jpg"))      # 대표이미지를 만들 때 둔 컷 → 배너에 쓸 이름

WRITE = {      # 글로 적는 것 — 규칙의 정본은 지침이고, 여기는 파일 모양과 자료에서 어디를 보는지만
    "naming": '{"name","tags","pool"} 한 건. 지침 §1~§3 대로 메인 상품만 보고 짓는다. 네이버 검색(msearch 한 화면)은 상품당 한 번, naver_shop_parse.py 로 pool 을 만든다. 막히면 §0 «검색이 막힘».',
    "attrs": '[{"market","name","value","from"}] — smartstore 와 coupang 을 같이. 위 글(옵션·상품정보)과 시트의 글자에 적힌 것만, from 은 본 곳(상품정보 · 상세 7번). 치수와 소재는 흐리면 raw 를 열어 한 글자씩 본다. 옵션마다 다른 값은 뺀다.',
    "extra": '메인 상품 시트의 조각 번호 네다섯 개 [3,7,{"pic":9,"crop":[0,0,1,0.8]}] — 상품만 보이는 사진으로. 글자·연락처·다른 상품은 crop([왼쪽,위,오른쪽,아래] 0~1)으로 빼고, 못 빼면 다른 번호. 크기와 정사각은 명령이 맞추고 작은 것은 뺀다(그래서 하나 더 적는다).',
}

CIRCLE = """만드는 법(사은품으로 붙이기) — 메인 상품은 기본 모드처럼 문구 없는 새 대표이미지, 그 위에 추가 상품 하나.
1. {path}/base.jpg — 메인 상품만. 대표이미지 규칙(지침 §4.3) 그대로: Flow 도구에 {input} 한 장 → 막혔을 때만 자체 AI 이미지 편집에 {input} 과 `nyangamo_set.py image-prompt --item-no {no} --type "<영어 일반 명칭>"` 이 만든 파일을 고치지 않고. 글자·로고·배지가 없고, 원본과 개수·모양·색이 같아야 한다. 둘 다 안 되면 상세에서 글자 없는 컷을 정사각으로 자른다.
2. 추가 상품 사진 — {option} **하나만** 나온 컷: 대표 사진 → 상세의 글자 없는 컷 → 배경의 글자만 `magic_brush.py --box` 로 지우기 차례로 고른다. 물건 위까지 글자가 덮었거나 여러 개가 겹친 컷은 쓰지 않는다. 긴 변 {least}px 넘게, 물건 둘레의 배경까지 넓게 자른다. 둘레를 흐리게 늘리거나 색을 덧대 만들지 않는다 — 원 안에 네모 자국이 남는다. 명령이 거절하면 더 넓은 컷이나 다른 사진으로.
3. python3 scripts/make_thumb_gift.py --base {path}/base.jpg --main-box x0,y0,x1,y1 --gift <그 컷> --gift-box x0,y0,x1,y1 --out {path}/photo.jpg
   네모(px)는 물건 끝에 딱 맞게 — 원 안에 통째로 들어가게 명령이 앉힌다.
4. photo.jpg 와 확대본 photo-look.jpg 를 열어 본다: 메인 상품도 추가 상품도 한 개로 보이나 · 글자가 없나 · 물건이 원이나 화면 끝에 잘리지 않았나 · 가장자리에 옆 물건·얼룩·흰 줄·사진의 네모 자국이 없나. 하나라도 아니면 올리지 말고 컷이나 네모를 바꿔 다시(두 번까지 — 그래도 아니면 --failed)."""

TOGETHER = """만드는 법(함께 찍기) — 메인 상품·추가 상품 사진 둘 다 넣고 그릴 수 있는 그림 도구로. 없으면 --failed "그림 도구가 아직 없어요".
- 메인 상품을 앞에 더 크게, 추가 상품은 옆이나 뒤에 끝까지 보이게. 실제로 보내는 개수만(원본에 색·크기가 여럿이어도), 글자·로고·배지 없이.
- 크기 비율은 상세의 실제 치수로. 치수를 모르면 --failed "크기를 몰라 못 그렸어요".
- 메인 상품만 나온 그림이나 원본 사진을 {path}/base.jpg 로, 추가 상품 컷을 {path}/photo-gift.jpg 로 같이 둔다(배너에 쓴다)."""

SHORTS = """만드는 법 — 색·글꼴·목소리는 look.json 에 있다(고치지 않는다).
1. {cuts}
2. 연출 컷 {path}/pics/hook1.jpg(정사각): 이 상품이 없어 곤란한 순간을, 넘기려다 멈추게 하는 한 장면으로 — «저러면 어떡해?»(터지기 직전의 난처함) · «왜 저러지?»(까닭이 궁금한 모습) · 크게 드러난 표정 가운데 하나. 상품과 어울리면 매력적인 모델도 좋다. 사람은 늘 **한국인 성인**(그리는 말에 Korean 을 적는다), 장소도 한국의 집·거리. 팔짱 끼고 서 있는 밋밋한 자세는 다시. 실제 인물을 닮게 하거나 노출로 끌지 않고, 상품이 못 하는 효과를 보여 주지 않는다. 이미 쓰는 그림 도구(Flow → 막히면 자체 AI)로, 따로 돈이 드는 것은 쓰지 않는다. 상품·글자·상표는 그리지 않는다 — 상품은 늘 상세의 실제 사진. 어색하거나 상품처럼 보이는 것이 나오면 버리고 한 번만 다시. 못 그리면 plan 의 "hook_missed" 에 까닭.
3. {path}/plan.json — 모양은 make_shorts.py 맨 위 설명. 줄마다 shots 1~2개, 서로 다른 컷 {shots}개·그림 {pics}가지 넘게. 글자·연락처·다른 상품은 crop 으로 빼고, 못 빼면 쓰지 않는다. 인증서·안내 글 그림도 쓰지 않는다.
4. 대본 7줄, 줄마다 15~23자: ① 불편한 순간에 공감(연출 컷, {first}초까지) → ② 그걸 해결하는 이 상품(쓰는 모습 컷) → ③ 쓰는 사람 → ④⑤ 장점 → ⑥ 쓰임 → ⑦ «구성·혜택 바로 확인해 보세요»(쇼핑몰·클립 어디에 올려도 맞는 말로 — «쇼핑태그» 같은 말은 쓰지 않는다). 상세에 적힌 것만, 적힌 만큼만(○ 생활방수 ✗ 물도 막아요). 과장·사은품 이야기는 넣지 않는다. 목소리를 만들기 전에 맞춤법을 한 번 더 본다.
5. python3 scripts/make_shorts.py lines --dir {path} → 줄마다 만들 파일 이름과 읽을 글, 이 영상의 목소리 이름이 나온다. 그 목소리 하나로 **그 글 그대로** 그 이름에(빠르기는 손대지 않는다). 글을 고치면 이름도 바뀐다 — 옛 목소리의 이름만 바꿔 쓰지 않는다(자막과 다른 말을 한다). 못 만들면 --failed "목소리를 만들지 못했어요".
6. python3 scripts/make_shorts.py make --dir {path} → 컷마다 한 장씩 모은 shots.jpg 를 열어 본다: 상품이 무엇인지 바로 보이나(자전거만·검은 천만 보이는 컷은 바꾼다) · 가장자리에 흰 띠나 기운 사진 끝이 없나 · 컷마다 자막이 말하는 부분이 그림에 실제로 보이나(«어깨끈»이라면서 바닥이 보이면 그 컷을 바꾼다) · 오타가 없나. 표지 cover.jpg 도 연다: 한국인 성인인가 · 첫 줄과 표정이 맞나. 다 맞으면 put. 고치면 다시 make(두 번까지) — 그 장면만 새로 만든다. 자막과 목소리의 어긋남은 명령이 잰다."""

INTRO = """만드는 법 — 상세 맨 위에 붙일 배너 한 장(본품 + 사은품). 공급사 상세가 바로 아래 있으니 다른 글이나 사진은 더하지 않는다. 폴더에 앞서 만든 컷: {have}. 없는 것만 글자 없는 사진으로 잘라 둔다.
1. {path}/intro.json — 모양은 make_set_intro.py 맨 위 설명. title 은 상품을 사야 할 까닭 1~2줄, 상세에 적힌 것만(후기·순위·없는 수치는 쓰지 않는다).{note}
2. python3 scripts/make_set_intro.py --dir {path} → intro.jpg 를 열어 글자가 잘리지 않았는지 · 상세에 없는 말이 없는지 · 사진 가장자리에 띠가 없고 물건이 잘리지 않았는지 본 뒤 put(다시는 두 번까지)."""

ATTR_JS = """(async function(ID,CODE,WANT){
var H={Accept:'application/json','Content-Type':'application/json'},ask=async function(u,b){var r=await fetch(u,{method:b?'POST':'GET',credentials:'include',headers:H,body:b?JSON.stringify(b):undefined});
if(r.status===401||r.status===403)throw Error('LOGIN');if(!r.ok)throw Error('HTTP '+r.status);return r.json()};
try{if(location.hostname!=='sell.smartstore.naver.com')throw Error('PAGE');
var s=await ask('/api/products/list/search',{searchKeywordType:'CHANNEL_PRODUCT_NO',searchKeyword:ID,productName:'',modelName:'',manufacturerName:'',brandName:'',searchDynamicPricingType:'ALL',searchPeriodType:'PROD_REG_DAY',deliveryAttributeType:'',productKindType:'',etcCondition:'',subscriptionType:'',logisticsCompanyNo:'',deliveryCompanyId:'',useDeliveryCompany:true,evaluateSkuStatusType:'',dynamicPricingAvailabilityType:null,unitPriceObligationType:null,useSizeType:'',groupProductSearchType:'',searchOrderType:'REG_DATE',productStatusTypes:[],channelServiceTypes:['STOREFARM','WINDOW'],page:0,size:10,sort:[]});
var row=(s.content||[]).find(function(r){return String(r.storefarmChannelProductNo)===ID});if(!row)throw Error('NOT_FOUND');
var p=(await ask('/api/products/'+row.id)).product,d=p.detailAttribute||{},code=String((d.sellerCodeInfo||{}).sellerManagementCode||''),on={};
(d.productAttributes||[]).forEach(function(a){var v=a.attributeValue||(a.id&&a.id.attributeValueId)||a;(on[v.attributeSeq]=on[v.attributeSeq]||[]).push(String(v.attributeValueSeq))});
var defs=WANT.length?await ask('/api/category-attribute/attribute-group?leafCategoryId='+p.category.id):[],t=function(v){return String(v==null?'':v).trim()},put=[],skip=[],pick=[];
if(WANT.length&&!(Array.isArray(defs)&&defs.some(function(x){return x&&x.attribute&&t(x.attribute.attributeName)&&Array.isArray(x.attribute.attributeValues)})))throw Error('SHAPE');
WANT.forEach(function(w){var a=(defs.find(function(x){return x&&x.attribute&&t(x.attribute.attributeName)===w[0]})||{}).attribute;if(!a)return skip.push([w[0],'목록에 없음']);
var v=(a.attributeValues||[]).find(function(x){return t(x.attributeValueText)===w[1]&&x.valid!==false}),one=(a.attributeValues||[])[0]||{},had=on[a.attributeSeq||one.attributeSeq||(a.id&&a.id.attributeSeq)||a.id]||[];
if(!v)skip.push([w[0],'목록에 없음']);else if(had.indexOf(String(v.attributeValueSeq))>=0)put.push(w[0]);else if(had.length)skip.push([w[0],'이미 다른 값']);else pick.push(w)});
return {ok:true,mine:code===CODE||code.indexOf(CODE+'||')===0,code:code,name:p.name,edit:'https://sell.smartstore.naver.com/#/products/edit/'+row.id,pick:pick,told:(put.length?'--attrs "'+put.join(',')+'"':'')+skip.concat(pick.map(function(w){return [w[0],'넣지 못함']})).map(function(w){return ' --skip "'+w[0]+'='+w[1]+'"'}).join('')}
}catch(e){return {ok:false,why:String(e.message||e)}}})(%s)"""


def attr_js(shop, no, rows) -> str:
    """스마트스토어센터에서 상품 하나를 읽는 JS(읽기만) — 고를 수 있는 값과 이미 고른 값을 한 번에 견주어, 넣을 것(pick)과 적을 것(told)을 준다."""
    return ATTR_JS % ",".join(json.dumps(v, ensure_ascii=False) for v in (str(shop), str(no), [[r["name"], r["value"]] for r in rows]))


def big(url):
    """도매매 사진 주소를 큰 원본(760px)으로 — 목록용 330px 을 키우면 흐리다."""
    return re.sub(r"_img_\d+", "_img_760", url or "")


def prepare(part, path, job, folder, goods=None) -> dict:
    """만들기 전에 스크립트가 할 수 있는 것 — 그리기에 넣을 메인 사진, 쇼츠에 쓸 장면감, 배너에 쓸 앞서 만든 컷. 못 하면 비워 두고 글이 알린다. goods = 읽어 둔 메인 상품 상세(goods_page)."""
    out = {"input": "메인 상품 큰 원본 사진", "have": "없음", "cuts": "python3 scripts/make_shorts.py cuts --dir %s <메인 상품 상세 그림 주소…> → 번호 시트를 한 번 본다." % path}
    if part == "shorts" and (goods or {}).get("count"):
        os.makedirs(os.path.join(path, "pics"), exist_ok=True)
        for n in range(1, goods["count"] + 1):
            shutil.copyfile(os.path.join(goods["dir"], "pics", "%d.jpg" % n), os.path.join(path, "pics", "%d.jpg" % n))
        out["cuts"] = "장면감은 %s 에 있다 — 번호는 위의 메인 상품 시트와 같다. 다시 자르지 않는다." % os.path.join(path, "pics")
    if part == "photo" and job["photo"].get("style") == "circle" and job.get("thumb"):
        from detail_top import fetch
        from make_thumb_gift import ThumbError, roomy
        raw, to = os.path.join(path, "source.jpg"), os.path.join(path, "%s.jpg" % job["item_no"])
        for url in dict.fromkeys((big(job["thumb"]), job["thumb"])):
            try:
                with open(raw, "wb") as fh:
                    fh.write(fetch(url))
                out["input"] = roomy(raw, to)
                break
            except (OSError, ThumbError, ImportError, ValueError):
                continue
    if part == "intro":
        got = []
        for name, to in INTRO_FROM:
            at = os.path.join(folder(job, "photo"), name)
            if os.path.isfile(at):
                shutil.copyfile(at, os.path.join(path, to))
                got.append(to)
        out["have"] = " · ".join(got) or "없음"
    return out


def how(part, path, job, made) -> str:
    """만드는 법 글 — cands 는 지침에 그대로 있어 ''."""
    if part in WRITE:
        return "만드는 법 — " + WRITE[part] + (" 번호는 이 폴더의 extra.json 에." if part == "extra" else "")
    text = {"photo": TOGETHER if job["photo"].get("style") == "together" else CIRCLE, "shorts": SHORTS, "intro": INTRO}.get(part)
    if not text:
        return ""
    from make_thumb_gift import GIFT_LEAST
    gift = job.get("gift") or {}
    many = (gift.get("opt_count") or 0) >= 2 or gift.get("opt_code") not in (None, "", "00")      # 앞서 만든 것엔 옵션 수가 없다
    sent = " ".join((gift.get("opt_name") or "").split())
    note = "" if not many else "색상 랜덤 발송" if ANY_COLOR else (sent + " 발송")[:20] if sent else ""
    return text.format(path=path, no=job["item_no"], option="보내는 옵션(%s)" % sent if many and sent and not ANY_COLOR else "보내는 옵션(아무 색이나)" if many else "이 상품",
                       note=' gift 에 "note": "%s" 를 그대로 넣는다 — 실제로 보내는 것과 배너가 같게.' % note if note else "", least=GIFT_LEAST, shots=ms.SHOTS, pics=ms.PICS, first=ms.FIRST, **made)
