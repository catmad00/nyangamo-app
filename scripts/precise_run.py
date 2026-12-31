#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정밀모드 진행 — 앱에 적힌 상태를 보고 «다음 할 일 하나»를 말하고, 만든 것을 올리고, 저장·전송을 두 번 하지 않게 지킨다.
만드는 법은 guides/playbooks/precise.md, 전송 창에서 고르는 법은 guides/playbooks/speedgo-send.md.

    brief [--begin | --leg make|send]      새 실행에 그대로 넘길 글 — 첫 명령·읽을 스킬·지금 상태·지킬 것. 한 세트는 실행 둘(1 만들기와 저장 · 2 전송과 속성)로 나눠 돈다. --begin = 예약·[지금 시작]
    auto                    예약 시각 — 짝 고르기부터 전송까지 확인 없이. 이것으로 시작하고 그다음은 todo
    🔴 명령 끝에 --next 를 붙이면 끝낸 뒤 눈으로 볼 것이 없는 다음 일(이름·속성 올리기, 저장, 템플릿 준비, 보내기 예약 …)을 이어서 하고, 볼 것이 나오면 멈춘다. 찍히는 명령을 그대로 쓴다
    kit --item-no A,B,C     상품 두셋을 만들 자료와 만드는 법을 한 번에. 그다음 다섯 명령은 상품번호를 열쇠로 한 JSON 을 받는다(--file 은 글 그대로 · «-» 면 표준입력 · 파일 경로)
    search --file F         네이버 검색 답(줄마다 «번호 답») → 금칙어를 뺀 태그 풀과 카테고리
    form --file F           스마트스토어 속성 양식 JS 의 답(주소마다 한 줄) → 앱에 두 달 둔다. search 가 필요할 때만 시킨다
    options --item-no N --set "칸=값" --from "본 곳" | --none      쿠팡 필수 옵션 값을 더해 채운다 | 자료에 없어 이 상품만 쿠팡을 뺀다. 채우기 자체는 send 가 보내기 전에 스스로 한다
    write --file F          이름·태그·속성·추가 이미지 번호·배너 글을 상품별 폴더에 나눠 올린다
    draw --file F | --got D | --own "까닭"      바탕 그림과 연출 컷을 그린다(Flow 면 올릴 사진을 만든다) | Flow 가 내려받은 폴더에서 거둔다 | Flow 가 막혀 자체 AI 로
    photo --file F          바탕 그림에 추가 상품 컷을 붙여 대표이미지를 만든다
    shorts --file F         대본으로 목소리와 영상까지 만든다
    intro [--file F]        배너를 만든다(글은 write 때 적어 둔 것)
    store [--state S]       스마트스토어센터가 이 사업자의 것인지 보는 JS(시작할 때 한 번)
    signin --market M --state login|other      판매자센터에 다시 로그인하는 법 — 한 번만. 금고에 이 사업자의 값이 없으면 멈춘다(회원이 고쳤다고 한 뒤에만 --again)
    spent                   마지막 시작 뒤의 명령 수·시간과 눈 검수 기록
    hold --item-no N --why "까닭"   아직 안 보낸 상품을 보내지 않고 회원에게 남긴다(이름·저장이 두 번 막혔거나 하나만 먼저 보낼 때)
                            auto --sets 1 = 이번에는 1세트만(하루 세트 수를 넘기지는 못한다)
                            --until sent 를 brief·auto·todo 에 붙이면 하루 동안 속성을 넣지 않고 전송까지만 한다(--until all 이 푼다)
                            --without gmkt,iac 를 brief·auto·todo 에 붙이면 하루 동안 모든 보내기에서 그 마켓을 뺀다
    todo [--leg make|send]  다음 할 일 하나(--leg = 새 실행의 첫 명령 — 그 몫이 끝나면 다음 실행을 여는 한 줄을 찍고 멈춘다). 끊겼다 다시 시작해도 이 명령부터 — 이미 한 일은 다시 시키지 않는다
    start --item-no N --part P        P(cands·naming·photo·attrs·extra·shorts·intro)를 시작한다고 알리고 결과를 둘 폴더를 찍는다
    put --item-no N --part P[,P…] [--count ok --shape ok --size ok --gift ok | --look ok] [--failed "까닭"]
                            그 폴더의 파일을 올린다(--look = 쇼츠·배너를 열어 봤나). 끊긴 큰 파일은 빠진 조각만 다시 올린다
    pairs --file F [--count J] [--done]     J = 메인 상품 개수·크기({"번호":{"n":1,"from":"상품명","spec":"…"}}) · 지은 짝 올리기(F = {"items":[…]} 또는 배열) · --file 없이 --count 만이면 앱에 있는 짝의 개수를 채운다
    save --item-no N [--apply]
                            확인을 마친 상품을 스피드고 마이박스에 저장(기본 미리보기). 이름은 naming 때 올린 names.json 을 쓴다(다른 파일이면 --file)
    send --id 묶음          앱에 «이 묶음을 보낸다»고 적고 상품 목록과 전송 창에서 고를 템플릿을 받는다
    window --batch B [--pick]         계정과 전송 창을 읽을 JS — 템플릿을 고른 다음에
    press --batch B --window F        전송 창에서 읽은 값을 맞춰 보고, 맞을 때만 «눌러도 된다»를 한 번 준다. 두 번째부터는 거절한다
    ready                   보낼 묶음의 전송 템플릿을 준비해 앱에 올린다
    sent --batch B --read [--why 마켓=까닭]     스피드고 전송 목록을 읽어 마켓별 결과를 스스로 적는다. 아직이면 같은 명령을 다시
    sent --batch B --file F | --not-sent        손으로 적는 결과(F = {"markets":{…}} 또는 [{"item_nos":[…],"markets":{…}}]) · 보내지 않았음

    fill --item-no N [--market coupang]       올라간 상품의 속성을 판매자센터(쿠팡은 윙)에서 넣는 순서와 값
    filled --item-no N [--market coupang] --product-no P [--seen '속성 JS 의 답' | --attrs 재질,색상 --skip "크기=목록에 없음"] | --later | --failed "까닭"      저장한 뒤 다시 열어 본 대로
    clip --item-no N        만든 쇼츠(영상·커버·글)를 회원의 구글 드라이브 «냥아모-클립» 폴더에 정리 — put 이 스스로 하고, 못 했을 때만 다시
    fix --item-no N --market gmkt,iac --why "까닭"      «올라감»으로 잘못 적힌 마켓을 실패로 고친다 — 스피드고 목록에 정말 없을 때만. 부탁해 둔 다시 보내기도 거둔다

🔴 전송 단추는 press 가 종료코드 0 으로 끝난 바로 다음에 한 번만 누른다. 그 밖에는 누르지 않는다.
종료코드: 0 정상 · 2 사용법·거절 · 3 연결 실패(같은 명령 다시) · 4 로그인 실패 · 5 저장·대조 실패 · 10 지금 할 일 없음(기다림) · 14 다른 명령이 도는 중
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import glob
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402
import coupang_attrs  # noqa: E402
import coupang_options as cop  # noqa: E402
import goods_page as gp  # noqa: E402
import make_set_intro  # noqa: E402
import make_thumb_gift as mtg  # noqa: E402
import precise_how  # noqa: E402
import login_sets  # noqa: E402
import market_forms as mf  # noqa: E402
from offer_words import promises  # noqa: E402
import naver_shop_parse as nsp  # noqa: E402
import pair_find  # noqa: E402
import smartstore_fill as ssf  # noqa: E402
import speedgo_check  # noqa: E402
import speedgo_cleanup as sc  # noqa: E402
import speedgo_batch_apply as sba  # noqa: E402
import speedgo_mybox_edit as sme  # noqa: E402
import speedgo_templates as tpl  # noqa: E402
import speedgo_who as who  # noqa: E402
from speedgo_mybox_delete import Speedgo, SpeedgoError, account_key  # noqa: E402
from nyangamo_set import FLOW_COPY, FLOW_FILE, ROOT, Halt, Work, _os_lock, _os_unlock, _set_biz, app_call, flow_tool_url, given, image_prompt, name_prompt, read_json, whole_image, write_json  # noqa: E402

ME = "python3 scripts/precise_run.py"
EXIT_OK, EXIT_USAGE, EXIT_NETWORK, EXIT_AUTH, EXIT_BAD, EXIT_WAIT, EXIT_AGAIN = 0, 2, 3, 4, 5, 10, 14
FLOW_OFF, FLOW_ASKS = 3 * 3600, 10                 # 초 — Flow 가 한 번 막히면 이만큼은 열지 않고 바로 자체 AI(세트에 한 번만 열어 본다) · 그린 것을 기다리며 물어보는 횟수
PARTS = {"cands": "추가 상품 후보 고르기", "naming": "상품명", "photo": "대표이미지", "attrs": "속성", "extra": "추가 이미지", "shorts": "쇼츠", "intro": "세트 소개"}
FILES = {"cands": ("cands.json",), "naming": ("names.json",), "photo": ("photo.jpg",), "attrs": ("attrs.json",), "extra": ("extra1.jpg", "extra2.jpg", "extra3.jpg", "extra4.jpg"),
         "shorts": ("shorts.mp4", "cover.jpg", "shorts.json", "small.mp4"), "intro": ("intro.jpg",)}
NEED = {"extra": ("extra1.jpg",)}                  # 이것만 있으면 올릴 수 있다 — 나머지는 있는 만큼
PICKED = "extra.json"                              # 추가 이미지로 쓸 조각 번호 — 자르기는 명령이 한다
EASY = ("cands", "naming", "attrs", "extra")       # 글로 적는 것 — 이어서 올린다(추가 이미지는 자른 것을 한 장에 모아 보인 뒤에)
POOL, TAGS_SEEN = "pool.json", 60                   # 검색에서 만든 태그 풀 · AI 에게 보일 태그 수
SAID, SAID_AS, PICKS = "said.json", {"naming": "name"}, ("photo", "extra", "shorts")      # 상세를 한 번 보고 적은 답 · 일 → 답의 열쇠 · 사진을 고르는 일
EXTRA_LOOK, SHOWN = "extra-look.jpg", ".goods"      # 자른 추가 이미지 모음 · 번호를 고른 시트가 언제 것인가
KIT = ("naming", "attrs", "extra", "photo", "shorts")      # 한 번에 시작하는 것 — 배너는 대표이미지가 나온 뒤
LIVE_FOR, STORE_FOR = 3600, 20 * 3600             # 초 — «안 올라가 있음»과 «스토어 확인함»을 다시 묻지 않는 시간
CAN = {"can": ["count"]}                            # 이 스크립트가 아는 답 — 앱이 앞 판 스크립트에 모르는 일을 시키지 않게
LEGS = {"make": "만들기", "send": "전송과 속성"}      # 한 세트를 도는 두 실행 — 하나로 이으면 피클의 단계 상한(512)에 걸려 보내던 중에 끊긴다(0.1.24)
LEG_FOR, LEG_KEEP, LEG_GAP = 4200, 6 * 3600, 1200      # 초 — 실행 하나는 이만큼까지(분당 많아야 7단계라 상한 앞에서 스스로 끊는다) · 이보다 오래된 표시는 쓰지 않는다 · 심사를 기다리려고 새 실행을 여는 사이
NEXT_FOR = 150                                     # 초 — 이만큼 지났으면 이어 하지 않고 다음 명령을 찍는다(명령 하나는 300초까지)
READ_TIMES, READ_GAP, STALE = 5, 20, 240           # 전송 목록을 기다리며 다시 읽는 횟수·간격(초) · 앞서 실패한 줄이 이번 결과로 바뀌기를 기다리는 시간(초)
BEGUN = ".begun"                                   # 이 폴더의 일은 만드는 법을 찍어 주었다
SENT = ".sent.json"                                # 이 폴더의 결과는 이미 앱에 올렸다
SHORTS_KEEP = 14 * 86400
EXTRA_MIN, EXTRA_SIDE = 600, 1000                  # 추가 이미지 — 옥션·G마켓이 600px 부터 받는다
EXTRA_TRIM = 0.12                                  # 긴 변이 이만큼까지 길면 조금 덜어 정사각으로 채운다
EDGE_SEE, EDGE_FLAT, EDGE_TELL, EDGE_LIGHT, EDGE_BLUR = 200, 6, 14, 225, 6      # 옆 사진·띠 찾기 — 한 줄에서 보는 점 수 · 띠 안의 색 차이 · 다른 색으로 치는 차이 · 띠의 밝기 · 경계가 흐린 줄 수
BOX_AT = "https://speedgo.domeggook.com/mybox/mb_saveList.php?pagenum=0&itemNos=%s"      # 그 상품들만 보이는 마이박스
# 마이박스가 이 묶음의 상품을 보이나 — 세션이 풀리면 도매매 첫 화면으로 보내거나 «로그인후 이용하세요» 껍데기를 준다
BOX_JS = """(function(n){var b=document.body?document.body.textContent:'';if(location.hostname!=='speedgo.domeggook.com'||b.indexOf('로그인후 이용하세요')>=0)return 'login';return document.querySelectorAll('input[name="item[]"]').length===n?'ok':'none'})(%d)"""
IDS, NOT_THERE, OPTION_SAID = "ids.json", "목록에 없음", "중복된 옵션값"      # 마켓상품번호와 카테고리를 두는 파일 · 속성값이 마켓의 목록에 없다 · 쿠팡 옵션 거절 글(목록을 못 읽었을 때만 이것으로 안다)
INTRO_SAID, DRAWN, BOXED = "intro-text.json", "draw.json", "box.jpg"      # 배너에 쓸 글 · 그림마다 무엇을 그리라고 했나 · 네모를 읽을 그림
AT_ONCE = 3                                        # 한꺼번에 만드는 상품 수
FILL_BOX = {"smartstore": "fill", "coupang": "fill_cp"}
FILL_SAY = {"smartstore": "스마트스토어 속성", "coupang": "쿠팡 윙 속성"}
MATERIALS = ("폴라플리스", "폴리에스테르", "폴리에스터", "폴리우레탄", "폴리프로필렌", "폴리에틸렌", "폴리카보네이트", "네오프렌", "스테인리스", "스테인레스", "알루미늄", "실리콘", "극세사", "스판덱스", "아크릴", "나일론", "래시가드", "라텍스", "멜라민", "트라이탄")
NO_BOX = mf.NO_BOX
PIECE = 72 * 1024                                  # 올리는 조각 — base64 로 늘어나도 명령 인자 하나의 한도(128KB) 안
CP_AGAIN = 3600                                    # 초 — 쿠팡 속성 칸을 못 받았을 때 다시 묻기까지
PRICE_BAD = {"rate": "배수나 옵션 요율이 다름", "price": "추가금이나 할인이 다름", "blank": "값을 못 읽음"}      # 전송 창에서 이것만 틀리면 그 마켓만 뺀다
PRICE_HELD = "전송 창의 값이 앱과 달라 이 마켓은 보내지 않았어요(%s)"
PRESS_TRIES = 2                                    # 전송 창 대조는 처음부터 한 번만 다시 — 또 틀리면 보내지 않는다
SOON = ("NETWORK_ERROR", "UPSTREAM_ERROR", "SERVER_ERROR", "BUSY", "RATE_LIMITED")      # 다시 하면 될 수 있는 실패
NO_NUMBER = "쿠팡 상품번호를 확인하지 못했어요"      # 12-28 집게: 예전에 올린 같은 상품의 줄을 새 결과로 적었다
CLIP_ROOT, FOLDER = "냥아모-클립", "application/vnd.google-apps.folder"
CLIP_LATER = "timeout|rate|network|unavailable|internal|quota"      # 연결은 됐는데 잠깐 안 된 것 — 회원에게 «연결하세요»라고 하지 않는다
INTRO_ALT = "세트 소개"
INTRO_RE = re.compile(r'<p[^>]*>\s*<img[^>]*alt="%s"[^>]*>\s*</p>\s*' % INTRO_ALT)
# 공급사 상세에 든 영상 — 공급사의 유튜브 재생목록·채널이 우리 상품에 그대로 나간다. 우리 쇼츠는 판매 페이지에 올리지 않고 회원의 드라이브에 둔다
FILM_RE = re.compile(r"<video\b[^>]*>(?:(?!-->|<(?:iframe|video|img|table)\b).)*?</video\s*>|<(iframe|object)\b[^>]*>(?:(?!-->|<(?:iframe|video|object|img|p|div|table)\b).)*?</\1\s*>|</?(?:iframe|embed|video|object|source|param)\b[^>]*>", re.I | re.S)      # 짝이 안 맞으면 그 태그만 지운다 — 사이의 그림과 글은 남긴다


class Say(str):
    """명령이 하는 말. act = 볼 것이 없어 바로 이어서 할 수 있는 다음 명령 · wait = 여기서부터는 눈과 손이 필요하다."""
    act, wait = (), False


def say(text, *act, wait=False) -> Say:
    out = Say(text)
    out.act, out.wait = act, wait
    return out


class Run:
    """앱 호출과 작업 폴더. 상태의 정본은 앱이고, 폴더에는 만든 파일과 «전송 단추를 눌렀나»만 있다."""

    def __init__(self, app=app_call, root=None, editor=None, client=None, clock=time.time, account=None, mine=None, login=None, listed=None, gog=None, goods=None, tools=None, nap=time.sleep, live=None, store=None, wing=None, paint=None, film=None, find=None, asks=None, options=None):
        self.app, self.root, self.editor, self.client, self.clock = app, root or os.path.join(ROOT, "precise"), editor, client, clock
        self.account = account or (lambda booked="": _set_biz(app, "", booked))      # 금고의 도매매 아이디 = 지금 사업자 — 다르면 저장·전송 전에 멈춘다
        self.mine = mine or (lambda: who.mine(tpl.sap.ApplyClient()))      # 금고 계정의 스피드고 — 전송 직전에 피클 브라우저와 맞대 본다
        self.login = login or (lambda: speedgo_login())
        self.listed = listed or sent_list               # 스피드고 전송 목록에서 그 상품들이 올라갔나·실패로 남았나
        self.gog = gog or drive_call
        self.page = gp.read if goods is None else lambda no: {}      # 상품 화면의 글만 — 옵션을 미리 본다
        self.goods = goods or gp.gather                # 상품 화면 → 글과 번호 시트
        self.tools = tools or (lambda: tpl.go(app, tpl.sap.ApplyClient(apply=True), tpl.NyangamoClient(base_url=tpl.API_BASE_DEFAULT, timeout=25)))
        self.nap, self.napped = nap, 0
        self.live = live or speedgo_check.on_sale                      # 이 번호들 가운데 어느 마켓에든 이미 올라가 있는 것
        self.store = store or my_store                   # 지금 사업자의 스마트스토어 {slug, ids}
        self.wing = wing or my_wing                      # 지금 사업자의 쿠팡 업체코드들
        self.paint = paint or paint_call                 # 자체 AI 로 그림 한 장
        self.film = film or precise_how.ms.make          # 폴더의 plan.json → 쇼츠
        self.find = find or (lambda: pair_find.command(pair_find.Finder(app), argparse.Namespace(cmd="next", ahead=False, no="", kind="adv", mains=0)))
        self.asks = asks or mf.coupang                   # 쿠팡에 보낼 때 꼭 채울 칸 {번호: [칸]}
        self.options = options or mf.fill                # 그 칸을 채워 저장 — coupang_options.ahead
        os.makedirs(self.root, exist_ok=True)

    def signed(self, ok=None):
        """이 도매매 계정으로 실제로 로그인된 적이 있나 — ok 를 주면 적거나(True) 지운다(False). 아이디 원문도 비밀번호도 적지 않는다."""
        path, key = os.path.join(self.root, "login.json"), account_key()
        have = read_json(path) or {}
        if ok is not None:
            have = {**{k: v for k, v in have.items() if k != key}, **({key: int(self.clock())} if ok else {})}
            write_json(path, have)
        return key in have

    def call(self, method, path, body=None):
        got = self.app(method, path, body)
        if got.get("ok"):
            return got
        if got.get("feature_pending"):
            raise Halt(EXIT_WAIT, str(got.get("error") or "서버가 아직 준비되지 않았습니다."))
        code = got.get("code")
        if code == "NETWORK_ERROR":
            raise Halt(EXIT_NETWORK, "앱에 닿지 못했습니다 — 같은 명령을 다시 실행하세요.")
        if code in ("NO_SETS", "BLOCK_LOST", "LOCKED"):             # 세트권이 모자라거나 다른 곳에서 만드는 상품 — 만들지 않고 회원에게 알린다
            raise Halt(EXIT_WAIT, str(got.get("error") or code))
        if code == "NOT_FOUND" and path == "api/precise":
            raise Halt(EXIT_USAGE, "이 기기에서는 정밀모드가 아직 열리지 않았습니다.")
        raise Halt(EXIT_USAGE, str(got.get("error") or code or "앱이 거절했습니다."))

    def view(self):
        return self.call("GET", "api/precise")

    def job(self, no, view=None):
        view = view or self.view()
        for d in view["jobs"] + view["pairs"]:
            if d["item_no"] == no:
                return d
        raise Halt(EXIT_USAGE, "고른 상품이 아닙니다 — todo 를 다시 보세요.")

    def made(self, path, part):
        """만들어 두고 아직 올리지 않은 결과가 있나 — 올린 것은 다시 만들라는 뜻이라 세지 않는다."""
        return not os.path.exists(os.path.join(path, SENT)) and all(os.path.isfile(os.path.join(path, f)) for f in NEED.get(part, FILES[part])) or (
            part == "extra" and not os.path.exists(os.path.join(path, SENT)) and os.path.isfile(os.path.join(path, PICKED)))

    def begun(self, path, part):
        """이 기기에서 만드는 법을 이미 받아 간 일 — 다시 길게 찍지 않는다."""
        return os.path.exists(os.path.join(path, BEGUN)) and not os.path.exists(os.path.join(path, SENT))

    def folder(self, job, part):
        """결과를 두는 곳 — 추가 상품이 들어가는 것(그림·배너)은 추가 상품·개수·그린 장수가 바뀌면 다른 폴더가 되어, 앞서 만든 것을 잘못 올리지 않는다. 메인 상품만 쓰는 것은 그림을 올려도 그대로다."""
        photo = job.get("photo") or {}
        key = ["name"] if part in ("naming", "attrs", "extra", "shorts") else [(job.get("gift") or {}).get("item_no", ""), job["count"]["n"], photo.get("tries", 0), photo.get("style", ""), photo.get("file", "") if part == "intro" else ""]
        path = os.path.join(self.root, job["item_no"], "%s-%s" % (part, hashlib.sha256(json.dumps(key).encode()).hexdigest()[:8]))
        os.makedirs(path, exist_ok=True)
        return path

    # ---- 보내던 묶음(기기에 남기는 것) ----
    def batches(self):
        out = [read_json(p) for p in sorted(glob.glob(os.path.join(self.root, "send", "*.json")))]
        return [b for b in out if b and not b.get("done")]

    def batch(self, bid):
        for b in self.batches():
            if b["id"] == bid:
                return b
        raise Halt(EXIT_USAGE, "그런 묶음이 없습니다(이미 끝났을 수 있습니다) — todo 를 다시 보세요.")

    def keep(self, batch):
        os.makedirs(os.path.join(self.root, "send"), exist_ok=True)
        write_json(os.path.join(self.root, "send", batch["id"] + ".json"), batch)

    def mark(self, batch):
        return os.path.join(self.root, "send", batch["id"] + ".pressed")

    def pressed(self, batch):
        return os.path.exists(self.mark(batch))


def speedgo_login() -> None:
    """금고의 도매매 계정으로 스피드고에 실제로 들어가 본다(읽기만)."""
    sg = Speedgo()
    sg.ensure_login()
    sg.require_own()


def sent_list(market, nos) -> dict:
    """스피드고 전송 목록(읽기만) → speedgo_cleanup.results 그대로."""
    sg = sc.Cleaner(delay=(0, 0))
    sg.ensure_login()
    sg.require_own()
    return sc.results(sg, market, nos)


def my_store() -> dict:
    """스피드고 설정에 적힌 스마트스토어 — 주소 이름(상점 ID)과 판매자 번호."""
    client = tpl.sap.ApplyClient()
    form = who.sst.read_form(client.config_with_login())
    client.require_own()
    text = lambda n: who.sst.text_value(form, n).strip()
    ids = [v for n in who.sst.MARKETS[0]["slots"] if (v := text(n))]
    return {"slug": text("sstoreID") if len(ids) < 2 else "", "ids": ids}


def my_wing() -> list:
    """스피드고 설정에 적힌 쿠팡 업체코드 — 윙이 이 사업자의 것인지 맞대 볼 값."""
    client = tpl.sap.ApplyClient()
    form = who.sst.read_form(client.config_with_login())
    client.require_own()
    return [v for n in who.sst.MARKETS[1]["slots"] if (v := who.sst.text_value(form, n).strip())]


def drop(*paths) -> None:
    """앞서 만든 것을 치운다 — 새로 만들다 실패했을 때 옛것이 올라가지 않게."""
    for path in paths:
        if os.path.isfile(path):
            os.remove(path)


def paint_call(prompt, src, out) -> str:
    """피클의 이미지 명령 한 번(두 번까지) → 못 그린 까닭 | ''."""
    said = "그림 명령이 없습니다"
    drop(out)                                       # 앞 그림이 남아 있으면 실패해도 그린 줄 안다
    for _ in range(2 if shutil.which("images") else 0):
        try:
            got = subprocess.run(["images", prompt, *(["--edit", src] if src else []), "--out", out], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=130)
            said = (got.stdout + got.stderr).strip()[-200:] or "까닭 모름"
        except (OSError, subprocess.TimeoutExpired) as exc:
            said = type(exc).__name__
        if whole_image(out):
            return ""
    return said


def biz() -> str:
    """지금 로그인 세트 — 사업자마다 따로 적어 둘 파일 이름에."""
    return re.sub(r"\W", "", str(login_sets.load()["now"] or login_sets.BASE)) or "base"


def drop_live(run, view, sure=False):
    """세트권을 쓰기 전에 — 예비 짝의 메인 상품이 이미 올라가 있으면 앱에서 빼고 다시 고른 답을 준다. 없으면 None. sure = 곧 세트권을 쓴다 — 만들던 것이 있어도 본다. 못 읽으면 그대로 간다(보내기 직전에 한 번 더 본다)."""
    path = os.path.join(run.root, "live-%s.json" % biz())
    seen = {n: t for n, t in (read_json(path) or {}).items() if run.clock() - t < LIVE_FOR}
    nos = [d["item_no"] for d in view["pairs"] if not d.get("go") and d["item_no"] not in seen and not (d.get("cant_code") == "LIVE" and run.clock() - d.get("cant", 0) < 86400)]
    if not nos or not sure and any(d["stage"] == "make" and not (d.get("pay") or {}).get("lost") and not d.get("hold") for d in view["jobs"]):      # 만들던 것이 있으면 그것부터 — 다음 세트를 고를 때 본다
        return None
    try:
        got = run.live(nos)
    except (sme.SpeedgoError, ValueError, OSError) as exc:
        if getattr(exc, "code", None) == EXIT_AUTH:     # 만들어도 보내지 못한다 — 다 만든 뒤가 아니라 지금 멈춘다
            raise Halt(EXIT_AUTH, "스피드고 로그인이 안 돼 시작하지 않았습니다 — 세트권은 쓰지 않았습니다: %s\n  도매매 로그인을 고친 뒤 %s todo --next" % (getattr(exc, "message", exc), ME)) from None
        print("스피드고에 이미 올라간 상품인지 미리 보지 못했습니다(%s) — 이어 가고, 보내기 직전에 다시 봅니다." % str(getattr(exc, "message", exc))[:60])
        return None
    if getattr(got, "whole", True):                 # 못 읽은 마켓이 있으면 «없음»으로 적어 두지 않는다
        write_json(path, {**seen, **{n: int(run.clock()) for n in nos if n not in got}})
    if not got:
        return None
    print("이미 판매 중이라 뺀 메인 상품(세트권은 쓰지 않았습니다): " + " · ".join("%s(%s)" % (n, ",".join(m)) for n, m in got.items()))
    return run.call("POST", "api/precise/auto", {"live": list(got), **CAN})


def drop_unsold(run, view, sure=False):
    """세트권을 쓰기 전에 — 옵션 때문에 스마트스토어가 받지 않을 예비 짝을 앱에서 빼고 다시 고른 답을 준다. 없으면 None. 못 읽은 것은 그대로 간다."""
    path = os.path.join(run.root, "unsold.json")
    seen = {n: v for n, v in (read_json(path) or {}).items() if run.clock() - v[0] < 86400}
    pairs = [d["item_no"] for d in view["pairs"] if not d.get("go") and not (d.get("cant_code") in ("OPTION", "LIVE") and run.clock() - d.get("cant", 0) < 86400)]
    if not pairs or not sure and any(d["stage"] == "make" and not (d.get("pay") or {}).get("lost") and not d.get("hold") for d in view["jobs"]):
        return None

    def one(no):
        try:
            return run.page(no).get("off") or ""
        except (gp.NoPage, OSError, ValueError):
            return None
    fresh = [n for n in pairs if n not in seen]
    with ThreadPoolExecutor(3) as pool:
        seen.update({n: [int(run.clock()), off] for n, off in zip(fresh, pool.map(one, fresh)) if off is not None})
    write_json(path, seen)
    got = {n: seen[n][1] for n in pairs if n in seen and seen[n][1]}
    if not got:
        return None
    print("스마트스토어가 받지 않을 옵션이라 뺀 메인 상품(세트권은 쓰지 않았습니다): " + " · ".join("%s(%s)" % kv for kv in got.items()))
    return run.call("POST", "api/precise/auto", {"unsold": list(got), **CAN})


def ready(run) -> None:
    """정밀을 처음 시작할 때 사업자마다 한 번 — 세트권을 쓰고 그림을 만들기 전에 로그인과 마켓 연결을 확인한다. 되면 적어 두고 다시 묻지 않는다.
    확인할 수 없으면(연결 문제) 안 된다고 하지 않고 그대로 간다 — 적어 두지 않아 다음에 다시 본다."""
    if run.signed():
        return
    try:
        run.login()
    except SpeedgoError as exc:
        if exc.code == EXIT_AUTH:
            raise Halt(EXIT_AUTH, "도매매 로그인이 안 돼 시작하지 않았습니다 — 세트권은 쓰지 않았습니다. %s\n  guides/playbooks/start-ready.md «1. 도매매 계정»대로 고친 뒤 같은 명령을 다시 실행하세요." % exc.message) from None
        return
    seen = [m for m in (run.app("GET", "api/setup/status").get("state") or {}).get("markets") or [] if m.get("status") not in (None, "off") and m.get("reason") != "not_reported"]      # 아직 안 읽은 마켓은 모르는 것이지 안 된 것이 아니다
    if seen and not any(m["status"] == "connected" for m in seen):
        raise Halt(EXIT_WAIT, "연결된 마켓이 없어 시작하지 않았습니다 — 세트권은 쓰지 않았습니다. 회원에게 그대로 전합니다: 상품을 올릴 마켓이 아직 연결되지 않았어요. 앱의 [스피드고 세팅]에서 한 곳을 연결해 주세요.")
    run.signed(True)


@contextlib.contextmanager
def only_one(run):
    """전송 명령은 한 번에 하나 — 두 채팅에서 함께 눌러도 한쪽은 물러난다."""
    fh = open(os.path.join(run.root, ".send.lock"), "a+b")
    try:
        try:
            _os_lock(fh)
        except OSError:
            raise Halt(EXIT_AGAIN, "다른 채팅에서 전송 명령이 도는 중입니다 — 잠시 뒤 다시 하세요.") from None
        try:
            yield
        finally:
            _os_unlock(fh)
    finally:
        fh.close()


# ---- 실행 나누기 -----------------------------------------------------------
def leg(run, start="") -> dict:
    """지금 실행이 맡은 몫 {at, now: make·send·over, made, said} — start 를 주면 새로 시작한다. 표시가 없으면 나누지 않는다."""
    path = os.path.join(run.root, "leg.json")
    if start:
        write_json(path, {"at": int(run.clock()), "now": start})
    got = read_json(path) or {}
    return got if run.clock() - got.get("at", 0) < LEG_KEEP else {}


def leg_note(run, **more) -> None:
    write_json(os.path.join(run.root, "leg.json"), {**leg(run), **more})


def hand(run, to, why, at=0) -> Halt:
    """이 실행은 여기까지 — 다음 실행을 여는 한 줄. 전송을 시작하고 결과를 읽기 전에는 부르지 않는다. at = 그때부터 열 수 있다."""
    line = "%s brief --leg %s 를 한 번 실행하고, 나온 글을 덧붙이거나 줄이지 말고 그대로 새 실행에 넘긴다" % (ME, to)
    when = "바로 연다" if not at else "%s(한국 시각)에 한 번만 도는 예약을 걸어 그때 연다. 예약을 걸 수 없으면 대화창이 그 시각에 연다" % time.strftime("%H:%M", time.gmtime(at + 9 * 3600 + 59))
    said = "이 실행은 여기까지입니다 — %s. 더 하지 말고 아래 줄을 보고에 그대로 넣고 끝냅니다. 정밀 예약은 아직 끝나지 않았습니다(회원에게 끝났다고 전하거나 이어 할지 묻지 않습니다).\n다음 실행: %s. %s." % (why, line, when)
    leg_note(run, now="over", said=said)
    return Halt(EXIT_WAIT, said)


def standing(run) -> list:
    """새 실행이 다시 조회하지 않게 — 지금 사업자·세트권·뺄 마켓·공간 확보(api/load 는 피클에게 회원 값이 아니라 기본값을 준다). 못 읽은 것은 적지 않는다."""
    sets, clean, now = run.app("GET", "api/sets"), run.app("GET", "api/cleanup"), login_sets.load()["now"] or login_sets.BASE
    out = kept_out(run)
    return ["도매매 로그인 세트 %s(명령 앞의 이름표가 맞춰 준다 — 떼지 않는다)" % now, "보낼 때 빼는 마켓 %s" % (" · ".join(out) or "없음"), *(["전송까지만(속성은 넣지 않는다)"] if only_send(run) else []),
            *(["세트권 %d장" % sets["free_sets"]] if isinstance(sets.get("free_sets"), int) else []),
            *(["공간 확보 %s" % ("켜짐" if clean.get("on") else "꺼짐 — 올라간 상품을 지우지 않는다")] if isinstance(clean.get("on"), bool) else [])]


def brief(run, begin=False, to="", sets=0) -> str:
    """새 실행에 넘길 글 전부. 대화창이 스스로 지어 넘기면 «지침을 확인하라»가 붙어 첫 명령 앞에서 마흔 번을 뒤진다(0.1.24)."""
    if not to:                                      # 이어서 — 만들 것이 남았으면 만들기부터
        view = run.view()
        busy = run.batches() or any(i["ask"] and i["saved"] and i["state"] in ("wait", "failed", "partial", "sending", "unknown") or i.get("fill") in ("want", "doing") or i.get("fill_cp") in ("want", "doing") for g in view["groups"] for i in g["items"])
        to = "send" if busy and not begin and not any(d["stage"] == "make" and d["go"] for d in view["jobs"]) else "make"
    first = "auto%s --next" % (" --sets %d" % sets if sets else "") if begin else "todo --leg %s --next" % to
    skills = ("mini-app", "browser", "media-generation") if to == "make" else ("mini-app", "browser", "vault")
    return "\n".join((
        "아래 줄부터 끝까지를 새 실행에 그대로 넘깁니다(지금이 예약이 막 연 새 실행이면 넘기지 않고 여기서 바로 합니다). 덧붙이거나 줄이거나 미리 조사하지 않습니다. 그 실행의 보고에 «다음 실행:» 줄이 있으면 회원에게 묻지 않고 그 줄대로 합니다.",
        "────────",
        "냥아모 정밀 — %s(한 세트의 두 실행 가운데 %s). 회원이 켠 예약이거나 직접 누른 것이라 도중에 묻지 않는다." % (LEGS[to], "첫째" if to == "make" else "둘째"),
        "1. 피클 스킬 %s 를 한 응답에서 한 번 연다(안 열면 명령이 거절된다)." % " · ".join(skills),
        "2. %s 폴더에서 첫 명령: %s %s" % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))).replace("\\", "/"), ME, first),
        "3. 그다음은 명령이 찍는 것만 그대로 한다. 만드는 법·값·주소·읽을 JS·다음 명령을 명령이 그때 모두 찍는다.",
        "지금 상태(확인한 것이다 — 다시 조회하지 않는다): %s" % " / ".join(standing(run)),
        "지킬 것",
        "- 지침·코드·예전 작업 폴더·지난 기록·앱 창구를 열지 않는다(명령이 «이 파일을 읽는다»고 짚은 것만 연다). 찍힌 대로 해서 안 되면 뒤지지 말고 그 글을 그대로 보고하고 멈춘다.",
        "- 종료코드: 0 됨 · 3 같은 명령을 다시 · 2·5 찍힌 까닭을 고쳐서 다시 · 4 찍힌 대로 로그인을 한 번 맞추고 다시 · 10 글에 «N분 뒤 다시»가 있으면 그만큼 기다려 그 명령을 다시, 없으면 여기서 멈추고 찍힌 글을 보고 · 14 다른 채팅이 도는 중이라 멈춤.",
        "- 🔴 확인하는 명령(press · store · filled)에는 화면에서 읽은 답만 그대로 붙인다. 거절되면 답의 글자를 고치거나 셈해서 넣지 않는다 — 찍힌 대로 화면을 다시 읽거나 로그인을 한 번 맞춘 것 말고는 하지 않고, 그래도 거절되면 멈추고 찍힌 글을 그대로 알린다.",
        "- 그림은 볼 것을 한 응답에서 여러 장 함께 연다. 브라우저 도구는 한 응답에 하나씩, 차례대로.",
        *(("- 눈 검수(대표이미지 넷 · 추가 이미지 · 배너 · 쇼츠를 켰으면 그 컷과 표지)는 그림을 실제로 크게 연 뒤에만 ok, 못 믿겠으면 no.",) if to == "make" else
          ("- 전송 단추는 press 가 종료코드 0 으로 끝난 바로 다음에 한 번만. 누른 뒤 결과를 읽기 전에는 다른 일을 하지 않는다.", "- 팝업은 닫기만 한다. 동의·인증·KC 확인은 누르지 않고, 2단계 인증과 보안문자는 넘지 않는다.")),
        "보고: 마지막에 찍힌 글 그대로(«다음 실행:» 줄이 있으면 그 줄도 그대로) + 만들거나 보낸 상품과 막힌 것 한 줄씩."))


# ---- 다음 할 일 ------------------------------------------------------------
def todo(run) -> str:
    view = run.view()
    for b in run.batches():                         # 보내던 것이 남았으면 그것부터 — 다른 일을 끼우지 않는다
        return batch_text(run, b, view)
    state, mine = view["run"], leg(run)
    if mine.get("now") == "over":                   # 이 실행의 몫은 끝났다 — 새 실행은 --leg 로 시작한다
        raise Halt(EXIT_WAIT, mine["said"])
    lost = [i for g in view["groups"] for i in g["items"] if i["state"] in ("sending", "unknown")]
    if lost:
        return lost_text(lost)
    if state["busy"] and not state["lost"]:
        raise Halt(EXIT_WAIT, "기본이 도는 중입니다 — 끝나면 이 명령을 다시 실행하세요. 정밀을 먼저 시작하지 않습니다.")
    mine = mine.get("now") and mine                 # 나누지 않는 실행이면 빈 것
    if mine and run.clock() - mine["at"] > LEG_FOR:
        raise hand(run, mine["now"], "한 실행이 돌 만큼 돌았습니다(만든 것과 보낸 것은 그대로 있습니다)")
    items = [i for g in view["groups"] for i in g["items"]]
    busy = [d for d in view["jobs"] if d["stage"] == "make" and not (d.get("pay") or {}).get("lost")] or [
        i for g in view["groups"] for i in g["items"] if i["ask"] and i["state"] == "wait" and not view["lock"].get("market") and (g["ready"] if i["saved"] else not view["lock"].get("save"))]      # 지금 보낼 수 있는 것만 — 막힌 묶음 때문에 이미 보낸 상품의 속성이 멈추지 않게
    auto_ = view.get("auto") or {}
    if auto_.get("state") == "run":                 # 예약이 도는 동안 기다려 줄 것은 이 예약의 상품뿐 — 다른 상품 때문에 속성을 빼놓고 «끝났습니다»가 되지 않게
        busy = [i for i in busy if i.get("auto", auto_.get("at")) == auto_.get("at")]
    for market, box in FILL_BOX.items():
        for i in items if not busy else ():         # 묶음을 모두 보낸 다음에 몰아서 — 스피드고와 판매자센터를 오가면 그때마다 로그인과 계정 확인이 다시 든다
            if i.get(box) not in ("want", "doing") or market == "coupang" and i.get("fill_next", 0) > run.clock():
                continue
            if mine and mine["now"] == "make":      # 앞서 보낸 것의 속성 — 보내는 실행의 몫이다
                raise hand(run, "send", "앞서 보낸 상품에 속성을 넣을 차례입니다")
            if only_send(run):
                raise Halt(EXIT_WAIT, UNTIL_SENT % i["item_no"])
            opt = "" if market == "smartstore" else " --market " + market
            if i[box] == "doing" and market == "coupang":
                return say("할 일: %s 이어서 — %s %s\n  넣던 중이다. 윙에서 이미 저장했으면 찍혀 있던 filled 줄로 적고, 명령이 끊겼거나 모르면 처음부터(빈칸만 넣는다): %s fill --item-no %s%s --resume --next" % (FILL_SAY[market], i["item_no"], i["title"], ME, i["item_no"], opt))
            return say("할 일: %s 넣기 — %s %s\n  %s" % (FILL_SAY[market], i["item_no"], i["title"], "%s fill --item-no %s%s --next" % (ME, i["item_no"], opt) if i[box] == "want" else
                   "넣던 중입니다. 판매자센터에서 그 상품을 열어 들어간 것을 보고 %s filled --item-no %s%s … --next" % (ME, i["item_no"], opt)), *(("fill", "--item-no", i["item_no"], "--market", market) if i[box] == "want" else ()))
    later = min((i["fill_next"] for i in items if i.get("fill_cp") == "want" and i.get("fill_next")), default=0)      # 쿠팡이 심사 중이라 미룬 것 — 다른 일이 있으면 그것부터
    later = later and max(later, int(run.clock()) + LEG_GAP) if mine else later      # 볼 때마다 실행을 새로 여니 자주 보지 않는다
    if (view.get("auto") or {}).get("state") == "run":
        for left in range(9, -1, -1):
            got = drop_live(run, run.view()) or drop_unsold(run, run.view()) or run.call("POST", "api/precise/auto", CAN)      # 짝을 세기 전에 — 이미 판매 중인 것을 빼야 몇 개를 더 찾을지 안다
            while got["act"] == "make" and (again := drop_live(run, run.view(), True) or drop_unsold(run, run.view(), True)):      # 빼고 새로 고른 짝도 세트권을 쓰기 전에 본다
                got = again
            if got["act"] != "make":
                break
            if mine and (mine["now"] == "send" or mine.get("made")):
                raise hand(run, "make", "이 세트가 끝나 다음 세트를 만들 차례입니다")
            made = run.app("POST", "api/precise/make", {"auto": True})
            for r in made.get("refused") or []:                # 냥허브가 한 말 그대로 — 까닭을 잃지 않게
                print("냥허브가 받지 않음: %s — %s(%s)" % (r.get("no"), r.get("message"), r.get("code")))
            if made.get("code") == "PICK_AGAIN":               # 냥허브가 받지 않은 상품만 빠졌다 — 남은 짝에서 다시 고른다
                if left:
                    continue
                raise Halt(EXIT_NETWORK, "냥허브가 받지 않은 상품이 많아 빼는 중입니다 — todo 를 다시 실행하세요.")
            if not made.get("ok"):
                if made.get("feature_pending") or made.get("code") in SOON:      # 잠깐 못 닿은 것으로 오늘 예약을 접지 않는다
                    raise Halt(EXIT_NETWORK, "냥허브에 닿지 못했습니다 — 같은 명령을 다시 실행하세요.")
                got = run.call("POST", "api/precise/auto", {"stop": str(made.get("error") or made.get("code"))[:140] + " (%s)" % made.get("code")})
            elif mine:
                leg_note(run, made=True)            # 한 실행은 한 세트만 만든다
            break
        if mine and (mine["now"] == "send" or mine.get("made")) and got["act"] in ("count", "scan"):
            raise hand(run, "make", "이 세트가 끝나 다음 세트의 짝을 고를 차례입니다")
        if got["act"] == "count":
            return count_text(got["items"])
        if got["act"] == "done" and later and mine:
            raise hand(run, "send", "세트는 끝났고 쿠팡이 심사 중이라 미룬 속성이 남았습니다", later)
        if got["act"] == "done":
            raise Halt(EXIT_WAIT, auto_text(got["auto"]) + (later_text(run, later) if later else ""))
        if got["act"] == "rest" and mine:
            raise hand(run, "make", "이 세트가 끝나 다음 세트까지 쉬는 중입니다", got["next_at"])
        if got["act"] == "rest":
            left = max(1, -(-(got["next_at"] - got["now"]) // 60))
            raise Halt(EXIT_WAIT, "세트 사이 쉬는 중입니다 — %d분 뒤 다시 todo 를 실행하세요. 예약은 아직 끝나지 않았습니다(회원에게 끝났다고 전하지 않는다)." % left)
        view = run.view()
    left = [(job, parts) for job in view["jobs"] + view["pairs"] if (parts := [p for p in job["todo"] if p in PARTS and not (job.get("pay") or {}).get("lost")])]      # 냥허브가 더 못 만들게 한 상품은 회원이 앱에서 뺀다
    if left:
        if mine and mine["now"] == "send":
            raise hand(run, "make", "만들 것이 남아 있습니다")
        return making(run, left)
    if view["scan"]:
        return find_text(view)
    look = [d for d in view["jobs"] if d["stage"] == "look"]
    ready = [i for g in view["groups"] for i in g["items"] if i["ask"] and i["state"] in ("wait", "failed", "partial")]
    unsaved = [i for i in ready if not i["saved"]]
    if unsaved:
        if view["lock"].get("save"):
            raise Halt(EXIT_WAIT, "만들기는 끝났습니다. 스피드고 저장은 아직 잠겨 있습니다 — %s" % view["lock"]["save"])
        mine = unsaved[0]
        named = os.path.isfile(os.path.join(run.folder(run.job(mine["item_no"], view), "naming"), "names.json"))
        return say("할 일: 스피드고 마이박스에 저장 — %s %s\n%s  %s save --item-no %s%s --apply --next" % (
            mine["item_no"], mine["title"], "" if named else "  이 기기에 지어 둔 이름이 없습니다 — names.json = {\"name\":{\"anchor_narrow\":\"좁은 이름\",\"anchor_broad\":\"넓은 이름\",\"best_category_query\":\"검색어\",\"final_product_name\":\"회원이 본 상품명 그대로\"},\"tags\":[\"공급사 키워드에서 1~10개\"],\"pool\":{\"supplier\":{\"title\":\"원본 상품명\",\"keywords\":[\"공급사 키워드\"]}}} 로 두고\n",
            ME, mine["item_no"], "" if named else " --file names.json"), *(("save", "--item-no", mine["item_no"], "--apply") if named else ()))
    fresh = [g for g in view["groups"] if any(i in ready for i in g["items"])]
    if fresh:
        if view["lock"].get("market"):
            raise Halt(EXIT_WAIT, "보낼 준비까지 끝났습니다. 마켓 전송은 아직 잠겨 있습니다 — %s" % view["lock"]["market"])
        if mine and mine["now"] == "make":
            raise hand(run, "send", "만들고 저장까지 끝났습니다. 마켓에 보내는 것은 다음 실행의 몫입니다")
        good = next((g for g in fresh if g["ready"]), None)
        if good:
            return say("할 일: 보내기 — %s · %d개\n  %s send --id %s --next" % (good["title"], sum(i in ready for i in good["items"]), ME, good["id"]), "send", "--id", good["id"])
        return say("할 일: 템플릿 준비 — %s\n  %s ready --next (준비하고 앱에 올리기까지 한 번에 · 막히면 까닭마다 할 일은 playbooks/speedgo-send.md §1)%s" % (" / ".join("%s: %s" % (g["title"], g["why"]) for g in fresh), ME,
                "\n  예약이 만든 상품은 준비할 수 없으면 hold --item-no <번호> --why \"까닭\"" if (view.get("auto") or {}).get("state") == "run" else ""), "ready")
    if (view.get("want") or {}).get("refill") and not state["state"]:        # 회원이 예비를 많이 썼다 — 부르지 않고 이번에 온 김에 한 번에 채운다
        return find_text(view)
    if look:
        raise Halt(EXIT_WAIT, "%d개가 다 됐습니다 — 회원이 앱에서 확인할 차례입니다. 대신 확인하지 않습니다." % len(look))
    if state["next"] and not state["state"]:
        return say("할 일: 정밀이 끝났고 회원이 기본을 이어서 해 달라고 했습니다\n  python3 scripts/nyangamo_set.py start")
    if later and mine:
        raise hand(run, "send", "쿠팡이 심사 중이라 미룬 속성이 남았습니다", later)
    if later:
        raise Halt(EXIT_WAIT, "지금 할 일이 없습니다." + later_text(run, later))
    rest = sum(not i["ask"] and i["state"] in ("wait", "failed", "partial") for g in view["groups"] for i in g["items"])
    raise Halt(EXIT_WAIT, "지금 할 일이 없습니다." + ("\n  보내기 전 상품 %d개 — 회원이 앱의 가공내역에서 [보내기]를 눌러야 보냅니다. 대신 누르지 않습니다." % rest if rest else ""))


def later_text(run, at) -> str:
    return "\n  아직 남은 일: 쿠팡이 심사 중이라 미룬 속성 — %d분 뒤 다시 todo 를 실행하세요." % max(1, -(-(at - int(run.clock())) // 60))


def count_text(rows) -> str:
    """찾아 둔 짝인데 메인 상품 개수만 비었다 — 새 짝을 찾기 전에 이것부터."""
    nos = [r["item_no"] for r in rows]
    return say("%s\n%s\n상세를 봐야 하면 python3 scripts/goods_page.py %s\n위 상품을 모두 적어서 %s pairs --count '{\"%s\":{\"n\":1,\"from\":\"상품명\"}}' --next" % (
        pair_find.HOW_COUNT, "\n".join("  %s %s" % (r["item_no"], r["title"]) for r in rows), " ".join("--no " + n for n in nos), ME, nos[0]))


def find_text(view) -> str:
    n = (view.get("want") or {}).get("find")
    return say("할 일: 어울리는 짝 찾기%s\n  python3 scripts/pair_find.py next --kind adv 부터 찍히는 대로 → 끝에 pairs … --done --next. 새로 볼 메인 상품이 없다고 하면 %s pairs --file '{\"items\":[]}' --done --next" % (" — 예비까지 %d짝" % n if n else "", ME), "find")


def auto_text(a) -> str:
    """예약이 끝난 뒤 회원에게 그대로 전할 한 줄."""
    return "정밀 예약이 끝났습니다. 회원에게 그대로 전합니다: 정밀 예약 — %d개 보냄 · %d개 보류 · 세트권 %d개분 씀(1장 = 20개분).%s%s" % (
        a["sent"], a["held"], a["units"],
        " 보류한 상품은 앱의 «가공내역 › 확인 필요»에서 까닭을 보고 정할 수 있어요." if a["held"] else "", " " + a["why"].rstrip(".") + "." if a["why"] else "")


def auto(run, sets=0) -> str:
    """예약 시각 — 오늘 것을 열고 첫 할 일을 말한다."""
    mine = leg(run)
    if mine.get("now") != "send" or run.clock() - mine["at"] > LEG_FOR:      # 보내는 실행이 도는 중에 예약이 또 열렸으면 그 표시를 덮지 않는다 — 보낼 것을 마친 뒤 만들기로 넘긴다
        leg(run, "make")
    run.account("precise")                # 예약마다 사업자가 다를 수 있다 — 상품을 고르기 전에 맞춘다
    ready(run)
    got = run.call("POST", "api/precise/auto", {"begin": True, **CAN, **({"lots": sets} if sets else {})})
    if got["act"] == "done":
        raise Halt(EXIT_WAIT, auto_text(got["auto"]))
    now, most = got["auto"]["sets"]
    if sets and most > max(sets, now):              # 세트 수를 모르는 앞 판 앱 — 더 많이 열린 채로 두지 않는다
        run.call("POST", "api/precise/auto", {"stop": "앱을 새 판으로 올린 뒤 다시 시작해 주세요"})
        raise Halt(EXIT_USAGE, "앱이 앞 판이라 «%d세트만»을 지킬 수 없어 시작하지 않았습니다 — 앱을 업데이트한 뒤 다시." % sets)
    seen = read_json(os.path.join(run.root, "store-%s.json" % biz())) or {}
    if run.clock() - seen.get("at", 0) > STORE_FOR:
        said = store(run)
        if said.wait:
            return said
    return todo(run)                                # 고르기는 되풀이해도 같다 — todo 가 이어서 만든다


def relogin(market) -> str:
    """로그인이 안 됐거나 다른 사업자일 때 칠 명령 — 금고 값은 있는지만 본다."""
    now = login_sets.load()["now"] or login_sets.BASE
    return 'SIGN_ID="$%s" SIGN_PW="$%s" %s signin --market %s --state <login|other>' % (*(login_sets.name("%s_%s" % (market.upper(), k), now) for k in ("ID", "PW")), ME, market)


def signed_in(run, market) -> None:
    """이 사업자로 들어간 것을 확인했다 — 다음에 풀리면 다시 한 번 로그인할 수 있다."""
    path = os.path.join(run.root, "signin-%s.json" % biz())
    kept = read_json(path) or {}
    if kept.pop(market, None):
        write_json(path, kept)


def signin(run, market, state, again=False) -> str:
    """판매자센터에 다시 로그인해도 되나 — 한 번만(되풀이하면 계정이 잠긴다). 이 사업자의 금고 값이 없으면 다른 사업자의 로그인을 쓰지 않고 멈춘다."""
    data = login_sets.load()
    now, label = data["now"] or login_sets.BASE, login_sets.MARKETS[market]
    names = tuple(login_sets.name("%s_%s" % (market.upper(), k), now) for k in ("ID", "PW"))
    stop = lambda why, tell: Halt(EXIT_USAGE, "%s: %s — 다시 로그인하지 않습니다(도매매 로그인과는 상관없습니다). 이 마켓의 상품은 열지도 고치지도 않습니다. 시작할 때의 확인이었으면 store --state login --next 로, 상품에 넣던 중이면 filled … --failed \"판매자센터 로그인이 필요해요\" --next 로 적고 이어 갑니다.\n회원에게 그대로 전합니다: %s" % (label, why, tell))
    if not (os.environ.get("SIGN_ID") and os.environ.get("SIGN_PW")):
        if now != login_sets.BASE or state == "other":           # 사이트에 저장된 로그인은 주소마다 한 벌이라 다른 사업자의 것일 수 있다
            raise stop("금고에 «%s»·«%s» 가 없습니다" % names, "%s에 이 사업자로 들어갈 로그인이 금고에 없어요. 보안 카드에 아이디와 비밀번호를 넣어 주시면 이어서 할게요." % label)
        names = ()
    path = os.path.join(run.root, "signin-%s.json" % biz())
    kept = read_json(path) or {}
    if not again and (market in kept or ((data["sets"].get(now) or {}).get("tried") or {}).get(market) in ("bad", "reset")):
        raise stop("앞서 한 번 로그인했는데 이 사업자로 들어가지 못했습니다", "%s 로그인이 되지 않았어요. 여러 번 틀리면 계정이 잠길 수 있어 한 번만 해 봤어요. 사이트에서 직접 로그인되는지 봐 주세요." % label)
    write_json(path, {**kept, market: int(run.clock())})
    return ssf.signin(market, names, state == "other")


def store(run, state="") -> str:
    """시작할 때 한 번 — 스마트스토어센터에 이 사업자로 들어가 있나. 맞는지는 JS 가 셈값으로 견준다. 안 돼도 만들기와 보내기는 이어 간다(속성만 못 넣는다)."""
    path = os.path.join(run.root, "store-%s.json" % biz())
    if state:
        write_json(path, {"at": int(run.clock()), "state": state})
        if state == "ok":                           # later 는 어느 스토어인지 아직 모른다
            signed_in(run, "smartstore")
        return "스마트스토어센터: %s" % {
            "ok": "이 사업자의 스토어가 맞습니다. 이어 갑니다.", "later": "로그인돼 있습니다. 이 사업자의 스토어인지는 상품을 넣기 전에 판매자 번호로 봅니다. 이어 갑니다.",
            "cert": "2단계 인증이 필요합니다. 회원에게 지금 알리고 기다리지 않고 이어 갑니다: 스마트스토어센터에 로그인해 2단계 인증을 해 주세요. 전송 뒤 속성을 넣을 때 필요해요."}.get(
            state, "이 사업자로 로그인하지 못했습니다. 회원에게 지금 알리고 이어 갑니다: 스마트스토어센터 로그인을 확인해 주세요. 전송 뒤 속성을 넣을 때 필요해요.")
    try:
        mine = run.store()
    except (sme.SpeedgoError, ValueError, OSError):          # 못 읽은 것은 «없음»이 아니다 — 한 시간 뒤 다시 묻고, 넣을 때 또 확인한다
        write_json(path, {"at": int(run.clock()) - STORE_FOR + 3600, "state": "unread"})
        return say("스피드고 설정을 읽지 못해 스마트스토어센터 확인을 미룹니다.")
    if not (mine.get("slug") or mine.get("ids")):           # 스마트스토어를 쓰지 않는다
        write_json(path, {"at": int(run.clock()), "state": "skip"})
        return say("스마트스토어 설정이 없어 센터 확인을 건너뜁니다.")
    return say("할 일: 스마트스토어센터가 이 사업자의 것인지 한 번 보기 — 피클 브라우저로 %s 를 열고 아래 JS 를 한 번 실행한다(읽기만 · wait 면 3초 뒤 한 번 더).\n%s\n답의 state 를 그대로: %s store --state <state> --next\nlogin·other 면 먼저 이 명령이 시키는 대로 한 번만 맞춘 뒤 다시 읽은 것을 적는다(2단계 인증이면 cert): %s" % (
        ssf.HOME, ssf.store_js(mine, run.clock), ME, relogin("smartstore")), wait=True)


def making(run, left) -> str:
    """만들 것이 남은 상품들에서 할 일 하나 — 볼 것이 없는 것(올리기 · 자료 한꺼번에 받기 · 배너)부터. 이미 자료를 받아 만드는 중인 것은 상품마다 한 줄로 알린다."""
    made = lambda job, p: run.made(run.folder(job, p), p)
    new = lambda job, p: not made(job, p) and not run.begun(run.folder(job, p), p)
    for job, parts in left:
        if any(p in EASY and made(job, p) for p in parts):
            return make_text(run, job, parts)
    many = [job["item_no"] for job, parts in left if sum(p in KIT and new(job, p) for p in parts) > 1][:AT_ONCE]
    if many:
        return say("할 일: 한 번에 만들기 — %s\n  %s kit --item-no %s --next  → 자료와 만드는 법을 한 번에 찍는다" % (" · ".join("%s %s" % (d["item_no"], d["title"]) for d, _ in left if d["item_no"] in many), ME, ",".join(many)), "kit", "--item-no", ",".join(many))
    ready_ = [job["item_no"] for job, parts in left if "intro" in parts and new(job, "intro") and intro_said(run, job)]
    if ready_:
        return say("할 일: 배너 만들기 — %s\n  %s intro --item-no %s --next" % (" ".join(ready_), ME, ",".join(ready_)), "intro", "--item-no", ",".join(ready_))
    for job, parts in left:
        if any(new(job, p) for p in parts):
            return make_text(run, job, parts)
    said = make_text(run, *left[0])
    more = ["  %s 에 남은 것: %s" % (job["item_no"], " · ".join(PARTS[p] for p in parts)) for job, parts in left[1:]]
    return say("\n".join([said, *more]), *said.act)


def make_text(run, job, parts) -> str:
    no, made = job["item_no"], [p for p in parts if run.made(run.folder(job, p), p)]
    easy = [p for p in made if p in EASY]
    new = [p for p in parts if p not in made and not run.begun(run.folder(job, p), p)]
    part = (easy or made or [p for p in parts if p not in new] or parts)[0]
    path, gift = run.folder(job, part), job.get("gift")
    lines = ["할 일: %s — %s %s" % (PARTS[part], job["item_no"], job["title"])]
    if part != "cands":
        lines.append("  구성: 메인 상품 %d개%s" % (job["count"]["n"], " + 추가 상품 %s %s" % (gift["item_no"], gift["title"]) if gift else " · 추가 상품 없음"))
    if part == "photo":
        lines.append("  방식: %s · 지금까지 그린 것 %d장" % ({"together": "함께 찍기", "circle": "사은품으로 붙이기"}.get(job["photo"].get("style"), ""), job["photo"].get("tries", 0)))
    act = ()
    if made:                                        # 만들고 올리기 전에 끊겼다 — 다시 만들지 않는다
        act = ("put", "--item-no", no, "--part", ",".join(easy)) if easy else ()
        eyes = {"photo": "photo.jpg", "shorts": "shots.jpg 와 cover.jpg", "intro": "intro.jpg"}.get("" if easy else part)
        lines.append("  이미 만든 파일이 있습니다: %s" % path + ("\n  아직 안 봤으면 %s 를 크게 열어 원본과 견준 뒤 본 대로 적는다(틀리면 no)" % eyes if eyes else ""))
        lines.append("  %s put --item-no %s --part %s%s --next" % (ME, no, ",".join(easy) or part, checks(job, part)))
    else:
        act = ("start", "--item-no", no, "--part", part) if part in new else ()
        lines.append("  %s start --item-no %s --part %s --next  → 만드는 법은 start 가 찍는다%s" % (ME, no, part, "" if act else "(이미 받았으면 만들던 것을 마저 만들어 put)"))
    if len(parts) > 1:
        lines.append("  이 상품에 남은 것: " + " · ".join(PARTS[p] for p in parts if p != part))
    return say("\n".join(lines), *act)


def batch_text(run, b, view=None) -> str:
    head = "%s · 상품 %s" % (b["id"], " ".join(b["item_nos"]))
    if run.pressed(b):
        return say(("할 일: 보낸 결과 확인 — %s\n  🔴 전송 단추는 이미 눌렀거나 누르려던 참이었습니다. 다시 누르지 않습니다. 명령이 스피드고 전송 목록을 읽어 적습니다\n"
                    "  %s sent --batch %s --read --next · 목록에 하나도 없다고 나오면 %s sent --batch %s --not-sent · 모르겠으면 멈추고 회원에게 알립니다") % (head, ME, b["id"], ME, b["id"]), wait=True)
    now = login_sets.load()["now"] or login_sets.BASE
    steps = ["세션 확인 — %s 를 열고 이 JS 를 실행한다(읽기만): %s\n"
             "     ok → 2로 · login → %s/ 을 한 번 열면 도매매 로그인이 살아 있을 때 저절로 다시 들어간다. 같은 주소를 다시 열어 JS 한 번 더 → 그래도 login 이면 https://domeme.domeggook.com/main/member/mem_formLogin.php 에서 금고 «%s»·«%s» 로 한 번 로그인하고 %s/ → 같은 주소 → JS. 인증번호·보안문자가 나오거나 그래도 login 이면 멈추고 회원에게 알린다. none 이면 다른 계정이거나 저장되지 않은 것이니 %s todo 부터." % (
                 BOX_AT % ",".join(b["item_nos"]), BOX_JS % len(b["item_nos"]), who.DEFAULT_SPEEDGO, login_sets.name("DOMEGGOOK_ID", now), login_sets.name("DOMEGGOOK_PW", now), who.DEFAULT_SPEEDGO, ME),
             "전체 선택 = #selectAll 이 든 label 안의 span 을 누른다(안 잡히면 상품마다 #chk<번호> 의 label 안 span). «선택상품수»가 %d 인지 보고 [스피드고전송] — 창은 같은 화면 안의 겹친 틀(iframe)로 열린다." % len(b["item_nos"]),
             tpl.picks(tpl.read_group(b["group"])),
             "다 고른 다음에 %s window --batch %s — 계정과 창을 읽을 JS 를 찍는다(5분 동안만 쓰니 미리 찍지 않는다)." % (ME, b["id"])]
    return say("할 일: 전송 창에서 템플릿 고르기 — %s\n%s\n  그만두려면 %s sent --batch %s --not-sent" % (head, "\n".join("%d. %s" % kv for kv in enumerate(steps, 1)), ME, b["id"]), wait=True)


def lost_text(items) -> str:
    nos = " ".join(i["item_no"] for i in items)
    return say(("할 일: 보낸 결과 확인 — %s\n  앱에는 «보내는 중»인데 이 기기에 기록이 없습니다(다른 채팅이 보내는 중일 수 있습니다). 🔴 전송 단추를 누르지 않습니다.\n"
            "  스피드고 전송 목록에서 이 상품번호를 찾아 %s sent --nos %s --file <결과>, 목록에 하나도 없으면 --not-sent. 모르겠으면 멈추고 회원에게 알립니다") % (nos, ME, nos.replace(" ", ",")), wait=True)


# ---- 만든 것 올리기 --------------------------------------------------------
def look(run, path, view) -> None:
    """쇼츠 색·글꼴·목소리를 look.json 에 — «영상마다 다르게»면 바로 앞 영상과 같은 색을 빼고 뽑는다. 이어서 만들 때는 뽑은 색을 그대로 둔다."""
    prefs, last, file = view["prefs"], os.path.join(run.root, "shorts-color.json"), os.path.join(path, "look.json")
    want, old = [prefs[k] for k in ("color", "own_color", "font")], read_json(file) or {}
    if old.get("want") == want:
        return
    hexes = {c["id"]: c["hex"] for c in view["colors"]}
    color = random.choice([c for c in hexes if c != (read_json(last) or {}).get("color")]) if prefs["color"] == "random" else prefs["color"]
    used = (read_json(last) or {}).get("voices") or []
    voice = random.choice([v for v in precise_how.ms.VOICES if v not in used])      # 바로 앞 두 영상과 다른 목소리
    write_json(file, {"color": color, "hex": hexes.get(color, prefs["own_color"]), "font": prefs["font"], "voice": voice, "want": want})
    write_json(last, {"color": color, "voices": (used + [voice])[-2:]})


def old_shorts(run) -> None:
    """두 주 지난 쇼츠 작업 폴더를 지운다 — 완성본은 앱에 있다."""
    for path in glob.glob(os.path.join(run.root, "*", "shorts-*")):
        if run.clock() - os.path.getmtime(path) > SHORTS_KEEP:
            shutil.rmtree(path, ignore_errors=True)


def checks(job, part="photo") -> str:
    """그림·영상을 올릴 때 같이 적는 눈으로 본 결과."""
    if part != "photo":
        return " --look ok|no" if part in ("shorts", "intro") else ""
    return " --count ok|no --shape ok|no --size ok|no" + (" --gift ok|no" if job["photo"].get("style") == "circle" else "")


def start(run, no, part) -> str:
    view = run.view()
    job = run.job(no, view)
    if part not in job["todo"]:
        raise Halt(EXIT_USAGE, "지금 할 일이 아닙니다 — todo 를 다시 보세요.")
    if part != "cands":                             # 후보 고르기는 세트권을 쓰지 않는다
        ready(run)
    path, again = begin(run, job, part, view)
    again = again or bool(wanted_again(run, no, [part]))
    got = goods(run, job, [part], [part] if again else []) if part != "cands" else ({}, "")
    if part == "extra" and got[0].get("main"):
        write_json(os.path.join(path, SHOWN), {"at": got[0]["main"].get("at")})
    lack = precise_how.prepare(part, path, job, run.folder, got[0].get("main"))
    if part == "intro" and intro_said(run, job):
        return intro(run, {}, [no])
    both = [(no, path)] if part == "photo" and job["photo"].get("style") == "together" else []
    told = precise_how.steps([part], no, ME, SEARCH_JS, name_prompt(Work(run.root)) if part == "naming" else "", both, not both) if part != "cands" else ""
    return say("\n".join(filter(None, ["시작했습니다. 결과를 이 폴더에 두세요: %s" % path, "  파일 이름: %s" % " · ".join(FILES[part]), "  회원이 다시 만들어 달라고 했습니다 — 앞의 것과 다르게 만듭니다." if again else "", lack and "  " + lack,
        precise_how.option(job)[0] if part == "photo" else "", got[1], cp_say(cp_cells(run, no)) if part == "attrs" else "", told, "  다 되면 %s put --item-no %s --part %s%s --next" % (ME, no, part, checks(job, part))])), wait=True)


def said_of(run, job, at) -> dict:
    """이 상품의 상세를 한 번 보고 적은 답 {name, tags, attrs, extra, intro, shorts, photo} — 상세를 새로 받았거나 추가 상품이 바뀌었으면 쓰지 않는다."""
    kept = read_json(os.path.join(run.root, job["item_no"], SAID)) or {}
    return (kept.get("said") or {}) if kept.get("at") == at else {}


def keep_said(run, no, v, todo) -> None:
    """답은 받은 그대로 먼저 둔다 — 한 칸이 틀려 돌려보내도 상세를 다시 볼 일이 없게. 새로 적은 부분이 지금 할 일이면 «올린 것»에서 뺀다(이미 끝난 부분까지 같이 적어 온 답이 표시를 지우지 않게)."""
    path, at = os.path.join(run.root, no, SAID), _ids(run, no).get("goods-at")
    old = read_json(path) or {}
    old = old if old.get("at") == at else {}
    write_json(path, {"at": at, "said": {**(old.get("said") or {}), **v}, "up": [p for p in old.get("up") or [] if SAID_AS.get(p, p) not in v or p not in todo]})


def said_up(run, no, part) -> None:
    """올렸다(못 만들었다고 적은 것도) — 이 부분이 다시 할 일로 나오면 회원이 고쳐 달라고 한 것이다."""
    path = os.path.join(run.root, no, SAID)
    if (kept := read_json(path)):
        write_json(path, dict(kept, up=[p for p in kept.get("up") or [] if p != part] + [part]))


def wanted_again(run, no, parts) -> list:
    up = (read_json(os.path.join(run.root, no, SAID)) or {}).get("up") or []
    return [p for p in parts if p in up]


def goods(run, job, parts, redo=()) -> tuple:
    """메인·추가 상품의 상세를 스크립트가 읽어 둔 것 → ({main, gift}, AI 가 읽을 글). 못 읽은 것은 글로 알린다.
    🔴 시트는 상품마다 한 번만 보인다(12-28) — 앞서 적은 답이 있으면 그 답을, 아직 안 적었으면 «방금 보인 것»이라고만 한다. 사진을 다른 것으로 고쳐 달라고 했을 때와 새 실행이 답 없이 이어받았을 때만 다시 보인다."""
    out, text, no, gift = {}, [], job["item_no"], (job.get("gift") or {}).get("item_no") or ""
    for key, name, n in (("main", "메인 상품", no), ("gift", "추가 상품", gift)):
        if not n:
            continue
        try:
            out[key] = run.goods(n)
            text.append(gp.tell(out[key], name, key == "gift"))
        except (gp.NoPage, OSError, ValueError) as exc:
            text.append("%s %s: 상세를 읽지 못했습니다(%s) — 도매매 상품 화면에서 직접 봅니다" % (name, n, str(exc)[:60]))
    at, ids = [(out.get("main") or {}).get("at"), gift, (out.get("gift") or {}).get("at")], _ids(run, no)
    said, leg, other = said_of(run, job, at) if out.get("main") else {}, (read_json(os.path.join(run.root, "leg.json")) or {}).get("at"), [p for p in redo if p in PICKS]
    if said and not other and all(SAID_AS.get(p, p) in said for p in parts):
        return out, "%s %s\n  상세는 이미 보았습니다 — 시트를 다시 열지 않습니다. 그때 적은 답: %s" % (no, job["title"], json.dumps(said, ensure_ascii=False))
    if out.get("main") and not other and (ids.get("shown") or [])[:2] == [at, leg] and run.clock() - ids["shown"][2] < LEG_FOR:
        return out, "\n".join(["%s %s\n  이 실행에서 이미 보인 상세입니다 — 다시 열지 말고 그때 본 것으로 적습니다(빠진 부분까지 write 한 번에). 아직 열지 않았을 때만 엽니다:" % (no, job["title"])] + text)
    note_id(run, no, "goods-at", at)
    note_id(run, no, "shown", [at, leg, int(run.clock())])
    note_id(run, no, "looks", ids.get("looks", 0) + 1)
    return out, "\n".join(text)


def cp_kept(run, no) -> dict:
    """적어 둔 쿠팡 속성 칸 {cells, goods, at} — 앞 판이 목록으로 적은 것은 없는 것으로 본다."""
    kept = _ids(run, no).get("cp-attrs")
    return kept if isinstance(kept, dict) else {}


def cp_cells(run, no) -> list | None:
    """이 상품의 쿠팡 속성 칸 — 상세를 읽은 때마다 한 번만 묻는다. 못 받은 것은 잠깐만 적어 두고 다시 묻는다(칸을 모름 = None)."""
    kept, at = cp_kept(run, no), _ids(run, no).get("goods-at")
    if not kept or kept.get("goods") != at or not kept["cells"] and run.clock() - kept["at"] > CP_AGAIN:
        kept = {"cells": coupang_attrs.form(run.app, no) or [], "goods": at, "at": int(run.clock())}
        note_id(run, no, "cp-attrs", kept)
    return kept["cells"] or None


def cp_say(cells) -> str:
    return "  쿠팡 속성 칸(여기 있는 이름과 값만 적는다): " + coupang_attrs.tell(cells) if cells else "  쿠팡 속성 칸은 못 받았다 — 다시 받지 않는다. 상세에 적힌 이름과 값 그대로 적는다."


def kit(run, nos) -> str:
    """상품 두셋을 만들 자료와 법을 한 번에 — 자르기·받기·옮기기는 여기서 끝내고, AI 는 고르고 쓰고 본다. 뒤 상품이 막히면 앞의 것만 간다."""
    view = run.view()
    jobs = [(job, parts) for job in (run.job(n, view) for n in nos) if (parts := [p for p in KIT if p in job["todo"]])]
    if not jobs:
        raise Halt(EXIT_USAGE, "한 번에 만들 것이 없습니다 — todo 를 다시 보세요.")
    ready(run)
    out, went, stopped = [], [], ""
    forms = run.asks([job["item_no"] for job, parts in jobs if "attrs" in parts])
    for job, parts in jobs:
        no, paths, again = job["item_no"], {}, []
        try:
            for p in parts:
                paths[p], redo = begin(run, job, p, view)
                again += [PARTS[p]] if redo else []
        except Halt as exc:
            if not went:
                raise
            stopped = "%s 는 시작하지 못했습니다: %s" % (no, exc)
            break
        again += [PARTS[p] for p in wanted_again(run, no, parts) if PARTS[p] not in again]
        got, told = goods(run, job, parts, [p for p in parts if PARTS[p] in again])
        lack = [text for p in parts if (text := precise_how.prepare(p, paths[p], job, run.folder, got.get("main")))]
        gift, fine = job.get("gift"), fits(got.get("main")) if "extra" in parts else []
        if "extra" in paths and got.get("main"):
            write_json(os.path.join(paths["extra"], SHOWN), {"at": got["main"].get("at")})
        if no in forms:
            note_id(run, no, "cp-form", forms[no])
        out.append("\n".join(filter(None, ["━━ 상품 %s — 메인 상품 %d개%s" % (no, job["count"]["n"], " + 추가 상품 " + gift["item_no"] if gift else " · 추가 상품 없음"), told, precise_how.option(job)[0],
            "  쿠팡 필수 칸(없으면 쿠팡에 못 올린다 — 이름 그대로 적는다): " + cop.ask(forms[no]) if forms.get(no) else "",
            cp_say(cp_cells(run, no)) if "attrs" in parts else "",
            "  추가 이미지(extra)로 고를 수 있는 번호: %s" % " ".join(map(str, fine)) if fine else "", "  회원이 다시 만들어 달라고 한 것: %s — 앞의 것과 다르게." % " · ".join(again) if again else "", *("  " + t for t in lack),
            *("  폴더 %s: %s" % (p, paths[p]) for p in parts)])))
        went.append((job, parts, paths))
    parts = [p for p in KIT if any(p in ps for _, ps, _ in went)]
    both = [(job["item_no"], paths["photo"]) for job, ps, paths in went if "photo" in ps and job["photo"].get("style") == "together"]
    names_ = [job["item_no"] for job, _, _ in went]
    return say("\n".join(filter(None, [
        "시작했습니다 — 상품 %d개(%s)를 겹쳐 만듭니다. 아래 글과 시트가 전부입니다: 상세 화면·지침·코드·예전 폴더를 열지 않습니다. 피클 스킬 `media-generation` 을 아직 안 열었으면 엽니다(draw 의 images 와 shorts 의 speech 가 그 스킬의 명령입니다). 시트는 검색과 속성 칸을 받은 다음에 한 번씩만 봅니다 — 그때 이름·속성 값·추가 이미지·추가 상품 컷·쇼츠 컷을 함께 정하고 다시 열지 않습니다. 서로 기다리지 않는 것은 한 응답에서 같이 부릅니다." % (len(names_), " ".join(names_)),
        *out, stopped, "■ 순서 — 명령마다 상품을 모두 넣는다(열쇠 = 상품번호). 다른 상품의 글이나 번호를 섞지 않는다.",
        precise_how.steps(parts, names_[0], ME, SEARCH_JS, name_prompt(Work(run.root)) if "naming" in parts else "", both, sum("photo" in ps for _, ps, _ in went) > len(both)),
        "배너는 대표이미지를 올리면 명령이 이어서 만듭니다. 만들지 못하면 어림으로 채우지 말고 put … --failed \"회원에게 보일 까닭 한 줄\"."])), wait=True)


def fits(main) -> list:
    """추가 이미지로 쓸 만큼 크고 길쭉하지 않은 조각 번호 — 실제로 자를 때(square)와 같은 자로 재어, AI 가 못 쓸 것을 고르지 않게 미리 뺀다."""
    out = []
    for n in range(1, (main or {}).get("count", 0) + 1):
        try:
            with Image.open(os.path.join(main["dir"], "raw", "%d.jpg" % n)) as im:
                if _body(im)[1]:
                    out.append(n)
        except OSError:
            continue
    return out


# 상품마다 하나씩이 아니라 셈한 것만 준다 — 피클은 답을 손으로 옮겨 적는다
SEARCH_JS = who.one_line("""(function(){var s=document.getElementById('__NEXT_DATA__'),L=[],T={},C={},c=[],seen={};if(!s)return 'BLOCKED';
(function w(o){if(!o||typeof o!=='object')return;var k=o.nvMid||o.id||o.productId;if(o.category1Name&&(o.productName||o.productTitle)&&!o.adId&&!o.adcrUrl&&!seen[k]){seen[k]=1;L.push(o)}Object.keys(o).forEach(function(k){w(o[k])})})(JSON.parse(s.textContent));
L=L.sort(function(a,b){return (+a.rank||999)-(+b.rank||999)}).slice(0,40);
L.forEach(function(o){var n=[1,2,3,4].filter(function(i){return o['category'+i+'Name']}),p=n.map(function(i){return o['category'+i+'Name']}).join('>');if(!C[p])c.push(C[p]=[p,n.map(function(i){return o['category'+i+'Id']}).join('>'),0]);C[p][2]++;
String(o.manuTag||'').split(/[^ -+--~¡-￮]/).map(function(t){return t.trim()}).filter(function(t,i,a){return t&&a.indexOf(t)===i}).forEach(function(t){T[t]=(T[t]||0)+1})});
return JSON.stringify({q:new URLSearchParams(location.search).get('query'),n:L.length,c:c,t:Object.keys(T).map(function(t){return [t,T[t]]}).sort(function(a,b){return b[1]-a[1]}).slice(0,80)})})()""")


def unfold(got) -> list:
    """검색 JS 가 센 것({n, c:[[이름들,번호들,개수]], t:[[태그,개수]]}) → naver_shop_parse 가 읽는 상품 목록. 센 것은 그대로다."""
    if not isinstance(got, dict) or not isinstance(got.get("c"), list) or not isinstance(got.get("t"), list):
        raise Halt(EXIT_USAGE, "검색 JS 의 답이 아닙니다 — 답 전체를 그대로 붙이세요. BLOCKED 면 더 열지 않고 write 에 supplier 를 넣습니다.")
    rows = []
    for path, ids, count in got["c"]:
        one = {"category%d%s" % (i, k): v for k, text in (("Name", path), ("Id", ids)) for i, v in enumerate(str(text).split(">"), 1)}
        rows += [dict(one, productName="-", manuTag=[]) for _ in range(int(count))]
    for tag, count in got["t"]:
        for r in rows[:int(count)]:
            r["manuTag"].append(str(tag))
    return [dict(r, nvMid=i, rank=i, manuTag=",".join(r["manuTag"])) for i, r in enumerate(rows, 1)]


def searched(run, text) -> str:
    """검색 답 여럿 — 줄마다 «상품번호 답». 어느 상품의 답인지는 번호가 말한다."""
    if os.path.isfile(text):
        with open(text, encoding="utf-8") as fh:
            text = fh.read()
    text = re.sub(r"""(?m)^(\s*\d+\s+)["']+(?=BLOCKED)""", r"\1", text)
    rows = [m.groups() for line in text.splitlines() if (m := re.match(r"\s*(\d+)\s+(\S.*)", line))]
    if not rows:
        raise Halt(EXIT_USAGE, "줄마다 «상품번호 답» 으로 적으세요.")
    good = [t for _, t in rows if not t.startswith("BLOCKED")]
    if len(set(good)) < len(good):
        raise Halt(EXIT_USAGE, "두 상품의 답이 똑같습니다 — 상품마다 따로 검색한 답을 붙이세요.")
    view, out, cats = run.view(), [], {}
    for no in dict.fromkeys(n for n, _ in rows):
        if any(n == no and t.startswith("BLOCKED") for n, t in rows):
            out.append("%s\n  검색이 막혔습니다 — 더 열지 않고 write 의 이 상품에 \"pool\":{\"supplier\":{…}} 를 넣습니다." % no)
            continue
        mine = [given(t) for n, t in rows if n == no][:2]           # 두 번째 줄은 더 넓은 검색어
        out.append("%s\n%s" % (no, search(run, run.job(no, view), unfold(mine[0]), mine[0].get("q") or "", unfold(mine[1]) if len(mine) > 1 else None)))
        cats[no] = _ids(run, no).get("cat", "")
    return "\n".join(out + smart_forms(run, cats, view))


# ---- 마켓 속성 양식 ---------------------------------------------------------
def _ids(run, no) -> dict:
    return read_json(os.path.join(run.root, no, IDS)) or {}


def kept_forms(run, cats) -> dict:
    """앱에 받아 둔 스마트스토어 양식 {카테고리: 칸들}. 못 읽으면 없는 것으로 본다 — 양식 때문에 만들기를 멈추지 않는다."""
    cats = [c for c in dict.fromkeys(cats) if c]
    return (run.app("GET", "api/precise/form?cats=" + ",".join(cats)).get("forms") or {}) if cats else {}


def smart_forms(run, cats, view) -> list:
    """시트를 보기 전에 — 상품마다 스마트스토어 속성 칸을 알리고, 처음 보는 카테고리는 한 번 읽어 오게 한다."""
    want = {no: c for no, c in cats.items() if c and "attrs" in run.job(no, view)["todo"]}
    have = kept_forms(run, want.values())
    out = ["%s %s" % (no, mf.tell(have[c])) for no, c in want.items() if c in have]
    lack = [c for c in dict.fromkeys(want.values()) if c not in have]
    if lack:
        out.append("■ 시트를 보기 전에 — 스마트스토어 속성 칸을 한 번 받아 둔다(카테고리마다 두 달 다시 쓴다). 피클 브라우저로 아래 주소를 열고(판매자센터에 로그인된 채로) JS 를 실행한 답을 주소마다 한 줄씩:\n%s\n%s form --file - <<'END'\n<답>\nEND\n%s\n   login·stop 이 나와도 그대로 붙인다 — 다시 로그인하지 않고 양식 없이 이어 간다." % (
            "\n".join("   %s  (%s)" % (mf.URL % c, " ".join(n for n, x in want.items() if x == c)) for c in lack), ME, mf.JS))
    return out


def form(run, text) -> str:
    """양식 JS 의 답들 → 앱에 두고, 무엇을 찾을지 알린다."""
    if os.path.isfile(text):
        with open(text, encoding="utf-8") as fh:
            text = fh.read()
    out = []
    for line in filter(None, (v.strip().strip("'") for v in text.splitlines())):
        try:
            cat, rows, why = mf.read(line)
        except (ValueError, KeyError, AttributeError):
            raise Halt(EXIT_USAGE, "양식 JS 의 답이 아닙니다 — 답 전체를 주소마다 한 줄로 그대로 붙이세요.") from None
        if rows is None:
            out.append("%s: 양식을 못 받았습니다(%s) — 다시 하지 않는다. 속성은 상세에 적힌 이름과 값 그대로 적는다." % (cat, "판매자센터 로그인이 풀림" if why == "login" else "화면을 못 읽음"))
            continue
        run.call("POST", "api/precise/form", {"cat": cat, "rows": rows})
        out.append("%s %s" % (cat, mf.tell(rows)))
    if not out:
        raise Halt(EXIT_USAGE, "붙인 답이 없습니다.")
    return say("\n".join(out) + "\n이제 시트를 한 번 보고 값과 본 곳을 같이 적습니다.", wait=True)


TAIL_RE = re.compile(r"\s*(?:(?:\((?:필수|단위 [^)]*)\)|\[[^\]]*\])\s*)+$")      # 칸 이름 뒤에 붙여 보여 준 것 — «수량(단위 개/박스)»까지 옮겨 적으면 그 칸을 못 찾는다(12-28)


def attr_rows(no, said) -> list:
    """적은 속성 → 목록. {"attrs":[…]}·{"rows":[…]} 로 한 겹 싸인 것은 풀고, 못 알아듣는 것은 버리지 않고 돌려보낸다 — 조용히 0개가 되면 필수 값까지 빠진 채 나간다."""
    if isinstance(said, dict) and len(said) == 1:
        said = said.get("attrs", said.get("rows"))
    if not isinstance(said, list):
        raise Halt(EXIT_USAGE, "%s attrs 는 목록입니다: %s" % (no, precise_how.SHAPES["attrs"]))
    for r in said:
        if not isinstance(r, dict) or r.get("market") not in ("smartstore", "coupang") or not all(isinstance(r.get(k), str) and r[k].strip() for k in ("name", "value", "from")):
            raise Halt(EXIT_USAGE, "%s attrs 의 이 줄은 market(smartstore·coupang)·name·value·from(본 곳)이 다 있어야 합니다: %s" % (no, json.dumps(r, ensure_ascii=False)[:160]))
    return [dict(r, name=TAIL_RE.sub("", r["name"]).strip() or r["name"]) for r in said]


def fit_attrs(run, no, rows, cat, title="") -> tuple:
    """적은 속성을 올리기 전에 양식과 견준다 → (남길 것, 알릴 글). 쿠팡 필수 칸이 비면 지금 알린다 — 시트를 다시 열지 않게."""
    keep, off = mf.fits(kept_forms(run, [cat]).get(cat) if cat else None, rows)
    said = ["스마트스토어 속성에서 뺀 것: " + " · ".join(off)] if off else []
    must = [c["label"] for c in _ids(run, no).get("cp-form") or []]                      # 보내기 전에 채우는 칸은 스피드고 창의 이름으로 적는다 — 쿠팡 양식에 없어도 둔다
    free = [r for r in keep if not (r["market"] == "coupang" and any(cop._said(m, {r["name"]: r["value"]}) for m in must))]
    good, off = coupang_attrs.fits(cp_kept(run, no).get("cells") or None, free)
    if off:
        said.append("쿠팡 속성에서 뺀 것: " + " · ".join(off))
        keep = [r for r in keep if r not in free or r in good]
    have = {r.get("name"): r.get("value") for r in keep if isinstance(r, dict) and r.get("market") == "coupang"}
    lack = [c for c in _ids(run, no).get("cp-form") or [] if not cop._said(c["label"], have) and ("수량" not in c["label"] or cop.NUM_RE.search(title))]
    if lack:
        said.append(lack_text(no, lack))
    return keep, "\n".join(said)


# ---- 쿠팡 필수 옵션 — 보내기 전에 -------------------------------------------
def lack_text(no, lack, why="") -> str:
    return ("%s 쿠팡 필수 칸에 넣을 값이 없습니다: %s%s\n  이미 본 시트·상품정보에 적혀 있거나 사진에서 분명히 보이는 값이면(다시 찾지 않는다): %s options --item-no %s --set \"%s=값\" --from \"본 곳\" --next\n"
            "  사이즈를 FREE 로 적는 것은 상세에 «프리·원사이즈·Free»라고 적혀 있을 때만이다.\n"
            "  «옵션마다 다를 수 있어»는 값이 없다는 뜻이 아니라 옵션을 가려 적으라는 뜻이다:\n"
            "    옵션마다 다르면 옵션 이름이나 그 안의 말을 붙여 따로: --set \"사이즈[성인용]=값\" --set \"사이즈[아동용]=값\" (이름 끝의 -소·-대도 된다: \"사이즈[-소]=값\")\n"
            "    상세의 크기 하나가 모든 옵션의 것이면(색이나 포장만 다르다): --set \"사이즈[모두]=값\"\n"
            "  상세의 치수 그림·제품정보 어디에도 없을 때만, 지어내지 않고 이 상품만 쿠팡을 뺀다(다른 마켓은 그대로 간다): %s options --item-no %s --none --next") % (no, cop.ask(lack) or "모름", " — " + why if why else "", ME, no, lack[0]["label"] if lack else "칸 이름", ME, no)


def cp_values(run, job) -> dict:
    """쿠팡 칸에 넣을 값 — 그림을 볼 때 적어 둔 속성, 그 뒤 options 로 더한 것."""
    rows = job["attrs"].get("rows") or [] if job["attrs"].get("state") == "ready" else []
    return {**{r["name"]: r["value"] for r in rows if r["market"] == "coupang"}, **{k: v[0] for k, v in (_ids(run, job["item_no"]).get("cp-say") or {}).items()}}


def cp_fill(run, job) -> dict:
    """이 상품의 쿠팡 필수 옵션을 채워 저장하고 적어 둔다 → coupang_options.ahead 의 답."""
    no = job["item_no"]
    try:
        got = run.options(no, job["count"]["n"], cp_values(run, job), job["title"])
    except sme.SpeedgoError as exc:
        raise Halt(EXIT_AUTH, "%s — 보내지 않았습니다. 로그인을 고친 뒤 todo 부터 이어 갑니다." % exc.message) from None
    note_id(run, no, "cp", {"biz": biz(), "state": got["state"], "put": got["put"], "lack": got["lack"], "why": got["why"]})
    return got


def options_ready(run, items, view) -> str:
    """보내기 전 — 쿠팡으로 갈 상품마다 필수 옵션을 채운다. 값이 모자란 상품이 있으면 그 글(보내지 않는다), 다 됐으면 ''. 창을 못 읽은 것은 그대로 보낸다 — 거절되면 안전망이 있다."""
    ask = []
    for no in items:
        kept = _ids(run, no).get("cp") or {}
        if kept.get("state") in ("ok", "none") and kept.get("biz") in (None, biz()):      # 스피드고 계정마다 따로 채운다
            continue
        got = cp_fill(run, run.job(no, view))
        if got["state"] == "lack" and not got["lack"]:      # 넣을 값을 물어도 풀리지 않는다(옵션끼리 값이 같다) — 세트를 세우지 않고 이 상품의 쿠팡만 뺀다
            run.call("POST", "api/precise/bar", {"item_no": no, "market": "coupang", "why": "쿠팡이 옵션을 가르는 칸이 없어요"})
            note_id(run, no, "cp", {"biz": biz(), "state": "none", "put": {}, "lack": [], "why": got["why"]})
            print("%s 는 쿠팡만 빼고 보냅니다 — %s. 끝날 때 함께 알린다." % (no, got["why"]))
        elif got["state"] == "lack":
            ask.append(lack_text(no, got["lack"], got["why"]))
        elif got["state"] == "unread":
            print("%s 쿠팡 옵션 창을 읽지 못했습니다(%s) — 채우지 않고 보냅니다." % (no, got["why"]))
        else:
            print("%s 쿠팡 필수 옵션: %s" % (no, " · ".join("%s=%s" % kv for kv in got["put"].items()) or "이미 다 차 있음"))
    return "\n".join(["보내지 않았습니다 — 쿠팡에 꼭 필요한 값부터 정합니다."] + ask) if ask else ""


def options(run, no, sets, src, none) -> str:
    """쿠팡 필수 옵션 값을 더하거나(--set) 이 상품만 쿠팡을 뺀다(--none)."""
    job = run.job(no)
    if none:
        lack = [c["label"] for c in (_ids(run, no).get("cp") or {}).get("lack") or []]
        run.call("POST", "api/precise/bar", {"item_no": no, "market": "coupang", "why": "쿠팡 필수 옵션%s 값을 상세에서 찾지 못했어요" % (" «%s»" % "·".join(lack) if lack else "")})
        note_id(run, no, "cp", {"biz": biz(), "state": "none", "put": {}, "lack": [], "why": ""})
        return "%s 는 쿠팡만 빼고 보냅니다. 다음은 todo." % no
    said = dict((v.split("=", 1) + [""])[:2] for v in sets)
    if not said or not all(k.strip() and v.strip() for k, v in said.items()) or not src.strip():
        raise Halt(EXIT_USAGE, "--set \"칸 이름=값\" 과 --from \"본 곳\" 이 필요합니다. 값이 없으면 --none.")
    note_id(run, no, "cp-say", {**(_ids(run, no).get("cp-say") or {}), **{k.strip(): [v.strip(), src.strip()[:60]] for k, v in said.items()}})
    if job["stage"] != "ok":                        # 아직 만드는 중 — 보낼 때 이 값으로 채운다
        return "적어 두었습니다. 보내기 전에 이 값으로 채웁니다."
    run.account()                                   # 지금 사업자의 스피드고에만 적는다
    run.call("POST", "api/precise/bar", {"item_no": no, "market": "coupang", "why": ""})
    got = cp_fill(run, job)
    if got["state"] == "lack":
        raise Halt(EXIT_BAD, lack_text(no, got["lack"], got["why"]))
    return "쿠팡 필수 옵션을 채웠습니다: %s. 다음은 todo." % (" · ".join("%s=%s" % kv for kv in got["put"].items()) or "이미 다 차 있음") if got["state"] == "ok" else "쿠팡 옵션 창을 읽지 못했습니다(%s) — 그대로 보냅니다. 다음은 todo." % got["why"]


def search(run, job, data, query, wide=None) -> str:
    """검색 답 하나 → 태그 풀·카테고리(pool.json), 금칙어까지 뺀다. 이름은 AI 가 짓는다."""
    try:
        pool = nsp.parse(data, query, wide)
    except nsp.UsageError as exc:
        raise Halt(EXIT_USAGE, str(exc)) from None
    tags, banned, note = [t["tag"] for t in pool["tags"][:TAGS_SEEN]], set(), ""
    try:
        for i in range(0, len(tags), 20):
            part = tags[i:i + 20]
            banned |= {part[r["text_index"]] for r in (run.client or sba.NyangamoClient()).ban_check(part).get("results") or [] if not r.get("ok", True) and isinstance(r.get("text_index"), int) and r["text_index"] < len(part)}
    except (sba.NyangamoError, ValueError):
        note = "  금칙어는 미리 못 봤습니다(올릴 때 다시 봅니다)."
    pool.update(tags=[t for t in pool["tags"] if t["tag"] not in banned], products=[])
    write_json(os.path.join(run.folder(job, "naming"), POOL), pool)
    top = pool["top_category"] or {}
    if top.get("ids"):
        note_id(run, job["item_no"], "cat", str(top["ids"][-1]))
    return "\n".join(filter(None, ["  태그 풀(이 안에서만 10개%s): %s" % ("" if not banned else " · 금칙어 %d개는 뺐음" % len(banned), " · ".join("%s %d" % (t["tag"], t["n"]) for t in pool["tags"][:TAGS_SEEN])),
        "  카테고리: %s (%s)" % (top.get("path", "모름"), top.get("ratio", 0)), "  ⚠️ 카테고리를 확정하지 못했습니다(%s). 나온 것: %s — 이 상품에 맞는 것을 write 에 \"category\":{\"path\":\"A>B>C\",\"ids\":[…]} 로." % (
            pool["needs_ai_reason"], " / ".join("%s %s" % (c["path"], json.dumps(c["ids"])) for c in pool["categories"][:4])) if pool["needs_ai"] else "",
        "  태그가 모자랍니다 — 더 넓은 검색어로 한 번 더 검색해, 이 답 아래에 같은 번호로 한 줄 더 붙여 다시 부릅니다." if pool["pool_short"] and not wide else "", note]))


# ---- 여러 상품을 한 번에 --------------------------------------------------------
def begun_jobs(run, data, part="") -> list:
    """상품번호를 열쇠로 받은 것 → [(job, 값)]. 만드는 중이 아닌 번호가 하나라도 있으면 아무것도 하지 않는다 — 다른 상품의 폴더에 들어가지 않게."""
    if not isinstance(data, dict) or not data or not all(isinstance(v, dict) for v in data.values()):
        raise Halt(EXIT_USAGE, "{\"상품번호\":{…}} 꼴의 JSON 이 아닙니다.")
    view = run.view()
    here = {d["item_no"]: d for d in view["jobs"] + view["pairs"]}
    odd = [n for n in data if n not in here or not any(run.begun(run.folder(here[n], p), p) for p in ([part] if part else PARTS))]
    if odd:
        raise Halt(EXIT_USAGE, "지금 만드는 중인 상품이 아닙니다: %s — 아무것도 하지 않았습니다. 번호를 다시 보세요." % " ".join(odd))
    return [(here[n], v) for n, v in data.items()]


def each(jobs, one) -> str:
    """상품마다 한 번씩 — 하나가 막혀도 나머지는 하고, 막힌 것을 끝에 알린다."""
    said, bad, wait = [], 0, False
    for job, value in jobs:
        try:
            got = one(job, value)
            wait = wait or getattr(got, "wait", False)
            said.append("%s: %s" % (job["item_no"], got))
        except Halt as exc:
            if exc.code not in (EXIT_USAGE, EXIT_BAD):
                raise
            bad = exc.code
            said.append("%s: 못 했습니다 — %s" % (job["item_no"], exc))
    if bad:
        raise Halt(bad, "\n".join(said) + "\n막힌 상품만 고쳐 같은 명령을 다시 — 된 것은 다시 넣지 않습니다.")
    return say("\n".join(said), wait=wait)


def write(run, data) -> str:
    """한 번에 적은 글을 상품별 폴더로 나눠 올린다."""
    jobs, films = begun_jobs(run, data), {n: v["shorts"] for n, v in data.items() if v.get("shorts")}

    def one(job, v):
        no, parts, said = job["item_no"], [], []
        known = {"name", "tags", "category", "pool", "attrs", "extra", "intro", "shorts"}
        odd = set(v) - known
        keep_said(run, no, {k: x for k, x in v.items() if k in known}, job["todo"])
        if odd:
            raise Halt(EXIT_USAGE, "모르는 열쇠: %s" % " ".join(sorted(odd)))
        if "intro" in v:
            intro_check(v["intro"], job)
            write_json(os.path.join(run.root, no, INTRO_SAID), dict(v["intro"], gift_no=(job.get("gift") or {}).get("item_no", "")))
        told = ""
        if v.get("attrs") is not None and "attrs" in job["todo"]:
            cat = ((v.get("category") or {}).get("ids") or [_ids(run, no).get("cat", "")])[-1]
            rows, told = fit_attrs(run, no, attr_rows(no, v["attrs"]), str(cat), job["title"])
            v = dict(v, attrs=rows)
        for part, body in (("naming", {k: v[k] for k in ("name", "tags", "category", "pool") if k in v} or None), ("attrs", v.get("attrs")), ("extra", v.get("extra") or None)):
            if body is not None and part in job["todo"]:
                write_json(os.path.join(run.folder(job, part), PICKED if part == "extra" else FILES[part][0]), body)
                parts.append(part)
        said = ["%s → %s" % (job["title"], v["name"].get("final_product_name"))] if isinstance(v.get("name"), dict) else []
        if not parts:
            return say("배너 글을 적어 두었습니다." if "intro" in v else "" if v.get("shorts") else "지금 올릴 것이 없습니다.")
        got = put_many(run, no, parts, argparse.Namespace(count=None, shape=None, size=None, failed="", gift="", look=""))
        return say("\n".join(filter(None, said + [got, told])), wait=getattr(got, "wait", False))
    if not films:
        return each(jobs, one)
    said, bad, code = [], 0, (EXIT_USAGE, EXIT_BAD)
    for do in (lambda: each(jobs, one), lambda: shorts(run, films)):      # 한쪽이 막혀도 다른 쪽은 한다 — 고칠 것을 한꺼번에 알린다
        try:
            said.append(str(do()))
        except Halt as exc:
            if exc.code not in code:
                raise
            bad = exc.code
            said.append(str(exc))
    if bad:
        raise Halt(bad, "\n".join(said))
    return say("\n".join(said) + "\n■ 위 그림(extra-look · shots · cover)을 한 응답에서 모두 열어 본 뒤, 다 맞으면 한 번에: %s put --item-no %s --part extra,shorts --look ok --next(아닌 상품은 빼고, 그 상품만 고쳐 write 를 다시)" % (ME, ",".join(data)), wait=True)


def intro_check(v, job) -> dict:
    """배너 글 → intro.json 모양. 그림을 만들기 전에 글자 수와 지어낸 말을 본다."""
    v = v if isinstance(v, dict) else {}
    body = {"color": v.get("color") or "navy", "title": v.get("title"), "main": {"pic": "main.jpg", "name": v.get("main")}, "gift": {"pic": "gift.jpg", "name": v.get("gift"), "line": v.get("line")},
            "source": "%s %s" % (job.get("title") or "", (job.get("gift") or {}).get("title") or "")}
    try:
        make_set_intro.checked(body)
    except make_set_intro.Stop as exc:
        raise Halt(EXIT_USAGE, str(exc).replace("main 에 pic·name", "main ").replace("gift 에 pic·name(24자)·line", "gift(24자)·line")) from None
    return body


def intro_said(run, job) -> dict:
    """앞서 적어 둔 배너 글 — 추가 상품이 바뀌었으면 쓰지 않는다."""
    v = read_json(os.path.join(run.root, job["item_no"], INTRO_SAID)) or {}
    return v if v and v.get("gift_no") == (job.get("gift") or {}).get("item_no", "") else {}


def intro(run, data, nos=()) -> str:
    """배너 — 글은 write 때 적어 둔 것(없거나 고치면 data)."""
    view = run.view()
    jobs = [(job, None) for job in (run.job(n, view) for n in (data or nos)) if "intro" in job["todo"]]
    if not jobs:
        raise Halt(EXIT_USAGE, "지금 만들 배너가 없습니다 — todo 를 다시 보세요.")

    def one(job, _):
        no = job["item_no"]
        if data:
            intro_check(data[no], job)
            write_json(os.path.join(run.root, no, INTRO_SAID), dict(data[no], gift_no=(job.get("gift") or {}).get("item_no", "")))
        body = intro_check(intro_said(run, job), job)
        path = run.folder(job, "intro") if run.begun(run.folder(job, "intro"), "intro") else begin(run, job, "intro", view)[0]
        precise_how.prepare("intro", path, job, run.folder)
        body["main"]["count"] = job["count"]["n"]
        note = precise_how.option(job)[1]                # 실제로 보내는 것과 배너가 같게
        body["gift"].update({"note": note} if note else {})
        write_json(os.path.join(path, "intro.json"), body)
        drop(os.path.join(path, "intro.jpg"))
        try:
            make_set_intro.make(path)
        except (make_set_intro.Stop, OSError) as exc:
            raise Halt(EXIT_USAGE, "%s (폴더 %s)" % (exc, path)) from None
        return say(os.path.join(path, "intro.jpg"), wait=True)
    got = each(jobs, one)
    return say("배너를 만들었습니다. %s 글을 고치려면 intro --file '{\"번호\":{…}}'(두 번까지).\n%s\n  맞으면 한 번에: %s put --item-no %s --part intro --look ok --next(아닌 상품은 뺀다)" % (precise_how.LOOK_INTRO, got, ME, ",".join(job["item_no"] for job, _ in jobs)), wait=True)


HOOK_LOOK = " Square candid phone snapshot, natural light, real everyday mess, close on the problem itself. If a person is needed show only hands, arms or back, head cropped out of frame. No full face, no posing, no text, no logo, no product shot."
GIFT_REAL = "gift-real.jpg"                       # 추가 상품을 그릴 때 보고 그린 실제 사진 — 눈 검수가 이것과 견준다
GIFT_ONLY = "Redraw ONLY the one product named below, exactly as in the photo (same shape, color, parts and count), whole and centered with margin on a plain light background. Remove any text, logo, hand and every other object. "


def squared(path) -> None:
    """그린 그림을 정사각 JPG 로."""
    with Image.open(path) as im:
        im = im.convert("RGB")
        side = min(im.size)
        x, y = (im.width - side) // 2, (im.height - side) // 2
        im = im.crop((x, y, x + side, y + side))
    im.save(path, "JPEG", quality=95)


def gift_cut(run, job, want, to) -> str:
    """추가 상품 컷을 to 에 — want = 시트의 조각 번호 | 0(대표 사진) | 손질한 파일."""
    gift = job["gift"]
    if str(want) == "0":
        if not precise_how.picture(gift.get("thumb"), to):
            raise Halt(EXIT_USAGE, "추가 상품의 대표 사진을 받지 못했습니다 — 시트의 조각 번호로 고르세요.")
        return to
    src = os.path.join(run.goods(gift["item_no"])["dir"], "raw", "%s.jpg" % want) if re.fullmatch(r"\d+", str(want)) else str(want)
    if not os.path.isfile(src):
        raise Halt(EXIT_USAGE, "추가 상품 %s 에 %s번 조각이 없습니다." % (gift["item_no"], want))
    with Image.open(src) as im:
        im.convert("RGB").save(to, "JPEG", quality=95)
    return to


def draw(run, data=None, got="", own="") -> str:
    """바탕 그림(메인 상품만)과 연출 컷 — 자체 AI 로는 여기서 한꺼번에 그리고, Flow 는 올릴 사진까지 만든 뒤 got 으로 거둔다."""
    view = run.view()
    if data is None:                                # 앞서 적은 것을 이어서 — 아직 바탕 그림이 없는 상품만
        data = {d["item_no"]: v for d in view["jobs"] if (v := read_json(os.path.join(run.root, d["item_no"], DRAWN))) and "photo" in d["todo"] and not os.path.isfile(os.path.join(run.folder(d, "photo"), "base.jpg"))}
        if not data:
            raise Halt(EXIT_USAGE, "바탕 그림을 기다리는 상품이 없습니다.")
    jobs, work, bases = begun_jobs(run, data), Work(run.root), {}
    if got:
        return harvest(run, jobs, got)
    settings = run.app("GET", "api/settings").get("settings") or {}
    stuck = os.path.join(run.root, "flow-off.json")
    if own:
        write_json(stuck, {"at": int(run.clock()), "why": own[:100]})
    shut = run.clock() - (read_json(stuck) or {}).get("at", 0) < FLOW_OFF
    tool = flow_tool_url(run.app) if settings.get("use_flow") and not shut else ""
    todo_, flow = [], os.path.join(run.root, "flow-%d" % run.clock())

    def one(job, v):
        no, pics = job["item_no"], os.path.join(run.folder(job, "shorts"), "pics")
        was, only = read_json(os.path.join(run.root, no, DRAWN)) or {}, v.get("only") == "gift"      # 추가 상품만 다시 — 바탕 그림과 연출 컷은 그대로 둔다
        if only and not v.get("gift_type"):
            raise Halt(EXIT_USAGE, "gift_type(보내는 것 하나의 영어 이름)을 적으세요.")
        v = {k: x for k, x in {**(was if only else {}), **v}.items() if k != "only"}
        same = was.get("hook") == v.get("hook") and whole_image(os.path.join(pics, "hook1.jpg"))      # 바탕 그림만 다시 그릴 때 연출 컷은 그대로 둔다
        write_json(os.path.join(run.root, no, DRAWN), v)
        keep_said(run, no, {"photo": v}, job["todo"])
        if same and not own and not only:
            out.append("  %s 연출 컷은 앞의 것을 그대로 둡니다 — 다시 그리려면 hook 을 다르게 적습니다." % no)
        if "shorts" in job["todo"] and v.get("hook") and not own and not same and not only:
            os.makedirs(pics, exist_ok=True)
            todo_.append((no, "연출 컷", str(v["hook"]) + HOOK_LOOK, "", os.path.join(pics, "hook1.jpg")))
        if "photo" not in job["todo"] or job["photo"].get("style") != "circle":
            return
        path = run.folder(job, "photo")
        src, base = os.path.join(path, "%s.jpg" % no), os.path.join(path, "base.jpg")
        if not os.path.isfile(src):
            raise Halt(EXIT_USAGE, "원본 사진이 없습니다 — 도매매 상품 화면의 대표 사진을 %s 로 두고 다시." % src)
        cut, real, drawn = (os.path.join(path, n) for n in ("gift-src.jpg", GIFT_REAL, "gift-said.json"))
        want = [v.get("gift", 0), v.get("gift_type"), v.get("gift_size")]
        drop(os.path.join(path, "photo.jpg"), *(() if only else (base,)))
        if only or not (v.get("gift_type") and read_json(drawn) == want and whole_image(cut)):      # 바탕만 다시 그릴 때 그려 둔 추가 상품은 그대로 둔다
            drop(cut, real, drawn)
            gift_cut(run, job, v.get("gift", 0), real if v.get("gift_type") else cut)
            if v.get("gift_type"):                  # 깨끗한 컷이 없다 — 있는 사진을 보고 같은 프롬프트로 그린다
                with open(image_prompt(work, job["gift"]["item_no"], str(v["gift_type"]), str(v.get("gift_size") or "")), encoding="utf-8") as fh:
                    todo_.append((no, "추가 상품 그림", GIFT_ONLY + fh.read(), real, cut))
                write_json(drawn, want)
        if only:
            return
        prompt = image_prompt(work, no, str(v.get("type") or ""), str(v.get("size") or ""))
        bases[no] = base
        if tool:
            os.makedirs(flow, exist_ok=True)
            shutil.copyfile(src, os.path.join(flow, "%s__%s.jpg" % (no, re.sub(r"[^A-Za-z0-9 -]+", "", str(v["type"])).strip())))
        else:
            with open(prompt, encoding="utf-8") as fh:
                todo_.append((no, "바탕 그림", fh.read(), src, base))
    out, bad = [], []
    for job, v in jobs:                             # 하나가 틀려도 나머지는 그린다
        try:
            one(job, v)
        except Halt as exc:
            if exc.code not in (EXIT_USAGE, EXIT_BAD):
                raise
            bad.append("  %s 는 못 했습니다 — %s 이 상품만 고쳐 draw --file 을 다시." % (job["item_no"], exc))
    if len(bad) == len(jobs):
        raise Halt(EXIT_USAGE, "\n".join(bad))
    out += bad
    with ThreadPoolExecutor(4) as pool:
        whys = list(pool.map(lambda t: run.paint(*t[2:]), todo_))
    for (no, name, _, _, to), why in zip(todo_, whys):
        if not why:
            squared(to)
        out.append("  %s %s: %s" % (no, name, to if not why else "못 그렸습니다(%s) — %s" % (why, "draw 를 한 번 더, 그래도 안 되면 put --part photo --failed" if name == "바탕 그림" else "추가 상품만 다시: draw 에 \"only\":\"gift\"" if name == "추가 상품 그림" else "대본에 \"hook_missed\":\"까닭\"")))
    if tool and bases:
        drop(os.path.join(run.root, "flow-asks.json"))      # 기다린 횟수는 이번에 올리는 것부터 센다
        out.append("바탕 그림은 Flow 로 그립니다(앱 설정). 도구 %s 를 피클 브라우저로 한 번 열어(이미 열려 있으면 새로고침 한 번) 1분 안에 [사진 올리기]가 안 보이면 새로고침·새 탭을 되풀이하지 말고 바로 아래 --own(이 세트의 남은 그림도 모두 자체 AI 로 가고 Flow 를 다시 열지 않는다). 보이면 → [사진 올리기]로 %s 의 사진을 전부 한 번에. 장당 30초~2분, 다 되면 내려받기 폴더에 스스로 받습니다.\n"
                   "  기다리는 동안 네이버 검색(새 탭)과 write 를 합니다. Flow 탭은 옮기거나 새로고침하지 않고 몇 분마다 글 스냅샷 한 번.\n"
                   "  %s draw --got <내려받기 폴더>  → 도착한 것을 상품별로 거둬 별 표시를 지웁니다. Flow 가 안 열리거나 막혔다고 뜨면(파일 창이 안 열린 것은 아니다) %s draw --own \"Flow 가 띄운 문구 또는 화면이 안 열림\"" % (tool, flow, ME, ME))
    elif sheet := boxes(run, jobs):
        out.append(sheet)
    return say("\n".join(["그렸습니다." if todo_ else "준비했습니다."] + out), wait=True)


def unstar(src, to) -> None:
    """Flow 그림 오른쪽 아래의 별(✦)을 지운 정사각 JPG — 실패하면 to 가 생기지 않는다."""
    try:
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "magic_brush.py"), "--input", src, "--out", to, "--box", "780,775,965,965"], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        pass


def harvest(run, jobs, folder) -> str:
    """Flow 가 내려받은 그림을 번호대로 — 별(✦) 표시를 지워 base.jpg 로. 시작하기 전에 받은 옛 그림은 쓰지 않는다."""
    out, left = [], []
    try:
        names_ = sorted(os.listdir(folder), key=lambda n: (bool(FLOW_COPY.search(n)), n))
    except OSError as exc:
        raise Halt(EXIT_USAGE, "%s 를 열지 못했습니다: %s" % (folder, exc)) from None
    for job, _ in jobs:
        no, path = job["item_no"], run.folder(job, "photo")
        since = os.path.getmtime(os.path.join(run.root, no, DRAWN))
        src = next((p for n in names_ if (m := FLOW_FILE.match(n)) and m[1] == no and whole_image(p := os.path.join(folder, n)) and os.path.getmtime(p) >= since), "")
        base = os.path.join(path, "base.jpg")
        if src:
            unstar(src, base)
        if not src or not whole_image(base):
            left.append(no + (" 별 표시를 지우지 못함(%s)" % src if src else ""))
    if left:
        path = os.path.join(run.root, "flow-asks.json")
        asked = (read_json(path) or 0) + 1
        write_json(path, asked)
        out.append("아직 없는 것: %s — %s" % (" · ".join(left), "30초 뒤 같은 명령을 다시." if asked < FLOW_ASKS else "더 기다리지 않는다. 남은 것은 자체 AI 로: %s draw --own \"Flow 그림이 오지 않음\"" % ME))
    done = [(job, v) for job, v in jobs if os.path.isfile(os.path.join(run.folder(job, "photo"), "base.jpg"))]
    return say("\n".join(out + ([boxes(run, done)] if done else [])), wait=True)


def boxes(run, jobs) -> str:
    """상품마다 한 줄 — 원본 · 그린 바탕 · 추가 상품 컷 · (그렸으면) 추가 상품의 실제 사진. 가장자리 눈금(0.1)으로 네모를 읽는다. 눈 검수는 붙인 뒤 photo.jpg 로 따로 한다."""
    from PIL import ImageDraw
    rows = [(job["item_no"], [os.path.join(run.folder(job, "photo"), n) for n in ("%s.jpg" % job["item_no"], "base.jpg", "gift-src.jpg")]) for job, _ in jobs if job["photo"].get("style") == "circle"]
    rows = [r for r in rows if all(map(os.path.isfile, r[1]))]
    if not rows:
        return ""
    real = [os.path.join(os.path.dirname(files[0]), GIFT_REAL) for _, files in rows]
    rows = [(no, files + [r] * os.path.isfile(r)) for (no, files), r in zip(rows, real)]
    cell, gap = 480, 26
    sheet = Image.new("RGB", (cell * max(len(files) for _, files in rows), (cell + gap) * len(rows)), "white")
    pen = ImageDraw.Draw(sheet)
    for i, (no, files) in enumerate(rows):
        for k, (name, file) in enumerate(zip(("source", "main", "gift", "gift real"), files)):
            with Image.open(file) as im:
                im = im.convert("RGB")
                im.thumbnail((cell - 8, cell - 8))
            x, y = k * cell, i * (cell + gap) + gap
            sheet.paste(im, (x, y))
            pen.text((x + 4, y - 20), "%s %s" % (no, name), fill="black")
            for t in range(1, 10):
                long = 16 if t == 5 else 8
                for line in ((x + im.width * t / 10, y, x + im.width * t / 10, y + long), (x, y + im.height * t / 10, x + long, y + im.height * t / 10),
                             (x + im.width * t / 10, y + im.height - long, x + im.width * t / 10, y + im.height), (x + im.width - long, y + im.height * t / 10, x + im.width, y + im.height * t / 10)):
                    pen.line(line, fill="#ef4444", width=2)
    to = os.path.join(run.root, BOXED)
    sheet.save(to, "JPEG", quality=92)
    return "%s 를 열어 main(가운데)과 gift(오른쪽)의 네모를 눈금(0.1, 긴 것이 0.5)으로 읽어 photo 를 부릅니다. 바탕 그림에 글자가 있거나 상품이 원본과 다르면 draw 를 그 상품만 다시.%s" % (to, " 넷째 칸(gift real)이 있는 상품은 추가 상품을 그린 것이다 — 모양·색·개수·구성이 다르면 \"only\":\"gift\" 로 추가 상품만 다시." if any(map(os.path.isfile, real)) else "")


def photo(run, data) -> str:
    """바탕 그림 위에 추가 상품 하나를 붙인다."""
    def one(job, v):
        no, path = job["item_no"], run.folder(job, "photo")
        if "photo" not in job["todo"] or job["photo"].get("style") != "circle":
            raise Halt(EXIT_USAGE, "지금 붙일 그림이 아닙니다 — todo 를 다시 보세요.")
        base, src, out = (os.path.join(path, n) for n in ("base.jpg", "gift-src.jpg", "photo.jpg"))
        if not os.path.isfile(base):
            raise Halt(EXIT_USAGE, "바탕 그림(base.jpg)이 아직 없습니다 — draw 부터.")
        if "piece" in v:
            gift_cut(run, job, v["piece"], src)
            drop(os.path.join(path, GIFT_REAL), os.path.join(path, "gift-said.json"))
        drop(out)
        px = {}
        for key, file in (("main", base), ("gift", src)):
            box = v.get(key)
            if not (isinstance(box, list) and len(box) == 4 and all(isinstance(n, (int, float)) for n in box) and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
                raise Halt(EXIT_USAGE, "%s 는 [왼쪽,위,오른쪽,아래] 0~1 입니다." % key)
            with Image.open(file) as im:
                px[key] = tuple(round(n * side) for n, side in zip(box, im.size * 2))
        try:
            mtg.compose(base, src, out, goods=mtg._part(base, px["main"]), gift_box=px["gift"])
        except mtg.ThumbError as exc:
            raise Halt(EXIT_USAGE, "%s — gift 네모를 넓히거나 \"piece\":다른 번호로" % exc) from None
        return out
    return say("%s\nphoto.jpg 들을 한 응답에서 함께 크게 열어 box.jpg 에서 본 원본과 견준 뒤(count·shape·size·gift) 본 대로 한 번에:\n  %s put --part photo --eyes '%s' --next" % (
        each(begun_jobs(run, data, "photo"), one), ME, json.dumps({n: dict.fromkeys(("count", "shape", "size", "gift"), "ok|no") for n in data})), wait=True)


def shorts(run, data) -> str:
    """대본 → 목소리 → 영상. 상품 둘을 나란히 만든다."""
    jobs = begun_jobs(run, data, "shorts")
    for job, v in jobs:
        path = run.folder(job, "shorts")
        keep_said(run, job["item_no"], {"shorts": v}, job["todo"])
        write_json(os.path.join(path, "plan.json"), v)
        drop(*(os.path.join(path, f) for f in (*FILES["shorts"], "shots.jpg")))

    def film(job):
        try:
            return run.film(run.folder(job, "shorts")), ""
        except precise_how.ms.Stop as exc:
            return "", str(exc)
    with ThreadPoolExecutor(2) as pool:
        got = {job["item_no"]: r for (job, _), r in zip(jobs, pool.map(film, [job for job, _ in jobs]))}

    def one(job, _):
        done, why = got[job["item_no"]]
        if why:
            raise Halt(EXIT_USAGE, why)
        path = run.folder(job, "shorts")
        return "%s\n  볼 것 %s · %s" % (done, os.path.join(path, "shots.jpg"), os.path.join(path, "cover.jpg"))
    return say("%s\n상품마다 두 그림을 열어 본 뒤 맞으면 put --item-no <번호,번호> --part shorts --look ok --next(둘 다 맞을 때만 함께)." % each(jobs, one), wait=True)


def twin(run, no, files) -> list:
    """이 그림·영상이 다른 상품의 폴더에서 이미 올린 것인가 — 겹쳐 만들다 섞인 것을 앱에 올리기 전에 잡는다. → 이 파일들의 셈값."""
    shas = []
    for f in files:
        with open(f, "rb") as fh:
            shas.append(hashlib.sha256(fh.read()).hexdigest())
    for path in glob.glob(os.path.join(run.root, "*", "*", SENT)):
        other = path.split(os.sep)[-3]
        if other != no and set(shas) & set((read_json(path) or {}).get("sha") or []):
            raise Halt(EXIT_BAD, "올리지 않았습니다 — 상품 %s 에 올린 것과 똑같은 파일입니다. 두 상품이 섞였습니다: %s 의 폴더를 다시 보고 그 상품의 것으로 만드세요." % (other, no))
    return shas


def begin(run, job, part, view) -> tuple:
    """이 일을 시작한다고 앱에 알리고 폴더를 비운다 → (폴더, 다시 만드는 것인가)."""
    no = job["item_no"]
    try:
        run.call("POST", "api/precise/result", {"item_no": no, "part": part, "start": True})
    except Halt as exc:
        if job.get("auto") and exc.code == EXIT_WAIT and not (job.get("pay") or {}).get("paid"):      # 세트권을 못 썼다 — 예약은 만들지 않고 알린다
            raise Halt(EXIT_WAIT, auto_text(run.call("POST", "api/precise/auto", {"stop": str(exc)})["auto"])) from None
        raise
    path = run.folder(job, part)
    again = os.path.exists(os.path.join(path, SENT))
    if again:                                       # 앞서 올린 것을 회원이 다시 만들어 달라고 했다 — 옛 결과를 또 올리지 않게 치운다
        for f in FILES[part] + (SENT, PICKED, "look.json", "plan.json", "photo-gift.jpg", "gift-src.jpg", GIFT_REAL, "base.jpg", os.path.join("pics", "hook1.jpg")):
            if os.path.exists(os.path.join(path, f)):
                os.remove(os.path.join(path, f))
    if part == "shorts":
        old_shorts(run)
        os.makedirs(path, exist_ok=True)
        os.utime(path)
        look(run, path, view)
    write_json(os.path.join(path, BEGUN), {})
    if part == "extra" and os.path.exists(os.path.join(path, SHOWN)):
        os.remove(os.path.join(path, SHOWN))
    return path, again


def upload(run, path) -> str:
    """파일을 조각으로 올리고 결과에 적을 값을 돌려준다. 앱이 이미 받은 조각은 건너뛴다."""
    with open(path, "rb") as fh:
        raw = fh.read()
    sha = hashlib.sha256(raw).hexdigest()
    want = range(0, -(-len(raw) // PIECE))
    have = set(run.call("POST", "api/precise/piece", {"sha": sha})["have"])
    for i in want:
        if i not in have:
            run.call("POST", "api/precise/piece", {"sha": sha, "i": i, "data": base64.b64encode(raw[i * PIECE:(i + 1) * PIECE]).decode()})
    return "piece:" + sha


def _strips(im, wide) -> tuple:
    """옆 사진이나 여백이 딸려 온 가장자리를 뺀 범위 (처음, 끝) — wide 면 가로줄(위·아래), 아니면 세로줄(왼쪽·오른쪽)을 본다.
    한 줄이 통째로 같은 밝은 색인 띠가 있고 그 옆줄에서 사진이 한꺼번에 시작하면 거기가 사진의 끝이다. 상품만 놓인 단색 배경은 한꺼번에 바뀌지 않아 그대로 둔다."""
    small = im.convert("RGB").resize((EDGE_SEE, im.height) if wide else (im.width, EDGE_SEE))
    n, px = im.height if wide else im.width, small.load()
    line = lambda i: [px[k, i] if wide else px[i, k] for k in range(EDGE_SEE)]
    far = lambda a, b, tell=EDGE_TELL: abs(a[0] - b[0]) > tell or abs(a[1] - b[1]) > tell or abs(a[2] - b[2]) > tell      # 픽셀마다 부른다
    band = []                                       # 띠인 줄의 색 | None
    for i in range(n):
        row, mid = line(i), ()
        while len(mid) < 3 and (not mid or mid[-1] >= EDGE_LIGHT):          # 어두운 줄은 첫 색에서 그친다
            mid += (sorted([c[len(mid)] for c in row])[EDGE_SEE // 2],)
        band.append(mid if min(mid) >= EDGE_LIGHT and sum(far(c, mid, EDGE_FLAT) for c in row) <= EDGE_SEE * 0.02 else None)
    start = lambda i, color: sum(far(c, color) for c in line(i)) >= EDGE_SEE * 0.9
    lo, hi = 0, n
    for i in range(n):
        if band[i] is None:
            continue
        near = range(i + 1, min(n, i + 1 + EDGE_BLUR))                  # 사진 경계는 몇 줄에 걸쳐 흐리다
        if i < n // 2 and any(start(k, band[i]) for k in near):
            lo = next(k for k in near if start(k, band[i])) + 1
        near = range(i - 1, max(-1, i - 1 - EDGE_BLUR), -1)
        if i >= n // 2 and hi == n and any(start(k, band[i]) for k in near):
            hi = next(k for k in near if start(k, band[i]))
    return lo, hi


def _body(im) -> tuple:
    """딸려 온 옆 사진과 띠를 뺀 네모 → ((왼쪽,위,오른쪽,아래), 마켓에 올릴 만한 크기와 비율인가)."""
    (top, end), (left, right) = _strips(im, True), _strips(im, False)
    w, h = right - left, end - top
    return (left, top, right, end), max(w, h) >= EXTRA_MIN and min(w, h) * 2 >= max(w, h)


def square(path) -> str:
    """추가 이미지 — 마켓이 받는 정사각 1000px 로 맞춘다. 딸려 온 옆 사진과 띠를 먼저 잘라 내고, 거의 정사각이면 긴 쪽을 조금 덜어 채우고, 아니면 흰 바탕에 앉힌다. 너무 작으면 키워도 흐려 올리지 않는다."""
    with Image.open(path) as im:
        cut, fine = _body(im)
        left, top, w, h = cut[0], cut[1], cut[2] - cut[0], cut[3] - cut[1]
        if not fine:
            raise Halt(EXIT_USAGE, "%s 에서 사진 하나는 %d×%d 입니다 — 긴 변이 %dpx 넘고 짧은 변이 그 절반보다 긴 사진 하나로 다시 자르세요. 그런 컷이 없으면 그 장은 빼세요." % (os.path.basename(path), w, h, EXTRA_MIN))
        if im.size == (EXTRA_SIDE, EXTRA_SIDE) == (w, h) and im.format == "JPEG":
            return path
        if 0 < abs(w - h) <= max(w, h) * EXTRA_TRIM:
            side = min(w, h)
            x, y = left + (w - side) // 2, top + (h - side) // 2
            cut, w, h = (x, y, x + side, y + side), side, side
        out, scale = path[:-4] + "-1000.jpg", EXTRA_SIDE / max(w, h)
        fit, size = Image.new("RGB", (EXTRA_SIDE, EXTRA_SIDE), "white"), (round(w * scale), round(h * scale))
        fit.paste(im.convert("RGB").crop(cut).resize(size, Image.LANCZOS), ((EXTRA_SIDE - size[0]) // 2, (EXTRA_SIDE - size[1]) // 2))
        fit.save(out, "JPEG", quality=92)
    return out


def spelled(rows) -> None:
    """재질 낱말을 잘못 읽었나 — 그림 속 글자를 옮기다 한 글자 틀린 것(폴라플리스 → 폴라폴리스)을 앱에 올리기 전에 잡는다."""
    for r in rows if isinstance(rows, list) else []:
        for word in re.findall(r"[가-힣]{4,}", str(r.get("value") or "")) if isinstance(r, dict) else []:
            near = next((m for m in MATERIALS if len(m) == len(word) and sum(a != b for a, b in zip(m, word)) == 1), None) if word not in MATERIALS else None
            if near:
                raise Halt(EXIT_USAGE, "%s «%s» 는 «%s» 를 잘못 옮긴 것 같습니다 — 상세 그림의 글자를 크게 다시 보고 고친 뒤 올리세요." % (r.get("name"), word, near))


def picked(run, no, path) -> tuple:
    """extra.json 의 조각 번호(또는 {"pic":번호,"crop":[왼쪽,위,오른쪽,아래] 0~1})를 잘라 정사각으로 → (파일들, 뺀 까닭들)."""
    rows, out, off = read_json(os.path.join(path, PICKED)), [], []
    if not isinstance(rows, list) or not rows:
        raise Halt(EXIT_USAGE, "%s 는 [번호, {\"pic\":번호,\"crop\":[0,0,1,0.8]}] 꼴입니다." % PICKED)
    now = run.goods(no)
    at, shown = now["dir"], read_json(os.path.join(path, SHOWN)) or {}
    if shown and shown.get("at") != now.get("at"):
        write_json(os.path.join(path, SHOWN), {"at": now.get("at")})
        raise Halt(EXIT_USAGE, "상세를 새로 받아 조각 번호가 달라졌을 수 있습니다 — 시트를 다시 보고 번호를 고친 뒤 올리세요: %s" % " · ".join(now["sheets"]))
    for row in rows:
        row = row if isinstance(row, dict) else {"pic": row}
        src, box, name = os.path.join(at, "raw", "%s.jpg" % row.get("pic")), row.get("crop") or [0, 0, 1, 1], "%s번" % row.get("pic")
        if len(out) == len(FILES["extra"]):
            break
        if not re.fullmatch(r"\d+", str(row.get("pic"))) or not os.path.isfile(src):
            off.append(name + " 조각이 없음")
            continue
        if not (isinstance(box, list) and len(box) == 4 and all(isinstance(v, (int, float)) for v in box) and 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
            raise Halt(EXIT_USAGE, "%s 의 crop 은 [왼쪽,위,오른쪽,아래] 0~1 입니다." % name)
        to = os.path.join(path, FILES["extra"][len(out)])
        with Image.open(src) as im:
            im.convert("RGB").crop((round(box[0] * im.width), round(box[1] * im.height), round(box[2] * im.width), round(box[3] * im.height))).save(to, "JPEG", quality=95)
        try:
            out.append(square(to))
        except Halt:
            os.remove(to)
            off.append(name + " 이 작거나 길쭉함")
    if not out:
        raise Halt(EXIT_USAGE, "쓸 수 있는 추가 이미지가 없습니다(%s) — 긴 변 %dpx 넘는 다른 조각으로. 정말 없으면 --failed \"추가 이미지로 쓸 사진이 없어요\"" % (" · ".join(off), EXTRA_MIN))
    return out, off


def put_many(run, no, parts, a) -> str:
    """여럿을 차례로 — 하나가 막혀도 나머지는 올리고, 막힌 것을 끝에 알린다."""
    if set(parts) - set(PARTS):
        raise Halt(EXIT_USAGE, "part 는 %s 중에서 적습니다." % "·".join(PARTS))
    check, said, bad = {k: getattr(a, k) for k in ("count", "shape", "size") if getattr(a, k)}, [], None
    wait = False
    if len(parts) == 1:
        return put(run, no, parts[0], check, a.failed, a.gift, a.look)
    if a.failed or set(parts) - {*EASY, "shorts"}:
        raise Halt(EXIT_USAGE, "여럿을 한 번에 올리는 것은 %s·shorts 뿐입니다 — 대표이미지와 배너, --failed 는 하나씩." % "·".join(EASY))
    left = run.job(no)["todo"]
    if not set(parts) & set(left):
        raise Halt(EXIT_USAGE, "지금 할 일이 아닙니다 — 회원이 그새 바꿨거나 이미 올렸습니다. todo 를 다시 보세요.")
    for p in parts:
        if p not in left:
            said.append("%s: 이미 올렸거나 할 일이 아니라 넘어갑니다." % PARTS[p])
            continue
        try:
            got = put(run, no, p, seen=a.look)
            said.append("%s: %s" % (PARTS[p], got))
            wait = wait or getattr(got, "wait", False)
        except Halt as exc:
            if exc.code not in (EXIT_USAGE, EXIT_BAD):
                raise
            said.append("%s: 올리지 못했습니다 — %s" % (PARTS[p], exc))
            bad = exc.code
    if bad:
        raise Halt(bad, "\n".join(said))
    return say("\n".join(said), wait=wait)


def put(run, no, part, check=None, failed="", gift="", seen="") -> str:
    job = run.job(no)
    if part not in job["todo"]:
        raise Halt(EXIT_USAGE, "지금 할 일이 아닙니다 — 회원이 그새 바꿨거나 이미 올렸습니다. todo 를 다시 보세요.")
    body, path, shas = {"item_no": no, "part": part}, run.folder(job, part), []
    if failed:
        body["failed"] = failed
    else:
        files = [os.path.join(path, f) for f in FILES[part]]
        lack = [f for f in NEED.get(part, FILES[part]) if not os.path.isfile(os.path.join(path, f))]
        if lack and not run.made(path, part):
            raise Halt(EXIT_USAGE, "파일이 없습니다: %s (%s)" % (" · ".join(lack), path))
        if part == "photo":
            if not check or set(check) != {"count", "shape", "size"} or job["photo"].get("style") == "circle" and not gift:
                raise Halt(EXIT_USAGE, "그림을 크게 열어 원본과 대조한 결과가 필요합니다:%s\n  gift = 원 안에 보내는 것 하나만 통째로 보이고, 그림 어디에도 글자·옆 물건·얼룩이 없다" % checks(job))
            if gift == "no":                            # 회원에게 보이기 전에 여기서 막는다 — 다시 붙이는 데는 돈이 들지 않는다
                raise Halt(EXIT_USAGE, "올리지 않았습니다 — photo 의 gift 네모나 \"piece\":다른 번호로 다시 붙인 뒤 올리세요. 깨끗한 컷이 없으면 그립니다: %s draw --file '{\"%s\":{\"only\":\"gift\",\"gift\":번호,\"gift_type\":\"영어 이름\"}}'. 추가 상품 사진이 한 장도 없을 때만 --failed \"추가 상품 사진이 없어요\"" % (ME, no))
            with Image.open(files[0]) as im:            # 잘라 맞추지 않는다 — 상품이 잘린다
                if max(im.size) > min(im.size) * (1 + EXTRA_TRIM):
                    raise Halt(EXIT_USAGE, "올리지 않았습니다 — 대표이미지가 정사각이 아닙니다(%d×%d). 판매 페이지에서 위아래나 옆이 빕니다. 정사각 1:1 로 다시 그리세요." % im.size)
        if part in ("shorts", "intro") and seen != "ok":
            raise Halt(EXIT_USAGE, "올리지 않았습니다 — %s 를 열어 만드는 법의 «볼 것»을 본 뒤 --look ok 를 붙이세요. 아니면 고쳐서 다시 만듭니다(두 번까지 — 만드는 법은 %s start --item-no %s --part %s)." % ("shots.jpg 와 cover.jpg" if part == "shorts" else "intro.jpg", ME, no, part))
        if part in ("photo", "shorts", "intro"):
            shas = twin(run, no, [f for f in files if not f.endswith(".json")])
        if part in ("cands", "attrs"):
            data = read_json(files[0])
            if part == "attrs":
                data = {"rows": attr_rows(no, data)}
            elif isinstance(data, list):
                data = {"items": data}
            if not isinstance(data, dict):
                raise Halt(EXIT_USAGE, "%s 를 읽지 못했습니다(JSON)." % files[0])
            spelled(data.get("rows"))
            body.update({k: data[k] for k in ("items", "count", "note", "rows") if k in data})
        elif part == "naming":
            plan = names(run, job, read_json(files[0]))
            body["name"] = plan["final"]
            if plan["category"]:
                note_id(run, no, "category", str(plan["category"][0]))
        elif part == "extra":
            chosen = os.path.isfile(os.path.join(path, PICKED))
            pics, off = picked(run, no, path) if chosen else ([square(f) for f in files if os.path.isfile(f)], [])
            if chosen and seen != "ok":             # 번호만 보고 자른 것이라 올리기 전에 한 번 본다
                from detail_top import draw_sheet
                draw_sheet([(n, Image.open(f).convert("RGB").resize((500, 500))) for n, f in enumerate(pics, 1)], os.path.join(path, EXTRA_LOOK), 500, 2)
                return say("추가 이미지 %d장을 잘랐습니다(아직 올리지 않음%s). %s 를 열어 장마다 상품이 통째로 절반 넘게 차 있는지, 글자·연락처·다른 상품·빗금·빈 바탕이 없는지 보고(하나라도 걸리는 장은 바꾸거나 뺀다)\n  맞으면 %s put --item-no %s --part extra --look ok --next · 아니면 %s 의 번호나 crop 을 고쳐 --look 없이 다시" % (
                    len(pics), " · 뺀 것: " + ", ".join(off) if off else "", os.path.join(path, EXTRA_LOOK), ME, no, PICKED), wait=True)
            body["files"] = [upload(run, f) for f in pics]
        elif part == "shorts":
            told = read_json(files[2]) or {}
            body.update(files=[upload(run, files[0])], cover=upload(run, files[1]), small=upload(run, files[3]), title=told.get("title", ""), color=told.get("color", ""), font_missed=told.get("font_missed", ""))
        else:
            body["files"] = [upload(run, files[0])]
        if part == "photo":
            body["check"] = {k: v == "ok" for k, v in check.items()}
    got = run.call("POST", "api/precise/result", body)
    if part not in got["todo"]:                     # 남아 있으면 앱이 저절로 한 번 더 시킨 것이다 — 회원이 고쳐 달라고 한 것이 아니다
        said_up(run, no, part)
    if not failed:
        write_json(os.path.join(path, SENT), {"at": int(run.clock()), "sha": shas, **({"eyes": dict(check or {}, **({"gift": gift} if gift else {}), **({"look": seen} if seen else {}))} if part in ("photo", "shorts", "intro", "extra") else {})})
    note = "\n  " + clip(run, no) if part == "shorts" and not failed else " 추가 이미지 %d장%s." % (len(body["files"]), " · 뺀 것: " + ", ".join(off) if off else "") if part == "extra" and not failed else ""
    if part == "photo" and not failed and "photo" not in got["todo"]:      # 그림을 올리면 폴더 이름이 바뀐다 — 배너가 쓸 컷을 새 폴더로
        to = run.folder(run.job(no), "photo")
        for name, _ in precise_how.INTRO_FROM:
            if to != path and os.path.isfile(os.path.join(path, name)):
                shutil.copyfile(os.path.join(path, name), os.path.join(to, name))
    if part == "photo" and "photo" in got["todo"]:
        return "올렸습니다. 원본과 달라 한 번 더 그립니다 — todo 를 보세요."
    return "올렸습니다." + (" 회원이 기본을 이어서 해 달라고 했습니다: python3 scripts/nyangamo_set.py start" if got.get("then") == "basic" else " 다음은 todo.") + note


# ---- 쇼츠를 회원의 드라이브에 ---------------------------------------------------
class NoDrive(Exception):
    """드라이브에 정리하지 못했다 — off = 연결이 안 됐다."""

    def __init__(self, why, off=False):
        super().__init__(why)
        self.off = off


def drive_call(*args) -> dict:
    """구글 드라이브 명령 하나 → data. 거절돼도 종료코드 0 일 수 있어 답의 ok 로 가른다."""
    try:
        done = subprocess.run(["gog", "drive", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
        got = json.loads(done.stdout or "{}")
    except FileNotFoundError:
        raise NoDrive("드라이브 도구가 없습니다", off=True) from None
    except subprocess.TimeoutExpired:
        raise NoDrive("드라이브가 답하지 않습니다") from None
    except (OSError, ValueError):
        raise NoDrive("드라이브의 답을 읽지 못했습니다") from None
    if isinstance(got, dict) and got.get("ok") is True:
        return got.get("data") or {}
    code = str(got.get("code") or "") if isinstance(got, dict) else ""
    if code == "skill_not_read":
        raise NoDrive("구글 드라이브 스킬을 먼저 읽은 뒤 위 clip 명령을 한 번 실행하세요")
    raise NoDrive("드라이브가 거절했습니다(%s)" % (code or "까닭 모름"), off=bool(code) and not re.search(CLIP_LATER, code, re.I))


def _made_id(data) -> str:
    """새로 만든 폴더의 번호 — 답이 {id} 거나 {folder:{id}} 거나."""
    found = data.get("id") or next((v["id"] for v in data.values() if isinstance(v, dict) and v.get("id")), "")
    if not found:
        raise NoDrive("새 폴더의 번호를 받지 못했습니다")
    return found


def _drive_folder(run, name, parent="") -> str:
    """그 이름의 폴더 번호 — 없으면 만든다. 이름이 똑같은 폴더만 찾는다(다른 파일은 보지 않는다)."""
    at = ["--parent", parent] if parent else []
    hit = run.gog("ls", *at, "--query", "name = '%s' and mimeType = '%s' and trashed = false" % (name.replace("\\", "").replace("'", "\\'"), FOLDER)).get("files") or []
    return next((f["id"] for f in hit if f.get("name") == name and f.get("mimeType") == FOLDER), "") or _made_id(run.gog("mkdir", name, *at))


def clip(run, no) -> str:
    """영상·커버·글을 «냥아모-클립/<날짜>/<번호_이름>»에 둔다. 이 폴더 안에만 쓰고 지우는 일은 없다. 곁일이라 무엇이 안 돼도 쇼츠와 전송은 그대로 간다."""
    try:
        job = run.job(no)
        shorts = job["shorts"]
        if shorts.get("state") != "ready":
            return "정리할 쇼츠가 없습니다."
        name = (job.get("naming") or {}).get("name") or job.get("name") or job["title"]
        tags = read_json(os.path.join(run.folder(job, "naming"), "names.json")) or {}
        tags = tags[0] if isinstance(tags, list) and tags else tags
        path = os.path.join(run.root, no, "clip")
        os.makedirs(path, exist_ok=True)
        with open(os.path.join(path, "글.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(["제목: %s" % (shorts.get("title") or name), "상품: %s" % name, "태그: %s" % " ".join("#" + re.sub(r"\s+", "", str(t)) for t in (tags.get("tags") if isinstance(tags, dict) else None) or [])]) + "\n")
        files = {"영상.mp4": ("shorts.mp4", "file"), "커버.jpg": ("cover.jpg", "cover")}
        for to, (file, key) in files.items():               # 방금 만든 것이 이 기기에 있으면 그것을, 없으면 앱에서 받는다
            here = os.path.join(run.folder(job, "shorts"), file)
            files[to] = here if os.path.isfile(here) else fetch(run, job, "shorts", shorts[key]) if shorts.get(key) else ""
        files = {**files, "글.txt": os.path.join(path, "글.txt")}
        box = _drive_folder(run, CLIP_ROOT)
        for step in (time.strftime("%Y-%m-%d", time.gmtime(run.clock() + 9 * 3600)), re.sub(r"[^\w가-힣 -]+", " ", "%s_%s" % (no, name)).strip()[:60]):
            box = _drive_folder(run, step, box)
        have = {f.get("name"): f.get("id") for f in run.gog("ls", "--parent", box).get("files") or []}
        for to, src in files.items():
            if src:
                run.gog("upload", src, *(["--replace", have[to]] if have.get(to) else ["--parent", box]), "--name", to)
        folder = box
        state, said = "on", "드라이브 «%s»에 영상·커버·글을 정리했습니다." % CLIP_ROOT
    except NoDrive as exc:
        state, said = "off" if exc.off else "", "드라이브에는 정리하지 못했습니다: %s. 쇼츠는 앱에 있으니 그대로 이어 갑니다(%s clip --item-no %s)." % (exc, ME, no)
    except (Halt, OSError, KeyError, TypeError, ValueError):
        state, said = "", "드라이브 정리를 건너뛰었습니다. 쇼츠는 앱에 있으니 그대로 이어 갑니다."
    if state:
        run.app("POST", "api/precise/clip", {"off": state == "off", **({"item_no": no, "folder": folder} if state == "on" else {})})
    return said


def counted(run, data) -> str:
    """앱에 이미 있는 짝의 메인 상품 개수만 채운다."""
    blank = [{"item_no": d["item_no"]} for d in run.view()["pairs"] if d["stage"] == "count"]
    pair_find.fill_counts({"items": blank}, data)
    run.call("POST", "api/precise/auto", {"counts": data})
    return "메인 상품 개수를 적었습니다 — %d개." % sum(bool(v.get("from")) for v in data.values())


def pairs(run, data, done, path="", count=None) -> str:
    if count is not None:
        pair_find.fill_counts(data, count)
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise Halt(EXIT_USAGE, "짝 파일은 {\"items\":[…]} 입니다.")
    got = {}
    for i in range(0, max(1, len(items)), 5):       # 상세 사진 주소가 길어 다섯씩 나눠 올린다
        got = run.call("POST", "api/precise/pairs", {"items": items[i:i + 5], "done": bool(done and i + 5 >= len(items))})
    if done and path and isinstance(data, dict) and data.get("at"):
        write_json(path, dict(data, sent=True))     # 다음에 찾은 짝과 섞이지 않게
    return "상품결합 %d개를 올렸습니다." % len(items) + (" 아직 모자랍니다 — 다른 메인 상품으로 한 번 더 찾습니다." if got.get("more") else "")


# ---- 마이박스 저장 ---------------------------------------------------------
def fetch(run, job, part, name="") -> str:
    """앱에 있는 그림을 저장에 쓸 파일로 — 작업 폴더가 비었어도(새 채팅) 회원이 확인한 바로 그 그림을 쓴다."""
    name = name or job[part].get("file") or ""
    path = os.path.join(run.root, job["item_no"], name)
    if name and not os.path.isfile(path):
        raw, i, n = b"", 0, 1
        while i < n:
            got = run.call("GET", "api/precise/piece?name=%s&i=%d" % (name, i))
            raw, i, n = raw + base64.b64decode(got["data"]), i + 1, got["n"]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "wb") as fh:
            fh.write(raw)
        os.replace(path + ".tmp", path)
    return path if name else ""


def rule(run, job, biz) -> None:
    """추가 상품을 발주 규칙에 먼저 적는다 — 이것 없이 팔리면 추가 상품이 안 나간다. 못 적으면 저장하지 않는다. 추가 상품 없음이면 전에 고른 추가 상품을 지운다."""
    gift, body = job.get("gift"), {"biz_id": biz, "item_no": job["item_no"]}
    if job["bare"] or not gift:
        run.call("POST", "api/gift/pick-clear", body)
        return
    run.call("POST", "api/gift/pick", {
        **body, "supplier_id": job["supplier_id"], "precise": True, "supply_price": job["price"], "gift_item_no": gift["item_no"], "gift_title": gift["title"],
        "gift_price": gift["price"], "gift_thumb": gift["thumb"], "why": gift["why"], "gift_opt_code": gift.get("opt_code", ""), "gift_opt_name": gift.get("opt_name", ""),
        "gift_opt_count": gift.get("opt_count") or 0})


def raw_name(item) -> str:
    """names.json 에 적힌 상품명 그대로."""
    name = item.get("name") if isinstance(item, dict) else None
    return str(name.get("final_product_name") or "") if isinstance(name, dict) else ""


def names(run, job, item) -> dict:
    """이름·태그·카테고리 한 건을 기본과 같은 검사로 — 회원이 보는 이름과 저장하는 이름이 같게, 만들 때와 저장할 때 같은 검사를 쓴다."""
    no = job["item_no"]
    if isinstance(item, list):
        item = item[0] if len(item) == 1 else {}
    if not isinstance(item, dict) or not item or str(item.get("item_no") or no) != no:
        raise Halt(EXIT_USAGE, "names.json 은 이 상품 한 건이어야 합니다.")
    pool = os.path.join(run.folder(job, "naming"), POOL)
    if not item.get("pool") and os.path.isfile(pool):
        item = dict(item, pool=pool)
    naming, mine = job.get("naming") or {}, raw_name(item)
    was = _ids(run, no).get("named") or {}
    if naming.get("reworded") and mine and was.get("name") != naming["name"]:      # 회원이 고친 이름을 처음 쓴다 — 그때의 names.json 을 짝지어 둔다
        was = {"name": naming["name"], "raw": mine}
        note_id(run, no, "named", was)
    if naming.get("reworded") and mine and was["raw"] == mine:      # 그 뒤에 names.json 을 고쳤으면(막혀서) 그쪽을 쓴다
        item = dict(item, name=dict(item["name"], final_product_name=naming["name"]))
    else:
        naming = {}
    false = promises(naming.get("name") or (item.get("name") or {}).get("final_product_name") if isinstance(item.get("name"), dict) else "", job.get("title"))
    if false:
        raise Halt(EXIT_USAGE, "상품명에 실제로 보내는 것과 다른 수량이 있습니다: %s — 빼고 다시 적으세요(원본 상품명에 있는 구성만 적는다)." % " · ".join(false))
    try:
        return sba.check({"item_no": no}, dict(item, item_no=no), run.client or sba.NyangamoClient(), argparse.Namespace(name_bytes=sba.NAME_BYTES_DEF, words=sba.ask_words(run.app), reworded=bool(naming.get("reworded"))))
    except sba.ItemFail as exc:
        raise Halt(EXIT_BAD, "%s: %s%s" % (exc.stage, exc.reason, "\n  고쳐서 한 번만 더, 또 막히면 %s hold --item-no %s --why \"까닭\"" % (ME, no) if job.get("auto") else "")) from None


def save(run, no, item, apply) -> str:
    view = run.view()
    mine = next((i for g in view["groups"] for i in g["items"] if i["item_no"] == no), None)
    if not mine:
        raise Halt(EXIT_USAGE, "회원이 확인을 마친 상품만 저장합니다 — todo 를 다시 보세요.")
    if mine["saved"]:
        return "이미 저장했습니다. 다음은 todo."
    if apply and view["lock"].get("save"):
        raise Halt(EXIT_WAIT, "스피드고 저장은 아직 잠겨 있습니다 — %s" % view["lock"]["save"])
    job = run.job(no, view)
    item = item or read_json(os.path.join(run.folder(job, "naming"), "names.json"))
    item = item[0] if isinstance(item, list) and len(item) == 1 else item
    plan = names(run, job, item)
    biz = run.account()
    if apply:
        rule(run, job, biz)
    ed = run.editor or sme.Editor()
    try:
        box = sba.add_run(ed, [no], confirm=apply, keyword="")          # 로그인 확인 1회 + 없으면 담기
        ed.login_checked = True
        if box.not_saved or box.requested and not apply:
            raise Halt(EXIT_BAD if apply else EXIT_OK, "마이박스에 담기지 않았습니다." if apply else "미리보기: 아직 마이박스에 없습니다 — --apply 때 담고 저장합니다.")
        html = ed.open_with_login(no)
        sme.remember_form(no, html)                 # 대표이미지는 올리는 순간 바뀐다 — 원본을 먼저 남긴다
        form = sme.values_of(sme.parse_form_fields(html))
        if not plan["category"]:
            sba.need_category(form)
        old = form.get("content", "")
        rows = job["attrs"].get("rows") or [] if job["attrs"]["state"] == "ready" else []
        opts, note = sme.coupang_fill(html, rows)
        pics = (job["extra"].get("files") or [])[:4] if job["extra"]["state"] == "ready" else []
        extra = [ed.upload_extra(no, fetch(run, job, "extra", f)) for f in pics] if apply else []
        body, image = FILM_RE.sub("", INTRO_RE.sub("", old)), None   # 앞서 저장하다 끊겼으면 배너가 이미 있다 — 두 장이 되지 않게
        if apply and not job["bare"]:
            image = ed.upload_thumb(no, fetch(run, job, "photo"))
            if job["intro"].get("file"):
                body = '<p style="text-align:center"><img src="%s" alt="%s"></p>\n' % (ed.upload_extra(no, fetch(run, job, "intro")), INTRO_ALT) + body
        res = sme.run(ed, no, sme.Edits(name=plan["final"], keywords=plan["tags"], ss_category=plan["category"], content=body if body != old else None, image_url=image, extra=extra or None, overrides=opts),
                      confirm=apply, upload_only_file=None, extra_file=None, allow=sba.ALLOW_FIELDS | {"content", "imageUrl[%s]" % no, *sme.EXTRA_FIELDS, *opts})
        if not apply:
            return "미리보기: 바뀔 칸 %s · 추가 이미지 %d장%s (그림은 --apply 때 올립니다)" % (", ".join(c["field"] for c in res.changed) or "없음", len(pics), " · " + note if note else "")
        if res.mismatches or no not in ed.present([no]).present:
            raise Halt(EXIT_BAD, "저장한 값이 스피드고에 그대로 남지 않았습니다: %s" % (", ".join(m["field"] for m in res.mismatches) or "마이박스 목록에 없음"))
    except sba.ItemFail as exc:
        raise Halt(EXIT_BAD, exc.reason) from None
    except sme.SpeedgoError as exc:
        if exc.code != EXIT_AUTH:
            raise Halt(EXIT_BAD, exc.message) from None
        run.signed(False)                           # 금고로 다시 로그인해도 안 된다 — 다음에 시작할 때 맨 앞에서 다시 본다
        if job.get("auto"):
            run.call("POST", "api/precise/auto", {"stop": "도매매 로그인이 풀려 보내지 못했어요. 로그인을 고친 뒤 가공내역에서 다시 보내 주세요"})
        raise Halt(EXIT_AUTH, "%s\n  만든 것은 앱에 그대로 있고 세트권을 또 쓰지 않습니다. 로그인을 고친 뒤 todo 부터 이어 갑니다." % exc.message) from None
    run.call("POST", "api/precise/saved", {"item_no": no, "name": plan["final"], "of": (job.get("naming") or {}).get("name") or ""})
    if (_ids(run, no).get("cp") or {}).get("state") != "none":      # 새로 저장했으니 쿠팡 필수 옵션도 보내기 전에 다시 채운다
        note_id(run, no, "cp", {})
    return "저장했습니다(추가 이미지 %d장%s). 다음은 todo." % (len(pics), (" · " + note if note else "") + ("" if plan["category"] else " · 이름·태그는 네이버 검색 확인 못 함"))


# ---- 속성(전송 뒤) ------------------------------------------------------------
def _shop_no(run, no, market) -> str:
    """그 마켓의 상품번호 — 결과를 적을 때 읽어 둔 것, 없으면 전송 목록에서 지금."""
    kept = (read_json(os.path.join(run.root, no, IDS)) or {}).get(market)
    if kept and not (kept.startswith(no) and len(kept) > len(no) + 7):      # 0.1.17 까지는 도매매 번호가 앞에 붙어 적혔다
        return kept
    try:
        seen = run.listed(market, [no])
        keep_ids(run, market, seen)
        return seen.get("ids", {}).get(no, "")
    except (sme.SpeedgoError, ValueError, OSError):
        return ""


def _known(run) -> tuple:
    path = os.path.join(run.root, "no-such-value.json")
    return path, read_json(path) or {}


def _nothing(run, no, market) -> bool:
    """보냈는데 그 마켓에는 할 일이 없나 — 거기 올라가지 않았거나 넣을 것이 없다. 아직 보내지 않은 상품은 여기서 가리지 않는다(앱이 까닭을 말한다)."""
    return any(i["item_no"] == no and i["state"] in ("sent", "partial", "failed") and not i.get(FILL_BOX[market]) for g in run.view().get("groups") or [] for i in g["items"])


def _sent_with(run, no) -> list:
    """전송에 실어 보낸 쿠팡 속성(필수 옵션) — 윙에서 다시 찾지 않는다."""
    cp = _ids(run, no).get("cp") or {}
    return list(cp.get("put") or {}) if cp.get("state") == "ok" else []


KEY_WHY = {"none": "쿠팡 API 키가 냥허브에 없어요", "expired": "쿠팡 API 키가 만료됐어요", "invalid": "냥허브의 쿠팡 API 키가 맞지 않아요", "ip": "쿠팡에 냥허브 서버 IP 가 등록되지 않았어요"}
KEY_IN = "python3 scripts/speedgo_market_import.py --only coupang"
KEY_DO = {"none": "«주문허브 마켓 연결» 순서로 쿠팡만 한다(실행서 speedgo-setup-coupang.md 의 1~7 → 스피드고 저장 → 동의 한 번 → %s --consent)" % KEY_IN,
          "expired": "실행서 speedgo-setup-coupang.md 의 1~7 로 새 키를 받아 스피드고에 저장하고, 동의를 한 번 받아 %s --replace --consent" % KEY_IN,
          "ip": "실행서 speedgo-setup-coupang.md 의 1 과 4 만 — 냥허브용 IP 203.245.30.175 를 더한다. 키 확인·발급·저장은 하지 않는다"}
KEY_DO["invalid"] = KEY_DO["expired"]
KEY_HOW = """쿠팡 속성: {why}. 앱에 «확인 필요»로 남겼습니다. 윙에서 속성을 손으로 넣지 않습니다.
이 실행의 다른 일을 먼저 끝낸 뒤, 쿠팡 키 세팅으로 이어 간다(회원이 앞에 있을 때): {do}.
   실행서는 speedgo-setup-run.md 와 함께 guides/playbooks 에 있다. 비밀번호·문자 인증·약관 동의는 회원이 직접 한다 — 나오면 멈추고 알린다.
키가 되면 이 상품만 다시: {me} fill --item-no {no} --market coupang --again --next"""


def fill(run, no, market="smartstore", resume=False, again=False) -> str:
    if only_send(run):
        raise Halt(EXIT_WAIT, UNTIL_SENT % no)
    if again:
        run.call("POST", "api/precise/fill", {"item_no": no, "again": True, "market": market})
    if _nothing(run, no, market):
        return "%s: 그 마켓에 올라가지 않았거나 넣을 것이 없습니다 — 적지 않아도 됩니다. 다음은 todo." % FILL_SAY[market]
    if market == "coupang" and run.napped:          # 앞 상품에서 이미 기다렸다 — 한 명령이 피클의 상한(5분)을 넘지 않게 여기서 끊는다
        return say("앞 상품에서 쿠팡을 기다렸습니다. 이어서: %s fill --item-no %s --market coupang%s --next" % (ME, no, " --resume" if resume else ""), wait=True)
    got = run.call("POST", "api/precise/fill", {"item_no": no, "market": market, "start": True, **({"resume": True} if resume else {})})
    cp, shop, cat = market == "coupang", _shop_no(run, no, market), _ids(run, no).get("category", "")
    seen, sent_ = _known(run)[1], [cop._flat(n) for n in _sent_with(run, no)] if cp else []
    boxes = kept_forms(run, [cat]).get(cat) if cat and not cp else None
    note_id(run, no, "asked-" + market, [[r["name"], r["value"]] for r in got["attrs"]])
    went = [r["name"] for r in got["attrs"] if cop._flat(r["name"]) in sent_]
    fit = [r["name"] for r in mf.fits(boxes, got["attrs"])[0]]      # 양식을 알면 없는 칸·없는 값은 화면에서 찾지 않는다
    lack = [r["name"] for r in got["attrs"] if r["name"] not in went and (r["name"] not in fit or cat and "|".join((market, cat, r["name"], r["value"])) in seen)]      # 이 카테고리의 목록에 없다고 앞서 확인한 값
    want = [r for r in got["attrs"] if r["name"] not in lack + went]
    if not want and shop:              # 넣을 것이 하나도 없다 — 판매자센터를 열지 않는다
        run.call("POST", "api/precise/fill", {"item_no": no, "market": market, "product_no": shop, "attrs": went, "skip": {n: NO_BOX if boxes == [] else NOT_THERE for n in lack}})
        return "%s: 판매자센터를 열지 않고 적었습니다(%s)." % (FILL_SAY[market], " / ".join(filter(None, ["전송에 실어 보냄: " + " · ".join(went) if went else "", (NO_BOX if boxes == [] else NOT_THERE) + ": " + " · ".join(lack) if lack else ""])))
    skip = "".join(' --skip "%s=%s"' % (n, NOT_THERE) for n in lack)
    done = "%s filled --item-no %s%s" % (ME, no, " --market coupang" if cp else "")
    if not cp:
        return fill_store(run, no, shop, want, done, skip)
    if shop and got.get("gate"):                    # 쿠팡 창구가 열려 있으면 브라우저 없이. 아니면(창구를 모르는 앞 판 앱도) 윙으로
        def nap(sec):
            run.napped += sec
            run.nap(sec)
        what, told = coupang_attrs.put(run.app, no, shop, want, nap)
        fill_ = {"item_no": no, "market": market}
        if what == "done":
            note_id(run, no, "cp-done", {"at": int(run.clock()), "sent": told.get("sent") or [], **(told.get("kept") or {})})      # 넣은 값까지 — 뒤에 윙을 열지 않고 견준다
            run.call("POST", "api/precise/fill", {**fill_, "product_no": shop, "attrs": went + told["attrs"], "skip": {**dict.fromkeys(lack, NOT_THERE), **told["skip"]}})
            return "쿠팡 속성: 윙을 열지 않고 넣었습니다(%s%s)." % ("넣음: " + (" · ".join(told["attrs"]) or "없음"), " / 비움: " + " · ".join("%s(%s)" % kv for kv in told["skip"].items()) if told["skip"] else "")
        if what == "later":
            state = run.call("POST", "api/precise/fill", {**fill_, "later": True, "wait": max(60, min(1800, int(told)))})["state"]
            return "쿠팡 속성: 쿠팡이 아직 심사 중입니다%s." % (" — 앱에 «확인 필요»로 남습니다" if state == "check" else " — 뒤에 다시 합니다")
        if what == "key":                           # 본인 쿠팡 키가 있어야 쓴다 — 윙에서 더듬지 않는다
            run.call("POST", "api/precise/fill", {**fill_, "why": KEY_WHY.get(told, KEY_WHY["none"])})
            return say(KEY_HOW.format(why=KEY_WHY.get(told, KEY_WHY["none"]), do=KEY_DO.get(told, KEY_DO["none"]), me=ME, no=no), wait=True)
        if what == "failed":
            run.call("POST", "api/precise/fill", {**fill_, "why": told})
            return "쿠팡 속성: 넣지 못했습니다 — %s. 앱에 «확인 필요»로 남습니다." % told
    rows = "\n".join("     %s = %s (%s)" % (r["name"], r["value"], r["from"]) for r in want)
    try:
        codes = run.wing()
    except (sme.SpeedgoError, ValueError, OSError):
        codes = []
    if not codes or not shop:                       # 어느 사업자인지 맞대 볼 값이 없으면 열지 않는다 — 다른 사업자의 상품을 고치거나, 있는 상품을 «없음»으로 적게 된다
        return say("%s 읽지 못했습니다. 잠시 뒤 같은 명령을 한 번 더, 그래도 이러면 %s --failed \"%s 확인하지 못했어요\" --next" % (("쿠팡 업체코드를 스피드고 설정에서", done, "쿠팡 계정을") if not codes else ("쿠팡 상품번호를 전송 목록에서", done, "쿠팡 상품번호를")), wait=True)
    steps = ["사업자 확인 — 피클 브라우저로 %s 를 열고(상품을 찾지 않아도 바로 열린다) 이 JS 를 실행한다(읽기만). ok 일 때만 다음으로 간다. 다른 사업자의 윙에서는 있는 상품도 없다고 나온다.\n%s\n"
             "     unread → %s 을 열어 오른쪽 위 업체 이름을 누르고 한 번 더. 그래도면 --failed · login·other 면 %s" % (ssf.WING_EDIT % shop, ssf.wing_js(codes, run.clock), ssf.WING, relogin("coupang")),
             "상품명이 «%s» 이거나 판매자상품코드가 «%s||» 로 시작하는지 본다. 둘 다 아니면 닫고 --failed. 공지·안내 팝업은 닫기만 한다." % (got["name"], no),
             "ok 인데 상품이 없거나 심사 중이라 고칠 수 없으면 이 상품만 미룬다: %s --later --next (30분 뒤 다시). «다운로드 할 수 없는 이미지»로 승인반려됐으면 상품이미지에서 «이미지 URL주소로 일괄등록»으로 같은 그림 주소를 대표·추가이미지에 다시 넣는다(첫 옵션이 빠지면 그 줄은 «이미지 URL 입력»으로)." % done,
             "검색옵션(검색필터) — 아래 이름의 칸만 연다. 목록은 칸을 눌러야 나오므로 칸마다 펼치기 → 똑같은 값 누르기 두 번으로 끝내고, 다른 칸은 펼쳐 보지 않는다. 자료는 다시 찾거나 열지 않는다(값은 여기 적힌 것이 전부다). 비어 있는 칸만, 똑같은 값이 목록에 있을 때만. 없으면 비우고 --skip \"이름=%s\". 직접 적는 칸은 아래 값의 단위와 형식이 그 칸과 분명히 맞을 때만 그대로 적는다. 상품의 옵션을 가르는 칸(고르는 색상·사이즈)은 고치지 않는다. 다 고른 뒤 들어간 값을 읽기만 하는 JS 한 번으로 한꺼번에 본다.\n" % NOT_THERE + rows,
             "다른 칸(상품명·가격·옵션·상세)은 건드리지 않고 «수정 및 검수 요청» 한 번. 넣을 것도 다시 넣을 그림도 없으면 저장하지 않는다.",
             "같은 주소를 다시 열어 들어간 것만 적는다: %s --product-no %s%s%s --next" % (done, shop, " --attrs 이름,이름 [--skip \"이름=까닭\"]" if want else "", skip)]
    return say("\n".join("%d. %s" % (i, s) for i, s in enumerate(steps, 1)) + "\n못 넣으면: %s --failed \"회원에게 보일 까닭 한 줄\" --next — 되풀이하지 않는다(1의 확인이 ok 였으면 --mine 도 붙인다)" % done, wait=True)


def fill_store(run, no, shop, want, done, skip) -> str:
    """스마트스토어 — JS 는 읽고 무엇을 고를지 말한다. 고르고 누르는 것은 브라우저 도구로, 저장은 saving 이 허락한 한 번만."""
    slug = (read_json(os.path.join(run.root, no, IDS)) or {}).get("shop", "")
    try:
        mine = {"slug": slug} if slug else run.store()
    except (sme.SpeedgoError, ValueError, OSError):
        mine = {}
    if not shop or not (mine.get("slug") or mine.get("ids")):
        return say("%s 읽지 못했습니다. 잠시 뒤 같은 명령을 한 번 더, 그래도 이러면 %s --failed \"%s 확인하지 못했어요\" --next" % (("마켓상품번호를", done, "스마트스토어 상품번호를") if not shop else ("어느 스토어인지", done, "어느 스토어인지")), wait=True)
    steps = ["상품 확인 — 피클 브라우저로 %s 를 열고(새로 열 탭은 이 하나) 이 JS 를 실행한다(읽기만). state 가 ok 일 때만 다음으로. stop 은 why 로 --failed. login·other 면 %s\n%s" % (
                 ssf.product_url(shop), relogin("smartstore"), ssf.product_js(mine, run.clock, no))]
    steps.append("속성 — 답의 edit 주소를 열고 이 JS 를 실행한다(읽기만).\n%s\n"
         "     wait → 3초 뒤 다시(세 번까지, 그래도면 --failed) · popup → [닫기]·[나중에]만 누르고 다시(KC·인증·동의 창의 확인은 누르지 않는다. 닫을 수 없으면 --failed) · more → «속성 더 입력하기»를 누르고 다시\n"
         "     s 에서 pick 인 이름만 아래 값으로 브라우저 도구에서 한 번에 이어서 고른다. 비슷한 값으로 바꾸지 않는다. «직접 적는 칸»은 아래 값의 단위와 형식이 분명히 맞을 때만 그대로 적는다. ready 면 고를 것이 없다. box 가 true 면 그 속성 창의 [저장](폼에 넣기만 한다)을 누르고 다음으로%s" % (ssf.form_js(want), "".join("\n     %s = %s (%s)" % (r["name"], r["value"], r["from"]) for r in want)))
    steps += ["고르거나 적은 것이 있을 때만 %s fill --item-no %s --save → 종료코드 0 이면 [저장하기] 한 번. «상품속성 미입력 확인»이 뜨면 [다음에 할래요]. 고른 것이 없으면 저장하지 않는다." % (ME, no),
              "edit 주소를 새로고침해 2의 JS 를 다시 실행하고 그 답을 그대로 --seen 에 붙인다(pick 이 남아 있으면 덜 뜬 화면일 수 있어 3초 뒤 한 번 더 · more 면 «속성 더 입력하기»를 누르고 다시 읽은 것): %s --product-no %s --seen '<답>'%s --next" % (done, shop, skip)]
    return say("\n".join("%d. %s" % (i, s) for i, s in enumerate(steps, 1)) + "\n못 넣으면: %s --failed \"스마트스토어 2단계 인증이 필요해요\"처럼 까닭 한 줄 --next — 되풀이하지 않는다(1의 확인이 ok 였으면 --mine 도 붙인다)" % done, wait=True)


def saving(run, no) -> str:
    """스마트스토어 [저장하기]를 눌러도 되나 — 상품마다 하루 한 번. 누르기 «전에» 적는다."""
    at = (read_json(os.path.join(run.root, no, IDS)) or {}).get("saved", 0)
    if run.clock() - at < 86400:
        raise Halt(EXIT_USAGE, "이 상품의 [저장하기]는 이미 한 번 눌렀습니다 — 다시 누르지 말고, 수정 화면을 새로고침해 읽은 답을 그대로 filled --seen 으로 적으세요.")
    note_id(run, no, "saved", int(run.clock()))
    return "지금 [저장하기]를 한 번만 누르세요. 확인을 묻는 창이 KC·인증·동의면 닫고 --failed. 누른 뒤에는 새로고침해 다시 읽은 것만 적습니다."


def filled(run, a) -> str:
    skip, put_ = dict((s.split("=", 1) + [""])[:2] for s in a.skip), [n.strip() for n in (a.attrs or "").split(",") if n.strip()]
    if a.seen:
        try:
            more, why = ssf.told(given(a.seen))
        except ValueError as exc:
            raise Halt(EXIT_USAGE, "%s — more 면 «속성 더 입력하기»를 누르고, 아니면 새로고침한 화면에서 속성 JS 를 다시 읽어 붙이세요." % exc) from None
        put_, skip = put_ + more, {**why, **skip}
    if _nothing(run, a.item_no, a.market):
        return "%s: 그 마켓에 올라가지 않았거나 적을 것이 없습니다. 다음은 todo." % FILL_SAY[a.market]
    lack = {n for n, why in skip.items() if NOT_THERE in why}
    noted = _ids(run, a.item_no)
    rows, cat = [r for r in noted.get("asked-" + a.market) or [] if r[0] in lack], noted.get("category")
    if a.market == "coupang":
        sent_ = [cop._flat(n) for n in _sent_with(run, a.item_no)]
        put_ += [r[0] for r in noted.get("asked-coupang") or [] if cop._flat(r[0]) in sent_ and r[0] not in put_]
    elif cat and any(why == NO_BOX for why in skip.values()) and not kept_forms(run, [cat]).get(cat):      # 화면이 «칸이 없는 카테고리»라고 했다 — 다음 상품부터 찾지 않는다
        run.app("POST", "api/precise/form", {"cat": cat, "rows": []})
    body = {"item_no": a.item_no, "market": a.market, **({"why": a.failed} if a.failed else {"later": True} if a.later else {
        "product_no": a.product_no or "", "attrs": put_, "skip": skip})}
    got = run.call("POST", "api/precise/fill", body)
    if not a.failed or a.mine:                      # 이 사업자로 들어가 있는 것을 봤다
        signed_in(run, a.market)
    if rows and cat:                                # 같은 카테고리의 다음 상품에서는 이 값을 찾으러 열지 않는다
        path, seen = _known(run)
        write_json(path, dict(list({**seen, **{"|".join((a.market, cat, *r)): 1 for r in rows}}.items())[-500:]))
    return "적었습니다%s. 다음은 todo." % {"done": "", "want": " — 심사가 끝난 뒤 다시 합니다"}.get(got["state"], " — 앱에 «확인 필요»로 남습니다")


# ---- 적힌 결과를 스피드고 목록과 맞춰 보기 ------------------------------------
def fix(run, no, markets, why) -> str:
    """잘못 «올라감»으로 적힌 마켓을 실패로. 목록을 못 읽거나 정말 올라가 있으면 고치지 않는다 — 고친 뒤 다시 보내면 두 번 올라간다."""
    if not markets or set(markets) - set(sc.MARKETS):
        raise Halt(EXIT_USAGE, "--market 은 %s 중에서 적습니다." % "·".join(sc.MARKETS))
    run.account()
    for m in markets:
        try:
            live = run.listed(m, [no])["live"]
        except (sme.SpeedgoError, ValueError) as exc:
            raise Halt(getattr(exc, "code", EXIT_BAD), "%s 전송 목록을 읽지 못해 고치지 않았습니다: %s" % (m, exc)) from None
        if no in live:
            raise Halt(EXIT_BAD, "%s 에는 실제로 올라가 있습니다 — 고치지 않았습니다." % m)
    got = run.call("POST", "api/precise/sent", {"item_nos": [no], "fix": True, "markets": {m: {"ok": False, "note": why} for m in markets}})
    now = next(i for g in got["groups"] for i in g["items"] if i["item_no"] == no)
    return "고쳤습니다: %s — %s · 다시 보내기 부탁 %s" % (no, " · ".join("%s %s" % (m["label"], "올라감" if m["ok"] else "안 올라감") for m in now["markets"]), "있음" if now["ask"] else "없음")


def proven(run, rows) -> str:
    """«올라감»이라고 적으려는데 실패 줄만 있으면 멈춘다(«이미 등록된 상품입니다»는 올라갔다는 뜻이 아니다). 쿠팡 옵션 거절은 한 번 채워 다시 보낸 뒤에 적는다. 목록을 못 읽었으면 그 말을 돌려준다."""
    said, unread, seen = {}, [], {}
    for r in rows:
        for m, v in r["markets"].items():
            if m in sc.MARKETS and isinstance(v, dict) and (v.get("ok") is True or m == "coupang"):
                said.setdefault(m, []).extend((n, v) for n in r["item_nos"])
    for m, told in said.items():
        try:
            seen[m] = run.listed(m, [n for n, _ in told])
        except (sme.SpeedgoError, ValueError):
            unread.append(m)
            continue
        wrong = [n for n, v in told if v.get("ok") is True and n in seen[m]["failed"]]
        if wrong:
            raise Halt(EXIT_BAD, "적지 않았습니다 — %s 에는 %s 의 실패 줄만 있고 올라간 줄이 없습니다. ok:false 와 그 줄의 까닭으로 고쳐 다시 적으세요." % (m, " ".join(wrong)))
        if m == "coupang" and (blind := [n for n, v in told if v.get("ok") is True and not (seen[m].get("ids") or {}).get(n)]):
            raise Halt(EXIT_BAD, "적지 않았습니다 — 쿠팡 전송 목록에서 %s 의 쿠팡 상품번호를 확인하지 못했습니다. 1분 뒤 같은 명령을 다시, 그래도면 ok:false 와 note \"%s\" 로 적습니다. 다시 보내지 않습니다." % (" ".join(blind), NO_NUMBER))
        keep_ids(run, m, seen[m])
        for r in rows:
            for n in r["item_nos"] if len(r["item_nos"]) == 1 and isinstance(r["markets"].get(m), dict) and r["markets"][m].get("ok") is True else []:
                r["markets"][m].update({k: x for k, x in real_price({}, m, n, seen[m]).items() if k == "price"})
    for no, v in said.get("coupang", []):
        refused = no in seen["coupang"].get("options", {}) if "coupang" in seen else OPTION_SAID in str(v.get("note") or "")
        if v.get("ok") is not True and refused and not v.get("fixed") and not cop.tried(no) and (_ids(run, no).get("cp") or {}).get("state") != "ok":
            raise Halt(EXIT_BAD, option_text(run, no) + "\n  → 쿠팡 결과만 고쳐 같은 sent 를 다시. 채울 수 없다고 하면(종료코드 5) 결과의 coupang 에 \"fixed\":true 를 넣고 다시 적습니다.")
    unread = [m for m in unread if any(v.get("ok") is True for _, v in said[m])]
    return " %s 는 전송 목록을 읽지 못해 맞춰 보지 못했습니다." % "·".join(unread) if unread else ""


def option_text(run, no) -> str:
    job = run.job(no)
    said = cp_values(run, job)
    sets = "".join(" --set " + shlex.quote("%s=%s" % kv) for kv in said.items())
    count = "" if cop.NUM_RE.search(job["title"]) and not any("수량" in k for k in said) else " --count %d" % job["count"]["n"]      # 이름에 개수가 있으면 하나로 치지 않고 «수량» 값을 묻게 한다
    return ("아직 적지 않았습니다 — 쿠팡 옵션 거절은 채워서 한 번 다시 보냅니다: %s\n  python3 scripts/coupang_options.py --item-no %s%s%s --apply → 찍는 순서대로 한 번 재전송" % (no, no, count, sets))


def keep_ids(run, market, seen) -> None:
    """마켓상품번호를 적어 둔다 — 속성을 넣을 때 전송 목록을 다시 열지 않는다."""
    for no, one in (seen.get("ids") or {}).items():
        note_id(run, no, market, one)
    for no, slug in (seen.get("shops") or {}).items():
        note_id(run, no, "shop", slug)


def note_id(run, no, key, value) -> None:
    path = os.path.join(run.root, no, IDS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    write_json(path, {**(read_json(path) or {}), key: value})


def real_price(b, m, no, seen) -> dict:
    """전송 목록에 찍힌 실제 판매가 — AI 가 읽거나 셈하지 않는다. 못 읽었으면 {}."""
    one = (seen.get("prices") or {}).get(no)
    return {"price": one["price"], "sent": one} if one else {}


def price_told(run, b, rows) -> str:
    """보낸 마켓마다 «실제 판매가 = 템플릿으로 셈한 값»인지 — 회원에게 전할 글. 다르면 까닭도."""
    ship = {i["item_no"]: i.get("ship") for g in run.view()["groups"] for i in g["items"]}
    out, off = [], []
    for r in rows:
        no, cells = r["item_nos"][0], []
        for m, v in r["markets"].items():
            if not v.get("ok"):
                continue
            label, one, want = tpl.sap.BY_KEY[m]["label"], v.get("sent"), b["group"]["markets"][m]
            if not one:
                cells.append(label + " 못 읽음")
                continue
            if not str(want.get("title") or "").startswith(tpl.sap.OURS):      # 회원 템플릿은 100원 올림·수수료를 따로 둘 수 있어 셈하지 않는다
                cells.append("%s %s원(회원 템플릿)" % (label, format(one["price"], ",")))
                continue
            calc = tpl.sale_price(want, one["cost"], ship.get(no))
            cells.append("%s %s원%s" % (label, format(one["price"], ","), "" if calc == one["price"] else "(배송비를 몰라 맞춰 보지 못함)" if calc is None else "(셈 %s원)" % format(calc, ",")))
            if calc is not None and calc != one["price"]:
                diff = [say_ for k, say_, w in (("rate", "배수", want["rate"]), ("op_rate", "옵션 요율", want["rate"]), ("add", "추가금", want["add_price"]), ("discount", "할인", want["discount"])) if one.get(k) is not None and float(one[k]) != float(w)]
                off.append("%s %s: 셈 %s원, 실제 %s원 — %s" % (no, label, format(calc, ","), format(one["price"], ","), "%s 값이 템플릿과 다름" % "·".join(diff) if diff else "배송비가 앱이 아는 값과 다르거나 마켓에서 값이 바뀜"))
        if cells:
            out.append("  %s 판매가: %s" % (no, " · ".join(cells)))
    return "\n".join((["실제 판매가(전송 목록에서 읽음 — 보고에는 이 숫자를 그대로 옮기고 다른 값을 셈해 적지 않는다):"] + out if out else [])
                     + (["🔴 셈한 값과 다른 판매가 — 고치지 말고 회원에게 이 줄을 그대로 알립니다:"] + ["  " + x for x in off] if off else []))


def read_sent(run, b, why) -> list:
    """전송 목록에서 읽은 마켓별 결과 [{item_nos, markets}] — 다 나올 때까지 잠깐 기다린다. 덜 나왔으면 Halt. why = {마켓: 까닭} 목록에 끝내 없는 마켓."""
    if not run.pressed(b):
        raise Halt(EXIT_USAGE, "이 묶음은 아직 전송 단추를 누르지 않았습니다.\n" + batch_text(run, b))
    run.account()                                   # 그새 사업자를 바꿨으면 다른 계정의 목록을 읽게 된다
    since, got, left, stuck = os.path.getmtime(run.mark(b)), {n: {} for n in b["item_nos"]}, {}, []
    late = lambda: run.clock() - since > STALE
    for again in range(READ_TIMES, -1, -1):
        left = {}
        for m in b["group"]["markets"]:
            nos = [n for n in b["item_nos"] if m not in got[n]]
            if not nos:
                continue
            try:
                seen = run.listed(m, nos)
            except (sme.SpeedgoError, ValueError) as exc:
                raise Halt(EXIT_AUTH if getattr(exc, "code", 0) == EXIT_AUTH else EXIT_NETWORK, "%s 전송 목록을 읽지 못했습니다: %s — 전송 단추를 누르지 말고 같은 명령을 다시 하세요." % (m, exc)) from None
            keep_ids(run, m, seen)
            for n in nos:
                stale = m in (b.get("old") or {}).get(n, []) and not (m in why and late()) or m == "coupang" and cop.tried(n) and cop.fresh(n)      # 누르기 전부터 있던 실패 줄은 이번 결과가 아니다
                stuck += ["%s %s" % (m, n)] if stale and n in seen["failed"] and not again else []
                if n in seen["live"] and m == "coupang" and not (seen.get("ids") or {}).get(n):      # 쿠팡 상품번호를 못 봤으면 올라갔다고 적지 않는다
                    if late():
                        got[n][m] = {"ok": False, "note": NO_NUMBER}
                    else:
                        left.setdefault(m, []).append(n)
                elif n in seen["live"]:
                    got[n][m] = {"ok": True, **real_price(b, m, n, seen)}
                elif n in seen["failed"] and not stale:
                    if m == "coupang" and n in seen.get("options", {}) and not cop.tried(n) and m not in why and (_ids(run, n).get("cp") or {}).get("state") != "ok":      # 다 채워 보냈는데도 거절된 것은 같은 값을 또 보내지 않는다
                        raise Halt(EXIT_BAD, option_text(run, n) + " → 이 명령(%s sent --batch %s --read --next)을 다시. 채울 수 없다고 하면(종료코드 5) --why \"coupang=거절된 까닭\" 을 붙입니다." % (ME, b["id"]))
                    got[n][m] = {"ok": False, "note": seen.get("notes", {}).get(n) or why.get(m) or "까닭을 못 읽음"}
                elif m in why and late():
                    got[n][m] = {"ok": False, "note": why[m]}
                else:
                    left.setdefault(m, []).append(n)
        if not left:
            break
        if again:
            run.nap(READ_GAP)
    if not left:
        return [{"item_nos": [n], "markets": v} for n, v in got.items()]
    if not any(got.values()) and not stuck and late():
        raise Halt(EXIT_BAD, "전송 목록 어디에도 이 묶음이 없습니다. 전송 단추를 누르지 못한 것이 확실하면 %s sent --batch %s --not-sent --next, 모르겠으면 멈추고 회원에게 알립니다. ⛔ 단추를 다시 누르지 않습니다." % (ME, b["id"]))
    raise Halt(EXIT_WAIT, "아직 결과가 안 나온 마켓: %s — 1분 뒤 %s sent --batch %s --read --next. 누르고 5분이 지나도 그대로면 --why \"마켓=결과를 못 받음\" 을 붙입니다.%s ⛔ 단추를 다시 누르지 않습니다." % (
        " · ".join("%s(%s)" % (m, " ".join(v)) for m, v in left.items()), ME, b["id"], " 보내기 전부터 있던 실패 줄만 보입니다(%s) — 단추를 누르지 못한 것이 확실하면 --not-sent." % " · ".join(stuck) if stuck else ""))


# ---- 보내기 ----------------------------------------------------------------
def supply(run, gid, only, biz) -> str:
    """보내기 직전에 스피드고의 지금 공급가를 읽어 앱 값과 맞춘다. 바뀌었으면 «!»로 시작하는 글 — 단계(템플릿)가 달라질 수 있어 여기서 멈춘다."""
    nos = [i["item_no"] for g in run.view()["groups"] if g["id"] == gid for i in g["items"] if i["ask"] and (not only or i["item_no"] in only)]
    if not nos:
        return ""
    ed = run.editor or sme.Editor()
    try:
        ed.ensure_login()
        now, why = ed.supply(nos)
    except sme.SpeedgoError as exc:
        raise Halt(EXIT_AUTH if exc.code == EXIT_AUTH else EXIT_NETWORK, "지금 공급가를 읽지 못했습니다: %s — 보내지 않았습니다." % exc.message) from None
    lost = [n for n in nos if n not in now]
    miss = "지금 공급가를 확인하지 못한 상품: %s (%s) — 판매가는 스피드고가 지금 공급가로 셈합니다" % (" ".join(lost), why) if lost else ""      # 화면 모양이 바뀐 것뿐이면 막지 않는다
    changed = run.call("POST", "api/curation/supply", {"items": [{"item_no": n, "price": p} for n, p in now.items()]})["changed"] if now else []
    if not changed:
        return miss
    view = run.view()
    for c in changed:
        rule(run, run.job(c["item_no"], view), biz)          # 발주 규칙에 적은 공급가도 같이
    return "!공급가가 바뀌어 판매가를 다시 셈했습니다(아직 보내지 않았습니다): %s\n  speedgo-send.md 1(템플릿 준비)부터 다시 — 묶음이 달라졌을 수 있습니다." % " · ".join(
        "%s %s원 → %s원" % (c["item_no"], format(c["before"] or 0, ","), format(c["price"], ",")) for c in changed)


def only_send(run, until="") -> bool:
    """«전송까지만» — brief·auto·todo 에 --until sent 로 적으면 하루 동안 todo 도 fill 도 속성을 넣지 않는다. 말로 멈추라고 하면 이어서 도는 명령이 지나친다(12-28). --until all 이 푼다."""
    path = os.path.join(run.root, "until.json")
    if until:
        write_json(path, {"at": run.clock(), "until": until})
    have = read_json(path) or {}
    return have.get("until") == "sent" and run.clock() - have.get("at", 0) < 86400


UNTIL_SENT = "전송까지만 하기로 했습니다 — %s 속성은 넣지 않았고, 여기서 멈춥니다. 이 글을 그대로 보고하세요."


def kept_out(run, markets=None) -> list:
    """이번 실행에서 보내지 않을 마켓 — brief·auto·todo 에 --without 으로 적으면 하루 동안 모든 보내기에 붙는다."""
    path = os.path.join(run.root, "without.json")
    if markets:
        if set(markets) - set(sc.MARKETS):
            raise Halt(EXIT_USAGE, "--without 은 %s 중에서 적습니다." % "·".join(sc.MARKETS))
        write_json(path, {"at": run.clock(), "markets": markets})
    have = read_json(path) or {}
    return have.get("markets") or [] if run.clock() - have.get("at", 0) < 86400 else []


def already(run, gid, only, without) -> tuple:
    """보내기 전의 전송 목록 → (보낼 번호, {번호: [실패 줄이 남아 있는 마켓]}, {번호: [이미 올라가 있는 마켓]}). 앞의 줄을 이번 결과로 읽거나 같은 상품을 두 번 올리지 않게."""
    view, old, twice = run.view(), {}, {}
    group = next((g for g in view["groups"] if g["id"] == gid), None)
    items = [i for i in (group or {}).get("items", []) if i["ask"] and i["saved"] and i["state"] in ("wait", "failed", "partial") and (not only or i["item_no"] in only)]
    for m in [m["market"] for m in (group or {}).get("markets", []) if m["market"] not in without]:
        nos = [i["item_no"] for i in items if not any(x["market"] == m and x["ok"] for x in i.get("markets") or [])]
        if not nos:
            continue
        try:
            seen = run.listed(m, nos)
        except (sme.SpeedgoError, ValueError) as exc:
            raise Halt(EXIT_AUTH if getattr(exc, "code", 0) == EXIT_AUTH else EXIT_NETWORK, "%s 전송 목록을 읽지 못해 보내지 않았습니다: %s — 같은 명령을 다시 하세요." % (m, exc)) from None
        for n in seen["failed"]:
            old.setdefault(n, []).append(m)
        for n in seen["live"]:
            twice.setdefault(n, []).append(m)
    for n in twice:
        if run.job(n, view).get("auto"):            # 예약은 물어볼 사람이 없다 — 그 상품만 남기고 나머지를 보낸다
            run.call("POST", "api/precise/auto", {"hold": n, "why": "스피드고에 이미 올라가 있는 상품이에요"})
    return [i["item_no"] for i in items if i["item_no"] not in twice] if twice else only, old, twice


def send(run, gid, only=None, without=None) -> str:
    """only = 이 상품번호들만(없으면 묶음에서 보낼 것 모두) · without = 이번에 보내지 않을 마켓."""
    for b in run.batches():
        return "앞 묶음이 아직 끝나지 않았습니다.\n" + batch_text(run, b)
    biz = run.account()
    note = supply(run, gid, only, biz)
    if note.startswith("!"):
        return say(note[1:], wait=True)
    without = [m.strip() for w in without or [] for m in w.split(",") if m.strip()] or kept_out(run)
    only, old, twice = already(run, gid, only, without)
    if twice:
        note = "\n".join(filter(None, [note, "스피드고에 이미 올라가 있어 보내지 않은 상품(다시 보내면 두 번 올라갑니다): " + " · ".join("%s(%s)" % (n, ",".join(m)) for n, m in twice.items())]))
        if not only:
            raise Halt(EXIT_BAD, note)
    if "coupang" not in without:
        view = run.view()
        ask = options_ready(run, [i["item_no"] for g in view["groups"] if g["id"] == gid and any(m["market"] == "coupang" for m in g["markets"]) for i in g["items"]
                                  if i["ask"] and i["saved"] and "coupang" not in i["skip"] and "coupang" in (i.get("only") or ["coupang"]) and (not only or i["item_no"] in only) and not any(m["market"] == "coupang" and m["ok"] for m in i["markets"])], view)
        if ask:
            return say("\n".join(filter(None, [note, ask])), wait=True)
    got = run.call("POST", "api/precise/send", {"id": gid, **({"item_nos": only} if only else {}), **({"without": without} if without else {})})
    stamp = "%d" % (run.clock() * 1000)
    for i, b in enumerate(got["batches"], 1):
        run.keep({"id": "%s-%d" % (stamp, i), "item_nos": b["item_nos"], "group": b["group"], "tries": 0, "old": {n: old[n] for n in b["item_nos"] if old.get(n)}})
    out = [note] if note else []
    if got["unsaved"]:
        out.append("마이박스에 저장하지 않아 뺀 상품: " + " ".join(got["unsaved"]))
    if got["recheck"]:
        out.append("앞서 보내고 결과를 못 받아 뺀 상품: %s — 스피드고 전송 목록에서 먼저 확인합니다" % " ".join(got["recheck"]))
    out += ["이번에 빼고 보내는 마켓: %s — %s" % (h["label"], h["why"]) for h in got["held"]]
    left = run.batches()
    return say("\n".join(out + [batch_text(run, left[0]) if left else "보낼 상품이 없습니다."]), wait=bool(left))


def window(run, b, pick) -> str:
    """전송 창에서 할 일 — 계정 읽기 → (고르기) → 값 읽기 → press. 확인표는 찍을 때마다 새로 만든다 — 누르기 직전의 것만 쓴다."""
    b["who"], group = who.ticket(run.clock), tpl.read_group(b["group"])
    run.keep(b)
    return "%s\n바로 %s press --batch %s --who <답> --who <답> --window '<창에서 읽은 답 그대로>'" % (tpl.window_steps(group, b["who"], pick), ME, b["id"])


def relog_text(bid) -> str:
    """브라우저의 스피드고가 다른 계정일 때 — 문서를 찾지 않고 이 글만 보고 맞춘다."""
    now = login_sets.load()["now"] or login_sets.BASE
    return ("전송 단추를 누르지 말고 차례로:\n  1) 전송 창을 닫고 %s/ 와 https://domeme.domeggook.com/ 에서 [로그아웃]\n  2) https://domeme.domeggook.com/main/member/mem_formLogin.php 에서 금고 «%s»·«%s» 로 한 번 로그인(브라우저가 채운 옛 아이디를 쓰지 않는다. 인증번호·보안문자면 회원에게)\n"
            "  3) %s/ 를 한 번 연 뒤 %s todo → 찍히는 대로 전송 창을 처음부터") % (who.DEFAULT_SPEEDGO, login_sets.name("DOMEGGOOK_ID", now), login_sets.name("DOMEGGOOK_PW", now), who.DEFAULT_SPEEDGO, ME)


def press(run, bid, window_, said=()) -> str:
    b = run.batch(bid)
    if run.pressed(b):
        raise Halt(EXIT_USAGE, "이 묶음의 전송 단추는 이미 한 번 눌렀습니다 — 다시 누르지 않습니다.\n" + batch_text(run, b))
    bad = tpl.check_window(tpl.read_group(b["group"]), window_)
    if bad:
        b["tries"] += 1
        run.keep(b)
        why = " · ".join("%s %s" % (x["market"], x["reason"]) for x in bad)
        if b["tries"] < PRESS_TRIES:
            raise Halt(EXIT_BAD, "전송 창이 맞지 않습니다: %s — 누르지 말고 창을 닫고 처음부터 한 번만 다시 하세요." % why)
        off = [x["market"] for x in bad]
        if all(x["reason"] in PRICE_BAD for x in bad) and set(off) < set(b["group"]["markets"]):      # 값이 다른 마켓만 빼고 나머지는 보낸다
            b.setdefault("held", {}).update({x["market"]: x["reason"] for x in bad})
            b["group"]["markets"] = {k: m for k, m in b["group"]["markets"].items() if k not in off}
            run.keep(b)
            raise Halt(EXIT_BAD, "판매가 값이 또 달라 이 마켓은 보내지 않습니다: %s — 사용자에게 이 줄을 그대로 알립니다. 아직 누르지 마세요.\n창은 그대로 두고 %s 의 체크만 끕니다. 그다음 아래를 한 번 읽는다(다른 마켓의 값이 틀리면 그것도 빼고, 다른 것이 틀리면 이 묶음은 보내지 않는다).\n%s" % (
                " · ".join("%s(%s)" % (tpl.sap.BY_KEY[x["market"]]["label"], PRICE_BAD[x["reason"]]) for x in bad), " ".join(tpl.BOXES[m] for m in off), window(run, b, False)))
        settle(run, b, {"item_nos": b["item_nos"], "reason": bad[0]["reason"]})
        raise Halt(EXIT_BAD, "전송 창이 또 맞지 않아 이 묶음은 보내지 않았습니다: %s — 창을 닫고 todo 를 보세요." % why)
    run.account()                                   # 그새 계정을 바꿨으면 여기서 멈춘다
    tick = b.pop("who", None)
    run.keep(b)
    try:
        reason = who.why(who.look(said, tick), tick, run.mine(), run.clock)
    except tpl.SpeedgoError as exc:
        raise Halt(EXIT_AUTH, "금고 계정의 스피드고를 읽지 못해 맞대 볼 수 없습니다: %s — 전송 단추를 누르지 않습니다." % exc.message) from None
    if reason and b.get("refused") and not (reason == "who_unread" and tick and b.get("blind", 0) < 1):      # 로그인을 한 번 맞춘 뒤에도(또는 새로 읽지 않고 또 넣어) 거절됐다 — 세 번째는 없다. 새로 읽다 덜 읽힌 것은 한 번 더 읽는다
        settle(run, b, {"item_nos": b["item_nos"], "reason": who.WHY[reason]})
        raise Halt(EXIT_WAIT, "%s — 두 번 거절돼 이 묶음은 보내지 않고 닫았습니다. 여기서 멈춥니다: 로그인을 더 바꾸거나 다시 보내지 말고, 전송 창을 닫고 이 글을 회원에게 그대로 알립니다. 회원이 확인한 뒤 앱의 가공내역에서 [보내기]를 누르면 다시 보냅니다." % who.WHY[reason])
    if reason == "who_unread" and b.get("blind", 0) < 1:      # 확인표가 오래됐거나 덜 읽혔다 — 창과 고른 템플릿은 그대로라 읽기만 다시 한다
        b["blind"] = b.get("blind", 0) + 1
        raise Halt(EXIT_BAD, "아직 누르지 마세요 — 계정 확인이 오래됐거나 덜 읽혔습니다. 고른 템플릿은 그대로 두고 아래만 다시 한다(확인은 5분 동안만 쓴다).\n%s" % window(run, b, False))
    if reason:                                      # 묶음은 그대로 둔다 — 로그인을 맞춘 뒤 이어서 보낸다(한 번만)
        b.update(refused=1, blind=0)
        run.keep(b)
        raise Halt(EXIT_AUTH, "%s. 🔴 읽은 답을 고치거나 셈해서 다시 넣지 않습니다 — 이 확인표는 버렸습니다. 아래대로 로그인을 한 번 맞춰 화면을 새로 읽고, 그래도 거절되면 멈추고 이 글을 회원에게 그대로 알립니다. %s\n  그만두려면 %s sent --batch %s --not-sent" % (who.WHY[reason], relog_text(b["id"]), ME, bid))
    state = {i["item_no"]: i["state"] for g in run.view()["groups"] for i in g["items"]}
    if any(state.get(n) != "sending" for n in b["item_nos"]):       # 너무 오래 걸렸거나 다른 채팅이 끝냈다
        raise Halt(EXIT_USAGE, "앱이 이 묶음을 더는 «보내는 중»으로 보지 않습니다 — 누르지 말고 %s sent --batch %s --not-sent 뒤 다시 보내세요." % (ME, bid))
    run.call("POST", "api/precise/send-ok", {})     # 냥허브가 그새 보내기를 멈췄으면 누르지 않는다
    try:                                            # 누르기 «전에» 적는다 — 누르고 끊기면 «눌렀나?»를 알 수 없다
        os.close(os.open(run.mark(b), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        raise Halt(EXIT_USAGE, "이 묶음의 전송 단추는 이미 한 번 눌렀습니다 — 다시 누르지 않습니다.") from None
    return "맞습니다. 지금 전송 단추를 한 번만 누르세요 — 상품 %s · 창의 [스피드고전송] 한 번 → 뜨는 확인 창은 browser_dialog {\"accept\": true}\n  누른 뒤 바로 %s sent --batch %s --read --next (명령이 100초까지 기다리며 읽는다 — 전송 목록을 열어 보지 않는다)" % (" ".join(b["item_nos"]), ME, bid)


def settle(run, b, *bodies) -> None:
    """결과를 앱에 적고 이 묶음을 닫는다. 적힌 뒤 답만 못 받았던 것이면 그대로 닫는다."""
    held = {m: {"ok": False, "note": why} for m, why in (b.get("held") or {}).items()}
    for body in bodies:
        if held and body.get("markets"):
            body = dict(body, markets={**{m: dict(v, note=PRICE_HELD % PRICE_BAD[v["note"]]) for m, v in held.items()}, **body["markets"]})
        nos = [n for n in body["item_nos"] if n not in b.get("told", [])]
        if not nos:
            continue
        try:
            run.call("POST", "api/precise/sent", dict(body, item_nos=nos))
        except Halt as exc:
            state = {i["item_no"]: i["state"] for g in run.view()["groups"] for i in g["items"]} if exc.code == EXIT_USAGE and b.get("id") else {}
            if not state or any(state.get(n) in ("sending", "unknown") for n in nos):
                raise
        b.setdefault("told", []).extend(nos)
        if b.get("id"):
            run.keep(b)
    if b.get("id"):
        b["done"] = True
        run.keep(b)


def sent(run, bid, nos, data, not_sent, read=False, why=()) -> str:
    b = run.batch(bid) if bid else {"item_nos": nos}
    if read:
        if not bid:
            raise Halt(EXIT_USAGE, "--read 는 --batch 와 함께 씁니다.")
        rows = read_sent(run, b, dict((w.split("=", 1) + [""])[:2] for w in why))
        prices = price_told(run, b, rows)
        settle(run, b, *[dict(r, markets={m: {k: x for k, x in v.items() if k != "sent"} for m, v in r["markets"].items()}) for r in rows])
        return "결과를 읽어 적었습니다.\n" + (prices + "\n" if prices else "") + "\n".join("  %s: %s" % (r["item_nos"][0], " · ".join(m + (" 올라감" if v["ok"] else " 안 올라감(%s)" % v["note"][:60]) for m, v in r["markets"].items())) for r in rows) + "".join("\n  %s: 보내지 않음(%s)" % (m, PRICE_HELD % PRICE_BAD[w]) for m, w in (b.get("held") or {}).items())
    if not_sent:
        settle(run, b, {"item_nos": b["item_nos"], "reason": "보내지 않았어요"})
        return "«보내지 않음»으로 적었습니다. 다음은 todo."
    rows = data if isinstance(data, list) else [data]
    if not all(isinstance(r, dict) and isinstance(r.get("markets"), dict) and r["markets"] for r in rows):
        raise Halt(EXIT_USAGE, "결과 파일은 {\"markets\":{\"smartstore\":{\"ok\":true}, …}} 이거나 그 목록입니다.")
    rows = [dict(item_nos=[str(n) for n in r.get("item_nos") or b["item_nos"]], markets={m: {k: x for k, x in v.items() if k != "price"} if isinstance(v, dict) else v for m, v in r["markets"].items()}) for r in rows]      # 판매가는 손으로 적은 것을 받지 않는다
    told = [n for r in rows for n in r["item_nos"]]
    if sorted(told) != sorted(b["item_nos"]):
        raise Halt(EXIT_USAGE, "결과가 이 묶음의 상품과 맞지 않습니다 — 상품마다 한 번씩 있어야 합니다: %s" % " ".join(b["item_nos"]))
    note = proven(run, rows)
    settle(run, b, *rows)
    return "결과를 적었습니다.%s 다음은 todo." % note


# ---- 명령 ------------------------------------------------------------------
def _parser():
    ap = argparse.ArgumentParser(description="정밀모드 진행")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("brief", "todo", "auto"):
        p = sub.add_parser(name)
        p.add_argument("--without", action="append")
        p.add_argument("--until", choices=("sent", "all"), default="")
    sub.choices["todo"].add_argument("--leg", choices=tuple(LEGS), default="")
    b = sub.choices["brief"]
    b.add_argument("--begin", action="store_true")
    b.add_argument("--sets", type=int, default=0)
    b.add_argument("--leg", choices=tuple(LEGS), default="")
    p.add_argument("--sets", type=int, default=0)          # auto — 이번에는 이만큼만(끝나면 오늘 예약도 끝)
    p = sub.add_parser("signin")
    p.add_argument("--market", required=True, choices=("smartstore", "coupang"))
    p.add_argument("--state", required=True, choices=("login", "other"))
    p.add_argument("--again", action="store_true")
    p = sub.add_parser("store")
    p.add_argument("--state", choices=ssf.STATES, default="")
    sub.add_parser("spent")
    p = sub.add_parser("options")
    p.add_argument("--item-no", required=True)
    p.add_argument("--set", action="append", default=[])
    p.add_argument("--from", dest="src", default="")
    p.add_argument("--none", action="store_true")
    for name in ("search", "form", "write", "photo", "shorts"):
        sub.add_parser(name).add_argument("--file", required=True)
    p = sub.add_parser("draw")
    g = p.add_mutually_exclusive_group(required=True)
    for name in ("file", "got", "own"):
        g.add_argument("--" + name, default="")
    p = sub.add_parser("intro")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--file", default="")
    g.add_argument("--item-no", default="")
    p = sub.add_parser("hold")
    p.add_argument("--item-no", required=True)
    p.add_argument("--why", required=True)
    sub.add_parser("clip").add_argument("--item-no", required=True)
    sub.add_parser("ready")
    sub.add_parser("kit").add_argument("--item-no", required=True)
    p = sub.add_parser("start")
    p.add_argument("--item-no", required=True)
    p.add_argument("--part", required=True, choices=list(PARTS))
    p = sub.add_parser("put")
    p.add_argument("--item-no", default="")
    p.add_argument("--part", required=True)
    p.add_argument("--eyes", default="")
    p.add_argument("--look", choices=("ok", "no"), default="")
    for name in ("count", "shape", "size", "gift"):
        p.add_argument("--" + name, choices=("ok", "no"))
    p.add_argument("--failed", default="")
    p = sub.add_parser("pairs")
    p.add_argument("--file")
    p.add_argument("--count")
    p.add_argument("--done", action="store_true")
    p = sub.add_parser("save")
    p.add_argument("--item-no", required=True)
    p.add_argument("--file")
    p.add_argument("--apply", action="store_true")
    p = sub.add_parser("fix")
    p.add_argument("--item-no", required=True)
    p.add_argument("--market", required=True)
    p.add_argument("--why", required=True)
    for name in ("fill", "filled"):
        p = sub.add_parser(name)
        p.add_argument("--item-no", required=True)
        p.add_argument("--market", choices=list(FILL_BOX), default="smartstore")
        p.add_argument("--save", action="store_true")
        p.add_argument("--resume", action="store_true")      # 쿠팡 — 넣다가 끊긴 것을 이어서
        p.add_argument("--again", action="store_true")       # «확인 필요»로 남은 그 마켓을 다시
    p.add_argument("--later", action="store_true")
    p.add_argument("--product-no")
    p.add_argument("--attrs")
    p.add_argument("--seen", default="")
    p.add_argument("--skip", action="append", default=[])
    p.add_argument("--failed", default="")
    p.add_argument("--mine", action="store_true")
    p = sub.add_parser("send")
    p.add_argument("--id", required=True)
    p.add_argument("--item-no", action="append")
    p.add_argument("--without", action="append")
    p = sub.add_parser("window")
    p.add_argument("--batch", required=True)
    p.add_argument("--pick", action="store_true")
    p = sub.add_parser("press")
    p.add_argument("--batch", required=True)
    p.add_argument("--window", required=True)
    p.add_argument("--who", action="append", default=[])
    p = sub.add_parser("sent")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--batch")
    g.add_argument("--nos")
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--file")
    g.add_argument("--read", action="store_true")
    g.add_argument("--not-sent", action="store_true")
    p.add_argument("--why", action="append", default=[])
    for p in sub.choices.values():
        p.add_argument("--next", action="store_true")
    return ap


def _load(path):
    data = given(path)
    if data is None:
        raise Halt(EXIT_USAGE, "%s 를 읽지 못했습니다(JSON)." % str(path)[:80])
    return data


def numbers(text) -> list:
    return list(dict.fromkeys(n.strip() for n in text.split(",") if n.strip()))


def finding(run) -> str:
    """짝 찾기의 첫 화면까지 이어서 — 새로 볼 메인 상품이 없으면 빈 목록으로 닫는 법을 알린다."""
    try:
        return say(run.find(), wait=True)
    except Halt as exc:
        return say("%s\n  더 볼 것이 없으면 %s pairs --file '{\"items\":[]}' --done --next" % (exc, ME), wait=True)


def command(run, a) -> str:
    if a.cmd in ("todo", "auto", "brief") and a.without:
        kept_out(run, [m.strip() for w in a.without for m in w.split(",") if m.strip()])
    if a.cmd in ("todo", "auto", "brief") and a.until:
        only_send(run, a.until)
    if a.cmd == "brief":
        return say(brief(run, a.begin, a.leg, a.sets), wait=True)
    if a.cmd == "todo":
        if a.leg:
            leg(run, a.leg)
        return todo(run)
    if a.cmd == "auto":
        return auto(run, a.sets)
    if a.cmd == "signin":
        return signin(run, a.market, a.state, a.again)
    if a.cmd == "store":
        return store(run, a.state)
    if a.cmd == "spent":
        return spent(run)
    if a.cmd in ("search", "form"):
        return {"search": searched, "form": form}[a.cmd](run, sys.stdin.read() if a.file == "-" else a.file)
    if a.cmd == "options":
        return options(run, a.item_no, a.set, a.src, a.none)
    if a.cmd in ("write", "photo", "shorts"):
        return {"write": write, "photo": photo, "shorts": shorts}[a.cmd](run, _load(a.file))
    if a.cmd == "draw":
        return draw(run, _load(a.file) if a.file else None, a.got, a.own)
    if a.cmd == "intro":
        return intro(run, _load(a.file) if a.file else {}, numbers(a.item_no))
    if a.cmd == "hold":
        run.call("POST", "api/precise/auto", {"hold": a.item_no, "why": a.why})
        return "보류했습니다. 다음은 todo."
    if a.cmd == "clip":
        return clip(run, a.item_no)
    if a.cmd == "start":
        return start(run, a.item_no, a.part)
    if a.cmd == "kit":
        return kit(run, numbers(a.item_no))
    if a.cmd == "put":
        nos, parts = numbers(a.item_no), [p.strip() for p in a.part.split(",") if p.strip()]
        if a.eyes:                                  # 대표이미지 여럿 — 본 결과는 상품마다 따로 적는다
            seen = _load(a.eyes)
            if parts != ["photo"] or not isinstance(seen, dict) or not all(isinstance(v, dict) and v and set(v) <= {"count", "shape", "size", "gift"} and set(v.values()) <= {"ok", "no"} for v in seen.values()):
                raise Halt(EXIT_USAGE, "--eyes 는 --part photo 와 함께 {\"번호\":{\"count\":\"ok\",\"shape\":\"ok\",\"size\":\"ok\",\"gift\":\"ok\"}} — 값은 본 대로 ok 나 no.")
            view = run.view()
            return each([(run.job(n, view), v) for n, v in seen.items()], lambda job, v: put_many(run, job["item_no"], parts, argparse.Namespace(failed="", look="", **{k: v.get(k) for k in ("count", "shape", "size")}, gift=v.get("gift") or "")))
        if not nos:
            raise Halt(EXIT_USAGE, "--item-no 가 필요합니다.")
        if len(nos) == 1:
            return put_many(run, nos[0], parts, a)
        if a.failed or "photo" in parts:            # 눈으로 견준 결과와 까닭은 상품마다 다르다
            raise Halt(EXIT_USAGE, "대표이미지와 --failed 는 상품마다 따로 올립니다.")
        view = run.view()
        return each([(run.job(n, view), None) for n in nos], lambda job, _: put_many(run, job["item_no"], parts, a))
    if a.cmd == "fill":
        return saving(run, a.item_no) if a.save else fill(run, a.item_no, a.market, a.resume, a.again)
    if a.cmd == "filled":
        return filled(run, a)
    if a.cmd == "pairs":
        if not a.file:
            if not a.count:
                raise Halt(EXIT_USAGE, "--file(지은 짝)이나 --count(메인 상품 개수)를 적으세요.")
            return counted(run, _load(a.count))
        return pairs(run, _load(a.file), a.done, a.file if os.path.isfile(a.file) else "", _load(a.count) if a.count else None)
    if a.cmd == "window":
        b = run.batch(a.batch)
        return window(run, b, a.pick)
    with only_one(run):
        if a.cmd == "ready":
            run.account()
            if run.view()["lock"].get("market"):
                raise Halt(EXIT_WAIT, "마켓 전송은 아직 잠겨 있습니다.")
            try:
                return run.tools()[1]
            except tpl.SpeedgoError as exc:
                raise Halt(EXIT_AUTH if exc.code == EXIT_AUTH else EXIT_BAD, "템플릿을 준비하지 못했습니다: %s" % exc.message) from None
        if a.cmd == "fix":
            return fix(run, a.item_no, [m.strip() for m in a.market.split(",") if m.strip()], a.why)
        if a.cmd == "save":
            return save(run, a.item_no, _load(a.file) if a.file else None, a.apply)
        if a.cmd == "send":
            return send(run, a.id, a.item_no, a.without)
        if a.cmd == "press":
            return press(run, a.batch, _load(a.window), a.who)
        return sent(run, a.batch, [n for n in (a.nos or "").split(",") if n], _load(a.file) if a.file else None, a.not_sent, a.read, a.why)


def follow(run, began, first=()) -> None:
    """끝낸 뒤 볼 것이 없는 일을 이어서 — 눈으로 볼 것·브라우저로 할 것이 나오거나 시간이 차면 다음 명령을 찍고 멈춘다."""
    done = {tuple(first)}                           # 방금 한 명령을 바로 되풀이하지 않는다
    while True:
        said = todo(run)                            # 할 일이 없거나 기다릴 때는 Halt — 그 글이 끝이다
        if not said.act or said.act in done or run.clock() - began > NEXT_FOR:
            print(login_sets.shown(str(said)))
            return
        done.add(said.act)
        try:
            got = finding(run) if said.act[0] == "find" else command(run, _parser().parse_args(list(said.act)))
        except Halt as exc:
            raise Halt(exc.code, said.split("\n")[0] + "\n" + str(exc)) from None
        print(login_sets.shown(str(got)), flush=True)
        if getattr(got, "wait", False):
            return


def jot(run, began, a, code) -> None:
    """명령마다 걸린 시간 — 다음에 줄일 곳을 어림이 아니라 기록으로 정한다. 이틀이 지난 것은 버린다."""
    path = os.path.join(run.root, "spent.json")
    try:
        old = [r for r in read_json(path) or [] if began - r[0] < 2 * 86400][-600:]
        write_json(path, old + [[int(began), a.cmd, getattr(a, "part", "") or "", getattr(a, "item_no", "") if isinstance(getattr(a, "item_no", ""), str) else "", round(run.clock() - began, 1), code]])
    except (OSError, TypeError, ValueError):
        pass


def spent(run) -> str:
    """마지막으로 시작한 뒤의 명령 수·시간과 눈 검수 기록."""
    rows = read_json(os.path.join(run.root, "spent.json")) or []
    rows = rows[max([i for i, r in enumerate(rows) if r[1] == "auto"], default=0):]
    if not rows:
        return "기록이 없습니다."
    by = {}
    for r in rows:
        one = by.setdefault(" ".join(filter(None, r[1:3])), [0, 0.0, 0])
        one[0], one[1], one[2] = one[0] + 1, one[1] + r[4], one[2] + (r[5] not in (EXIT_OK, EXIT_WAIT))
    out = ["precise_run 명령 %d번 · 명령이 돈 시간 %.0f초 · 처음부터 끝까지 %.0f분" % (len(rows), sum(r[4] for r in rows), (rows[-1][0] + rows[-1][4] - rows[0][0]) / 60)]
    out += ["  %s: %d번 · %.0f초%s" % (k, n, s, " · 막힘 %d" % bad if bad else "") for k, (n, s, bad) in sorted(by.items(), key=lambda kv: -kv[1][1])]
    out.append("  차례(명령이 끝난 때 · 그 앞에서 읽고 쓰고 기다린 초):")
    last = rows[0][0]
    for r in rows:
        out.append("    %s %s %s · 앞 %.0f초 · 명령 %.0f초" % (time.strftime("%H:%M:%S", time.localtime(r[0] + r[4])), " ".join(filter(None, r[1:3])), r[3], max(0, r[0] - last), r[4]))
        last = r[0] + r[4]
    for path in sorted(glob.glob(os.path.join(run.root, "*", "*", SENT))):
        got, (no, part) = read_json(path) or {}, path.split(os.sep)[-3:-1]
        if got.get("at", 0) >= rows[0][0]:
            out.append("  %s %s %s%s" % (time.strftime("%H:%M:%S", time.localtime(got["at"])), no, PARTS.get(part.split("-")[0], part), " · 눈 검수 " + " ".join("%s=%s" % kv for kv in got["eyes"].items()) if got.get("eyes") else ""))
    return "\n".join(out)


def main(argv=None, run=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    began = None
    try:
        run = run or Run()
        began = run.clock()
        said = command(run, args)
        if args.cmd != "spent":
            jot(run, began, args, EXIT_OK)
        print(login_sets.shown(str(said)), flush=True)
        if args.next and args.cmd not in ("window", "press") and not getattr(said, "wait", False):      # 누르기 직전에 다른 글을 덧붙이지 않는다
            follow(run, began, [w for w in (sys.argv[1:] if argv is None else argv) if w != "--next"])
        return EXIT_OK
    except Halt as exc:
        if began is not None:
            jot(run, began, args, exc.code)
        print(login_sets.shown(str(exc)))
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
