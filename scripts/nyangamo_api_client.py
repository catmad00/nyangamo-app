#!/usr/bin/env python3
"""냥아모(catmad.kr/pickle-api.php) 피클AI 실행 클라이언트.

용도
- 피클 AI 가 `냥아모` 100개 일괄 가공(20개 x 5세트, 세트 사이 10분 휴식)과
  30분 주기 주문 체크를 돌릴 때 쓰는 실행 클라이언트 + CLI.

지키는 것
1. 토큰은 `NYANGAMO_TOKEN_FILE` > 설치 폴더 `.nyangamo/app_token` > 환경변수 `NYANGAMO_AI_TOKEN` 순으로 하나만 쓴다(거절돼도 다음 것으로 넘어가지 않는다). 화면·로그·예외문에 남기지 않는다.
2. 요청 본문은 UTF-8 바이트로 보낸다 — `json.dumps(..., ensure_ascii=False).encode("utf-8")`.
   (서버가 다른 인코딩이면 `ë´ë` 처럼 깨진 한글을 받는다 — 계약 §1-1)
3. 401/403 (`TOKEN_EXPIRED` · `ENTITLEMENT_REQUIRED` · `PROMPT_NOT_OWNED` · `WEB_ONLY`)은 **자동 재시도하지 않고**
   즉시 고유 종료코드 + 한국어 안내로 끝낸다. 모든 실패는 재시도하지 않는다(발주·보고는 비멱등).
   단 하나 예외: `order_report` 의 `503 BUSY` 는 서버가 "같은 보고를 통째로 다시 보내라"고 하는 경우라
   **같은 본문을 그대로** 정해진 횟수만큼 다시 보낸다(보고는 멱등 — 계약 §10-4).
4. `prompt_fetch` 는 로컬 캐시를 먼저 본다 — `fetch_per_day` 30회 한도를 아낀다.
   본문은 캐시 파일(0600)에만 두고 stdout·로그에는 절대 쓰지 않는다.
5. `ban_check` 는 한 요청 20개(각 200자)까지. 더 많으면 20개씩 나눠 부르고 `text_index` 를 이어 붙인다.
6. `order_verify` 는 계약이 정한 마켓 키 12개 밖이면 **보내기 전에** 멈춘다(서버 400 BAD_MARKET 과 같은 취지).
   응답 `why` 의 `REPEATED_IN_REQUEST` 는 «샀다»는 뜻이 아니라 **한 요청 안에서 같은 줄이 두 번 온 것**이므로
   스피드고 정리(신규주문제외) 근거로 절대 쓰지 않는다 — 정리는 `DUPLICATE` 만.
   줄의 식별 키는 `market + market_product_order_no + dome_no`. 필수 4키는
   `market` · `market_product_order_no`(문자열 1~64자, 숫자형 금지) · `market_order_no`(문자열 1~64자)
   · `dome_no`(숫자 문자열 1~10자) 이고, `item_no`/`main_item_no` 를 보내면 `dome_no` 와 같아야 한다.
   `market_ordered_at` 은 `YYYY-MM-DD HH:MM:SS`(한국 시각) 또는 시간대가 붙은 ISO 8601 만 받고,
   없는 줄은 자동 결제 대상이 아니다. 통과한 줄은 `run_id` 로 30분 예약되므로, 응답 `reserve_expires_at` 전에 결제해야 한다.
7. `order_report` 줄은 서버 공식 키 `paid[]` / `failed[]` 의 객체 목록
   (`{market, market_product_order_no, market_order_no, dome_no}`)으로 보낸다.
   응답의 `unverified`·`retry` 도 같은 객체 목록이므로 `report_refs()` 로 읽는다.

종료코드
    0  성공
    2  입력·사용법 오류 (BAD_INPUT / BAD_MARKET / BAD_RECEIVER)
    3  연결·응답 실패 (NETWORK_ERROR / BAD_RESPONSE / ENDPOINT_MISSING)
    4  인증 필요 (NO_TOKEN / AUTH_REQUIRED / TOKEN_EXPIRED / 기기 코드 오류)
    5  이용권 없음 (ENTITLEMENT_REQUIRED / PROMPT_DEMO_EXPIRED)
    6  소유·권한 없음 (PROMPT_NOT_OWNED / FORBIDDEN_BIZ) · 웹 전용 (WEB_ONLY)
    7  기능 꺼짐·미배포 (GIFT_ORDER_DISABLED / LLM_NOT_CONFIGURED / UNKNOWN_ACTION ...)
    8  한도 초과 (QUOTA_EXCEEDED / RATE_LIMITED / DAILY_CAP)
    9  서버 오류 (SERVER / BUSY / 5xx)
   10  결제·포인트 문제 (INSUFFICIENT_POINTS / SOLD_OUT)
   11  이미 처리된 주문 (DUPLICATE — 처음 받은 도매매 주문번호를 함께 확인)
   12  사람 확인 필요 (CHECK — 주문허브 주문과 상품이 맞는지 확실하지 않음 · 자동 재시도 금지)

쓰는 법
    export NYANGAMO_AI_TOKEN="$(vault ...)"     # 금고에서 주입
    python3 scripts/nyangamo_api_client.py health
    python3 scripts/nyangamo_api_client.py whoami
    python3 scripts/nyangamo_api_client.py guides             # 가공 지침 받기(guides/)
    python3 scripts/nyangamo_api_client.py prompt-fetch p2512141033-1a2b
    python3 scripts/nyangamo_api_client.py ban-check --file names.json
    python3 scripts/nyangamo_api_client.py run-report --run-id 20261215-a --prompt-id p... \\
        --set-no 1 --done 20 --ban-hit 3 --failed 0 --note "1세트 완료"
    python3 scripts/nyangamo_api_client.py run-status
    python3 scripts/nyangamo_api_client.py order-owner b_7f3a
    python3 scripts/nyangamo_api_client.py gift-rules b_7f3a
    python3 scripts/nyangamo_api_client.py order-verify b_7f3a --run-id 20261215-1030 \\
        --orders-file orders.json --mode manual --emoney-balance 44728
    python3 scripts/nyangamo_api_client.py order-report b_7f3a --run-id 20261215-1030 \\
        --orders-file orders.json --paid 2026121500123-01 --failed 2026121500124-01 \\
        --emoney-before 44728 --emoney-after 30100
    python3 scripts/nyangamo_api_client.py gift-order b_7f3a --market coupang \\
        --market-product-order-no 2026121500126-01 --market-order-no 2026121500126 \\
        --dome-no 12345678 --qty 1 \\
        --receiver-name 홍길동 --receiver-phone 010-0000-0000 --zip 06236 \\
        --addr1 "서울시 강남구 테헤란로 1" --addr2 "101동 1001호"
    python3 scripts/nyangamo_api_client.py auth-app            # 앱 연결로 대신 받기(먼저 이것)
    python3 scripts/nyangamo_api_client.py auth-start          # device_name="피클 AI 예약"
    python3 scripts/nyangamo_api_client.py auth-poll <device_code> --token-out token.txt

이 파일은 실제 유료 호출을 스스로 하지 않는다(호출은 이 클라이언트를 쓰는 실행 쪽 몫).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import install_config

# ---------------------------------------------------------------------------
# 상수 (계약 값 — 바꾸면 서버와 어긋난다)
# ---------------------------------------------------------------------------
API_BASE_DEFAULT = "https://catmad.kr/pickle-api.php"
API_VERSION = 1

TOKEN_ENV = "NYANGAMO_AI_TOKEN"
TOKEN_FILE_ENV = "NYANGAMO_TOKEN_FILE"
CACHE_DIR_ENV = "NYANGAMO_CACHE_DIR"
CACHE_MAX_AGE_ENV = "NYANGAMO_CACHE_MAX_AGE"
API_BASE_ENV = "NYANGAMO_API_BASE"

API_BASE_OK = re.compile(r"https://catmad\.kr/")      # 토큰·키를 보내도 되는 곳
TEST_ENV = "NYANGAMO_TEST"                            # =1 일 때만 이 컴퓨터의 시험 서버도 — 저장된 토큰은 그래도 안 보낸다
TEST_BASE_OK = re.compile(r"http://(?:127\.0\.0\.1|localhost)(?::\d+)?/")

DEFAULT_DEVICE_NAME = "피클 AI 예약"          # 2차: 예약 실행용 기기 이름(미니앱과 분리)
VERIFY_URL = "https://catmad.kr/pickle-login.php"
LOGIN_HINT = "`auth-app` 으로 앱의 연결을 이어받거나, 안 되면 `auth-start` 로 코드를 받아 승인해 주세요."

FETCH_PER_DAY = 30          # prompt_fetch 하루 상한 (health.limits.fetch_per_day)
BAN_BATCH_MAX = 20          # ban_check 한 요청 최대
BAN_TEXT_MAX = 200          # ban_check 글 하나 최대 길이
RUN_ID_MAX = 40
NOTE_MAX = 100
PROMPT_ID_MAX = 64
DEFAULT_CACHE_MAX_AGE = 6 * 3600   # cache_until 이 없을 때만 쓰는 상한(계약: <=6시간)

KST = timezone(timedelta(hours=9))

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NETWORK = 3
EXIT_AUTH = 4
EXIT_ENTITLEMENT = 5
EXIT_NOT_OWNED = 6
EXIT_FEATURE_OFF = 7
EXIT_LIMIT = 8
EXIT_SERVER = 9
EXIT_PAYMENT = 10
EXIT_CONFLICT = 11       # 이미 처리된 주문(DUPLICATE) — 새로 발주하지 말 것
EXIT_HUMAN = 12          # 사람 확인 필요(CHECK) — 자동 재시도·자동 발주 금지

# order_verify · gift_order 가 받는 마켓 키(계약 §10-3). 밖의 값은 보내기 전에 멈춘다.
MARKET_KEYS = ("smartstore", "esm", "coupang", "elevenst", "lotteon", "toss",
               "kakao", "ably", "zigzag", "domeggook", "ownerclan", "ohouse")
MARKET_LABEL = {
    "smartstore": "스마트스토어", "esm": "ESM(옥션·G마켓)", "coupang": "쿠팡",
    "elevenst": "11번가", "lotteon": "롯데ON", "toss": "토스쇼핑",
    "kakao": "카카오쇼핑", "ably": "에이블리", "zigzag": "지그재그",
    "domeggook": "도매꾹", "ownerclan": "오너클랜", "ohouse": "오늘의집",
}
VERIFY_WHY_TEXT = {
    "ok": "통과",
    "DUPLICATE": "이미 발주됨 — 건너뛰기",
    "PENDING": "다른 실행이 잡고 있음 — 결제하지 마세요",
    "CAP": "하루 상한 초과",
    "EMONEY_SHORT": "e-money 잔액 부족 — 자동 결제 막힘",
    "역마진": "역마진(cost 기준)",
    "COST_BELOW_EST": "결제금액이 서버 추정의 90% 미만 — 한 번 더 확인",
    "CHECK": "사람 확인 필요 — 자동 결제 불가",
    "BEFORE_SWITCH": "발주 주체 전환(owner_since) 이전 주문 — 자동 결제 불가",
    "BEFORE_SWITCH_ROW": "전환 전 주문 — 사용자 확인 필요",
    "REPEATED_IN_REQUEST": "같은 요청 안 중복 — 발주 아님(건너뛰기)",
}

# why 분류(CHECK·BEFORE_SWITCH·before_switch · REPEATED_IN_REQUEST: 한 요청 안 중복)
VERIFY_BLOCK = {"DUPLICATE", "PENDING", "EMONEY_SHORT", "역마진", "CAP",
                "REPEATED_IN_REQUEST"}                                    # 결제하면 안 되는 줄
VERIFY_MANUAL_ONLY = {"CHECK", "BEFORE_SWITCH"}                          # 사람 확인 뒤에만 결제
VERIFY_AUTO_OK = {"", "OK", "COST_BELOW_EST"}                            # 자동 결제 가능한 why

DOME_NO_RE = re.compile(r"^\d{1,10}$")                                  # 도매매 상품번호
MARKET_TIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")       # 'YYYY-MM-DD HH:MM:SS' 한국 시각
ORDER_REPORT_BUSY_WAITS = (2.0, 5.0)   # 503 BUSY 재보고 사이 대기(초). 횟수 = len + 1

CODE_EXIT = {
    # 인증
    "NO_TOKEN": EXIT_AUTH,
    "AUTH_REQUIRED": EXIT_AUTH,
    "TOKEN_EXPIRED": EXIT_AUTH,
    "TOKEN_INVALID": EXIT_AUTH,
    "DEVICE_CODE_INVALID": EXIT_AUTH,
    "CODE_EXPIRED": EXIT_AUTH,
    "CODE_USED": EXIT_AUTH,
    # 이용권
    "ENTITLEMENT_REQUIRED": EXIT_ENTITLEMENT,
    "PROMPT_DEMO_EXPIRED": EXIT_ENTITLEMENT,
    # 소유·권한
    "PROMPT_NOT_OWNED": EXIT_NOT_OWNED,
    "FORBIDDEN_BIZ": EXIT_NOT_OWNED,
    "WEB_ONLY": EXIT_NOT_OWNED,
    # 이미 처리된 주문
    "DUPLICATE": EXIT_CONFLICT,
    # 사람 확인 필요(주문허브 주문과 상품이 맞는지 확실하지 않음) — 자동 재시도 금지
    "CHECK": EXIT_HUMAN,
    # 입력
    "BAD_INPUT": EXIT_USAGE,
    "BAD_MARKET": EXIT_USAGE,
    "BAD_RECEIVER": EXIT_USAGE,
    # 기능 꺼짐·미배포
    "GIFT_ORDER_DISABLED": EXIT_FEATURE_OFF,
    "GIFT_NOT_MERGEABLE": EXIT_FEATURE_OFF,
    "LLM_NOT_CONFIGURED": EXIT_FEATURE_OFF,
    "FONT_MISSING": EXIT_FEATURE_OFF,
    "MARKET_UNAVAILABLE": EXIT_FEATURE_OFF,
    "BAN_UNAVAILABLE": EXIT_FEATURE_OFF,
    "UNKNOWN_ACTION": EXIT_FEATURE_OFF,
    "ENDPOINT_MISSING": EXIT_FEATURE_OFF,
    # 한도
    "QUOTA_EXCEEDED": EXIT_LIMIT,
    "RATE_LIMITED": EXIT_LIMIT,
    "DAILY_CAP": EXIT_LIMIT,
    # 서버가 다른 보고를 처리 중 — 같은 본문으로 다시 보내면 된다(멱등)
    "BUSY": EXIT_SERVER,
    # 결제
    "INSUFFICIENT_POINTS": EXIT_PAYMENT,
    "SOLD_OUT": EXIT_PAYMENT,
    # 연결
    "NETWORK_ERROR": EXIT_NETWORK,
    "BAD_RESPONSE": EXIT_NETWORK,
    # 서버
    "SERVER": EXIT_SERVER,
    "LLM_FAILED": EXIT_SERVER,
    "LLM_TIMEOUT": EXIT_SERVER,
}

CODE_MESSAGE = {
    "NO_TOKEN": "냥아모 연결 토큰이 없습니다. " + LOGIN_HINT,
    "OTHER_ACCOUNT": "앱과 작업용 연결의 냥허브 계정이 달라 멈췄습니다 — 앱과 같은 계정으로 " + LOGIN_HINT,
    "AUTH_REQUIRED": "냥아모 연결이 필요합니다. " + LOGIN_HINT,
    "TOKEN_EXPIRED": "냥아모 연결이 만료됐습니다. " + LOGIN_HINT,
    "ENTITLEMENT_REQUIRED": "냥아모 이용권이 없습니다 — https://catmad.kr/pickle-login.php 에서 이용권을 확인해 주세요.",
    "PROMPT_NOT_OWNED": "이 프롬프트를 아직 보유하지 않았습니다 — 마켓에서 구매한 프롬프트만 실행할 수 있습니다.",
    "PROMPT_DEMO_EXPIRED": "데모 이용이 끝난 프롬프트입니다 — 정식 구매 뒤에 실행해 주세요.",
    "PROMPT_NOT_FOUND": "그 프롬프트가 마켓에 없습니다 — prompt_id 를 확인해 주세요.",
    "PROMPT_NOT_RUNNABLE": "단독 실행이 안 되는 단계 프롬프트입니다(정밀 모드 전용).",
    "QUOTA_EXCEEDED": "오늘 프롬프트 실행 한도를 넘었습니다 — 내일 이어서 하거나 캐시를 재사용해 주세요.",
    "RATE_LIMITED": "요청이 너무 잦습니다 — 잠시 뒤 다시 실행해 주세요.",
    "GIFT_ORDER_DISABLED": "사은품 자동 발주가 아직 꺼져 있습니다 — 사은품이 걸린 주문은 직접 처리해 주세요.",
    "GIFT_NOT_MERGEABLE": "공급사·출고지가 달라 한 상자로 묶이지 않습니다 — 본품만 스피드고에서 결제할지 정해 주세요.",
    "FORBIDDEN_BIZ": "그 사업자가 내 것이 아닙니다 — 사업자 목록을 새로 받아 확인해 주세요.",
    "WEB_ONLY": "앱에서는 낮추기만 됩니다. 완전 자동 켜기·하루 상한 올리기·발주 주체 변경은 "
                 "냥허브 웹 주문허브 → 사업자 ⋯ 메뉴에서 해 주세요.",
    "DUPLICATE": "이미 발주된 주문입니다 — 다시 발주하지 말고 처음 받은 도매매 주문번호를 확인하세요.",
    "CHECK": "주문허브에 이 주문이 있지만 이 상품을 샀는지 서버가 확신하지 못합니다 — "
             "사용자에게 확인받은 뒤에만 발주하세요(자동 재시도 금지).",
    "BAD_MARKET": "마켓 키가 계약에 없습니다 — smartstore·esm·coupang·elevenst·lotteon·toss·kakao·"
                  "ably·zigzag·domeggook·ownerclan·ohouse 중 하나로 보내 주세요.",
    "BAD_RECEIVER": "수취인 정보 형식이 틀렸습니다 — 이름·전화·우편번호·주소1을 확인해 주세요.",
    "BAD_INPUT": "보낸 값이 계약 범위를 벗어났습니다 — 금액·수량·상품번호를 확인해 주세요.",
    "DAILY_CAP": "하루 발주 상한을 넘었습니다 — 냥허브 웹에서 상한을 확인하거나 내일 이어서 하세요.",
    "BUSY": "서버가 다른 보고를 처리 중입니다 — 같은 보고를 다시 보내면 됩니다(멱등).",
    "INSUFFICIENT_POINTS": "포인트가 부족해요. 냥아모 화면 위 세트권·포인트 › [포인트 충전]에서 충전해 주세요.",
    "ENDPOINT_MISSING": "catmad.kr/pickle-api.php 가 아직 서버에 없습니다 — 배포를 기다려 주세요.",
    "UNKNOWN_ACTION": "서버에 아직 없는 기능입니다(2차 배포 대기).",
    "NETWORK_ERROR": "catmad.kr 에 연결하지 못했습니다 — 네트워크·주소를 확인해 주세요.",
    "BAD_RESPONSE": "서버 응답을 읽지 못했습니다 — 잠시 뒤 다시 확인해 주세요.",
    "SERVER": "catmad.kr 서버 오류입니다 — 잠시 뒤 다시 확인해 주세요.",
}

ORDER_KEY_SAY = "이 사업자에 연결된 도매꾹 키가 없어 발주하지 못했어요. 주문허브에서 키를 연결해 주세요. https://catmad.kr/pages/tools/order-hub.php"

# 절대 밖으로(예외 detail·로그·stdout) 내보내지 않는 키
SECRET_KEYS = {"content", "content_preview", "app_token", "token", "device_code", "prompt"}


# ---------------------------------------------------------------------------
# 예외
# ---------------------------------------------------------------------------
class NyangamoError(Exception):
    """pickle-api 실패 한 건. `code` 로 분기하고 **다시 보내지 않는다**."""

    def __init__(self, code: str, message: str = "", http: int | None = None,
                 action: str | None = None, detail: dict | None = None,
                 exit_code: int | None = None):
        self.code = (code or "UNKNOWN").upper()
        hint = CODE_MESSAGE.get(self.code)
        text = (message or "").strip()
        if hint and text and hint not in text:
            self.message = f"{text} — {hint}"      # 서버 한 줄 + 실행 가능한 안내
        else:
            self.message = text or hint or "요청이 처리되지 않았습니다."
        self.http = http
        self.action = action
        self.detail = detail or {}
        # BUSY 만 재시도 가치가 있다(보고는 멱등). 나머지는 재시도하지 않는다.
        self.retryable = self.code == "BUSY"
        if exit_code is not None:
            self._exit = exit_code
        elif self.code in CODE_EXIT:
            self._exit = CODE_EXIT[self.code]
        elif http and http >= 500:
            self._exit = EXIT_SERVER
        elif http in (401,):
            self._exit = EXIT_AUTH
        elif http in (403,):
            self._exit = EXIT_NOT_OWNED
        else:
            self._exit = EXIT_USAGE
        super().__init__(self.message)

    @property
    def exit_code(self) -> int:
        return self._exit

    def __str__(self) -> str:  # pragma: no cover - 표시용
        tail = f" (HTTP {self.http}, {self.action})" if self.http else ""
        return f"[{self.code}] {self.message}{tail}"


# ---------------------------------------------------------------------------
# HTTP 전송 (requests → 없으면 urllib)
# ---------------------------------------------------------------------------
class HttpResult:
    __slots__ = ("status", "body", "headers")

    def __init__(self, status: int, body: bytes, headers: dict | None = None):
        self.status = int(status or 0)
        self.body = bytes(body or b"")
        self.headers = headers or {}


class _RequestsTransport:
    def __init__(self):
        import requests  # 지연 import — requests 없는 환경에서도 동작
        self._requests = requests

    def post(self, url: str, body: bytes, headers: dict, timeout: float) -> HttpResult:
        resp = self._requests.post(url, data=body, headers=headers, timeout=timeout, allow_redirects=False)
        return HttpResult(resp.status_code, resp.content, dict(resp.headers or {}))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _UrllibTransport:
    def post(self, url: str, body: bytes, headers: dict, timeout: float) -> HttpResult:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.build_opener(_NoRedirect).open(req, timeout=timeout) as resp:
                return HttpResult(resp.status, resp.read(), dict(resp.headers or {}))
        except urllib.error.HTTPError as exc:   # 4xx/5xx 도 '응답'이다 — 본문을 읽어 code 로 분기
            return HttpResult(exc.code, exc.read(), dict(exc.headers or {}))


class _SessionTransport:
    """테스트·재사용용: `requests.Session` 처럼 `.post()` 를 가진 객체를 감싼다."""

    def __init__(self, session):
        self._session = session

    def post(self, url: str, body: bytes, headers: dict, timeout: float) -> HttpResult:
        resp = self._session.post(url, data=body, headers=headers, timeout=timeout, allow_redirects=False)
        status = getattr(resp, "status_code", None)
        if status is None:
            status = getattr(resp, "status", 0)
        content = getattr(resp, "content", None)
        if content is None:
            text = getattr(resp, "text", "") or ""
            content = text.encode("utf-8") if isinstance(text, str) else bytes(text or b"")
        return HttpResult(int(status or 0), content, dict(getattr(resp, "headers", {}) or {}))


def _default_transport():
    try:
        return _RequestsTransport()
    except Exception:      # requests 미설치
        return _UrllibTransport()


# ---------------------------------------------------------------------------
# 작은 도우미
# ---------------------------------------------------------------------------
def _require_text(name: str, value: Any, max_len: int | None = None) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} 이(가) 비어 있습니다.")
    text = value.strip()
    if max_len and len(text) > max_len:
        raise ValueError(f"{name} 은(는) {max_len}자까지입니다(현재 {len(text)}자).")
    return text


def _as_int(name: str, value: Any, minimum: int | None = None) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} 은 숫자여야 합니다.")
    if isinstance(value, str):
        text = value.strip()
        if not (text.isdigit() or (text.startswith("-") and text[1:].isdigit())):
            raise ValueError(f"{name} 은 숫자여야 합니다(입력: {value!r}).")
        out = int(text)
    elif isinstance(value, int):
        out = value
    elif isinstance(value, float) and value.is_integer():
        out = int(value)
    else:
        raise ValueError(f"{name} 은 숫자여야 합니다(입력: {value!r}).")
    if minimum is not None and out < minimum:
        raise ValueError(f"{name} 은(는) {minimum} 이상이어야 합니다(입력: {out}).")
    return out


def _as_amount(name: str, value: Any, minimum: float | None = 0) -> float | int:
    if isinstance(value, bool):
        raise ValueError(f"{name} 은 금액(숫자)이어야 합니다.")
    if isinstance(value, str):
        text = value.replace(",", "").replace("원", "").strip()
        try:
            num = float(text)
        except ValueError:
            raise ValueError(f"{name} 은 금액(숫자)이어야 합니다(입력: {value!r}).") from None
    elif isinstance(value, (int, float)):
        num = float(value)
    else:
        raise ValueError(f"{name} 은 금액(숫자)이어야 합니다(입력: {value!r}).")
    if minimum is not None and num < minimum:
        raise ValueError(f"{name} 은(는) {minimum} 이상이어야 합니다(입력: {value!r}).")
    return int(num) if float(num).is_integer() else round(num, 2)


def _parse_time(value: Any) -> float | None:
    """cache_until / expires_at 을 epoch 초로. 형식이 제각각이어도 읽는다."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d{9,}", text):
        return float(text)
    iso = text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        dt = None
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S", "%Y-%m-%d"):
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=KST)     # 서버는 KST — naive 는 KST 로 읽는다
    return dt.timestamp()


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _safe_detail(data: dict) -> dict:
    out = {}
    for key, value in data.items():
        if key in SECRET_KEYS or key.startswith("_"):
            continue
        if isinstance(value, (str, int, float, bool)) or value is None:
            out[key] = value
    return out


def _ban_rows(data: dict) -> list:
    """ban_check 응답을 `results[]` 모양으로 정규화(계약 1차)."""
    rows = data.get("results")
    if isinstance(rows, list):
        return [r for r in rows if isinstance(r, dict)]
    if "hits" in data or "ok" in data:      # 옛 모양(단일 텍스트)
        return [{"text_index": 0, "ok": bool(data.get("ok")),
                 "hits": data.get("hits") or [], "cleaned": data.get("cleaned") or ""}]
    return []


# ---------------------------------------------------------------------------
# 클라이언트
# ---------------------------------------------------------------------------
class NyangamoClient:
    """pickle-api.php 호출 한 벌. **자동 재시도 없음**(발주·보고는 비멱등)."""

    def __init__(self, token: str | None = None, base_url: str | None = None,
                 cache_dir: str | Path | None = None, timeout: float = 10.0,
                 session=None, transport=None, cache_max_age: float | None = None):
        self.base_url = (base_url or os.environ.get(API_BASE_ENV) or API_BASE_DEFAULT).strip()
        self.real = bool(API_BASE_OK.match(self.base_url))
        if not self.real and not (os.environ.get(TEST_ENV) == "1" and TEST_BASE_OK.match(self.base_url)):
            raise NyangamoError("BAD_API_BASE", "냥허브 주소가 https://catmad.kr 이 아니라 보내지 않습니다.", exit_code=EXIT_USAGE)
        self.timeout = float(timeout or 10.0)
        self.cache_dir = self._resolve_cache_dir(cache_dir)
        if cache_max_age is not None:
            self.cache_max_age = float(cache_max_age)
        else:
            env_age = os.environ.get(CACHE_MAX_AGE_ENV)
            try:
                self.cache_max_age = float(env_age) if env_age else float(DEFAULT_CACHE_MAX_AGE)
            except ValueError:
                self.cache_max_age = float(DEFAULT_CACHE_MAX_AGE)
        self.token = self._resolve_token(token)
        if transport is not None:
            self._transport = transport
        elif session is not None:
            self._transport = _SessionTransport(session)
        else:
            self._transport = _default_transport()

    # -- 준비물 ------------------------------------------------------------
    @staticmethod
    def _resolve_cache_dir(cache_dir: str | Path | None) -> Path:
        raw = cache_dir or os.environ.get(CACHE_DIR_ENV) or ""
        path = Path(raw).expanduser() if raw else Path.home() / ".cache" / "nyangamo"
        try:
            path.mkdir(parents=True, exist_ok=True)
            os.chmod(path, 0o700)
            return path
        except OSError:
            fallback = Path(tempfile.gettempdir()) / "nyangamo-cache"
            fallback.mkdir(parents=True, exist_ok=True)
            return fallback

    def _resolve_token(self, token: str | None) -> str | None:
        """직접 지정(인자·NYANGAMO_TOKEN_FILE) > 설치 폴더 > 환경변수. 한 번 고르면 거절돼도 다음 것으로 넘어가지 않는다 — 다른 계정으로 일하게 된다."""
        env = (os.environ.get(TOKEN_ENV) or "").strip() or None
        if token and str(token).strip():
            return str(token).strip()
        if not self.real:                             # 시험 주소에는 저장된 토큰을 싣지 않는다
            return env
        home, old = token_file(), self.cache_dir / "app_token"
        value = _read_token(home)
        if value or env or os.environ.get(TOKEN_FILE_ENV):
            return value or (None if os.environ.get(TOKEN_FILE_ENV) else env)
        value = _read_token(old)
        if value:                                     # 홈 폴더는 지워질 수 있다 — 설치 폴더로 옮겨 쓴다
            with contextlib.suppress(OSError):
                _atomic_write(home, (value + "\n").encode("utf-8"), 0o600)
                old.unlink()
        return value

    # -- 호출 --------------------------------------------------------------
    def _call(self, action: str, payload: dict | None = None, need_token: bool = True,
              capture_keys: Sequence[str] = ()) -> dict:
        if need_token and not self.token:
            raise NyangamoError("NO_TOKEN", action=action)
        body = {"action": action, "v": API_VERSION}
        if payload:
            body.update(payload)
        raw = json.dumps(body, ensure_ascii=False).encode("utf-8")     # UTF-8 바이트 고정
        headers = {
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "application/json",
            "Cache-Control": "no-store",
        }
        if need_token:
            headers["X-Pickle-Token"] = self.token
        try:
            result = self._transport.post(self.base_url, raw, headers, self.timeout)
        except NyangamoError:
            raise
        except Exception as exc:                      # 연결 실패 — 재시도하지 않는다
            raise NyangamoError("NETWORK_ERROR",
                                f"catmad.kr 에 연결하지 못했습니다({type(exc).__name__}).",
                                action=action) from None
        status = int(getattr(result, "status", 0) or 0)
        if 300 <= status < 400:                       # 토큰과 본문을 다른 곳에 다시 보내지 않는다
            raise NyangamoError("BAD_RESPONSE", "서버가 다른 주소로 넘겼습니다.", http=status, action=action, exit_code=EXIT_NETWORK)
        raw_body = bytes(getattr(result, "body", b"") or b"")
        text = raw_body.decode("utf-8", "replace").strip()
        data: Any = None
        if text:
            try:
                data = json.loads(text)
            except ValueError:
                data = None
        if not isinstance(data, dict):
            if status == 404:
                raise NyangamoError("ENDPOINT_MISSING", http=status, action=action)
            raise NyangamoError("BAD_RESPONSE", http=status, action=action)
        success = data.get("success")
        code = data.get("code")
        if success is False or (success is None and status >= 400) or (status >= 400 and code):
            code = str(code or f"HTTP_{status}").upper()
            message = str(data.get("error") or "").strip()
            detail = _safe_detail(data)
            for key in capture_keys:          # retry·domeme_order_no 처럼 목록·중첩까지 필요한 키
                if key in data:
                    detail[key] = data[key]
            raise NyangamoError(code, message, http=status, action=action, detail=detail)
        data.pop("_http", None)
        data["_http"] = status
        return data

    # -- 1차: 상태·인증 ----------------------------------------------------
    def health(self) -> dict:
        """토큰 없이. 배포 여부·기능 플래그·한도."""
        return self._call("health", {}, need_token=False)

    def whoami(self) -> dict:
        return self._call("auth_whoami", {})

    def auth_start(self, device_name: str = DEFAULT_DEVICE_NAME) -> dict:
        name = _require_text("device_name", device_name, 60)
        return self._call("auth_start", {"device_name": name}, need_token=False)

    def auth_poll(self, device_code: str) -> dict:
        code = _require_text("device_code", device_code, 200)
        return self._call("auth_poll", {"device_code": code}, need_token=False)

    # -- 1차: 프롬프트 -----------------------------------------------------
    def prompt_fetch(self, prompt_id: str, force: bool = False,
                     max_age: float | None = None) -> dict:
        """프롬프트 본문 확보 — 실행 1회당 1번만 서버를 부르고 로컬 캐시를 재사용한다."""
        pid = _require_text("prompt_id", prompt_id, PROMPT_ID_MAX)
        if not force:
            cached = self._cache_read(pid, max_age=max_age)
            if cached is not None:
                cached["_cached"] = True
                return cached
        data = self._call("prompt_fetch", {"prompt_id": pid})
        try:
            self._cache_write(pid, data)
        except OSError:
            pass                                  # 캐시는 최적화 — 실패해도 실행은 계속
        self._bump_fetch_count()
        data["_cached"] = False
        return data

    # -- 지침(guides/) -----------------------------------------------------
    def guides(self) -> dict:
        """가공 지침 한 벌 — {version, files:[{path, sha256, content}]}."""
        return self._call("nyangamo_guides", {})

    # -- 마켓 API 정보 ------------------------------------------------------
    def biz_list(self) -> dict:
        return self._call("biz_list", {})

    def biz_market_status(self, biz_id: str) -> dict:
        return self._call("biz_market_status", {"biz_id": _require_text("biz_id", biz_id, 40)})

    def biz_market_import(self, biz_id: str, market: str, cred: dict, domeme_id: str) -> dict:
        """이 사람 스피드고에 있는 그 마켓의 API 정보를 냥허브에 넣는다 — 동의를 받은 뒤에만 부른다."""
        return self._call("biz_market_import", {"biz_id": _require_text("biz_id", biz_id, 40), "market": market,
                                                "cred": cred, "consent": True, "domeme_id": domeme_id})

    def domeggook_key_status(self) -> dict:
        """냥허브 «연결»에 도매꾹 키가 있나 — {has_key, key_state?}(none · ok · invalid · unknown, 옛 서버는 안 준다)."""
        return self._call("domeggook_key_status", {})

    def domeggook_key_import(self, api_key: str) -> dict:
        """이 사람 스피드고에 있는 도매꾹 키를 냥허브에 넣는다 — 동의를 받은 뒤에만 부른다. ⛔ 있는 키를 덮는 인자(replace)를 보내지 말 것."""
        return self._call("domeggook_key_import", {"api_key": _require_text("api_key", api_key, 64), "consent": 1})

    # -- 1차: 금칙어 -------------------------------------------------------
    def ban_check(self, texts: Sequence[str], chunk: bool = False,
                  truncate: bool = False, biz_id: str | None = None) -> dict:
        """최대 20개 일괄. 더 많으면 chunk=True 로 20개씩 나눠 보내고 index 를 이어 붙인다."""
        if isinstance(texts, str):
            raise ValueError("texts 는 글 하나가 아니라 목록이어야 합니다.")
        items: list[str] = []
        for idx, item in enumerate(texts):
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"texts[{idx}] 가 비어 있습니다.")
            value = item.strip()
            if len(value) > BAN_TEXT_MAX:
                if not truncate:
                    raise ValueError(f"texts[{idx}] 가 {BAN_TEXT_MAX}자를 넘습니다(현재 {len(value)}자) — "
                                     f"줄이거나 truncate=True 를 쓰세요.")
                value = value[:BAN_TEXT_MAX]
            items.append(value)
        if not items:
            raise ValueError("검사할 글이 없습니다.")
        if len(items) <= BAN_BATCH_MAX:
            groups = [items]
        elif chunk:
            groups = [items[i:i + BAN_BATCH_MAX] for i in range(0, len(items), BAN_BATCH_MAX)]
        else:
            raise ValueError(f"ban_check 는 한 번에 {BAN_BATCH_MAX}개까지입니다(요청 {len(items)}개) — "
                             f"나눠 부르거나 chunk=True 를 쓰세요.")
        merged: list = []
        checked: dict = {}
        calls = 0
        all_ok = True
        for group_no, group in enumerate(groups):
            payload: dict = {"texts": group}
            if biz_id:
                payload["biz_id"] = _require_text("biz_id", biz_id, 64)
            data = self._call("ban_check", payload)
            calls += 1
            offset = group_no * BAN_BATCH_MAX
            for row in _ban_rows(data):
                row = dict(row)
                idx = row.get("text_index")
                if isinstance(idx, int):
                    row["text_index"] = idx + offset
                merged.append(row)
                if not row.get("ok", True):
                    all_ok = False
            if not checked and isinstance(data.get("checked"), dict):
                checked = data["checked"]
        return {"success": True, "ok": all_ok, "results": merged,
                "checked": checked, "calls": calls}

    # -- 1차: 실행 보고·현황 ----------------------------------------------
    def run_report(self, run_id: str, prompt_id: str, set_no: int,
                   done: int = 0, ban_hit: int = 0, failed: int = 0,
                   note: str | None = None) -> dict:
        """세트마다 남기는 실행 보고. ⛔ 상품명 원문은 넣지 않는다."""
        payload = {
            "run_id": _require_text("run_id", run_id, RUN_ID_MAX),
            "prompt_id": _require_text("prompt_id", prompt_id, PROMPT_ID_MAX),
            "set_no": _as_int("set_no", set_no, 1),
            "done": _as_int("done", done, 0),
            "ban_hit": _as_int("ban_hit", ban_hit, 0),
            "failed": _as_int("failed", failed, 0),
        }
        if note:
            payload["note"] = _require_text("note", note, NOTE_MAX)
        return self._call("run_report", payload)

    def run_status(self, date: str | None = None) -> dict:
        payload = {}
        if date:
            text = _require_text("date", date, 10)
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
                raise ValueError("date 는 YYYY-MM-DD 형식이어야 합니다.")
            payload["date"] = text
        return self._call("run_status", payload)

    # -- 2차: 주문 연동 ----------------------------------------------------
    def order_owner(self, biz_id: str) -> dict:
        """이 사업자의 발주 주체(hub|pickle)·결제 모드·1회 상한."""
        return self._call("order_owner", {"biz_id": _require_text("biz_id", biz_id, 64)})

    def gift_rules(self, biz_id: str) -> dict:
        return self._call("gift_rules", {"biz_id": _require_text("biz_id", biz_id, 64)})

    def order_verify(self, biz_id: str, run_id: str, orders: Sequence[dict],
                     mode: str = "manual", emoney_balance=None) -> dict:
        """결제 직전 교차 검증. 통과한 줄은 `run_id` 로 30분 예약된다.

        줄 필수: `market`(계약 키 12개) · `market_product_order_no`(스피드고 «마켓상품주문번호» 원문, 문자열 1~64자)
        · `market_order_no`(마켓주문번호, 문자열 1~64자) · `dome_no`(도매매 상품번호, 숫자 문자열 1~10자)
        · `sale_price` · `cost`(스피드고 결제대상금액).
        선택: `item_no`(= `dome_no`) · `opt` · `qty` · `market_ordered_at`(`YYYY-MM-DD HH:MM:SS` 또는
        시간대가 붙은 ISO — 없으면 자동 결제 대상 제외).
        `emoney_balance` 를 넣으면 잔액보다 큰 줄을 서버가 `EMONEY_SHORT` 로 막는다.
        """
        biz = _require_text("biz_id", biz_id, 64)
        run = _require_text("run_id", run_id, RUN_ID_MAX)
        pay_mode = (mode or "manual").strip().lower()
        if pay_mode not in ("manual", "auto"):
            raise ValueError("mode 는 manual 또는 auto 여야 합니다.")
        if isinstance(orders, (dict, str)):
            raise ValueError("orders 는 목록이어야 합니다.")
        clean: list = []
        for idx, order in enumerate(orders):
            if not isinstance(order, dict):
                raise ValueError(f"orders[{idx}] 가 객체가 아닙니다.")
            clean.append(_verify_line(idx, order))
        if not clean:
            raise ValueError("검증할 주문이 없습니다.")
        payload = {"biz_id": biz, "run_id": run, "mode": pay_mode, "orders": clean}
        if emoney_balance is not None and emoney_balance != "":
            payload["emoney_balance"] = _as_amount("emoney_balance", emoney_balance, 0)
        return self._call("order_verify", payload)

    def order_report(self, biz_id: str, run_id: str, paid: Sequence | None = None,
                     failed: Sequence | None = None, lines: Sequence | None = None,
                     emoney_before=None, emoney_after=None,
                     busy_attempts: int | None = None,
                     busy_wait: Sequence[float] | None = ORDER_REPORT_BUSY_WAITS,
                     sleep=None) -> dict:
        """결제 직후 필수 보고. 같은 주문을 두 번 보내도 서버가 한 번만 기록한다(멱등).

        서버 공식 키는 `paid[]` / `failed[]` 이고, 원소는
        `{market, market_product_order_no, market_order_no, dome_no}` 객체다.
        입력은 `paid`/`failed` 객체 목록 또는 `lines:[{…, status}]` 를 받는다(둘 다 줄 식별 4키 필요).
        `503 BUSY` 는 서버가 "이 보고를 통째로 다시 보내라"는 뜻이라 **같은 본문 그대로**
        `busy_attempts`(기본 = 대기표 + 1)번까지 다시 보낸다. 다른 오류는 재시도하지 않는다.
        """
        biz = _require_text("biz_id", biz_id, 64)
        run = _require_text("run_id", run_id, RUN_ID_MAX)
        paid_rows, failed_rows = _report_rows(lines, paid or [], failed or [])
        if not paid_rows and not failed_rows:
            raise ValueError("보고할 줄이 없습니다 — paid/failed 객체 목록 또는 lines 를 주세요.")
        payload: dict = {
            "biz_id": biz,
            "run_id": run,
            "paid": paid_rows,
            "failed": failed_rows,
        }
        if emoney_before is not None and emoney_before != "":
            payload["emoney_before"] = _as_amount("emoney_before", emoney_before, 0)
        if emoney_after is not None and emoney_after != "":
            payload["emoney_after"] = _as_amount("emoney_after", emoney_after, 0)
        waits = list(busy_wait or [])[:max(0, (busy_attempts or len(busy_wait or []) + 1) - 1)]
        attempts = len(waits) + 1 if busy_attempts is None else max(1, int(busy_attempts))
        waits = waits[:attempts - 1]
        slept: list = []
        for attempt in range(attempts):
            try:
                data = self._call("order_report", payload, capture_keys=("retry", "unverified"))
            except NyangamoError as exc:
                if exc.code != "BUSY" or attempt >= attempts - 1:
                    exc.detail["busy_attempts"] = attempt + 1
                    raise
                wait = waits[attempt] if attempt < len(waits) else (waits[-1] if waits else 2.0)
                (sleep or time.sleep)(wait)
                slept.append(wait)
                continue
            data["_busy_retries"] = len(slept)
            if slept:
                data["_busy_waits"] = slept
            return data
        raise AssertionError("order_report 재시도 루프를 벗어나지 못했습니다")

    def gift_order(self, biz_id: str, market: str, market_order_id: str | None = None,
                   main_item_no: str | None = None, qty: int = 1,
                   receiver: dict | None = None, opt: str | None = None,
                   market_product_order_no: str | None = None,
                   market_order_no: str | None = None,
                   dome_no: str | int | None = None) -> dict:
        """사은품이 걸린 주문 — 스피드고에서 결제하지 말고 catmad.kr 에 맡긴다.

        줄은 `order_verify` 와 같은 4키를 쓴다: `market` · `market_product_order_no`(필수) ·
        `market_order_no` · `dome_no`(필수, 숫자 1~10자, 없으면 `main_item_no` 로 채운다).
        `market_order_id` 는 옛 이름(마켓주문번호) — `market_order_no` 가 없으면 그 값으로 채운다.
        `main_item_no` 를 보내면 `dome_no` 와 같아야 한다.
        주문허브에 그 주문이 없을 때만 `receiver{name, phone, zip, addr1, addr2, memo}` 와 `opt` 를 보낸다.
        `503 GIFT_ORDER_DISABLED` 는 정상 상태(실주문 확인 전) — 사용자에게 직접 처리를 알린다.
        `409 CHECK`(사람 확인 필요) · `409 DAILY_CAP` · `400 BAD_RECEIVER`/`BAD_INPUT` ·
        `DUPLICATE`(+처음 받은 `domeme_order_no`). CHECK·DUPLICATE 는 **자동 재시도하지 않는다**.
        """
        line: dict = {"market": _market_key("market", market)}
        main = None if main_item_no is None or (isinstance(main_item_no, str) and not main_item_no.strip()) \
            else _dome_no("main_item_no", main_item_no)
        dome = dome_no if (dome_no is not None and dome_no != "") else main
        if dome is None:
            raise ValueError("dome_no(도매매 상품번호) 가 필요합니다 — dome_no 나 main_item_no 를 주세요(#4906).")
        line["dome_no"] = _dome_no("dome_no", dome)
        if main is not None and main != line["dome_no"]:
            raise ValueError(f"main_item_no({main}) 는 dome_no({line['dome_no']}) 와 같아야 합니다(#4906).")
        line["market_product_order_no"] = _as_code("market_product_order_no", market_product_order_no, 64)
        order_no = market_order_no if (market_order_no is not None and market_order_no != "") \
            else market_order_id
        line["market_order_no"] = _as_code("market_order_no", order_no, 64)
        payload: dict = {
            "biz_id": _require_text("biz_id", biz_id, 64),
            "market": line["market"],
            "market_product_order_no": line["market_product_order_no"],
            "market_order_no": line["market_order_no"],
            "dome_no": line["dome_no"],
            "qty": _as_int("qty", qty, 1),
        }
        if main is not None:
            payload["main_item_no"] = main
        if market_order_id is not None and str(market_order_id).strip():
            payload["market_order_id"] = _as_code("market_order_id", market_order_id, 64)
        block = _receiver_block(receiver)
        if block:
            payload["receiver"] = block
        if opt is not None and str(opt).strip():
            payload["opt"] = _require_text("opt", opt, 60)
        return self._call("gift_order", payload, capture_keys=("domeme_order_no", "retry"))

    # -- prompt_fetch 캐시 -------------------------------------------------
    def _cache_path(self, prompt_id: str) -> Path:
        slug = re.sub(r"[^A-Za-z0-9_.-]", "_", prompt_id)[:60]
        digest = hashlib.sha1(prompt_id.encode("utf-8")).hexdigest()[:8]
        return self.cache_dir / f"fetch-{slug}-{digest}.json"

    def _cache_read(self, prompt_id: str, max_age: float | None = None) -> dict | None:
        path = self._cache_path(prompt_id)
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            return None
        try:
            entry = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(entry, dict) or entry.get("prompt_id") != prompt_id:
            return None
        prompt = entry.get("prompt")
        if not isinstance(prompt, dict) or not prompt:
            return None
        now = time.time()
        expires = _parse_time(entry.get("expires_at"))
        if expires is None or expires <= now:
            return None
        if max_age is not None and now - float(entry.get("fetched_at") or 0) > float(max_age):
            return None
        return {"success": True, "prompt": prompt,
                "cache_until": entry.get("cache_until", entry.get("expires_at")),
                "entitlement": entry.get("entitlement")}

    def _cache_write(self, prompt_id: str, data: dict) -> None:
        now = time.time()
        until = _parse_time(data.get("cache_until"))
        expires = min(until, now + self.cache_max_age) if until else now + self.cache_max_age
        entry = {
            "prompt_id": prompt_id,
            "prompt": data.get("prompt") or {},
            "cache_until": data.get("cache_until"),
            "entitlement": data.get("entitlement"),
            "fetched_at": now,
            "expires_at": datetime.fromtimestamp(expires, KST).isoformat(),
        }
        blob = json.dumps(entry, ensure_ascii=False).encode("utf-8")
        _atomic_write(self._cache_path(prompt_id), blob, 0o600)

    # -- fetch 횟수(30/일) 자체 점검 --------------------------------------
    def _count_path(self) -> Path:
        return self.cache_dir / "fetch_count.json"

    def today_fetches(self) -> int:
        try:
            data = json.loads(self._count_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return 0
        today = datetime.now(KST).strftime("%Y-%m-%d")
        if not isinstance(data, dict) or data.get("date") != today:
            return 0
        try:
            return int(data.get("count") or 0)
        except (TypeError, ValueError):
            return 0

    def _bump_fetch_count(self) -> None:
        today = datetime.now(KST).strftime("%Y-%m-%d")
        count = self.today_fetches() + 1
        blob = json.dumps({"date": today, "count": count}, ensure_ascii=False).encode("utf-8")
        try:
            _atomic_write(self._count_path(), blob, 0o600)
        except OSError:
            pass

    def cache_stats(self) -> dict:
        files = sorted(self.cache_dir.glob("fetch-*.json"))
        total_bytes = 0
        for path in files:
            try:
                total_bytes += path.stat().st_size
            except OSError:
                pass
        return {"cache_dir": str(self.cache_dir), "files": len(files),
                "bytes": total_bytes, "today_fetches": self.today_fetches(),
                "fetch_per_day": FETCH_PER_DAY}

    def cache_clear(self) -> int:
        removed = 0
        for path in list(self.cache_dir.glob("fetch-*.json")):
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        return removed


GUIDE_RE = re.compile(r"guides(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)+\.(?:md|txt)")
GUIDES_MAX = 100


def token_file() -> Path:
    """이 설치본의 스크립트용 토큰 — 설치 폴더라 업데이트·재시작 뒤에도 남는다(배포 묶음에는 없다). NYANGAMO_TOKEN_FILE 이 있으면 그 파일."""
    explicit = os.environ.get(TOKEN_FILE_ENV)
    return Path(explicit).expanduser() if explicit else Path(install_config.state_path("app_token"))


def _read_token(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def _account(data: dict) -> str:
    user = data.get("user")
    return str(user.get("id") or "") if isinstance(user, dict) else ""


def auth_app(call=None, client: "NyangamoClient | None" = None) -> str:
    """앱에 이미 된 연결로 스크립트용 토큰을 받아 저장한다 → 한 줄. 앱과 같은 계정의 동작하는 토큰이 있으면 그대로 둔다(새로 받으면 앞의 것이 끊긴다)."""
    if call is None:
        from nyangamo_set import app_call as call
    mine = None                                      # None = 동작하는 토큰이 없다
    try:
        mine = _account((client or NyangamoClient()).whoami())
    except NyangamoError as exc:
        if exc.exit_code != EXIT_AUTH:
            raise                                    # 토큰 탓인지 모른다 — 새로 받지 않는다
    if mine is not None:
        app = _account(call("GET", "api/me")) or _account(call("GET", "api/me?refresh=1"))
        if not app:
            raise NyangamoError("NETWORK_ERROR", "앱이 연결된 냥허브 계정을 확인하지 못했습니다 — 잠시 뒤 다시 실행해 주세요.")
        if mine == app:
            return "이미 연결됨"
    res = call("POST", "api/agent-token", {})
    token = res.get("token") if res.get("ok") else None
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{20,200}", token):
        if mine is not None:
            raise NyangamoError("OTHER_ACCOUNT", exit_code=EXIT_AUTH)
        raise NyangamoError(str(res.get("code") or "BAD_RESPONSE"), "앱의 연결로 작업용 연결을 받지 못했습니다 — `auth-start` 로 해 주세요.")
    _atomic_write(token_file(), (token + "\n").encode("utf-8"), 0o600)
    return "연결됨" + (f" · 환경변수 {TOKEN_ENV} 는 이제 이 폴더에서 쓰지 않습니다" if os.environ.get(TOKEN_ENV) else "")


def follow_account(call=None) -> None:
    """계정에 쓰는 일(새 세트·키 옮기기) 앞 — 앱을 다른 냥허브 계정으로 바꿨으면 스크립트도 따라 바꾼다. 다른 계정인데 못 바꾸면 멈추고, 확인을 못 한 것이면 하던 대로 둔다."""
    if not install_config.is_release():
        return
    try:
        auth_app(call)
    except NyangamoError as exc:
        if exc.code == "OTHER_ACCOUNT":
            raise
    except SystemExit:                               # 앱 ID 를 아직 모르는 설치본 — 견줄 앱이 없다
        pass


def sync_guides(client: "NyangamoClient | None" = None) -> tuple[int, str]:
    """지침을 받아 guides/ 에 쓴다 → (종료코드, 한 줄). 못 받으면 받아 둔 판으로 0, 하나도 없으면 그 오류의 종료코드.

    응답을 전부 검사한 뒤에 쓴다 — 일부만 맞는 응답은 통째로 버린다.
    """
    if not install_config.is_release():
        return EXIT_OK, "개발 저장소 사본이라 지침을 받지 않습니다(git 으로 받습니다)."
    root = Path(install_config.INSTALL_DIR)
    record = install_config.state_path("guides.json")
    have = install_config.read_json(record)
    try:
        data = (client or NyangamoClient()).guides()
        files, version = {}, data.get("version")
        for row in data.get("files") or []:
            body = row["content"].encode("utf-8")
            if not GUIDE_RE.fullmatch(row["path"]) or hashlib.sha256(body).hexdigest() != row["sha256"]:
                raise ValueError
            install_config.safe_target(row["path"])
            files[row["path"]] = body
        if not files or len(files) > GUIDES_MAX or not isinstance(version, (str, int)):
            raise ValueError
    except (NyangamoError, AttributeError, KeyError, TypeError, ValueError) as exc:
        why = exc.message if isinstance(exc, NyangamoError) else "지침 응답이 계약과 다릅니다."
        if have.get("files") and all((root / name).is_file() for name in have["files"]):
            return EXIT_OK, f"지침을 새로 받지 못해 받아 둔 판({have.get('version')})으로 계속합니다 — {why}"
        return getattr(exc, "exit_code", EXIT_SERVER), f"지침을 받지 못했고 받아 둔 것도 없습니다 — {why}"
    for name, body in files.items():
        _atomic_write(root / name, body)
    for name in set(have.get("files") or []) - set(files):
        if GUIDE_RE.fullmatch(name):
            with contextlib.suppress(ValueError):
                Path(install_config.safe_target(name)).unlink(missing_ok=True)
    install_config.write_json(record, {"version": version, "files": sorted(files)})
    return EXIT_OK, f"지침 {len(files)}개를 받았습니다(판 {version})."


def _market_key(name: str, value: Any) -> str:
    """계약이 정한 마켓 키만 받는다. 밖의 값은 서버에 보내기 전에 멈춘다(400 BAD_MARKET)."""
    text = _require_text(name, value, 40).strip().lower()
    if text not in MARKET_KEYS:
        raise ValueError(f"{name} 가 계약에 없는 마켓입니다(입력: {value!r}) — "
                         f"{', '.join(MARKET_KEYS)} 중 하나여야 합니다(계약 밖이면 서버가 400 BAD_MARKET).")
    return text


def _as_code(name: str, value: Any, limit: int = 64) -> str:
    """마켓주문·상품주문번호 — **문자열 1~64자**만 받는다.

    서버는 숫자형(JSON int·float·bool)으로 오면 `400 BAD_INPUT` 이다. `str()` 로 바꿔 보내면
    서버가 받아 주긴 하지만, 그건 호출 쪽 데이터가 틀렸다는 신호를 덮는 일이라 바꾸지 않는다.
    번호 모양(`2026121500123-01`, `A1B2-3`, 11번가 17자리)은 보지 않는다.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"{name} 이(가) 없습니다 — 문자열 1~{limit}자로 보내 주세요(#4906).")
    if not isinstance(value, str):
        raise ValueError(f"{name} 은(는) 문자열이어야 합니다 — 숫자형으로 보내면 서버가 400 BAD_INPUT 입니다"
                         f"(입력: {value!r}).")
    text = value.strip()
    if len(text) > limit:
        raise ValueError(f"{name} 은(는) {limit}자까지입니다(현재 {len(text)}자).")
    return text


def _dome_no(name: str, value: Any) -> str:
    """도매매 상품번호 — **숫자 문자열 1~10자**.

    정수로 들어와도 자리수가 유지되는 숫자라 문자열로만 바꿔(`12345678` → `"12345678"`) 보낸다.
    """
    if isinstance(value, bool):
        raise ValueError(f"{name} 은(는) 숫자 문자열이어야 합니다(입력: {value!r}).")
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, str):
        text = value.strip()
    else:
        raise ValueError(f"{name} 은(는) 숫자 문자열 1~10자여야 합니다(입력: {value!r}).")
    if not DOME_NO_RE.fullmatch(text):
        raise ValueError(f"{name} 은(는) 숫자 1~10자여야 합니다(입력: {value!r}).")
    return text


def _market_time(name: str, value: Any) -> str:
    """`market_ordered_at` — `YYYY-MM-DD HH:MM:SS`(한국 시각) 또는 **시간대가 붙은** ISO 8601.

    날짜만(`2026-12-15`)이거나 시간대 없는 `2026-12-15T10:30:00` 은 받지 않는다 —
    서버가 주문 시각을 어느 시각으로 읽을지 정할 수 없어 전환 전 주문 판정이 틀어진다.
    """
    text = _require_text(name, value, 40)
    if MARKET_TIME_RE.fullmatch(text):
        try:
            datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ValueError(f"{name} 이(가) 달력에 없는 일시입니다(입력: {value!r}).") from None
        return text
    if "T" not in text and " " not in text:
        raise ValueError(f"{name} 은(는) 시각까지 있어야 합니다(입력: {value!r}) — "
                         f"'2026-12-15 10:30:00'(한국 시각) 또는 '2026-12-15T10:30:00+09:00'.")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError(f"{name} 을(를) ISO 8601 로 읽지 못했습니다(입력: {value!r}) — "
                         f"'2026-12-15 10:30:00' 또는 '2026-12-15T10:30:00+09:00'.") from None
    if parsed.tzinfo is None:
        raise ValueError(f"{name} 에 시간대가 없습니다(입력: {value!r}) — "
                         f"'2026-12-15T10:30:00+09:00'(시간대 붙은 ISO) 또는 "
                         f"'2026-12-15 10:30:00'(한국 시각)로 보내 주세요.")
    return text


def _line_ident(name: str, row: dict) -> dict:
    """줄 식별 4키 — `market` + `market_product_order_no` + `market_order_no` + `dome_no`.

    `order_verify orders[]` 와 `order_report paid[]/failed[]` 가 **같은 4키**를 쓴다.
    """
    return {
        "market": _market_key(f"{name}.market", row.get("market")),
        "market_product_order_no": _as_code(f"{name}.market_product_order_no",
                                            row.get("market_product_order_no"), 64),
        "market_order_no": _as_code(f"{name}.market_order_no", row.get("market_order_no"), 64),
        "dome_no": _dome_no(f"{name}.dome_no", row.get("dome_no")),
    }


def _verify_line(idx: int, order: dict) -> dict:
    """order_verify 한 줄.

    필수 4키: `market` · `market_product_order_no` · `market_order_no` · `dome_no`(숫자 1~10자).
    `item_no`·`main_item_no` 를 보내면 `dome_no` 와 같아야 한다(다른 상품을 가리키면 서버가 BAD_INPUT).
    `market_ordered_at` 은 없어도 보낼 수 있지만, 없으면 서버가 자동 결제 대상에서 뺀다.
    """
    item: dict = _line_ident(f"orders[{idx}]", order)
    for key in ("item_no", "main_item_no"):
        value = order.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        checked = _dome_no(f"orders[{idx}].{key}", value)
        if checked != item["dome_no"]:
            raise ValueError(f"orders[{idx}].{key}({checked}) 는 dome_no({item['dome_no']}) 와 같아야 합니다(#4906).")
        item[key] = checked
    opt = order.get("opt")
    if opt is not None and not (isinstance(opt, str) and not opt.strip()):
        item["opt"] = _as_code(f"orders[{idx}].opt", opt, 60)
    ordered_at = order.get("market_ordered_at")
    if ordered_at is not None and not (isinstance(ordered_at, str) and not ordered_at.strip()):
        item["market_ordered_at"] = _market_time(f"orders[{idx}].market_ordered_at", ordered_at)
    qty = order.get("qty")
    item["qty"] = 1 if qty is None or qty == "" else _as_int(f"orders[{idx}].qty", qty, 1)
    for key in ("sale_price", "cost"):
        value = order.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            raise ValueError(f"orders[{idx}] 에 {key} 가 없습니다.")
        item[key] = _as_amount(f"orders[{idx}].{key}", value, 0)
    return item


def _report_rows(lines: Sequence | None, paid: Sequence, failed: Sequence) -> tuple[list, list]:
    """order_report 의 `paid[]`/`failed[]` — 원소는 줄 식별 4키 객체.

    입력은 `lines:[{…, status}]` 또는 `paid`/`failed` 객체 목록 둘 다 받는다. 마켓상품주문번호
    하나만으로는 서버가 줄을 특정하지 못하므로(같은 번호의 두 상품, 11번가) 맨 문자열은 받지 않는다.
    """
    paid_rows: list = []
    failed_rows: list = []
    seen: set = set()

    def add(source: Any, status: str, where: str) -> None:
        if not isinstance(source, dict):
            raise ValueError(f"{where} 는 객체여야 합니다 — #4906 부터 order_report 줄은 "
                             f"market·market_product_order_no·market_order_no·dome_no 가 모두 필요합니다"
                             f"(입력: {source!r}).")
        ident = _line_ident(where, source)
        key = (ident["market"], ident["market_product_order_no"], ident["dome_no"], status)
        if key in seen:
            return
        seen.add(key)
        (paid_rows if status == "paid" else failed_rows).append(ident)

    if lines is not None:
        if isinstance(lines, (str, dict)):
            raise ValueError("lines 는 목록이어야 합니다.")
        for idx, row in enumerate(lines):
            if not isinstance(row, dict):
                raise ValueError(f"lines[{idx}] 가 객체가 아닙니다.")
            status = str(row.get("status") or "").strip().lower()
            if status not in ("paid", "failed"):
                raise ValueError(f"lines[{idx}].status 는 paid 또는 failed 여야 합니다(입력: {row.get('status')!r}).")
            add(row, status, f"lines[{idx}]")
    for status, rows in (("paid", paid), ("failed", failed)):
        if isinstance(rows, str):
            raise ValueError(f"{status} 는 객체 목록이어야 합니다 — 맨 문자열(마켓상품주문번호)만으로는 "
                             f"market·market_order_no·dome_no 를 채울 수 없습니다.")
        if isinstance(rows, dict):
            rows = [rows]                     # 줄 하나만 줄 때
        for idx, row in enumerate(rows or []):
            add(row, status, f"{status}[{idx}]")
    return paid_rows, failed_rows


def _receiver_block(receiver: dict | None) -> dict | None:
    """gift_order 의 receiver — 값이 하나도 없으면 아예 보내지 않는다(주문허브에 주문이 있는 경우)."""
    if receiver is None:
        return None
    if not isinstance(receiver, dict):
        raise ValueError("receiver 는 객체여야 합니다.")
    if not any(str(receiver.get(k) or "").strip() for k in
               ("name", "phone", "zip", "addr1", "addr2", "memo")):
        return None
    out: dict = {}
    for key, limit, required in (("name", 40, True), ("phone", 20, True), ("zip", 10, True),
                                 ("addr1", 120, True), ("addr2", 120, False), ("memo", 200, False)):
        value = receiver.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            if required:
                raise ValueError(f"receiver.{key} 가 없습니다 — 서버가 400 BAD_RECEIVER 로 막습니다.")
            continue
        out[key] = _require_text(f"receiver.{key}", value, limit)
    return out


def warn_list(data: dict) -> list:
    """응답의 warn 은 배열(계약 §10-4). 문자열로 와도 한 건짜리 목록으로 읽는다."""
    warn = (data or {}).get("warn")
    if isinstance(warn, list):
        return [str(item).strip() for item in warn if str(item).strip()]
    if isinstance(warn, str) and warn.strip():
        return [warn.strip()]
    return []


def verify_rows(data: dict) -> list:
    rows = (data or {}).get("results") or (data or {}).get("lines") or (data or {}).get("items") or []
    return [row for row in rows if isinstance(row, dict)] if isinstance(rows, list) else []


def _why_code(row: dict) -> str:
    why = str(row.get("why") or row.get("reason") or "").strip()
    if why.lower().startswith("warn"):         # 'warn: COST_BELOW_EST'
        why = why.split(":", 1)[-1].strip()
    return why.upper()


def verify_payable(data: dict) -> list:
    """사람 확인을 거쳐 결제해도 되는 줄 — `ok` 이고 DUPLICATE·PENDING·CAP·역마진·EMONEY_SHORT 가 아닌 줄.

    `CHECK`(사람 확인 필요)·`BEFORE_SWITCH`(전환 이전 주문)는 여기 들어오지만 **자동 결제는 금지**다.
    `REPEATED_IN_REQUEST`(한 요청 안 중복)도 여기 들어오지 않는다 — `ok` 가 아니고, «샀다»는 뜻도 아니다.
    자동 판단이 필요하면 `verify_auto_payable()` 을 쓴다.
    """
    return [row for row in verify_rows(data)
            if row.get("ok") is True and _why_code(row) not in VERIFY_BLOCK]


def _line_key(source: dict) -> tuple:
    return (str(source.get("market") or "").strip().lower(),
            str(source.get("market_product_order_no") or "").strip(),
            str(source.get("dome_no") or "").strip())


def verify_auto_payable(data: dict, submitted: Sequence[dict] | None = None) -> list:
    """**묻지 않고 결제해도 되는** 줄.

    조건: `ok` · why 가 `ok`/`warn: COST_BELOW_EST` · **`before_switch` 아님** · **`market_ordered_at` 있음**
    · `CHECK`/`BEFORE_SWITCH` 아님.
    반자동 모드에서는 why 가 `ok` 인 줄에도 `before_switch: true` 가 붙어 올 수 있다(전환 전 주문) —
    그 줄은 서버가 예약하지 않으므로 자동 결제에서 **반드시 뺀다**.
    `submitted`(verify 에 보낸 주문 목록)를 주면 줄 키(`market + market_product_order_no + dome_no`)로
    원본을 찾아 `market_ordered_at` 유무를 본다. 없으면 응답 줄에 그 값이 실려 있을 때만 인정한다.
    """
    rows = verify_payable(data)
    if not rows:
        return []
    if submitted is None:
        return [row for row in rows
                if _why_code(row) in VERIFY_AUTO_OK
                and not is_before_switch(row)
                and str(row.get("market_ordered_at") or "").strip()]
    index: dict = {}
    for order in submitted or []:
        if isinstance(order, dict):
            index[_line_key(order)] = order
    out = []
    for row in rows:
        if _why_code(row) not in VERIFY_AUTO_OK or is_before_switch(row):
            continue
        order = index.get(_line_key(row))
        if order is not None and str(order.get("market_ordered_at") or "").strip():
            out.append(row)
    return out


def _same_as_index(row: dict) -> int | None:
    """`same_as` — 같은 요청 안에서 처음 나온 줄의 `orders[]` 인덱스(0부터). 없거나 이상하면 None."""
    raw = (row or {}).get("same_as")
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return None
    return value if value >= 0 else None


def repeated_in_request_rows(data: dict) -> list:
    """한 요청 안에서 같은 줄(`market + market_product_order_no + dome_no`)이 다시 온 줄.

    ⚠️ «이미 발주됨»(`DUPLICATE`)과 다르다 — **샀다는 뜻이 아니므로** 스피드고 정리 근거로 쓰지 않는다.
    """
    return [row for row in verify_rows(data) if _why_code(row) == "REPEATED_IN_REQUEST"]


def is_before_switch(row: dict) -> bool:
    """줄에 `before_switch: true` 가 붙었나 — 반자동에서 why `ok` 인 전환 전 주문."""
    value = (row or {}).get("before_switch")
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "y")
    return bool(value)


def before_switch_rows(data: dict) -> list:
    """전환 전 주문 — `before_switch: true` 거나 why `BEFORE_SWITCH` 인 줄(사용자 확인 대상)."""
    return [row for row in verify_rows(data)
            if is_before_switch(row) or _why_code(row) == "BEFORE_SWITCH"]


def report_refs(data: dict, key: str = "retry") -> list:
    """`unverified`·`retry` — `[{market_product_order_no, dome_no}]` 객체 목록.

    옛 서버가 맨 문자열 배열을 돌려줘도 같은 모양(`{"market_product_order_no": …}`)으로 읽는다.
    """
    value = (data or {}).get(key)
    if not isinstance(value, list):
        return []
    out: list = []
    for item in value:
        if isinstance(item, dict):
            ref = {}
            for name in ("market", "market_product_order_no", "market_order_no", "dome_no"):
                raw = item.get(name)
                if raw is not None and str(raw).strip():
                    ref[name] = str(raw).strip()
            if ref:
                out.append(ref)
        elif isinstance(item, str) and item.strip():
            out.append({"market_product_order_no": item.strip()})
    return out


def _ref_text(ref: dict) -> str:
    """`{market_product_order_no, dome_no}` → 'A1-01 · 도매매 12345678'."""
    parts = [str(ref.get("market_product_order_no") or "-")]
    if ref.get("dome_no"):
        parts.append(f"도매매 {ref['dome_no']}")
    if ref.get("market_order_no"):
        parts.append(f"주문 {ref['market_order_no']}")
    return " · ".join(parts)


def reserve_deadline(data: dict) -> float | None:
    """`reserve_expires_at` 을 epoch 초로. 이 시각 전에 결제해야 하고, 지나면 같은 run_id 로 다시 verify 한다."""
    return _parse_time((data or {}).get("reserve_expires_at"))


# ---------------------------------------------------------------------------
# 출력
# ---------------------------------------------------------------------------
def public_prompt(prompt: dict) -> dict:
    """본문을 뺀 공개용 프롬프트 정보 — stdout·로그·화면에는 이것만 나간다."""
    if not isinstance(prompt, dict):
        return {}
    content = prompt.get("content") or ""
    return {
        "id": prompt.get("id"),
        "title": prompt.get("title"),
        "content_hash": prompt.get("content_hash"),
        "updated_at": prompt.get("updated_at"),
        "chars": len(content) if isinstance(content, str) else None,
        "bytes": len(content.encode("utf-8")) if isinstance(content, str) else None,
    }


def _dump(obj: Any) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _won(value: Any) -> str:
    try:
        return f"{int(float(value)):,}원"
    except (TypeError, ValueError):
        return str(value)


def _when(epoch: float | None) -> str:
    """epoch 초 → KST 'YYYY-MM-DD HH:MM:SS'."""
    if epoch is None:
        return "-"
    return datetime.fromtimestamp(float(epoch), KST).strftime("%Y-%m-%d %H:%M:%S")


def _summary(data: dict, kind: str) -> None:
    """서버 응답 모양이 확정되지 않은 2차 액션의 사람용 요약(있으면 쓰고, 없으면 JSON)."""
    if kind == "order_owner":
        owner = data.get("owner") or data.get("order_owner")
        mode = data.get("mode")
        print(f"발주 주체: {owner or '(서버 응답에 없음)'} · 결제 모드: {mode or '(없음)'}")
        if data.get("max_orders") is not None or data.get("max_amount") is not None:
            print(f"하루 상한: {data.get('max_orders') if data.get('max_orders') is not None else '-'}건 / "
                  f"{_won(data.get('max_amount')) if data.get('max_amount') is not None else '-'}")
        print(f"도매매 연결: {'예' if data.get('domeme_linked') else '아니오/미확인'}")
        if str(owner).lower() not in ("pickle", "냥아모"):
            print("⚠️ 이 사업자는 냥아모 발주 주체가 아닙니다 — 발주를 진행하지 마세요.")
        return
    if kind == "gift_rules":
        rules = data.get("rules") if isinstance(data.get("rules"), list) else []
        if not rules:
            print("걸린 사은품 규칙이 없습니다.")
            return
        print(f"사은품 규칙 {len(rules)}건")
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            print(f"  · 본품 {rule.get('main_item_no')} → 사은품 {rule.get('gift_item_no')} "
                  f"x{rule.get('gift_qty', 1)} ({rule.get('qty_mode') or 'per_box'})"
                  f"{' · ' + str(rule.get('gift_title')) if rule.get('gift_title') else ''}")
        return
    if kind == "order_verify":
        rows = verify_rows(data)
        payable = verify_payable(data)
        auto = verify_auto_payable(data)
        totals = data.get("totals") if isinstance(data.get("totals"), dict) else {}
        head = f"검증: 통과 {len(payable)} / 전체 {len(rows)} · 자동 결제 가능 {len(auto)}"
        if totals.get("today_count") is not None:
            head += f" · 오늘 발주 {totals.get('today_count')}건"
        if totals.get("today_amount") is not None:
            head += f" / {_won(totals.get('today_amount'))}"
        if data.get("auto_allowed") is not None:
            head += f" · 자동결제 {'가능' if data.get('auto_allowed') else '불가(반자동으로 전환)'}"
        deadline = reserve_deadline(data)
        if deadline:
            head += f" · 예약 {_when(deadline)}까지"
        print(head)
        lines = []
        for row in rows:
            code = _why_code(row)
            switch = is_before_switch(row)
            mark = "✅" if row.get("ok") else "⛔"
            if row.get("ok") and (code in VERIFY_MANUAL_ONLY or switch):
                mark = "⚠️"
            ident = (row.get("market_product_order_no") or row.get("market_order_no")
                     or row.get("order_id") or "")
            if row.get("dome_no"):
                ident = f"{ident} · 도매매 {row['dome_no']}"
            if switch and code != "BEFORE_SWITCH":
                why = VERIFY_WHY_TEXT["BEFORE_SWITCH_ROW"]     # ok + before_switch: true
            elif code == "REPEATED_IN_REQUEST":
                # «이미 발주됨»이 아니라 같은 요청 안 중복 — 처음 나온 줄(same_as, 0부터)을 함께 보여 준다
                why = VERIFY_WHY_TEXT["REPEATED_IN_REQUEST"]
                same = _same_as_index(row)
                if same is not None:
                    why = f"{why} (요청 {same + 1}번째 줄과 같은 줄)"
            else:
                why = VERIFY_WHY_TEXT.get(code) or VERIFY_WHY_TEXT.get(str(row.get("why") or "").strip()) or \
                    str(row.get("why") or row.get("reason") or "")
            lines.append(f"  {mark} {ident} {('— ' + why) if why else ''}".rstrip())
        for line in lines:
            print(line)
        if not lines:
            _dump(data)
        elif len(payable) < len(rows):
            print("⚠️ 통과한 줄만 스피드고에서 결제하세요 — DUPLICATE·PENDING·CAP·역지마진·EMONEY_SHORT·"
                  "REPEATED_IN_REQUEST 은 결제 금지")
        if any(_why_code(row) in VERIFY_MANUAL_ONLY or is_before_switch(row) for row in rows):
            print("⚠️ ⚠️ 표시(CHECK·BEFORE_SWITCH·전환 전 주문)는 사람이 확인한 뒤에만 결제하세요 — 자동 결제 금지")
        repeated = repeated_in_request_rows(data)
        if repeated:
            print(f"⚠️ REPEATED_IN_REQUEST {len(repeated)}건 — 한 요청 안에서 같은 줄이 두 번 온 것일 뿐, "
                  f"«샀다»는 뜻이 아닙니다. 스피드고 정리 근거로 쓰지 마세요(정리는 DUPLICATE 만).")
        switch_rows = before_switch_rows(data)
        if switch_rows:
            print(f"⚠️ 전환 전 주문 {len(switch_rows)}건 — 사용자 확인 필요. "
                  f"이 줄은 서버가 예약하지 않습니다(반자동이면 확인 뒤 같은 run_id 로 다시 verify).")
        if any(row.get("ok") and not str(row.get("market_ordered_at") or "").strip() for row in rows):
            print("   market_ordered_at 이 없는 줄은 서버가 자동 결제 대상에서 뺀다.")
        for note in warn_list(data):
            print(f"⚠️ 경고: {note}")
        if deadline:
            print("   예약이 지났으면 같은 run_id 로 order-verify 를 다시 해 연장하세요.")
        return
    if kind == "order_report":
        lines = data.get("lines") if isinstance(data.get("lines"), list) else []
        paid_refs = report_refs(data, "paid")
        failed_refs = report_refs(data, "failed")
        paid = len([r for r in lines if isinstance(r, dict) and r.get("status") == "paid"]) or len(paid_refs)
        failed = len([r for r in lines if isinstance(r, dict) and r.get("status") == "failed"]) or len(failed_refs)
        total = max(len(lines), paid + failed)
        if isinstance(data.get("count"), int):
            total = data["count"]
        head = "보고 접수"
        if total:
            head += f": {total}건 (paid {paid} · failed {failed})"
        print(head + (f" · BUSY 재보고 {data.get('_busy_retries')}회" if data.get("_busy_retries") else ""))
        for note in warn_list(data):
            print(f"⚠️ 경고: {note}")
        for ref in report_refs(data, "unverified"):
            print(f"⚠️ 예약 없이 paid 로 기록: {_ref_text(ref)} — verify 로 예약하지 않은 줄입니다. 다음부터는 검증 뒤에 결제하세요")
        retries = report_refs(data, "retry")
        if retries:
            print("   서버가 다시 보내라 한 줄: " + ", ".join(_ref_text(ref) for ref in retries))
        return
    if kind == "gift_order":
        domeme = data.get("domeme_order_no") or data.get("order_no")
        dup = data.get("duplicate") is True or str(data.get("status") or "").upper() == "DUPLICATE"
        head = "사은품 발주 요청 접수"
        if dup:
            head = "이미 발주된 주문입니다(중복)"
        elif data.get("ok") is False:                  # 서버는 200 으로 답해도 발주는 안 나갔거나(skipped·failed) 모른다(check)
            head = "사은품 발주 결과를 확인해야 합니다 — 다시 발주하지 말고 도매매 구매내역을 보세요" if data.get("state") == "check" else "사은품 발주가 나가지 않았습니다"
        print(head + (f" · 도매매 주문번호 {domeme}" if domeme else ""))
        if data.get("message"):
            print(f"   {data.get('message')}")
            if data.get("ok") is False and "도매꾹 키" in str(data["message"]):      # 이 사업자에 연결된 키가 없다
                print(f"   사용자에게 이렇게 말하기: «{ORDER_KEY_SAY}»")
        for note in warn_list(data):
            print(f"⚠️ 경고: {note}")
        return
    _dump(data)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _add_common(parser: argparse.ArgumentParser, suppress: bool = False) -> None:
    default = argparse.SUPPRESS if suppress else False
    parser.add_argument("--json", action="store_true", default=default,
                        help="응답을 원본 JSON 으로 출력(본문은 늘 제외)")
    parser.add_argument("--base-url", default=argparse.SUPPRESS if suppress else None,
                        help="기본 https://catmad.kr/pickle-api.php")
    parser.add_argument("--cache-dir", default=argparse.SUPPRESS if suppress else None,
                        help="prompt_fetch 캐시 폴더(기본 ~/.cache/nyangamo)")
    parser.add_argument("--timeout", type=float,
                        default=argparse.SUPPRESS if suppress else 10.0,
                        help="요청 제한시간(초, 기본 10)")
    parser.add_argument("--token", default=argparse.SUPPRESS if suppress else None,
                        help="(권장하지 않음 — 프로세스 목록에 남습니다. NYANGAMO_AI_TOKEN 을 쓰세요)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nyangamo_api_client.py",
        description="냥아모(catmad.kr/pickle-api.php) 피클AI 실행 클라이언트",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="토큰: NYANGAMO_TOKEN_FILE > 설치 폴더 .nyangamo/app_token > NYANGAMO_AI_TOKEN. 401/403 은 재시도하지 않고 즉시 종료합니다.",
    )
    _add_common(parser)
    sub = parser.add_subparsers(dest="cmd", required=True)

    def cmd(name: str, help_text: str) -> argparse.ArgumentParser:
        return sub.add_parser(name, help=help_text, parents=[])

    p = cmd("health", "서버 상태·기능·한도(토큰 불필요)")
    _add_common(p, suppress=True)

    p = cmd("whoami", "내 계정·기기·이용권")
    _add_common(p, suppress=True)

    p = cmd("guides", "가공 지침을 받아 guides/ 에 쓴다(못 받으면 받아 둔 판)")
    _add_common(p, suppress=True)

    p = cmd("prompt-fetch", "프롬프트 본문 확보(로컬 캐시 재사용)")
    p.add_argument("prompt_id")
    p.add_argument("--force", action="store_true", help="캐시를 무시하고 다시 받기")
    p.add_argument("--max-age", type=float, default=None, help="캐시 허용 나이(초)")
    _add_common(p, suppress=True)

    p = cmd("ban-check", "금칙어 검사(20개 일괄)")
    p.add_argument("texts", nargs="*", help="검사할 글(여러 개)")
    p.add_argument("--file", default=None, help="글 목록 파일(JSON 배열 또는 한 줄에 하나)")
    p.add_argument("--stdin", action="store_true", help="표준입력에서 줄 단위로 읽기")
    p.add_argument("--biz-id", default=None)
    p.add_argument("--truncate", action="store_true", help="200자 초과분을 잘라서 보내기")
    p.add_argument("--no-chunk", action="store_true", help="20개 넘으면 나누지 않고 오류")
    _add_common(p, suppress=True)

    p = cmd("run-report", "세트 실행 보고(상품명 원문 금지)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--prompt-id", required=True)
    p.add_argument("--set-no", required=True, type=int)
    p.add_argument("--done", type=int, default=0)
    p.add_argument("--ban-hit", type=int, default=0)
    p.add_argument("--failed", type=int, default=0)
    p.add_argument("--note", default=None)
    _add_common(p, suppress=True)

    p = cmd("run-status", "오늘(또는 지정일) 실행 현황")
    p.add_argument("--date", default=None, help="YYYY-MM-DD")
    _add_common(p, suppress=True)

    p = cmd("order-owner", "사업자 발주 주체·결제 모드·1회 상한")
    p.add_argument("biz_id")
    _add_common(p, suppress=True)

    p = cmd("gift-rules", "사업자 사은품 규칙")
    p.add_argument("biz_id")
    _add_common(p, suppress=True)

    p = cmd("order-verify", "결제 직전 주문 교차 검증(30분 예약)")
    p.add_argument("biz_id")
    p.add_argument("--run-id", required=True)
    p.add_argument("--mode", default="manual", choices=["manual", "auto"])
    p.add_argument("--orders-file", required=True, help="JSON 배열 / {\"orders\":[]} / JSONL")
    p.add_argument("--emoney-balance", default=None, help="스피드고 e-money 잔액(넣으면 잔액 부족을 서버가 막음)")
    _add_common(p, suppress=True)

    p = cmd("order-report", "결제 결과 보고(paid[]/failed[] 객체 · 멱등 · 503 BUSY 는 같은 본문으로 재보고)")
    p.add_argument("biz_id")
    p.add_argument("--run-id", required=True)
    p.add_argument("--paid", default="", help="마켓상품주문번호(콤마 구분) — --orders-file 과 함께 4키 줄로 바꿈")
    p.add_argument("--failed", default="", help="마켓상품주문번호(콤마 구분) — --orders-file 과 함께 4키 줄로 바꿈")
    p.add_argument("--orders-file", default=None,
                   help="order-verify 에 쓴 주문 파일 — --paid/--failed 의 번호를 market·market_order_no·dome_no 로 채운다")
    p.add_argument("--status-file", default=None,
                   help='{"paid":[{market,market_product_order_no,market_order_no,dome_no}],"failed":[…]}, '
                        '또는 "lines":[{…,"status":"paid"}] 파일')
    p.add_argument("--emoney-before", default=None, help="결제 전 e-money 잔액")
    p.add_argument("--emoney-after", default=None, help="결제 후 e-money 잔액(차액 검증)")
    p.add_argument("--busy-attempts", type=int, default=None,
                   help="503 BUSY 때 총 시도 횟수(기본 3 = 처음 + 재보고 2)")
    _add_common(p, suppress=True)

    p = cmd("gift-order", "사은품 걸린 주문을 서버에 맡기기")
    p.add_argument("biz_id")
    p.add_argument("--market", required=True)
    p.add_argument("--market-product-order-no", default=None,
                   help="마켓상품주문번호(필수, 문자열 1~64자)")
    p.add_argument("--market-order-no", default=None, help="마켓주문번호(문자열 1~64자) — 없으면 --market-order-id")
    p.add_argument("--market-order-id", default=None, help="(옛 이름) 마켓주문번호 — --market-order-no 가 없을 때 씀")
    p.add_argument("--dome-no", default=None, help="도매매 상품번호(숫자 1~10자) — 없으면 --main-item-no")
    p.add_argument("--main-item-no", default=None, help="본품 도매매 상품번호(= dome_no)")
    p.add_argument("--qty", type=int, default=1)
    p.add_argument("--opt", default=None, help="본품 옵션 코드")
    p.add_argument("--receiver-file", default=None, help='{"name":…,"phone":…,"zip":…,"addr1":…,"addr2":…,"memo":…} JSON')
    p.add_argument("--receiver-name", default=None)
    p.add_argument("--receiver-phone", default=None)
    p.add_argument("--zip", default=None)
    p.add_argument("--addr1", default=None)
    p.add_argument("--addr2", default=None)
    p.add_argument("--receiver-memo", default=None)
    _add_common(p, suppress=True)

    p = cmd("auth-app", "앱에 이미 된 연결로 스크립트용 토큰 받아 저장(코드 승인 없음)")
    _add_common(p, suppress=True)

    p = cmd("auth-start", '기기 코드 발급(device_name 기본 "피클 AI 예약")')
    p.add_argument("--device-name", default=DEFAULT_DEVICE_NAME)
    _add_common(p, suppress=True)

    p = cmd("auth-poll", "기기 코드 승인 확인 → 토큰 저장")
    p.add_argument("device_code")
    p.add_argument("--token-out", default=None, help="토큰을 저장할 파일(기본 설치 폴더 .nyangamo/app_token, 0600)")
    p.add_argument("--print-token", action="store_true",
                   help="토큰을 화면에 출력(권장하지 않음 — 로그·대화에 남습니다)")
    _add_common(p, suppress=True)

    p = cmd("cache", "prompt_fetch 캐시·오늘 fetch 횟수")
    p.add_argument("--clear", action="store_true")
    _add_common(p, suppress=True)
    return parser


def _client_from_args(args) -> NyangamoClient:
    return NyangamoClient(
        token=getattr(args, "token", None),
        base_url=getattr(args, "base_url", None),
        cache_dir=getattr(args, "cache_dir", None),
        timeout=getattr(args, "timeout", 10.0) or 10.0,
    )


def _load_texts(args) -> list:
    texts: list = list(getattr(args, "texts", []) or [])
    path = getattr(args, "file", None)
    if path:
        raw = Path(path).expanduser().read_text(encoding="utf-8")
        raw = raw.strip()
        if not raw:
            return texts
        if raw.startswith("["):
            data = json.loads(raw)
            if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
                raise ValueError("파일이 글 목록(JSON 문자열 배열)이 아닙니다.")
            texts.extend(data)
        else:
            texts.extend([line.strip() for line in raw.splitlines() if line.strip()])
    if getattr(args, "stdin", False):
        for line in sys.stdin:
            line = line.strip()
            if line:
                texts.append(line)
    return texts


def _load_orders(path: str) -> list:
    raw = Path(path).expanduser().read_text(encoding="utf-8").strip()
    if not raw:
        raise ValueError("주문 파일이 비어 있습니다.")
    try:
        data = json.loads(raw)
    except ValueError:
        rows = []
        for line in raw.splitlines():
            line = line.strip()
            if line:
                rows.append(json.loads(line))       # JSONL
        return rows
    if isinstance(data, dict):
        data = data.get("orders")
    if not isinstance(data, list):
        raise ValueError('주문 파일은 JSON 배열 또는 {"orders": [...]} 형식이어야 합니다.')
    return data


def _rows_from_ids(name: str, tokens: Sequence[str], orders: Sequence[dict]) -> list:
    """마켓상품주문번호들 → order-verify 에 쓴 주문 파일의 줄.

    줄마다 market·market_order_no·dome_no 가 필요해져서 번호만으로는 보고를 채울 수 없다.
    같은 마켓상품주문번호의 줄이 둘 이상이면(11번가 한 주문 두 상품) 어느 줄인지 알 수 없어 멈춘다.
    """
    index: dict = {}
    for order in orders:
        if isinstance(order, dict) and str(order.get("market_product_order_no") or "").strip():
            index.setdefault(str(order["market_product_order_no"]).strip(), []).append(order)
    out: list = []
    for token in tokens:
        matches = index.get(str(token).strip()) or []
        if len(matches) != 1:
            raise ValueError(f"--{name} '{token}' 를 주문 파일에서 하나로 찾지 못했습니다(찾은 줄 {len(matches)}개) — "
                             f"market_product_order_no 로 찾습니다. 줄을 직접 넣거나 --orders-file 을 확인해 주세여.")
        out.append(matches[0])
    return out


def _dispatch(args) -> int:
    client = _client_from_args(args)
    as_json = bool(getattr(args, "json", False))
    cmd = args.cmd

    if cmd == "health":
        data = client.health()
        if as_json:
            _dump(data)
            return EXIT_OK
        features = data.get("features") or {}
        limits = data.get("limits") or {}
        print(f"냥아모 API 연결됨 — build {data.get('build') or '-'} · {data.get('name') or ''}".rstrip())
        if features:
            print("기능: " + ", ".join(f"{k}={'켜짐' if v else '꺼짐'}" for k, v in features.items()))
        if limits:
            print("한도: " + ", ".join(f"{k}={v}" for k, v in limits.items()))
        pending = [k for k, v in features.items() if v is False] if isinstance(features, dict) else []
        if pending:
            print("⚠️ 아직 꺼진 기능: " + ", ".join(pending))
        return EXIT_OK

    if cmd == "whoami":
        data = client.whoami()
        if as_json:
            _dump(data)
            return EXIT_OK
        user = data.get("user") or {}
        device = data.get("device") or {}
        ent = data.get("entitlement") or {}
        print(f"계정: {user.get('id') or user.get('label') or '-'}")
        if device:
            print(f"기기: {device.get('name') or '-'} · 만료 {device.get('expires_at') or '-'}")
        if ent:
            plan = {"trial": "체험", "paid": "유료", "revoked": "중지"}.get(str(ent.get("plan")), ent.get("plan"))
            print(f"이용권: {plan or '-'} · {ent.get('expires_at') or '-'}")
            if ent.get("valid") is False:
                print("⚠️ 이용권이 유효하지 않습니다 — https://catmad.kr/pickle-login.php")
        if data.get("points") is not None:
            print(f"포인트: {data.get('points')} P")
        return EXIT_OK

    if cmd == "guides":
        code, text = sync_guides(client)
        print(text, file=sys.stderr if code else sys.stdout)
        return code

    if cmd == "prompt-fetch":
        data = client.prompt_fetch(args.prompt_id, force=args.force, max_age=args.max_age)
        prompt = data.get("prompt") or {}
        view = public_prompt(prompt)
        view["cached"] = bool(data.get("_cached"))
        view["cache_until"] = data.get("cache_until")
        view["today_fetches"] = client.today_fetches()
        view["fetch_per_day"] = FETCH_PER_DAY
        view["cache_file"] = str(client._cache_path(args.prompt_id))
        if as_json:
            _dump(view)
            return EXIT_OK
        print(f"✅ 프롬프트 확보: {view.get('id') or args.prompt_id}")
        if view.get("title"):
            print(f"   제목: {view['title']}")
        print(f"   본문 해시: {view.get('content_hash') or '-'} "
              f"({view.get('chars') if view.get('chars') is not None else '?'}자 / "
              f"{view.get('bytes') if view.get('bytes') is not None else '?'}바이트)")
        print("   출처: " + ("캐시 재사용" if view["cached"] else "서버에서 새로 받음"))
        print(f"   오늘 실제 fetch: {view['today_fetches']}/{FETCH_PER_DAY}")
        print(f"   본문 파일: {view['cache_file']} (0600 · 화면·로그에 출력하지 않음)")
        return EXIT_OK

    if cmd == "ban-check":
        texts = _load_texts(args)
        if not texts:
            raise ValueError("검사할 글이 없습니다 — 인자·--file·--stdin 중 하나로 주세요.")
        data = client.ban_check(texts, chunk=not args.no_chunk,
                                truncate=args.truncate, biz_id=args.biz_id)
        if as_json:
            _dump(data)
            return EXIT_OK
        rows = data.get("results") or []
        bad = [r for r in rows if not r.get("ok", True)]
        print(f"금칙어 검사 {len(rows)}건 · 걸림 {len(bad)}건 · 요청 {data.get('calls')}회")
        for row in bad:
            hits = row.get("hits") or []
            words = ", ".join(sorted({str(h.get("word")) for h in hits if isinstance(h, dict)}))
            print(f"  ⛔ {row.get('text_index')}: {words or '(사유 미상)'}")
            if row.get("cleaned"):
                print(f"     정리안: {row['cleaned']}")
        checked = data.get("checked") or {}
        if checked.get("ban") == "unavailable":
            print("⚠️ 냥AI 금지어 목록은 지금 못 봤습니다(나머지는 검사됨).")
        return EXIT_OK

    if cmd == "run-report":
        data = client.run_report(args.run_id, args.prompt_id, args.set_no,
                                 done=args.done, ban_hit=args.ban_hit,
                                 failed=args.failed, note=args.note)
        if as_json:
            _dump(data)
            return EXIT_OK
        print(f"✅ 실행 보고 접수: run {args.run_id} · {args.set_no}세트 "
              f"(완료 {args.done} · 금칙어 {args.ban_hit} · 실패 {args.failed})")
        return EXIT_OK

    if cmd == "run-status":
        data = client.run_status(args.date)
        if as_json:
            _dump(data)
            return EXIT_OK
        runs = data.get("runs") if isinstance(data.get("runs"), list) else []
        totals = data.get("totals") if isinstance(data.get("totals"), dict) else {}
        print(f"실행 현황 {len(runs)}건" + (f" · 합계 {totals}" if totals else ""))
        for run in runs:
            if not isinstance(run, dict):
                continue
            print(f"  · {run.get('run_id')} {run.get('prompt_id')} "
                  f"{run.get('sets') or '?'}세트 · 완료 {run.get('done')} · "
                  f"금칙어 {run.get('ban_hit')} · 실패 {run.get('failed')}")
        return EXIT_OK

    if cmd == "order-owner":
        data = client.order_owner(args.biz_id)
        _dump(data) if as_json else _summary(data, "order_owner")
        return EXIT_OK

    if cmd == "gift-rules":
        data = client.gift_rules(args.biz_id)
        _dump(data) if as_json else _summary(data, "gift_rules")
        return EXIT_OK

    if cmd == "order-verify":
        orders = _load_orders(args.orders_file)
        data = client.order_verify(args.biz_id, args.run_id, orders, mode=args.mode,
                                   emoney_balance=args.emoney_balance)
        _dump(data) if as_json else _summary(data, "order_verify")
        return EXIT_OK

    if cmd == "order-report":
        lines = None
        paid: list = []
        failed: list = []
        if args.status_file:
            blob = json.loads(Path(args.status_file).expanduser().read_text(encoding="utf-8"))
            if isinstance(blob, dict):
                lines = blob.get("lines") or blob.get("report")
                paid = list(blob.get("paid") or [])
                failed = list(blob.get("failed") or [])
                if args.emoney_before is None and blob.get("emoney_before") is not None:
                    args.emoney_before = blob.get("emoney_before")
                if args.emoney_after is None and blob.get("emoney_after") is not None:
                    args.emoney_after = blob.get("emoney_after")
            elif isinstance(blob, list):
                lines = blob
            else:
                raise ValueError('{"paid":[…]}/{"failed":[…]}/"lines":[…] 또는 [{"…","status":"paid"}] 형식이어야 합니다.')
        paid_tokens = [tok for tok in re.split(r"[,\s]+", args.paid or "") if tok]
        failed_tokens = [tok for tok in re.split(r"[,\s]+", args.failed or "") if tok]
        if paid_tokens or failed_tokens:
            if not args.orders_file:
                raise ValueError("--paid/--failed 는 마켓상품주문번호만으로는 줄을 채울 수 없습니다 — "
                                 "order-verify 에 쓴 --orders-file 을 같이 주세요(#4906).")
            orders = _load_orders(args.orders_file)
            paid = paid + _rows_from_ids("paid", paid_tokens, orders)
            failed = failed + _rows_from_ids("failed", failed_tokens, orders)
        data = client.order_report(args.biz_id, args.run_id, paid=paid, failed=failed,
                                   lines=lines, emoney_before=args.emoney_before,
                                   emoney_after=args.emoney_after,
                                   busy_attempts=args.busy_attempts)
        _dump(data) if as_json else _summary(data, "order_report")
        return EXIT_OK

    if cmd == "gift-order":
        receiver = None
        if args.receiver_file:
            receiver = json.loads(Path(args.receiver_file).expanduser().read_text(encoding="utf-8"))
        inline = {"name": args.receiver_name, "phone": args.receiver_phone, "zip": args.zip,
                  "addr1": args.addr1, "addr2": args.addr2, "memo": args.receiver_memo}
        inline = {k: v for k, v in inline.items() if v}
        if inline:
            receiver = dict(receiver or {})
            receiver.update(inline)
        data = client.gift_order(args.biz_id, args.market,
                                 market_order_id=args.market_order_id,
                                 main_item_no=args.main_item_no, qty=args.qty,
                                 receiver=receiver, opt=args.opt,
                                 market_product_order_no=args.market_product_order_no,
                                 market_order_no=args.market_order_no,
                                 dome_no=args.dome_no)
        _dump(data) if as_json else _summary(data, "gift_order")
        return EXIT_HUMAN if data.get("ok") is False else EXIT_OK

    if cmd == "auth-app":
        print(auth_app(client=client))
        return EXIT_OK

    if cmd == "auth-start":
        data = client.auth_start(args.device_name)
        if as_json:
            _dump({k: v for k, v in data.items() if k not in SECRET_KEYS})
            return EXIT_OK
        print("냥아모 연결 — 아래 코드를 화면에서 승인해 주세요.")
        print(f"   기기 이름: {args.device_name}")
        print(f"   코드: {data.get('user_code') or '-'}")
        print(f"   주소: {data.get('verify_url') or VERIFY_URL}")
        print(f"   만료: {data.get('expires_in') or '?'}초 · 확인 간격 {data.get('interval') or 3}초")
        print(f"   승인 뒤: auth-poll {data.get('device_code') or '<device_code>'}")
        return EXIT_OK

    if cmd == "auth-poll":
        data = client.auth_poll(args.device_code)
        status = str(data.get("status") or "unknown")
        token = data.get("app_token")
        if as_json:
            _dump({k: v for k, v in data.items() if k not in ("app_token",)} |
                  ({"app_token_set": bool(token)} if token else {}))
            if token and args.print_token:
                print(token)
            return EXIT_OK
        if status == "approved" and token:
            target = Path(args.token_out).expanduser() if args.token_out \
                else token_file()
            _atomic_write(target, (token + "\n").encode("utf-8"), 0o600)
            print("✅ 승인됐습니다.")
            print(f"   토큰 저장: {target} (0600)")
            print("   토큰은 vault 에 넣어 주세요 — 화면·로그에 출력하지 않습니다.")
            if args.print_token:
                print(token)
            return EXIT_OK
        print(f"연결 상태: {status}")
        if status in ("denied", "expired", "consumed"):
            print("   `auth-start` 로 코드를 다시 받아 주세요.")
        return EXIT_OK

    if cmd == "cache":
        if args.clear:
            removed = client.cache_clear()
            print(f"캐시 {removed}개 삭제 — {client.cache_dir}")
            return EXIT_OK
        stats = client.cache_stats()
        if as_json:
            _dump(stats)
            return EXIT_OK
        print(f"캐시 폴더: {stats['cache_dir']}")
        print(f"프롬프트 캐시 {stats['files']}개 · {stats['bytes']:,}바이트")
        print(f"오늘 실제 fetch: {stats['today_fetches']}/{stats['fetch_per_day']}")
        return EXIT_OK

    raise ValueError(f"모르는 명령: {cmd}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _dispatch(args)
    except NyangamoError as exc:
        sys.stderr.write(f"❌ [{exc.code}] {exc.message}\n")
        if exc.code == "DUPLICATE" and exc.detail.get("domeme_order_no"):
            sys.stderr.write(f"   처음 받은 도매매 주문번호: {exc.detail['domeme_order_no']}\n")
        if exc.exit_code == EXIT_AUTH:
            sys.stderr.write(f"   재연결: {VERIFY_URL}\n")
        return exc.exit_code
    except (ValueError, KeyError) as exc:
        sys.stderr.write(f"❌ [BAD_INPUT] {exc}\n")
        return EXIT_USAGE


if __name__ == "__main__":   # pragma: no cover
    sys.exit(main())
