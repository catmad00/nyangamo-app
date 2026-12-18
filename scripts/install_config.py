#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이 설치본의 설정 — 미니앱 ID·설치 폴더·작업공간을 한 곳에서 읽는다.

    python3 scripts/install_config.py        미니앱 ID 한 줄 출력 → mini-app call "$(python3 scripts/install_config.py)" GET api/load

읽는 순서: 환경변수 → .nyangamo/install.json → install.default.json(있을 때만) → 없으면 오류로 멈춤
    mini_app_id  NYANGAMO_APP_ID      이 사람의 피클에 설치된 미니앱 ID(`mini-app list` 의 id)
    workspace    NYANGAMO_WORKSPACE   mini-app 명령을 부르는 폴더(기본 /workspace, 그 밖이면 설치 폴더의 두 단계 위)
    update_url   NYANGAMO_UPDATE_URL  최신 판 정보 주소
"""
from __future__ import annotations

import contextlib
import json
import os
import sys

INSTALL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE_DIR = os.path.join(INSTALL_DIR, ".nyangamo")       # 설정·업데이트 기록 — app/ 밖이고 배포 묶음에도 없다
RELEASE_FILE = os.path.join(INSTALL_DIR, "release.json")      # 배포 묶음에만 있다
ENV = {"mini_app_id": "NYANGAMO_APP_ID", "workspace": "NYANGAMO_WORKSPACE", "update_url": "NYANGAMO_UPDATE_URL"}


def read_json(path: str) -> dict:
    """없거나 깨졌으면 {}."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: str, data: dict) -> None:
    """옆에 쓰고 바꿔치기 — 도중에 끊겨도 옛 내용이나 새 내용 중 하나가 남는다."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path + ".tmp"):
        os.remove(path + ".tmp")                       # 끊긴 조각이거나 누가 놓아 둔 링크
    with open(path + ".tmp", "x", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(path + ".tmp", path)


def setting(key: str) -> str:
    for value in (os.environ.get(ENV[key]), read_json(state_path("install.json")).get(key),
                  read_json(os.path.join(INSTALL_DIR, "install.default.json")).get(key)):
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def app_id() -> str:
    value = setting("mini_app_id")
    if not value:
        raise SystemExit('이 설치본의 미니앱 ID 를 모릅니다 — `mini-app list` 에서 냥아모의 id 를 찾아 '
                         '.nyangamo/install.json 에 {"mini_app_id": "<id>"} 로 적어 주세요(또는 환경변수 NYANGAMO_APP_ID).')
    return value


def workspace() -> str:
    if setting("workspace"):
        return os.path.abspath(setting("workspace"))
    inside = INSTALL_DIR.replace("\\", "/").startswith("/workspace/")
    return "/workspace" if inside else os.path.dirname(os.path.dirname(INSTALL_DIR))


def _inside(base: str, name: str) -> str:
    """base 안의 경로 — 중간이나 끝이 심볼릭 링크·정션이면 폴더 밖일 수 있어 ValueError."""
    path = os.path.join(base, *name.split("/"))
    if os.path.normcase(os.path.realpath(path)) != os.path.normcase(os.path.join(os.path.realpath(base), *name.split("/"))):
        raise ValueError(f"{name} 이(가) 다른 곳을 가리키는 링크입니다")
    return path


def safe_target(name: str) -> str:
    """설치 폴더 안의 쓸(지울) 경로."""
    return _inside(INSTALL_DIR, name)


def state_path(name: str) -> str:
    """상태 폴더(.nyangamo) 안의 경로 — 폴더 자신이 링크여도 멈춘다."""
    base, folder = os.path.split(STATE_DIR)
    try:
        return _inside(base, f"{folder}/{name}")
    except ValueError as exc:
        raise SystemExit(f"멈춤: {exc} — 설치 폴더 밖을 건드리지 않으려고 아무것도 하지 않았습니다. 링크를 치워 주세요.") from None


def is_release() -> bool:
    """배포 묶음으로 설치한 사본인가 — 개발 저장소에는 release.json 이 없다."""
    return os.path.isfile(RELEASE_FILE)


# ---- 설치 단위 잠금 ------------------------------------------------------------
if os.name == "nt":
    import msvcrt

    def os_lock(fh):
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)

    def os_unlock(fh):
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl

    def os_lock(fh):
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def os_unlock(fh):
        fcntl.flock(fh, fcntl.LOCK_UN)


@contextlib.contextmanager
def install_lock():
    """업데이트와 새 세트 열기가 겹치지 않게 → 잡았는지. 운영체제 잠금이라 잡은 프로세스가 죽으면 저절로 풀린다."""
    path = state_path("lock")
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(path, "a+b") as fh:
        try:
            os_lock(fh)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            os_unlock(fh)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        print(__doc__)
    else:
        print(app_id())
