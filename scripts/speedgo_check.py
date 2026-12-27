#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""스피드고 전송 목록에 상품번호로 묻기 — 지금 사업자가 올린 상품이 아직 있는지 확인해 대기열에 알린다(읽기만).

목록을 통째로 읽지 않는다. 앱이 준 번호만 `itemNos=` 로 거른다.
    python3 scripts/speedgo_check.py            # 물을 차례인 번호를 CHUNK 개씩, 시간 예산 안에서
부르는 곳: 이미지를 기다리는 동안 한 번(nyangamo_set.py · 앱이 20시간 안에 물은 것은 빼 준다), 세트를 받기 직전(그 세트의 번호만).

  GET  api/sourcing/queue/check-list?limit=N | ?next=1  → {biz_id, nos, left, control, account} · 꺼져 있으면 {off:true}
  POST api/sourcing/queue/check-put {biz_id, account, asked, complete, control_ok, rows:[{no, markets, flags}]} → {live, gone, kept}

지키는 선
- 물을 번호가 없으면 스피드고에 요청하지 않는다(빈 itemNos 는 거르기가 풀려 전체가 온다). 묻지 않은 번호가 섞여 오면 그 묶음은 버린다.
- «없음»은 여섯 마켓·네 목록을 끝까지 읽고(complete), 있는 상품이 같은 방법으로 나왔을 때(control_ok)만 믿는다.
- 로그인한 도매매 아이디가 앱의 지금 사업자와 다르면 묻지 않는다. 출력에는 개수만 적는다.

종료코드: 0 끝 · 2 사용법 · 3 연결 실패 · 4 로그인·계정 · 5 남음(시간 초과나 못 읽은 마켓)
"""
from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import app_call, take_turn  # noqa: E402
from speedgo_cleanup import MARKETS, MIN_STEP, WORKERS, Cleaner, Deadline, TimeUp, _fan_out, parse_total  # noqa: E402
from speedgo_mybox_delete import _ITEM_RE_A, _ITEM_RE_B, EXIT_AUTH, EXIT_NETWORK, EXIT_OK, EXIT_PARTIAL, EXIT_USAGE, SpeedgoError, login_id, parse_item_nos  # noqa: E402

PAGE = 500                                  # 한 쪽에 받는 줄
CHUNK = PAGE - 1                            # 한 번에 묻는 수 — 확인용 번호 하나를 더해도 한 쪽(주소 길이는 800개까지 됨을 확인)
FLAGS = {"STOPSELL": "stopsell", "PRICE": "price", "SOLDOUT": "soldout"}
DELAY = (0.1, 0.4)
TIME_BUDGET = 200.0


class Unfiltered(SpeedgoError):
    """묻지 않은 번호가 왔다 — 거르기가 풀린 답이라 하나도 믿지 않는다."""


def find(sg: Cleaner, status: str, market: str, nos: list) -> set:
    """nos 가운데 그 마켓·상태 목록에 있는 번호. 줄 수가 총 건수와 다르면 «없음»을 믿을 수 없어 실패로 돌린다."""
    want, found, rows, page, total = set(nos), set(), 0, 0, None
    while total is None or page * PAGE < total:
        if sg.deadline is not None:
            sg.deadline.check(f"{market} 전송 목록 확인 중 시간 초과", MIN_STEP)
        html = sg.send_list(status, market, "", PAGE, page, nos)
        if total is None:
            total = parse_total(html)
            if total is None:
                raise SpeedgoError(EXIT_NETWORK, "총 건수를 읽지 못함")
        got = set(parse_item_nos(html))
        if got - want:
            raise Unfiltered(EXIT_PARTIAL, "묻지 않은 상품이 섞여 옴")
        found |= got
        rows += len(_ITEM_RE_A.findall(html)) + len(_ITEM_RE_B.findall(html))
        page += 1
    if rows != total:
        raise SpeedgoError(EXIT_PARTIAL, f"줄 수가 총 건수와 다름({rows}/{total})")
    return found


def _first_row(sg: Cleaner, workers: int) -> str:
    """확인용 번호가 없을 때 — 전송 목록 맨 앞 상품 하나(없으면 빈 글)."""
    got = _fan_out(sg, {m: (lambda c, m=m: parse_item_nos(c.send_list("SUCCESS", m, "", 10, 0))[:1]) for m in MARKETS}, workers)
    return next((v[0] for v in got.values() if isinstance(v, list) and v), "")


def ask(sg: Cleaner, nos: list, control: str = "", workers: int = WORKERS) -> dict:
    """번호 묶음 하나를 묻는다 → {asked, complete, control_ok, rows, failed}. sg 는 로그인된 상태여야 한다."""
    nos = list(dict.fromkeys(str(n) for n in nos))
    if not nos:
        return {"asked": [], "complete": True, "control_ok": False, "rows": [], "failed": []}
    query = nos + ([control] if control and control not in nos else [])
    markets, flags, failed = {}, {}, []

    def read(jobs: dict, note) -> None:
        got = _fan_out(sg, {key: (lambda c, key=key: find(c, *key, numbers)) for key, numbers in jobs.items()}, workers)
        for (status, market), v in got.items():
            if isinstance(v, Unfiltered):
                raise v
            if isinstance(v, (SpeedgoError, TimeUp)):
                failed.append({"market": market, "status": status, "reason": getattr(v, "message", "") or getattr(v, "detail", "")})
                continue
            for no in v:
                markets.setdefault(no, set()).add(market)
                if note(status):
                    flags.setdefault(no, set()).add(note(status))

    read({("SUCCESS", m): query for m in MARKETS}, lambda s: "")
    rest = [n for n in query if n not in markets]
    if rest and not failed:
        read({(s, m): rest for s in FLAGS for m in MARKETS}, FLAGS.get)
    seen = bool(control) and control in markets
    if not seen and not failed and len(markets) < len(query):      # 확인용이 없거나 그것마저 지워졌다 — 지금 목록에 있는 상품으로 같은 방법을 확인한다
        try:
            first = _first_row(sg, workers)
            seen = bool(first) and any(first in v for v in _fan_out(sg, {m: (lambda c, m=m: find(c, "SUCCESS", m, [first])) for m in MARKETS}, workers).values()
                                       if isinstance(v, set))
        except TimeUp:
            pass
    rows = [{"no": n, "markets": [m for m in MARKETS if m in markets[n]], "flags": sorted(flags.get(n, ()))} for n in nos if n in markets]
    return {"asked": nos, "complete": not failed, "control_ok": seen, "rows": rows, "failed": failed}


class Found(dict):
    whole = True                                     # 모든 마켓을 다 읽었나 — 아니면 «없음»을 믿고 적어 두지 않는다


def on_sale(nos) -> Found:
    """이 번호들 가운데 스피드고 전송 목록에 이미 있는 것 {번호: [마켓]} (읽기만, 20개 5~9초). 판매중지·품절도 목록에 남아 있으면 있는 것이다. 정밀이 세트권을 쓰기 전에 묻는다."""
    sg = Cleaner(delay=DELAY, deadline=Deadline(60))
    sg.ensure_login()
    sg.require_own()
    out = Found()
    for _ in range(2):                               # 한 마켓만 못 읽어도 한 번 더 — «없음»으로 넘어가면 다 만든 뒤에야 빠진다
        got = ask(sg, nos)
        out.update((r["no"], r["markets"]) for r in got["rows"])
        out.whole = got["complete"]
        if out.whole:
            return out
    if not out:
        raise SpeedgoError(EXIT_NETWORK, "전송 목록을 읽지 못함")
    return out


def open_speedgo(account: str, deadline: Deadline, **kw) -> Cleaner:
    """지금 사업자의 도매매 아이디로 로그인된 스피드고 — 다른 계정이면 요청하기 전에 멈춘다."""
    if not account:
        raise SpeedgoError(EXIT_AUTH, "이 사업자에 도매매 아이디가 없어 확인하지 못했습니다.")
    if account.strip().lower() != login_id().lower():
        raise SpeedgoError(EXIT_AUTH, "금고의 도매매 아이디가 앱에서 고른 사업자와 달라 확인하지 않았습니다.")
    sg = Cleaner(delay=DELAY, deadline=deadline, **kw)
    sg.ensure_login()
    sg.require_own()
    return sg


def check(app=app_call, deadline: Deadline | None = None, upcoming: bool = False, workers: int = WORKERS, login=open_speedgo) -> dict:
    """앱이 준 번호를 다 묻거나 시간이 다할 때까지 → {off?, asked, live, gone, kept, left, failed, error?, code}.
    upcoming = 다음 세트로 받을 번호만(이미 올라가 있던 것이 나오면 그 다음 번호도, 세 번까지)."""
    deadline = deadline or Deadline(TIME_BUDGET)
    out = {"asked": 0, "live": 0, "gone": 0, "kept": 0, "left": 0, "failed": [], "code": EXIT_OK}
    done, sg, turns = set(), None, 0
    try:
        while True:
            got = app("GET", "api/sourcing/queue/check-list?" + ("next=1" if upcoming else f"limit={CHUNK}"))
            if got.get("off") or got.get("feature_pending"):
                return dict(out, off=True)
            if not got.get("ok"):
                return dict(out, code=EXIT_NETWORK, error=str(got.get("error") or got.get("code") or "앱이 답하지 않음"))
            nos = [n for n in got.get("nos") or [] if n not in done]
            out["left"] = 0 if upcoming else max(0, int(got.get("left") or 0) - len(done))
            if not nos:                                    # 남은 것은 방금 물었는데 앱이 그대로 둔 것뿐이다
                out["left"] = 0
                return out
            if deadline.exhausted(MIN_STEP):
                return dict(out, code=EXIT_PARTIAL)
            sg = sg or login(got.get("account") or "", deadline)
            res = ask(sg, nos, got.get("control") or "", workers)
            put = app("POST", "api/sourcing/queue/check-put", {"biz_id": got.get("biz_id"), "account": login_id(),
                                                                **{k: res[k] for k in ("asked", "complete", "control_ok", "rows")}})
            if not put.get("ok"):
                return dict(out, code=EXIT_AUTH if str(put.get("code") or "").startswith("BIZ_") else EXIT_NETWORK,
                            error=str(put.get("error") or put.get("code") or "앱에 적지 못함"))
            done.update(nos)
            turns += 1
            out["asked"] += len(nos)
            for k in ("live", "gone", "kept"):
                out[k] += int(put.get(k) or 0)
            if res["failed"]:
                return dict(out, code=EXIT_PARTIAL, failed=res["failed"])
            if upcoming and (not put.get("live") or turns >= 3):
                return out
    except SpeedgoError as exc:
        return dict(out, code=exc.code, error=exc.message)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="스피드고 전송 목록에 상품번호로 묻기(읽기만)")
    ap.add_argument("--time-budget", type=float, default=TIME_BUDGET, metavar="SEC")
    ap.add_argument("--stop-file", action="append", default=[], metavar="FILE", help="이 파일이 생기면 다음 요청 전에 멈춘다")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_USAGE if e.code else EXIT_OK
    if not take_turn():
        out = {"code": EXIT_NETWORK, "error": "다른 스피드고 작업이 도는 중"}
    else:
        out = check(deadline=Deadline(args.time_budget, stop_files=args.stop_file))
    print(json.dumps(out, ensure_ascii=False))
    return out["code"]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
