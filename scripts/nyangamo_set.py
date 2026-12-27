#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""세트 묶음 명령 — 세트 시작(블록·결제·작업 폴더·사은품)과 진행 보고를 명령이 스스로 한다.

AI 가 작업 화면 신호를 기억하지 않아도 되게, 일을 하는 명령이 끝날 때 작업 폴더를 훑어(sync) 새로 생긴 결과만 보낸다.
Flow 를 기다리는 동안 flow-watch 를 앞에서 되풀이한다(280초씩) — 피클 셸은 명령이 끝나면 뒤 프로세스를 정리한다(nohup·setsid 모두 · 실측 확정 — 다시 시험하지 않는다).

    start [--run ID] [--dir 폴더] [--biz ID] [--scheduled] [--skip-clean] [--new]
                    건너뛸지 확인 → 블록 받기 → 세트권 결제 → 작업 폴더 → 사은품 후보 → «다음에 할 일» 출력.
                    끊기거나 «다시 실행»이 나오면 같은 명령을 그대로 — 같은 번호로 이어지고 결제는 한 번뿐이다.
    sync            작업 폴더에서 지난번 이후 새로 생긴 결과만 작업 화면에 보낸다(이 폴더 스크립트들은 스스로 부른다)
    name-prompt     상품명 프롬프트 파일 경로 — 화면에서 고른 것을 받아 작업 폴더에 둔다(안 골랐거나 못 받으면 기본 v1.3 경로)
    names --file F  상품명 일부(몇 개든 — 보통 10개씩)를 content.json 에 합치고 카드에 새 이름을 올린다(- 는 stdin)
    banner --item-no N --title 1줄 [--title 2줄] --color 강조색 [--desc 사은품 설명]… [--point 이유 ×3]
    banner --file F 상단 배너(banners/<번호>.jpg). 사은품 이름·사진은 고른 기록(pick_<번호>.json 등)에서 스스로 — 손으로 넘기지 않는다.
                    사은품 없음이면 --point 3개. 파일은 [{no, title:[…], color, desc?, points?, gift_label?}](- 는 stdin)
                    사은품 이름 = why 끝 칸(또는 gift_label) «수식어+지칭어» 1~3단어·16자 — 단어가 모두 원 상품명에 있어야 한다
    detail-check [--file F]   공급사 상세 맨 위의 홍보 그림 고르기 — 상세를 저장하기 전에. 볼 그림을 번호 붙인 시트로 내고, 판정 파일
                    {"1":"keep","2":"remove|사유","3":"notice"} 을 넣으면 다음 시트나 «끝»을 낸다. 빼는 것은 저장 명령이 스스로 한다
    gift-check [--file F]   «확실한 짝»으로 고른 사은품만 본품과 나란히 사진으로 한 번 확인 — 시트를 내고, {"1":"ok","2":"no","3":"?"} 를 넣으면 끝.
                    틀리면(no) 그 상품의 gift_alt 로 바꾸고, 애매하면(?) 그대로 두되 사용자가 확인하게 한다. gift/pick·배너보다 먼저
    flow-start --item-no N              Flow 생성을 건 시각을 남긴다(한 상품만 다시 걸 때 · 한 번에 올린 세트는 flow-watch 가 적는다)
    flow-watch --dir 폴더 [--max 280]   Flow 도구가 그림을 내려받는 폴더를 보며 도착할 때마다 · 안 바뀌어도 30초마다(다 온 뒤에도) 작업 화면에 알리고
                    상품마다 도착 시각을 적는다. 올 그림이 남은 동안 공간 확보(켜고 확인한 때만)도 한 조각씩 한다. 세트 끝·STOP·--max 초면 끝남(앞에서 · 단계 사이마다 다시)
    image-done --item-no N --file F [--from crop]   받은 Flow 그림(또는 상세 컷 크롭)을 폴더에 넣고 보고한다
    goods [--file F]    본품이 있는 자리 적기 — 그림이 다 온 뒤, 이미지를 저장하기 전에 한 번. 눈금 시트를 내고, {"1":[왼쪽,위,오른쪽,아래], …}(0~100)를
                    넣으면 끝. 사은품이 있으면 본품을 반대쪽으로 조금 옮겨 덜 가리고, 없으면 살짝 확대한다(안 적으면 그대로 쓴다)
    photos --dir 폴더   그리기에 넣을 사진 만들기 — 폴더의 원본(<번호>.jpg·<번호>__<영어 명칭>.jpg)마다 둘레에 여백을 둔 사본을 작업 폴더에 같은 이름으로
                    둔다(못 만들면 원본 그대로). Flow 에 올리는 것도, 자체 AI 에 넣는 것도 이 사본이다. 원본은 바뀌지 않는다
    flow-fail --item-no N | --all --reason quota|policy|timeout|login|error|no_tool --note "Flow 가 띄운 문구"
                    Flow 가 막힌 기록 — 이것이 있어야 자체 AI 가 돈다. --all 은 계정이 막힌 때(quota·login)·도구 주소를 못 받은 때(no_tool)만
    image-prompt --item-no N --type "<영어 일반 명칭>" [--size "<크기>"]
                    자체 AI 대표이미지 프롬프트 파일을 만든다(냥AI 마켓 원문 + 앞 한 줄) → 경로 출력. 내용 그대로 이미지 명령에
    image --item-no N [--out 파일] -- <자체 AI 이미지 명령 그대로>
                    명령을 그대로 돌리고 끝나면 그 1건을 보고한다. 종료코드도 그대로. 여러 개를 동시에 돌려도 된다.
                    Flow 를 켠 세트에서 그 상품의 flow-fail 기록이 없으면 돌리지 않는다(종료코드 16)
    status [--full] 어디까지 됐나 — 상품별 남은 것과 단계별 걸린 시간은 --full(끝난 세트는 늘 전체)
    watch [--max 240]   선택: 앞에서 기다리며 sync 를 되풀이한다(300초 안에 끝남)

종료코드: 0 정상 · 2 사용법 · 3 연결 실패(같은 명령 다시) · 10 건너뜀(목표·휴식·이미 도는 중) · 11 받을 블록 없음
          · 12 세트권 모자람 · 14 기다렸다 같은 명령 다시 · 15 중단·블록 잃음 · 16 Flow 부터 · image 는 감싼 명령의 종료코드
"""
from __future__ import annotations

import argparse
import contextlib
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_signal  # noqa: E402
import install_config  # noqa: E402
from install_config import INSTALL_DIR, install_lock, is_release, os_lock as _os_lock, os_unlock as _os_unlock  # noqa: E402

# 작업 폴더의 파일 이름 규칙은 여기 한 곳
LAYOUT = {
    "content": "content.json",          # 상품명(한 번에 또는 names 로 나눠서)
    "batch": "batch.json",              # speedgo_batch_apply.py 입력 — 이름을 여기서도 읽는다
    "pools": "pools.jsonl",             # 네이버 파싱, 상품당 한 줄 {"no": …}
    "image": "final/{no}.png",          # 사은품 없는 원본 — 고치지 않는다
    "thumb": "final_gift/{no}.jpg",     # 원본에 사은품을 얹은 것(올리는 그림) — 언제든 원본에서 다시 만든다
    "banner": "banners/{no}.jpg",
    "gifts": "gifts.json",              # 사은품 후보 응답
    "pick": "pick_{no}.json",
    "state": ".set.json",
    "lock": ".set.lock",
    "stop": "STOP",
    "detail_meta": "detail_meta.json",  # 공급사 상세 맨 위 홍보 판정(detail_top.py — 그 칸만 쓴다)
    "detail": "detail/{no}.html",       # 공급사 원본 상세 사본
    "detail_sheet": "detail/sheet_{no}.jpg",
    "photos": "photos/{no}",            # 그리기에 넣을 여백 둔 사본(photos 명령)
    "goods_sheet": "goods_{no}.jpg",    # 본품 자리를 적을 시트(goods_box.py)
    "pair_sheet": "pairs_{no}.jpg",     # 확실한 짝 사진 확인 시트(pair_check.py)
    "clean": "clean.json",              # 공간 확보 조각들의 기록(speedgo_cleanup.py --progress)
    "clean_plan": "clean_plan.json",
    "clean_stop": "CLEAN_STOP",         # 저장이 시작됐다 — 이 세트에서는 더 지우지 않는다
    "count": "count.json",
    "prompt": "prompts/{no}.txt",       # 자체 AI 대표이미지 프롬프트(image-prompt 가 만든다)
    "namer": "prompts/namer.txt",       # 화면에서 고른 상품명 프롬프트 본문(name-prompt 가 받는다)
}
ROOT = os.environ.get("NYANGAMO_WORK") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "work")
KST = timezone(timedelta(hours=9))
LOOK_MAX, RECHECKS = 20, 5               # 세트 받기 전 스피드고 확인 한 번의 최대 초 · «확인 필요»로 다시 물어보는 최대 횟수
START_BUDGET = 40                       # start 가 새 요청을 시작하는 마지막 초(셸 기본 60초)
NEXT_GUIDE = os.path.join(INSTALL_DIR, "guides", "set-next.md")
NAMER_DEFAULT = os.path.join(INSTALL_DIR, "guides", "prompts", "nyangamo_namer_v1.3.txt")     # 고른 것이 없거나 못 받을 때
NEXT_PARTS = ("flow", "no_tool", "own", "early", "end", "note", "gift_done", "gift_wait", "gift_none")
FETCH_LIMIT = 15 * 60                   # 블록 목록을 기다리는 전체 시간(지침 §7.3)
CHECK_GAP, LEASE_GAP = 60, 8 * 60       # 중단·끝 확인 · 블록 점유(2시간) 연장 간격
LOCK_WAIT = 30
GIFT_TRIES = 4
GIFT_PICK_SEC = 25                      # 한 명령이 정한 짝을 적는 데 쓰는 최대 초
WATCH_MAX, WATCH_GAP, WATCH_TAIL = 280, 8, 30
FLOW_FILE = re.compile(r"^(\d{5,10})(?:\D[^.]*)?\.(png|jpe?g|webp)$", re.I)     # Flow 도구가 내려받은 그림 «<상품번호>.png»(같은 이름이면 «… (1).png»)
FLOW_COPY = re.compile(r"(?:-\d+| ?\(\d+\))\.\w+$")      # 같은 그림을 두 번 받아 붙은 꼬리 «-2»·«(1)» — 꼬리 없는 원본을 먼저 쓴다(실측)
FLOW_BEAT, FLOW_GAP, FLOW_WATCH_MAX, FLOW_STALE = 30, 5, 2 * 3600, 90   # 신호 간격 · 폴더 보는 간격 · 뒤에서 도는 상한 · 감시가 죽었다고 볼 때
# Flow 도구(v0.25)는 1장씩 만들고(장당 평균 105초) 다 끝난 뒤에 몰아 내려받는다 — 자동 받기가 일부(1~8번)에서 멈춘 적이 있다(피클 실측)
FLOW_PER, FLOW_STUCK = 105, 120
# shortcut: 피클 자체 AI 쿨타임 실제 값을 모른다(피클에 묻는 중) — 보수적 기본값, 값을 받으면 고친다
OWN_GAP = float(os.environ.get("NYANGAMO_OWN_GAP", 15))   # 자체 AI 장 사이 간격(초)
OWN_COOL_WAIT, OWN_COOL_TRIES = 60, 2                     # 쿨타임 문구로 실패하면 기다렸다 다시(횟수) — 셸 300초 안
OWN_COOL_RE = re.compile(r"cool\s*-?down|쿨\s*타임|rate.?limit|too many requests|\b429\b|잠시 후", re.I)
EXIT_OK, EXIT_USAGE, EXIT_NETWORK = 0, 2, 3
EXIT_SKIP, EXIT_NO_BLOCK, EXIT_NO_SETS, EXIT_AGAIN, EXIT_STOP, EXIT_FLOW = 10, 11, 12, 14, 15, 16
CLEAN_MAX, CLEAN_MIN, CLEAN_IMAGE = 200, 20, 40     # 삭제 한 조각의 초 — 셸 300초 안 · 이보다 짧으면 안 함 · 자체 AI 이미지 한 장 동안
TURN_WAIT = 100                         # 저장이 삭제 조각을 기다리는 최대 초(조각은 멈춤 파일을 보고 요청 하나 안에 끝난다)
KINDS = (("image", "이미지 생성"), ("name", "상품명"), ("banner", "배너"), ("pick", "사은품 고르기"), ("parse", "네이버 태그 파싱"))
FLOW_FAIL = {"quota": "한도 소진", "policy": "정책 차단", "timeout": "시간 초과", "login": "로그인 풀림", "error": "생성 오류", "no_tool": "도구 주소 없음"}
FLOW_FAIL_ALL = ("quota", "login", "no_tool")      # 계정 전체가 막힌 것 · no_tool = 관리자 «냥AI 자동화판» 주소를 못 받음
ENGINES = (("flow", "Flow"), ("own", "자체 AI"), ("crop", "크롭"), ("unknown", "기록 없음"))
STEPS = (("paid", "결제"), ("gift", "사은품 후보"), ("parse", "네이버 파싱"), ("name", "상품명"), ("banner", "배너"),
         ("save", "저장"), ("settle", "정산"))
NET = {"ok": False, "code": "NETWORK_ERROR", "error": "미니앱에 연결하지 못했습니다."}
ME = "python3 scripts/nyangamo_set.py"


class Halt(Exception):
    """여기서 멈춘다 — code 는 종료코드."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def app_call(method: str, path: str, body: dict | None = None) -> dict:
    """미니앱 호출 → 응답 본문. 연결 실패·해석 실패는 NETWORK_ERROR 로 돌려준다(예외를 내지 않는다)."""
    from speedgo_mybox_delete import SpeedgoError, unwrap_mini_app
    try:
        out = live_signal.request(method, path, body, 15)[1]
        data = unwrap_mini_app(out)
        if isinstance(data, dict) and "ok" in data:
            return data
        outer = json.loads(out)                          # 앱까지 닿지 못했다 — mini-app 이 말한 까닭을 그대로 보인다
        return dict(NET, error=f"{outer.get('code')}: {outer.get('message')}"[:200]) if outer.get("ok") is False else dict(NET)
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError, SpeedgoError):
        return dict(NET)


# ---- 파일 ------------------------------------------------------------------
def _patient(do):
    """Windows 는 다른 명령이 파일을 읽고 바꾸는 순간 잠깐 거절한다(PermissionError) — 2초까지 다시 한다."""
    until = time.monotonic() + 2
    while True:
        try:
            return do()
        except PermissionError:
            if time.monotonic() >= until:
                raise
            time.sleep(0.02)


def read_json(path: str):
    """없거나 깨졌거나 쓰는 중이면 None — 다음 sync 때 다시 읽는다."""
    try:
        return json.loads(_patient(lambda: _read(path)))
    except (OSError, ValueError):
        return None


def given(src: str):
    """명령에 준 JSON — 글 그대로거나, «-» 면 표준입력(<<'END'), 아니면 파일 경로. 화면에서 받은 답은 따옴표로 한 번 더 싸여 오기도 한다. 못 읽으면 None."""
    text = (sys.stdin.read() if src == "-" else str(src or "")).strip()
    if text[:1] not in ("{", "[", '"'):
        return read_json(text)
    try:
        got = json.loads(text)
        return json.loads(got) if isinstance(got, str) else got
    except ValueError:
        return None


def write_json(path: str, data) -> None:
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    _patient(lambda: os.replace(tmp, path))


def _read(path: str) -> str:
    with open(path, encoding="utf-8-sig") as fh:
        return fh.read().strip()


def whole_image(path: str) -> bool:
    """끝까지 다 쓰인 그림인가 — 확장자가 아니라 내용으로 본다(쓰는 중·깨진 파일은 세지 않는다)."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - 4096))
            tail = fh.read()
    except OSError:
        return False
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return b"IEND" in tail
    if head.startswith(b"\xff\xd8"):
        return b"\xff\xd9" in tail
    return head[:4] == b"RIFF" and head[8:12] == b"WEBP" and size >= int.from_bytes(head[4:8], "little") + 8


def entry_no(entry) -> str:
    return str(entry.get("item_no") or entry.get("no") or "").strip() if isinstance(entry, dict) else ""


def entries_of(data) -> dict:
    """상품별 묶음 → {번호: 값}. [{no|item_no, …}] · {번호: {…}} · {"items": 앞의 둘} 을 읽는다."""
    if isinstance(data, dict) and isinstance(data.get("items"), (list, dict)):
        data = data["items"]
    if isinstance(data, dict):
        return {entry_no(data): data} if entry_no(data) else {str(k): v for k, v in data.items() if str(k).isdigit()}
    return {entry_no(e): e for e in data if entry_no(e)} if isinstance(data, list) else {}


def entry_title(entry) -> str:
    if isinstance(entry, str):
        return entry.strip()
    if not isinstance(entry, dict):
        return ""
    name = entry.get("name")
    for value in (name.get("final_product_name") if isinstance(name, dict) else name,
                  entry.get("final_product_name"), entry.get("after_title")):
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


class Work:
    """작업 폴더 하나 = 세트 하나."""

    def __init__(self, folder: str, app=app_call, clock=time.time):
        self.dir, self.app, self.clock = os.path.abspath(folder), app, clock

    def path(self, kind: str, no: str = "") -> str:
        return os.path.join(self.dir, LAYOUT[kind].format(no=no))

    def load(self) -> dict:
        return read_json(self.path("state")) or {}

    def save(self, state: dict) -> None:
        write_json(self.path("state"), state)

    @contextlib.contextmanager
    def lock(self, wait: float = LOCK_WAIT):
        """동시에 부른 명령끼리 상태 파일을 지킨다. 운영체제 잠금이라 잡은 프로세스가 죽으면 저절로 풀린다 → 잡았는지."""
        fh = open(self.path("lock"), "a+b")
        until, got = time.monotonic() + wait, False
        try:
            while not got:
                try:
                    _os_lock(fh)
                    got = True
                except OSError:
                    if time.monotonic() >= until:
                        break
                    time.sleep(0.05)
            yield got
        finally:
            if got:
                _os_unlock(fh)
            fh.close()

    @contextlib.contextmanager
    def locked(self):
        with self.lock() as got:
            if not got:
                raise Halt(EXIT_AGAIN, "다른 명령이 작업 폴더를 쓰고 있습니다 — 잠시 뒤 같은 명령을 다시 실행하세요.")
            yield

    def update(self, change=None, **values) -> dict:
        """잠근 채로 상태를 읽어 고쳐 쓴다."""
        with self.locked():
            state = self.load()
            state.update(values)
            if change:
                change(state)
            self.save(state)
            return state

    def stopped(self) -> str:
        return _read(self.path("stop")) if os.path.exists(self.path("stop")) else ""

    def stop(self, why: str) -> None:
        if not self.stopped():
            with open(self.path("stop"), "w", encoding="utf-8") as fh:
                fh.write(why + " — 지금 상품까지만 저장하고 새 상품을 시작하지 않습니다(지침 §7.3).\n")


USER_STOP = "사용자가 [중단]을 눌렀습니다"


def current(app=app_call, clock=time.time) -> Work | None:
    """마지막으로 시작한 세트의 작업 폴더."""
    ref = read_json(os.path.join(ROOT, "current.json"))
    return Work(ref["dir"], app, clock) if isinstance(ref, dict) and os.path.isdir(str(ref.get("dir") or "")) else None


# ---- 진행 보고 ---------------------------------------------------------------
def scan(work: Work, nos: list[str], arrived: dict | None = None) -> dict:
    """작업 폴더에 지금 있는 결과 — {kind: {번호: 값}} (이 세트 상품만). 이미지 = 폴더에 넣은 그림 ∪ Flow 가 내려받은 그림(한 번만)."""
    arrived = work.load().get("arrived") or {} if arrived is None else arrived
    entries, pools = {}, set()
    for kind in ("batch", "content"):                # content.json 이 이긴다(names 가 고치는 파일)
        entries.update({no: e for no, e in entries_of(read_json(work.path(kind))).items() if entry_title(e)})
    try:
        with open(work.path("pools"), encoding="utf-8-sig") as fh:
            for line in fh:
                try:
                    pools.add(entry_no(json.loads(line)))
                except ValueError:                   # 쓰는 중인 마지막 줄
                    continue
    except (OSError, UnicodeDecodeError):
        pass
    return {"entries": entries,
            "name": {no: entry_title(entries[no]) for no in nos if no in entries},
            "parse": {no: True for no in nos if no in pools},
            "image": {no: True for no in nos if no in arrived or whole_image(work.path("image", no))},
            "banner": {no: True for no in nos if whole_image(work.path("banner", no))},
            "pick": {no: True for no in nos if read_json(work.path("pick", no)) is not None}}


def flow_failed(state: dict, no: str) -> dict | None:
    fail = state.get("flow_fail") or {}
    return fail.get(no) or fail.get("*")


def engine_count(state: dict, images) -> dict | None:
    """대표이미지를 무엇으로 만들었나 {flow, own, crop, unknown, why} — 기록이 없는 그림은 unknown 으로 드러난다."""
    if not images:
        return None
    by = {no: state.get("engine", {}).get(no, "unknown") for no in images}
    out = {k: list(by.values()).count(k) for k, _ in ENGINES}
    why = [FLOW_FAIL.get((flow_failed(state, no) or {}).get("reason"), "이유 없음") for no, k in by.items() if k == "own"]
    return dict(out, why=" · ".join(dict.fromkeys(why)) if state.get("use_flow") else "")


def engine_text(engine: dict) -> str:
    return " · ".join(f"{label} {engine[k]}장" + (f"({engine['why']})" if k == "own" and engine["why"] else "")
                      for k, label in ENGINES if engine[k] or k in ("flow", "own"))


def flow_line(work: Work) -> str:
    """명령마다 끝에 붙는 한 줄 — Flow 가 얼마나 왔고 image-done 이 몇 장인지 · 감시가 안 돌면 다시 띄우라고."""
    state = work.load()
    if not state.get("use_flow") or not state.get("paid") or state.get("closed"):
        return ""
    nos, arrived = state["nos"], state.get("arrived") or {}
    got = sum(1 for no in nos if no in arrived)
    line = f"Flow 받음 {got}/{len(nos)} · image-done {sum(1 for no in nos if whole_image(work.path('image', no)))}/{len(nos)}"
    if flow_waiting(state):                              # Flow 실패(--all 포함) 상품은 기다리지 않는다
        if not state.get("flow_dir"):
            line += f" · 올렸으면 `{ME} flow-watch --dir <Flow 내려받기 폴더>` 를 띄운다"
        elif work.clock() - state.get("watch_at", 0) > FLOW_STALE:
            line += f" · 감시 꺼짐 — `{ME} flow-watch --dir {state['flow_dir']}`"
    return line


def flow_waiting(state: dict) -> list[str]:
    """아직 Flow 그림이 오지 않았고 Flow 실패도 아닌 상품."""
    arrived = state.get("arrived") or {}
    return [no for no in state.get("nos") or [] if no not in arrived and not flow_failed(state, no)]


def flow_files(state: dict) -> dict:
    """내려받기 폴더에 새로 온 이 세트 그림 {번호: (경로, 파일 시각)} — 다 쓰인 것만 · 결제 전에 있던 옛 파일은 뺀다."""
    folder, nos, arrived = state.get("flow_dir") or "", set(state.get("nos") or []), state.get("arrived") or {}
    since = (state.get("times", {}).get("paid") or [0])[0] - 60
    try:
        names = sorted(os.listdir(folder), key=lambda n: (bool(FLOW_COPY.search(n)), n)) if folder else []
    except OSError:
        return {}
    out = {}
    for name in names:
        m, path = FLOW_FILE.match(name), os.path.join(folder, name)
        no = m.group(1) if m else ""
        if no in nos and no not in arrived and no not in out and whole_image(path) and os.path.getmtime(path) >= since:
            out[no] = (path, os.path.getmtime(path))
    return out


def take_arrivals(state: dict) -> int:
    """새로 온 Flow 그림을 상품마다 적는다 — 도착 시각(파일 시각) = 그 상품 이미지의 끝 · 엔진 Flow. 새로 온 수."""
    files = flow_files(state)
    for no, (path, at) in files.items():
        state.setdefault("arrived", {})[no] = at
        state.setdefault("flow_file", {})[no] = path                 # 워터마크 제거·image-done 에 쓸 파일
        state.setdefault("engine", {}).setdefault(no, "flow")
        shots = state.setdefault("shots", {})
        shots[no] = [(shots.get(no) or [None])[0] or state.get("flow_at"), at]
    return len(files)


def note_time(state: dict, kind: str, at: float) -> None:
    """단계의 처음·마지막 시각 — 명령이 실제로 본 때만."""
    state.setdefault("times", {}).setdefault(kind, [at, at])[1] = at


def shot_time(state: dict, no: str, at: float, end: bool) -> None:
    """상품 이미지 한 장의 시작·끝(다시 만들면 새로 잰다)."""
    shots = state.setdefault("shots", {})
    if not end:
        shots[no] = [at, None]
    else:
        shots[no] = [shots[no][0] if no in shots and not shots[no][1] else None, at]


def sync(work: Work, note: str = "", wait: float = LOCK_WAIT, n: int | None = None, total: int | None = None) -> None:
    """새로 생긴 결과만 한 요청으로 보낸다(다른 sync 가 오래 잡고 있으면 넘어간다 — 다음 sync 가 보낸다). note 에 n/total 을 붙일 수 있다."""
    gift_step(work)
    with work.lock(wait) as got:
        state, now = work.load(), work.clock()
        if not got or not state.get("paid") or state.get("closed"):
            return
        take_arrivals(state)
        found, sent, seen = scan(work, state["nos"], state.get("arrived") or {}), state.setdefault("sent", {}), state.setdefault("seen", {})
        new = {}
        for k, _ in KINDS:
            have = sent.setdefault(k, {})
            new[k] = [no for no, v in found[k].items() if have.get(no) != v]
            fresh = [no for no in new[k] if no not in seen.setdefault(k, [])]
            if fresh:                                # 못 보내 다시 보내는 것은 새로 본 것이 아니다
                seen[k] += fresh
                note_time(state, k, now)
        engine = engine_count(state, {**sent["image"], **found["image"]})
        body = {}
        if new["name"]:
            body["items"] = []
            for no in new["name"]:
                entry = found["entries"][no] if isinstance(found["entries"][no], dict) else {}
                row = {"stage": "image", "item_no": no, "after_title": found["name"][no],
                       "before_title": entry.get("before_title"), "thumb": entry.get("before_image")}
                body["items"].append({k: v for k, v in row.items() if v})
        if note:
            body.update({"detail": note}, **({"n": n, "total": total} if n is not None else {}))
        else:
            kind, label = next(((k, label) for k, label in KINDS if new[k]), ("", ""))
            if kind == "image":
                body["detail"] = f"이미지 {len({**sent[kind], **found[kind]})}/{len(state['nos'])} · {engine_text(engine)}"
            elif kind:
                body.update(detail=label, n=len({**sent[kind], **found[kind]}), total=len(state["nos"]))
        if engine and engine != state.get("engine_sent"):
            body["engine"] = engine
        stop = False
        if body:
            res = work.app("POST", "api/live", dict(body, run_id=state["run_id"]))
            if res.get("ok"):                        # 못 보낸 것은 적지 않는다 — 다음 sync 가 다시 보낸다
                for kind in new:
                    sent[kind].update({no: found[kind][no] for no in new[kind]})
                state["engine_sent"], stop = engine, bool(res.get("stop"))
        if not stop and now - state.get("checked_at", 0) >= CHECK_GAP:
            run = work.app("GET", "api/live").get("run") or {}
            if run:
                mine = run.get("run_id") == state["run_id"]
                state.update(checked_at=now, closed=not mine or run.get("state") == "ended")
                stop = mine and bool(run.get("stop"))
                if mine and run.get("settled"):
                    note_time(state, "settle", now)
        if not (stop or state.get("closed")) and now - state.get("leased_at", 0) >= LEASE_GAP:
            res = work.app("POST", "api/sourcing/queue/next", {"run_id": state["run_id"]})
            if res.get("ok"):
                state["leased_at"], stop = now, bool(res.get("stop"))
            elif res.get("code") == "BLOCK_LOST":
                work.stop("BLOCK_LOST 블록 점유를 잃었습니다")
        if stop:
            work.stop(USER_STOP)
        work.save(state)


def quiet_sync() -> None:
    """다른 스크립트의 시작·끝에서 — 세트가 없으면 아무 일도 하지 않고, 실패해도 본 작업을 막지 않는다."""
    try:
        work = current() if os.environ.get("NYANGAMO_LIVE", "1") != "0" else None
        if work:
            sync(work, wait=5)
            if work.stopped() and not work.load().get("closed"):
                print("!! " + work.stopped(), file=sys.stderr)
    except Exception:          # 화면 보고는 보기용
        pass


_saving = False                         # 이 프로세스가 세트 상품을 저장했다(끝 시각을 남긴다)


def synced(main, speedgo: str = "") -> int:
    """세트 관련 스크립트의 실행부 — 시작과 끝에 sync, 끝나면 stderr 에 Flow 한 줄.
    speedgo = 스피드고를 쓰는 명령("add" 담기 · "save" 저장·전송 준비) — 공간 확보 삭제와 절대 겹치지 않게 차례를 잡는다."""
    try:
        _guard()
        if speedgo:
            speedgo_turn(close=speedgo == "save")
    except Halt as exc:
        print(exc, file=sys.stderr)
        return exc.code
    quiet_sync()
    code = main()
    quiet_sync()
    try:
        work = current() if os.environ.get("NYANGAMO_LIVE", "1") != "0" else None
        if work and _saving:
            work.update(lambda state: note_time(state, "save", work.clock()))
        if work and flow_line(work):
            print(flow_line(work), file=sys.stderr)
    except Exception:          # 곁 기록이 저장 결과를 바꾸지 않는다
        pass
    return code


def warn_outside(item_nos, app=app_call) -> bool:
    """저장하려는 상품이 도는 세트의 것인데 묶음 명령으로 시작하지 않았으면 경고 한 줄(막지 않는다)."""
    global _saving
    try:
        if os.environ.get("NYANGAMO_LIVE", "1") == "0":
            return False
        nos, work = {str(n) for n in item_nos}, current()
        if work and nos & set(work.load().get("nos") or []):
            _saving = True
            work.update(lambda state: note_time(state, "save", work.clock()))
            return False
        run = app("GET", "api/live").get("run") or {}
        if run.get("state") != "running" or not nos & {str(i.get("item_no")) for i in run.get("items") or []}:
            return False
        print(f"! 이 세트({run['run_id']})는 묶음 명령 없이 시작해 작업 화면이 진행을 모릅니다 — "
              f"`{ME} start --run {run['run_id']} --dir <작업 폴더>` 로 이어 붙이세요(결제는 다시 안 됩니다).", file=sys.stderr)
        return True
    except Exception:          # 확인 실패가 저장을 막지 않는다
        return False


# ---- 사은품 후보 --------------------------------------------------------------
def _gift_due(work: Work, state: dict) -> bool:
    gift = state.get("gift") or {}
    return bool(state.get("paid")) and not state.get("closed") and gift.get("status") == "wait" and work.clock() >= gift.get("retry_at", 0)


def gift_step(work: Work) -> None:
    """후보를 한 번 조회한다 — 기다리지 않는다. 503·429 면 retry_at 을 적어 두고 다음 명령이 다시 부른다."""
    if not _gift_due(work, work.load()):
        return
    with work.locked():
        state = work.load()
        if not _gift_due(work, state):
            return
        note_time(state, "gift", work.clock())
        state["gift"]["retry_at"] = work.clock() + 60    # 부르는 동안 다른 명령이 겹쳐 부르지 않게
        work.save(state)
    if os.path.exists(work.path("gifts")) and "decided" not in state:      # 이미 받아 둔 후보가 있다
        return _gift_set(work, "done", "")
    biz, sid = state.get("biz_id"), state.get("supplier_id")      # 시작할 때 정한 사업자를 끝까지 쓴다
    if not biz:                                          # 앞 판이 사업자 없이 시작한 세트
        biz = _set_biz(work.app, "")
        work.update(biz_id=biz)
    if "skips" not in state:                             # 사은품을 켰든 껐든 — 이미 사은품으로 쓰는 상품은 본품으로 다시 올리지 않는다
        res = work.app("POST", "api/sourcing/queue/gift-skip", {"run_id": state["run_id"], "biz_id": biz})
        if not res.get("ok"):
            return _gift_set(work, "wait", f"사은품으로 쓰는 상품을 확인하지 못함({res.get('code')})")
        skips = [str(n) for n in res.get("skipped") or []]
        work.update(lambda s: s.update(skips=skips, nos=[n for n in s["nos"] if n not in skips]))
    if "decided" in state:
        return _gift_decided(work)
    on = _gift_on(work, biz, sid)
    if on is None:
        return _gift_set(work, "wait", "사은품 설정을 읽지 못함")
    if not on:
        return _gift_set(work, "off", "사은품 꺼짐")
    res = work.app("GET", f"api/gift/candidates?biz_id={biz}&supplier_id={sid}")
    code = res.get("code")
    if res.get("ok"):
        write_json(work.path("gifts"), res)
        _gift_set(work, "done", "" if res.get("lines") else str(res.get("why") or "후보 0개"))
    elif code in ("GIFT_WARMING", "RATE_LIMITED", "NETWORK_ERROR"):
        _gift_set(work, "wait", code, after=60 if code == "RATE_LIMITED" else int(res.get("retry_after") or 30))
    else:
        off = code in ("GIFT_OFF", "SUPPLIER_OFF", "NOT_MERGEABLE")
        _gift_set(work, "off" if off else "fail", f"{code} {res.get('error') or ''}".strip())


def _gift_on(work: Work, biz: str, sid: str) -> bool | None:
    """이 공급사에 사은품을 붙이나 — 설정을 못 읽었으면 None."""
    conf = work.app("GET", f"api/gift/settings?biz_id={biz}")
    rows = work.app("GET", f"api/gift/suppliers?biz_id={biz}")
    if not (conf.get("ok") and rows.get("ok")):
        return None
    row = next((s for s in rows.get("suppliers") or [] if str(s.get("supplier_id")) == sid), None)
    return bool((conf.get("settings") or {}).get("active")) and (row is None or bool(row.get("active"))) if conf.get("global") \
        else bool(row and row.get("active"))


def decide_pairs(work: Work, nos: list[str]) -> None:
    """상품마다 짝이 정해졌나(짝 있음 또는 어울리는 짝이 없어 단품) — 아니면 세트권을 쓰기 전에 멈추고 짝 고르기를 시킨다."""
    state = work.load()
    if "decided" in state or not state.get("queue_id"):
        return
    if work.app("GET", f"api/pairs/mains?kind=basic&queue_id={state['queue_id']}&biz_id={state['biz_id']}").get("feature_pending"):
        return                                           # 서버가 추가 상품 목록을 따로 받지 않는 판 — 예전처럼 세트 안에서 고른다
    on = _gift_on(work, state["biz_id"], state["supplier_id"])
    if on is None:
        raise Halt(EXIT_NETWORK, "사은품 설정을 읽지 못했습니다 — 같은 명령을 다시 실행하세요.")
    if not on:
        return
    import pair_find                                     # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
    done, todo = pair_find.ready(work.app, nos, state["queue_id"], state["biz_id"])
    if done is None:
        raise Halt(EXIT_AGAIN, todo + f"\n짝이 다 정해지면 `{ME} start` 를 다시 실행하세요(아직 세트권을 쓰지 않았습니다).")
    done, off = pair_find.recheck(work.app, done, work.clock())
    if off:
        print("도매매에서 품절이거나 내려간 상품: " + " ".join(off))
    work.update(decided={no: done[no].get("picks") or [] for no in nos})


def _gift_decided(work: Work) -> None:
    """시작 전에 정한 짝을 발주 규칙에 적고(gift/pick) 상품마다 pick 파일로 둔다. 거절되면 다음 짝, 없으면 단품."""
    state, began, items = work.load(), work.clock(), []
    for no in state["nos"]:
        path = work.path("pick", no)
        have = read_json(path)
        if have is None:
            if work.clock() - began > GIFT_PICK_SEC:         # 오래 붙잡지 않는다 — 다음 명령이 이어서 적는다
                return work.update(lambda s: s["gift"].update(retry_at=0))
            have = {"no": no, "gift_item_no": "", "gift_why": "맞는 것 없음"}
            for p in state["decided"].get(no) or []:
                entry = {"gift_item_no": p["item_no"], "gift_title": p["title"], "gift_price": p["price"], "gift_thumb": p["thumb"], "gift_opt_code": p.get("opt_code") or "",
                         "gift_opt_name": p.get("opt_name") or "", "gift_opt_count": p.get("opt_count") or 0, "gift_why": "같이 씀|" + (p.get("name") or p["why"].split("|")[-1])}
                res = work.app("POST", "api/gift/pick", {"biz_id": state["biz_id"], "supplier_id": state["supplier_id"], "item_no": no, "supply_price": p["main_price"], "why": entry["gift_why"], **entry})
                if res.get("ok"):
                    have.update(entry)
                    break
                if res.get("feature_pending") or res.get("code") in ("NETWORK_ERROR", "UPSTREAM_ERROR", "RATE_LIMITED", "BUSY", "SERVER_ERROR", "GIFT_WARMING"):
                    return _gift_set(work, "wait", str(res.get("code")))
            write_json(path, have)
        if have.get("gift_item_no"):
            items.append({"item_no": have["gift_item_no"], "title": have["gift_title"], "thumb": have["gift_thumb"], "opt_count": have["gift_opt_count"]})
    write_json(work.path("gifts"), {"ok": True, "items": items, "lines": [f"{i['item_no']} {i['title']}" for i in items]})
    _gift_set(work, "done", f"짝 {len(items)}개 · 단품 {len(state['nos']) - len(items)}개")


def _gift_set(work: Work, status: str, why: str, after: float = 30) -> None:
    def change(state):
        gift = state["gift"]
        gift["tries"] = gift.get("tries", 0) + 1
        gift.update(status="fail" if status == "wait" and gift["tries"] >= GIFT_TRIES else status, why=why,
                    retry_at=work.clock() + after)
        note_time(state, "gift", work.clock())
    work.update(change)


# ---- 올릴 대표이미지 ------------------------------------------------------------
def _gift_pick(entry) -> str | None:
    """AI 가 고른 사은품 번호 — 안 고르기로 했으면 "", 아직이면 None. `gift: 번호|같이 씀|이유` 줄도 읽는다."""
    if not isinstance(entry, dict):
        return None
    if isinstance(entry.get("item"), dict):              # gift/pick 응답을 그대로 둔 것
        entry = entry["item"]
    if "gift_item_no" not in entry and "gift" not in entry:
        return None
    no = str(entry.get("gift_item_no", entry.get("gift")) or "").replace("gift:", "").split("|")[0].strip()
    return no if no.isdigit() else ""


def _app_record(no: str, app) -> dict:
    """앱의 가공 기록 한 줄(없으면 빈 dict). 미니앱이 없는 컴퓨터에서는 조회하지 않는다."""
    online = live_signal.reachable() or app is not app_call
    res = app("GET", f"api/curation/list?item_no={no}&include_sent=1&limit=1") if online else {"ok": True}
    if not res.get("ok"):
        raise Halt(EXIT_NETWORK, f"{no} 의 사은품을 확인하지 못했습니다(미니앱 연결 실패) — 같은 명령을 다시 실행하세요.")
    return next((r for r in res.get("items") or [] if str(r.get("item_no")) == no), {})


def gift_photo(no: str, row: dict, app=app_call) -> str:
    """그 상품에 고른 사은품 사진 주소(없으면 ""). row 는 앱의 가공 기록. 아직 안 골랐으면 멈춘다."""
    work = current(app)
    state = work.load() if work else {}
    mine = no in (state.get("nos") or []) and not state.get("closed")
    by_user = row.get("banner_wait") or str(row.get("gift_why") or "").startswith("직접")     # 사용자가 [바꾸기]·[빼기] 한 것이 이긴다
    if mine and not by_user:
        gift, picked = picked_gift(work, no)
        if gift == "":
            return ""
        if gift:
            if unseen_pair(state, no, gift, picked):
                raise Halt(EXIT_USAGE, f"{no} 의 확실한 짝을 아직 사진으로 확인하지 않았습니다 — `{ME} gift-check` 먼저.")
            if not picked["thumb"]:
                raise Halt(EXIT_USAGE, f"{no} 의 사은품 {gift} 사진 주소를 모릅니다 — {work.path('pick', no)} 에 gift_thumb 를 넣거나 --gift-image 로 주세요.")
            return picked["thumb"]
    if row.get("gift_enabled"):
        if not row.get("gift_thumb"):
            raise Halt(EXIT_USAGE, f"{no} 의 가공 기록에 사은품 사진이 없습니다 — --gift-image 로 주세요.")
        return row["gift_thumb"]
    if mine and not row.get("gift_why") and gift_waiting(work, state):
        raise Halt(EXIT_AGAIN, gift_waiting(work, state, no))
    return ""


def picked_gift(work: Work, no: str) -> tuple[str | None, dict]:
    """세트 기록(pick → content → batch)에서 고른 사은품 → (번호 · 안 붙임 "" · 아직 None, {title, thumb, opt_count}).
    기록에 없는 이름·사진·옵션 수는 받아 둔 후보(gifts.json)에서."""
    for entry in (read_json(work.path("pick", no)), *(entries_of(read_json(work.path(k))).get(no) for k in ("content", "batch"))):
        gift = _gift_pick(entry)
        if gift is None:
            continue
        item = entry["item"] if isinstance(entry.get("item"), dict) else entry
        cand = next((g for g in (read_json(work.path("gifts")) or {}).get("items") or [] if str(g.get("item_no")) == gift), {}) if gift else {}
        return gift, {"title": str(item.get("gift_title") or cand.get("title") or ""), "thumb": str(item.get("gift_thumb") or cand.get("thumb") or ""),
                      "opt_count": int(item.get("gift_opt_count") or cand.get("opt_count") or 0),
                      "why": str(item.get("gift_why") or item.get("why") or "|".join(str(item.get("gift") or "").split("|")[1:]))}
    return None, {}


def gift_waiting(work: Work, state: dict, no: str = "") -> str:
    """사은품을 아직 정해야 하나 — 후보를 받았는데 안 정했으면 안내 글(no 를 주면 그 상품 문구), 아니면 ""."""
    if (state.get("gift") or {}).get("status") in ("off", "fail") or not (read_json(work.path("gifts")) or {"lines": 1}).get("lines"):
        return ""
    return (f"{no} 의 사은품을 아직 정하지 않았습니다 — 고른 뒤 하세요(지침 §0.1). 안 붙이면 `{ME} names` 로 "
            f'{{"no":"{no}","gift_item_no":""}} 를 남깁니다.')


def unseen_pair(state: dict, no: str, gift: str, picked: dict) -> bool:
    """제목만 보고 «확실한 짝»이라 한 사은품 — 사진 확인(gift-check)을 아직 안 거쳤나."""
    return picked.get("why", "").replace("gift:", "").strip().startswith("확실한 짝") and (state.get("pairs") or {}).get(no) != gift


def original_image(no: str) -> str:
    """사은품을 얹지 않은 원본 — 지금 세트, 없으면 앞 세트 폴더 중 최근 것. 없으면 빈 글."""
    from make_thumb_gift import is_composed
    work = current()
    found = sorted(glob.glob(os.path.join(glob.escape(ROOT), "*", LAYOUT["image"].format(no=no))), key=os.path.getmtime, reverse=True)
    return next((f for f in ([work.path("image", no)] if work else []) + found if whole_image(f) and not is_composed(f)), "")


def thumb_file(no: str, path: str = "", photo: str = "", app=app_call) -> tuple[str, dict]:
    """올릴 대표이미지 → (파일, 가공 기록). 고른 사은품이 있으면 원본에 얹은 새 파일, 없으면 원본을 1000×1000 JPG 로 바꾼 새 파일(본품 자리를 알면 살짝 확대).

    path 가 비었거나 이미 얹은(확대한) 그림이면 원본을 찾는다. 얹지 못하면 멈춘다 — 원본을 대신 올리지 않는다.
    """
    from goods_box import box_of, digest
    from make_thumb_gift import ThumbError, close_up, compose, is_composed, plain
    if not path or is_composed(path):
        path = original_image(no)
        if not path:
            raise Halt(EXIT_USAGE, f"{no} 의 사은품 없는 원본이 없습니다 — 대표이미지를 새로 만들어(지침 §4) --image-file 로 저장하세요.")
    row = _app_record(no, app)
    photo = photo or gift_photo(no, row, app)
    work = current(app)
    goods = box_of(no, path, work)
    part = [v / 100 for v in goods] if goods else None
    if work and no in (work.load().get("nos") or []) and whole_image(path) and not os.path.exists(work.path("image", no)):
        add_image(work, no, path)                        # 폴더 밖에서 바로 온 그림 — 원본을 남기고 «기록 없음»으로 센다
        if goods:                                        # 앞 세트 그림이면 본품 자리도 따라온다
            work.update(lambda state: state.setdefault("goods", {}).update({no: {"sha": digest(path), "box": goods}}))
    folder, name = os.path.split(os.path.abspath(path))
    out = os.path.join(os.path.dirname(folder), LAYOUT["thumb"].format(no=no)) if os.path.basename(folder) == "final" \
        else os.path.join(folder, f"{os.path.splitext(name)[0]}.{'gift' if photo else 'up'}.jpg")
    try:
        if photo:
            look = app("GET", "api/settings").get("settings") or {}          # 못 읽으면 기본 모양으로
            return compose(path, photo, out, **{k: look.get(f"gift_photo_{k}") for k in ("size", "pos", "theme")},
                           goods=part), row
    except ThumbError as exc:
        raise Halt(EXIT_USAGE, f"{no} 사은품 합성 실패 — {exc}") from None
    if not os.path.isfile(path) or not (part and close_up(part)) and open(path, "rb").read(3) == b"\xff\xd8\xff":     # 없는 파일은 업로드가 알린다 · 확대할 것 없는 JPG 면 그대로
        return path, row
    try:        # 사은품이 없어도 JPG 로 — Flow 는 1024 PNG 를 준다(지침 §4.1 · 피클 시험). 못 바꾸면 예전처럼 그대로 올린다
        return plain(path, out, part), row
    except ThumbError:
        return path, row


# ---- 세트 시작 ----------------------------------------------------------------
def start(args, app=app_call, clock=time.time, sleep=time.sleep) -> Work:
    began = clock()
    work = _open_work(args, app, clock)
    if work.stopped():
        raise Halt(EXIT_STOP, work.stopped())
    if not work.load().get("paid"):
        if args.skip_clean and work.load().get("clean_on"):
            work.app("POST", "api/live", {"stage": "clean", "state": "skip"})
            work.update(clean_on=False)
        nos = _take_block(work, began, sleep)
        decide_pairs(work, nos)                          # 짝이 다 정해지기 전에는 세트권을 쓰지 않는다
        _pay(work, nos)
    for kind in ("image", "banner"):
        os.makedirs(os.path.dirname(work.path(kind, "0")), exist_ok=True)
    if clock() - began < START_BUDGET:                   # 시간이 모자라면 다음 명령이 이어서 한다
        sync(work)
    return work


def _skip_why(prog: dict, view: dict, scheduled: bool) -> str:
    """새 세트를 시작하지 않는 까닭(계약 §23.5) — 없으면 빈 글."""
    if prog.get("running"):
        return "지금 도는 세트가 있습니다 — 이어 하려면 start --run %s" % prog.get("running_run_id")
    if view.get("today_done_items", 0) >= view.get("goal_items", 1):
        return "오늘 목표를 다 했습니다"
    if prog.get("capped"):
        return "오늘 시작할 수 있는 세트 수를 넘었습니다"
    if prog.get("resting"):
        return "세트 사이 쉬는 중입니다"
    return "자동 작업이 꺼져 있거나 중단됐습니다" if scheduled and (not view.get("enabled") or prog.get("stopped")) else ""


def _check_update() -> bool:
    """끝나지 않은 업데이트가 있으면 멈춘다(잠금을 잡고 부른다) → 앱이 쓰는 판에 스크립트를 맞췄나. 업데이트 자체는 사용자가 앱에서 [업데이트]를 누를 때만 한다."""
    import nyangamo_update
    code, text = nyangamo_update.pending()
    if code == nyangamo_update.EXIT_REVERTED:
        print(text, file=sys.stderr)
        return True
    if code:
        raise Halt(EXIT_NETWORK, "세트 작업을 하지 않았습니다 — " + text)
    return False


def _restart() -> None:
    """스크립트 파일이 바뀌었다 — 이 프로세스는 옛 코드를 들고 있으니 같은 명령을 새로 돌린다(잠금을 푼 뒤에)."""
    raise SystemExit(subprocess.call([sys.executable, *sys.argv]))


def _guard() -> None:
    """start 밖의 세트 명령 — 파일을 바꾸다 끊긴 업데이트 위에서 일하지 않는다."""
    if not (read_json(install_config.state_path("update.json")) or {}).get("journal"):
        return
    with install_lock() as got:
        if not got:
            raise Halt(EXIT_AGAIN, "업데이트가 도는 중입니다 — 잠시 뒤 같은 명령을 다시 실행하세요.")
        changed = _check_update()
    if changed:
        _restart()


def _get_guides() -> None:
    """새 세트를 열기 직전 — 배포 사본이면 가공 지침을 새로 받는다. 하나도 없으면 멈춘다."""
    if is_release():
        import nyangamo_api_client
        try:
            nyangamo_api_client.follow_account()
        except nyangamo_api_client.NyangamoError as exc:
            raise Halt(exc.exit_code, exc.message)
        code, text = nyangamo_api_client.sync_guides()
        print(text)
        if code:
            raise Halt(EXIT_NETWORK, "가공 지침이 없어 세트를 시작하지 않았습니다.")
    next_guide()


def next_guide() -> dict[str, list[str]]:
    """start 가 끝에 알려 주는 순서(guides/set-next.md) → {구역: [줄]}."""
    out, rows = {}, None
    try:
        text = _read(NEXT_GUIDE)
    except OSError:
        text = ""
    for line in text.splitlines():
        if line.startswith("## "):
            rows = out.setdefault(line[3:].strip(), [])
        elif rows is not None and line.startswith("- "):
            rows.append(line[2:].strip())
    if not all(out.get(name) for name in NEXT_PARTS):
        raise Halt(EXIT_NETWORK, "세트 순서 지침(guides/set-next.md)이 없습니다 — 지침을 먼저 받으세요: `python3 scripts/nyangamo_api_client.py guides`")
    return out


def _open_work(args, app, clock) -> Work:
    """이어 할 세트를 찾거나 새 번호를 만든다(번호는 요청보다 먼저 파일에 적는다)."""
    with install_lock() as got:                          # 유휴 확인부터 시작 보고까지 — 그 사이에 업데이트나 다른 start 가 끼지 않게
        if not got:
            raise Halt(EXIT_AGAIN, "업데이트나 다른 시작 명령이 도는 중입니다 — 잠시 뒤 같은 명령을 다시 실행하세요.")
        if not _check_update():
            return _open_locked(args, app, clock)
    _restart()


def _set_biz(app, wanted: str, booked: str = "") -> str:
    """이 세트의 사업자 = 금고의 도매매 아이디와 같은 아이디의 냥허브 사업자. 못 정하면 블록·결제 전에 멈춘다. booked = 예약이 시작하는 것이면 basic·precise(회원이 대표를 따라가지 않게 둔 예약이 있다)."""
    import login_sets
    from speedgo_mybox_delete import Speedgo, SpeedgoError, account_key, login_id
    if not login_id():
        raise Halt(EXIT_USAGE, "도매매 계정을 모릅니다 — 금고의 DOMEGGOOK_ID·DOMEGGOOK_PW 를 환경변수로 넣은 셸에서 같은 명령을 다시 실행하세요(금고에 없으면 guides/playbooks/start-ready.md «1. 도매매 계정»).")
    try:
        Speedgo().require_own()
    except SpeedgoError as exc:
        raise Halt(EXIT_USAGE, exc.message)
    res = app("POST", "api/biz/account", {"domeme_id": login_id(), "start": True, **({"biz_id": wanted} if wanted else {}), **({"booked": booked} if booked else {})})
    if res.get("ok"):
        login_sets.remember(account_key(), login_id())       # 이 로그인으로 실제로 시작했다 — 처음 한 벌의 주인으로 적는다
        return res["biz"]["id"]
    if res.get("code") == "BIZ_OTHER":
        raise Halt(EXIT_USAGE, f"{res['error']} `--biz` 없이 다시 실행하세요.")
    if res.get("code") == "ACCOUNT_MAIN":
        raise Halt(EXIT_USAGE, f"{res['error']} 회원에게 다시 묻지 말고 `{login_sets.ME} use --biz \"{res['biz']['name']}\"` 출력대로 바꾼다. 다 바꾸면 그 출력의 새 앞부분으로 같은 명령을 다시 실행하세요.")
    if res.get("code") == "ACCOUNT_BUSY":
        raise Halt(EXIT_AGAIN, res["error"])
    if res.get("in_app"):
        raise Halt(EXIT_USAGE, f"{res['error']} 단추는 회원이 누른다(대신 누르지 않는다). 눌렀다고 하거나 앱에서 다시 시작하면 같은 명령을 다시 실행하세요.")
    if str(res.get("code") or "").startswith("BIZ_"):
        raise Halt(EXIT_USAGE, f"{res['error']} 여는 곳: https://catmad.kr/pages/tools/order-hub.php — 고쳤다고 하면 같은 명령을 다시 실행하세요.")
    raise Halt(EXIT_NETWORK, f"냥허브 사업자를 확인하지 못했습니다({res.get('error') or res.get('code')}) — 잠시 뒤 같은 명령을 다시 실행하세요.")


def _open_locked(args, app, clock) -> Work:
    live, sched = app("GET", "api/live"), app("GET", "api/schedule")
    if not (live.get("ok") and sched.get("ok")):
        from nyangamo_update import TRUST
        raise Halt(EXIT_NETWORK, f"미니앱에 연결하지 못했습니다 — 새로 설치했거나 업데이트한 뒤라면 사용자가 할 일: {TRUST}. 이미 눌렀으면 잠시 뒤 같은 명령을 다시 실행하세요.")
    run, prog = live.get("run") or {}, sched.get("progress") or {}
    work = None if args.new or args.run else current(app, clock)
    state = work.load() if work else {}
    mine = run.get("run_id") == state.get("run_id") and run.get("state") != "ended"
    if not state.get("run_id") or state.get("closed") or state.get("reported") and not mine:
        run_id = args.run
        if not run_id:
            why = _skip_why(prog, sched.get("schedule") or {}, args.scheduled)
            if why:
                raise Halt(EXIT_SKIP, why)
            run_id = datetime.fromtimestamp(clock(), KST).strftime("%Y%m%d-%H%M-") + str(int(prog.get("today_runs") or 0) + 1)
        folder = "set" + "".join(c if c.isalnum() or c in "-_" else "-" for c in run_id)
        work = Work(args.dir or os.path.join(ROOT, folder), app, clock)
        fresh = work.load().get("run_id") != run_id
        if fresh and not prog.get("running"):
            _get_guides()
        biz = _set_biz(app, args.biz or "", "basic" if args.scheduled else "") if fresh else ""
        os.makedirs(work.dir, exist_ok=True)
        if fresh:
            work.save({"run_id": run_id, "paid": False, "biz_id": biz, "nos": [],
                       "use_flow": (sched.get("settings") or {}).get("use_flow") is not False})
        os.makedirs(ROOT, exist_ok=True)
        write_json(os.path.join(ROOT, "current.json"), {"run_id": run_id, "dir": work.dir})
    state = work.load()
    if not state.get("biz_id"):                              # 앞 판이 사업자 없이 열어 둔 세트
        work.update(biz_id=_set_biz(app, args.biz or "", "basic" if args.scheduled else ""))
    elif args.biz and args.biz != state["biz_id"]:
        raise Halt(EXIT_USAGE, "도는 세트의 사업자는 바꿀 수 없습니다 — `--biz` 없이 다시 실행하세요.")
    if not state.get("reported"):
        res = app("POST", "api/schedule/run", {"run_id": state["run_id"], "phase": "start"})
        if res.get("code") == "PRECISE_BUSY":                # 한 번에 하나만 — 정밀이 끝나면 이 명령이 다시 온다
            raise Halt(EXIT_SKIP, str(res.get("error") or "정밀을 만드는 중입니다"))
        if not res.get("ok"):
            raise Halt(EXIT_NETWORK, f"시작 보고 실패({res.get('error')}) — 같은 명령을 다시 실행하세요.")
        clean = sched.get("cleanup") or {}
        work.update(reported=True, clean_on=bool(clean.get("on") and clean.get("confirmed") is True))
        if res.get("stop"):
            work.stop(USER_STOP)
    return work


# ---- 공간 확보(이미지를 기다리는 동안 나눠서) --------------------------------------
_turn = None                            # 이 프로세스가 잡은 스피드고 차례(끝날 때까지 쥔다)


def take_turn(wait: float = 0) -> bool:
    """스피드고 차례 — 담기·저장·전송 준비·삭제 가운데 한 번에 하나만. 운영체제 잠금이라 잡은 명령이 죽으면 저절로 풀린다."""
    global _turn
    if _turn:
        return True
    os.makedirs(ROOT, exist_ok=True)
    fh, until = open(os.path.join(ROOT, "speedgo.lock"), "a+b"), time.monotonic() + wait
    while True:
        try:
            _os_lock(fh)
            _turn = fh
            return True
        except OSError:
            if time.monotonic() >= until:
                fh.close()
                return False
            time.sleep(0.2)


def give_turn() -> None:
    global _turn
    if _turn:
        _os_unlock(_turn)
        _turn.close()
        _turn = None


def speedgo_turn(work: Work | None = None, close: bool = True) -> None:
    """담기·저장·전송 준비를 시작하기 전 — 도는 삭제 조각이 끝나기를 기다렸다 차례를 잡는다. close = 이 세트에서는 더 지우지 않는다."""
    work = work or current()
    if work and (not work.load().get("run_id") or work.load().get("closed")):
        work = None
    if work and close:
        with open(work.path("clean_stop"), "w", encoding="utf-8"):
            pass
    if not take_turn(TURN_WAIT):
        raise Halt(EXIT_AGAIN, "스피드고에서 다른 작업(삭제·담기·저장)이 아직 도는 중입니다 — 잠시 뒤 같은 명령을 다시 실행하세요.")
    if work and close and work.load().get("clean_on"):
        print(_clean_over(work, "저장을 시작해 멈춤 · 남은 것은 다음 세트에"), file=sys.stderr)


@contextlib.contextmanager
def cleaning(work: Work, seconds: float):
    """이미지를 기다리는 동안만 공간 확보(확인 전이면 하루 한 번 지울 수 세기, 꺼져 있으면 등록 수 세기)를 한 조각 — 셸이 뒤 프로세스를 정리하므로
    앞에서 도는 명령 안에서 시작하고 함께 끝낸다. 곁일이라 실패해도 이미지 작업은 그대로 간다."""
    proc = None
    try:
        proc = _clean_start(work, min(seconds, CLEAN_MAX))
    except (OSError, Halt) as exc:
        print(f"공간 확보를 시작하지 못함({str(exc)[:80]}) — 이미지 작업은 계속합니다.")
    try:
        yield
    finally:
        if proc:
            _clean_end(work, proc)


def _clean_start(work: Work, seconds: float):
    from speedgo_mybox_delete import login_id
    state = work.load()
    erase = state.get("clean_on")
    if seconds < CLEAN_MIN or not (erase or not state.get("counted") or not state.get("checked")) or not state.get("paid") or state.get("closed") \
            or work.stopped() or os.path.exists(work.path("clean_stop")):
        return None
    if not login_id():                                       # 저장된 세션만으로는 누구 계정인지 모른다 — 지우지 않는다
        if erase:
            import login_sets
            print(f"공간 확보: 명령 앞에 {login_sets.prefix()} 를 붙여야 기다리는 동안 지웁니다.")
        return None
    if not take_turn():                                      # 다른 조각이나 담기가 도는 중
        return None
    give_turn()
    live, conf = work.app("GET", "api/live"), work.app("GET", "api/cleanup")
    if not (live.get("ok") and conf.get("ok")) or (live.get("sending") or {}).get("n"):      # 설정을 못 읽었거나 마켓 전송 중
        return None
    script = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "speedgo_cleanup.py")]
    stops = ["--stop-file", work.path("stop"), "--stop-file", work.path("clean_stop"), "--time-budget", str(int(seconds))]
    if erase:
        if not (conf.get("on") is True and conf.get("confirmed") is True and isinstance(conf.get("plan"), dict)):
            work.app("POST", "api/live", {"stage": "clean", "state": "skip"})
            work.update(clean_on=False)
            return None
        write_json(work.path("clean_plan"), conf["plan"])
        cmd = script + ["run", "--plan", work.path("clean_plan"), "--apply", "--progress", work.path("clean"), *stops]
    else:
        ask = conf.get("on") is True and conf.get("confirmed") is not True and isinstance(conf.get("plan"), dict)      # 켜져 있지만 회원이 아직 확인하지 않았다 — 지우지 않고 지울 수만 센다
        at = (conf.get("last") or {}).get("at") if ask else conf.get("registered_at")
        count = not state.get("counted") and conf.get("plan") and datetime.fromtimestamp(at or 0, KST).date() != datetime.fromtimestamp(work.clock(), KST).date()
        tries = state.get("counts", 0) + 1
        work.update(counted=not (count and ask) or tries >= RECHECKS, counts=tries)
        if count:
            if ask:
                write_json(work.path("clean_plan"), conf["plan"])
            cmd = script + (["run", "--plan", work.path("clean_plan")] if ask else ["count"]) + ["--progress", work.path("count"), *stops]
        else:                                                # 지우기·세기가 끝났으면 — 올린 상품이 아직 있는지 번호로 묻기
            if not (work.app("GET", "api/sourcing/queue/check-list?limit=1").get("nos")):
                work.update(checked=True)
                return None
            work.update(checking=True)
            cmd = [sys.executable, os.path.join(os.path.dirname(script[1]), "speedgo_check.py"), *stops]
    return _spawn(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


_spawn = subprocess.Popen


def _clean_end(work: Work, proc) -> None:
    try:
        code = proc.wait(timeout=TURN_WAIT)
    except subprocess.TimeoutExpired:                         # 기록은 파일에 남는다 — 다음 명령이 잇는다
        return
    state = work.load()
    if state.get("checking"):                                 # 남았으면(5) 다음 기다림에서 잇는다
        tries = state.get("checks", 0) + 1
        work.update(checking=False, checks=tries, checked=code != 5 or tries >= RECHECKS)
        return
    if not state.get("clean_on"):
        out = (read_json(work.path("count")) or {}).get("out") or {}
        if out.get("registered"):
            work.update(counted=True)
            work.app("POST", "api/cleanup/report", out)
        return
    if code == 4:
        print(_clean_over(work, "스피드고 로그인 실패"))
    elif (read_json(work.path("clean")) or {}).get("complete") or work.stopped():
        print(_clean_over(work))


def _clean_over(work: Work, why: str = "") -> str:
    """이 세트의 삭제를 닫고 앱에 결과를 올린다 → 사람에게 전할 한 줄."""
    from speedgo_cleanup import STAGES, Progress
    data = read_json(work.path("clean")) or {}
    work.update(clean_on=False, counted=True)
    if not data:
        work.app("POST", "api/live", {"stage": "clean", "state": "fail" if why else "skip"})
        return f"! 공간 확보를 하지 못했습니다({why or '시작 전에 끝남'}) — 사용자에게 알린다. 세트는 계속합니다."
    prog = Progress(work.path("clean"))
    out = data.get("out") if data.get("complete") else None
    out = out or {"dry_run": False, "registered": {}, "result": prog.total(), "failed": prog.failed()}
    sent = work.app("POST", "api/cleanup/report", out).get("ok")
    counts = " · ".join(f"{label} {sum(out['result'][s].values())}" for s, label in zip(STAGES, ("판매중지", "전송실패", "오래된 상품")))
    bad = [f"{f['market']} {f['reason']}" for f in out["failed"]]
    return f"공간 확보: 지움 — {counts}" + (f" · {why}" if why else "") + ("" if sent else " · 앱에 결과를 올리지 못함") \
        + (f"\n! 공간 확보 실패 {len(bad)}건 — 사용자에게 알린다: " + " · ".join(bad)[:300] if bad else "")


def _end_empty(work: Work, code: int, message: str) -> None:
    """가공을 시작하지 못한 세트를 닫고 멈춘다(오늘 가공 수에 안 들어간다)."""
    work.app("POST", "api/schedule/run", {"run_id": work.load()["run_id"], "phase": "end", "done_items": 0})
    work.update(closed=True)
    raise Halt(code, message)


def _look(work: Work, began: float, upcoming: bool) -> dict:
    """스피드고에 번호로 묻는다(읽기만) — 세트를 받기 전에 이미 올라가 있거나 지워진 상품을 앱에 알린다. 곁일이라 실패해도 세트는 간다."""
    import speedgo_check
    from speedgo_cleanup import Deadline
    if not take_turn():
        return {"error": "스피드고에서 다른 작업이 도는 중"}
    try:
        return speedgo_check.check(work.app, Deadline(max(1.0, min(LOOK_MAX, START_BUDGET - (work.clock() - began)))), upcoming)
    except Exception as exc:                                  # noqa: BLE001
        return {"error": type(exc).__name__}
    finally:
        give_turn()


def _take_block(work: Work, began: float, sleep) -> list[str]:
    state = work.load()
    first = state.get("first_next_at") or work.clock()
    work.update(first_next_at=first)
    while True:
        if not work.load().get("looked"):                     # 상품 목록을 받는 중이면 받은 뒤 다시 본다
            seen = _look(work, began, True)
            if seen.get("error"):
                print(f"스피드고에 이미 있는 상품인지 확인하지 못함({seen['error']}) — 세트는 계속합니다.")
            work.update(looked=bool(seen.get("off") or seen.get("asked") or seen.get("code") or seen.get("error")))
        res = work.app("POST", "api/sourcing/queue/next", {"run_id": state["run_id"]})
        if res.get("stop"):
            work.stop(USER_STOP)
            raise Halt(EXIT_STOP, work.stopped())
        block = res.get("block") if res.get("ok") else None
        if block and block.get("nos"):
            nos = [str(n) for n in block["nos"]]
            work.update(nos=nos, queue_id=block.get("queue_id"), supplier_id=str(block.get("supplier_id") or ""), supplier_name=block.get("supplier_name") or "",
                        leased_at=work.clock())
            return nos
        wait = 10
        if res.get("ok"):
            if res.get("reason") == "check_needed" and work.load().get("rechecks", 0) < RECHECKS:
                work.update(lambda s: s.update(rechecks=s.get("rechecks", 0) + 1))
                seen = _look(work, began, False)              # 남은 것이 «보냈는지 모름»뿐 — 물어본 뒤 다시 받는다
                if seen.get("asked"):
                    if work.clock() - began > START_BUDGET - LOOK_MAX:
                        raise Halt(EXIT_AGAIN, "스피드고에 이미 있는 상품인지 확인하는 중입니다 — 같은 명령을 다시 실행하세요.")
                    continue
            if res.get("reason") not in ("fetching", "fetch_wait"):
                from nyangamo_next import key_needed         # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
                if key_needed(res, f"{ME} start"):
                    _end_empty(work, EXIT_NO_BLOCK, "도매꾹 키가 없어 멈췄습니다 — 키를 넣기 전에는 남은 세트도 시작하지 않습니다.")
                _end_empty(work, EXIT_NO_BLOCK, str(res.get("message") or res.get("reason") or "받을 상품이 없습니다"))
            wait = max(1, int(res.get("retry_after") or 10))
        elif res.get("feature_pending") or res.get("code") not in ("NETWORK_ERROR", "BUSY", None) and not res.get("retryable"):
            _end_empty(work, EXIT_STOP, f"블록을 받지 못했습니다: {res.get('code')} {res.get('error') or ''}")
        if work.clock() + wait - first > FETCH_LIMIT:
            _end_empty(work, EXIT_NO_BLOCK, "상품 목록을 15분 안에 받지 못했습니다")
        if work.clock() + wait - began > START_BUDGET:
            raise Halt(EXIT_AGAIN, f"상품 목록을 받는 중입니다 — {wait}초 뒤 같은 명령을 다시 실행하세요.")
        sleep(wait)


def _pay(work: Work, nos: list[str]) -> None:
    """세트권 결제 — set_id = run_id 라 몇 번 불러도 한 번만 빠진다. 결과를 모르면 반납하지 않고 다시 부르게 한다."""
    run_id = work.load()["run_id"]
    res = work.app("POST", "api/sets/start", {"set_id": run_id, "items": len(nos)})
    if res.get("ok") and res.get("status") == "paid":
        work.update(lambda state: note_time(state, "paid", work.clock()), paid=True,
                    gift={"status": "wait", "tries": 0, "retry_at": 0})
        return
    code = res.get("code")
    if not res.get("ok") and code not in ("NO_SETS", "SET_CLOSED", "ITEMS_MISMATCH"):
        raise Halt(EXIT_NETWORK, f"결제 확인을 못 했습니다({code}: {res.get('error') or ''}) — 같은 명령을 다시 실행하세요(두 번 빠지지 않습니다).")
    work.app("POST", "api/sourcing/queue/release", {"run_id": run_id})
    if code == "NO_SETS":
        _end_empty(work, EXIT_NO_SETS, "세트권이 모자라요 · 미니앱 [세트권 구매]에서 포인트로 사 주세요 — 블록을 반납했고 남은 세트도 멈춥니다.")
    _end_empty(work, EXIT_AGAIN, f"이 번호로는 결제할 수 없습니다({code or res.get('status')}) — 블록을 반납했습니다. `{ME} start` 를 다시 실행하세요.")


# ---- 이미지 · 상품명 -----------------------------------------------------------
def run_image(work: Work, no: str, out: str | None, cmd: list[str], sleep=time.sleep) -> int:
    """감싼 명령을 그대로 돌린다 — 종료코드도 그대로. 실패해도 상품 실패로 단정하지 않는다(다시 만들면 된다).
    자체 AI 는 장 사이 OWN_GAP 초(여러 개를 동시에 불러도 차례로 띄운다) · 쿨타임 문구로 실패하면 기다렸다 다시."""
    sync(work, wait=1)
    slot = []

    def reserve(state):
        slot.append(max(work.clock(), state.get("own_next", 0)))
        state["own_next"] = slot[0] + OWN_GAP
    work.update(reserve)
    sleep(max(0.0, slot[0] - work.clock()))
    work.update(lambda state: shot_time(state, no, work.clock(), False))
    for tries in range(OWN_COOL_TRIES + 1):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            code, said = res.returncode, res.stdout + res.stderr
            print(said.strip()[-2000:])
        except OSError as exc:
            code, said = 127, ""
            print(f"명령을 실행하지 못했습니다: {exc}", file=sys.stderr)
        if code == 0 or not OWN_COOL_RE.search(said) or tries == OWN_COOL_TRIES:
            break
        print(f"쿨타임 — {OWN_COOL_WAIT}초 기다렸다 다시({tries + 1}/{OWN_COOL_TRIES})")
        sleep(OWN_COOL_WAIT)
    made = next((p for p in (out, os.path.join(work.dir, out)) if os.path.isfile(p)), out) if out else work.path("image", no)
    if code == 0 and whole_image(made):
        add_image(work, no, made, "own")
    else:
        print(f"! {no} 이미지가 없거나 완성되지 않았습니다(명령 종료 {code}, 찾은 곳 {made})", file=sys.stderr)
        sync(work, note=f"이미지 {no} 생성 실패 · 다시 만들 차례")
    return code


def add_image(work: Work, no: str, made: str, engine: str = "") -> None:
    to = work.path("image", no)
    if os.path.abspath(made) != os.path.abspath(to):
        os.makedirs(os.path.dirname(to), exist_ok=True)
        tmp = f"{to}.{os.getpid()}.tmp"
        shutil.copyfile(made, tmp)
        os.replace(tmp, to)

    def change(state):
        if engine:
            state.setdefault("engine", {})[no] = engine
            if no not in (state.get("arrived") or {}):         # Flow 가 내려받은 때가 그 상품 이미지의 끝이다
                shot_time(state, no, work.clock(), True)
        state.setdefault("sent", {}).setdefault("image", {}).pop(no, None)       # 다시 만든 그림도 한 번 더 알린다
    work.update(change)
    sync(work)


def add_names(work: Work, data) -> tuple[list[str], list[str]]:
    """부분 상품명을 content.json 에 합친다 → (합친 번호, 버린 번호). 원래 파일의 모양(배열·번호 사전·items)을 지킨다."""
    done, bad, path = [], [], work.path("content")
    with work.locked():
        state, whole = work.load(), read_json(path)
        if whole is None:
            if os.path.exists(path) and os.path.getsize(path):
                raise Halt(EXIT_USAGE, f"{path} 가 깨져 있어 덮어쓰지 않았습니다 — 고친 뒤 다시 실행하세요.")
            whole = []
        box = whole["items"] if isinstance(whole, dict) and isinstance(whole.get("items"), (list, dict)) else whole
        have = entries_of(box)
        for no, entry in entries_of(data).items():
            if no not in state.get("nos", []) or not (entry_title(entry) or entry_title(have.get(no))):
                bad.append(no)
                continue
            done.append(no)
            entry = entry if isinstance(entry, dict) else {"name": entry}
            if "decided" in state:                       # 시작 전에 정한 짝이 이긴다
                entry = {**{k: v for k, v in entry.items() if k != "gift" and not k.startswith("gift_")}, **{k: v for k, v in (read_json(work.path("pick", no)) or {}).items() if k != "no"}}
            if isinstance(have.get(no), dict):
                have[no].update(entry)
            elif isinstance(box, list):              # 저장 배치(speedgo_batch_apply)의 입력 모양에 맞춘다
                box.append({"item_no": no, **({"biz_id": state["biz_id"]} if state.get("biz_id") else {}), **entry})
            else:
                box[no] = entry
        if done:
            write_json(path, whole)
    sync(work)
    return done, bad


def _lines(value) -> list[str]:
    return [s.strip() for s in ([value] if isinstance(value, str) else value or []) if str(s).strip()]


def gift_label(label: str, title: str, limit: int = 16) -> str:
    """배너 사은품 이름 «수식어 + 지칭어»(예 «반투명 방수 파우치»)가 쓸 만하면 그대로, 아니면 "".
    1~3단어 · 16자 이내 · 모든 단어가 사은품 원 상품명에 있어야 한다 — 지어낸 말을 막는다.
    원 상품명을 길이로 자르지 않는다(엉뚱한 단어가 들어간다)."""
    name = " ".join(str(label or "").split())
    return name if name and len(name) <= limit and len(name.split()) <= 3 and all(w in title for w in name.split()) else ""


def make_banners(work: Work, specs: dict) -> tuple[list[str], list[str]]:
    """상단 배너를 그린다 → (만든 번호, «번호 이유»). 사은품 이름·사진은 고른 기록에서만 — AI 가 넘기지 않는다(본품 이름이 사은품 칸에 찍히지 않게)."""
    from make_thumb_gift import ThumbError       # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
    from make_top_banner import make_banner
    state, done, bad = work.load(), [], []
    for no, spec in specs.items():
        spec = spec if isinstance(spec, dict) else {}
        titles, color = _lines(spec.get("title")), str(spec.get("color") or spec.get("banner_color") or "").strip()
        desc, points = _lines(spec.get("desc")), _lines(spec.get("points") or spec.get("point"))
        gift, picked = picked_gift(work, no)
        label = spec.get("gift_label") or (picked.get("why", "").split("|")[-1] if "|" in picked.get("why", "") else "")
        name = gift_label(label, picked.get("title", "")) if gift else ""
        if no not in (state.get("nos") or []):
            bad.append(f"{no} 이 세트 상품이 아님")
        elif not titles or not color:
            bad.append(f"{no} title·color 가 필요함")
        elif gift is None and gift_waiting(work, state):
            bad.append(f"{no} 사은품을 아직 정하지 않음 — 먼저 정한다(지침 §0.1)")
        elif gift and unseen_pair(state, no, gift, picked):
            bad.append(f"{no} 확실한 짝을 아직 사진으로 확인하지 않음 — `{ME} gift-check` 먼저")
        elif gift and not (picked["title"] and picked["thumb"]):
            bad.append(f"{no} 사은품 {gift} 이름·사진을 모름 — {work.path('pick', no)} 에 gift_title·gift_thumb")
        elif gift and not name:
            bad.append(f"{no} 사은품 이름 «{label}» 을 못 씀(1~3단어·16자·모든 단어가 원 상품명 «{picked['title']}» 에 있어야) — "
                       'banner 파일 항목에 gift_label: "<원 상품명의 단어로 수식어+지칭어 2~3단어>" 를 넣어 다시')
        elif not gift and len(points) != 3:
            bad.append(f"{no} 사은품 없음 — 구매 이유 point 3개가 필요함")
        else:
            if gift and picked["opt_count"] >= 2:
                desc = desc[:1] + ["색상·디자인 랜덤"]
            out = work.path("banner", no)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            try:
                if gift:
                    make_banner(titles, out, color, picked["thumb"], name, desc)
                else:
                    make_banner(titles, out, color, points=points)
            except (ThumbError, ValueError, OSError) as exc:
                bad.append(f"{no} 만들지 못함: {exc}")
                continue
            done.append(no)
    sync(work)
    return done, bad


def flow_watch(work: Work, folder: str, limit: int, clock, sleep) -> None:
    """Flow 를 기다리는 동안 — 새 그림이 오면 바로, 안 와도 FLOW_BEAT 초마다 작업 화면에 «Flow 경과 · 그림 받음 n/N»."""
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        raise Halt(EXIT_USAGE, f"{folder} 폴더가 없습니다 — Flow 도구가 그림을 내려받는 폴더를 주세요.")
    began = clock()

    def first(state):
        state["flow_dir"] = folder
        state.setdefault("flow_at", min((s[0] for no, s in state.get("shots", {}).items() if no in state["nos"] and s[0]), default=began))
        shots = state.setdefault("shots", {})
        for no in flow_waiting(state):                  # 한 번에 올린 세트 — 건 시각이 없는 상품은 올린 때부터
            if not (shots.get(no) or [None])[0]:
                shots[no] = [state["flow_at"], None]
    state = work.update(first)
    since, need = state["flow_at"], len(flow_waiting(state)) + len(state.get("arrived") or {})
    until, beat, seen, moved = began + min(max(limit, FLOW_GAP), FLOW_WATCH_MAX), 0.0, -1, began
    with cleaning(work, until - began if flow_waiting(state) else 0):      # 올 그림이 남은 동안만 지운다
        while True:
            state, now = work.load(), clock()
            new = flow_files(state)
            if new or now - beat >= FLOW_BEAT:
                got = len({no for no in state["nos"] if no in (state.get("arrived") or {})} | set(new))
                seen, moved = got, now if got != seen else moved
                sync(work, note=flow_note(int(now - since), need, got, now - moved), wait=5, n=got if got else None, total=need)
                state, beat = work.update(watch_at=now), now
            if state.get("closed") or work.stopped() or now + FLOW_GAP > until:      # 다 와도 세트 끝까지 30초 신호(저장 동안 «끊김» 오탐 방지)
                break
            sleep(FLOW_GAP)
    done = {no for no in state["nos"] if whole_image(work.path("image", no))}
    for no, path in (work.load().get("flow_file") or {}).items():          # 받았는데 image-done 전인 것 — 이 파일로 워터마크 제거
        if no not in done:
            print(f"받음 {no} → {path}")


def flow_note(sec: int, need: int, got: int, still: float) -> str:
    """감시의 세부 한 줄 — 아직 0장이면 경과·예상, 오다가 멈췄으면 [받기] 안내, 그 밖엔 받은 장수(뒤에 n/N 이 붙는다)."""
    clock = f"경과 {sec // 60:02d}:{sec % 60:02d}"
    if not got:
        return f"Flow 생성 중 · {clock} · 예상 약 {-(-need * FLOW_PER // 60)}분"
    if got >= need:
        return f"Flow 받음 · 저장 진행 중 · {clock} ·"
    if still > FLOW_STUCK:
        return f"Flow 일부만 받음 — Flow 탭 [받기] · {clock} ·"
    return f"Flow 그림 받음 · {clock} ·"


# ---- 보여 주기 ----------------------------------------------------------------
def summary(work: Work) -> str:
    nos = work.load().get("nos") or []
    found = scan(work, nos)
    return " · ".join(f"{label} {len(found[k])}/{len(nos)}" for k, label in reversed(KINDS)) \
        + (f"\n!! {work.stopped()}" if work.stopped() else "")


def status_text(work: Work, full: bool = False) -> str:
    """기본은 짧게(한 일 · 이미지 출처 · 실패) — 끝난 세트와 --full 은 상품별 남은 것·걸린 시간까지."""
    state = work.load()
    nos = state.get("nos") or []
    run = work.app("GET", "api/live").get("run") or {}
    run = run if run.get("run_id") == state.get("run_id") else {}
    if run.get("settled") and "settle" not in state.get("times", {}):
        state = work.update(lambda state: note_time(state, "settle", work.clock()))
    ended = state.get("closed") or run.get("state") == "ended"
    found = scan(work, nos)
    engine = engine_count(state, found["image"])
    lines = [summary(work) + f" · 저장 {sum(1 for i in run.get('items') or [] if i.get('saved'))}/{len(nos)}"]
    if engine:
        lines.append(f"이미지 {engine_text(engine)}" + ("  ← 세트 끝 보고에 이 줄을 그대로" if ended else ""))
    fails = [f"{no} {i.get('reason_text') or '저장 실패'}" for i in run.get("items") or [] if i.get("fail") for no in [i.get("item_no")]]
    fails += [f"{'전체' if no == '*' else no} Flow {FLOW_FAIL[f['reason']]}" + (f"({f['note']})" if f.get("note") else "")
              for no, f in (state.get("flow_fail") or {}).items()]
    if fails:
        lines.append("실패: " + " · ".join(fails))
    if not (full or ended):
        return "\n".join(lines)
    if ended:
        lines.append(send_next(work))
        if work.app("GET", "api/pairs/ahead").get("on"):
            lines.append("쉬는 시간에 할 일: 다음 세트의 짝 미리 찾기 — python3 scripts/pair_find.py next --ahead (세트권을 쓰지 않는다)")
    if ended and work.app("GET", "api/update").get("available"):
        lines.append("새 판이 있어요 — 앱에서 [업데이트]를 눌러 주세요(사용자에게 그대로 전한다 · 대신 실행하지 않는다).")
    lines.insert(0, f"세트 {state.get('run_id')} · {state.get('supplier_name') or '공급사 모름'} · 상품 {len(nos)}개 · {work.dir}"
                 + (" · 세트 끝남" if ended else ""))
    for kind, label in reversed(KINDS):
        left = [no for no in nos if no not in found[kind]]
        if found[kind] and left:
            lines.append(f"{label} 남은 것: {', '.join(left)}")
    lines += skip_lines(state)
    gift = state.get("gift")
    if gift:
        lines.append("사은품 후보 " + {"done": "받음", "off": "안 씀", "fail": "못 받음 — 사은품 없이", "wait": "아직 — 다음 명령이 다시 조회"}[gift["status"]]
                     + (f" ({gift['why']})" if gift.get("why") else ""))
    return "\n".join(lines + [times_text(state)])


def send_next(work: Work) -> str:
    """세트가 끝난 지금의 자동 전송 설정 — 시작 때 값으로 짐작하지 않게 여기서 다시 읽는다. 못 읽으면 보내지 않는 쪽."""
    res = work.app("GET", "api/settings")
    on = (res.get("settings") or {}).get("auto_send") if res.get("ok") else None
    if not isinstance(on, bool):
        return "마켓 전송: 설정을 확인하지 못함 — 전송하지 않는다(앱에서 [선택 전송]을 눌러 달라고 전한다)."
    return "마켓 전송: 자동 전송 켜짐 — 이어서 지침 §6.1 로 전송 대기 목록을 보낸다." if on \
        else "마켓 전송: 자동 전송 꺼짐 — 여기서 멈춘다(사용자가 앱에서 [선택 전송])."


def skip_lines(state: dict) -> list[str]:
    """사은품으로 건너뛴 블록 상품 — 작업도 완료 보고도 하지 않는다(미니앱이 제외로 채운다)."""
    return [f"건너뜀(이미 사은품으로 쓰거나 이름에 남의 상표가 든 상품 — 작업·완료 보고 안 함): {' '.join(state['skips'])}"] if state.get("skips") else []


def times_text(state: dict) -> str:
    """단계별 걸린 시간 — 명령이 본 시각만. 겹친 구간은 합치지 않는다."""
    def span(pair):
        a, b = (datetime.fromtimestamp(t, KST).strftime("%H:%M:%S") if t else "기록 없음" for t in pair)
        if pair[0] == pair[1]:
            return a
        sec = round(pair[1] - pair[0]) if pair[0] and pair[1] else None
        return f"{a}~{b}" + (f" · {sec // 60}분 {sec % 60}초" if sec is not None else "")
    times, shots, engine = state.get("times", {}), state.get("shots", {}), state.get("engine", {})
    rows = [f"  {label}  {span(times[k]) if k in times else '기록 없음'}" for k, label in STEPS]
    rows += [f"  이미지 {no} {dict(ENGINES)[engine.get(no, 'unknown')]}  {span(shots[no])}" for no in state.get("nos") or [] if no in shots]
    return "\n".join(["단계별 걸린 시간(시작~끝 · 겹친 구간은 각각 · 명령이 본 시각만)", *rows] + ([] if shots else ["  이미지  기록 없음"]))


PROMPT_TYPE_MAX, PROMPT_SIZE_MAX = 80, 40


def make_photos(work: Work, folder: str) -> str:
    """원본 폴더 → 둘레에 여백을 둔 사본(그리는 쪽이 입력 사진의 구도를 따라가서 본품 둘레가 비게 나온다). 못 만든 것은 원본 그대로 넣는다."""
    from make_thumb_gift import ThumbError, roomy
    to, nos = os.path.dirname(work.path("photos")), work.load().get("nos") or []
    if os.path.realpath(folder) == os.path.realpath(to):
        raise Halt(EXIT_USAGE, "--dir 에는 원본이 있는 폴더를 주세요 — 이 폴더는 이미 여백을 둔 사본입니다.")
    try:
        names = sorted(os.listdir(folder), key=lambda n: ("__" not in n, n))            # 영어 명칭이 붙은 파일이 먼저
    except OSError as exc:
        raise Halt(EXIT_USAGE, f"{folder} 를 열지 못했습니다: {exc}") from None
    done, notes = [], []
    os.makedirs(to, exist_ok=True)
    for name in names:
        m, src = FLOW_FILE.match(name), os.path.join(folder, name)
        no = m.group(1) if m else ""
        if no not in nos or no in done or not whole_image(src):
            continue
        for old in photos_of(work, no):                          # 이름을 바꿔 다시 만들면 앞 사본이 함께 올라가지 않게
            os.remove(old)
        try:
            roomy(src, os.path.join(to, os.path.splitext(name)[0] + ".jpg"))
        except (ThumbError, OSError, ValueError, MemoryError) as exc:
            shutil.copyfile(src, os.path.join(to, name))
            notes.append(f"! {no} 여백을 두지 못해 원본 그대로 넣었습니다({exc})")
        done.append(no)
    left = [no for no in nos if no not in done and not photos_of(work, no)]
    return "\n".join([f"그리기에 넣을 사진 {len(done)}장 — {to} (이 폴더의 사진을 올린다)", *notes]
                     + ([f"원본이 없는 상품: {', '.join(left)} — {folder} 에 받아 두고 다시 실행하거나 원본을 그대로 올린다."] if left else []))


def photos_of(work: Work, no: str) -> list[str]:
    return [p for p in glob.glob(glob.escape(work.path("photos", no)) + "*") if (m := FLOW_FILE.match(os.path.basename(p))) and m.group(1) == no]


def image_prompt(work: Work, no: str, kind: str, size: str = "") -> str:
    """자체 AI 대표이미지 프롬프트 — Flow 도구와 같은 앞 한 줄([PRODUCT TYPE]·[SIZE]) + 냥AI 마켓 원문(미니앱이 받아 준다). 파일 경로."""
    kind, size = " ".join(kind.split()), " ".join(size.split())
    if not kind or len(kind) > PROMPT_TYPE_MAX or not kind.isascii():
        raise Halt(EXIT_USAGE, f"--type 은 상품을 브랜드 없는 영어 일반 명사구로(3~8단어 · {PROMPT_TYPE_MAX}자 이하). 예: \"long wooden shoe horn\"")
    if len(size) > PROMPT_SIZE_MAX or not size.isascii():
        raise Halt(EXIT_USAGE, f"--size 는 영어 단위로 짧게({PROMPT_SIZE_MAX}자 이하). 예: \"55 cm long\" · 없으면 빼세요")
    res = work.app("GET", "api/flow/thumb-prompt")
    body = res.get("content") if res.get("ok") and isinstance(res.get("content"), str) else ""
    if not body.strip():
        raise Halt(EXIT_NETWORK, f"대표이미지 프롬프트를 받지 못했습니다({res.get('code')}: {res.get('error') or ''}) — 같은 명령을 다시 실행하세요.")
    head = f"[PRODUCT TYPE] {kind}." + (f" [SIZE] {size}, keep realistic scale." if size else "")
    path = work.path("prompt", no)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"{head} {body}")
    return path


def name_prompt(work: Work, client=None) -> str:
    """상품명 프롬프트 — 화면에서 고른 것(api/settings name_prompt_id)을 AI 토큰으로 받아 작업 폴더에 둔다. 안 골랐거나 못 받으면 기본 v1.3.
    본문은 파일로만 — 출력에는 경로·제목만(계약 §4)."""
    res = work.app("GET", "api/settings")
    pid = str((res.get("settings") or {}).get("name_prompt_id") or "").strip() if res.get("ok") else ""
    if not pid:
        why = "고른 프롬프트 없음" if res.get("ok") else f"설정을 읽지 못함({res.get('code') or res.get('error') or '?'})"
        return f"상품명 프롬프트: 기본 v1.3 ({why}) — {NAMER_DEFAULT} 를 세트에서 한 번 읽는다."
    try:
        import nyangamo_api_client as api
        prompt = ((client or api.NyangamoClient()).prompt_fetch(pid).get("prompt") or {})
        body = prompt.get("content") if isinstance(prompt.get("content"), str) else ""
        if not body.strip() or str(prompt.get("id") or pid) != pid:
            raise ValueError("받은 본문이 비었습니다")
    except Exception as exc:                     # 못 받으면 세트를 멈추지 않고 기본으로
        why = getattr(exc, "code", "") or type(exc).__name__
        return (f"상품명 프롬프트: 고른 {pid} 를 받지 못해 기본 v1.3 으로 ({why}) — {NAMER_DEFAULT} 를 세트에서 한 번 읽는다."
                " 사용자에게 «고른 상품명 프롬프트를 못 받아 기본으로 했다»고 알린다.")
    path = work.path("namer")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(body)
    title = " ".join(str(prompt.get("title") or "").split())[:60]
    return f"상품명 프롬프트: 고른 «{title or pid}» ({pid}) — {path} 를 세트에서 한 번 읽는다(v1.3 대신 이 원문 그대로)."


def flow_tool_url(app) -> str:
    """냥아모용 Flow 도구 주소 — 서버 관리자 한 곳에서 관리(그 칸이 정본이라 부를 때마다 받는다). 못 받으면 ''."""
    res = app("GET", "api/flow/tool")
    return str(res.get("tool_url") or "") if res.get("ok") else ""


def next_text(work: Work) -> str:
    """start 의 마지막 출력 — 이것만 보고 세트를 돌 수 있게. 순서의 글은 지침(guides/set-next.md)이 정본이고 여기서는 이 세트의 값만 채운다."""
    state, guide = work.load(), next_guide()
    tool = flow_tool_url(work.app) if state.get("use_flow") else ""
    mode = "own" if not state.get("use_flow") else "flow" if tool else "no_tool"
    values = {"tool": tool, "pools": work.path("pools"), "content": work.path("content"), "gifts": work.path("gifts"),
              "image": work.path("image", "<번호>"), "stop": work.path("stop"), "reasons": "|".join(FLOW_FAIL)}

    def fill(text: str) -> str:
        for name, value in values.items():
            text = text.replace("{" + name + "}", value)
        return text
    gift = (state.get("gift") or {}).get("status")
    ready = guide.get("gift_set") if "decided" in state and gift in ("done", "wait") else None      # 시작 전에 짝을 정한 세트
    values["gift"] = fill((ready or guide["gift_" + gift if gift in ("done", "wait") else "gift_none"])[0])
    early = [fill(t) for t in guide["early"]]
    values["early"] = "\n   " + "\n   ".join("- " + t for t in early)
    rows = [fill(t) for t in guide[mode]] + (early if mode != "flow" else []) + [fill(t) for t in guide["end"]]
    return "\n".join([f"세트 준비 끝 · {state['run_id']} · {state.get('supplier_name')} · 상품 {len(state['nos'])}개 · 폴더 {work.dir}",
                      "상품번호: " + " ".join(state["nos"]), *skip_lines(state), "", "다음에 할 일 = guides/set-runbook.md 순서(지침은 실행서가 가리킨 줄만 읽는다)",
                      *[f"{i}. {t}" for i, t in enumerate(rows, 1)], "", *[fill(t) for t in guide["note"]]])


# ---- 명령줄 ------------------------------------------------------------------
def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("start")
    for flag in ("--run", "--dir", "--biz"):
        p.add_argument(flag)
    for flag in ("--scheduled", "--skip-clean", "--new"):
        p.add_argument(flag, action="store_true")
    sub.add_parser("sync")
    sub.add_parser("photos").add_argument("--dir", required=True)
    sub.add_parser("status").add_argument("--full", action="store_true")
    sub.add_parser("names").add_argument("--file", required=True)
    sub.add_parser("name-prompt")
    p = sub.add_parser("banner")
    who = p.add_mutually_exclusive_group(required=True)
    who.add_argument("--item-no")
    who.add_argument("--file")
    for flag in ("--title", "--desc", "--point"):
        p.add_argument(flag, action="append", default=[])
    p.add_argument("--color", default="")
    p.add_argument("--gift-label", default="")
    p.add_argument("--set-dir", default="", help="지난 세트 폴더(배너를 다시 만들 때) — 없으면 지금 세트")
    for name in ("detail-check", "goods", "gift-check"):
        sub.add_parser(name).add_argument("--file")
    p = sub.add_parser("image-prompt")
    p.add_argument("--item-no", required=True)
    p.add_argument("--type", dest="kind", required=True)
    p.add_argument("--size", default="")
    p = sub.add_parser("image")
    p.add_argument("--item-no", required=True)
    p.add_argument("--out")
    p = sub.add_parser("image-done")
    p.add_argument("--item-no", required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--from", dest="engine", choices=("flow", "crop"), default="flow")
    sub.add_parser("flow-start").add_argument("--item-no", required=True)
    p = sub.add_parser("flow-fail")
    who = p.add_mutually_exclusive_group(required=True)
    who.add_argument("--item-no")
    who.add_argument("--all", action="store_true")
    p.add_argument("--reason", required=True, choices=tuple(FLOW_FAIL))
    p.add_argument("--note", default="")
    sub.add_parser("watch").add_argument("--max", type=int, default=240)
    p = sub.add_parser("flow-watch")
    p.add_argument("--dir", required=True)
    p.add_argument("--max", type=int, default=WATCH_MAX)
    return ap


def main(argv=None, app=app_call, clock=time.time, sleep=time.sleep) -> int:
    argv, wrapped = list(sys.argv[1:] if argv is None else argv), []
    if argv[:1] == ["image"] and "--" in argv:           # 감싼 명령의 인자는 해석하지 않는다
        cut = argv.index("--")
        argv, wrapped = argv[:cut], argv[cut + 1:]
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    try:
        return _run(args, wrapped, app, clock, sleep)
    except Halt as exc:
        print(str(exc), file=sys.stderr if exc.code == EXIT_USAGE else sys.stdout)
        return exc.code


def _run(args, wrapped: list[str], app, clock, sleep) -> int:
    if args.cmd != "start":
        _guard()
    if args.cmd == "start":
        work = start(args, app, clock, sleep)
        print(next_text(work))
    elif getattr(args, "set_dir", ""):
        if not os.path.isfile(os.path.join(args.set_dir, LAYOUT["state"])):
            raise Halt(EXIT_USAGE, f"{args.set_dir} 는 세트 폴더가 아닙니다({LAYOUT['state']} 없음).")
        work = Work(args.set_dir, app, clock)
    else:
        work = current(app, clock)
    if work is None:
        raise Halt(EXIT_USAGE, f"시작한 세트가 없습니다 — `{ME} start` 부터.")
    code = EXIT_OK if args.cmd == "start" else _command(work, args, wrapped, clock, sleep)
    if flow_line(work):
        print(flow_line(work))
    return code


def _command(work: Work, args, wrapped: list[str], clock, sleep) -> int:
    if getattr(args, "item_no", None) and args.item_no not in (work.load().get("nos") or []):
        raise Halt(EXIT_USAGE, f"{args.item_no} 는 이 세트 상품이 아닙니다.")
    if args.cmd == "image":
        if not wrapped:
            raise Halt(EXIT_USAGE, "-- 뒤에 이미지 명령을 그대로 적으세요.")
        if work.load().get("use_flow") and not flow_failed(work.load(), args.item_no):
            print(f"Flow 부터 — {args.item_no} 는 Flow 실패 기록이 없어 자체 AI 를 돌리지 않았습니다. Flow 로 만들고, 정말 막혔으면 "
                  f"`{ME} flow-fail --item-no {args.item_no} --reason {'|'.join(FLOW_FAIL)}` 를 남긴 뒤 다시 실행하세요.")
            return EXIT_FLOW
        with cleaning(work, CLEAN_IMAGE):
            code = run_image(work, args.item_no, args.out, wrapped, sleep)
        print(summary(work))
        return code
    if args.cmd == "photos":
        print(make_photos(work, args.dir))
        return EXIT_OK
    if args.cmd == "name-prompt":
        print(name_prompt(work))
        return EXIT_OK
    if args.cmd == "image-prompt":
        path = image_prompt(work, args.item_no, args.kind, args.size)
        print(f"프롬프트 파일: {path} — 이 내용 그대로(앞뒤를 고치지 않는다) 자체 AI 이미지 명령에 넣는다."
              + "".join(f" 입력 사진: {p}" for p in photos_of(work, args.item_no)))
        return EXIT_OK
    if args.cmd in ("detail-check", "goods", "gift-check"):
        reply = None
        if args.file:
            try:
                reply = entries_of(json.loads(sys.stdin.read() if args.file == "-" else _read(args.file)))
            except (OSError, ValueError) as exc:
                raise Halt(EXIT_USAGE, f"판정 파일을 읽지 못했습니다: {exc}") from None
        if args.cmd == "gift-check":
            import pair_check                            # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
            try:
                print(pair_check.sheets(work) if reply is None else pair_check.save(work, reply))
            except (ImportError, OSError) as exc:        # 사진을 못 보면 확실한 짝으로 치지 않는다
                print("\n".join([f"! 사진 확인을 못 해 확실한 짝에서 내립니다({type(exc).__name__})", *pair_check.settle(work, {}, [], list(pair_check.pending(work)))]))
            return EXIT_OK
        if args.cmd == "goods":
            try:
                import goods_box                         # 이 파일을 불러 쓰는 모듈이라 여기서 불러 온다
                print(goods_box.sheets(work) if reply is None else goods_box.save(work, reply))
            except Halt:
                raise
            except Exception as exc:                     # 곁 정리가 세트를 멈추지 않는다 — 상자가 없으면 옮기지 않는다
                print(f"! 본품 자리 적기를 건너뜁니다({type(exc).__name__}: {str(exc)[:120]}) — 그대로 저장하면 됩니다.")
            return EXIT_OK
        speedgo_turn(work)
        try:
            from detail_top import check
            print(check(work, reply))
        except Halt:
            raise
        except Exception as exc:                         # 곁 정리가 세트를 멈추지 않는다 — 판정이 없으면 저장은 원본 그대로
            print(f"! 상단 홍보 확인을 건너뜁니다({type(exc).__name__}: {str(exc)[:120]}) — 상세는 원본 그대로 저장하면 됩니다.")
        return EXIT_OK
    if args.cmd == "image-done":
        if not whole_image(args.file):
            raise Halt(EXIT_USAGE, f"{args.file} 는 없거나 완성된 그림이 아닙니다.")
        add_image(work, args.item_no, args.file, args.engine)
    elif args.cmd == "flow-start":
        work.update(lambda state: shot_time(state, args.item_no, work.clock(), False))
        sync(work)
    elif args.cmd == "flow-fail":
        if not args.note.strip():
            raise Halt(EXIT_USAGE, "--note 에 Flow 가 띄운 문구를 그대로 적어 주세요. 버튼을 못 찾았거나 파일 창이 안 열린 것은 Flow 실패가 아닙니다 — "
                                   "Flow 도구의 [사진 올리기]로 다시 하세요(지침 §4.3).")
        if args.all and args.reason not in FLOW_FAIL_ALL:
            raise Halt(EXIT_USAGE, f"--all 은 계정 전체가 막힌 때({'·'.join(FLOW_FAIL_ALL)})만 씁니다 — 이 사유는 --item-no 로 남기세요.")
        work.update(lambda state: state.setdefault("flow_fail", {}).update(
            {"*" if args.all else args.item_no: {"reason": args.reason, "note": args.note.strip(), "at": work.clock()}}))
        sync(work)
    elif args.cmd == "names":
        try:
            data = json.loads(sys.stdin.read() if args.file == "-" else _read(args.file))
        except (OSError, ValueError) as exc:
            raise Halt(EXIT_USAGE, f"상품명 파일을 읽지 못했습니다: {exc}") from None
        done, bad = add_names(work, data)
        if bad or not done:
            print(f"! 합치지 않은 것: {', '.join(bad) or '읽을 상품명이 없음'}(이 세트 상품이 아니거나 이름이 없음)", file=sys.stderr)
        print(f"상품명 {len(done)}개 합침")
    elif args.cmd == "banner":
        if args.file:
            try:
                specs = entries_of(json.loads(sys.stdin.read() if args.file == "-" else _read(args.file)))
            except (OSError, ValueError) as exc:
                raise Halt(EXIT_USAGE, f"배너 파일을 읽지 못했습니다: {exc}") from None
        else:
            specs = {args.item_no: {"title": args.title, "color": args.color, "desc": args.desc, "points": args.point,
                              "gift_label": args.gift_label}}
        done, bad = make_banners(work, specs)
        if bad or not done:
            print("! 못 만든 배너: " + (" · ".join(bad) or "읽을 항목이 없음"), file=sys.stderr)
        print(f"배너 {len(done)}개 만듦")
        if bad and not done:
            return EXIT_USAGE
    elif args.cmd == "flow-watch":
        flow_watch(work, args.dir, args.max, clock, sleep)
    elif args.cmd == "watch":
        until = clock() + min(args.max, WATCH_MAX) - WATCH_TAIL
        while True:
            sync(work, wait=5)
            if work.load().get("closed") or work.stopped() or clock() + WATCH_GAP > until:
                break
            sleep(WATCH_GAP)
    else:
        sync(work)
    print(status_text(work, args.full) if args.cmd == "status" else summary(work))
    return EXIT_OK


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
