#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""냥아모 삭제 대기 큐 → 스피드고 마이박스 «실제 삭제» HTTP 스크립트.

용도
- 냥아모 미니앱(ID 는 install_config.py)의 `curation_delete_queue`(status=pending)에
  쌓인 상품을 스피드고전송기 2.0 마이박스에서 실제로 지우고, 지운 것만 큐에 `done` 으로 알린다(ack).
- 또는 `--item-no` 로 지정한 상품번호만 지운다(사람이 직접 확인한 1회성 처리).

이 스크립트가 아는 «실제» 엔드포인트 (브라우저·실계정으로 실측)
1. 로그인 — 스피드고에는 자체 로그인이 없고, 아래 순서가 모두 필요하다.
   ⓪ GET  {speedgo}/                       ← 스피드고 세션(PHPSESSID)을 «먼저» 만든다.
                                              이걸 건너뛰면 로그인은 되는데 마이박스가 계속 로그아웃 껍데기로 온다.
   ① GET  {login}/main/member/mem_formLogin.php?back=<base64({speedgo})>
          login 기본 호스트는 도매매 `https://domeme.domeggook.com`.
          (옛 `www.domeggook.com/ssl/member/mem_loginForm.php` 는 회원 세션만 만들고 스피드고에는 효과가 없다.)
   ② POST {login}/main/member/mem_ing.php
          mode=mongoLogin, encording=utf8, back=<base64>, extCookie=, id, pass, loginKeep=on
          (비밀번호는 폼에 평문으로 실린다. 성공 응답에 `event:'login'` 과 `?login=pc` 리다이렉트가 있다)
   ③ GET  https://domeggook.com/main/common/jscript/js_login.php?callback=gettingMemberInfo
          → `gettingMemberInfo({"logged":true,"id":…,"grade":"c",…})` — 스피드고가 요구하는 «회원 정보»
   ④ POST {speedgo}/ajax/ajax_login.php
          mode=login + arr[id]=…&arr[name]=…&arr[grade]=… (jQuery `data:{mode:'login', arr:m}` 와 같은 모양)
          → `{"refresh":"…","arr":{"ngm_sId":"…","dmm_id":"…",…}}`
          arr 를 JSON 문자열 하나로 보내면 서버가 `{` 한 글자만 읽어 `dmm_id:"{"` 가 된다 — `arr[필드]` 로 나눠 보낸다.
2. 마이박스 목록 (= 세션 판정 + 상품 존재 판정)
   GET  {speedgo}/mybox/mb_saveList.php?pagenum=0            (전체 — 쪽 번호는 0부터)
   GET  {speedgo}/mybox/mb_saveList.php?pagenum=0&itemNos=<상품번호 콤마목록>
        → 그 번호들만 걸러 `(총 N건 …)` 로 응답한다. 상품번호별 존재 판정은 `itemNos=<번호>` 로 1건씩.
        총계 표기: `(총 <span …>123</span>건 / 선택상품수 0건)` — 숫자가 span 안에 있다.
        행 체크박스: <input type="checkbox" name="item[]" value="<상품번호>">
        로그아웃 상태면 «로그아웃 껍데기»(각 메뉴가 `javascript:alert('로그인후 이용하세요')`).
   * 「상세페이지편집」 팝업(`popup_editProduct.php`)은 **로그인 없이도** 상품 데이터를 렌더한다
     (마이박스에서 지운 상품도 값이 그대로 보인다). 그래서 존재·세션 판정에 쓰면 안 된다.
3. 선택삭제 (= 화면의 JS `deleteItem()`)
   POST {speedgo}/mybox/mb_handleIng.php   (form `mkForm`, method=post)
        mode=deleteItem
        item[]=<상품번호>   (체크된 것만, 여러 개면 반복)
        → 성공 시 `alert("삭제되었습니다")` 를 띄우고 마이박스 목록으로 돌아온다.
   * 이 응답은 **로그인 없이도** `alert("삭제되었습니다")` 로 온다(없는 번호·무로그인 모두). 그래서 응답 문구만으로는
     «정말 지워졌는지» 알 수 없다 — 삭제 뒤 `itemNos` 로 목록을 다시 읽어 사라진 것만 성공으로 본다.
   폼의 `sNitem[]`(마켓 필터)·`snCheck` 는 상품 선택과 무관하므로 보내지 않는다(남아 있을 때만 한 번 더 붙인다).

지키는 선
- 지우는 대상은 **넘겨받은 상품번호와 정확히 일치하는 행**뿐이다. `selectAll`·`delMyboxAllData`·
  `전체품절상품삭제` 같은 mode 는 코드에 없다(상수 DELETE_MODE 하나만 쓴다).
- 지우기 전에 마이박스에서 그 상품번호가 «지금 있는지» `itemNos` 로 확인하고, 확인된 것만 지운다.
  지운 뒤 같은 방법으로 다시 읽어 «사라진 것»만 성공으로 보고하고, 그 성공분만 큐에 ack 한다(실패는 failed + note).
- 지운 뒤에도 남아 있으면 화면이 함께 보내는 부가 필드(`snCheck`, `sNitem[]`)를 붙여 **한 번만** 더
  보낸다(같은 번호를 두 번 지우는 것은 무해 — 멱등).
- 기본이 `--dry-run` 이다. 실제 삭제는 `--confirm` 을 줘야 한다.
- 한 번에 MAX_ITEMS(기본 50)건을 넘으면 아무것도 지우지 않고 멈춘다.
- `스피드고전송`·`쇼피전송`·결제는 이 스크립트에 존재하지 않는다.

자격증명
- 환경변수 `DOMEGGOOK_ID` / `DOMEGGOOK_PW` 에서 읽는다. 값은 stdout·로그·예외문·결과 JSON 어디에도 쓰지 않는다.
- 금고(`vault`)의 «사이트 로그인» 비밀번호는 셸로 넘어오지 않는다(페이지에 채우는 용도). 그래서 이 스크립트를
  무인 실행하려면 같은 값을 «이름 있는 비밀»(예: `DOMEGGOOK_PW`)로 저장해 두고
  `DOMEGGOOK_PW="$DOMEGGOOK_PW" python3 scripts/speedgo_mybox_delete.py ...` 로 넘긴다.
- 로그인 세션은 `--session-cache`(기본 `scripts/.speedgo-session.json`, 0600)에 남겨 매 실행마다
  로그인하지 않는다. 도매매는 «처음 보는 환경» 로그인에 본인확인을 요구할 수 있어 로그인 횟수를 줄이는 편이 안전하다.

쓰는 법
    # 1) 대기 큐를 읽어 «무엇이 지워질지» 만 확인 (삭제 없음)
    python3 scripts/speedgo_mybox_delete.py --from-queue --dry-run

    # 2) 대기 큐 처리 (실제 삭제 + ack)
    python3 scripts/speedgo_mybox_delete.py --from-queue --confirm

    # 3) 지정 상품번호만 (사람이 확인한 1회성)
    python3 scripts/speedgo_mybox_delete.py --item-no 12345678,12345679 --confirm

    # 4) 마이박스에 그 상품이 아직 있는지만 보기
    python3 scripts/speedgo_mybox_delete.py --item-no 12345678 --dry-run

종료코드
    0  전부 성공 (지울 것이 없었던 경우 포함)
    2  사용법·입력 오류 (상품번호 없음 · 상한 초과 · 자격증명 없음)
    3  연결·응답 실패 (네트워크 · 예상 밖 HTML · 목록 파싱 실패)
    4  로그인 필요/실패 (자격증명 거부 · 본인확인 요구 · 세션 만료)
    5  일부 실패 (지우지 못한 항목이 있음 — 큐에는 failed 로 남는다)
    6  대상이 마이박스에 없음 (이미 지워졌거나 다른 계정)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http.cookiejar import DefaultCookiePolicy
from typing import Iterable, Sequence
from urllib.parse import quote, urljoin, urlparse

import requests
from requests.cookies import create_cookie

from install_config import app_id

# ---- 확인된 상수 (실측) ------------------------------------------
DEFAULT_SPEEDGO = "https://speedgo.domeggook.com"
DEFAULT_LOGIN = "https://domeme.domeggook.com"          # 도매매(domeme) 통합 로그인
DEFAULT_JS_LOGIN = "https://domeggook.com/main/common/jscript/js_login.php"
LOGIN_FORM_PATH = "/main/member/mem_formLogin.php"
LOGIN_POST_PATH = "/main/member/mem_ing.php"
JS_LOGIN_CALLBACK = "gettingMemberInfo"
AJAX_LOGIN_PATH = "/ajax/ajax_login.php"
MYBOX_PATH = "/mybox/mb_saveList.php"
HANDLE_PATH = "/mybox/mb_handleIng.php"
DELETE_MODE = "deleteItem"          # 허용하는 유일한 mode
ITEM_FIELD = "item[]"
MAX_ITEMS_DEFAULT = 50
QUEUE_GET = "GET api/curation/delete-queue?status=pending"
QUEUE_ACK = "POST api/curation/delete-queue/ack"
DEFAULT_SESSION_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                     ".speedgo-session.json")

EXIT_OK, EXIT_USAGE, EXIT_NETWORK, EXIT_AUTH, EXIT_PARTIAL, EXIT_MISSING = 0, 2, 3, 4, 5, 6

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36")

# 행 체크박스: 속성 순서가 달라도 잡는다.
_ITEM_RE_A = re.compile(r'<input[^>]*name=["\']item\[\]["\'][^>]*value=["\'](\d+)["\']', re.I)
_ITEM_RE_B = re.compile(r'<input[^>]*value=["\'](\d+)["\'][^>]*name=["\']item\[\]["\']', re.I)
# 총계: `(총 <span …>123</span>건 …)` — 숫자가 태그 안에 들어 있다.
SUPPLY_ROWS = 20                       # 마이박스 목록 한 쪽의 줄 수
_TOTAL_RE = re.compile(r'총\s*(?:<[^>]*>\s*)*([\d,]+)\s*(?:</[^>]*>\s*)*건')
_ALERT_RE = re.compile(r"alert\(\s*(['\"])(.*?)\1", re.S)
_JSONP_RE = re.compile(r"gettingMemberInfo\((\{.*\})\)", re.S)


class SpeedgoError(Exception):
    """스크립트가 스스로 멈춘 이유. code 는 종료코드."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---- HTML 해석 -------------------------------------------------------------
def parse_item_nos(html: str) -> list[str]:
    """목록 HTML 에서 상품번호(체크박스 value)를 등장 순서대로 뽑는다."""
    found: list[tuple[int, str]] = []
    for rx in (_ITEM_RE_A, _ITEM_RE_B):
        for m in rx.finditer(html):
            found.append((m.start(), m.group(1)))
    found.sort(key=lambda x: x[0])
    out: list[str] = []
    for _, no in found:
        if no not in out:
            out.append(no)
    return out


def parse_total(html: str) -> int | None:
    m = _TOTAL_RE.search(html)
    return int(m.group(1).replace(",", "")) if m else None


class _Cells(HTMLParser):
    """표마다 줄마다 {th 글들, td 글들, no 상품번호} — 칸 안에 든 표의 글은 바깥 칸에도 넣는다."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self.open = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            self.open.append({"rows": [], "cell": None})
            self.tables.append(self.open[-1])
        elif self.open and tag == "tr":
            self.open[-1]["rows"].append({"th": [], "td": [], "no": ""})
            self.open[-1]["cell"] = None
        elif self.open and tag in ("th", "td") and self.open[-1]["rows"]:
            cells = self.open[-1]["rows"][-1][tag]
            cells.append("")
            self.open[-1]["cell"] = (cells, len(cells) - 1)
        elif tag == "input" and a.get("name") == "item[]":
            for t in self.open:
                if t["rows"]:
                    t["rows"][-1]["no"] = (a.get("value") or "").strip()

    def handle_endtag(self, tag):
        if tag == "table" and self.open:
            self.open.pop()

    def handle_data(self, data):
        for t in self.open:
            if t["cell"]:
                cells, i = t["cell"]
                cells[i] += data


def table_rows(html: str, name: str) -> list[tuple[str, dict[str, str]]]:
    """name 칸이 있는 상품 표의 줄 [(상품번호, {칸 이름: 글})] — 목록마다 칸 수와 순서가 달라 이름으로 찾는다. 머리와 칸 수가 다른 줄은 어림하지 않고 뺀다."""
    p, out = _Cells(), []
    p.feed(html)
    for t in p.tables:
        heads = None
        for row in t["rows"]:
            names = [re.sub(r"\s+", "", h) for h in row["th"] or row["td"]]
            if name in names:
                heads = names
            elif heads and row["no"] and len(row["td"]) == len(heads):
                out.append((row["no"], {h: " ".join(c.split()) for h, c in zip(heads, row["td"])}))
    return out


def parse_supply(html: str) -> dict[str, int]:
    """목록의 공급가 {상품번호: 원} — 마이박스는 «공급가», 다른 목록은 «도매매공급가». 못 찾은 줄은 뺀다."""
    out = {}
    for name in ("공급가", "도매매공급가"):
        for no, cells in table_rows(html, name):
            got = re.search(r"([\d,]+)\s*원?", cells[name])       # 공급가가 바뀐 줄은 지금 값 뒤에 «변경전가격»이 붙는다
            if got and int(got[1].replace(",", "") or 0):
                out[no] = int(got[1].replace(",", ""))
    return out


def supply_shape(html: str) -> str:
    """상품 줄은 있는데 공급가를 못 읽었을 때 — 화면이 어떻게 달라졌는지 한 줄(다음에 고칠 단서)."""
    p, heads = _Cells(), 0
    p.feed(html)
    for t in p.tables:
        for row in t["rows"]:
            cells = [re.sub(r"\s+", "", h) for h in row["th"] or row["td"]]
            if "공급가" in cells or "도매매공급가" in cells:
                heads = len(cells)
            elif row["no"]:
                return "공급가 칸을 못 읽음(머리 %d칸 · 줄 %d칸)" % (heads, len(row["td"]))
    return "상품 표를 못 읽음"


def looks_logged_out(html: str) -> bool:
    """로그아웃 상태 신호. 마이박스 메뉴가 alert 로 바뀌고 목록이 비어 있다."""
    return "로그인후 이용하세요" in html


def alerts_in(html: str) -> list[str]:
    return [m.group(2) for m in _ALERT_RE.finditer(html)]


def parse_member_jsonp(text: str) -> dict:
    """`gettingMemberInfo({...});` 에서 회원 정보 dict 를 꺼낸다."""
    m = _JSONP_RE.search(text)
    if not m:
        return {}
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


# ---- 스피드고/도매매 클라이언트 ---------------------------------------------
@dataclass
class Found:
    total: int | None = None            # 전체(또는 필터) 총계
    item_nos: list[str] = field(default_factory=list)
    present: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def login_id() -> str:
    return (os.environ.get("DOMEGGOOK_ID") or os.environ.get("SPEEDGO_ID") or "").strip()


def login_password() -> str:
    return os.environ.get("DOMEGGOOK_PW") or os.environ.get("SPEEDGO_PW") or ""


def account_key(user: str = "") -> str:
    """세션 캐시가 누구 것인지 — 아이디 원문은 적지 않는다."""
    user = (user or login_id()).lower()
    return hashlib.sha256(user.encode("utf-8")).hexdigest() if user else ""


COOKIE_KEYS = ("name", "value", "domain", "path", "secure", "expires")


class OffsiteRedirect(requests.RequestException):
    """도매꾹·스피드고 밖으로 넘기는 응답."""


class SafeSession(requests.Session):
    """정해 둔 호스트(와 그 아래) 안에서만 리다이렉트를 따라간다 — 쿠키·비밀번호가 다른 곳으로 가지 않게."""

    def __init__(self, hosts: Iterable[str]):
        super().__init__()
        self.hosts = tuple(hosts)

    def prepare_request(self, request):
        """도메인을 밝히지 않은 쿠키는 브라우저처럼 그 호스트에만 보낸다 — requests 는 요청마다 기본 규칙의 새 쿠키 통을 써서 여기서 다시 고른다."""
        ready = super().prepare_request(request)
        ready._cookies.set_policy(DefaultCookiePolicy(strict_ns_domain=DefaultCookiePolicy.DomainStrictNonDomain))
        ready.headers.pop("Cookie", None)
        ready.prepare_cookies(ready._cookies)
        return ready

    def get_redirect_target(self, resp):
        target = super().get_redirect_target(resp)
        if target:
            host = urlparse(urljoin(resp.url, target)).hostname or ""
            if not any(host == h or host.endswith("." + h) for h in self.hosts):
                raise OffsiteRedirect("offsite")
        return target


class Speedgo:
    wrong_set = ""                                  # 고른 사업자의 로그인이 아니면 멈출 까닭(login_sets.check)

    def __init__(self, speedgo_base: str = DEFAULT_SPEEDGO, login_base: str = DEFAULT_LOGIN,
                 session_cache: str | None = DEFAULT_SESSION_CACHE, timeout: float = 30.0,
                 js_login_url: str = DEFAULT_JS_LOGIN):
        self.speedgo = speedgo_base.rstrip("/")
        self.login_base = login_base.rstrip("/")
        self.js_login_url = js_login_url
        self.session_cache = session_cache
        self.timeout = timeout
        self.s = SafeSession(("domeggook.com", *(urlparse(u).hostname or "" for u in (self.speedgo, self.login_base))))
        self.s.headers.update({"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
        self.account = account_key()
        self._load_session()
        from login_sets import check                     # 사업자별 로그인 세트 — 고른 사업자의 것이 아니면 스피드고에 가지 않는다
        self.wrong_set = check(account_key() or self.account)

    def require_own(self) -> None:
        """금고의 아이디와 저장된 로그인이 같은 계정인지 — 누구 것인지 모르면 멈춘다."""
        self._own_set()
        if self.account != account_key():
            raise SpeedgoError(EXIT_AUTH, "저장된 스피드고 로그인이 어느 계정 것인지 확인할 수 없습니다 — 금고의 DOMEGGOOK_ID·DOMEGGOOK_PW 를 함께 넣어 다시 로그인하게 해 주세요.")

    # --- 세션 캐시 --------------------------------------------------------
    CACHE_VERSION = 3      # 3 = 쿠키를 도메인·경로까지 적은 세션. 2 는 이름·값뿐이라 이어받아 고쳐 적고, 더 옛것은 버린다.

    def _load_session(self) -> None:
        if not self.session_cache or not os.path.exists(self.session_cache):
            return
        try:
            with open(self.session_cache, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, ValueError):
            return  # 깨진 캐시는 조용히 버린다.
        if not isinstance(data, dict) or data.get("v") not in (2, self.CACHE_VERSION):
            return  # 3단계 로그인 시절 캐시는 쓰지 않는다 — 한 번 다시 로그인한다.
        owner = str(data.get("account") or "")
        if self.account and owner != self.account and (owner or login_password()):      # 기록도 비밀번호도 없으면 쓰던 세션이 유일한 길이다
            return  # 금고의 계정이 바뀌었다(또는 누구의 세션인지 모른다) — 그 계정으로 다시 로그인한다.
        self.account = owner                             # 빈 값 = 누구 것인지 모른다(마켓 키 읽기는 이때 멈춘다)
        cookies = data.get("cookies")
        old = isinstance(cookies, dict)
        if old:                                          # 어디 쿠키인지 모른다 — 스피드고 호스트에만 보낸다
            home = urlparse(self.speedgo)
            cookies = [{"name": k, "value": v, "domain": home.hostname, "path": "/", "secure": home.scheme == "https"}
                       for k, v in cookies.items() if isinstance(v, str)]
        for c in cookies if isinstance(cookies, list) else []:
            if isinstance(c, dict) and c.get("domain"):
                cookie = create_cookie(**{k: c.get(k) for k in COOKIE_KEYS})
                cookie.domain_specified = cookie.domain.startswith(".")
                self.s.cookies.set_cookie(cookie)
        if old:
            self._save_session()

    def _save_session(self) -> None:
        if not self.session_cache:
            return
        try:
            data = {"v": self.CACHE_VERSION, "account": self.account,
                    "cookies": [{k: getattr(c, k) for k in COOKIE_KEYS} for c in self.s.cookies]}
            path = self.session_cache
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
            os.replace(tmp, path)
        except OSError:
            pass

    # --- 요청 -------------------------------------------------------------
    def _own_set(self) -> None:
        if self.wrong_set:
            raise SpeedgoError(EXIT_AUTH, self.wrong_set)

    def _get(self, url: str, **kw) -> requests.Response:
        self._own_set()
        try:
            return self.s.get(url, timeout=self.timeout, **kw)
        except requests.RequestException as exc:
            raise SpeedgoError(EXIT_NETWORK, f"연결 실패: {type(exc).__name__}") from exc

    def _post(self, url: str, data, **kw) -> requests.Response:
        self._own_set()
        try:
            return self.s.post(url, data=data, timeout=self.timeout, **kw)
        except requests.RequestException as exc:
            raise SpeedgoError(EXIT_NETWORK, f"연결 실패: {type(exc).__name__}") from exc

    # --- 로그인 (스피드고 세션 → 도매매 → 회원 정보 → 스피드고 로그인) --------
    def login(self, user: str | None = None, password: str | None = None) -> None:
        user = user or login_id()
        password = password or login_password()
        if not user or not password:
            raise SpeedgoError(
                EXIT_USAGE,
                "로그인 정보가 없습니다. 환경변수 DOMEGGOOK_ID / DOMEGGOOK_PW 로 넘겨 주세요 "
                "(비밀번호는 금고의 «이름 있는 비밀»에서 주입 — 사이트 로그인 비밀번호는 셸로 넘어오지 않습니다).")

        # ⓪ 스피드고 세션을 먼저 만든다(이걸 빼면 마이박스가 계속 로그아웃으로 온다).
        home = self._get(self.speedgo + "/")
        if home.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"스피드고 홈 응답 {home.status_code}")

        # ① 도매매 로그인 폼 (back=스피드고 주소 base64)
        back = base64.b64encode(self.speedgo.encode("utf-8")).decode("ascii")
        form_url = f"{self.login_base}{LOGIN_FORM_PATH}?back={quote(back, safe='')}"
        form = self._get(form_url)
        if form.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"로그인 폼 응답 {form.status_code}")

        # ② 도매매 통합 로그인
        r = self._post(self.login_base + LOGIN_POST_PATH,
                       data={"mode": "mongoLogin", "encording": "utf8", "back": back,
                             "extCookie": "", "id": user, "pass": password, "loginKeep": "on"},
                       headers={"Referer": form_url})
        if r.status_code >= 500:
            raise SpeedgoError(EXIT_NETWORK, f"로그인 응답 {r.status_code}")

        # ③ 도매매 회원 정보 (스피드고가 요구하는 arr)
        member = self.fetch_member()
        if not member.get("logged"):
            raise SpeedgoError(
                EXIT_AUTH,
                "로그인하지 못했습니다(아이디/비밀번호 불일치 또는 처음 보는 환경 본인확인 요구). "
                "도매매 화면에서 로그인 환경을 한 번 승인한 뒤 다시 실행하거나, 브라우저+금고 경로로 처리하세요.")

        # ④ 스피드고 로그인 (mode=login + arr[필드])
        pair = self.speedgo_login(member)
        if (pair.get("dmm_id") or "").strip().lower() != user.strip().lower():
            raise SpeedgoError(
                EXIT_AUTH,
                "스피드고 세션이 열리지 않았습니다(사업자회원 전용이거나 회원 정보가 거부됨). "
                "도매매에서 사업자회원 상태를 확인한 뒤 다시 실행하세요.")
        self.account = account_key(user)
        self._save_session()

    def fetch_member(self) -> dict:
        r = self._get(self.js_login_url, params={"callback": JS_LOGIN_CALLBACK})
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"회원 정보 응답 {r.status_code}")
        r.encoding = r.encoding or "utf-8"
        return parse_member_jsonp(r.text)

    def speedgo_login(self, member: dict) -> dict:
        data: list[tuple[str, str]] = [("mode", "login")]
        for key, value in member.items():
            if isinstance(value, bool):
                text = "true" if value else "false"
            elif value is None:
                text = ""
            else:
                text = str(value)
            data.append((f"arr[{key}]", text))
        r = self._post(self.speedgo + AJAX_LOGIN_PATH, data=data,
                       headers={"Referer": self.speedgo + "/",
                                "X-Requested-With": "XMLHttpRequest"})
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"스피드고 로그인 응답 {r.status_code}")
        try:
            payload = r.json()
        except ValueError:
            return {}
        arr = payload.get("arr") if isinstance(payload, dict) else {}
        return arr if isinstance(arr, dict) else {}

    # --- 목록 조회 --------------------------------------------------------
    def list_page(self, item_nos: Iterable[str] | None = None, sw: str | None = None,
                  sf: str = "subject") -> tuple[str, int | None, list[str]]:
        """마이박스 목록 한 페이지. (html, 총계, 행 상품번호들)"""
        params: dict[str, str] = {"pagenum": "0"}      # 쪽 번호는 0부터 — 1 이면 번호로 거른 목록은 총계만 맞고 줄이 비어 온다
        if item_nos:
            params["itemNos"] = ",".join(item_nos)
        if sw:
            params["sf"] = sf
            params["sw"] = sw
        r = self._get(self.speedgo + MYBOX_PATH, params=params)
        if r.status_code != 200:
            raise SpeedgoError(EXIT_NETWORK, f"마이박스 목록 응답 {r.status_code}")
        r.encoding = "utf-8"
        if looks_logged_out(r.text):
            raise SpeedgoError(EXIT_AUTH, "마이박스가 로그아웃 상태로 응답했습니다.")
        total = parse_total(r.text)
        if total is None:
            raise SpeedgoError(EXIT_NETWORK, "마이박스 목록을 해석하지 못했습니다(예상 밖 HTML).")
        return r.text, total, parse_item_nos(r.text)

    def is_logged_in(self) -> bool:
        try:
            self.list_page()
            return True
        except SpeedgoError as exc:
            if exc.code == EXIT_AUTH:
                return False
            raise

    def ensure_login(self) -> None:
        if self.is_logged_in():
            return
        self.login()
        if not self.is_logged_in():
            raise SpeedgoError(EXIT_AUTH, "로그인 뒤에도 마이박스가 로그아웃 상태로 응답했습니다.")

    def total(self) -> int:
        return self.list_page()[1] or 0

    def supply(self, item_nos: Sequence[str]) -> tuple[dict[str, int], str]:
        """지금 공급가 → ({상품번호: 원}, 못 읽은 까닭). 한 쪽이 20줄이라 그만큼씩 묻는다."""
        out: dict[str, int] = {}
        why = ""
        for k in range(0, len(item_nos), SUPPLY_ROWS):
            nos = list(item_nos[k:k + SUPPLY_ROWS])
            html, _, rows = self.list_page(nos)
            out.update({n: p for n, p in parse_supply(html).items() if n in nos})
            lost = [n for n in nos if n not in out]
            if lost and not why:
                why = supply_shape(html) if set(lost) & set(rows) else "마이박스 목록에 없음"
        return out, why

    def present(self, item_nos: Sequence[str]) -> Found:
        """이 상품번호들이 지금 마이박스에 있는지. `itemNos` 필터의 총계로 판정한다."""
        found = Found()
        if not item_nos:
            return found
        found.total = self.list_page(item_nos=item_nos)[1]
        if found.total is not None and found.total == len(item_nos):
            found.present = list(item_nos)       # 전부 있음 — 한 번에 확인 끝
            return found
        if not found.total:
            found.missing = list(item_nos)       # 전부 없음
            return found
        # 일부만 있음 — 번호별로 한 건씩 확인한다(정확도 우선, 상한 50건).
        for no in item_nos:
            if (self.list_page(item_nos=[no])[1] or 0) >= 1:
                found.present.append(no)
            else:
                found.missing.append(no)
        return found

    # --- 삭제 -------------------------------------------------------------
    # 화면이 함께 보내는 «상품 선택과 무관한» 기본값들. 첫 요청은 최소 형식으로 보내고,
    # 그래도 목록에 남아 있으면 이 값을 붙여 한 번만 다시 보낸다(같은 번호를 두 번 지워도 무해).
    AUX_FIELDS: tuple[tuple[str, str], ...] = (
        ("snCheck", "1"),
        ("sNitem[]", "ss"), ("sNitem[]", "es"), ("sNitem[]", "lo"),
        ("sNitem[]", "iac"), ("sNitem[]", "gmkt"), ("sNitem[]", "plto"),
        ("sNitem[]", "temu"), ("sNitem[]", "grip"),
    )

    def delete(self, item_nos: Sequence[str], include_aux: bool = False) -> requests.Response:
        if not item_nos:
            raise SpeedgoError(EXIT_USAGE, "지울 상품번호가 없습니다.")
        data: list[tuple[str, str]] = [("mode", DELETE_MODE)]
        data += [(ITEM_FIELD, no) for no in item_nos]
        if include_aux:
            data += list(self.AUX_FIELDS)
        r = self._post(self.speedgo + HANDLE_PATH, data=data,
                       headers={"Referer": self.speedgo + MYBOX_PATH},
                       allow_redirects=True)
        if r.status_code >= 400:
            raise SpeedgoError(EXIT_NETWORK, f"삭제 요청 응답 {r.status_code}")
        r.encoding = "utf-8"
        if looks_logged_out(r.text):
            raise SpeedgoError(EXIT_AUTH, "삭제 요청이 로그아웃 상태로 응답했습니다 — 지워지지 않았습니다.")
        # 주의: `alert("삭제되었습니다")` 는 로그인 없이·없는 번호에도 온다 — 성공 판정에 쓰지 않는다.
        return r


# ---- 냥아모 큐 -------------------------------------------------------------
def run_cmd(cmd: str) -> str:
    try:
        proc = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SpeedgoError(EXIT_NETWORK, f"명령 실행 실패: {type(exc).__name__}") from exc
    if proc.returncode != 0:
        raise SpeedgoError(EXIT_NETWORK, f"명령이 실패했습니다(종료 {proc.returncode}): {cmd.split()[0]}")
    return proc.stdout


def _saved_body(body):
    """긴 답(40KB 안팎부터)은 mini-app 이 본문을 tool-results/ 파일에 두고 {"omitted","saved_to"} 만 돌려준다(12-26) → 그 파일의 본문. 그 폴더 밖은 읽지 않는다."""
    name = body.get("saved_to") if isinstance(body, dict) and body.get("omitted") else None
    if not isinstance(name, str):
        return body
    for base in ("/workspace", os.getcwd()):
        room = os.path.realpath(os.path.join(base, "tool-results"))
        path = os.path.realpath(os.path.join(base, name))
        if path.startswith(room + os.sep) and os.path.isfile(path):
            with open(path, encoding="utf-8") as fh:
                return fh.read()
    raise SpeedgoError(EXIT_NETWORK, "미니앱의 긴 답을 둔 파일을 찾지 못했습니다.")


def unwrap_mini_app(stdout: str) -> dict:
    """`mini-app call` 의 봉투({ok,data:{body:"{...}"}})에서 본문 JSON 을 꺼낸다."""
    try:
        outer = json.loads(stdout)
    except ValueError as exc:
        raise SpeedgoError(EXIT_NETWORK, "미니앱 응답을 읽지 못했습니다.") from exc
    if isinstance(outer, dict) and isinstance(outer.get("data"), dict):
        body = _saved_body(outer["data"].get("body"))
        if isinstance(body, str):
            try:
                return json.loads(body)
            except ValueError:
                pass
        if isinstance(body, dict):
            return body
        if outer["data"].get("status") not in (None, 200):
            raise SpeedgoError(EXIT_NETWORK, f"미니앱 응답 상태 {outer['data'].get('status')}")
        return outer["data"]
    return outer if isinstance(outer, dict) else {}


@dataclass
class QueueItem:
    id: int
    item_no: str
    title: str = ""
    biz_id: str = ""

    @property
    def label(self) -> str:
        return f"#{self.id} {self.item_no} {self.title}".strip()


def load_queue_cmd() -> str:
    return (f"mini-app call {app_id()} {QUEUE_GET}")


def read_queue(cmd: str | None = None) -> list[QueueItem]:
    body = unwrap_mini_app(run_cmd(cmd or load_queue_cmd()))
    items = body.get("items") or []
    out: list[QueueItem] = []
    for row in items:
        if not isinstance(row, dict):
            continue
        if (row.get("status") or "pending") != "pending":
            continue
        try:
            qid = int(row.get("id"))
        except (TypeError, ValueError):
            continue
        item_no = str(row.get("item_no") or "").strip()
        if not item_no:
            continue
        out.append(QueueItem(id=qid, item_no=item_no, title=str(row.get("title") or ""),
                             biz_id=str(row.get("biz_id") or "")))
    return out


def ack_queue(ids: Sequence[int], status: str, note: str, cmd: str | None = None) -> dict:
    if not ids:
        return {}
    note = (note or "")[:200].replace('"', "'")
    payload = json.dumps({"ids": list(ids), "status": status, "note": note}, ensure_ascii=False)
    base = cmd or f"mini-app call {app_id()} {QUEUE_ACK}"
    return unwrap_mini_app(run_cmd(f"{base} --data '{payload}'"))


# ---- 실행 ------------------------------------------------------------------
@dataclass
class Result:
    checked: list[dict] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)
    acked_done: list[int] = field(default_factory=list)
    acked_failed: list[int] = field(default_factory=list)
    total_before: int | None = None
    total_after: int | None = None
    dry_run: bool = True

    def as_dict(self) -> dict:
        return {"ok": not self.failed and not self.missing, "dry_run": self.dry_run,
                "checked": self.checked, "deleted": self.deleted, "missing": self.missing,
                "failed": self.failed, "acked_done": self.acked_done,
                "acked_failed": self.acked_failed,
                "total_before": self.total_before, "total_after": self.total_after}


def _dedupe(nos: Iterable[str]) -> list[str]:
    out: list[str] = []
    for no in nos:
        no = str(no).strip()
        if no and no.isdigit() and no not in out:
            out.append(no)
    return out


def _send_delete(speedgo: Speedgo, nos: Sequence[str], include_aux: bool = False):
    """삭제 요청. 세션이 도중에 끊겼으면 한 번 다시 로그인해 같은 삭제를 다시 보낸다(멱등)."""
    try:
        return speedgo.delete(nos, include_aux=include_aux)
    except SpeedgoError as exc:
        if exc.code != EXIT_AUTH:
            raise
        print("· 세션이 오래된 것 같습니다 — 다시 로그인한 뒤 같은 삭제를 한 번 더 보냅니다",
              file=sys.stderr)
        speedgo.login()
        return speedgo.delete(nos, include_aux=include_aux)


def run(item_nos: list[str], queue: list[QueueItem], speedgo: Speedgo, *,
        confirm: bool, ack: bool, queue_ack_cmd: str | None, limit: int) -> Result:
    res = Result(dry_run=not confirm)
    by_no = {q.item_no: q for q in queue}
    nos = _dedupe(item_nos or [q.item_no for q in queue])
    if not nos:
        print("지울 상품이 없습니다(대기 큐가 비어 있음).", file=sys.stderr)
        return res
    if len(nos) > limit:
        raise SpeedgoError(EXIT_USAGE,
                           f"한 번에 {len(nos)}건은 상한({limit}건)을 넘습니다. 나눠서 실행하세요 — 아무것도 지우지 않았습니다.")

    speedgo.ensure_login()

    found = speedgo.present(nos)
    res.total_before = found.total if found.total is not None and len(nos) == 1 else speedgo.total()
    titles = {no: (by_no[no].title if no in by_no else "") for no in nos}
    res.checked = [{"item_no": no, "in_mybox": no in found.present, "title": titles.get(no, "")}
                   for no in nos]
    res.missing = list(found.missing)
    for no in res.missing:
        print(f"· {no} 는 마이박스에 없습니다(이미 지워졌거나 다른 계정){' — ' + titles[no] if titles.get(no) else ''}",
              file=sys.stderr)

    if not confirm:
        if found.present:
            print(f"· [미리보기] 지울 대상 {len(found.present)}건: {', '.join(found.present)} — 실제로 지우려면 --confirm",
                  file=sys.stderr)
        return res

    if not found.present:
        # 지울 것이 아예 없었다 — 목표 상태(마이박스에 없음)는 이미 이루어져 있으므로 큐만 정리한다.
        if ack and queue:
            miss_ids = [by_no[no].id for no in found.missing if no in by_no]
            if miss_ids:
                ack_queue(miss_ids, "done", "마이박스에 없음 — 지울 것이 없었습니다", queue_ack_cmd)
                res.acked_done = miss_ids
        return res

    target = list(found.present)
    _send_delete(speedgo, target)

    # 지운 뒤 같은 번호들로 목록을 다시 읽는다 — 사라진 것만 성공.
    after = speedgo.present(target)
    still = list(after.present)
    if still:
        # 화면이 함께 보내는 기본 필터까지 붙여 한 번만 더 시도한다(멱등).
        print(f"· {len(still)}건이 그대로라 화면과 같은 부가 필드를 붙여 한 번 더 시도합니다", file=sys.stderr)
        _send_delete(speedgo, still, include_aux=True)
        after = speedgo.present(target)
        still = list(after.present)
    res.deleted = [no for no in target if no not in after.present]
    res.total_after = speedgo.total()
    if res.total_before is not None:
        print(f"· 마이박스 총계 {res.total_before} → {res.total_after}건", file=sys.stderr)
    for no in res.deleted:
        print(f"✔ {no} 삭제 확인{' — ' + titles[no] if titles.get(no) else ''}", file=sys.stderr)
    for no in still:
        res.failed.append({"item_no": no, "reason": "삭제 후에도 마이박스 목록에 남아 있음",
                           "title": titles.get(no, "")})
        print(f"✘ {no} 가 아직 마이박스에 있습니다", file=sys.stderr)

    if ack and queue:
        miss_ids = [by_no[no].id for no in found.missing if no in by_no]
        done_ids = [by_no[no].id for no in res.deleted if no in by_no]
        fail_ids = [by_no[no].id for no in still if no in by_no]
        if done_ids or miss_ids:
            note = f"마이박스에서 삭제 확인({len(done_ids)}건)"
            if res.total_before is not None and res.total_after is not None:
                note += f", 총계 {res.total_before}→{res.total_after}건"
            if miss_ids:
                note += f", 이미 없음 {len(miss_ids)}건"
            ack_queue(done_ids + miss_ids, "done", note, queue_ack_cmd)
        if fail_ids:
            ack_queue(fail_ids, "failed", "스피드고 마이박스에서 삭제하지 못했습니다", queue_ack_cmd)
        res.acked_done = done_ids + miss_ids
        res.acked_failed = fail_ids
    return res


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="냥아모 삭제 대기 큐 → 스피드고 마이박스 실제 삭제(HTTP)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="기본은 미리보기입니다. 실제 삭제는 --confirm 이 필요합니다.")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--from-queue", action="store_true", help="냥아모 삭제 대기 큐(status=pending)를 읽어 처리")
    src.add_argument("--item-no", help="지정 상품번호(콤마 구분)만 처리")
    parser.add_argument("--confirm", action="store_true", help="실제로 삭제한다(없으면 미리보기)")
    parser.add_argument("--dry-run", action="store_true",
                        help="미리보기(기본값과 같음 — 확인용으로 명시)")
    parser.add_argument("--no-ack", action="store_true", help="큐를 done/failed 로 바꾸지 않는다")
    parser.add_argument("--limit", type=int, default=MAX_ITEMS_DEFAULT, help=f"1회 상한(기본 {MAX_ITEMS_DEFAULT})")
    parser.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
    parser.add_argument("--login-base", default=DEFAULT_LOGIN,
                        help="도매매 로그인 호스트(기본 https://domeme.domeggook.com)")
    parser.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN,
                        help="도매매 회원 정보 JSONP 주소(기본 domeggook.com js_login.php)")
    parser.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE,
                        help="로그인 세션 캐시 파일(기본 scripts/.speedgo-session.json)")
    parser.add_argument("--no-session-cache", action="store_true", help="세션 캐시를 읽지도 쓰지도 않는다")
    parser.add_argument("--queue-get-cmd", default=None, help="큐 조회 명령(기본: mini-app call …GET)")
    parser.add_argument("--queue-ack-cmd", default=None, help="큐 확정 명령(기본: mini-app call …POST …/ack)")
    parser.add_argument("--json", action="store_true", help="결과를 JSON 한 덩어리로 출력")
    args = parser.parse_args(argv)
    if args.dry_run and args.confirm:
        print("--dry-run 과 --confirm 은 함께 쓸 수 없습니다.", file=sys.stderr)
        return EXIT_USAGE
    confirm = args.confirm and not args.dry_run

    item_nos: list[str] = []
    if args.item_no:
        item_nos = _dedupe(args.item_no.split(","))
        if not item_nos:
            print("--item-no 에 숫자 상품번호가 없습니다.", file=sys.stderr)
            return EXIT_USAGE
        if len(item_nos) > args.limit:
            print(f"상품번호가 상한({args.limit})을 넘습니다 — 아무것도 지우지 않았습니다.", file=sys.stderr)
            return EXIT_USAGE

    speedgo = Speedgo(speedgo_base=args.speedgo_base, login_base=args.login_base,
                      session_cache=None if args.no_session_cache else args.session_cache,
                      js_login_url=args.js_login_url)
    try:
        queue: list[QueueItem] = []
        if args.from_queue:
            queue = read_queue(args.queue_get_cmd)
            if not queue:
                print("삭제 대기 큐가 비어 있습니다(pending 0).", file=sys.stderr)
                if args.json:
                    print(json.dumps(Result().as_dict(), ensure_ascii=False))
                return EXIT_OK
            print(f"대기 큐 {len(queue)}건: " + ", ".join(q.item_no for q in queue), file=sys.stderr)

        res = run(item_nos, queue, speedgo, confirm=confirm, ack=not args.no_ack,
                  queue_ack_cmd=args.queue_ack_cmd, limit=args.limit)
    except SpeedgoError as exc:
        print(exc.message, file=sys.stderr)
        if args.json:
            print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code

    if args.json:
        print(json.dumps(res.as_dict(), ensure_ascii=False))
    else:
        print(f"확인 {len(res.checked)} · 삭제 {len(res.deleted)} · 없음 {len(res.missing)} · 실패 {len(res.failed)}"
              + (" (미리보기)" if res.dry_run else ""))
        if res.acked_done or res.acked_failed:
            print(f"큐 확정: done {res.acked_done or '-'} / failed {res.acked_failed or '-'}")

    if res.failed:
        return EXIT_PARTIAL
    if res.missing and not res.deleted:
        return EXIT_MISSING
    return EXIT_OK


if __name__ == "__main__":
    from nyangamo_set import synced
    sys.exit(synced(main, speedgo="add"))
