#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""냥아모 업데이터 — 사용자가 화면의 [업데이트]를 눌렀을 때만 새 판을 받아 확인하고 미니앱까지 바꾼다.

    python3 scripts/nyangamo_update.py check       새 판이 있나(아무것도 바꾸지 않는다)
    python3 scripts/nyangamo_update.py apply       새 판으로 바꾼다 · 끊겼거나 신뢰를 기다리던 업데이트 마무리
    python3 scripts/nyangamo_update.py rollback    직전 정상본으로 되돌린다
        --closed    끝 보고가 없는 세트가 있을 때 — 사용자가 «끝난 세트»라고 확인해 준 뒤에만

- 세트 시작·예약 작업은 업데이트하지 않는다 — 올리면 사용자가 앱에서 «이 미니앱 신뢰하기»를 다시 누를 때까지 앱이 멈추기 때문이다.
- 올린 뒤 앱이 답하지 않으면 «신뢰 대기»다. 되돌리지도 다시 올리지도 않고 사용자가 누르기를 기다린다.
- 스스로 되돌리는 때: 올리기가 실패했거나, 앱이 답은 하는데 판이 다르거나 오류일 때.
- 끊긴 업데이트는 볼 때마다 앱이 실제로 답하는 판으로 다시 판정한다 — 앱이 옛 판이면 파일만 옛 판으로 맞추고 계속한다.
- 바꾸기 전에 기록(.nyangamo/update.json)을 남긴다. 명령이 도중에 끊기면 다음 apply 가 그 기록부터 마무리한다.
- 바꾸는 것은 app/·scripts/ 의 배포 파일뿐 — 가공 데이터(DB·이미지)·guides/·work/·설정은 건드리지 않는다.
- 한 번에 50초 안에 끝난다. 시간이 모자라면 종료코드 14 — 같은 명령을 다시 실행한다.

종료코드: 0 최신이거나 바꿈(개발 사본은 건너뜀) · 2 사용법·되돌릴 판 없음 · 3 확인하지 못해 지금 판으로 계속 · 5 새 판이 실패해 되돌림
          · 6 끝나지 않은 업데이트가 있음(apply 가 이어서) · 7 올렸고 신뢰 대기(정상 — 사용자에게 안내) · 10 새 판 있음(check)
          · 14 작업 중이거나 같은 명령 다시
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import install_config as cfg  # noqa: E402

LATEST_URL = "https://catmad.kr/nyangamo/latest.json"
BUILD_RE = re.compile(r"[0-9a-z][0-9a-z.-]{0,39}")
FILE_RE = re.compile(r"(?:app|scripts)(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]*)+")     # 배포 파일만 — «..»·숨김 파일·절대경로는 안 맞는다
LAST = ("scripts/install_config.py", "scripts/nyangamo_update.py", "release.json")      # 복구할 때 쓰는 파일은 맨 나중에 바꾼다
ZIP_MAX, FILES_MAX, RAW_MAX = 20 << 20, 200, 60 << 20
BUDGET, BACK_NEEDS = 50, 15          # 셸 기본 60초 안 · 되돌리기를 시작하는 데 필요한 초
EXIT_OK, EXIT_USAGE, EXIT_SKIP, EXIT_REVERTED, EXIT_BROKEN, EXIT_TRUST, EXIT_NEW, EXIT_AGAIN = 0, 2, 3, 5, 6, 7, 10, 14
TRUST = "냥아모를 열고 앱 화면 맨 위 «⋯» 메뉴에서 «이 미니앱 신뢰하기»를 눌러 주세요"


class UpdateError(Exception):
    """이 판을 쓸 수 없다 — 아직 아무것도 바꾸지 않았다."""


# ---- 묶음 -------------------------------------------------------------------
def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pack(files: dict[str, bytes], build: str) -> bytes:
    """배포 zip — 같은 내용이면 언제 어디서 만들어도 같은 바이트(시각 고정·압축 없음)."""
    release = {"build": build, "files": {name: sha256(data) for name, data in sorted(files.items())}}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as zf:
        for name, data in sorted({**files, "release.json": json.dumps(release, indent=1).encode()}.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system, info.external_attr = 3, 0o100644 << 16
            zf.writestr(info, data)
    return out.getvalue()


def unpack(raw: bytes, build: str) -> dict[str, bytes]:
    """zip → {경로: 내용}(release.json 포함). 경로·크기·파일별 해시·판 번호가 하나라도 다르면 UpdateError."""
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            infos = zf.infolist()
            names = [i.filename for i in infos]
            if len(infos) > FILES_MAX or sum(i.file_size for i in infos) > RAW_MAX or len(set(names)) != len(names):
                raise UpdateError("묶음이 너무 크거나 이름이 겹칩니다")
            if any(n != "release.json" and not allowed(n) for n in names):
                raise UpdateError("묶음에 허용하지 않는 경로가 있습니다")
            files = {i.filename: zf.read(i) for i in infos}
        release = json.loads(files["release.json"])
        listed = release["files"]
    except (zipfile.BadZipFile, KeyError, TypeError, ValueError, RuntimeError, NotImplementedError) as exc:
        raise UpdateError(f"묶음을 읽지 못했습니다({type(exc).__name__})") from None
    if release.get("build") != build or {n: sha256(d) for n, d in files.items() if n != "release.json"} != listed:
        raise UpdateError("묶음 안의 파일이 목록과 다릅니다")
    return files


def allowed(name: str) -> bool:
    return bool(FILE_RE.fullmatch(name)) and not (name + "/").startswith("app/data/")


def _path(name: str) -> str:
    try:
        return cfg.safe_target(name)
    except ValueError as exc:
        raise UpdateError(str(exc)) from None


def _read(path: str) -> bytes:
    with open(path, "rb") as fh:
        return fh.read()


def _write(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path + ".new"):
        os.remove(path + ".new")                       # 끊긴 조각이거나 누가 놓아 둔 링크
    with open(path + ".new", "xb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(path + ".new", path)


def _version(build: str) -> str:
    return cfg.state_path(f"versions/{build}.zip")


# ---- 업데이트 한 번 --------------------------------------------------------------
class Updater:
    def __init__(self, clock=time.monotonic, sleep=time.sleep):
        self.clock, self.sleep, self.until = clock, sleep, clock() + BUDGET
        self.state_path = cfg.state_path("update.json")
        self.state = cfg.read_json(self.state_path)
        self.build = str(cfg.read_json(cfg.RELEASE_FILE).get("build") or "")

    def left(self) -> float:
        return max(1.0, self.until - self.clock())

    def save(self, **values) -> None:
        self.state.update(values)
        cfg.write_json(self.state_path, self.state)

    # -- 바깥 --
    def fetch(self, url: str, limit: int, timeout: float) -> bytes:
        if not url.startswith("https://"):
            raise UpdateError("https 주소가 아닙니다")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "nyangamo-updater", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=min(timeout, self.left())) as res:
                if not res.geturl().startswith("https://"):
                    raise UpdateError("https 가 아닌 곳으로 넘어갔습니다")
                data = res.read(limit + 1)
        except (OSError, ValueError) as exc:
            raise UpdateError(f"받지 못했습니다({type(exc).__name__})") from None
        if len(data) > limit:
            raise UpdateError("너무 큽니다")
        return data

    def mini_app(self, *args: str) -> dict | None:
        """mini-app 명령 → 응답 JSON. 실패하면 None, 답을 못 봤으면(시간 초과·JSON 아님) {}."""
        try:
            proc = subprocess.run(["mini-app", *args], cwd=cfg.workspace(), capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=min(30, self.left()))
        except subprocess.TimeoutExpired:
            return {}
        except OSError:
            return None
        if proc.returncode:
            return None
        try:
            data = json.loads(proc.stdout)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def app_get(self, path: str) -> dict:
        """미니앱 GET → 본문. 앱이 낸 답이 아니면 {} — 신뢰 전에는 백엔드가 꺼져 있어 여기로 온다."""
        data = (self.mini_app("call", cfg.app_id(), "GET", path) or {}).get("data")
        if not isinstance(data, dict):
            return {}
        body = data.get("body")
        try:
            body = json.loads(body) if isinstance(body, str) else body
        except ValueError:
            body = None
        if isinstance(body, dict) and "ok" in body:
            return body
        return {"ok": False} if data.get("status") == 500 else {}

    def seen(self) -> str:
        data = (self.mini_app("list") or {}).get("data")
        apps = data.get("mini_apps") if isinstance(data, dict) else None
        return next((str(a.get("seen") or "") for a in apps or [] if isinstance(a, dict) and a.get("id") == cfg.app_id()), "")

    # -- 확인 --
    def latest(self) -> dict:
        try:
            info = json.loads(self.fetch(cfg.setting("update_url") or LATEST_URL, 64 << 10, 5))
            ok = BUILD_RE.fullmatch(info["build"]) and re.fullmatch(r"[0-9a-f]{64}", info["sha256"]) and isinstance(info["url"], str)
        except (KeyError, TypeError, ValueError, AttributeError):
            ok = False
        if not ok:
            raise UpdateError("최신 판 정보를 읽지 못했습니다")
        return info

    def busy(self) -> tuple[bool, list[str]]:
        """(도는 중인가, 소식이 끊겼지만 끝 보고가 없는 세트들) — 사용자가 끝났다고 확인한 세트는 뺀다."""
        try:
            import nyangamo_set
            work = nyangamo_set.current()
            state = work.load() if work else {}
        except Exception:          # 도중에 끊긴 업데이트로 스크립트가 섞여 있을 수 있다 — 복구를 막지 않는다
            state = {}
        local = str(state.get("run_id") or "") if not state.get("closed") else ""
        progress = self.app_get("api/schedule").get("progress")
        if not isinstance(progress, dict):
            progress = {}
        elif state.get("reported"):
            local = ""                                           # 보고까지 한 세트는 앱의 기록이 정본
        runs = {str(r) for r in progress.get("open_run_ids") or []} | ({local} if local else set())
        return bool(progress.get("running")), sorted(runs - set(self.state.get("closed_runs") or []))

    # -- 바꾸기 --
    def swap(self, build: str) -> bool:
        """배포 파일을 그 판으로 — 새 판에 없는 옛 배포 파일은 지운다. → 바꾼 것이 있었나."""
        changed, files = False, unpack(_read(_version(build)), build)
        old = cfg.read_json(cfg.RELEASE_FILE).get("files") or {}
        for name in sorted(files, key=lambda n: (LAST.index(n) + 1 if n in LAST else 0, n)):
            if not os.path.isfile(_path(name)) or _read(_path(name)) != files[name]:
                _write(_path(name), files[name])
                changed = True
        for name in set(old) | set(self.state.get("journal", {}).get("names") or []):
            if name not in files and allowed(name) and os.path.isfile(_path(name)):
                os.remove(_path(name))
                changed = True
        return changed

    def deploy(self, build: str) -> int:
        """미니앱에 올린다 → EXIT_OK 새 판이 답함 · EXIT_TRUST 앱이 답하지 않음(신뢰 전 — 명령을 보냈을 때만) · EXIT_BROKEN 올리지 않았거나 다른 판이 답함."""
        seen, sent = self.seen(), None
        if seen:
            self.step(self.state["journal"]["step"], 1)
            index = os.path.relpath(_path("app/index.html"), cfg.workspace()).replace("\\", "/")
            # 받아 온 코드라는 표시 — 사용자가 다시 신뢰를 확인한다. ⛔ 확인을 건너뛰려고 빼지 말 것
            sent = self.mini_app("update", cfg.app_id(), "--file", index, "--seen", seen, "--adds-received")
            if sent and sent.get("ok"):
                self.step(self.state["journal"]["step"], 2)
        for wait in (2, 3, 0) if sent is not None else (0,):
            load = self.app_get("api/load")
            if load.get("build") == build:
                self.save(journal=dict(self.state["journal"], confirmed=build))
                return EXIT_OK
            if wait:
                self.sleep(wait)
        return EXIT_TRUST if seen and not load else EXIT_BROKEN

    def finish(self, build: str, previous: str) -> None:
        self.save(current=build, previous=previous, journal=None)
        self.build = build
        folder = os.path.dirname(_version(build))
        for name in os.listdir(folder):
            if name.endswith(".zip") and name not in (build + ".zip", previous + ".zip"):
                os.remove(os.path.join(folder, name))

    def switch(self, build: str) -> tuple[int, str]:
        """지금 판 → build(받아 둔 zip). 실패하면 지금 판으로 되돌린다.

        기록의 step: swap 파일을 바꾸는 중 → deploy 새 판을 올림 / back 파일을 되돌리는 중 → redeploy 옛 판을 올림.
        sent: 그 단계에서 0 아직 안 올림 · 1 올리는 명령을 실행함(결과 모름) · 2 성공 응답을 받음.
        confirmed: 올린 뒤 앱이 그 판으로 답한 적이 있다 — 그 뒤의 응답이 무엇이든 그 판으로 끝낸다.
        """
        if not self.seen():
            return EXIT_SKIP, "mini-app 에서 이 미니앱을 찾지 못해 업데이트를 건너뜁니다 — 지금 판으로 계속합니다."
        old, names = self.build, list(cfg.read_json(cfg.RELEASE_FILE).get("files") or {})
        have = {n: _read(_path(n)) for n in names if allowed(n) and os.path.isfile(_path(n))}
        _write(_version(old), pack(have, old))             # 되돌릴 것은 «지금 실제로 있는» 파일
        new = list(unpack(_read(_version(build)), build))
        for name in {*names, *new}:
            _path(name)                                    # 링크가 하나라도 있으면 아무것도 바꾸기 전에 멈춘다
        self.save(journal={"to": build, "from": old, "step": "swap", "sent": 0, "names": sorted((set(names) | set(new)) - {"release.json"})})
        try:
            self.swap(build)
            self.step("deploy")
            code = self.deploy(build)
            if code != EXIT_BROKEN:
                return self.settle()
            why = "미니앱에 올리지 못했거나 앱이 새 판으로 답하지 않습니다"
        except (OSError, UpdateError) as exc:
            why = f"파일을 바꾸지 못했습니다({type(exc).__name__})"
        return self.back(why)

    def step(self, name: str, sent: int = 0) -> None:
        self.save(journal=dict(self.state["journal"], step=name, sent=sent))

    def back(self, why: str) -> tuple[int, str]:
        """기록의 from 판으로 되돌린다. 앱이 아직 그 판으로 답하면 파일만 되돌린다 — 다시 올리면 신뢰를 또 물어야 한다."""
        journal = self.state["journal"]
        old = journal["from"]
        touched = journal["sent"] or journal["step"] in ("back", "redeploy")      # 새 판을 올린 적이 있을 수 있다
        upload = bool(touched) and self.app_get("api/load").get("build") != old
        self.step("back" if upload else "swap")
        if upload and self.until - self.clock() < BACK_NEEDS:
            return EXIT_AGAIN, f"{why} — 되돌릴 시간이 모자랍니다. `apply` 를 다시 실행하세요."
        try:
            self.swap(old)
            if upload:
                self.step("redeploy")
            code = self.deploy(old) if upload else EXIT_OK
        except (OSError, UpdateError):
            code = EXIT_BROKEN
        if code == EXIT_BROKEN:
            return EXIT_BROKEN, f"{why}. 직전 판으로 되돌리기도 끝나지 않았습니다 — `apply` 를 다시 실행하면 이어서 합니다."
        if code == EXIT_OK:
            self.finish(old, self.state.get("previous") or "")
            return EXIT_REVERTED, f"{why} — 직전 판({old})으로 되돌렸습니다."
        return EXIT_TRUST, f"{why} — 직전 판({old})을 다시 올렸습니다. {TRUST}."

    def settle(self) -> tuple[int, str]:
        """끝나지 않은 업데이트를 «앱이 지금 답하는 판»으로 다시 판정한다 — 파일만 맞추고, 올리지는 않는다.

        EXIT_OK 올린 판이 떴다 · EXIT_REVERTED 앱이 쓰는 판에 파일을 맞췄다(돌던 명령은 새로 시작해야 한다) · EXIT_TRUST · EXIT_BROKEN.
        """
        journal = self.state["journal"]
        again = journal["step"] in ("back", "redeploy")
        wanted = (journal["from"],) if again else (journal["to"], journal["from"])      # 되돌리는 중이면 앱이 새 판으로 답해도 끝이 아니다
        load = {"build": journal["confirmed"]} if journal.get("confirmed") in wanted else self.app_get("api/load")
        live = load.get("build")
        if not load and not journal["sent"] and not again:
            live = journal["from"]                               # 올린 적이 없다 — 앱은 옛 판 그대로다
        if live in wanted:
            try:
                changed = self.swap(live)
            except (OSError, UpdateError):
                return EXIT_BROKEN, "끊긴 업데이트의 파일을 맞추지 못했습니다 — `python3 scripts/nyangamo_update.py apply` 로 마무리하세요."
            self.finish(live, journal["from"] if live == journal["to"] else self.state.get("previous") or "")
            if changed:
                return EXIT_REVERTED, f"끊긴 업데이트를 정리했습니다 — 앱이 쓰는 판({live})에 파일을 맞췄습니다."
            return EXIT_OK, f"냥아모가 판({live})으로 바뀌었습니다."
        if not load and journal["sent"]:
            return EXIT_TRUST, (f"판({journal['from'] if again else journal['to']})을 올렸고 신뢰를 기다립니다 — {TRUST}"
                                "(눌렀는데도 앱이 열리지 않으면 `python3 scripts/nyangamo_update.py rollback`).")
        return EXIT_BROKEN, "끝나지 않은 업데이트가 있습니다 — `python3 scripts/nyangamo_update.py apply` 로 마무리하세요."

    def recover(self, cmd: str) -> tuple[int, str]:
        """끝나지 않은 업데이트 마무리."""
        journal = self.state["journal"]
        new = journal["step"] == "deploy"
        code, text = self.settle()
        if not self.state["journal"]:                        # 정리가 끝났다
            if cmd == "rollback" and self.build == journal["to"]:
                return self.rollback()
            return (EXIT_OK if cmd == "rollback" else code), text
        if code == EXIT_BROKEN or cmd == "rollback" and new:
            code, text = self.back("요청에 따라" if cmd == "rollback" else "업데이트가 끝나지 않았습니다")
            return (EXIT_OK if cmd == "rollback" and code == EXIT_REVERTED else code), text
        return code, text

    # -- 명령 --
    def check(self) -> tuple[int, str]:
        self.info = self.latest()
        new = self.info["build"]
        if new == self.build:
            return EXIT_OK, f"최신 판입니다({self.build})."
        return EXIT_NEW, f"새 판이 있습니다({self.build} → {new}) — 앱에서 [업데이트]를 눌러 주세요."

    def apply(self) -> tuple[int, str]:
        code, text = self.check()
        if code != EXIT_NEW:
            return code, text
        info = self.info
        raw = self.fetch(info["url"], ZIP_MAX, 15)
        if sha256(raw) != info["sha256"]:
            raise UpdateError("받은 파일의 해시가 다릅니다")
        unpack(raw, info["build"])
        _write(_version(info["build"]), raw)
        return self.switch(info["build"])

    def rollback(self) -> tuple[int, str]:
        previous = self.state.get("previous") or ""
        if not previous or not os.path.isfile(_version(previous)):
            return EXIT_USAGE, "되돌릴 직전 판이 없습니다."
        return self.switch(previous)


def pending(up: Updater | None = None) -> tuple[int, str]:
    """끝나지 않은 업데이트가 있나 — 세트 명령이 일하기 전에 본다(잠금은 부른 쪽이 잡는다). 미니앱에 올리지는 않는다."""
    if not cfg.is_release() or not cfg.read_json(cfg.state_path("update.json")).get("journal"):
        return EXIT_OK, ""
    return (up or Updater()).settle()


def run(cmd: str, up: Updater | None = None, closed: bool = False) -> tuple[int, str]:
    """→ (종료코드, 한 줄). cmd = check · apply · rollback. closed = 끝 보고 없는 세트를 사용자가 끝났다고 확인했다."""
    if not cfg.is_release():
        return EXIT_OK, "개발 저장소 사본이라 업데이터를 건너뜁니다(git 으로 받습니다)."
    with cfg.install_lock() as got:
        if not got:
            return EXIT_AGAIN, "다른 업데이트가 도는 중입니다 — 잠시 뒤 같은 명령을 다시 실행하세요."
        up = up or Updater()
        try:
            if cmd == "check" and up.state.get("journal"):
                return up.settle()
            if not up.build:
                raise UpdateError("release.json 을 읽지 못했습니다")
            if cmd == "check":
                return up.check()
            if up.state.get("journal"):                  # 이 기록이 있는 동안은 세트를 열 수 없다
                return up.recover(cmd)
            running, runs = up.busy()
            if running:
                return EXIT_AGAIN, "세트 작업 중입니다 — 작업이 끝나면 업데이트하세요."
            if runs and closed:                          # 다시 묻지 않는다
                up.save(closed_runs=[*(up.state.get("closed_runs") or []), *runs][-100:])
            elif runs:
                return EXIT_AGAIN, (f"끝났다는 보고가 없는 세트({', '.join(runs)})가 있습니다 — 사용자에게 끝난 세트인지 묻고, "
                                    f"끝났다고 하면 `python3 scripts/nyangamo_update.py {cmd} --closed` 를 실행하세요.")
            return getattr(up, cmd)()
        except UpdateError as exc:
            why = str(exc)
        except OSError as exc:
            why = type(exc).__name__
        return EXIT_SKIP, f"업데이트를 건너뜁니다({why}) — 지금 판({up.build})으로 계속합니다."


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("check", "apply", "rollback"))
    ap.add_argument("--closed", action="store_true")
    args = ap.parse_args(argv)
    code, text = run(args.cmd, closed=args.closed)
    print(text)
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
