#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 마이박스 «상품 수정 저장» HTTP 스크립트 (브라우저 없이).

용도
- 「상세페이지편집」 팝업(`popup_editProduct.php`)에서 하는 일 — 상품명·키워드 10개·카테고리·
  대표이미지·상세내용 저장 — 을 브라우저 없이 HTTP 로 처리한다.
- 지금까지 브라우저로 상품 1건당 4~6분 걸리던 병목을 줄이는 것이 목적이다.
  (느린 원인은 화면 렌더·CKEditor·스크롤·ref 갱신이지 서버가 아니다. 서버 계약만 알면 왕복 3~5회다.)

이 스크립트가 아는 «실제» 엔드포인트 (브라우저로 실측·확인)
1. 수정 팝업 열기
   GET  {speedgo}/popup_market/popup_editProduct.php?itemNo=<상품번호>&b2bStatus=0&pagenum=&pageLimit=20
        폼: <form id="mkForm" method="post" enctype="multipart/form-data"
                   action="https://speedgo.domeggook.com/mybox/mb_handleIng.php">
        현재 값이 그대로 렌더되므로, 이 HTML 을 «기준 상태»로 읽고 바꿀 값만 덮어쓴다.
        스마트스토어기준 카테고리 스위치(`#myonoffswitch_1`, name=onoffswitch1, value="on")는
        checked 속성 없이 JS 로 켜진다 — 페이지 안 `categoryseller = {"cateId":"..."}` 의
        cateId 가 비어 있지 않으면 켜진다(그 JS 가 그대로 그렇게 한다). 이 스크립트도 같은 규칙을 쓴다.
2. 대표이미지 업로드 (화면의 「이미지직접첨부」 드래그 업로드 = layui upload)
   POST {speedgo}/ajax/ajax_cdn_upload.php?mode=upload&itemNo=<상품번호>
        multipart/form-data, 파일 필드 이름 «file» (layui upload 기본값 field:"file")
        → JSON {"status":"done","imgLink":"https://...jpg","msg":"..."}
        화면은 이 imgLink 를 `#imageUrl_<상품번호>` (name=imageUrl[<상품번호>]) 에 넣고 저장한다.
        ⚠️ **업로드 자체가 그 상품의 «대표이미지»를 서버에 바로 바꾼다**(실측: 업로드 직후
        수정 화면을 다시 열면 imageUrl 이 새 주소이고, 저장을 보내지 않아도 그대로다). 그래서
        `--upload-only`·`--image-file` 로 미리보기만 해도 대표이미지가 바뀐다는 것을 알고 써야 한다.
        (그래서 save 의 «바뀐 필드» 목록에는 imageUrl 이 안 나온다 — 이미 서버 값이 같기 때문)
3. 추가이미지 업로드 (화면의 `images_upload()`, 최대 4장)
   POST {speedgo}/ajax/ajax_template_cdnupload.php?templateNo=<상품번호>
        multipart/form-data, 파일 필드 이름 «image»
        → 위와 같은 {"status":"done","imgLink":...} 형태. 화면은 imgLink 만 모아 두고
          저장 시에는 그 주소를 file1~file4(hidden)에 넣어 보낸다(`updateHiddenInputs()`) — Edits.extra 가 같은 일을 한다.
4. 저장 (= 화면 「저장」 버튼 → `sendForm()` 마지막 줄 `$("#mkForm").submit()`)
   POST {speedgo}/mybox/mb_handleIng.php
        multipart/form-data, mode=editProduct + 폼의 모든 필드
        성공하면 `alert("저장되었습니다")` + 페이지 재로딩(마이박스 목록).
   폼 필드 전체(실측 48개, 중복 이름 포함):
        mode=editProduct · itemNo
        categoryVal(스마트스토어 카테고리 코드) · ogcategoryVal("01_21_03_00_00")
        keywordVal   = URL 인코딩된 JSON 배열  %5B%22키워드1%22%2C...%5D
        ogkeywordVal = URL 인코딩된 JSON 객체  %7B%22kw%22%3A%5B...%5D%7D
        sort1..sort5 (1~5단계분류 코드, 예 "01_00_00_00_00")
        onoffswitch1(두 번: 스마트스토어 스위치 value="on", 상품명 전송제외 value="1")
        ssCateVal · ssCateName("패션잡화>지갑>머니클립")
        onoffswitch2(대표이미지 전송제외) · itemName · imageUrl[<상품번호>]
        file(hidden 아님·파일입력) · file1..file4 · keyword_input_0..9
        brands · coupangIdentityGtin/Mpn/AllowedUIDTypes/UidRequired
        manufactur · models · onoffswitch3(옵션 전송제외) · optionImages
        optName[00], optionFile_00, optName[01], optionFile_01 · onoffswitch4(상세 전송제외)
        content(상세 HTML, textarea)
   * 대표이미지 파일 자체는 이 POST 에 실리지 않는다. 2번에서 받은 CDN 주소가 imageUrl[...] 로 들어간다.

지키는 선
- 기본이 `--dry-run`(미리보기)이다. 실제 저장은 `--confirm` 을 줘야 한다.
- 저장 전에 «무엇이 어떻게 바뀌는지» 를 필드 단위로 출력하고, 바뀌는 값이 없으면 아무것도 보내지 않는다.
- 한 번에 상품 1건만 다룬다(여러 건은 호출을 나눈다 — 사고 반경을 좁힌다).
- `mode` 는 `editProduct` 상수 하나뿐이다. 전송(`sendItem`)·결제·삭제 mode 는 코드에 없다.
- 저장 뒤 같은 팝업을 다시 읽어 «서버에 실제로 반영됐는지» 확인하고, 안 됐으면 종료코드 7 로 알린다.
- 팝업은 마이박스에 없는 상품도 값을 보여 준다 → `--confirm` 은 «담기(없을 때만) → 업로드·저장 → 팝업 값 확인 →
  마이박스 목록 확인» 순서로 돌고, 담지 못하거나 끝에 목록에 없으면 종료코드 6(저장 완료 신호도 안 보낸다).
  미리보기는 담지 않고 «담을 상품 N건»만 알린다. 마이박스에 없는 상품은 `--confirm` 없이 이미지를 올리지 않는다.
- 비밀번호는 stdout·로그·예외문·결과 JSON 어디에도 쓰지 않는다.
- `--image-file` 로 올린 이미지는 CDN 에 남는다(상품 정보는 바뀌지 않는다). 업로드만 시험하려면 `--upload-only`.

자격증명·세션 (speedgo_mybox_delete.py 와 «같은 로그인 함수» 를 그대로 쓴다)
- 로그인은 도매매 4단계(`mem_formLogin.php` → `mem_ing.php` → `js_login.php` → `ajax_login.php`
  POST `mode=login&arr[...]`)이며 `Speedgo.login()` 하나만 있다. 세션 판정은 마이박스 목록(ensure_login)으로 한다 — 수정 팝업은 로그아웃이어도 원본 폼을 준다.
- 환경변수 `DOMEGGOOK_ID` / `DOMEGGOOK_PW` (또는 `SPEEDGO_ID` / `SPEEDGO_PW`).
- 세션 쿠키는 `--session-cache`(기본 `scripts/.speedgo-session.json`, 0600)에 남겨 매 실행마다
  로그인하지 않는다. 도매매는 «처음 보는 환경» 로그인에 본인확인을 요구할 수 있다.
- 금고의 «사이트 로그인» 비밀번호는 셸로 넘어오지 않는다. 무인 실행은 같은 값을 «이름 있는 비밀»로
  한 번 저장해 두고 `DOMEGGOOK_PW="$DOMEGGOOK_PW" python3 scripts/speedgo_mybox_edit.py ...` 로 넘긴다.

쓰는 법
    # 1) 이 상품이 지금 어떤 값으로 열리는지, 폼 계약만 보기 (아무것도 보내지 않음)
    python3 scripts/speedgo_mybox_edit.py --item-no 12345678 --dump-form

    # 2) 상품명·키워드·상세만 바꿨을 때 무엇이 달라지는지 미리보기
    python3 scripts/speedgo_mybox_edit.py --item-no 12345678 \\
        --name "스텐 머니클립 슬림 지폐 홀더" --keywords "머니클립,지폐클립,..." \\
        --content-file detail.html

    # 3) 실제 저장 (+ 저장 후 자동 확인)
    python3 scripts/speedgo_mybox_edit.py --item-no 12345678 --name "..." --confirm

    # 4) 대표이미지 업로드만 시험 (CDN 주소만 받고 저장은 안 함)
    python3 scripts/speedgo_mybox_edit.py --item-no 12345678 --image-file thumbs/12345678.jpg --upload-only

종료코드
    0  성공 (미리보기 포함)
    2  사용법·입력 오류 (바꿀 값 없음 · 파일 없음 · 잘못된 옵션)
    3  연결·응답 실패 (네트워크 · 예상 밖 HTML)
    4  로그인 필요/실패 (자격증명 거부 · 본인확인 요구 · 세션 만료)
    5  저장 요청은 나갔지만 서버가 오류를 알림
    6  대상 상품을 수정 화면에서 찾지 못함 · 마이박스 담기 실패 · 저장 뒤 마이박스 목록에 없음
    7  저장 뒤 확인에서 값이 되돌아가 있음(반영 안 됨)
    8  needs_ai — `--ss-from-parse` 로 스마트스토어 카테고리를 확정하지 못함
       (집계가 needs_ai 이거나 leaf 카테고리 id 가 없음) → 화면 상단 «AI카테고리매칭» 으로 넘긴다

스마트스토어 카테고리 자동 매칭 (`--ss-from-parse <naver_shop_parse.py parse 출력>`)
- 네이버 쇼핑 상위 40위 최다 카테고리의 끝 id(category{n}Id)를 스마트스토어 leaf 카테고리 코드로 보고
  ssCateVal·ssCateName(">" 로 이은 이름)에 넣는다 — 화면 «스마트스토어기준 카테고리변경» 검색창에
  이름을 넣고 고르는 것과 같은 결과를 노린다. 그 검색창의 서버 엔드포인트는 실측 전이라 부르지 않는다.
- 실측 확인: 네이버 쇼핑 category id == 스마트스토어 카테고리 코드(ssCateVal=50006877·onoffswitch1=on
  저장 반영). 남은 미확인: 화면에서 바꿀 때 categoryVal 도 같이 바뀌는지(지금은 ssCateVal·ssCateName 만 보낸다).
"""
from __future__ import annotations

import argparse
import html as html_mod
from html.parser import HTMLParser
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Iterable, Sequence
from urllib.parse import quote

import requests

# 같은 폴더의 삭제 스크립트에서 로그인·세션·오류 타입을 그대로 가져다 쓴다(중복 구현 방지).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from speedgo_mybox_delete import (  # noqa: E402  (경로 설정 뒤 import)
    DEFAULT_JS_LOGIN,
    DEFAULT_LOGIN,
    DEFAULT_SESSION_CACHE,
    DEFAULT_SPEEDGO,
    Speedgo as SpeedgoBase,
    SpeedgoError,
    EXIT_AUTH,
    EXIT_MISSING,
    EXIT_NETWORK,
    EXIT_OK,
    EXIT_PARTIAL,
    EXIT_USAGE,
)
from live_signal import Live, add_args as add_live_args  # noqa: E402
from nyangamo_set import Halt, app_call, synced, thumb_file, warn_outside  # noqa: E402
from speedgo_mybox_add import run as add_run  # noqa: E402

# ---- 확인된 상수 -----------------------------------------------------------
EDIT_PATH = "/popup_market/popup_editProduct.php"
HANDLE_PATH = "/mybox/mb_handleIng.php"
CDN_UPLOAD_PATH = "/ajax/ajax_cdn_upload.php"
TEMPLATE_UPLOAD_PATH = "/ajax/ajax_template_cdnupload.php"
EDIT_MODE = "editProduct"          # 허용하는 유일한 mode
THUMB_FILE_FIELD = "file"          # layui upload 기본 field
EXTRA_FILE_FIELD = "image"         # images_upload()
MAX_KEYWORDS = 10
MAX_CONTENT_BYTES = 2_000_000
EXIT_UNVERIFIED = 7
EXIT_NEEDS_AI = 8
ADD_FAILED = "other 마이박스 담기 실패"                 # queue/finish 의 reason 으로 그대로 쓴다(분류 키 + 원문)
NOT_IN_BOX = "other 저장 뒤 마이박스 목록에 없음"
SS_SWITCH, SS_SWITCH_ON = "onoffswitch1", "on"   # 스마트스토어기준 카테고리 스위치(#myonoffswitch_1)
NO_VERIFY_FIELDS = {SS_SWITCH, "ogkeywordVal"}   # 저장 뒤 반영 확인에서 빼는 필드(run 의 expect 참고)

EDIT_QUERY_TAIL = "&b2bStatus=0&pagenum=&pageLimit=20"

# 도매매(domeme) 로그인 — 스피드고 홈의 「로그인」 링크가 이 폼으로 간다:
#   https://domeme.domeggook.com/main/member/mem_formLogin.php?back=<base64(speedgo 주소)>
# 로그인은 `speedgo_mybox_delete.py` 의 `Speedgo.login()`(도매매 폼 → mem_ing → js_login →
# ajax_login POST `mode=login&arr[...]`)을 그대로 물려받는다 — 두 스크립트가 같은 계약을 쓴다.
# 세션 판정은 마이박스 목록(`mb_saveList.php`, delete 스크립트 `ensure_login`)으로 한다. 수정 팝업은
# 로그인 없이도 원본값을 렌더해 판정에 쓰면 안 된다(delete 스크립트 실측). 예전 «목록은 늘 껍데기»는
# 로그인 ⓪단계(스피드고 홈 GET)를 빼먹었을 때의 증상이었다.
DEFAULT_DOMEME = DEFAULT_LOGIN


# ---- HTML 해석 -------------------------------------------------------------
_TAG_RE = re.compile(r"<input\b[^>]*>|<select\b[^>]*>.*?</select>|<textarea\b[^>]*>.*?</textarea>",
                     re.I | re.S)
_ATTR_RE = re.compile(r"([\w:.\-\[\]]+)\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))")
_OPTION_RE = re.compile(r"<option\b([^>]*)>(.*?)</option>", re.I | re.S)
_FORM_OPEN_RE = re.compile(r"<form\b[^>]*id\s*=\s*[\"']mkForm[\"'][^>]*>", re.I)
_CATE_ID_RE = re.compile(r'categoryseller\s*=\s*\{[^}]*?"cateId"\s*:\s*"([^"]*)"', re.S)
_ALERT_RE = re.compile(r"alert\(\s*(['\"])(.*?)\1", re.S)

SKIP_INPUT_TYPES = {"file", "button", "submit", "reset", "image"}
NON_FIELD_NAMES = {"search", "search_12", "aiCateName", "aiCateKeyword",
                   "coupangBrandKeyword", "coupangGtin", "coupangMpn"}   # name 없는/무관 입력


def _attrs(tag: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _ATTR_RE.finditer(tag):
        key = m.group(1).lower()
        val = m.group(2) if m.group(2) is not None else (
            m.group(3) if m.group(3) is not None else (m.group(4) or ""))
        if key not in out:
            out[key] = html_mod.unescape(val)
    return out


def extract_cate_id(html: str) -> str:
    """페이지 JS 의 `categoryseller.cateId` — 스마트스토어 카테고리 스위치를 켜는 조건."""
    m = _CATE_ID_RE.search(html)
    return (m.group(1) or "").strip() if m else ""


def has_edit_form(html: str) -> bool:
    return bool(_FORM_OPEN_RE.search(html))


class _FormParser(HTMLParser):
    """mkForm 바깥 form 의 «브라우저가 보낼 그대로» 필드를 모은다.

    정규식으로는 부족했다(실측 23만 바이트 페이지: 닫히지 않은 select 하나가 뒤쪽 입력을 통째로 삼켰다).
    HTMLParser 로 태그를 순서대로 읽고, 중첩 form(카테고리 레이어)은 깊이로 구분해 전송 대상에서 뺀다.
    """

    def __init__(self, form_id: str = "mkForm", cate_id: str = ""):
        super().__init__(convert_charrefs=True)
        self.form_id = form_id
        self.cate_id = cate_id
        self.started = False
        self.done = False
        self.depth = 0
        self.fields: list[tuple[str, str]] = []
        self.options: dict[str, list[str]] = {}
        self.chosen: set[str] = set()        # 누가 고른 것(selected)이 있는 select — 없으면 fields 의 값은 브라우저가 보내는 첫 줄일 뿐이다
        self._select: dict | None = None
        self._textarea: str | None = None
        self._buf: list[str] = []

    # --- 태그 -----------------------------------------------------------
    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v if v is not None else "") for k, v in attrs}
        if tag == "form":
            if not self.started:
                if (a.get("id") or "") == self.form_id:
                    self.started = True
                    self.depth = 1
            else:
                self.depth += 1
            return
        if not self.started or self.done:
            return
        if self.depth > 1:
            return                      # 중첩 form 안쪽 — 바깥 form 전송에 실리지 않는다
        if tag == "input":
            self._input(a)
        elif tag == "select":
            name = a.get("name")
            self._select = {"name": name, "values": [], "first": None, "chosen": None} if name else None
            if self._select is not None:
                self.options.setdefault(name, [])
        elif tag == "option":
            if self._select is not None:
                val = a.get("value", "")
                self._buf = []
                self._select["current"] = {"value": val, "selected": "selected" in a}
                self._select["has_value_attr"] = "value" in a
        elif tag == "textarea":
            self._textarea = a.get("name")
            self._buf = []

    def handle_endtag(self, tag):
        if tag == "form":
            if self.started:
                self.depth -= 1
                if self.depth <= 0:
                    self.done = True
            return
        if not self.started or self.done or self.depth > 1:
            return
        if tag == "option" and self._select is not None:
            cur = self._select.pop("current", None)
            if cur is not None:
                val = cur["value"] if self._select.get("has_value_attr") else "".join(self._buf).strip()
                self._select["values"].append(val)
                if self._select["first"] is None:
                    self._select["first"] = val
                if cur["selected"] and self._select["name"]:
                    self.chosen.add(self._select["name"])
                if cur["selected"] and self._select["chosen"] is None:
                    self._select["chosen"] = val
        elif tag == "select" and self._select is not None:
            sel = self._select
            self._select = None
            name = sel["name"]
            self.options[name] = sel["values"]
            chosen = sel["chosen"] if sel["chosen"] is not None else (sel["first"] or "")
            self.fields.append((name, chosen))
        elif tag == "textarea" and self._textarea is not None:
            name = self._textarea
            inner = "".join(self._buf)
            self._textarea = None
            if inner.startswith("\r\n"):
                inner = inner[2:]
            elif inner.startswith("\n"):
                inner = inner[1:]
            self.fields.append((name, inner))

    def handle_data(self, data):
        if self._textarea is not None or self._select is not None:
            self._buf.append(data)

    # --- 입력 -----------------------------------------------------------
    def _input(self, a: dict):
        name = a.get("name")
        if not name or name in NON_FIELD_NAMES:
            return
        typ = (a.get("type") or "text").lower()
        if typ in SKIP_INPUT_TYPES:
            return
        if typ in ("checkbox", "radio"):
            checked = "checked" in a
            if not checked and name == "onoffswitch1" and a.get("id") == "myonoffswitch_1" and self.cate_id:
                checked = True      # 화면 JS 가 켜는 스마트스토어 스위치
            if not checked:
                return
            self.fields.append((name, a.get("value", "on")))
        else:
            val = a.get("value", "")
            if name == "categoryVal" and self.cate_id:
                # 화면 JS 가 켜진 스마트스토어 스위치에서 이 값을 cateId 로 덮어쓴다
                # (페이지 안: document.getElementById('categoryVal').value = categoryCode,
                #  categoryCode = categoryseller.cateId). 실측 저장 요청도 50000661 이었다.
                val = self.cate_id
            self.fields.append((name, val))


def parse_form_fields(html: str) -> list[tuple[str, str]]:
    """mkForm 안의 «브라우저가 보낼 그대로» 필드를 순서대로 뽑는다."""
    parser = _FormParser(cate_id=extract_cate_id(html))
    parser.feed(html)
    parser.close()
    return parser.fields


def parse_select_options(html: str) -> dict[str, list[str]]:
    """mkForm 의 각 select 가 «지금 화면에서 고를 수 있는» 값 목록."""
    parser = _FormParser(cate_id=extract_cate_id(html))
    parser.feed(html)
    parser.close()
    return parser.options


def values_of(fields: Iterable[tuple[str, str]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in fields:
        out.setdefault(k, v)   # 중복(onoffswitch1)은 첫 번째를 대표값으로
    return out


def encode_keywords(keywords: Sequence[str]) -> tuple[str, str]:
    """화면이 hidden 필드에 넣는 값 그대로 — URL 인코딩된 JSON."""
    arr = json.dumps(list(keywords), ensure_ascii=False, separators=(",", ":"))
    obj = json.dumps({"kw": list(keywords)}, ensure_ascii=False, separators=(",", ":"))
    return quote(arr, safe=""), quote(obj, safe="")


# 쿠팡 옵션정보 칸 — 회원의 쿠팡 템플릿이 «쿠팡옵션정보수정 사용»일 때만 수정 화면에 있다(도매매 공지 752). 이름은 화면의 AI 채우기 함수가 쓰는 묶음(class) 그대로.
COUPANG_OPTS = {"색상": ("colorCls", ""), "사이즈": ("sizeCls", ""), "수량": ("qtyCls", "qtySelectClass"), "용량": ("yongCls", "yongSelectCls"), "중량": ("zhongCls", "zhongSelectCls"),
                "가로": ("widthCls", "widthSelectClass"), "세로": ("heightCls", "heightSelectClass"), "높이": ("depthCls", "depthSelectClass")}


def coupang_fill(html: str, rows: Sequence[dict]) -> tuple[dict[str, list[str]], str]:
    """상세에서 읽은 쿠팡 속성 → ({칸 이름: [값]}, 한 줄 설명). 비어 있는 칸만, 단위가 화면의 고를 값에 있을 때만 채운다. 옵션이 여럿이면 어느 옵션의 값인지 몰라 두고 간다."""
    spots: dict[str, list[dict]] = {}
    for tag in re.findall(r"<(?:input|select)\b[^>]*>", html, re.I):
        a = _attrs(tag)
        for cls in (a.get("class") or "").split():
            if a.get("name"):
                spots.setdefault(cls, []).append(a)
    mine = {k: v for k, v in COUPANG_OPTS.items() if spots.get(v[0])}
    if not mine:
        return {}, ""
    now, units = values_of(parse_form_fields(html)), parse_select_options(html)
    want, out = {r.get("name"): str(r.get("value") or "").strip() for r in rows if r.get("market") == "coupang"}, {}
    for name, (cls, unit_cls) in mine.items():
        box, value = spots[cls], want.get(name, "")
        if len(box) != 1 or not value or now.get(box[0]["name"], "").strip():
            continue
        if unit_cls and spots.get(unit_cls):
            got, unit = re.fullmatch(r"([\d.]+)\s*(\S*)", value), spots[unit_cls][0]["name"]
            if not got or got[2] not in units.get(unit, []):
                continue
            value, out[unit] = got[1], [got[2]]
        out[box[0]["name"]] = [value]
    return out, "쿠팡 옵션정보 %d칸 중 %d칸을 채웁니다" % (len(mine), sum(spots[v[0]][0]["name"] in out for v in mine.values()))


def alerts_in(html: str) -> list[str]:
    return [m.group(2).strip() for m in _ALERT_RE.finditer(html)]


# ---- 편집 계획 -------------------------------------------------------------
@dataclass
class Edits:
    """바꿀 값만 담는다(None 은 '건드리지 않음')."""
    name: str | None = None
    keywords: list[str] | None = None
    content: str | None = None
    image_url: str | None = None
    keep_og_keywords: bool = False            # True 면 ogkeywordVal(도매매 원본 키워드)은 건드리지 않는다
    og_category: str | None = None            # "01_21_03_00_00"
    ss_category: tuple[str, str] | None = None  # (코드, "A>B>C")
    extra: list[str] | None = None            # 추가이미지 주소 4장까지 — 네 칸을 통째로 바꾼다(남는 칸은 비운다)
    overrides: dict[str, list[str]] = field(default_factory=dict)   # name -> [values...]
    raw_fields: dict[str, str] = field(default_factory=dict)

    def empty(self) -> bool:
        return not any([self.name, self.keywords, self.content, self.image_url,
                        self.og_category, self.ss_category, self.extra, self.overrides, self.raw_fields])


EXTRA_FIELDS = ("file1", "file2", "file3", "file4")


def og_sort_values(og: str) -> dict[str, str]:
    parts = og.split("_")
    if len(parts) != 5 or not all(re.fullmatch(r"\d{2}", p) for p in parts):
        raise SpeedgoError(EXIT_USAGE, f"og 카테고리 코드 형식이 아닙니다: {og} (예 01_21_03_00_00)")
    out = {}
    for i in range(1, 6):
        out[f"sort{i}"] = "_".join(parts[:i] + ["00"] * (5 - i))
    return out


def plan(item_no: str, base_fields: list[tuple[str, str]], edits: Edits,
         select_options: dict[str, list[str]] | None = None,
         notes: list[str] | None = None) -> list[tuple[str, str]]:
    """기준 필드 목록에 편집을 적용한 «보낼 필드 목록» 을 만든다(순서 보존)."""
    html_key = f"imageUrl[{item_no}]"
    desired: dict[str, list[str]] = {}
    if edits.name is not None:
        desired["itemName"] = [edits.name]
    if edits.content is not None:
        desired["content"] = [edits.content]
    if edits.image_url is not None:
        desired[html_key] = [edits.image_url]
    if edits.og_category is not None:
        for name, val in og_sort_values(edits.og_category).items():
            allowed = (select_options or {}).get(name)
            if allowed is not None and val not in allowed:
                if notes is not None:
                    notes.append(f"{name}={val} 은 지금 화면에 없는 분류값이라 보내지 않음")
                continue
            desired[name] = [val]
        desired["ogcategoryVal"] = [edits.og_category]
    if edits.ss_category is not None:
        code, label = edits.ss_category
        desired["ssCateVal"] = [code]
        desired["ssCateName"] = [label]
    if edits.keywords is not None:
        kws = list(edits.keywords)[:MAX_KEYWORDS]
        kv, okv = encode_keywords(kws)
        desired["keywordVal"] = [kv]
        # ogkeywordVal = 도매매 «원본» 키워드. 화면의 키워드 10칸을 고쳐도 이 값은 그대로 남는다
        # (실측: 04:10 저장 뒤에도 20건 모두 원본 키워드가 남아 있었다).
        # 원본을 보존하려면 --keep-original-keywords 를 주면 이 필드를 보내지 않는다.
        if not edits.keep_og_keywords:
            desired["ogkeywordVal"] = [okv]
        for i in range(MAX_KEYWORDS):
            desired[f"keyword_input_{i}"] = [kws[i] if i < len(kws) else ""]
    if edits.extra:
        desired.update({name: [edits.extra[i] if i < len(edits.extra) else ""] for i, name in enumerate(EXTRA_FIELDS)})
    for name, vals in edits.overrides.items():
        desired[name] = list(vals)
    for name, val in edits.raw_fields.items():
        desired[name] = [val]

    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for name, val in base_fields:
        if name in desired:
            if name in seen and name != "onoffswitch1":
                out.append((name, val))     # 중복 이름 중 첫 번째만 덮어쓴다
                continue
            for i, new_val in enumerate(desired[name]):
                out.append((name, new_val))
            seen.add(name)
        else:
            out.append((name, val))
    # 폼에 아예 없던 필드(키워드 칸이 모자라는 경우 등)는 마지막 키워드 칸 뒤에 붙인다.
    missing = [n for n in desired if n not in seen]
    if missing:
        insert_at = len(out)
        for idx, (name, _v) in enumerate(out):
            if name.startswith("keyword_input_"):
                insert_at = idx + 1
        tail: list[tuple[str, str]] = []
        for name in missing:
            tail.extend((name, v) for v in desired[name])
        out[insert_at:insert_at] = tail
    # 스마트스토어 카테고리를 바꾸면 «스마트스토어기준» 스위치(onoffswitch1=on)도 켜서 보낸다.
    # 같은 이름의 «상품명 전송제외»(value=1)는 건드리지 않는다. 화면 순서대로 ssCateVal 바로 앞에 끼운다.
    if edits.ss_category is not None and (SS_SWITCH, SS_SWITCH_ON) not in out:
        at = next((i for i, (n, _v) in enumerate(out) if n == "ssCateVal"), len(out))
        out.insert(at, (SS_SWITCH, SS_SWITCH_ON))
    return out


def diff_fields(before: dict[str, str], after: list[tuple[str, str]],
                max_len: int = 80) -> list[dict[str, str]]:
    after_map = values_of(after)
    changes: list[dict[str, str]] = []
    for name, new in after_map.items():
        old = before.get(name, "")
        if old == new:
            continue
        changes.append({"field": name, "before": _short(old, max_len), "after": _short(new, max_len)})
    for name, old in before.items():
        if name not in after_map and old:
            changes.append({"field": name, "before": _short(old, max_len), "after": "(뺌)"})
    return changes


def _short(text: str, limit: int) -> str:
    text = (text or "").replace("\n", " ")
    return text if len(text) <= limit else text[:limit] + f"…({len(text)}자)"


# ---- 스피드고 클라이언트(수정 전용) ----------------------------------------
class Editor(SpeedgoBase):
    """삭제 스크립트의 로그인·세션·오류 처리를 그대로 쓰고 수정 기능만 더한다."""

    # --- 로그인 (도매매 → 회원 정보 → 스피드고 세션: delete 스크립트와 같은 계약) ---
    # 🔴 수정 팝업은 로그아웃이어도 «로그인후 이용하세요» 없이 원본값을 그대로 렌더한다 — 팝업으로 세션을
    #    판정하면 거짓 미리보기·원본값 덮어쓰기가 난다. 판정은 마이박스 목록(ensure_login)으로 한 번만 한다.
    login_checked = False

    def open_with_login(self, item_no: str) -> str:
        """로그인을 마이박스 목록으로 확인(안 됐으면 로그인 → 재확인, 실패면 종료코드 4)한 뒤 수정 팝업을 연다."""
        if not self.login_checked:
            self.ensure_login()
            self.login_checked = True
        return self.open_edit(item_no)

    def open_edit(self, item_no: str) -> str:
        url = f"{self.speedgo}{EDIT_PATH}?itemNo={item_no}{EDIT_QUERY_TAIL}"
        r = self._get(url)
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"수정 화면 응답 {r.status_code}")
        r.encoding = "utf-8"
        if "로그인후 이용하세요" in r.text:
            raise SpeedgoError(EXIT_AUTH, "수정 화면이 로그아웃 상태로 응답했습니다.")
        if not has_edit_form(r.text):
            raise SpeedgoError(EXIT_MISSING,
                               f"상품 {item_no} 의 수정 폼을 찾지 못했습니다(마이박스에 없거나 다른 계정).")
        fields = parse_form_fields(r.text)
        vals = values_of(fields)
        if vals.get("itemNo") != item_no:
            raise SpeedgoError(EXIT_MISSING,
                               f"수정 화면의 상품번호가 {vals.get('itemNo')!r} 입니다(요청 {item_no}) — 보내지 않았습니다.")
        if vals.get("mode") != EDIT_MODE:
            raise SpeedgoError(EXIT_MISSING,
                               f"수정 폼의 mode 가 {vals.get('mode')!r} 입니다 — 예상 {EDIT_MODE}, 보내지 않았습니다.")
        return r.text

    def upload_thumb(self, item_no: str, path: str) -> str:
        return self._upload_raw(f"{self.speedgo}{CDN_UPLOAD_PATH}?mode=upload&itemNo={item_no}",
                                THUMB_FILE_FIELD, path)

    def upload_extra(self, item_no: str, path: str) -> str:
        return self._upload_raw(f"{self.speedgo}{TEMPLATE_UPLOAD_PATH}?templateNo={item_no}",
                                EXTRA_FILE_FIELD, path)

    def _upload_raw(self, url: str, field_name: str, path: str) -> str:
        if not os.path.isfile(path):
            raise SpeedgoError(EXIT_USAGE, f"이미지 파일이 없습니다: {path}")
        try:
            with open(path, "rb") as fh:
                files = {field_name: (os.path.basename(path), fh, _mime(path))}
                r = self.s.post(url, files=files, timeout=self.timeout,
                               headers={"Referer": self.speedgo + EDIT_PATH,
                                        "X-Requested-With": "XMLHttpRequest"})
        except requests.RequestException as exc:
            raise SpeedgoError(EXIT_NETWORK, f"업로드 연결 실패: {type(exc).__name__}") from exc
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"업로드 응답 {r.status_code}")
        try:
            data = r.json()
        except ValueError as exc:
            raise SpeedgoError(EXIT_NETWORK, "업로드 응답이 JSON 이 아닙니다") from exc
        if (data.get("status") or "").lower() != "done" or not data.get("imgLink"):
            raise SpeedgoError(EXIT_PARTIAL, f"업로드 실패: {data.get('msg') or data}")
        return str(data["imgLink"])

    def save(self, item_no: str, fields: list[tuple[str, str]]):
        # 화면과 같은 multipart/form-data 로 보낸다(중복 이름 유지를 위해 리스트 사용).
        payload = [(k, (None, v)) for k, v in fields]
        r = self.s.post(self.speedgo + HANDLE_PATH, files=payload, timeout=max(self.timeout, 60),
                        headers={"Referer": f"{self.speedgo}{EDIT_PATH}?itemNo={item_no}{EDIT_QUERY_TAIL}"},
                        allow_redirects=True)
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"저장 요청 응답 {r.status_code}")
        r.encoding = "utf-8"
        return r


def _mime(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".webp": "image/webp", ".gif": "image/gif"}.get(ext, "application/octet-stream")


# ---- 실행 ------------------------------------------------------------------
@dataclass
class Result:
    item_no: str = ""
    changed: list[dict[str, str]] = field(default_factory=list)
    saved: bool = False
    verified: bool | None = None
    mismatches: list[dict[str, str]] = field(default_factory=list)
    alerts: list[str] = field(default_factory=list)
    uploaded: dict[str, str] = field(default_factory=dict)
    sent_fields: int = 0
    top_removed: int = 0                      # 공급사 상세 맨 위에서 뺀 홍보 그림 수
    before: dict[str, str] = field(default_factory=dict, repr=False)   # 읽은 폼 값(출력에는 안 싣는다)

    def as_dict(self) -> dict:
        return {"ok": (not self.mismatches) and (self.verified is not False),
                "item_no": self.item_no, "dry_run": not self.saved, "saved": self.saved,
                "verified": self.verified, "changed": self.changed, "mismatches": self.mismatches,
                "alerts": self.alerts, "uploaded": self.uploaded, "sent_fields": self.sent_fields,
                "top_removed": self.top_removed}


def _verify(editor: Editor, item_no: str, expect: dict[str, str]) -> list[dict[str, str]]:
    html = editor.open_edit(item_no)
    now = values_of(parse_form_fields(html))
    bad = []
    for name, want in expect.items():
        got = now.get(name, "")
        if _norm(got) != _norm(want):
            bad.append({"field": name, "want": _short(want, 60), "got": _short(got, 60)})
    return bad


def _norm(text: str) -> str:
    # 서버는 저장할 때 `&nbsp;` 를 실제 U+00A0 문자로 바꿔 넣는다(실측, 2,278자 → 2,253자).
    # 엔티티를 먼저 풀고 공백을 접어 비교한다 — 이걸 빼면 «반영 안 됨» 거짓 실패(종료코드 7)가 난다.
    return re.sub(r"\s+", " ", html_mod.unescape(text or "")).strip()


# 원본(바꾸기 전) 상품명·대표이미지 — 수정 화면을 처음 읽은 값을 상품번호별로 남겨 두고, 가공 기록(curation/log)에
# before_title·before_image 로 싣는다(AI 가 빠뜨려도 «전» 사진·원본명이 비지 않게). 처음 본 값이 원본이라 덮어쓰지 않는다.
BEFORE_FILE = os.environ.get("NYANGAMO_BEFORE_FILE") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), ".nyangamo-before.json")
BEFORE_KEEP = 300


def _before_load() -> dict:
    try:
        with open(BEFORE_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def our_upload(url: str) -> bool:
    """스피드고로 올린(= 우리가 가공한) 대표이미지 주소 — 공급사 원본은 /upload/item/ 아래에 있다."""
    return "/upload/speedgo" in (url or "").lower()


def remember_before(item_no: str, title: str, image: str) -> None:
    """처음 본 원본만 남긴다(이미 있으면 그대로) — 기록 실패는 본 작업을 막지 않는다."""
    item_no, title, image = str(item_no).strip(), (title or "").strip(), (image or "").strip()
    if our_upload(image):              # 이미 가공해 둔 상품 — 지금 값은 원본이 아니다(미니앱이 도매매에서 찾는다)
        return
    data = _before_load()
    if not item_no or item_no in data or not (title or image):
        return
    data[item_no] = {"title": title, "image": image}
    _before_save(data)


def _before_save(data: dict) -> None:
    try:
        tmp = f"{BEFORE_FILE}.{os.getpid()}.tmp"          # 쓰다 끊겨도 앞 기록이 깨지지 않게 한 번에 바꿔 놓는다
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(dict(list(data.items())[-BEFORE_KEEP:]), fh, ensure_ascii=False)
        os.replace(tmp, BEFORE_FILE)
    except OSError:
        pass


def remember_form(item_no: str, html: str) -> None:
    """수정 화면 HTML 에서 원본을 남긴다 — 업로드가 대표이미지를 바로 바꾸므로 꼭 업로드 전에 부른다."""
    now = values_of(parse_form_fields(html))
    remember_before(item_no, now.get("itemName", ""), now.get(f"imageUrl[{item_no}]", ""))


def remember_after(item_no: str, link: str) -> None:
    """가공 기록이 아직 없을 때 — 올린 대표이미지 주소를 남겨 기록할 때(speedgo_batch_apply) «후» 사진으로 싣는다."""
    data = _before_load()
    data[item_no] = dict(data.get(item_no) or {}, after=link)
    _before_save(data)


def remember_detail(item_no: str) -> None:
    """상세를 우리가 저장했다 — 그 뒤의 상세는 공급사 원본이 아니다(detail_top)."""
    data = _before_load()
    data[item_no] = dict(data.get(item_no) or {}, detail_saved=True)
    _before_save(data)


def recall_before(item_no: str) -> dict:
    """{title, image, after?, detail_saved?} — 남긴 게 없으면 빈 dict."""
    row = _before_load().get(str(item_no).strip())
    if not isinstance(row, dict):
        return {}
    return {k: v for k, v in row.items() if k not in ("title", "image")} if our_upload(row.get("image")) else row


def run(editor: Editor, item_no: str, edits: Edits, *, confirm: bool,
        upload_only_file: str | None, extra_file: str | None,
        allow: set[str] | None = None) -> Result:
    """allow 를 주면 그 밖의 필드가 바뀔 때 저장하지 않고 멈춘다(diff 가드)."""
    res = Result(item_no=item_no)

    if upload_only_file:
        remember_form(item_no, editor.open_with_login(item_no))
        link = editor.upload_thumb(item_no, upload_only_file)
        res.uploaded["thumb"] = link
        print(f"· 대표이미지 업로드 완료 → {link}  (저장은 하지 않았습니다)", file=sys.stderr)
        return res

    html = editor.open_with_login(item_no)
    base = parse_form_fields(html)
    before = values_of(base)
    res.before = before
    remember_before(item_no, before.get("itemName", ""), before.get(f"imageUrl[{item_no}]", ""))
    notes: list[str] = []
    print(f"· 상품 {item_no} 수정 화면 읽음 — 필드 {len(base)}개, 상품명: {_short(before.get('itemName', ''), 50)}",
          file=sys.stderr)
    if extra_file:
        link = editor.upload_extra(item_no, extra_file)
        res.uploaded["extra"] = link
        print(f"· 추가이미지 업로드 완료 → {link} (file1~file4 저장은 이 스크립트가 하지 않습니다)", file=sys.stderr)

    if edits.image_url is None and not edits.empty():
        pass  # 이미지 주소는 --image-file 로 채워질 수 있다.

    if edits.empty():
        print("바꿀 값이 없습니다 (--name/--keywords/--content-file/--image-url … 중 하나 이상).", file=sys.stderr)
        raise SpeedgoError(EXIT_USAGE, "바꿀 값이 없어 아무것도 보내지 않았습니다.")

    if edits.content is not None:
        from detail_top import strip_saved               # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
        edits.content, res.top_removed, note = strip_saved(item_no, edits.content)
        if note:
            print(f"· {note}", file=sys.stderr)

    if edits.content is not None and len(edits.content.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise SpeedgoError(EXIT_USAGE,
                           f"상세 HTML 이 {MAX_CONTENT_BYTES:,}바이트를 넘습니다 — 보내지 않았습니다.")


    fields = plan(item_no, base, edits, parse_select_options(html), notes)
    for note in notes:
        print(f"· 유의: {note}", file=sys.stderr)
    res.sent_fields = len(fields)
    res.changed = diff_fields(before, fields)
    for ch in res.changed:
        print(f"  · {ch['field']}: {ch['before']}  →  {ch['after']}", file=sys.stderr)

    if allow is not None:
        outside = [c["field"] for c in res.changed if c["field"] not in allow]
        if outside:
            raise SpeedgoError(EXIT_USAGE, f"diff 가드: 허용 밖 필드가 바뀝니다 — {', '.join(outside)} (보내지 않음)")

    if not res.changed:
        print("· 화면 값과 같습니다 — 저장할 것이 없습니다.", file=sys.stderr)
        return res

    if not confirm:
        print(f"· [미리보기] 위 {len(res.changed)}개 필드가 바뀝니다 — 실제 저장은 --confirm", file=sys.stderr)
        return res

    r = editor.save(item_no, fields)
    res.saved = True
    if edits.content is not None:
        remember_detail(item_no)
    res.alerts = alerts_in(r.text)
    for msg in res.alerts:
        print(f"· 서버 알림: {msg}", file=sys.stderr)
    if any(("실패" in m) or ("오류" in m) for m in res.alerts):
        raise SpeedgoError(EXIT_PARTIAL, f"저장이 거부된 것 같습니다: {' / '.join(res.alerts)}")

    # 스위치는 화면 JS 가 categoryseller 로 켜는 값, ogkeywordVal 은 서버가 저장 때 무시하는 값(실측)이라
    # 다시 읽어 비교하지 않는다(보내기는 그대로 보낸다)
    expect = {name: val for name, val in values_of(fields).items()
              if name in {c["field"] for c in res.changed} and name not in NO_VERIFY_FIELDS}
    res.mismatches = _verify(editor, item_no, expect)
    res.verified = not res.mismatches
    if res.mismatches:
        for m in res.mismatches:
            print(f"✘ 반영 안 됨 — {m['field']}: 보낸 값 {m['want']} / 지금 {m['got']}", file=sys.stderr)
    else:
        print(f"✔ 저장 확인 — 바뀐 {len(expect)}개 필드가 서버에 그대로 남아 있습니다", file=sys.stderr)
    return res


def ss_category_from_parse(pool: dict) -> tuple[str, str]:
    """naver_shop_parse.py parse 출력 → (스마트스토어 leaf 코드, "A>B>C"). 확정 못 하면 needs_ai."""
    top = pool.get("top_category") if isinstance(pool, dict) else None
    if not isinstance(top, dict) or not top.get("path"):
        raise SpeedgoError(EXIT_NEEDS_AI, "needs_ai: 집계에 카테고리가 없습니다 — «AI카테고리매칭» 필요")
    if pool.get("needs_ai"):
        raise SpeedgoError(EXIT_NEEDS_AI, f"needs_ai: {pool.get('needs_ai_reason') or '카테고리 확정 불가'} "
                                          "— «AI카테고리매칭» 필요")
    leaf = str((top.get("ids") or [""])[-1]).strip()
    if not leaf.isdigit():
        raise SpeedgoError(EXIT_NEEDS_AI, f"needs_ai: «{top['path']}» 의 카테고리 id 가 응답에 없습니다 "
                                          "— «AI카테고리매칭» 필요")
    return leaf, top["path"]


def _kv_pairs(items: Sequence[str], opt: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for raw in items:
        if "=" not in raw:
            raise SpeedgoError(EXIT_USAGE, f"{opt} 형식은 이름=값 입니다: {raw}")
        k, v = raw.split("=", 1)
        out.setdefault(k.strip(), []).append(v)
    return out


def tell_live(args, item_no: str, ok: bool, live=None) -> None:
    """작업 화면 — 대표이미지를 실제로 저장한 건만 상품 카드 «이미지 ✓»(실패는 표시) + «이미지 저장 n/total»."""
    if not (args.confirm and not args.dry_run and (args.image_file or args.upload_only)):
        return
    live = live or Live()
    live.item("upload", item_no, state="" if ok else "fail")
    if args.live_total:
        live.detail("이미지 저장", args.live_n, args.live_total)


def log_after_image(item_no: str, link: str, row: dict) -> None:
    """전후 비교의 «후» = 실제로 올린 그림. 가공 기록이 없으면 남겨 두었다가 기록할 때 싣는다."""
    if row.get("biz_id") and row.get("after_title"):
        res = app_call("POST", "api/curation/log", {"biz_id": row["biz_id"], "item_no": item_no, "after_title": row["after_title"],
                                                    "after_image": link})
        if res.get("ok"):
            return
        print(f"! 가공 기록의 «후» 사진을 바꾸지 못했습니다({res.get('code')} {res.get('error') or ''}) — 저장은 됐습니다.", file=sys.stderr)
    remember_after(item_no, link)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="스피드고 마이박스 상품 수정 저장(HTTP) — 기본은 미리보기",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="기본은 미리보기입니다. 실제 저장은 --confirm 이 필요합니다.")
    parser.add_argument("--item-no", required=True, help="상품번호 1건")
    parser.add_argument("--name", help="상품명(itemName)")
    parser.add_argument("--keywords", help="키워드 최대 10개, 콤마 구분")
    parser.add_argument("--keep-original-keywords", action="store_true",
                        help="ogkeywordVal(도매매 원본 키워드)을 건드리지 않는다 — 화면의 키워드 10칸만 바꾼다")
    parser.add_argument("--content-file", help="상세 HTML 파일(content 덮어쓰기)")
    parser.add_argument("--image-url", help="대표이미지 URL(imageUrl[상품번호])")
    parser.add_argument("--image-file", help="대표이미지(사은품 없는 원본)를 CDN 에 업로드하고 그 주소를 쓴다 — 고른 사은품이 있으면 얹어서 올린다")
    parser.add_argument("--regift", action="store_true", help="사은품이 바뀜 — 남아 있는 원본에 지금 기록의 사은품을 다시 얹어(뺐으면 원본 그대로) 올린다")
    parser.add_argument("--gift-image", default="", help="얹을 사은품 사진(파일 또는 도매매 CDN 주소) — 세트 밖 단건용")
    parser.add_argument("--extra-image-file", help="추가이미지 업로드만(저장 안 함)")
    parser.add_argument("--upload-only", metavar="IMAGE", help="이미지 업로드만 하고 저장하지 않는다")
    parser.add_argument("--og-category", help="도매매 카테고리 코드 5단 (예 01_21_03_00_00) → sort1~5·ogcategoryVal")
    parser.add_argument("--ss-category", help="스마트스토어 카테고리 코드(예 50000661)")
    parser.add_argument("--ss-category-name", help="스마트스토어 카테고리 이름(예 패션잡화>지갑>머니클립)")
    parser.add_argument("--ss-from-parse", metavar="POOL_JSON",
                        help="naver_shop_parse.py parse 출력의 최다 카테고리로 스마트스토어 카테고리를 맞춘다"
                             "(확정 못 하면 종료코드 8 needs_ai)")
    parser.add_argument("--field", action="append", default=[], metavar="NAME=VALUE",
                        help="임의 필드 값을 덮어쓴다(반복 가능, 체크박스 포함)")
    parser.add_argument("--confirm", "--apply", action="store_true", help="실제로 저장한다(없으면 미리보기)")
    parser.add_argument("--dry-run", action="store_true", help="미리보기(기본값과 같음 — 명시용)")
    parser.add_argument("--dump-form", action="store_true", help="지금 폼 계약만 출력하고 끝낸다")
    parser.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    parser.add_argument("--login-base", default=DEFAULT_DOMEME,
                        help="도매매 로그인 호스트(기본 https://domeme.domeggook.com)")
    parser.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN,
                        help="도매매 회원 정보 JSONP 주소(기본 domeggook.com js_login.php)")
    parser.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
    parser.add_argument("--no-session-cache", action="store_true")
    parser.add_argument("--json", action="store_true", help="결과를 JSON 한 덩어리로 출력")
    add_live_args(parser)
    args = parser.parse_args(argv)

    if args.dry_run and args.confirm:
        print("--dry-run 과 --confirm 은 함께 쓸 수 없습니다.", file=sys.stderr)
        return EXIT_USAGE
    item_no = str(args.item_no).strip()
    if not item_no.isdigit():
        print("--item-no 는 숫자 상품번호입니다.", file=sys.stderr)
        return EXIT_USAGE

    if args.confirm:
        warn_outside([item_no])
    editor = Editor(speedgo_base=args.speedgo_base, login_base=args.login_base,
                    session_cache=None if args.no_session_cache else args.session_cache,
                    js_login_url=args.js_login_url)

    try:
        if args.dump_form:
            html = editor.open_with_login(item_no)
            fields = parse_form_fields(html)
            if args.json:
                print(json.dumps({"item_no": item_no, "cate_id": extract_cate_id(html),
                                  "fields": fields}, ensure_ascii=False))
            else:
                print(f"수정 폼 {item_no} — 필드 {len(fields)}개, cateId={extract_cate_id(html) or '(없음)'}")
                for name, val in fields:
                    print(f"  {name} = {val}")
            return EXIT_OK

        upload_only = args.upload_only
        edits = Edits(
            name=args.name,
            keywords=[k.strip() for k in (args.keywords or "").split(",") if k.strip()] or None,
            keep_og_keywords=args.keep_original_keywords,
            content=None,
            image_url=args.image_url,
            og_category=args.og_category,
            ss_category=None,
        )
        if edits.keywords and len(edits.keywords) > MAX_KEYWORDS:
            print(f"키워드는 {MAX_KEYWORDS}개까지입니다.", file=sys.stderr)
            return EXIT_USAGE
        if args.content_file:
            try:
                with open(args.content_file, "r", encoding="utf-8") as fh:
                    edits.content = fh.read()
            except OSError as exc:
                print(f"상세 HTML 파일을 읽지 못했습니다: {exc}", file=sys.stderr)
                return EXIT_USAGE
        if args.ss_category:
            if not args.ss_category_name:
                print("--ss-category 를 쓰면 --ss-category-name 도 필요합니다.", file=sys.stderr)
                return EXIT_USAGE
            edits.ss_category = (args.ss_category.strip(), args.ss_category_name.strip())
        if args.ss_from_parse:
            if args.ss_category:
                print("--ss-category 와 --ss-from-parse 는 함께 쓸 수 없습니다.", file=sys.stderr)
                return EXIT_USAGE
            try:
                with open(args.ss_from_parse, "r", encoding="utf-8-sig") as fh:
                    pool = json.load(fh)
            except (OSError, ValueError) as exc:
                print(f"집계 JSON 을 읽지 못했습니다: {exc}", file=sys.stderr)
                return EXIT_USAGE
            edits.ss_category = ss_category_from_parse(pool)
            print(f"· 스마트스토어 카테고리 ← {edits.ss_category[1]} ({edits.ss_category[0]})", file=sys.stderr)
        edits.overrides = _kv_pairs(args.field, "--field")
        if bool(args.image_file) + bool(upload_only) + args.regift > 1:
            print("--image-file · --upload-only · --regift 는 하나만 씁니다(모두 업로드).", file=sys.stderr)
            return EXIT_USAGE
        gift_row = {}
        if args.image_file or upload_only or args.regift:            # 얹지 못하면 아무것도 올리기 전에 멈춘다
            try:
                picture, gift_row = thumb_file(item_no, args.image_file or upload_only or "", args.gift_image)
            except Halt as exc:
                raise SpeedgoError(EXIT_USAGE, str(exc)) from None
            if upload_only:
                upload_only = picture
            else:
                args.image_file = picture

        confirm = args.confirm and not args.dry_run
        if upload_only or args.image_file or not edits.empty():      # 업로드도 곧 쓰기라 담기가 먼저다
            box = add_run(editor, [item_no], confirm=confirm, keyword="")
            editor.login_checked = True
            if box.not_saved:
                raise SpeedgoError(EXIT_MISSING, f"{ADD_FAILED} — {item_no} 는 저장하지 않았습니다.")
            if box.requested and not confirm and (upload_only or args.image_file or args.extra_image_file):
                raise SpeedgoError(EXIT_MISSING, f"상품 {item_no} 는 마이박스에 없습니다 — 담기 전에는 이미지를 올리지 "
                                                 "않습니다(--confirm 이면 담고 나서 올립니다).")

        if args.image_file and not upload_only:
            remember_form(item_no, editor.open_with_login(item_no))
            edits.image_url = editor.upload_thumb(item_no, args.image_file)
            print(f"· 대표이미지 업로드 → {edits.image_url}", file=sys.stderr)

        res = run(editor, item_no, edits, confirm=confirm,
                  upload_only_file=upload_only, extra_file=args.extra_image_file)
        if confirm and not res.mismatches and editor.present([item_no]).missing:
            raise SpeedgoError(EXIT_MISSING, f"{NOT_IN_BOX} — 상품 {item_no} 는 저장 완료가 아닙니다.")
        if confirm and not res.mismatches and (args.image_file or upload_only):
            log_after_image(item_no, edits.image_url or res.uploaded["thumb"], gift_row)
    except SpeedgoError as exc:
        print(exc.message, file=sys.stderr)
        tell_live(args, item_no, False)
        if args.json:
            print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code

    tell_live(args, item_no, not res.mismatches)      # 업로드가 곧 교체라 «바뀐 필드 0개»도 저장된 것이다
    if args.json:
        print(json.dumps(res.as_dict(), ensure_ascii=False))
    else:
        state = "저장 안 함(미리보기)" if not res.saved else ("확인됨" if res.verified else "확인 실패")
        print(f"상품 {res.item_no} · 바뀐 필드 {len(res.changed)}개 · {state}"
              + (f" · 상단 홍보 {res.top_removed}장 뺌" if res.top_removed else ""))
        if res.uploaded:
            print(f"업로드: {res.uploaded}")

    if res.mismatches:
        return EXIT_UNVERIFIED
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(synced(main, speedgo="save"))
