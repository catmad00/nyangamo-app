#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""작업 화면 신호 — 스크립트가 일하는 동안 미니앱 `POST api/live` 로 바로 보낸다(AI 가 따로 보내지 않아 토큰이 들지 않는다).

보내는 것
- detail(text, n, total, stage=None): 큰 단계 아래 세부 한 줄(«네이버 태그 파싱 8/20»). 신호 줄·큰 단계는 그대로.
  같은 글·숫자는 다시 보내지 않고, 최소 간격(2초) 안이면 건너뛴다 — 마지막 건(n == total)은 꼭 보낸다.
- item(stage, item_no, **fields): 상품 하나의 신호(카드의 상품명·이미지·저장 표시). 건너뛰지 않는다.
- signal(stage): 큰 단계 신호(공간 확보 시작 {stage:"clean"}).
- 앱 요율(분당 60)을 넘지 않게 60초에 SEND_CAP 건까지만 보낸다. 세부 줄은 DETAIL_CAP 까지만 — 상품 신호(이미지 ✓·실패) 몫을 남긴다.
- 연달아 FAIL_OFF 번 실패하면 이 프로세스에서는 더 보내지 않는다(미니앱이 먹통이어도 본 작업이 늦어지지 않게).

어떻게 보내나
- 피클: `mini-app call <냥아모> POST api/live --data <JSON>` (명령이 없으면 조용히 건너뜀)
  🔴 --file 에 임시 파일을 주지 말 것 — mini-app 은 셸 밖에서 돌아 셸의 /tmp 를 못 본다(실측 file_not_found)
- 로컬: NYANGAMO_LIVE_URL=http://127.0.0.1:8100/ (+ NYANGAMO_LIVE_USER=<X-User>) 이면 그 주소로 바로
- 끄기: NYANGAMO_LIVE=0 — 시험은 sender 를 넘기거나 이 값으로 끈다. 실패해도 예외를 내지 않는다(본 작업을 막지 않음).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

import install_config
from install_config import app_id

sys.path.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
from nyangamo_sign import BY_FIELD, by_sign  # noqa: E402

MIN_GAP = 2.0
SEND_TIMEOUT = 5
SEND_CAP = 50                      # 60초에 이만큼(AI 신호 몫 10을 남긴다)
DETAIL_CAP = 30                    # 60초 안에 이만큼 보냈으면 세부 줄부터 버린다
FAIL_OFF = 2
BY_PATHS = ("api/precise", "api/pairs/", "api/schedule/booked", "api/curation/template", "api/curation/supply")       # 피클만 부르는 창구 — 여기에만 서명을 싣는다


def request(method: str, path: str, body: dict | None = None, timeout: float = SEND_TIMEOUT) -> tuple[int, str]:
    """미니앱 한 번 부르기 → (종료코드, 출력). 피클만 부르는 창구에는 서명을 싣는다. 열쇠가 바뀌어 거절되면(FORBIDDEN — 아무것도 하지 않은 답) 새로 받아 한 번만 다시 부른다."""
    if not path.startswith(BY_PATHS):
        return _request(method, path, body, timeout)
    key, fresh = _key(timeout)
    done = _request(method, *_mark(key, method, path, body), timeout)
    if key and not fresh and "FORBIDDEN" in done[1][:2000]:
        done = _request(method, *_mark(_key(timeout, new=True)[0], method, path, body), timeout)
    return done


def _mark(key: str, method: str, path: str, body: dict | None):
    if not key:
        return path, body                              # 열쇠를 주지 않는 옛 앱 — 예전처럼 부른다
    mark = by_sign(key, method, path, int(time.time()))
    if method.upper() == "GET":
        return f"{path}{'&' if '?' in path else '?'}{BY_FIELD}={mark}", body
    return path, {**(body or {}), BY_FIELD: mark}


def _key(timeout: float, new: bool = False) -> tuple[str, bool]:
    """(서명 열쇠 | '', 방금 받았나) — 설치 폴더에 두고 쓴다. 값은 찍지 않는다."""
    path = install_config.state_path("app_key.json")
    have = "" if new else str(install_config.read_json(path).get("key") or "")
    if have:
        return have, False
    out = _request("POST", "api/agent-key", {}, timeout)[1]
    try:
        data = json.loads(out)
        if isinstance(data.get("data"), dict):         # mini-app call 의 봉투
            data = data["data"].get("body")
            data = json.loads(data) if isinstance(data, str) else data
        key = data["key"]
    except (ValueError, KeyError, TypeError, AttributeError):
        return "", True
    if not (isinstance(key, str) and len(key) == 64):
        return "", True
    install_config.write_json(path, {"key": key})
    os.chmod(path, 0o600)
    return key, True


def _request(method: str, path: str, body: dict | None, timeout: float) -> tuple[int, str]:
    """로컬 주소면 HTTP 오류 응답도 본문을 돌려준다."""
    url = (os.environ.get("NYANGAMO_LIVE_URL") or "").strip()
    data = None if body is None else json.dumps(body, ensure_ascii=False)
    if url:
        req = urllib.request.Request(url.rstrip("/") + "/" + path, data=data and data.encode("utf-8"), method=method,
                                     headers={"Content-Type": "application/json",
                                              "X-User": os.environ.get("NYANGAMO_LIVE_USER", "")})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res:
                return 0, res.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            return 1, exc.read().decode("utf-8", "replace")
    cmd = ["mini-app", "call", app_id(), method, path] + (["--data", data] if data else [])
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    return proc.returncode, proc.stdout


def reachable() -> bool:
    """이 컴퓨터에서 미니앱을 부를 길이 있나(로컬 주소나 mini-app 명령)."""
    return bool((os.environ.get("NYANGAMO_LIVE_URL") or "").strip() or shutil.which("mini-app"))


def _send_default(body: dict) -> None:
    if not reachable():
        return
    if request("POST", "api/live", body)[0]:
        raise OSError("api/live 실패")


class Live:
    def __init__(self, sender=None, clock=time.monotonic):
        self.on = os.environ.get("NYANGAMO_LIVE", "1") != "0"
        self.sender = sender or _send_default
        self.clock = clock
        self.last_detail = None
        self.last_at = -1e9
        self.sent = []                 # 최근 60초 안에 보낸 시각
        self.fails = 0                 # 연달아 실패한 수

    def _go(self, body: dict, cap: int = SEND_CAP) -> bool:
        if not self.on:
            return False
        t = self.clock()
        self.sent = [x for x in self.sent if t - x < 60]
        if len(self.sent) >= cap:
            return False
        self.sent.append(t)
        try:
            self.sender(body)
        except Exception:          # 화면 신호는 보기용 — 본 작업을 멈추지 않는다
            self.fails += 1
            self.on = self.fails < FAIL_OFF
            return False
        self.fails = 0
        return True

    def detail(self, text: str, n: int | None = None, total: int | None = None, stage: str | None = None) -> bool:
        key = (text, n, total, stage)
        if key == self.last_detail:
            return False
        last = n is not None and n == total
        if not last and self.clock() - self.last_at < MIN_GAP:
            return False
        body = {"detail": text}
        if n is not None and total is not None:
            body.update(n=int(n), total=int(total))
        if stage:
            body["stage"] = stage
        if self._go(body, DETAIL_CAP):
            self.last_detail, self.last_at = key, self.clock()
            return True
        return False

    def signal(self, stage: str, **fields) -> bool:
        """큰 단계 신호 한 건(예: 공간 확보 시작 {stage:"clean"}). 빈 칸은 싣지 않는다."""
        body = {"stage": stage}
        body.update({k: v for k, v in fields.items() if v not in (None, "")})
        return self._go(body)

    def item(self, stage: str, item_no, **fields) -> bool:
        return self.signal(stage, item_no=str(item_no), **fields)


def add_args(parser) -> None:
    """--live-n/--live-total — 한 건씩 부르는 스크립트에 «몇 번째인지»를 넘겨 세부 줄에 숫자를 붙인다."""
    parser.add_argument("--live-n", type=int, help="작업 화면 세부 줄의 지금 번호(선택)")
    parser.add_argument("--live-total", type=int, help="작업 화면 세부 줄의 전체 수(선택)")
