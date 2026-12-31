#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정밀에서 하나를 만드는 법 — precise_run.py kit·start 가 그때 찍는다. 스크립트가 바뀌면 만드는 법도 여기서 같이 바꾼다.
🔴 여기 적은 글만 보고 끝까지 할 수 있어야 한다 — «지침을 보라»·«코드의 설명을 보라»고 쓰면 그것을 찾느라 시간이 다 간다(0.1.21 에서 391번 가운데 90번)."""
from __future__ import annotations

import os
import re
import shutil

import make_shorts as ms

ANY_COLOR = False      # 추가 상품을 재고 있는 색으로 발주할 수 있나 — 색 하나로 고정돼 발주되는 동안은 «랜덤»이라고 적지 않고 실제로 보내는 색을 적는다. 열면 «색상 랜덤 발송»이 붙는다
INTRO_FROM = (("base.jpg", "main.jpg"), ("photo-gift.jpg", "gift.jpg"))      # 대표이미지를 만들 때 둔 컷 → 배너에 쓸 이름
COLORS = "teal(생활·정리) navy(공구·전자·사무) coral(식품·캠핑·활동) mustard(유아·반려·문구) forest(원예·건강) plum(뷰티·인테리어) rose(패션·선물) charcoal(차량·고급)"

SEARCH = """네이버 검색 — 상품마다 한 번. https://msearch.shopping.naver.com/search/all?query=<검색어> 를 피클 브라우저로 열고(검색어 = 이 상품의 가장 좁은 이름. 추가 상품은 섞지 않는다) 이 JS 를 실행한다. 답을 상품번호와 함께 한 줄씩:
{me} search --file - <<'END'
{no} <답>
END
{js}
   BLOCKED 나 로그인·보안 확인이면 더 열지 않는다 — write 의 그 상품에 "pool":{{"supplier":{{"title":"원본 상품명","keywords":["공급사 키워드"]}}}} 를 넣고, 태그는 그 안의 말로 1~10개."""

WRITE = """글 — 아래 모양으로 상품을 모두 넣어 한 번에 올린다(태그 풀을 받고 draw 가 끝난 다음). 틀린 곳은 명령이 한꺼번에 알려 준다 — 그 상품의 틀린 것만 고쳐 다시:
{me} write --file - --next <<'END'
{{"{no}":{{{shape}}}}}
END
{rules}"""
SHAPES = {
    "naming": '"name":{"anchor_narrow":"","anchor_broad":"","best_category_query":"","final_product_name":""},"tags":["10개"]',
    "attrs": '"attrs":[{"market":"smartstore","name":"재질","value":"스텐","from":"상품정보"},{"market":"coupang","name":"소재","value":"스텐","from":"상세 7번"}]',
    "extra": '"extra":[3,7,{"pic":9,"crop":[0,0,1,0.8]}]',
    "intro": '"intro":{"color":"navy","title":["첫 줄","둘째 줄"],"main":"상품 이름","gift":"추가 상품 이름","line":"같이 쓰면 좋은 까닭"}'}
RULES = {
    "naming": "   name·tags = 메인 상품만 보고 짓는다. {namer} anchor_narrow 와 anchor_broad 는 다르게, final_product_name 은 10~14어절이면서 60바이트 안(한글 한 글자 2, 띄어쓰기 1 — 12어절이면 한글 24자까지). tags 는 꼭 적는다: 태그 풀에 있는 말 그대로 정확히 10개, 서로 다르게, 상품명의 어절과 똑같은 말은 빼고. 적기 전에 이 셋을 스스로 세어 본다 — 어기면 앱에 올라가지 않는다.",
    "attrs": "   attrs = 시트를 보는 그 한 번에 값과 본 곳(from)을 같이 적는다 — 전송한 뒤에는 이 값만 넣고 그림을 다시 열지 않는다. smartstore 는 search·form 이 찍은 칸의 이름과 값을 글자까지 똑같이, 칸이 없는 카테고리면 적지 않는다(양식을 못 받았으면 상세에 적힌 이름과 값 그대로). coupang 은 kit 이 상품마다 찍은 «쿠팡 필수 칸»을 그 이름 그대로 빠짐없이(그 줄이 없는 상품은 필수 칸이 없는 것이다)(수량 = 보내는 낱개 모두, 5개입 한 봉이면 5개 · 단위가 있으면 붙여서), 그다음 «쿠팡 속성 칸»에 있는 이름과 값만(괄호·대괄호는 설명이라 옮기지 않는다. 그 칸들을 못 받은 상품은 상세에 적힌 이름과 값 그대로). 적힌 글이나 사진에서 분명히 보이는 것만 — 흐리면 그 번호의 raw 를 열어 한 글자씩, 모르면 뺀다. 옵션마다 다른 값은 뺀다. 적을 것이 없으면 [].",
    "extra": "   extra = 메인 상품 시트의 조각 번호 네다섯 개, 상품만 보이는 사진. 상품이 통째로 화면의 절반 넘게 차는 컷만: 색상표의 작은 칸, 인쇄 영역·빗금·치수 그림, 상품이 잘린 컷은 쓰지 않는다(좋은 컷이 셋뿐이면 셋만). 글자·연락처·다른 상품은 crop [왼쪽,위,오른쪽,아래](숫자 넷, 0~1)으로 빼고, 못 빼면 다른 번호. 크기와 정사각은 명령이 맞춘다.",
    "intro": "   intro = 상세 맨 위 배너의 글. color 는 " + COLORS + ". title 은 사야 할 까닭 1~2줄(줄마다 20자까지), main 30자·gift 24자·line 40자까지. 상세에 적힌 것만 — 후기·순위·없는 수치는 쓰지 않는다."}

DRAW = """그리기 — 시트를 본 그 응답에서 부른다(도는 동안 글을 짓는다). 상품을 모두 넣어 한 번에:
{me} draw --file - <<'END'
{{"{no}":{{"type":"long wooden shoe horn","size":"55 cm long","gift":4{hook}}}}}
END
   type = 메인 상품의 영어 일반 명칭 3~8낱말(상표 없이, 부품이면 무엇에 쓰는지까지) · size = 상품명에 크기가 있을 때만 영어로.
   gift = 추가 상품 시트의 조각 번호. 실제로 보내는 것 **하나만** 나온 깨끗한 컷(긴 변 {least}px 넘게, 물건 둘레의 배경이 남는 것), 대표 사진을 쓰려면 0.
   gift_type = 그런 깨끗한 컷이 **없을 때만**: gift 에 물건이 가장 잘 보이는 컷(글자·손·다른 물건이 섞여도 된다)을 적고, 여기에 보내는 것 하나의 영어 이름 3~8낱말(개수·색·재질까지, 예: "single black metal binder clip")을 적는다. 명령이 그 사진을 보고 내장 프롬프트로 그린다. 깨끗한 컷이 없다고 실패로 적지 않는다.{hook_rule}"""

HOOK = """   hook = 쇼츠 첫 장면을 그릴 말(영어): 이 상품이 없어 벌어진 **불편한 상황**이 주인공이다 — 보자마자 «저러면 어떡해?»가 나오게, 쏟아지고 엉키고 어질러진 물건과 자리를 가까이서(예: "loose push pins and torn memos scattered over a cluttered desk, one hand reaching in"). 사람이 필요하면 Korean adult 의 손·팔·뒷모습만. 장소는 한국의 집·사무실·거리. 물건만 가지런한 밋밋한 장면 ✗, 노출 ✗, 상품·글자·상표 ✗(상품은 늘 상세의 실제 사진)."""

PHOTO = """대표이미지 — draw 가 찍은 box.jpg 를 보고 네모를 적는다([왼쪽,위,오른쪽,아래] 0~1, 물건 끝에 딱 맞게):
   {me} photo --file '{{"{no}":{{"main":[0.2,0.1,0.8,0.9],"gift":[0.1,0.1,0.9,0.9]}}}}'
   나온 photo.jpg 들을 한 응답에서 함께 크게 열어 상품마다 box.jpg 에서 본 원본과 견준다(base.jpg·gift-src.jpg·photo-gift.jpg 는 다시 열지 않는다): 개수(count) → 모양·색·부품(shape) → 크기 비율(size) → 추가 상품 하나만 통째로, 글자·얼룩·잘림·네모 자국 없이(gift). gift 를 그렸으면 box.jpg 넷째 칸의 실제 사진과 모양·색·개수·구성이 같을 때만 ok. 못 믿겠으면 no.
   본 결과는 photo 가 찍는 put --eyes 한 번으로 모두 적는다. gift 만 틀리면 네모나 컷("piece":다른 번호)을 바꾸고, 깨끗한 컷이 없으면 추가 상품만 그린다: {me} draw --file '{{"{no}":{{"only":"gift","gift":2,"gift_type":"single black metal binder clip"}}}}'(실제와 다르게 그려졌으면 참고할 번호나 말을 고쳐 다시). 추가 상품 사진이 한 장도 없을 때만 --failed."""

TOGETHER = """대표이미지(함께 찍기) — 상품 {no} 는 photo 명령을 쓰지 않는다: 메인 상품 사진 {path}/base.jpg 와 추가 상품 사진 {path}/photo-gift.jpg 를 **둘 다** 넣고 그릴 수 있는 그림 도구로 {path}/photo.jpg 한 장을 만든다(정사각 1:1 — 길쭉하면 판매 페이지에서 위아래가 빈다. put 이 받지 않는다). 그런 도구가 없으면 --failed "그림 도구가 아직 없어요".
   메인 상품을 앞에 더 크게, 추가 상품은 옆이나 뒤에 끝까지 보이게. 실제로 보내는 개수만(원본에 색·크기가 여럿이어도), 글자·로고·배지 없이. 크기 비율은 상세의 실제 치수로, 모르면 --failed "크기를 몰라 못 그렸어요".
   그린 뒤 원본 두 장과 견주어 개수·모양·크기를 보고 본 대로: {me} put --item-no {no} --part photo --count ok|no --shape ok|no --size ok|no --next. 두 사진은 배너에도 쓰니 그 자리에 둔다."""

FILM = """"shorts":{{"title":"위 배너 제목","sub":"보조 한 줄","name":"영상 제목 20자까지","scenes":[{{"line":"대본 겸 자막","shots":[{{"pic":"hook1"}}]}},{{"line":"…","shots":[{{"pic":3,"crop":[0.1,0,0.8],"move":"in"}},{{"pic":5,"move":"left"}}]}}, … 모두 {scenes}줄]}}"""
FILM_RULES = """   shorts = 쇼츠(목소리와 영상은 명령이 만든다). pic = 이 상품 시트의 번호(1번 줄은 "hook1") · crop = [왼쪽,위,한 변](숫자 셋, 0~1, 한 변 {side} 이상, 그림 안) 없으면 전체 · move = in·out·left·right. 가장자리 띠는 명령이 이미 잘랐다. 줄마다 shots 1~2개, 서로 다른 컷 {shots}개·그림 {pics}가지 넘게(hook1 도 한 가지) — 쓸 사진이 그보다 적으면 shorts 를 적지 않고 처음부터 뺀다: {me} put --item-no 번호 --part shorts --failed "사진이 적어 쇼츠를 만들지 않았어요". 글자·연락처·다른 상품은 crop 으로 빼고 못 빼면 쓰지 않는다. 인증서·안내 글 그림도 쓰지 않는다. **얼굴은 모든 장면에서 쓰지 않는다** — 상황·상품·손·뒷모습으로 보여 주고, 상세 사진에 얼굴이 있으면 crop 으로 빼거나 다른 번호로(얼굴이 없으면 뜻이 안 통하는 상품만 예외). 대본의 줄마다 그 줄이 말하는 것이 그 줄에 고른 사진에 실제로 보여야 한다 — 상품을 하나씩, 사진 번호를 먼저 고르고 거기 보이는 것으로 줄을 쓴다(보이지 않으면 그 말을 뺀다). 연출 컷을 못 그렸으면 "hook_missed":"까닭".
   대본 {scenes}줄, 줄마다 15~23자({low}~{high}자까지, 모두 {total}자 안 — 띄어쓰기도 센다. 넘으면 만들지 않으니 적기 전에 줄마다 센다): ① 불편한 순간에 공감({first}초까지) → ② 그걸 해결하는 이 상품(쓰는 모습 컷) → ③ 쓰는 사람 → ④⑤ 장점 → ⑥ 쓰임 → ⑦ «구성·혜택 바로 확인해 보세요»(«쇼핑태그» 같은 말 ✗). 상세에 적힌 것만, 적힌 만큼만(○ 생활방수 ✗ 물도 막아요). 과장·사은품 이야기 ✗. 맞춤법을 한 번 더 본다.
   자른 모양은 명령이 shots.jpg 한 장에 모아 준다 — crop 을 확인하려고 조각을 따로 저장하거나 한 장씩 열지 않는다. 자리가 애매하면 crop 없이 전체를 쓰거나 다른 번호를 고른다.
   나온 shots.jpg 와 cover.jpg 를 한 번씩만 연다: 상품이 무엇인지 바로 보이나 · 가장자리에 흰 띠나 기운 사진 끝이 없나 · 자막이 말하는 부분이 그림에 실제로 보이나 · 오타가 없나 · 어느 장면에도 얼굴이 없나 · 첫 장면이 첫 줄의 불편한 상황으로 바로 읽히고 손가락·물건이 어색하지 않나(아니면 hook 을 고쳐 draw 를 다시) · 그 상품의 사진이 맞나. 고치면 그 상품만 다시(두 번까지 — 바뀐 장면만 새로 만든다): {me} shorts --file - 에 {{"번호":{{고친 shorts}}}}."""
SHORTS = """쇼츠 — draw 가 연출 컷을 그린 다음. 상품을 모두 넣어 한 번에:
{me} shorts --file - <<'END'
{{"{no}":{{"title":"…","sub":"…","name":"…","scenes":[…]}}}}
END
   모양은 {shape}
{rules}"""

INTRO = """배너 — 상세 맨 위에 붙일 한 장(본품 + 사은품). 글을 적어 준다:
   {me} intro --file '{{"{no}":{{"color":"navy","title":["첫 줄","둘째 줄"],"main":"상품 이름","gift":"추가 상품 이름","line":"같이 쓰면 좋은 까닭"}}}}'
""" + RULES["intro"]
LOOK_INTRO = "intro.jpg 를 상품마다 열어 글자가 잘리지 않았나 · 상세에 없는 말이 없나 · 사진 가장자리에 띠가 없고 물건이 잘리지 않았나 · 그 상품의 사진이 맞나 본다."


def big(url):
    """도매매 사진 주소를 큰 원본(760px)으로 — 목록용 330px 을 키우면 흐리다."""
    return re.sub(r"_img_\d+", "_img_760", url or "")


def picture(url, to) -> bool:
    """도매매 사진을 큰 것부터 받아 둔다."""
    from detail_top import fetch
    for one in dict.fromkeys((big(url), url)) if url else ():
        try:
            with open(to, "wb") as fh:
                fh.write(fetch(one))
            return True
        except (OSError, ValueError):
            continue
    return False


def prepare(part, path, job, folder, goods=None) -> str:
    """만들기 전에 스크립트가 할 수 있는 것 — 그리기에 넣을 메인 사진(<번호>.jpg), 쇼츠에 쓸 장면감, 배너에 쓸 앞서 만든 컷. 못 한 것은 할 일로 돌려준다. goods = 읽어 둔 메인 상품 상세(goods_page)."""
    if part == "shorts":
        if not (goods or {}).get("count"):
            return "쇼츠 장면감이 없습니다: python3 scripts/make_shorts.py cuts --dir %s <메인 상품 상세 그림 주소…> → 나온 번호 시트를 한 번 본다" % path
        os.makedirs(os.path.join(path, "pics"), exist_ok=True)
        for n in range(1, goods["count"] + 1):
            shutil.copyfile(os.path.join(goods["dir"], "pics", "%d.jpg" % n), os.path.join(path, "pics", "%d.jpg" % n))
    if part == "photo" and job["photo"].get("style") == "together":
        lack = [n for n, url in (("base.jpg", job.get("thumb")), ("photo-gift.jpg", (job.get("gift") or {}).get("thumb"))) if not picture(url, os.path.join(path, n))]
        return "원본 사진을 받지 못했습니다: 도매매 상품 화면의 대표 사진을 %s 에 %s 로 둔다" % (path, " · ".join(lack)) if lack else ""
    if part == "photo" and job["photo"].get("style") == "circle":
        from make_thumb_gift import ThumbError, roomy
        raw = os.path.join(path, "source.jpg")
        try:
            if picture(job.get("thumb"), raw):
                roomy(raw, os.path.join(path, "%s.jpg" % job["item_no"]))
                return ""
        except (OSError, ThumbError, ImportError, ValueError):
            pass
        return "메인 상품의 원본 사진을 받지 못했습니다: 도매매 상품 화면의 대표 사진을 %s 로 둔다" % os.path.join(path, "%s.jpg" % job["item_no"])
    if part == "intro":
        for name, to in INTRO_FROM:
            at = os.path.join(folder(job, "photo"), name)
            if os.path.isfile(at):
                shutil.copyfile(at, os.path.join(path, to))
    return ""


def option(job) -> tuple:
    """추가 상품에서 실제로 보내는 것 → (고를 컷의 설명, 배너에 적을 한 줄)."""
    gift = job.get("gift") or {}
    many = (gift.get("opt_count") or 0) >= 2 or gift.get("opt_code") not in (None, "", "00")      # 앞서 만든 것엔 옵션 수가 없다
    sent = " ".join((gift.get("opt_name") or "").split())
    if not many:
        return "", ""
    return "추가 상품은 " + ("%s 을(를) 보낸다 — 그것이 나온 컷으로" % sent if sent and not ANY_COLOR else "아무 색이나"), "색상 랜덤 발송" if ANY_COLOR else (sent + " 발송")[:20] if sent else ""


def steps(parts, no, me, js, namer, both=(), circle=True) -> str:
    """parts 를 만드는 순서 — 상품이 몇이든 글은 한 벌. both = 함께 찍기인 상품들의 (번호, 폴더) · circle = 붙이는 상품도 있나."""
    from make_thumb_gift import GIFT_LEAST
    say = lambda text, **kw: text.format(me=me, no=no, **kw)
    write = [p for p in ("naming", "attrs", "extra") if p in parts] + (["intro"] if "photo" in parts else [])
    nums = dict(scenes=ms.SCENES, shots=ms.SHOTS, pics=ms.PICS, first=ms.FIRST, low=ms.LINE[0], high=ms.LINE[1], total=ms.TOTAL, side=ms.CROP_LEAST)
    film = (FILM.format(**nums), say(FILM_RULES, **nums)) if "shorts" in parts else ()
    out = []
    if "naming" in parts:                           # 카테고리를 알아야 속성 칸을 알고, 칸을 알아야 시트를 한 번만 본다
        out.append(say(SEARCH, js=js))
    if "photo" in parts or "shorts" in parts:
        out.append(say(DRAW, least=GIFT_LEAST, hook=',"hook":"…"' if film else "", hook_rule="\n" + HOOK if film else ""))
    if set(write) - {"intro"}:
        out.append(say(WRITE, shape=",".join([SHAPES[p] for p in write] + ([film[0]] if film else [])), rules="\n".join([RULES[p].replace("{namer}", namer) for p in write] + ([film[1]] if film else []))))
    if "photo" in parts:
        out += ([say(PHOTO)] if circle else []) + [TOGETHER.format(me=me, no=n, path=path) for n, path in both]
    if film and not set(write) - {"intro"}:         # 쇼츠만 다시 만들 때
        out.append(say(SHORTS, shape=film[0], rules=film[1]))
    if "intro" in parts:
        out.append(say(INTRO))
    return "\n".join("%d. %s" % (n, text) for n, text in enumerate(out, 1))
