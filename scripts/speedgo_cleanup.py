#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 «공간 확보» — 마켓별 판매중지·전송실패·오래된(주문이력없음) 상품 삭제 (브라우저 없이).

브라우저 확장의 공간 확보와 같은 동작을 HTTP 로 한다.
원본(로직을 그대로 옮김)의 자리
  - 상수·plan 정규화·지울 수 계산: 261~338행 (SPEEDGO_CLEANUP_MARKETS · SPEEDGO_DEL_MARKET_CODE ·
    SPEEDGO_OLD_LIMIT_DEF · SPEEDGO_OLD_BOUNDS · _speedgoNormalizeOldPlan · _speedgoOldToDelete)
  - 목록 주소·총 건수·등록 수 세기: _speedgoSendListUrl · _speedgoParseTotal · _speedgoCountSuccess (414~470행)
  - 삭제 폼: _speedgoDelForm (478행) — delOther 는 반드시 빈값(채우면 모든 마켓에서 지운다, 실측)
  - 판매중지·전송실패: _speedgoCleanupOne (28행) — pageLimit 500 으로 받고 지우기를 반복(마켓당 30회)
  - 오래된 상품: _speedgoDeleteOldOne (509행) — SUCCESS+주문이력없음(orderSearch=2)을 pageLimit 50 으로
    마지막 페이지부터 거꾸로 N개 모아 500개씩 POST
  - 순서·수 세는 시점: speedgo_cleanup (2054행) — stopsell → error → old(지우기 직전에 센다). 원본은 앞의 둘을 6마켓 모두에서 했지만 냥아모는 켠 마켓만

«안 팔린 것만» 판정 = 스피드고 목록의 `orderSearch=2`(주문이력없음) 필터(서버가 거른다).
  판매중지(STOPSELL)·오래된 상품(SUCCESS)은 이 필터로 고르고, 전송실패(ERROR)는 원본대로 필터 없이 전부.
  오래된 상품 지울 수 = min(max, 주문이력없음 수, 등록 수 − ceil(한도×pct/100))  (count 모드는 min(count, 주문이력없음 수))
  원본의 «넘침(over) 추가분»은 옮기지 않았다(냥아모 쪽에 넘침 입력이 없다).

엔드포인트
  GET  {speedgo}/send/send_list.php?status=…&types=<마켓>&dateType=7&pageLimit=…&orderSearch=…&b2bStatus=0
       &fromOversea=0&sender_date1=&sender_date2=&sstore=0…&pagenum=<0부터>
       → «상품목록 (총 N건)» · «총 N 페이지» · input[name="item[]"] · form#itemGo
  POST {speedgo}/market/mkt_marketIng.php  (itemGo 폼 전체 + mode=delData + item=<콤마 목록>, delOther 빈값)

쓰는 법
    python scripts/speedgo_cleanup.py count
    python scripts/speedgo_cleanup.py run --plan plan.json            # 미리보기(대상 수만)
    python scripts/speedgo_cleanup.py run --plan - --apply < plan.json  # 실제 삭제
    python scripts/speedgo_cleanup.py run --plan plan.json --only coupang     # 그 마켓의 오래된(주문이력 없음) 상품만 — 판매중지·전송실패와 다른 마켓은 건드리지 않는다
    python scripts/speedgo_cleanup.py unblock --item-no 번호,번호 --market gmkt,iac [--apply]
        # 다시 보내기 전에 — 그 상품의 «전송실패» 줄만 치운다. 이 줄이 남아 있으면 새로 보내도 «이미 등록된 상품입니다»로 거절된다.
        # 올라가 있는(SUCCESS) 상품은 지우지 않고 live 로 알린다 — 그 마켓에는 다시 보내지 않는다.
  plan = {mode:'ratio'|'count', pct, max, count, markets:{smartstore:{on,limit}, …}}

지키는 선
- 기본은 미리보기. `--apply` 일 때만 POST 한다. 켠 마켓에서만 지운다(판매중지·전송실패도) — 켠 마켓이 없으면 아무것도 지우지 않는다.
- 삭제 뒤 목록을 다시 세어 실제로 줄었는지 확인한다(응답 문구는 근거로 쓰지 않는다). 덜 줄었으면 failed.
- **삭제 응답만 오고 목록 총 건수가 줄지 않으면**(무반응·0건 감소) 같은 마켓을 다시 돌리지 않는다 —
  그 자리에서 failed 로 적고 다음 마켓으로 넘어간다(느린 마켓 하나가 판 전체를 잡아먹지 않게).
- 로그인·세션 캐시는 speedgo_mybox_delete.py 의 Speedgo 를 그대로 쓴다(DOMEGGOOK_ID/PW).

시간 (셸 300초)
- `--time-budget`(기본 240초)을 넘기기 전에 스스로 멈추고, 지금까지 잰 결과를 «정상 JSON» 으로 낸다.
  등록 수(마지막 count_all) 몫으로 RESERVE_COUNT 초를 남기고, 남은 시간이 MIN_STEP 초보다 적으면
  새 삭제를 시작하지 않는다. 멈췄으면 top-level `stopped` 에 어느 단계에서 왜 멈췄는지 적는다.
- 마켓끼리는 서로 독립이라 `--workers`(기본 3) 만큼 동시에 돈다 — 로그인 1회 뒤 쿠키를 복사한
  스레드별 Session(clone)을 쓰고, 시작을 0~0.6초 흩는다. `--workers 1` 이면 예전처럼 마켓 순차.
  단계 순서(stopsell → error → old)는 그대로다. 삭제는 마켓 안에서 한 번에 하나씩(같은 마켓 두 요청 동시 없음).
- 오래된 상품 목록은 pageLimit 50 이라 500건이면 10장 — 필요한 장을 PAGE_WORKERS 만큼 동시에 받는다.

출력(JSON 한 줄, 냥아모 `POST api/cleanup/report` 본문 그대로)
  count: {registered:{m:n}, checked_at, failed:[…]}
  run:   {dry_run, registered:{m:n}, result:{stopsell:{m:n}, error:{m:n}, old:{m:n}}, failed:[{market,stage,reason}], at,
          stopped?:{stage, reason, elapsed}}     ← 시간 초과로 끝까지 못 갔을 때만
  registered 는 실행이 끝난 뒤 다시 센 등록(SUCCESS) 수다.

종료코드: 0 성공 · 2 사용법 · 3 연결 실패 · 4 로그인 실패 · 5 일부 마켓 실패(또는 시간 초과로 멈춤)
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import os
import random
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import read_json, take_turn, write_json  # noqa: E402
from speedgo_mybox_delete import (  # noqa: E402
    DEFAULT_JS_LOGIN, DEFAULT_LOGIN, DEFAULT_SESSION_CACHE, DEFAULT_SPEEDGO,
    EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE,
    SafeSession, Speedgo, SpeedgoError, looks_logged_out, parse_item_nos, table_rows,
)
from speedgo_mybox_edit import _FormParser  # noqa: E402
from live_signal import Live  # noqa: E402

MARKETS = ["smartstore", "coupang", "elevenst", "lotteon", "iac", "gmkt"]
DEL_MARKET_CODE = {"smartstore": "ss", "coupang": "cp", "elevenst": "es", "lotteon": "lo", "iac": "iac", "gmkt": "gmkt"}
OLD_LIMIT_DEF = {"smartstore": 10000, "coupang": 10000, "elevenst": 5000, "lotteon": 2000, "iac": 2000, "gmkt": 2000}
PCT_MIN, PCT_MAX, PCT_DEF = 50, 100, 90
MAX_MAX, MAX_DEF = 5000, 500
COUNT_MIN, COUNT_MAX, COUNT_DEF = 10, 500, 50

SEND_LIST_PATH = "/send/send_list.php"
MARKET_ING_PATH = "/market/mkt_marketIng.php"
SWEEP_PAGE_LIMIT = 500       # 판매중지·전송실패
SWEEP_MAX_ITER = 30
OLD_PAGE_LIMIT = 50
POST_CHUNK = 500

# ---- 시간·동시성 ---------------------------------------------------------------
TIME_BUDGET = 240.0     # 셸 300초 — 이만큼 쓰고 멈춘다(넘기면 셸이 죽여 결과를 못 낸다)
STAGES = ("stopsell", "error", "old")
RESERVE_COUNT = 20.0    # 마지막 등록 수(6마켓 병렬 GET)에 남겨 둘 초
MIN_STEP = 4.0          # 이보다 적게 남으면 새 삭제(목록+POST)를 시작하지 않는다
WORKERS = 3             # 마켓끼리 동시에 도는 수 (1 = 예전처럼 순차)
PAGE_WORKERS = 4        # 오래된 상품 목록 페이지를 동시에 받는 수
COUNT_JITTER = 0.6      # 동시 시작을 0~0.6초 흩는다(같은 순간 폭주 방지)

_TOTAL_RE = re.compile(r"\(총\s*([\d,]+)건\)")
_PAGES_RE = re.compile(r"총\s*(\d+)\s*페이지")
_PAGENUM_RE = re.compile(r"[?&](?:amp;)?pagenum=(\d+)")


# ---- 시한 ---------------------------------------------------------------------
class TimeUp(Exception):
    """실행 시간 상한에 닿았다 — 지금까지 잰 결과로 정상 JSON 을 낸다.

    `partial` 은 이미 서버에 보낸 삭제 건수다(재조회 확인은 못 했지만 «보냈다»는 사실은 남긴다).
    """

    def __init__(self, detail: str = "", partial: int = 0):
        super().__init__(detail or "시간 초과로 중단")
        self.detail = detail or "시간 초과로 중단"
        self.partial = int(partial or 0)


class Deadline:
    """`--time-budget` 안에서만 일한다. budget <= 0 이면 제한 없음."""

    def __init__(self, budget: float = TIME_BUDGET, started: float | None = None, stop_files=()):
        self.budget = float(budget)
        self.stop_files = tuple(stop_files)       # 하나라도 생기면 다음 요청 전에 멈춘다(세트 중단 · 저장 시작)
        self.started = time.monotonic() if started is None else started

    def elapsed(self) -> float:
        return time.monotonic() - self.started

    def remaining(self) -> float:
        if any(os.path.exists(p) for p in self.stop_files):
            return 0.0
        return math.inf if self.budget <= 0 else self.budget - self.elapsed()

    def exhausted(self, need: float = 0.0) -> bool:
        return self.remaining() <= need

    def reserve(self) -> float:
        """등록 수 몫으로 남길 초 — 예산이 작으면 그만큼 줄인다(예산 20초인데 20초를 남기면 아무것도 못 한다)."""
        return 0.0 if self.budget <= 0 else min(RESERVE_COUNT, self.budget * 0.2)

    def check(self, detail: str, need: float = MIN_STEP, partial: int = 0):
        if self.exhausted(need):
            raise TimeUp(detail, partial)


# ---- 이어 하기 ------------------------------------------------------------------
class Progress:
    """한 세트의 삭제를 여러 조각으로 나눠 돌 때의 기록 — 끝난 마켓은 다시 안 돌고, 보낸 수를 합쳐 마켓당 최대를 지킨다.
    삭제를 보내기 «전에» 파일에 적는다: 명령이 도중에 죽어도 다음 조각이 상한을 새로 세지 않는다."""

    def __init__(self, path: str | None = None):
        self.path, self.lock = path, threading.Lock()
        data = (read_json(path) if path else None) or {}
        self.sent, self.result, self.done = ({s: dict((data.get(k) or {}).get(s) or {}) for s in STAGES} for k in ("sent", "result", "done"))

    def add(self, kind: str, stage: str, market: str, n: int) -> None:
        with self.lock:
            part = getattr(self, kind)[stage]
            part[market] = part.get(market, 0) + n
            self._save()

    def end(self, stage: str, market: str, why: str = "") -> None:
        with self.lock:
            self.done[stage][market] = why
            self._save()

    def todo(self, stage: str, markets) -> list:
        return [m for m in markets if m not in self.done[stage]]

    def total(self) -> dict:
        """지운 수 — 확인한 것과 보낸 것 중 큰 쪽(확인 전에 끊긴 조각도 빠뜨리지 않게). 실패한 마켓은 세지 않는다."""
        return {s: {m: max(self.result[s].get(m, 0), self.sent[s].get(m, 0))
                    for m in MARKETS if (m in self.result[s] or m in self.sent[s]) and not self.done[s].get(m)} for s in STAGES}

    def failed(self) -> list:
        return [{"market": m, "stage": s, "reason": why} for s in STAGES for m, why in self.done[s].items() if why]

    def _save(self, **more) -> None:
        if self.path:
            write_json(self.path, dict(sent=self.sent, result=self.result, done=self.done, **more))

    def close(self, out: dict) -> None:
        with self.lock:
            self._save(out=out, complete="stopped" not in out)


# ---- plan --------------------------------------------------------------------
def _clamp_int(v, lo, hi, default):
    try:
        n = int(str(v).strip().split(".")[0]) if not isinstance(v, bool) else None
    except (TypeError, ValueError):
        n = None
    return default if n is None else min(hi, max(lo, n))


def normalize_plan(raw):
    """_speedgoNormalizeOldPlan 과 같다. 못 읽으면 None."""
    p = raw
    if isinstance(p, str):
        try:
            p = json.loads(p)
        except ValueError:
            return None
    if not isinstance(p, dict):
        return None
    src = p.get("markets") if isinstance(p.get("markets"), dict) else {}
    markets = {}
    for m in MARKETS:
        s = src.get(m) if isinstance(src.get(m), dict) else {}
        markets[m] = {"on": s.get("on") is True, "limit": _clamp_int(s.get("limit"), 1, 10_000_000, OLD_LIMIT_DEF[m])}
    return {"mode": "count" if p.get("mode") == "count" else "ratio",
            "pct": _clamp_int(p.get("pct"), PCT_MIN, PCT_MAX, PCT_DEF),
            "max": _clamp_int(p.get("max"), 1, MAX_MAX, MAX_DEF),
            "count": _clamp_int(p.get("count"), COUNT_MIN, COUNT_MAX, COUNT_DEF),
            "markets": markets}


def old_to_delete(plan, market, current, no_order) -> int:
    """_speedgoOldToDelete(over 없음)와 같다."""
    m = plan["markets"].get(market)
    if not m or not m["on"]:
        return 0
    avail = max(0, int(no_order))
    if plan["mode"] == "count":
        return min(plan["count"], avail)
    return max(0, min(plan["max"], avail, int(current) - math.ceil(m["limit"] * plan["pct"] / 100)))


# ---- HTML ----------------------------------------------------------------------
def parse_total(html: str):
    m = _TOTAL_RE.search(html)
    return int(m.group(1).replace(",", "")) if m else None


def parse_pages(html: str, items: list) -> int:
    m = _PAGES_RE.search(html)
    if m and int(m.group(1)) > 0:
        return int(m.group(1))
    nums = [int(x) for x in _PAGENUM_RE.findall(html)]
    if nums:
        return max(nums) + 1
    return 1 if items else 0


class _ItemGoForm(_FormParser):
    """JS `itemGo.elements` 처럼 이름 있는 입력을 체크 여부와 상관없이 그대로 싣는다."""

    def _input(self, a: dict):
        name = a.get("name")
        if name:
            typ = (a.get("type") or "text").lower()
            self.fields.append((name, a.get("value", "on" if typ in ("checkbox", "radio") else "")))


def del_form(html: str, ids: list, expect_market: str | None = None) -> list:
    """_speedgoDelForm 과 같다. itemGo 가 없으면 None."""
    if not re.search(r"<form\b[^>]*id\s*=\s*[\"']itemGo[\"']", html, re.I):
        return None
    parser = _ItemGoForm(form_id="itemGo")
    parser.feed(html)
    parser.close()
    fields = [(k, "" if k == "delOther" else v) for k, v in parser.fields]
    if expect_market:
        want = DEL_MARKET_CODE[expect_market]
        got = next((v for k, v in fields if k == "market"), "")
        if got and got != want:
            raise ValueError(f"market_mismatch({got}≠{want})")
    fields = [(k, v) for k, v in fields if k not in ("mode", "item")]
    return fields + [("mode", "delData"), ("item", ",".join(ids))]


# ---- 스피드고 --------------------------------------------------------------------
class Cleaner(Speedgo):
    def __init__(self, *a, delay=(0.8, 2.5), deadline: Deadline | None = None, **kw):
        super().__init__(*a, **kw)
        self.delay = delay
        self.deadline = deadline
        self.note = lambda n: None                # 삭제를 보내기 직전에 그 수를 적는다(Progress)

    def pause(self):
        """사람처럼 쉼. 남은 시간보다 길게는 자지 않는다(마지막 잠은 짧아질 뿐이다)."""
        lo, hi = self.delay
        if hi <= 0:
            return
        wait = random.uniform(lo, hi)
        if self.deadline is not None:
            left = self.deadline.remaining()
            if left <= 0:
                return
            wait = min(wait, left)
        time.sleep(wait)

    def send_list(self, status, market, order_search, page_limit, pagenum=None, item_nos=None) -> str:
        """item_nos = 이 상품번호만(speedgo_check.py). 빈 목록이면 거르기가 풀려 전체가 오므로 요청하지 않는다."""
        if item_nos is not None and not item_nos:
            raise ValueError("물을 상품번호가 없습니다")
        params = {"status": status, "types": market, "dateType": "7", "pageLimit": str(page_limit),
                  "orderSearch": order_search, "b2bStatus": "0", "fromOversea": "0",
                  "sender_date1": "", "sender_date2": "",
                  "sstore": "0", "cstore": "0", "estore": "0", "astore": "0", "gstore": "0", "tstore": "0"}
        if pagenum is not None:
            params["pagenum"] = str(pagenum)
        if item_nos:
            params["itemNos"] = ",".join(item_nos)
        r = self._get(self.speedgo + SEND_LIST_PATH, params=params)
        if r.status_code != 200:
            raise SpeedgoError(EXIT_NETWORK, f"HTTP {r.status_code}")
        r.encoding = "utf-8"
        if looks_logged_out(r.text):
            raise SpeedgoError(EXIT_AUTH, "전송리스트가 로그아웃 상태로 응답했습니다.")
        return r.text

    def count(self, market, order_search="") -> int:
        n = parse_total(self.send_list("SUCCESS", market, order_search, 10))
        if n is None:
            raise SpeedgoError(EXIT_NETWORK, "총 건수를 읽지 못함")
        return n

    def post_delete(self, fields):
        self.note(len(dict(fields)["item"].split(",")))
        r = self._post(self.speedgo + MARKET_ING_PATH, data=fields)
        if r.status_code != 200:
            raise SpeedgoError(EXIT_NETWORK, f"HTTP {r.status_code}")


def _only(sg: Cleaner, status: str, market: str, nos: list) -> tuple:
    """이 상품번호만 거른 전송 목록 → (html, 번호들). 거르기가 풀린 목록은 믿지 않는다."""
    html = sg.send_list(status, market, "", SWEEP_PAGE_LIMIT, item_nos=nos)
    ids = parse_item_nos(html)
    if parse_total(html) is None or set(ids) - set(nos):
        raise SpeedgoError(EXIT_PARTIAL, "이 상품만 거른 목록을 읽지 못함")
    return html, ids


OPTION_RE = re.compile(r"editCoupangItem\(\s*'?(\d+)'?\s*,\s*'([^']*)'")      # 쿠팡 «옵션정보수정» 링크 — 옵션 때문에 거절된 줄에만 붙는다


ROW_RE = re.compile(r"""<input(?=[^>]*\bname=["']item\[\]["'])[^>]*?\bvalue=["'](\d+)["']""", re.I)
GO_RE = re.compile(r"""\b(?:smartstoreGo\(\s*'([^']*)'\s*,|(?:coupangGoAction|elevenstGo|lotteonGo|iacGo|gmktGo)\()\s*'?([A-Z]{0,3}\d{5,})'?\s*\)""")
LOG_PATH, LOG_CODE = "/popup_market/popup_logList.php", {"smartstore": "ss", "coupang": "cp", "elevenst": "es", "lotteon": "lo", "iac": "iac", "gmkt": "gmkt"}
LOG_RE = re.compile(r"<p>\s*(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)[^<]*<span[^>]*>\s*실패\s*</span>\s*</p>\s*<div[^>]*>(.*?)</div>", re.S)
LOG_MOST = 5                                                                 # 한 번에 까닭을 찾아볼 상품 수


def market_ids(html: str) -> tuple:
    """전송 목록 → ({상품번호: 마켓상품번호}, {상품번호: 스마트스토어 주소 이름}). 칸의 글에는 도매매 번호가 숨어 붙어 있어(12-27) 글이 아니라 상품을 여는 단추의 값에서 읽는다."""
    ids, shops, cut = {}, {}, list(ROW_RE.finditer(html))
    for m, after in zip(cut, [*cut[1:], None]):
        go = GO_RE.search(html, m.end(), after.start() if after else len(html))
        if go:
            ids[m[1]] = go[2]
            if go[1]:
                shops[m[1]] = go[1].lower()
    return ids, shops


def sent_prices(html: str) -> dict:
    """전송 목록 → {상품번호: {price 마켓판매가(할인 뒤, 무료배송이면 배송비 포함), cost 도매매공급가, rate, op_rate, add, discount}}. 상품번호가 붙은 칸만 읽는다 — 옆의 예시 글이나 다른 줄의 값을 집지 않게. 못 읽은 상품은 뺀다."""
    out, num = {}, lambda t: float(t.replace(",", "")) if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", t.strip()) else None
    for m in re.finditer(r"""<div class="ac">\s*([\d,]+)\s*</div>\s*</td>\s*<td>\s*<div class="ac"\s+id="realPrice_(\d+)">\s*([\d,]+)\s*</div>""", html):
        box = {}
        for tag in re.findall(r"<input\b[^>]*\b(?:id|name)=[\"']change[A-Za-z]+_%s[\"'][^>]*>" % m[2], html):
            name, value = re.search(r"change([A-Za-z]+)_", tag), re.search(r"\bvalue=[\"']([^\"']*)", tag)
            box[name[1]] = num(value[1]) if value else None
        if all(box.get(k) is not None for k in ("Rate", "Dis", "Add")):
            out[m[2]] = {"price": int(num(m[3])), "cost": int(num(m[1])), "rate": box["Rate"], "op_rate": box.get("OpRate"), "add": int(box["Add"] - (box.get("Del") or 0)), "discount": box["Dis"]}
    return out


def why_failed(sg: Cleaner, market: str, no: str) -> str:
    """전송로그에서 마지막 실패의 까닭(읽기만) — 목록에 «전송실패»라고만 있을 때. 못 읽으면 ''."""
    try:
        r = sg._get(sg.speedgo + LOG_PATH, params={"itemNo": no, "market": LOG_CODE[market]})
        r.encoding = "utf-8"
        rows = LOG_RE.findall(r.text) if r.status_code == 200 else []
    except (SpeedgoError, OSError):
        return ""
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", max(rows)[1])).split())[:200] if rows else ""


def results(sg: Cleaner, market: str, nos: list) -> dict:
    """이 상품들이 그 마켓에 올라갔나(읽기만) → {live 올라간 번호, failed 실패 줄만 있는 번호, notes {번호: 거절 글}, options {번호: 쿠팡 옵션 링크 값}, ids {번호: 마켓상품번호}, shops {번호: 스마트스토어 주소 이름}, prices {번호: sent_prices 한 줄}}."""
    html, live = _only(sg, "SUCCESS", market, nos)
    ids, shops = market_ids(html)
    out = {"live": [n for n in nos if n in live], "failed": [], "notes": {}, "options": {}, "ids": ids, "shops": shops, "prices": {n: v for n, v in sent_prices(html).items() if n in live}}
    if len(out["live"]) == len(nos):
        return out
    html, bad = _only(sg, "ERROR", market, nos)
    said = {no: cells["전송상태"] for no, cells in table_rows(html, "전송상태")}
    out["failed"] = [n for n in nos if n in bad and n not in live]
    out["notes"] = {n: note for n in out["failed"] if (note := re.sub(r"쿠팡옵션정보수정\s*>?", "", said.get(n, "")).strip())}
    out["options"] = {n: unescape(link) for n, link in OPTION_RE.findall(html) if n in out["failed"]}
    for n in [n for n in out["failed"] if out["notes"].get(n, "전송실패") == "전송실패" and n not in out["options"]][:LOG_MOST]:
        out["notes"][n] = why_failed(sg, market, n) or out["notes"].get(n, "")
    return out


def unblock(sg: Cleaner, market: str, nos: list, apply: bool) -> dict:
    """이 상품들의 전송실패 줄만 치운다 → {cleared 치운(미리보기면 치울) 번호, live 이미 올라가 있는 번호}."""
    rows = lambda status: _only(sg, status, market, nos)
    live = [n for n in nos if n in rows("SUCCESS")[1]]
    html, ids = rows("ERROR")
    ids = [n for n in nos if n in ids and n not in live]
    if apply and ids:
        form = del_form(html, ids, market)
        if form is None:
            raise SpeedgoError(EXIT_PARTIAL, "itemGo 폼 없음")
        sg.pause()
        sg.post_delete(form)
        sg.pause()
        if set(ids) & set(rows("ERROR")[1]):
            raise SpeedgoError(EXIT_PARTIAL, "전송실패 줄이 그대로 남아 있음")
    return {"cleared": ids, "live": live}


# ---- 단계 ---------------------------------------------------------------------
def sweep(sg: Cleaner, status: str, order_search: str, market: str, apply: bool,
          deadline: Deadline | None = None) -> int:
    """_speedgoCleanupOne 한 마켓. 지운(미리보기면 지울) 수. 실패는 SpeedgoError, 시간 초과는 TimeUp."""
    html = sg.send_list(status, market, order_search, SWEEP_PAGE_LIMIT)
    before = parse_total(html)
    items = parse_item_nos(html)
    if not apply:
        return before if before is not None else len(items)
    posted, seen = 0, set()
    cur = before                                  # 직전 목록의 총 건수 — 삭제가 반영됐는지 이걸로 본다
    for _ in range(SWEEP_MAX_ITER):
        if not items:
            break
        if deadline is not None:
            deadline.check(f"{market} 판매중지/전송실패 삭제 중 시간 초과", MIN_STEP, posted)
        if seen.intersection(items):
            raise SpeedgoError(EXIT_PARTIAL, "삭제 뒤 같은 상품이 목록에 남아 있음")
        form = del_form(html, items)
        if form is None:
            raise SpeedgoError(EXIT_PARTIAL, "itemGo 폼 없음")
        sg.pause()
        if deadline is not None:
            deadline.check(f"{market} 판매중지/전송실패 삭제 중 시간 초과", MIN_STEP, posted)
        sg.post_delete(form)
        posted += len(items)
        seen.update(items)
        sg.pause()
        html = sg.send_list(status, market, order_search, SWEEP_PAGE_LIMIT)
        items = parse_item_nos(html)
        nxt = parse_total(html)
        if nxt is not None and cur is not None:
            if nxt >= cur:
                # 삭제 응답은 왔는데 목록이 그대로 — 더 돌려도 같다. 바로 failed 로 적고 다음 마켓으로.
                raise SpeedgoError(EXIT_PARTIAL, f"삭제가 반영되지 않음(전 {cur} · 후 {nxt} · 보냄 {posted})")
            cur = nxt
    else:
        raise SpeedgoError(EXIT_PARTIAL, f"최대 반복 {SWEEP_MAX_ITER}회 도달")
    if posted and (before is None or cur is None or before - cur < posted):
        raise SpeedgoError(EXIT_PARTIAL, f"재조회 확인 실패(전 {before} · 후 {cur} · 보냄 {posted})")
    return posted


def _fetch_pages(sg: Cleaner, market: str, pages: list) -> dict:
    """오래된 상품 목록의 여러 장을 동시에 받는다(읽기 전용 GET · 장마다 복사한 세션)."""
    def one(p0):
        c = _clone(sg)
        if sg.delay[1] > 0:
            time.sleep(random.uniform(0, COUNT_JITTER))
        return p0, c.send_list("SUCCESS", market, "2", OLD_PAGE_LIMIT, p0)

    with ThreadPoolExecutor(max_workers=min(PAGE_WORKERS, len(pages))) as pool:
        return dict(pool.map(one, pages))


def delete_old(sg: Cleaner, market: str, count: int, before: int | None = None,
               deadline: Deadline | None = None) -> int:
    """_speedgoDeleteOldOne — 마지막 페이지부터 거꾸로 count 개 모아 지운다. 지운 수.

    필요한 장(마지막 장은 덜 찰 수 있다)을 한꺼번에 받아 모으므로, 50건씩 열 장을 줄 세우지 않는다.
    """
    if count <= 0:
        return 0
    first = sg.send_list("SUCCESS", market, "2", OLD_PAGE_LIMIT, 0)
    pages = parse_pages(first, parse_item_nos(first))
    if pages <= 0:
        return 0
    total = parse_total(first)
    if total is None or not 0 <= total <= pages * OLD_PAGE_LIMIT:
        last_n = OLD_PAGE_LIMIT                  # 총 건수를 못 믿으면 마지막 장이 꽉 찼다고 본다
    else:
        last_n = max(0, min(OLD_PAGE_LIMIT, total - (pages - 1) * OLD_PAGE_LIMIT))
    need = min(pages, 1 + max(0, math.ceil(max(0, count - last_n) / OLD_PAGE_LIMIT)))
    idxs = list(range(pages - 1, pages - 1 - need, -1))       # 마지막 장 → 앞으로
    htmls = {0: first} if 0 in idxs else {}
    rest = [p0 for p0 in idxs if p0 != 0]
    if rest:
        if deadline is not None:
            deadline.check(f"{market} 오래된 상품 목록 중 시간 초과", MIN_STEP)
        htmls.update(_fetch_pages(sg, market, rest))
    collected: list = []
    for p0 in idxs:
        for no in reversed(parse_item_nos(htmls[p0])):        # 페이지 안은 새것→오래된 것
            collected.append(no)
            if len(collected) >= count:
                break
        if len(collected) >= count:
            break
    if len(collected) < count and need < pages:               # 셈이 어긋났으면 앞 장을 이어서(드묾)
        for p0 in range(pages - 1 - need, -1, -1):
            if len(collected) >= count:
                break
            if deadline is not None:
                deadline.check(f"{market} 오래된 상품 목록 중 시간 초과", MIN_STEP)
            sg.pause()
            html = sg.send_list("SUCCESS", market, "2", OLD_PAGE_LIMIT, p0)
            htmls[p0] = html
            for no in reversed(parse_item_nos(html)):
                collected.append(no)
                if len(collected) >= count:
                    break
    to_delete = collected[:count]
    if not to_delete:
        return 0
    try:
        forms = [del_form(htmls[idxs[-1]], to_delete[i:i + POST_CHUNK], market) for i in range(0, len(to_delete), POST_CHUNK)]
    except ValueError as exc:
        raise SpeedgoError(EXIT_PARTIAL, f"삭제 폼 이상 — 지우지 않음: {exc}") from None
    if any(f is None for f in forms):
        raise SpeedgoError(EXIT_PARTIAL, "itemGo 폼 없음")
    if before is None:
        before = sg.count(market)
    posted = 0
    for form in forms:
        sg.pause()
        if deadline is not None:
            deadline.check(f"{market} 오래된 상품 삭제 중 시간 초과", MIN_STEP, posted)
        sg.post_delete(form)
        posted += len(dict(form)["item"].split(","))
    after = sg.count(market)
    if before - after < len(to_delete):
        raise SpeedgoError(EXIT_PARTIAL, f"재조회 확인 실패(전 {before} · 후 {after} · 보냄 {len(to_delete)})")
    return len(to_delete)


def _old_job(sg: Cleaner, plan: dict, market: str, apply: bool, deadline: Deadline | None, already: int = 0) -> int:
    """오래된 상품 한 마켓 — 수는 지우기 직전에 세고(앞 단계가 이미 줄였을 수 있다), 지운 수를 돌려준다.
    already = 이 세트의 앞 조각이 이미 보낸 수 — 마켓당 최대는 세트 전체 합이다."""
    if deadline is not None:
        deadline.check(f"{market} 오래된 상품 — 시간 초과로 시작하지 못함", MIN_STEP)
    current = sg.count(market)
    no_order = sg.count(market, "2")
    n = min(old_to_delete(plan, market, current, no_order), plan["count" if plan["mode"] == "count" else "max"] - already)
    if not apply or n <= 0:
        return n
    return delete_old(sg, market, n, before=current, deadline=deadline)


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _clone(sg: Cleaner) -> Cleaner:
    """로그인된 쿠키·헤더를 복사한 새 Session 을 가진 사본 — requests.Session 은 스레드끼리 같이 쓰지 않는다."""
    c = copy.copy(sg)
    c.s = SafeSession(sg.s.hosts)
    c.s.headers.update(sg.s.headers)
    c.s.cookies.update(sg.s.cookies)
    return c


def _fan_out(sg: Cleaner, jobs: dict, workers: int | None = None) -> dict:
    """{마켓: f(clone)} 을 workers 만큼 동시에 돈다 — 마켓끼리는 목록도 삭제도 서로 독립이다.

    마켓 하나가 실패해도 나머지는 끝까지 돈다. 실패(SpeedgoError)·시간 초과(TimeUp)는 값으로 돌려주고,
    로그아웃(EXIT_AUTH)만 전체를 세운다 — 그건 마켓 문제가 아니라 세션 문제다.
    """
    def one(item):
        market, fn = item
        clone = _clone(sg)
        if sg.delay[1] > 0:
            time.sleep(random.uniform(0, COUNT_JITTER))
        try:
            return fn(clone)
        except (SpeedgoError, TimeUp) as exc:
            return exc

    pool_size = max(1, min(WORKERS if workers is None else int(workers), len(jobs)))
    with ThreadPoolExecutor(max_workers=pool_size) as pool:
        got = dict(zip(jobs, pool.map(one, jobs.items())))
    auth = next((v for v in got.values() if isinstance(v, SpeedgoError) and v.code == EXIT_AUTH), None)
    if auth:
        raise auth
    return got


def count_all(sg: Cleaner, failed: list, workers: int | None = None, deadline: Deadline | None = None) -> dict:
    """6마켓 등록 수를 병렬로 센다(로그인은 이미 끝난 세션을 복사해 쓰고 다시 하지 않는다)."""
    def one(m):
        if deadline is not None and deadline.exhausted(1.0):
            return TimeUp(f"{m} 등록 수 — 시간 초과로 세지 못함")
        if sg.delay[1] > 0:
            time.sleep(random.uniform(0, COUNT_JITTER))
        try:
            return _clone(sg).count(m)
        except SpeedgoError as exc:
            return exc

    pool_size = max(1, min(WORKERS if workers is None else int(workers), len(MARKETS)))
    with ThreadPoolExecutor(max_workers=pool_size) as pool:
        got = dict(zip(MARKETS, pool.map(one, MARKETS)))
    auth = next((v for v in got.values() if isinstance(v, SpeedgoError) and v.code == EXIT_AUTH), None)
    if auth:
        raise auth
    out = {}
    for m in MARKETS:
        v = got[m]
        if isinstance(v, TimeUp):
            failed.append({"market": m, "stage": "count", "reason": v.detail})
        elif isinstance(v, SpeedgoError):
            failed.append({"market": m, "stage": "count", "reason": v.message})
        else:
            out[m] = v
    return out


def run(sg: Cleaner, plan: dict, apply: bool, deadline: Deadline | None = None,
        workers: int | None = None, live=None, prog: Progress | None = None, only: str = "") -> dict:
    """live = live_signal.Live — 작업 화면 «삭제» 단계 아래 세부 한 줄(지우는 단계마다 · 마지막 등록 수 확인). only = 이 마켓의 오래된 상품만."""
    deadline = deadline if deadline is not None else Deadline()
    say = (lambda text, n, total: live.detail(text, n, total, stage="clean")) if live else (lambda *a: None)
    failed: list = []
    prog = prog or Progress()
    stopped: dict | None = None

    def collect(stage: str, got: dict) -> bool:
        """마켓별 결과를 result·failed 에 적는다. 시간 초과가 있었으면 True(→ 남은 단계는 하지 않는다)."""
        cut = False
        for m, v in got.items():
            if isinstance(v, TimeUp):
                cut = True
                if v.partial:                     # 이미 보낸 삭제는 수로 남긴다(확인은 못 했다고 failed 에 적는다)
                    prog.add("result", stage, m, v.partial)
                failed.append({"market": m, "stage": stage, "reason": v.detail})
            elif isinstance(v, SpeedgoError):
                prog.end(stage, m, v.message)     # 무반응·오류 마켓은 이 세트에서 다시 돌지 않는다
            else:
                prog.add("result", stage, m, v)
                prog.end(stage, m)
        return cut

    def jobs(stage: str, markets, fn) -> dict:
        def job(clone, m):
            clone.note = lambda n: prog.add("sent", stage, m, n)
            return fn(clone, m)
        return {m: (lambda c, m=m: job(c, m)) for m in prog.todo(stage, markets)}

    def stop_now(stage: str) -> dict:
        return {"stage": stage, "elapsed": round(deadline.elapsed()),
                "reason": f"시간 초과({deadline.budget:.0f}초 예산 · {deadline.elapsed():.0f}초 경과) — 이 단계부터 하지 못함"}

    on = [m for m in MARKETS if plan["markets"][m]["on"] and only in ("", m)]      # 끈 마켓은 판매중지·전송실패도 건드리지 않는다
    for step, (stage, status, order_search) in enumerate(() if only else (("stopsell", "STOPSELL", "2"), ("error", "ERROR", ""))):
        todo = jobs(stage, on, lambda c, m: sweep(c, status, order_search, m, apply, deadline))
        if not todo:
            continue
        say(("판매중지 상품 정리", "전송실패 상품 정리")[step], step + 1, 4)
        if deadline.exhausted(deadline.reserve()):
            stopped = stop_now(stage)
            break
        got = _fan_out(sg, todo, workers)
        if collect(stage, got):
            stopped = {"stage": stage, "elapsed": round(deadline.elapsed()),
                       "reason": f"시간 초과({deadline.budget:.0f}초 예산 · {deadline.elapsed():.0f}초 경과) — {stage} 에서 멈춤"}
            break
    old = jobs("old", on,
               lambda c, m: _old_job(c, plan, m, apply, deadline, prog.sent["old"].get(m, 0)))
    if old and stopped is None:
        say("오래된 상품 정리", 3, 4)
        if deadline.exhausted(deadline.reserve()):
            stopped = stop_now("old")
        else:
            got = _fan_out(sg, old, workers)
            if collect("old", got):
                stopped = {"stage": "old", "elapsed": round(deadline.elapsed()),
                           "reason": f"시간 초과({deadline.budget:.0f}초 예산 · {deadline.elapsed():.0f}초 경과) — old 에서 멈춤"}
    if prog.path:                                 # 조각: 아직 남은 것은 실패가 아니고, 등록 수는 다 끝났을 때 한 번만 센다
        failed = []
    say("마켓 등록 수 확인 중", 4, 4)
    registered = {} if stopped and prog.path else count_all(sg, failed, workers, deadline)
    out = {"dry_run": not apply, "registered": registered, "result": prog.total(), "failed": prog.failed() + failed, "at": _now()}
    if stopped:
        out["stopped"] = stopped
    return out


def _read(src: str) -> str:
    if src == "-":
        return sys.stdin.read()
    with open(src, encoding="utf-8-sig") as fh:
        return fh.read()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="스피드고 공간 확보(판매중지·전송실패·오래된 상품 삭제) — 기본 미리보기")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("count", help="마켓별 등록(SUCCESS) 수")
    r = sub.add_parser("run", help="stopsell → error → old")
    r.add_argument("--plan", required=True, help="plan JSON 파일, - 는 stdin")
    r.add_argument("--only", choices=MARKETS, default="", help="이 마켓의 오래된 상품만")
    r.add_argument("--apply", action="store_true", help="실제로 지운다(없으면 대상 수만)")
    u = sub.add_parser("unblock", help="다시 보낼 상품의 전송실패 줄만 치운다")
    u.add_argument("--item-no", required=True, help="상품번호(콤마 구분)")
    u.add_argument("--market", required=True, help="마켓 키(콤마 구분)")
    u.add_argument("--apply", action="store_true", help="실제로 치운다(없으면 대상만)")
    for p in sub.choices.values():
        p.add_argument("--delay", nargs=2, type=float, default=[0.8, 2.5], metavar=("MIN", "MAX"))
        p.add_argument("--time-budget", type=float, default=TIME_BUDGET, metavar="SEC",
                       help=f"이 초를 넘기 전에 멈추고 지금까지 결과로 JSON 을 낸다(0=제한 없음 · 기본 {TIME_BUDGET:.0f})")
        p.add_argument("--progress", metavar="FILE", help="조각으로 나눠 이어 도는 기록(nyangamo_set.py 가 이미지를 기다리는 동안 쓴다)")
        p.add_argument("--stop-file", action="append", default=[], metavar="FILE", help="이 파일이 생기면 다음 요청 전에 멈춘다")
        p.add_argument("--workers", type=int, default=WORKERS, metavar="N",
                       help=f"마켓끼리 동시에 도는 수(1=순차 · 기본 {WORKERS})")
        p.add_argument("--speedgo-base", default=DEFAULT_SPEEDGO)
        p.add_argument("--login-base", default=DEFAULT_LOGIN)
        p.add_argument("--js-login-url", default=DEFAULT_JS_LOGIN)
        p.add_argument("--session-cache", default=DEFAULT_SESSION_CACHE)
        p.add_argument("--no-session-cache", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_USAGE if e.code else EXIT_OK
    lo, hi = args.delay
    if lo < 0 or hi < lo:
        print("--delay MIN MAX 는 0 ≤ MIN ≤ MAX 입니다.", file=sys.stderr)
        return EXIT_USAGE
    if args.time_budget < 0:
        print("--time-budget 은 0(제한 없음) 이상입니다.", file=sys.stderr)
        return EXIT_USAGE
    if args.workers < 1:
        print("--workers 는 1 이상입니다.", file=sys.stderr)
        return EXIT_USAGE
    deadline = Deadline(args.time_budget, stop_files=args.stop_file)
    plan = None
    if args.cmd == "run":
        try:
            plan = normalize_plan(_read(args.plan))
        except OSError as exc:
            print(f"plan 을 읽지 못했습니다: {exc}", file=sys.stderr)
            return EXIT_USAGE
        if plan is None:
            print("plan 이 JSON 객체가 아닙니다.", file=sys.stderr)
            return EXIT_USAGE

    if args.cmd == "unblock":
        nos, markets = (list(dict.fromkeys(v.strip() for v in s.split(",") if v.strip())) for s in (args.item_no, args.market))
        if not nos or not markets or not all(n.isdigit() for n in nos) or set(markets) - set(MARKETS):
            print("--item-no 는 숫자, --market 은 %s 중에서 적습니다." % "·".join(MARKETS), file=sys.stderr)
            return EXIT_USAGE

    if (args.progress or getattr(args, "apply", False)) and not take_turn():
        print("다른 스피드고 작업(담기·저장·삭제)이 도는 중이라 시작하지 않았습니다.", file=sys.stderr)
        print(json.dumps({"ok": False, "code": EXIT_NETWORK, "error": "BUSY"}))
        return EXIT_NETWORK
    prog = Progress(args.progress)
    sg = Cleaner(speedgo_base=args.speedgo_base, login_base=args.login_base,
                 session_cache=None if args.no_session_cache else args.session_cache,
                 js_login_url=args.js_login_url, delay=(lo, hi), deadline=deadline)
    try:
        sg.ensure_login()
        if args.cmd == "count":
            failed: list = []
            out = {"registered": count_all(sg, failed, args.workers, deadline), "checked_at": _now(), "failed": failed}
        elif args.cmd == "unblock":
            out = {"dry_run": not args.apply, "markets": {}, "failed": []}
            for m in markets:
                try:
                    out["markets"][m] = unblock(sg, m, nos, args.apply)
                except (SpeedgoError, ValueError) as exc:
                    if getattr(exc, "code", None) == EXIT_AUTH:
                        raise
                    out["failed"].append({"market": m, "reason": str(exc)})
        else:
            live = None
            if args.apply:                       # 실제로 지울 때만 작업 화면 «삭제» 단계를 연다(미리보기는 조용히)
                live = Live()
                live.signal("clean")
            out = run(sg, plan, args.apply, deadline, args.workers, None if args.progress else live, prog, args.only)
        prog.close(out)
    except SpeedgoError as exc:
        print(exc.message, file=sys.stderr)
        print(json.dumps({"ok": False, "code": exc.code, "error": exc.message}, ensure_ascii=False))
        return exc.code
    print(json.dumps(out, ensure_ascii=False))
    return EXIT_PARTIAL if (out["failed"] or out.get("stopped")) else EXIT_OK


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
