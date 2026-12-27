# nyangamo_setup.py — 냥아모 백엔드 조각(자동 작업·맞춤설정·스피드고 처음 세팅·공간 확보·가공 라이브·상태 스냅샷·첫 기동 시드). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

# --------------------------------------------------------------------------
# 자동 작업 — 매일 start_time 부터 1세트씩, rest_min 쉬고, goal_sets 세트 하면 그날 끝
#
# 값은 미니앱 DB 에만 둔다. 예약을 켜는 단추를 누르면 피클이 이 값을 읽어 예약을 만들고 schedule/booked 로 알린다.
# 예약 실행은 매번 GET api/schedule 로 today_done_sets·running 을 보고 돌지 말지 정한다.
# 세트 시작·끝은 POST api/schedule/run 으로 남긴다(수동 [지금 1세트 실행]도 같은 길).
# ⛔ start_time 을 04:30 앞으로 열지 말 것 — 피클 하루 한도가 04:00 에 초기화된다.
# --------------------------------------------------------------------------
SCHEDULE_DEFAULTS = {"enabled": False, "start_time": "05:00", "goal_sets": 5, "rest_min": 30}
SCHEDULE_REST_OLD = 10                # 휴식을 따로 저장한 적 없는 옛 기록의 휴식(그때 기본값) — 기본값을 바꿔도 쓰던 사람의 휴식은 그대로
SCHEDULE_START_MIN = "04:30"
SCHEDULE_GOAL_SETS_MAX = 25          # 화면 GOAL_SETS_MAX 와 같다(1세트 = 대기열 1칸 = 20개)
SCHEDULE_REST_MAX = 180
SCHEDULE_SET_SIZE = 20
SCHEDULE_RUNS_PER_GOAL = 5           # 하루에 시작할 수 있는 세트 = 목표 세트 × 이 값
SCHEDULE_RUN_STALE = 20 * 60         # 마지막 start/beat 뒤 이만큼 소식이 없으면 «도는 중»이 아니다
SCHEDULE_OPEN_DAYS = 7               # 끝 보고 없는 세트를 «열린 세트»로 보는 기간 — 아주 옛 기록이 업데이트를 영원히 막지 않게
LIVE_LOST_AFTER = 15 * 60            # 작업 화면 «신호가 끊겼어요» — 그림이 다 온 뒤 배너·상세·전송값을 만드는 동안은 명령 사이가 3분을 쉽게 넘는다(그동안은 «마지막 소식 N분 전»만) · 위 20분보다 짧게
SCHEDULE_RUN_KEEP = 14 * 86400
SCHEDULE_PRECISE = {"on": False, "start_time": "12:00", "lots": 3, "rest": 0}     # 정밀 예약 — 켜 두면 확인 없이 전송까지 한다(nyangamo_precise_auto.py) · lots = 하루 목표 세트(상품 3개 = 1세트) · rest = 세트 사이 쉬는 분
SCHEDULE_PRECISE_KEEP = {"agreed": False}         # 켜면 무엇을 하는지 한 번 보고 동의했나
BOOK_WAIT = 600                      # 보낸 뒤 이만큼(초) 등록 소식이 없으면 «등록 안 됨»
SCHEDULE_LOTS_MAX = 5
TIME_HHMM_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
RUN_ID_RE = re.compile(r"^[A-Za-z0-9_.:\-]{1,40}$")


def _start_time_ok(text):
    return bool(TIME_HHMM_RE.match(text or "")) and text >= SCHEDULE_START_MIN


def _schedule_summary(view):
    """«매일 05:00부터 1세트씩 · 10분 쉬고 · 3세트 하면 그날 끝» — 꺼져 있으면 앞에 «꺼짐 · »."""
    rest = int(view["rest_min"])
    text = "매일 %s부터 1세트씩 · %s · %d세트 하면 그날 끝" % (
        view["start_time"], ("%d분 쉬고" % rest) if rest else "쉬지 않고", int(view["goal_sets"]))
    return text if view["enabled"] else "꺼짐 · " + text


def schedule_view(row):
    """저장값 → 화면·피클이 읽는 모양. 옛 판 레코드(mode·times·interval_min)는 여기서 환산한다."""
    view = {"enabled": False, "start_time": SCHEDULE_DEFAULTS["start_time"],
            "goal_sets": SCHEDULE_DEFAULTS["goal_sets"], "rest_min": SCHEDULE_DEFAULTS["rest_min"],
            "stored": False, "updated_at": 0}
    if row is not None:
        keys = row.keys()
        view["enabled"] = bool(row["enabled"])
        view["rest_min"] = SCHEDULE_REST_OLD
        view["updated_at"] = int(row["updated_at"] or 0)
        start = _text(row["start_time"], 5).strip() if "start_time" in keys else ""
        if not _start_time_ok(start):
            # 옛 판: 첫 회차 시각 — 04:30 앞이면 기본 05:00
            times = _json(row["times"]) if "times" in keys else None
            first = times[0] if isinstance(times, list) and times and isinstance(times[0], str) else ""
            start = first if _start_time_ok(first) else SCHEDULE_DEFAULTS["start_time"]
        view["start_time"] = start
        goal = int(row["goal_sets"] or 0) if "goal_sets" in keys else 0
        if 1 <= goal <= SCHEDULE_GOAL_SETS_MAX:
            view["goal_sets"] = goal
            view["stored"] = True          # 새 판으로 한 번이라도 저장했다(화면의 옛 값 이관 판정)
        elif (view["enabled"] and "mode" in keys
              and _text(row["mode"], 12).strip().lower() != "interval"):
            # 옛 판 «매일 시각» 을 켜 둔 사람 = 하루 회차 수만큼 돌았다 — 갑자기 5세트로 늘리지 않는다
            times = _json(row["times"]) if "times" in keys else None
            count = len([t for t in times if isinstance(t, str) and TIME_HHMM_RE.match(t)]) \
                if isinstance(times, list) else 0
            if 1 <= count <= SCHEDULE_GOAL_SETS_MAX:
                view["goal_sets"] = count
        rest = int(row["rest_min"]) if "rest_min" in keys and row["rest_min"] is not None else -1
        if 0 <= rest <= SCHEDULE_REST_MAX:
            view["rest_min"] = rest
        elif "mode" in keys and _text(row["mode"], 12).strip().lower() == "interval":
            # 옛 판 «간격» 모드의 간격 = 회차 사이 쉬는 시간
            old = int(row["interval_min"] or 0)
            if 0 <= old <= SCHEDULE_REST_MAX:
                view["rest_min"] = old
    view["goal_items"] = view["goal_sets"] * SCHEDULE_SET_SIZE
    view["summary"] = _schedule_summary(view)
    return view


def _booking(conn, x_user, row):
    """피클에 걸린 예약 — 피클이 걸고 나서 알린 것만 믿는다. 옛 판이 남긴 값은 그 시각에 저절로 돈 날이 이틀 있어야 믿는다."""
    saved = (_json(row["booking"]) if row is not None else None) or {}
    old = _text(row["registered"], 20)[:5] if row is not None and "basic" not in saved else ""
    if _start_time_ok(old):
        days = conn.execute("SELECT COUNT(DISTINCT ymd) AS n FROM schedule_runs WHERE x_user=? AND (started_at + 32400) % 86400 BETWEEN ? AND ?",
                            (x_user, _hhmm(old) * 60, _hhmm(old) * 60 + 900)).fetchone()["n"]
        saved = {**saved, "basic": {"at": old if days >= 2 else "", "old": days < 2}}
    return saved


def _book_state(on, start, b):
    """off · on(그 시각으로 걸려 있다) · wait(보냈고 소식을 기다린다) · late · fail(까닭 있음) · check(옛 판에서 켰는데 걸렸는지 모른다) · ask(보낸 적이 없다)"""
    if not on:
        return "off"
    if b.get("at") == start:
        return "on"
    if b.get("why"):
        return "fail"
    if b.get("asked"):
        return "wait" if now() - b["asked"] < BOOK_WAIT else "late"
    return "check" if b.get("old") else "ask"


def _book_view(conn, x_user, row, view, plan=None):
    saved, own = _booking(conn, x_user, row), book_biz(conn, x_user)
    out = {}
    for key, on, start in (("basic", view["enabled"], view["start_time"]), *((("precise", plan["on"], plan["start_time"]),) if plan else ())):
        b = saved.get(key) or {}
        out[key] = {"state": _book_state(on, start, b), "at": b.get("at") or "", "why": b.get("why") or "", "biz": own.get(key, {}).get("name", "")}
    return out


def _precise_plan_view(row):
    """정밀 예약 — 기본 예약과 함께 둘 수 있고, 시간이 겹치면 기본 세트가 끝난 뒤 이어진다(피클은 한 번에 하나만 한다)."""
    saved = (_json(row["precise"]) if row is not None and "precise" in row.keys() else None) or {}
    base = {**SCHEDULE_PRECISE, **SCHEDULE_PRECISE_KEEP}
    out = {**base, **{k: saved[k] for k in base if k in saved}}
    lock = "준비 중" if PRECISE_LOCK.get("save") or PRECISE_LOCK.get("market") else ""       # 저장·전송이 잠겨 있으면 예약은 끝까지 갈 수 없다
    if lock:                                  # 켜도 돌지 않는 예약을 켜진 것으로 보이지 않는다
        out.update(on=False)
    return dict(out, lots_max=SCHEDULE_LOTS_MAX, lock=lock)


def _precise_plan_error(new):
    """보낸 정밀 예약 값의 오류 글 | ''."""
    if not isinstance(new, dict) or not new or set(new) - set(SCHEDULE_PRECISE):
        return "정밀 예약 값을 읽지 못했습니다."
    if not isinstance(new.get("on", True), bool):
        return "정밀 예약 값을 읽지 못했습니다."
    if new.get("on") and (PRECISE_LOCK.get("save") or PRECISE_LOCK.get("market")):
        return "정밀 예약은 아직 준비 중이에요."
    if not _start_time_ok(new.get("start_time", "09:00")):
        return "시작 시각은 04:30 이후로 정해 주세요."
    if _int_or_none(new.get("lots", 1)) not in range(1, SCHEDULE_LOTS_MAX + 1):
        return "하루 목표는 1~%d세트입니다." % SCHEDULE_LOTS_MAX
    if _int_or_none(new.get("rest", 30)) not in range(0, SCHEDULE_REST_MAX + 1):
        return "세트 사이 쉬는 시간은 0~%d분입니다." % SCHEDULE_REST_MAX
    return ""


# 하루 띠 — 두 예약의 길이·겹침·빈 시간. 분은 그날 0시부터 세고, 작업일이 끝나는 다음 날 04:00 은 28:00 이다(화면 띠는 24:00 을 넘는 만큼 왼쪽 끝에 잇는다).
SCHEDULE_DAY_END = 28 * 60
SCHEDULE_SET_MIN = 45                # 기록이 없을 때 세트 하나 — 20개 세트를 돌려 본 어림(하루 최대 세트도 이 값으로 정해 왔다)
SCHEDULE_LOT_MIN = 60                # 기록이 없을 때 정밀 세트 하나 — 아직 끝까지 재 본 기록이 없어 넉넉히 상품마다 20분 × 3
SCHEDULE_LOT_ITEMS = 3


def _hhmm(text):
    return int(text[:2]) * 60 + int(text[3:])


def _hhmm_text(m):
    return "%02d:%02d" % (m // 60 % 24, m % 60)


def _up5(sec):
    return max(5, -(-int(sec) // 300) * 5)


def _set_minutes(conn, x_user):
    """세트 하나(20개)의 평균 분 — 끝난 세트 기록에서. 중단한 세트·자투리·네 시간 넘게 열려 있던 것(중간에 멈춰 있던 세트)은 뺀다. (분, 잰 세트 수)"""
    rows = conn.execute("SELECT ended_at - started_at AS sec, done_items AS n FROM schedule_runs WHERE x_user=? AND ended_at>started_at AND stop_at=0"
                        " AND done_items>=10 AND ended_at - started_at BETWEEN 300 AND 14400 ORDER BY started_at DESC LIMIT 20", (x_user,)).fetchall()
    return (_up5(sum(r["sec"] for r in rows) * SCHEDULE_SET_SIZE / sum(r["n"] for r in rows)), len(rows)) if rows else (SCHEDULE_SET_MIN, 0)


def _lot_minutes(conn, x_user):
    """정밀 세트 하나(상품 3개)의 평균 분 — 만들기로 한 것마다 잰 시간이 다 있을 때만 기록을 쓴다. (분, 잰 상품 수)"""
    prefs, times = _precise_prefs(conn, x_user), _precise_times(conn, x_user)
    took = [times.get(p) or (times.get("circle") if p == "photo" else None) for p in ["cands"] + [p for p in PRECISE_MAKES if prefs.get(p, True)]]
    if not all(took):
        return SCHEDULE_LOT_MIN, 0
    return _up5(sum(sum(t) / len(t) for t in took) * SCHEDULE_LOT_ITEMS), min(len(t) for t in took)


def _day_length(one, count, rest=0):
    return one * count + rest * (count - 1)


def _day_free(length, busy, want):
    """want(분)에서 가장 가까운 빈 시작 시각 | ''. busy = 다른 예약의 (시작, 끝) | None."""
    ok = [m for m in range(_hhmm(SCHEDULE_START_MIN), 24 * 60, 5)
          if m + length <= SCHEDULE_DAY_END and not (busy and m < busy[1] and busy[0] < m + length)]
    return _hhmm_text(min(ok, key=lambda m: (abs(m - want), m))) if ok else ""


def schedule_day(conn, x_user, view, plan):
    """화면의 띠와 저장할 때의 겹침 검사가 같이 쓰는 값 — 모드마다 {start, one(하나 걸리는 분), n(잰 수), count, rest, length, on, free(겹칠 때 가장 가까운 빈 시각)}."""
    one, n = _set_minutes(conn, x_user)
    out = {"basic": {"on": bool(view["enabled"]), "start": _hhmm(view["start_time"]), "one": one, "n": n, "count": int(view["goal_sets"]), "rest": int(view["rest_min"])}}
    if PRECISE_SHOW:
        one, n = _lot_minutes(conn, x_user)
        out["precise"] = {"on": bool(plan["on"]), "start": _hhmm(plan["start_time"]), "one": one, "n": n, "count": int(plan["lots"]), "rest": int(plan["rest"])}
    for d in out.values():
        d["length"] = _day_length(d["one"], d["count"], d["rest"])
    for key, d in out.items():
        other = out.get("precise" if key == "basic" else "basic")
        busy = (other["start"], other["start"] + other["length"]) if other and other["on"] else None
        d["clash"] = bool(busy and d["start"] < busy[1] and busy[0] < d["start"] + d["length"])
        d["free"] = _day_free(d["length"], busy, d["start"]) if d["clash"] else ""
    return out


def _day_refuse(day, key):
    """key 예약을 그 자리에 둘 수 없는 까닭 | ''."""
    d = day[key]
    if not (d["on"] and d["clash"]):
        return ""
    name = "정밀" if key == "basic" else "기본"
    return "그 시간에는 %s 예약이 있어요. %s" % (name, "가장 가까운 빈 시간은 %s이에요." % d["free"] if d["free"] else "빈 시간이 없어요 — 양을 줄여 주세요.")


def schedule_progress(conn, x_user, view=None):
    """오늘(KST) 가공한 상품 수·지금 도는 중인지.

    «오늘» = 작업일(KST 04:00 경계). 목표는 상품 수(goal_sets × 20)로 잰다 — 공급사마다 블록 크기가 달라 세트 수로 세면
    일찍 끝나거나 끝없이 돈다. today_done_sets = 그 상품 수 ÷ 20(버림)이라 «goal_sets 에 닿음» = «목표 상품 수에 닿음».
    도는 중 = 끝 보고 없는 세트의 마지막 start/beat 가 SCHEDULE_RUN_STALE 안에 있다.
    """
    ymd = workday_kst()
    ts = now()
    runs = conn.execute("SELECT started_at, ended_at, stop_at, done_items, results FROM schedule_runs WHERE x_user=? AND ymd=?"
                        " ORDER BY started_at, rowid", (x_user, ymd)).fetchall()
    ended = sorted((r for r in runs if r["ended_at"] and r["done_items"]), key=lambda r: r["ended_at"])
    counts = [SCHEDULE_SET_SIZE if r["done_items"] < 0 else r["done_items"] for r in ended]      # 개수를 안 보낸 옛 보고 = 꽉 찬 세트
    items = sum(counts)
    if not any(r["done_items"] >= 0 for r in runs):      # 개수를 아는 세트가 있으면 세트 수(작은 블록도 1)로 부풀리지 않는다
        cached = conn.execute("SELECT payload FROM runs_cache WHERE x_user=? AND ymd=?", (x_user, ymd)).fetchone()
        payload = _json(cached["payload"]) if cached is not None else None
        totals = payload.get("totals") if isinstance(payload, dict) else None
        if isinstance(totals, dict):
            items = max(items, int(_num(totals.get("sets")) or 0) * SCHEDULE_SET_SIZE)
    open_row = conn.execute(
        "SELECT run_id, started_at, MAX(started_at, beat_at) AS seen FROM schedule_runs"
        " WHERE x_user=? AND ended_at=0 AND MAX(started_at, beat_at)>?"
        " ORDER BY seen DESC LIMIT 1", (x_user, ts - SCHEDULE_RUN_STALE)).fetchone()
    unfinished = conn.execute("SELECT run_id FROM schedule_runs WHERE x_user=? AND ended_at=0 AND MAX(started_at, beat_at)>?"
                              " ORDER BY started_at, rowid", (x_user, ts - SCHEDULE_OPEN_DAYS * 86400)).fetchall()
    last_end = ended[-1]["ended_at"] if ended else 0
    running = open_row is not None
    # 멈춤 = 오늘 마지막 세트에 [중단하기]를 눌렀다 — 이어 돌던 남은 세트는 시작하지 않는다(새로 시작하면 풀린다)
    stopped = bool(runs and runs[-1]["stop_at"])
    next_at, resting, capped = 0, False, False
    if view is not None:
        capped = len(runs) >= int(view["goal_sets"]) * SCHEDULE_RUNS_PER_GOAL      # 실패·자투리 블록으로 끝없이 돌지 않게
        # 쉬는 중 = 누적 상품 20개를 넘긴 세트 뒤 rest_min — 작은 블록마다 쉬지 않는다. 그동안 다른 실행이 끼어들지 않게 건너뜀 조건에 넣는다
        full = bool(counts) and items // SCHEDULE_SET_SIZE > (items - counts[-1]) // SCHEDULE_SET_SIZE
        if full and not running and not stopped and not capped and items < int(view["goal_sets"]) * SCHEDULE_SET_SIZE:
            next_at = int(last_end) + int(view["rest_min"]) * 60
            resting = next_at > ts
    starts, made = [], 0                 # 세트(상품 20개)마다 처음 시작한 때 — 작은 블록 여럿이 한 세트일 수 있다. 끝에 만드는 중인 세트가 붙는다
    for r, n in zip(ended, counts):
        made += n
        starts += [r["started_at"]] * ((made - 1) // SCHEDULE_SET_SIZE + 1 - len(starts))
    if running and len(starts) <= items // SCHEDULE_SET_SIZE:
        starts.append(open_row["started_at"])
    told = [v for r in runs for v in (_json(r["results"]) or {}).values() if isinstance(v, list) and v]     # queue/finish 의 상품별 결과
    return {"date": ymd, "today_done_sets": items // SCHEDULE_SET_SIZE, "today_done_items": items, "today_starts": starts,
            "today_made_sets": max(len(ended), items // SCHEDULE_SET_SIZE),      # 화면의 세트 수 = GET api/today/sets 의 줄 수(상류 집계만 있는 옛 기록이면 그 세트 수)
            "today_ban": sum(1 for v in told if len(v) > 1 and v[1] == "banned"),
            "today_failed": sum(1 for v in told if v[0] == "failed"),
            "today_runs": len(runs), "capped": capped,
            "running": running, "resting": resting, "stopped": stopped, "next_at": next_at if resting else 0,
            "running_run_id": open_row["run_id"] if open_row is not None else None,
            # 끝 보고가 없는 세트 전부(소식이 끊겼어도) — 업데이터가 도는 세트 밑에서 파일을 바꾸지 않게
            "open_run_ids": [r["run_id"] for r in unfinished],
            "last_end_at": int(last_end)}


def _schedule_body(conn, x_user, row):
    view = schedule_view(row)
    prog = schedule_progress(conn, x_user, view)
    view.update(today_done_sets=prog["today_done_sets"], today_done_items=prog["today_done_items"], today_starts=prog["today_starts"], today_made_sets=prog["today_made_sets"],
                today_ban=prog["today_ban"], today_failed=prog["today_failed"],
                capped=prog["capped"], stopped=prog["stopped"], running=prog["running"],
                resting=prog["resting"], next_at=prog["next_at"])
    if PRECISE_SHOW:
        basic = prog["running"] or prog["resting"]
        view["precise"] = dict(_precise_plan_view(row), wait="기본 세트가 끝나면 이어서 해요" if basic else "", **auto_today(conn, x_user))
        view["pane"] = _today_pane(conn, x_user)
    view["day"] = schedule_day(conn, x_user, view, view.get("precise"))
    view["book"] = _book_view(conn, x_user, row, view, view.get("precise"))
    return view, prog


def _today_pane(conn, x_user):
    """«오늘 작업»에서 마지막에 고른 쪽과, 다른 예약과 겹쳐 아직 저장하지 못한 값 {side, draft: {basic?, precise?}}.
    예약 표에 두지 않는다 — 고르기만 해도 예약 줄이 새로 생기면 저장한 적 없는 회원의 기본값이 바뀐다."""
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("today_pane:" + x_user,)).fetchone()
    got = (_json(row["v"]) if row else None) or {}
    return {"side": got.get("side") or "basic", "draft": got.get("draft") or {}}


def _today_pane_error(new):
    if not isinstance(new, dict) or new.get("side") not in ("basic", "precise") or not isinstance(new.get("draft"), dict) or set(new["draft"]) - {"basic", "precise"}:
        return "보낸 내용을 읽지 못했습니다."
    for key, v in new["draft"].items():
        top = SCHEDULE_LOTS_MAX if key == "precise" else SCHEDULE_GOAL_SETS_MAX
        if not isinstance(v, dict) or not _start_time_ok(_text(v.get("start_time"), 5)) or _int_or_none(v.get("sets")) not in range(1, top + 1) \
                or _int_or_none(v.get("rest")) not in range(0, SCHEDULE_REST_MAX + 1):
            return "보낸 내용을 읽지 못했습니다."
    return ""


@app.post("/api/schedule/pane")
def schedule_pane():
    """화면이 고른 쪽만 남긴다 — 예약·세트권은 건드리지 않는다."""
    data = request.get_json(silent=True)
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    err = _today_pane_error(data)
    if err:
        return jsonify(ok=False, code="BAD_REQUEST", error=err), 400
    pane = {"side": data["side"], "draft": {k: {"start_time": v["start_time"], "sets": int(v["sets"]), "rest": int(v["rest"])} for k, v in data["draft"].items()}}
    conn = db()
    try:
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("today_pane:" + x_user, json.dumps(pane), now()))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


@app.get("/api/schedule")
def schedule_get():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        view, prog = _schedule_body(conn, x_user, row)
        # 예약을 반영하는 쪽(피클·뮤즈)이 «Google Flow 사용» 도 같은 응답에서 읽게 같이 준다.
        return jsonify(ok=True, schedule=view, progress=prog,
                       today_done_sets=prog["today_done_sets"], running=prog["running"],
                       settings=settings_view(_settings_row(conn, x_user)),
                       cleanup=cleanup_summary(_cleanup_row(conn, x_user)),     # 세트 전 공간 확보
                       defaults=dict(SCHEDULE_DEFAULTS))
    finally:
        conn.close()


def _schedule_fields(data, current):
    """보낸 필드만 검사해 current 위에 덮는다 — (값, 오류문) 중 하나."""
    out = dict(current)
    if "enabled" in data:
        out["enabled"] = bool(data.get("enabled"))
    if "start_time" in data:
        start = _text(data.get("start_time"), 5).strip()
        if not TIME_HHMM_RE.match(start):
            return None, "시작 시각은 HH:MM 형식으로 넣어 주세요."
        if start < SCHEDULE_START_MIN:
            return None, "시작 시각은 04:30 이후로 정해 주세요(피클 하루 한도가 04:00 에 초기화됩니다)."
        out["start_time"] = start
    if "goal_sets" in data:
        goal = _int_or_none(data.get("goal_sets"))
        if goal is None or not (1 <= goal <= SCHEDULE_GOAL_SETS_MAX):
            return None, "하루 목표는 1~%d세트입니다." % SCHEDULE_GOAL_SETS_MAX
        out["goal_sets"] = goal
    if "rest_min" in data:
        rest = _int_or_none(data.get("rest_min"))
        if rest is None or not (0 <= rest <= SCHEDULE_REST_MAX):
            return None, "세트 간 휴식은 0~%d분입니다." % SCHEDULE_REST_MAX
        out["rest_min"] = rest
    return out, None


def _schedule_write(conn, x_user, view, updated):
    conn.execute(
        "INSERT INTO loop_schedule(x_user, enabled, start_time, goal_sets, rest_min, updated_at)"
        " VALUES(?,?,?,?,?,?)"
        " ON CONFLICT(x_user) DO UPDATE SET enabled=excluded.enabled, start_time=excluded.start_time,"
        " goal_sets=excluded.goal_sets, rest_min=excluded.rest_min, updated_at=excluded.updated_at",
        (x_user, 1 if view["enabled"] else 0, view["start_time"], int(view["goal_sets"]),
         int(view["rest_min"]), updated))


@app.post("/api/schedule")
def schedule_save():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        view, err = _schedule_fields(data, schedule_view(row))
        if err:
            # field — 화면이 어느 칸에 오류를 표시할지(start_time · goal_sets · rest_min)
            field = ("start_time" if "시작 시각" in err else "goal_sets" if "하루 목표" in err
                     else "rest_min" if "휴식" in err else None)
            return jsonify(ok=False, code="BAD_REQUEST", error=err, field=field), 400
        plan, asked, was = _precise_plan_view(row), [], _books_on(conn, x_user)
        if {"start_time", "goal_sets", "rest_min"} & set(data) or data.get("enabled") is True:
            asked.append("basic")
        if PRECISE_SHOW and "precise" in data:
            err = _precise_plan_error(data["precise"])
            if err:
                return jsonify(ok=False, code="BAD_REQUEST", error=err, field="precise"), 400
            plan.update(data["precise"])
            plan.update(lots=int(plan["lots"]), rest=int(plan["rest"]), agreed=plan["agreed"] or plan["on"])
            if {"start_time", "lots", "rest"} & set(data["precise"]) or data["precise"].get("on") is True:
                asked.append("precise")
        day = schedule_day(conn, x_user, view, plan)
        for key in asked:                       # 두 예약은 같은 시간에 둘 수 없다 — 시간을 바꾸거나 켤 때만 본다(끄기·등록은 막지 않는다)
            err = _day_refuse(day, key)
            if err:
                return jsonify(ok=False, code="TIME_TAKEN", error=err, field="start_time" if key == "basic" else "precise", mode=key, free=day[key]["free"]), 409
        _schedule_write(conn, x_user, view, now())
        if PRECISE_SHOW:
            conn.execute("UPDATE loop_schedule SET precise=? WHERE x_user=?", (json.dumps({k: plan[k] for k in (*SCHEDULE_PRECISE, *SCHEDULE_PRECISE_KEEP)}), x_user))
        own = book_biz(conn, x_user)
        if own and any(k not in was or k not in _books_on(conn, x_user) for k in own):      # 끈 예약의 주인은 잊는다 — 다시 켜면 대표의 것이다
            book_biz_save(conn, x_user, {k: b for k, b in own.items() if k in was and k in _books_on(conn, x_user)})
        if data.get("send") in ("basic", "precise"):      # 회원이 피클에 보내는 단추를 눌렀다 — 걸렸는지는 피클이 schedule/booked 로 알린다
            saved = _booking(conn, x_user, conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone())
            saved[data["send"]] = {"at": (saved.get(data["send"]) or {}).get("at") or "", "asked": now()}
            _booking_save(conn, x_user, saved)
        conn.commit()
        saved = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        view, prog = _schedule_body(conn, x_user, saved)
        return jsonify(ok=True, schedule=view, progress=prog,
                       today_done_sets=prog["today_done_sets"], running=prog["running"])
    finally:
        conn.close()


def _booking_save(conn, x_user, saved):
    saved = {k: b for k, b in saved.items() if not b.get("old")}
    conn.execute("UPDATE loop_schedule SET booking=? WHERE x_user=?", (json.dumps(saved, ensure_ascii=False), x_user))


@app.post("/api/schedule/booked")
def schedule_booked():
    """피클만 — 예약을 실제로 건 뒤 {basic?: "HH:MM", precise?: "HH:MM"}, 못 걸었으면 {fail: 까닭}. 화면은 이 소식이 온 예약만 켜짐으로 보인다."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user or not via_token:
            return jsonify(ok=False, code="FORBIDDEN", error="피클만 할 수 있습니다."), 403
        row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        done, why = {k: data[k] for k in ("basic", "precise") if k in data}, _text(data.get("fail"), 120).strip()
        if row is None or not (done or why) or not all(isinstance(t, str) and _start_time_ok(t) for t in done.values()):
            return jsonify(ok=False, code="BAD_REQUEST", error="건 예약의 시각(HH:MM)이나 못 건 까닭이 필요합니다."), 400
        saved, view = _booking(conn, x_user, row), _schedule_body(conn, x_user, row)[0]
        for key, at in done.items():
            saved[key] = {"at": at}
        for key in [k for k, b in view["book"].items() if why and k not in done and b["state"] not in ("off", "on")]:
            saved[key] = {"at": (saved.get(key) or {}).get("at") or "", "why": why}
        _booking_save(conn, x_user, saved)
        conn.commit()
        view, _prog = _schedule_body(conn, x_user, conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone())
        return jsonify(ok=True, book=view["book"])
    finally:
        conn.close()


def run_begin(conn, x_user, run_id):
    """세트 기록을 연다(있으면 그대로) — 시작 보고, 또는 시작 보고 없이 블록부터 받은 때."""
    ts = now()
    if conn.execute("INSERT OR IGNORE INTO schedule_runs(x_user, run_id, ymd, started_at, ended_at) VALUES(?,?,?,?,0)",
                    (x_user, run_id, workday_kst(ts), ts)).rowcount:
        if PRECISE_SHOW:
            _precise_note(conn, x_user, "next", "")   # «정밀 끝나면 기본» 예약이 이루어졌다
        conn.commit()                                 # 라이브 신호가 실패해도 세트 기록은 남게 먼저
        live_record_quiet(conn, x_user, "queue")      # 새 세트 → 라이브 라인을 대기열부터


def run_close(conn, x_user, run_id, done_items=None):
    """세트를 끝낸다(한 번만) — 끝 보고, 또는 서버가 이미 아는 끝(정산 완료·블록 반납)."""
    closed = conn.execute("UPDATE schedule_runs SET ended_at=? WHERE x_user=? AND run_id=? AND ended_at=0",
                          (now(), x_user, run_id)).rowcount
    if done_items is not None:
        conn.execute("UPDATE schedule_runs SET done_items=? WHERE x_user=? AND run_id=? AND done_items<0",
                     (done_items, x_user, run_id))
    conn.commit()
    if closed:
        live_record_quiet(conn, x_user, "idle")       # 세트 끝 → 쉬는 중(라인 정지)


@app.post("/api/schedule/run")
def schedule_run_report():
    """피클 AI 가 세트를 시작·진행·끝낼 때 — {run_id, phase:"start"|"beat"|"end"} · 같은 보고는 몇 번 와도 한 번.
    supplier(start·beat)·done_items(end — 0 이면 끝낸 세트로 세지 않는다)는 있을 때만. 응답 stop = 사용자가 중단을 눌렀다.
    end 만 오고 start 가 없어도 끝낸 세트 1건으로 센다(시작 보고를 놓친 세트도 실제로 돈 것)."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    run_id = _text(data.get("run_id"), 41).strip()
    phase = _text(data.get("phase"), 8).strip().lower()
    if not RUN_ID_RE.match(run_id):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="run_id 는 영문·숫자·_.:- 1~40자입니다(run_report 와 같은 값)."), 400
    if phase not in ("start", "beat", "end"):
        return jsonify(ok=False, code="BAD_REQUEST", error="phase 는 start · beat · end 중 하나입니다."), 400
    conn = db()
    try:
        if not rate_ok(conn, x_user, "schedule_run", 120, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        wait = precise_blocks(conn, x_user, run_id) if phase != "end" else ""
        if wait:
            return jsonify(ok=False, code="PRECISE_BUSY", error=wait), 409
        ts = now()
        ymd = workday_kst(ts)
        conn.execute("DELETE FROM schedule_runs WHERE x_user=? AND started_at<?",
                     (x_user, ts - SCHEDULE_RUN_KEEP))
        if phase in ("start", "beat"):
            run_begin(conn, x_user, run_id)
            if phase == "beat":
                conn.execute("UPDATE schedule_runs SET beat_at=? WHERE x_user=? AND run_id=? AND ended_at=0",
                             (ts, x_user, run_id))
        else:
            fresh = conn.execute("INSERT OR IGNORE INTO schedule_runs(x_user, run_id, ymd, started_at, ended_at)"
                                 " VALUES(?,?,?,?,?)", (x_user, run_id, ymd, ts, ts)).rowcount
            conn.commit()
            if fresh:
                live_record_quiet(conn, x_user, "idle")
            run_close(conn, x_user, run_id)
        supplier, done_items = _label(data.get("supplier"), 60), _int_or_none(data.get("done_items"))
        if supplier:
            conn.execute("UPDATE schedule_runs SET supplier=? WHERE x_user=? AND run_id=?", (supplier, x_user, run_id))
        if phase == "end" and done_items is not None and done_items >= 0:
            conn.execute("UPDATE schedule_runs SET done_items=? WHERE x_user=? AND run_id=? AND done_items<0",       # 정산된 값이 먼저다
                         (done_items, x_user, run_id))
        conn.commit()
        stop = conn.execute("SELECT stop_at FROM schedule_runs WHERE x_user=? AND run_id=?",
                            (x_user, run_id)).fetchone()["stop_at"] > 0 or precise_passed(conn, x_user, run_id)
        row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        view, prog = _schedule_body(conn, x_user, row)
        if phase == "end":
            send_state_sync(conn, x_user)                 # 보관·확인 대기까지 — 못 알려도 세트 끝은 그대로다
        return jsonify(ok=True, run_id=run_id, phase=phase, stop=stop, schedule=view, progress=prog,
                       today_done_sets=prog["today_done_sets"], running=prog["running"],
                       **({"then": precise_turn(conn, x_user)} if phase == "end" and PRECISE_SHOW else {}))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 맞춤설정 — 가공에 쓰는 사람별 값 (guides/speedgo-curation-rules.md §4.5)
#
# use_flow: 썸네일 생성 엔진. 켜져 있으면(기본) Flow 로 먼저 만들고 생성 오류·차단일 때만
#   자체 AI(피클 `images` / 뮤즈 자체 생성)로 넘어간다. 꺼져 있으면 처음부터 자체 AI.
# name_src_bytes · name_out_bytes · ban_filter · precise_rate · precise_add: 화면에서 뺀 값 — 읽는 곳에는 늘 SETTINGS_FIXED 를 준다(옛 DB 의 값은 지우지 않는다)
# banner_style · banner_font · banner_color: 상단 배너 테마·헤드라인 폰트·강조색(카피는 늘 AI 가 상품마다 쓴다)
# auto_send: 가공 완료 후 마켓 자동 전송(기본 끔 = 사용자 검수 후 [선택 전송]) — 켜면 curation/log 가 필수값이
#   다 찬 기록을 바로 전송 대기로 올린다
# gift_auto_send: 자동 전송일 때 «같은 타겟» 추가 상품 상품도 확인 없이 보내기 — 따로 고르는 칸은 없고 auto_send 를 켜고 끌 때 같이 바뀐다.
#   예전에 자동 전송만 켜 둔 회원은 다시 켤 때까지 지금처럼 남겨 둔다(모르는 새 전송되지 않게)
# gift_photo_size · gift_photo_pos · gift_photo_theme: 대표이미지에 얹는 추가 상품 사진의 크기·자리·테마 — scripts/make_thumb_gift.py 가 쓴다
# strip_supplier_top_banner: 공급사 상세 맨 위의 홍보 그림 빼기(기본 켬) — scripts/detail_top.py 가 읽는다
# min_margin: 최소 마진(%) — 수수료·배송비·상품값·추가 상품 값을 모두 뺀 실제 남는 돈. 추가 상품은 이만큼이 남는 안에서만 붙는다(nyangamo_gift.py:pair_cap)
# gift_pct: 추가 상품 한도(%) — 새로 고르는 추가 상품의 공급가는 본품 공급가의 이 비율 안(기본·정밀 공통, 금액 상한 GIFT_WON_MAX)
# old_way(보내기만): 🔴 최소 마진을 직접 저장한 회원 = 새 방식 전부 · 이 설정이 생기기 전부터 쓰던 회원이 아직 저장하지 않았으면 = 기본모드는 예전 판 그대로
#   (추가 상품의 한도 = 판매가 비율·최대 금액, 세트 안에서 고르기, 서버의 값을 바꾸지 않기, 전송도 예전 순서). 새 회원은 처음부터 새 방식
# margin_cap: 비싼 상품 마진 한도(원) — 남길 돈은 최소 마진 %와 이 값 중 작은 쪽
# nyang_price: 냥아모 권장가격으로 보낸다(처음 켬). 이 설정이 생기기 전부터 쓰던 회원은 꺼 두고 한 번 묻는다(nyang_ask)
# name_prompt_id: 화면 «쓸 프롬프트»에서 고른 상품명 프롬프트 id(비면 기본 v1.3) — 세트가 `nyangamo_set.py name-prompt` 로
#   본문을 받는다(AI 토큰 · 미니앱은 id 만 들고 본문은 보지 않는다)
#   GET  api/load · api/schedule · api/settings → settings.{위 값들}
#   POST api/settings  {"use_flow": false, "min_margin": 30, ...}  보낸 것만 바꾼다
# --------------------------------------------------------------------------
# 테마 스펙은 docs/guide-spec.md 표(미리보기 CSS 도 같은 값)
BANNER_STYLES = ("ai_auto", "premium_dark", "clean_white", "color_block", "split", "soft_pastel", "sale_bold")
# 첫 판 테마 id → 지금 id (받을 때·옛 DB 둘 다 이 표로 바꾼다)
BANNER_STYLE_OLD = {"dark_grad": "premium_dark", "light_editorial": "clean_white", "vivid_pop": "color_block",
                    "minimal_line": "clean_white", "natural_beige": "soft_pastel", "black_bold": "premium_dark"}
BANNER_FONTS = ("Pretendard", "Black Han Sans", "Do Hyeon", "Jua", "Hahmlet", "Gaegu")
# 크기·자리(오른쪽 위/왼쪽 위/오른쪽 아래/왼쪽 아래)·테마 — make_thumb_gift.py SIZES·SPOTS·THEMES 와 같은 이름
GIFT_PHOTO_SIZES = ("normal", "large", "xlarge")
GIFT_PHOTO_SPOTS = ("tr", "tl", "br", "bl")
GIFT_PHOTO_THEMES = ("basic", "square", "ring", "black")
SETTINGS_FIXED = {"name_src_bytes": 50, "name_out_bytes": 60, "ban_filter": True, "precise_rate": 3.0, "precise_add": 1000}
SETTINGS_GONE = set(SETTINGS_FIXED) | {"gift_auto_send"}          # 옛 화면이 보내도 오류 없이 무시한다
SETTINGS_DEFAULTS = {"use_flow": True,
                     "banner_style": "ai_auto", "banner_font": "Pretendard",
                     "banner_color": "auto", "auto_send": False, "gift_auto_send": False, "strip_supplier_top_banner": True,
                     "gift_photo_size": "large", "gift_photo_pos": "tr", "gift_photo_theme": "basic", "name_prompt_id": "",
                     "min_margin": 25, "margin_cap": 200000, "gift_pct": 30, "nyang_price": True}
PRECISE_SHOW = os.environ.get("NYANGAMO_PRECISE") != "0"      # 정밀모드 칸(0 = 숨김) · 마켓 전송은 서버 스위치로도 끌 수 있다
MARGIN_RANGE = (5, 40)
MARGIN_CAPS = (50000, 1000000, 10000)      # 가장 작은 값 · 가장 큰 값 · 단위
GIFT_PCTS = (5, 50)
NAME_PROMPT_RE = re.compile(r"^(?:[A-Za-z0-9_.-]{1,64})?$")      # 냥허브 프롬프트 id(nyangamo_sets PROMPT_ID_RE 와 같은 모양) · '' = 기본
HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
# 강조색 «auto» = AI 가 상품마다 아래 팔레트에서 이름 하나를 고른다(지침 §5 표 · index.html BANNER_PALETTE 와 같은 값).
# 모두 흰색·차콜(#111827) 중 한쪽과 4.5:1 이상 — 자동 색 규칙(대비·틴트·보색)은 고른 색에도 그대로.
BANNER_PALETTE = (("teal", "#00A8C6"), ("navy", "#1F4E8C"), ("coral", "#E4572E"), ("mustard", "#E0A100"),
                  ("forest", "#2E7D4F"), ("plum", "#7B3F8C"), ("rose", "#DB5272"), ("charcoal", "#37474F"))
BANNER_COLOR_OLD = "#00A8C6"         # auto 를 모르는 옛 흐름의 기본색


def banner_color_of(value):
    """"auto" · #RRGGBB(대문자) · 팔레트 이름 → 색 · 못 읽으면 None."""
    if not isinstance(value, str):
        return None
    v = value.strip()
    if v.lower() == "auto":
        return "auto"
    if HEX_COLOR_RE.match(v):
        return v.upper()
    return dict(BANNER_PALETTE).get(v.lower())


def _bool_or_none(value):
    """켜기/끄기 — JSON true/false, 0/1, "on"/"off" 를 받는다. 못 읽으면 None."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "on", "yes", "y", "켜기", "사용"):
            return True
        if text in ("0", "false", "off", "no", "n", "끄기", "미사용"):
            return False
    return None


def _between(value, low, top, step=1):
    """low~top 안의 정수(step 단위) — 못 읽거나 벗어나면 None."""
    num = _setup_float(value)
    return int(num) if num is not None and low <= num <= top and num == int(num) and int(num) % step == 0 else None


# 필드 → (읽기, 틀렸을 때 안내). 읽기가 None 을 돌려주면 그 필드는 거절한다.
SETTINGS_FIELDS = {
    "use_flow": (_bool_or_none, "Google Flow 로 그리기는 켜기/끄기(true/false)입니다."),
    "banner_style": (lambda v: v if v in BANNER_STYLES else BANNER_STYLE_OLD.get(v) if isinstance(v, str) else None,
                     "배너 테마를 목록에서 골라 주세요."),
    "banner_font": (lambda v: v if v in BANNER_FONTS else None, "배너 폰트를 목록에서 골라 주세요."),
    "banner_color": (banner_color_of, "강조 컬러는 auto(자동) 또는 #RRGGBB 입니다."),
    "auto_send": (_bool_or_none, "가공 완료 후 마켓 자동 전송은 켜기/끄기(true/false)입니다."),
    "strip_supplier_top_banner": (_bool_or_none, "공급사 홍보 배너 빼기는 켜기/끄기(true/false)입니다."),
    "gift_photo_size": (lambda v: v if v in GIFT_PHOTO_SIZES else None, "추가 상품 사진 크기를 목록에서 골라 주세요."),
    "gift_photo_pos": (lambda v: v if v in GIFT_PHOTO_SPOTS else None, "추가 상품 사진 자리를 네 귀퉁이에서 골라 주세요."),
    "gift_photo_theme": (lambda v: v if v in GIFT_PHOTO_THEMES else None, "추가 상품 사진 테마를 목록에서 골라 주세요."),
    "name_prompt_id": (lambda v: "" if v is None else v.strip() if isinstance(v, str) and NAME_PROMPT_RE.match(v.strip()) else None,
                       "상품명 프롬프트를 목록에서 골라 주세요."),
    "min_margin": (lambda v: _between(v, *MARGIN_RANGE), "최소 마진은 5~40% 입니다."),
    "margin_cap": (lambda v: _between(v, *MARGIN_CAPS), "비싼 상품 마진 한도는 5만~100만 원, 1만 원 단위입니다."),
    "gift_pct": (lambda v: _between(v, *GIFT_PCTS), "추가 상품 한도는 5~50% 입니다."),
    "nyang_price": (_bool_or_none, "냥아모 권장가격은 켜기/끄기(true/false)입니다."),
}


def _settings_values(row):
    out = dict(SETTINGS_DEFAULTS)
    if row is not None:
        for name in SETTINGS_DEFAULTS:
            out[name] = bool(row[name]) if isinstance(SETTINGS_DEFAULTS[name], bool) else row[name]
    out.update(SETTINGS_FIXED)
    if row is not None and not row["margin_set"]:              # 예전 방식 회원 — 화면에서 뺀 값도 저장해 둔 그대로
        out.update(name_src_bytes=int(row["name_src_bytes"]), name_out_bytes=int(row["name_out_bytes"]), ban_filter=bool(row["ban_filter"]))
    if not PRECISE_SHOW:
        out["nyang_price"] = False                             # 1개 시험 전송 전 — 실제 전송에는 쓰지 않는다
    return out


def settings_view(row):
    """화면·자동 루프가 함께 읽는 모양. engine 은 «무엇으로 먼저 만드는지»다."""
    out = _settings_values(row)
    out.update(old_way=row is not None and not row["margin_set"], nyang_ask=PRECISE_SHOW and row is not None and not row["nyang_asked"] and not row["nyang_price"], precise_show=PRECISE_SHOW, order_key_show=ORDER_KEY_SHOW, engine="flow_first" if out["use_flow"] else "pickle_first",
               # Flow 로 먼저 만들 때만 대체가 있다(꺼져 있으면 이미 자체 AI 다).
               fallback="pickle" if out["use_flow"] else None,
               updated_at=0 if row is None else int(row["updated_at"] or 0))
    return out


def _settings_row(conn, x_user):
    if not x_user:
        return None
    return conn.execute("SELECT * FROM app_settings WHERE x_user=?", (x_user,)).fetchone()


def _settings_write(conn, x_user, values, updated):
    """values(이미 검사한 필드 일부)만 쓴다 — 동시에 온 다른 저장의 필드는 건드리지 않는다(읽고 통째로 덮어쓰기 금지)."""
    first = dict(SETTINGS_DEFAULTS, **values)
    names = list(SETTINGS_DEFAULTS)
    conn.execute("INSERT INTO app_settings(x_user, updated_at, margin_set, nyang_asked, %s) VALUES(?,?,1,1%s) ON CONFLICT(x_user) DO UPDATE SET %s"
                 % (", ".join(names), ",?" * len(names), ", ".join("%s=excluded.%s" % (n, n) for n in ["updated_at"] + list(values))),
                 [x_user, updated] + [int(first[n]) if isinstance(first[n], bool) else first[n] for n in names])


@app.get("/api/settings")
def settings_get():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        return jsonify(ok=True, settings=settings_view(_settings_row(conn, x_user)),
                       defaults=dict(SETTINGS_DEFAULTS))
    finally:
        conn.close()


@app.post("/api/settings")
def settings_save():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    if not (set(SETTINGS_FIELDS) | SETTINGS_GONE) & set(data):
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 설정이 없습니다."), 400
    values = {}
    for name, (read, msg) in SETTINGS_FIELDS.items():
        if name in data:
            values[name] = read(data[name])
            if values[name] is None:
                return jsonify(ok=False, code="BAD_REQUEST", field=name, error=msg), 400
    conn = db()
    try:
        if not PRECISE_SHOW:
            values.pop("nyang_price", None)                    # 아직 안 보이는 칸
        if "auto_send" in values:
            values["gift_auto_send"] = values["auto_send"]
        if values:
            _settings_write(conn, x_user, values, now())
        if "nyang_price" in values:
            conn.execute("UPDATE app_settings SET nyang_asked=1 WHERE x_user=?", (x_user,))
        if "min_margin" in values or values.get("nyang_price"):     # 권장가격은 최소 마진으로 셈한다 — 켜는 것도 정한 것이다
            conn.execute("UPDATE app_settings SET margin_set=1 WHERE x_user=?", (x_user,))
        if {"min_margin", "margin_cap", "gift_pct", "nyang_price"} & set(values):       # 한도가 바뀌면 «줄 만한 것 없음»도 다시 본다(묶음배송 불가는 그대로)
            conn.execute("DELETE FROM gift_fit WHERE x_user=? AND kind='none'", (x_user,))
            conn.execute("DELETE FROM gift_cache WHERE x_user=? AND cache_key='settings'", (x_user,))      # 다음에 설정을 읽을 때 서버에도 적는다
        conn.commit()
        return jsonify(ok=True, settings=settings_view(_settings_row(conn, x_user)))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 스피드고 처음 세팅 — 냥아모 단독(서버·확장에 기대지 않는다)
#
#   피클이 셸에서 scripts/speedgo_setup_status.py(읽기 전용)를 돌리고 stdout JSON 을 그대로
#   POST api/setup/report 로 올린다 → 화면은 GET api/setup/status 로 그린다.
#   올라온 JSON 은 아래 화이트리스트로 다시 짜서 저장한다 — 모르는 키·문자열은 버린다.
#   apply 스크립트(--apply) 뒤에는 상태를 다시 읽어 올리며 apply 요약을 "apply" 로 같이 싣는다 →
#   needs_ai·failed 마켓은 needs_human + 사유. 단계 앞뒤로 POST api/setup/stage {step, state, exit_code?, note?}.
#   POST api/setup/prefs {rate, add_price, markets} — 스마트스토어 배수(나머지 5마켓 = +0.1)·추가금액 기본값
#   + 마켓별 덮어쓰기(markets = {마켓: {rate, add_price}}, 덮어쓴 것만). 최종값은 setup_view 의 effective.
#   같은 prefs 에 contact {shop_name, as_phone, as_content} — 대표 템플릿 연락처(피클은 묻지 않고 이 값을 쓴다).
# --------------------------------------------------------------------------
SETUP_MARKETS = (("smartstore", "스마트스토어"), ("coupang", "쿠팡"), ("elevenst", "11번가"),
                 ("gmkt", "G마켓"), ("iac", "옥션"), ("lotteon", "롯데ON"))
SETUP_STATUSES = ("connected", "needs_human", "waiting", "off", "not_connected")
SETUP_REPORT_MAX = 16 * 1024
SETUP_PREFS_DEFAULT = {"rate": 1.8, "add_price": 1000}
SETUP_REASON_RE = re.compile(r"^[a-z_]{1,32}$")
# 키·토큰처럼 보이는 긴 영숫자 덩어리 — reason_text(마켓 응답 문구가 섞인다)에 새어 들어와도 가린다
SETUP_SECRETISH_RE = re.compile(r"[A-Za-z0-9_\-+/=.]{16,}")
# 판매자 식별값 — 상태 스크립트가 앞뒤 일부만 남기고 가린 것만 받는다(보이는 글자 6자 이하 · * 포함)
SETUP_SELLER_RE = re.compile(r"^[^\s<>\"'&]{1,40}$")
SETUP_STEPS = ("status", "market-save", "template-create", "template-rate")
SETUP_STAGE_STATES = ("running", "done", "failed", "needs_human")
SETUP_BIZ = "default"      # shortcut: 사업자 1곳 기준, 여러 사업자 세팅을 나누게 되면 biz 를 요청에서 받는다


def _setup_count(value):
    """개수·잔액 — 0 이상 정수만. 못 읽으면 None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value < 0 or value > 10 ** 12:
        return None
    return int(value)


def _setup_float(value):
    """숫자 칸 — JSON 수나 "1.8" 같은 글자. bool·NaN·무한대는 None(_num 은 1.8 을 1 로 자른다)."""
    if isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _setup_flag(value):
    return value if isinstance(value, bool) else None


def _setup_seller(value):
    if not isinstance(value, str) or not SETUP_SELLER_RE.match(value) or "*" not in value:
        return ""
    if len(value.replace("*", "")) > 6 or SETUP_SECRETISH_RE.search(value):
        return ""
    return value


def _setup_discount(value):
    """할인 % — 0~50. 못 읽으면 None."""
    value = _setup_float(value)
    return round(value, 1) if value is not None and 0 <= value <= 50 else None


def _setup_tpl_default(raw):
    """대표 템플릿 판매가요율·추가금·차감금·할인 %(상태 스크립트가 수정 화면에서 읽은 값). 모르면 None."""
    if not isinstance(raw, dict):
        return None
    rate = _setup_float(raw.get("rate"))
    if rate is None or not 0 < rate <= 10:
        return None
    return {"rate": round(rate, 2), "add_price": _setup_count(raw.get("add_price")),
            "del_price": _setup_count(raw.get("del_price")),
            "discount": _setup_discount(raw.get("discount")), "free": _setup_flag(raw.get("free"))}


def _setup_market(key, label, raw):
    raw = raw if isinstance(raw, dict) else {}
    status = raw.get("status") if raw.get("status") in SETUP_STATUSES else "not_connected"
    reason = raw.get("reason") if isinstance(raw.get("reason"), str) \
        and SETUP_REASON_RE.match(raw.get("reason")) else None
    text = raw.get("reason_text") if isinstance(raw.get("reason_text"), str) else ""
    text = SETUP_SECRETISH_RE.sub("…", " ".join(text.split()))[:80]
    if not raw:
        reason, text = "not_reported", "아직 상태를 읽지 않았어요"
    connect = raw.get("connect") if isinstance(raw.get("connect"), dict) else {}
    tpl = raw.get("templates") if isinstance(raw.get("templates"), dict) else {}
    drop = raw.get("dropdowns") if isinstance(raw.get("dropdowns"), dict) else {}
    return {"market": key, "label": label, "switch": _setup_flag(raw.get("switch")),
            "status": status, "reason": reason, "reason_text": text,
            "accounts_filled": _setup_count(raw.get("accounts_filled")),
            "connect": {"checked": _setup_flag(connect.get("checked")), "ok": _setup_flag(connect.get("ok"))},
            "seller_id": _setup_seller(raw.get("seller_id")),
            "templates": {"count": _setup_count(tpl.get("count")),
                          "default_count": _setup_count(tpl.get("default_count")),
                          "default": _setup_tpl_default(tpl.get("default"))},
            "dropdowns": {"shipping": _setup_count(drop.get("shipping")),
                          "return": _setup_count(drop.get("return"))}}


def setup_state_from(report):
    """상태 스크립트 JSON → 저장할 모양(화이트리스트). report 가 None 이면 6마켓 not_connected 골격."""
    report = report if isinstance(report, dict) else {}
    given = {}
    for item in report.get("markets") or []:
        if isinstance(item, dict) and item.get("market") not in given:
            given[item.get("market")] = item
    markets = [_setup_market(key, label, given.get(key)) for key, label in SETUP_MARKETS]
    key = report.get("domeme_api_key") if isinstance(report.get("domeme_api_key"), dict) else {}
    return {"markets": markets,
            "domeme_api_key": {"filled": _setup_flag(key.get("filled")),
                               "shape_ok": _setup_flag(key.get("shape_ok"))},
            "emoney": _setup_count(report.get("emoney")),
            # 요약은 올라온 값을 믿지 않고 다시 센다
            "summary": {s: sum(1 for m in markets if m["status"] == s) for s in SETUP_STATUSES}}


def _setup_apply_merge(state, apply):
    """apply 스크립트 요약(stdout 마지막 줄)의 needs_ai·failed 마켓을 needs_human + 사유로 덮는다.

    상태 스크립트는 «지금 화면»만 읽어 저장이 막힌 이유를 모른다 — 그 이유는 apply 요약에만 있다.
    """
    apply = apply if isinstance(apply, dict) else {}
    results = apply.get("markets") if isinstance(apply.get("markets"), dict) else {}
    cmd = apply.get("cmd") if apply.get("cmd") in SETUP_STEPS else "apply"
    for m in state["markets"]:
        r = results.get(m["market"])
        if not isinstance(r, dict) or r.get("status") not in ("needs_ai", "failed"):
            continue
        reason = r.get("reason") if isinstance(r.get("reason"), str) and SETUP_REASON_RE.match(r["reason"]) \
            else "apply_" + r["status"]
        text = {"other_seller": "스피드고에 적힌 판매자와 다른 계정이라 저장하지 않았어요",
                "choose_default": "쓰시던 템플릿 중 하나를 스피드고에서 «대표»로 정해 주세요"}.get(reason) or "%s 에서 사람 확인 필요 (%s)" % (cmd, reason)
        m.update(status="needs_human", reason=reason, reason_text=text[:80])
    state["summary"] = {s: sum(1 for m in state["markets"] if m["status"] == s) for s in SETUP_STATUSES}


def _setup_rate(value):
    """배수 — 1.0~5.0, 소수 한 자리. 못 읽으면 None."""
    rate = _setup_float(value)
    if rate is None or not 1.0 <= rate <= 5.0 or abs(rate * 10 - round(rate * 10)) > 1e-6:
        return None
    return round(rate, 1)


def _setup_add(value):
    """추가금액 — 0~100,000 정수. 못 읽으면 None."""
    add = _setup_float(value)
    if add is None or add != int(add) or not 0 <= add <= 100000:
        return None
    return int(add)


def _setup_prefs_from(raw):
    prefs = dict(SETUP_PREFS_DEFAULT, markets={})
    if isinstance(raw, dict):
        if isinstance(raw.get("rate"), (int, float)):
            prefs["rate"] = raw["rate"]
        if isinstance(raw.get("add_price"), int):
            prefs["add_price"] = raw["add_price"]
        given = raw.get("markets") if isinstance(raw.get("markets"), dict) else {}
        for key, _label in SETUP_MARKETS:
            m = given.get(key) if isinstance(given.get(key), dict) else {}
            one = {n: v for n, v in (("rate", _setup_rate(m.get("rate"))), ("add_price", _setup_add(m.get("add_price"))))
                   if v is not None}
            if one:
                prefs["markets"][key] = one
        skip = raw.get("rate_skip")
        if isinstance(skip, list):
            prefs["rate_skip"] = [k for k, _l in SETUP_MARKETS if k in skip]
    return prefs


SETUP_CONTACT_KEYS = ("shop_name", "as_phone", "as_content")
SETUP_PHONE_RE = re.compile(r"^\d{2,4}(-?\d{3,4}){1,2}$")       # 02-123-4567 · 010-1234-5678 · 1588-1234


SETUP_AS_CONTENT = "상품 수령 후 7일 이내 문의 주시면 빠르게 도와드리겠습니다."


def setup_contact(conn, x_user):
    """대표 템플릿에 넣을 연락처 {shop_name, as_phone, as_content, missing, hint}. 회원이 꼭 적는 것은 전화번호 하나다 — 상점명은 직접 적어 둔 것이 있으면 그것, 없으면 이 사업자의 상점 이름.
    hint = 앞 사업자의 번호. 칸에 채워 보여 주기만 하고, 회원이 저장하기 전에는 쓰지 않는다."""
    got = _contact_saved(_setup_row(conn, x_user))
    out = {key: _text(got.get(key), 200).strip() for key in SETUP_CONTACT_KEYS}
    out["shop_name"] = out["shop_name"] or _contact_shop(conn, x_user)
    out["as_content"] = out["as_content"] or SETUP_AS_CONTENT
    return {**out, "missing": [key for key in SETUP_CONTACT_KEYS if not out[key]], "hint": "" if out["as_phone"] else _text(got.get("hint"), 13)}


def _contact_saved(row):
    got = _json(row["contact_json"]) if row else None
    return got if isinstance(got, dict) else {}


def _contact_shop(conn, x_user):
    """이 사업자의 스마트스토어 이름(스피드고에서 읽은 것 › 냥허브에 적힌 것) › 다른 마켓의 상점 이름 › 사업자 이름. 가린 번호는 이름이 아니다."""
    read = [s["name"] for s in send_shops(conn, x_user) if s["market"] == "smartstore" and s["state"] in ("same", "mine", "ok")]
    seen = conn.execute("SELECT payload FROM biz_cache WHERE x_user=?", (x_user,)).fetchone()
    rows = ((_json(seen["payload"]) if seen else None) or {}).get("businesses") or []
    cur = current_biz(conn, x_user, rows)
    biz = next((r for r in rows if cur["known"] and r["id"] == cur["id"]), None) or {}
    hub = sorted((m for m in biz.get("markets") or [] if m.get("shop")), key=lambda m: m.get("market") != "smartstore")
    return next((n for n in (_text(v, 200).strip() for v in [*read, *(m["shop"] for m in hub), biz.get("name")]) if n and "*" not in n), "")[:30]


def contact_swap(conn, x_user, old_id, new_id):
    """사업자가 바뀐다 — 연락처는 사업자마다 따로다. 새 사업자에 적어 둔 번호가 없으면 비우고 앞 번호를 hint 로만 남긴다."""
    got = _contact_saved(_setup_row(conn, x_user))
    if not got:
        return
    by, mine = got.get("by") or {}, {key: got[key] for key in SETUP_CONTACT_KEYS if got.get(key)}
    if mine:
        by[old_id.lower()] = mine
    new = by.pop(new_id.lower(), {})
    out = {**new, "by": by, **({} if new.get("as_phone") else {"hint": mine.get("as_phone") or got.get("hint") or ""})}
    conn.execute("UPDATE speedgo_setup SET contact_json=? WHERE x_user=?", (json.dumps(out, ensure_ascii=False), x_user))


def _setup_contact(raw, old):
    """보낸 칸만 검사해 저장해 둔 것(old) 위에 덮는다 — (연락처, 오류 dict)."""
    if not isinstance(raw, dict) or not raw or set(raw) - set(SETUP_CONTACT_KEYS):
        return None, dict(field="contact", error="contact 는 {shop_name, as_phone, as_content} 입니다.")
    out = dict(old)
    for key, value in raw.items():
        if not isinstance(value, str):
            return None, dict(field=key, error="글자로 보내 주세요.")
        value = value.strip()
        if key == "shop_name" and not 1 <= len(value) <= 30:
            return None, dict(field=key, error="상점명은 1~30자입니다.")
        if key == "as_phone" and not (9 <= len(value) <= 13 and SETUP_PHONE_RE.match(value)):
            return None, dict(field=key, error="A/S 전화번호는 숫자·하이픈 9~13자입니다(예: 010-1234-5678, 1588-1234).")
        if key == "as_content" and len(value) > 200:
            return None, dict(field=key, error="A/S 안내문은 200자 이하입니다.")
        out[key] = value
    return out, None


def setup_effective(prefs):
    """마켓별 최종값 — 기본 규칙(스마트스토어 = rate, 나머지 = rate + 0.1, 추가금 공통) 위에 덮어쓴 값."""
    out = []
    for key, label in SETUP_MARKETS:
        own = prefs["markets"].get(key) or {}
        base = prefs["rate"] if key == "smartstore" else round(prefs["rate"] + 0.1, 1)
        out.append({"market": key, "label": label, "rate": own.get("rate", base),
                    "add_price": own.get("add_price", prefs["add_price"]), "overridden": bool(own)})
    return out


def setup_mismatch(state, effective, skip=()):
    """켜 둔 마켓 중 스피드고 대표 템플릿 배수·추가금이 미니앱 최종값과 다른 곳 — [배수 반영] 대상.
    pick = 반영할 마켓(기본 전부 · 화면에서 끈 마켓은 prefs.rate_skip)."""
    want = {e["market"]: e for e in effective}
    out = []
    for m in state.get("markets") or []:
        tpl = (m.get("templates") or {}).get("default")
        e = want.get(m.get("market"))
        if not tpl or not e or m.get("switch") is False:
            continue
        add = (tpl.get("add_price") or 0) - (tpl.get("del_price") or 0)
        if abs(tpl["rate"] - e["rate"]) > 1e-6 or add != e["add_price"]:
            out.append({"market": m["market"], "label": m.get("label"), "pick": m["market"] not in skip,
                        "speedgo": {"rate": tpl["rate"], "add_price": add},
                        "app": {"rate": e["rate"], "add_price": e["add_price"]}})
    return out


def _setup_row(conn, x_user):
    return conn.execute("SELECT * FROM speedgo_setup WHERE x_user=? AND biz=?",
                        (x_user, SETUP_BIZ)).fetchone()


def _setup_write(conn, x_user, state=None, prefs=None, contact=None):
    row = _setup_row(conn, x_user)
    state_json = json.dumps(state, ensure_ascii=False) if state is not None else (row["state_json"] if row else "")
    prefs_json = json.dumps(prefs, ensure_ascii=False) if prefs is not None else (row["prefs_json"] if row else "")
    contact_json = (json.dumps(contact, ensure_ascii=False) if contact is not None
                    else (row["contact_json"] if row else ""))
    conn.execute("INSERT OR REPLACE INTO speedgo_setup(x_user, biz, state_json, prefs_json, contact_json, updated_at)"
                 " VALUES(?,?,?,?,?,?)", (x_user, SETUP_BIZ, state_json, prefs_json, contact_json, now()))
    conn.commit()


def setup_view(conn, x_user):
    row = _setup_row(conn, x_user)
    state = (_json(row["state_json"]) if row else None) or {}
    prefs = _setup_prefs_from(_json(row["prefs_json"]) if row else None)
    reported = bool(state.get("reported_at"))     # 단계 알림(stage)만 온 상태는 아직 보고 전이다
    effective = setup_effective(prefs)
    return {"ok": True, "reported": reported,
            "state": state if reported else setup_state_from(None),
            "reported_at": int(state.get("reported_at") or 0),
            "stage": state.get("stage"),           # 피클이 지금 하는 단계 {step, state, exit_code, note, at}
            "prefs": prefs,
            "effective": effective,                 # template-create 에 그대로 넘기는 마켓별 최종값
            "mismatch": setup_mismatch(state, effective, prefs.get("rate_skip") or ()) if reported else [],   # 대표 템플릿 ≠ 미니앱 배수
            "prefs_saved": bool(row and row["prefs_json"]),     # [세팅 시작] 전에 배수를 한 번은 저장했는지
            "contact": setup_contact(conn, x_user),   # 전화번호가 비면 missing · [세팅 시작] 막힘
            "updated_at": int(row["updated_at"] or 0) if row else 0}


@app.get("/api/setup/status")
def setup_status():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        return jsonify(setup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/setup/report")
def setup_report():
    if (request.content_length or 0) > SETUP_REPORT_MAX or len(request.get_data()) > SETUP_REPORT_MAX:
        return jsonify(ok=False, code="TOO_LARGE", error="상태 보고가 너무 큽니다(16KB 이하)."), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("markets"), list):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="상태 스크립트 JSON(markets 목록)을 그대로 보내 주세요."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "setup_report", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        state = setup_state_from(data)
        if "apply" in data:
            _setup_apply_merge(state, data.get("apply"))
        state["reported_at"] = now()
        domeme_id = data.get("domeme_id")
        if isinstance(domeme_id, str) and DOMEME_ID_RE.match(domeme_id):     # 점검한 스피드고의 주인 — 사업자를 여기에 맞춘다
            vault_seen(conn, x_user, domeme_id)
            other = biz_other_main(conn, x_user, domeme_id)
            if other:
                return other
            busy = biz_busy(conn, x_user, domeme_id)
            if busy:
                return jsonify(ok=False, code="ACCOUNT_BUSY", error=busy), 409
            save_biz_account(conn, x_user, domeme_id)                         # 계정이 바뀌었으면 앞 계정의 점검값을 먼저 비운다
            connect_biz(conn, x_user, domeme_id)                              # 못 닿으면 화면이 사업자를 읽을 때 다시 한다
        row = _setup_row(conn, x_user)
        prev = (_json(row["state_json"]) if row else None) or {}
        if prev.get("stage"):
            state["stage"] = prev["stage"]
        _setup_write(conn, x_user, state=state)
        return jsonify(setup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/setup/stage")
def setup_stage():
    """피클이 지금 하는 세팅 단계 — 실행서가 apply 앞뒤로 부른다(화면 «지금 단계» 한 줄)."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    step, st = data.get("step"), data.get("state")
    if step not in SETUP_STEPS or st not in SETUP_STAGE_STATES:
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="step(status · market-save · template-create)과 state(running · done · failed · needs_human)가 필요합니다."), 400
    code = data.get("exit_code")
    if code is not None and (isinstance(code, bool) or not isinstance(code, int) or not 0 <= code <= 255):
        return jsonify(ok=False, code="BAD_REQUEST", error="exit_code 는 0~255 정수입니다."), 400
    note = data.get("note") if isinstance(data.get("note"), str) else ""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "setup_stage", 60, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        row = _setup_row(conn, x_user)
        state = (_json(row["state_json"]) if row else None) or {}
        state["stage"] = {"step": step, "state": st, "exit_code": code,
                          "note": SETUP_SECRETISH_RE.sub("…", " ".join(note.split()))[:80], "at": now()}
        _setup_write(conn, x_user, state=state)
        return jsonify(setup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/setup/rate-pick")
def setup_rate_pick():
    """[배수 반영]에서 뺄 마켓 {skip: [마켓]} — 배수를 저장한 뒤에만(빈 prefs 를 만들어 prefs_saved 를 켜지 않게)."""
    data = request.get_json(silent=True)
    skip = data.get("skip") if isinstance(data, dict) else None
    keys = {k for k, _l in SETUP_MARKETS}
    if not isinstance(skip, list) or not all(isinstance(k, str) and k in keys for k in skip):
        return jsonify(ok=False, code="BAD_REQUEST", error="skip 은 6마켓 코드 목록입니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        row = _setup_row(conn, x_user)
        if not (row and row["prefs_json"]):
            return jsonify(ok=False, code="PREFS_FIRST", error="판매가 배수를 먼저 저장해 주세요."), 409
        prefs = _setup_prefs_from(_json(row["prefs_json"]))
        prefs["rate_skip"] = [k for k, _l in SETUP_MARKETS if k in skip]
        _setup_write(conn, x_user, prefs=prefs)
        return jsonify(setup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/setup/prefs")
def setup_prefs():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not ({"rate", "add_price", "markets", "contact"} & set(data)):
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 값(rate · add_price · markets · contact)이 없습니다."), 400
    bad_rate = dict(ok=False, code="BAD_REQUEST", field="rate", error="배수는 1.0~5.0, 소수 한 자리까지입니다.")
    bad_add = dict(ok=False, code="BAD_REQUEST", field="add_price", error="추가금액은 0~100,000원 정수입니다.")
    # markets = 덮어쓴 마켓 전체(보낸 것으로 통째 바꾼다) · {마켓: {rate?, add_price?}} · 빈 객체·null 이면 기본으로
    markets = None
    if "markets" in data:
        raw = data.get("markets")
        if raw is None:
            raw = {}
        if not isinstance(raw, dict) or set(raw) - {k for k, _l in SETUP_MARKETS}:
            return jsonify(ok=False, code="BAD_REQUEST", field="markets",
                           error="markets 는 {마켓: {rate, add_price}} 이고 마켓은 6마켓 코드만 됩니다."), 400
        markets = {}
        for key, m in raw.items():
            if m is None:
                continue
            if not isinstance(m, dict) or set(m) - {"rate", "add_price"}:
                return jsonify(ok=False, code="BAD_REQUEST", field="markets",
                               error="마켓 값은 {rate, add_price} 만 받습니다."), 400
            one = {}
            if m.get("rate") is not None:
                one["rate"] = _setup_rate(m["rate"])
                if one["rate"] is None:
                    return jsonify(market=key, **bad_rate), 400
            if m.get("add_price") is not None:
                one["add_price"] = _setup_add(m["add_price"])
                if one["add_price"] is None:
                    return jsonify(market=key, **bad_add), 400
            if one:
                markets[key] = one
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        row = _setup_row(conn, x_user)
        contact = None
        if "contact" in data:
            contact, err = _setup_contact(data.get("contact"), _contact_saved(row))
            if err:
                return jsonify(ok=False, code="BAD_REQUEST", **err), 400
        if not ({"rate", "add_price", "markets"} & set(data)):        # 연락처만 — 배수 저장 여부(prefs_saved)는 건드리지 않는다
            _setup_write(conn, x_user, contact=contact)
            return jsonify(setup_view(conn, x_user))
        prefs = _setup_prefs_from(_json((row or {"prefs_json": ""})["prefs_json"]))
        if "rate" in data:
            prefs["rate"] = _setup_rate(data.get("rate"))
            if prefs["rate"] is None:
                return jsonify(**bad_rate), 400
        if "add_price" in data:
            prefs["add_price"] = _setup_add(data.get("add_price"))
            if prefs["add_price"] is None:
                return jsonify(**bad_add), 400
        if markets is not None:
            prefs["markets"] = markets
        _setup_write(conn, x_user, prefs=prefs, contact=contact)
        return jsonify(setup_view(conn, x_user))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 공간 확보 — 세트 시작 전 피클이 scripts/speedgo_cleanup.py 로 안 팔린 상품을 지워 마켓 등록 한도 자리를 만든다
#
#   GET  api/cleanup               → 켜짐·확인·계획·등록 수·마지막 결과·막대(bars)
#   처음부터 켜져 있다(_cleanup_on) — 단 지우는 것은 되돌릴 수 없어, 확인 전에는 피클이 지울 수만 세어(dry_run 보고) 카드에 보이고 회원이 한 번 [켜기]를 누른 뒤부터 지운다.
#   사업자(도매매 계정)마다 따로 — 계정을 바꾸면 앞 사업자의 줄을 치워 두고 그 사업자의 줄을 되살린다(cleanup_swap)
#   POST api/cleanup/prefs         {on?, plan?, agreed?}  범위 검사 · 확인 창에서 [켜기](on+agreed)를 눌러야 confirmed=true —
#                                  그 전엔 켜져 있어도 지우지 않는다. 확인한 계획을 넓히려면 다시 확인(409 NEED_AGREE)
#   plan 의 limit = 계산에 쓰는 값(한도 자동 맞춤이 켜져 있으면 실제 한도) · user_plan 의 limit = 사용자가 적은 값
#   POST api/cleanup/report        스크립트 출력 JSON 그대로(16KB) — registered·last 를 화이트리스트로 다시 짠다
#   흐름은 guides/speedgo-curation-rules.md «세트 시작 전 공간 확보»
# --------------------------------------------------------------------------
CLEANUP_MARKETS = ("smartstore", "coupang", "elevenst", "lotteon", "iac", "gmkt")
CLEANUP_LABELS = dict(SETUP_MARKETS)
CLEANUP_LIMIT_DEFAULT = {"smartstore": 10000, "coupang": 10000, "elevenst": 5000,
                         "lotteon": 2000, "iac": 2000, "gmkt": 2000}
CLEANUP_PLAN_DEFAULT = {"mode": "ratio", "pct": 90, "max": 500, "count": 50}
CLEANUP_KINDS = ("stopsell", "error", "old")       # 판매중지 · 전송실패 · 오래된 상품
CLEANUP_STAGE_RE = re.compile(r"^[a-z_]{1,24}$")


def _cleanup_int(value, low, high, step=1):
    num = _setup_float(value)
    if num is None or num != int(num) or not low <= num <= high or int(num) % step:
        return None
    return int(num)


# 필드 → (검사, 틀렸을 때 안내)
CLEANUP_PLAN_FIELDS = {
    "mode": (lambda v: v if v in ("ratio", "count") else None, "방식은 ratio(비율) 또는 count(개수)입니다."),
    "pct": (lambda v: _cleanup_int(v, 50, 100), "비율은 50~100 정수(%)입니다."),
    "max": (lambda v: _cleanup_int(v, 1, 5000), "마켓당 최대는 1~5000 정수입니다."),
    "count": (lambda v: _cleanup_int(v, 10, 500, 10), "개수는 10~500, 10 단위입니다."),
}
# 마켓이 «등록 개수가 찼다»고 거절한 글(숫자·계정명은 바뀐다) — 여기 없는 마켓·문구는 개수 한도인지 몰라 배우지 않는다
_ESM_FULL = r"최대\s*판매수량\s*정책을\s*위반"
CLEANUP_FULL_RE = {"smartstore": re.compile(r"^\s*limit_full\b|상품\s*등록\s*한도를\s*초과"),
                   "coupang": re.compile(r"^\s*limit_full\b|등록이\s*허용된\s*총\s*상품\s*수량"),
                   "elevenst": re.compile(r"^\s*limit_full\b|판매\s*중인\s*상품은\s*최대\s*[\d,]+\s*개까지"),
                   "iac": re.compile(r"^\s*limit_full\b|" + _ESM_FULL), "gmkt": re.compile(r"^\s*limit_full\b|" + _ESM_FULL)}
CLEANUP_FULL_FRESH = 2 * 3600       # 거절 뒤 이 안에 센 수만 «막힌 그때의 등록 수»로 본다
CLEANUP_CLOCK_SLACK = 60            # 세는 기기와 이 서버의 시계 차이
CLEANUP_GROW_SEC = 7 * 86400        # 이만큼 거절이 없으면 한도의 2%씩 다시 올려 본다


def cleanup_plan_from(raw, used=(), auto=False):
    """저장된 계획 → 기본값을 채운 모양(틀린 칸은 기본값). used·auto = 스위치를 한 번도 안 만졌을 때 켠 것으로 보여 줄 마켓·한도 자동 맞춤."""
    raw = raw if isinstance(raw, dict) else {}
    plan = {"auto": raw["auto"] if isinstance(raw.get("auto"), bool) else auto}
    for name, (check, _msg) in CLEANUP_PLAN_FIELDS.items():
        value = check(raw.get(name)) if name in raw else None
        plan[name] = CLEANUP_PLAN_DEFAULT[name] if value is None else value
    given = raw.get("markets") if isinstance(raw.get("markets"), dict) else {}
    plan["markets"] = {}
    for key in CLEANUP_MARKETS:
        m = given.get(key) if isinstance(given.get(key), dict) else {}
        limit = _cleanup_int(m.get("limit"), 1, 100000)
        plan["markets"][key] = {"on": m["on"] if isinstance(m.get("on"), bool) else key in used,
                                "limit": CLEANUP_LIMIT_DEFAULT[key] if limit is None else limit}
    return plan


def cleanup_learned(limits, market, limit, ts):
    """이 마켓의 실제 한도 (값, 맞춘 때) — 거절 없이 7일이 지날 때마다 한도의 2%씩 올려 보고, 사용자 한도에 닿으면 None."""
    rec = limits.get(market) or {}
    if not rec.get("n"):
        return None
    steps = max(0, ts - rec["since"]) // CLEANUP_GROW_SEC
    value = rec["n"] + steps * -(-limit // 50)
    return (value, rec["since"] + steps * CLEANUP_GROW_SEC) if value < limit else None


def cleanup_effective(plan, limits, ts):
    """계산에 쓰는 계획(스크립트에 주는 모양) — 한도 자동 맞춤이 켜져 있으면 limit 자리에 실제 한도를 넣는다."""
    out = {k: v for k, v in plan.items() if k != "auto"}
    out["markets"] = {}
    for key, m in plan["markets"].items():
        got = cleanup_learned(limits, key, m["limit"], ts) if plan["auto"] else None
        out["markets"][key] = dict(m, limit=got[0] if got else m["limit"])
    return out


def _cleanup_limits(row):
    """저장된 {마켓: {n 실제 한도, since 맞춘 때, full 마지막 개수 거절}}."""
    raw = _json(row["limits_json"]) if row else None
    return raw if isinstance(raw, dict) else {}


def cleanup_full_seen(conn, x_user, notes):
    """전송 결과 {마켓: 거절 글} — 개수 한도로 막힌 마켓을 적어 둔다. 실제 한도는 그 뒤에 센 등록 수로 정한다(cleanup_learn)."""
    full = [m for m, note in notes.items() if m in CLEANUP_FULL_RE and CLEANUP_FULL_RE[m].search(_text(note, 300))]
    if not full:
        return
    row, ts = _cleanup_row(conn, x_user), now()
    limits, plan = _cleanup_limits(row), cleanup_plan_from(_json(row["plan_json"]) if row else None)
    for m in full:
        got = cleanup_learned(limits, m, plan["markets"][m]["limit"], ts)
        limits[m] = dict({"n": got[0]} if got else {}, since=ts, full=ts)      # 막혔으니 7일을 다시 센다
    _cleanup_write(conn, x_user, limits_json=json.dumps(limits))


def cleanup_learn(limits, plan, counts, gone, counted, ts):
    """새로 센 등록 수로 실제 한도를 맞춘다 — 거절 바로 뒤에 센 수면 그 수로, 알던 것보다 많이 올라가 있으면 올린다.

    gone = 이번 보고에서 지운 마켓(거절 때의 수가 아니다) · counted = 센 때."""
    out = {m: dict(rec) for m, rec in limits.items()}
    for m, rec in out.items():
        if m in gone:
            rec.pop("full", None)
        limit, reg, full = plan["markets"][m]["limit"], counts.get(m), rec.get("full")
        got = cleanup_learned(limits, m, limit, ts)
        if not reg or counted < (full or rec["since"]) - CLEANUP_CLOCK_SLACK:
            continue
        if full and counted - full <= CLEANUP_FULL_FRESH and reg * 2 >= limit:
            rec.update(n=reg, since=ts)
            del rec["full"]
        elif got and reg > got[0]:
            rec.update(n=reg, since=ts)
    return out


def _cleanup_plan_input(raw, current, using):
    """POST 로 받은 계획(보낸 칸만)을 current 위에 얹는다 — (계획, 오류문). using = 지금 계산에 쓰는 계획."""
    if not isinstance(raw, dict) or set(raw) - (set(CLEANUP_PLAN_FIELDS) | {"markets", "auto"}):
        return None, "plan 은 {mode, pct, max, count, auto, markets} 만 받습니다."
    plan = json.loads(json.dumps(current))
    if "auto" in raw:
        if not isinstance(raw["auto"], bool):
            return None, "한도 자동 맞춤은 true/false 입니다."
        plan["auto"] = raw["auto"]
    for name, (check, msg) in CLEANUP_PLAN_FIELDS.items():
        if name in raw:
            value = check(raw[name])
            if value is None:
                return None, msg
            plan[name] = value
    if "markets" in raw:
        given = raw["markets"]
        if not isinstance(given, dict) or set(given) - set(CLEANUP_MARKETS):
            return None, "markets 는 6마켓 코드(smartstore·coupang·elevenst·lotteon·iac·gmkt)만 됩니다."
        for key, m in given.items():
            if not isinstance(m, dict) or set(m) - {"on", "limit"}:
                return None, "마켓 값은 {on, limit} 만 받습니다."
            if "on" in m:
                if not isinstance(m["on"], bool):
                    return None, "마켓 켜기는 true/false 입니다."
                plan["markets"][key]["on"] = m["on"]
            if "limit" in m:
                limit = _cleanup_int(m["limit"], 1, 100000)
                if limit is None:
                    return None, "%s 한도는 1~100000 정수입니다." % CLEANUP_LABELS[key]
                # 앞 판 화면은 plan 을 그대로 되보낸다(auto 를 모른다) — 실제 한도가 사용자 한도로 저장되지 않게
                if "auto" in raw or limit != using["markets"][key]["limit"]:
                    plan["markets"][key]["limit"] = limit
    return plan, None


def _cleanup_counts(raw):
    """{마켓: 개수} — 6마켓 코드와 0 이상 정수만."""
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    for key in CLEANUP_MARKETS:
        n = raw.get(key)
        if isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 10 ** 7:
            out[key] = n
    return out


def cleanup_last_from(report, ts):
    """스크립트 출력 → 마지막 결과(화이트리스트)."""
    result = report.get("result") if isinstance(report.get("result"), dict) else {}
    failed = []
    for item in report.get("failed") if isinstance(report.get("failed"), list) else []:
        if not isinstance(item, dict) or item.get("market") not in CLEANUP_MARKETS:
            continue
        stage = item.get("stage") if isinstance(item.get("stage"), str) and CLEANUP_STAGE_RE.match(item["stage"]) else ""
        reason = item.get("reason") if isinstance(item.get("reason"), str) else ""
        failed.append({"market": item["market"], "stage": stage,
                       "reason": SETUP_SECRETISH_RE.sub("…", " ".join(reason.split()))[:80]})
        if len(failed) >= len(CLEANUP_MARKETS) * 3:
            break
    return {"at": ts, "dry_run": report.get("dry_run") is not False,     # 모르면 미리보기로 본다(안전 쪽)
            "result": {kind: _cleanup_counts(result.get(kind)) for kind in CLEANUP_KINDS},
            "failed": failed}


def cleanup_bars(user_plan, registered, limits=None):
    out, ts = [], now()
    plan = cleanup_effective(user_plan, limits or {}, ts)
    for key in CLEANUP_MARKETS:
        m, user = plan["markets"][key], user_plan["markets"][key]["limit"]
        reg = registered.get(key)
        # 스크립트와 같은 셈 — 남길 수 = ceil(한도 × pct / 100)
        keep = -(-m["limit"] * plan["pct"] // 100) if plan["mode"] == "ratio" else None
        # 다음 세트 때 지울 수(켠 마켓만 · 주문이력없음 수는 몰라 상한으로만 자른다)
        trim = 0
        if m["on"] and reg:
            trim = min(max(0, reg - keep), plan["max"]) if keep is not None else min(plan["count"], reg)
        # 공간 확보를 쓰면 한도 근처가 평상시다 — 등록이 막히는 한도 이상(full)만 경고, 지울 게 있으면 trim
        state = ("unknown" if reg is None else "full" if reg >= m["limit"] else "trim" if trim else "ok")
        out.append({"market": key, "label": CLEANUP_LABELS[key], "on": m["on"], "registered": reg,
                    "limit": m["limit"], "keep": keep, "trim": trim, "state": state,
                    # 실제 한도를 쓰는 마켓만 — 스피드고가 모르는 상품 수 · 맞춘 때
                    "auto": {"outside": user - m["limit"], "at": cleanup_learned(limits, key, user, ts)[1]} if m["limit"] < user else None})
    return out


def _cleanup_bars_both(plan, registered, limits):
    """확인 창의 «한도 자동 맞춤» 스위치를 켰을 때·껐을 때의 막대."""
    return {name: cleanup_bars(dict(plan, auto=auto), registered, limits) for name, auto in (("auto", True), ("manual", False))}


def _cleanup_stored(plan, given, stored, agreed):
    """저장할 계획 — 직접 정한 적 없는 마켓의 on 은 적지 않는다(«그냥 기본값»과 «직접 끔»을 가르려고)."""
    had = (stored or {}).get("markets") or {}
    for key, m in plan["markets"].items():
        told = ((given.get("markets") or {}).get(key) or {}).get("on")
        if not (isinstance((had.get(key) or {}).get("on"), bool) or (m["on"] if agreed else isinstance(told, bool))):
            del m["on"]
    if agreed and "auto" not in given:             # 이 스위치를 못 본 확인(앞 판 화면)은 자동 맞춤에 동의한 게 아니다
        plan["auto"] = False
    elif "auto" not in given and "auto" not in (stored or {}):
        del plan["auto"]
    return json.dumps(plan, ensure_ascii=False)


def _cleanup_wider(old, new):
    """새 계획이 더 많이 지울 수 있나 — 한도 자동 맞춤을 켬 · 마켓을 더 켬 · 한도·비율을 낮춤 · 한 번에 지울 수를 늘림 · 방식을 바꿈."""
    on = [k for k in CLEANUP_MARKETS if new["markets"][k]["on"]]
    more = ("count",) if new["mode"] == "count" else ("max",)
    return new["auto"] and not old["auto"] or any(not old["markets"][k]["on"] or new["markets"][k]["limit"] < old["markets"][k]["limit"] for k in on) or bool(on) and (
        new["mode"] != old["mode"] or new["mode"] == "ratio" and new["pct"] < old["pct"] or any(new[k] > old[k] for k in more))


def cleanup_used(conn, x_user, registered):
    """이 사람이 쓰는 마켓 — 스피드고 세팅에서 연결됐거나 등록 수가 1 이상. 모르면 빈 목록."""
    state = setup_view(conn, x_user)["state"]
    linked = {m.get("market") for m in state.get("markets") or [] if m.get("status") == "connected"}
    return [k for k in CLEANUP_MARKETS if k in linked or registered.get(k)]


def _cleanup_row(conn, x_user):
    return conn.execute("SELECT * FROM cleanup_plan WHERE x_user=? AND biz=?", (x_user, SETUP_BIZ)).fetchone()


def _cleanup_on(row):
    """켜져 있나 — 한 번도 정한 적 없으면 켜진 것이다. 직접 끈 회원은 plan_json 이 남아 있어 꺼진 채로 둔다."""
    return row is None or bool(row["enabled"]) or not row["plan_json"]


def cleanup_swap(conn, x_user, old_id, new_id):
    """도매매 계정이 old → new 로 바뀐다 — 앞 사업자의 설정·등록 수를 그 이름으로 치워 두고, 새 사업자 것이 있으면 되살린다."""
    old, new = "id:" + old_id.lower(), "id:" + new_id.lower()
    if old == new:
        return
    conn.execute("DELETE FROM cleanup_plan WHERE x_user=? AND biz=?", (x_user, old))
    conn.execute("UPDATE cleanup_plan SET biz=? WHERE x_user=? AND biz=?", (old, x_user, SETUP_BIZ))
    conn.execute("UPDATE cleanup_plan SET biz=? WHERE x_user=? AND biz=?", (SETUP_BIZ, x_user, new))


def cleanup_summary(row):
    """예약 실행(api/load · api/schedule · 내보내기)이 읽는 요약."""
    return {"on": _cleanup_on(row), "confirmed": bool(row and row["enabled"] and row["confirmed"]),
            "plan": cleanup_effective(cleanup_plan_from(_json(row["plan_json"]) if row else None), _cleanup_limits(row), now())}


def cleanup_view(conn, x_user):
    row = _cleanup_row(conn, x_user)
    out = cleanup_summary(row)
    reg = (_json(row["registered_json"]) if row else None) or {}
    registered = _cleanup_counts(reg.get("counts"))
    used = cleanup_used(conn, x_user, registered)
    raw, limits = _json(row["plan_json"]) if row else None, _cleanup_limits(row)
    # 확인 창에 보일 기본값(쓰는 마켓·자동 맞춤 켬) — 이미 확인한 계획은 저절로 넓히지 않는다
    plan = cleanup_plan_from(raw) if out["confirmed"] else cleanup_plan_from(raw, used, True)
    out.update(ok=True, used=used, plan=cleanup_effective(plan, limits, now()), user_plan=plan,
               bars_both=_cleanup_bars_both(plan, registered, limits), registered=registered, registered_at=int(reg.get("at") or 0),
               last=(_json(row["last_json"]) if row else None) or None,
               bars=cleanup_bars(plan, registered, limits),
               updated_at=int(row["updated_at"] or 0) if row else 0)
    return out


def _cleanup_write(conn, x_user, **cols):
    """보낸 칸만 고친다 — 정리 보고와 설정 저장이 겹쳐도 서로의 값을 되돌리지 않게."""
    cols["updated_at"] = now()
    conn.execute("INSERT OR IGNORE INTO cleanup_plan(x_user, biz, updated_at) VALUES(?,?,?)", (x_user, SETUP_BIZ, cols["updated_at"]))
    conn.execute("UPDATE cleanup_plan SET %s WHERE x_user=? AND biz=?" % ", ".join("%s=?" % k for k in cols),
                 [int(v) if isinstance(v, bool) else v for v in cols.values()] + [x_user, SETUP_BIZ])
    conn.commit()


@app.get("/api/cleanup")
def cleanup_get():
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        return jsonify(cleanup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/cleanup/prefs")
def cleanup_prefs():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not ({"on", "plan"} & set(data)) or set(data) - {"on", "plan", "agreed"}:
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 값(on · plan)만 보내 주세요."), 400
    if "on" in data and not isinstance(data["on"], bool):
        return jsonify(ok=False, code="BAD_REQUEST", field="on", error="on 은 true/false 입니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "cleanup_prefs", 60, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        row, view, cols = _cleanup_row(conn, x_user), cleanup_view(conn, x_user), {}
        agreed = data.get("agreed") is True and data.get("on") is True          # 확인 창에서 본 계획 그대로 켠다
        if "plan" in data or agreed:
            given = data.get("plan", {})
            plan, err = _cleanup_plan_input(given, view["user_plan"], view["plan"])
            if err:
                return jsonify(ok=False, code="BAD_REQUEST", field="plan", error=err), 400
            # 한도를 직접 고친 마켓은 실제 한도를 새로 배운다
            limits = {m: rec for m, rec in _cleanup_limits(row).items()
                      if plan["markets"][m]["limit"] == view["user_plan"]["markets"][m]["limit"]}
            if view["confirmed"] and not agreed and data.get("on") is not False and _cleanup_wider(view["user_plan"], plan):
                return jsonify(ok=False, code="NEED_AGREE", plan=plan, bars=cleanup_bars(plan, view["registered"], limits),
                               bars_both=_cleanup_bars_both(plan, view["registered"], limits),
                               error="지울 범위가 넓어져요 — 앱을 다시 열어 확인한 뒤 저장해 주세요."), 409
            cols["limits_json"] = json.dumps(limits)
            cols["plan_json"] = _cleanup_stored(plan, given, _json(row["plan_json"]) if row else None, agreed)
        if "on" in data:
            cols["enabled"] = data["on"]
            if not data["on"] and not (row and row["plan_json"]):
                cols.setdefault("plan_json", "{}")          # 직접 껐다는 표시 — 비어 있으면 처음부터 켜진 것으로 본다
            if agreed or not data["on"] or not view["on"]:
                cols["confirmed"] = agreed
        _cleanup_write(conn, x_user, **cols)
        return jsonify(cleanup_view(conn, x_user))
    finally:
        conn.close()


@app.post("/api/cleanup/report")
def cleanup_report():
    if (request.content_length or 0) > SETUP_REPORT_MAX or len(request.get_data()) > SETUP_REPORT_MAX:
        return jsonify(ok=False, code="TOO_LARGE", error="정리 보고가 너무 큽니다(16KB 이하)."), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not ({"registered", "result"} & set(data)):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="speedgo_cleanup.py 출력 JSON(registered · result)을 그대로 보내 주세요."), 400
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        if not rate_ok(conn, x_user, "cleanup_report", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        ts, cols = now(), {}
        row, counts = _cleanup_row(conn, x_user), _cleanup_counts(data.get("registered"))
        limits = _cleanup_limits(row)
        if limits:
            result = cleanup_last_from(data, ts)["result"] if data.get("dry_run") is False else {}
            counted = _epoch(data.get("checked_at") or data.get("at"))
            cols["limits_json"] = json.dumps(cleanup_learn(
                limits, cleanup_plan_from(_json(row["plan_json"])), counts,
                {m for kind in result.values() for m, n in kind.items() if n}, min(ts, counted or ts), ts))
        if counts:                                 # 못 읽은 마켓(로그인 실패 등)은 앞선 값을 둔다
            prev = _cleanup_counts(((_json(row["registered_json"]) if row else None) or {}).get("counts"))
            cols["registered_json"] = json.dumps({"counts": dict(prev, **counts), "at": ts})
        run = _open_run(conn, x_user)
        if "result" in data and run and run["clean"] == "run":       # 세트 안에서 돈 정리 — 라이브 «삭제» 단계도 끝낸다
            last = cleanup_last_from(data, ts)
            _clean_step(conn, x_user, run, "skip" if last.get("dry_run") else "fail" if last.get("failed") else "done")
        if "result" in data:                       # count(등록 수만)에는 result 가 없다 — 마지막 결과는 그대로
            cols["last_json"] = json.dumps(cleanup_last_from(data, ts), ensure_ascii=False)
        _cleanup_write(conn, x_user, **cols)
        return jsonify(cleanup_view(conn, x_user))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 가공 진행 라이브 — 홈 라이브 카드·«가공 공장 라인» 시트
#
#   stage = 지금 들어간 공정: clean → queue → name → image → upload → done (idle = 멈춤·쉬는 중)
#   피클이 보내는 것 — 공간 확보 직전 {stage:"clean"}(세트당 1번) · 상품마다 시작 직전 {stage:"name"} ·
#   상품명 확정 뒤 {stage:"image"} · 이미지 확정 뒤 {stage:"upload"}. 실패하면 그 공정에 state:"fail".
#   나머지는 서버가 스스로 남긴다: schedule/run start → queue · end → idle · curation/log → done · cleanup/report → 삭제 끝.
#   세부 한 줄 {detail, n?, total?, stage?} — 신호 줄을 남기지 않고 큰 단계 아래 한 줄만 바꾼다. stage = 이 줄이 속한
#   큰 단계(없으면 지금 단계) · 큰 단계가 바뀌면 안 보인다. 병렬로 도는 일(Flow 이미지 대기)도 이 한 줄로만 보인다.
#   큰 6단계는 세트 전체의 일괄 단계 — 상품별 상태(run.items)에서 셈한다(피클은 20개를 단계별로 한꺼번에 돈다).
#   AI 신호가 없어도 서버가 아는 것으로 움직인다: queue/next 의 블록 → 상품 카드 · sets/start 결제 확인 → 상품명 단계 ·
#   후보 조회·가공 기록·이미지 저장 → 세부 줄(live_auto) · sets/finish 정산·블록 반납 → 세트 끝.
#   응답 stop:true = 사용자가 [중단하기]를 눌렀다 — 지금 상품까지만 하고 새 상품을 시작하지 않는다.
#   GET api/live → 지금 상태 + 최근 신호 + 오늘 완료 수·목표·세트 + 공정별 평균 소요(초).
#   마지막 신호가 LIVE_IDLE_SEC 넘게 없으면 idle 로 본다.
# --------------------------------------------------------------------------
LIVE_STAGES = ("clean", "queue", "name", "image", "upload", "done", "idle")
LIVE_IDLE_SEC = 15 * 60
LIVE_KEEP = 300                      # 한 세트(상품 29개 × 신호 6~8개)를 다 담아야 카드·개수가 맞는다
LIVE_TITLE_MAX = 120
LIVE_CLEAN_ENDS = ("done", "skip", "fail")
LIVE_AVG_DEFAULT = {"queue": 20, "name": 60, "image": 120, "upload": 40, "done": 30}
LIVE_FIELDS = ("item_no", "title", "before_title", "after_title", "thumb", "after_thumb")
LIVE_DETAIL_MAX = 60
LIVE_DETAIL_HOLD = 90                # 밖에서 온 세부 줄은 이만큼 서버가 쓴 줄로 덮지 않는다
LIVE_ITEMS_MAX = 60                  # 한 번에 받는 상품 신호 수
LIVE_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _live_detail(data):
    """세부 한 줄 — 제어문자를 빼고 60자까지, n/total 이 맞으면 끝에 «8/20»."""
    text = " ".join(LIVE_CTRL.sub(" ", _text(data.get("detail"), 400)).split())[:LIVE_DETAIL_MAX]
    n, total = data.get("n"), data.get("total")
    if text and all(isinstance(v, int) and not isinstance(v, bool) for v in (n, total)) and 0 <= n <= total <= 9999 and total:
        text += " %d/%d" % (n, total)
    return text


def _set_detail(conn, x_user, run, text, stage="", outside=False):
    """세부 한 줄을 남긴다 — stage 가 없으면 지금 큰 단계에 붙인다."""
    view = live_run_view(conn, x_user)
    if view and view["run_id"] == run["run_id"]:
        step = stage or next((LIVE_STAGES[i] for i, v in enumerate(view["steps"]) if v == "cur"), "")
        conn.execute("UPDATE schedule_runs SET detail=?, detail_step=?, detail_at=? WHERE x_user=? AND run_id=?",
                     (text, step, now() if outside else 0, x_user, run["run_id"]))
        conn.commit()


def live_auto(conn, x_user, text, item_no=""):
    """앱이 방금 처리한 일로 세부 줄을 바꾼다 — AI 신호가 없어도 화면이 움직이게. 최근에 밖에서 온 줄은 덮지 않는다.

    text 는 글 또는 f(이번 세트 상품 카드 목록, 전체 수) → 글. 실패해도 본 일은 그대로 성공시킨다.
    """
    try:
        run = _open_run(conn, x_user)
        nos = _json(run["nos"]) if run else None
        if not run or item_no and nos and item_no not in nos:          # 세트 밖의 단건 수정
            return
        conn.execute("UPDATE schedule_runs SET beat_at=?, news_at=? WHERE x_user=? AND run_id=?", (now(), now(), x_user, run["run_id"]))
        conn.commit()
        if now() - run["detail_at"] < LIVE_DETAIL_HOLD:
            return
        if callable(text):
            text = text(_live_items(conn, x_user, run["started_at"], now()), run["items"] or SCHEDULE_SET_SIZE)
        _set_detail(conn, x_user, run, text)
    except Exception:          # 화면은 보기용 — 본 기록을 깨뜨리지 않는다
        conn.rollback()


def _live_count(label, key):
    """live_auto 용 — «이미지 저장 3/17»."""
    return lambda items, total: "%s %d/%d" % (label, min(total, sum(1 for i in items if i[key])), total)


def _live_engine(raw):
    """대표이미지를 무엇으로 몇 장 만들었나 — {flow, own, crop, unknown(출처 기록 없음), why}."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: _set_count(raw.get(k)) or 0 for k in ("flow", "own", "crop", "unknown")}
    return dict(out, why=_label(raw.get("why"), 60)) if sum(out.values()) else None


def _live_title(value):
    return " ".join(_text(value, 400).split())[:LIVE_TITLE_MAX]


def _live_image(value):
    """화면에 그릴 수 있는 상대경로만 — 도매매 CDN 주소는 기존 썸네일 프록시로 바꾼다. 그 밖은 버린다."""
    rel = _rel_image(value)
    if rel:
        return rel
    url = _thumb_url(value)
    return "api/sourcing/thumb?url=" + quote(url, safe="") if url else ""


def _open_run(conn, x_user):
    """지금 도는 세트(끝 보고 없고 마지막 신호가 SCHEDULE_RUN_STALE 안) — 없으면 None."""
    return conn.execute("SELECT * FROM schedule_runs WHERE x_user=? AND ended_at=0 AND MAX(started_at, beat_at)>?"
                        " ORDER BY started_at DESC, rowid DESC LIMIT 1", (x_user, now() - SCHEDULE_RUN_STALE)).fetchone()


def _clean_step(conn, x_user, run, state):
    """삭제 단계를 끝낸다(done·skip·fail) — 블록을 받기 전이었으면 다음 공정은 대기열."""
    conn.execute("UPDATE schedule_runs SET clean=? WHERE x_user=? AND run_id=?", (state, x_user, run["run_id"]))
    conn.commit()
    if not run["paid_at"]:
        live_record_quiet(conn, x_user, "queue")


def live_record(conn, x_user, stage, **fields):
    """신호 한 건 — 보낸 칸만 다듬어 넣고 사람마다 최근 LIVE_KEEP 건만 남긴다."""
    row = {"item_no": _item_no(fields.get("item_no")),
           "title": _live_title(fields.get("title")),
           "before_title": _live_title(fields.get("before_title")),
           "after_title": _live_title(fields.get("after_title")),
           "thumb": _live_image(fields.get("thumb")),
           "after_thumb": _live_image(fields.get("after_thumb"))}
    conn.execute("INSERT INTO live_signals(x_user, ts, stage, state, %s) VALUES(?,?,?,?,?,?,?,?,?,?)"
                 % ", ".join(LIVE_FIELDS),
                 [x_user, now(), stage, "fail" if fields.get("state") == "fail" else ""] + [row[k] for k in LIVE_FIELDS])
    conn.execute("DELETE FROM live_signals WHERE x_user=? AND id NOT IN"
                 " (SELECT id FROM live_signals WHERE x_user=? ORDER BY id DESC LIMIT ?)",
                 (x_user, x_user, LIVE_KEEP))
    conn.commit()


def live_record_quiet(conn, x_user, stage, **fields):
    """다른 보고(curation/log·schedule/run)에 붙은 자동 신호 — 실패해도 본 보고는 그대로 성공시킨다."""
    try:
        live_record(conn, x_user, stage, **fields)
    except Exception:          # 라이브는 보기용 — 본 기록을 깨뜨리지 않는다
        conn.rollback()


def _live_today(conn, x_user):
    ymd = workday_kst()
    rows = conn.execute("SELECT created_at FROM curation_logs WHERE x_user=? AND created_at>?",
                        (x_user, now() - 2 * 86400)).fetchall()
    done = sum(1 for r in rows if workday_kst(int(r["created_at"] or 0)) == ymd)
    sched = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
    view, prog = _schedule_body(conn, x_user, sched)
    return {"done": done, "goal": int(view["goal_sets"]) * SCHEDULE_SET_SIZE,
            "sets_done": int(prog["today_done_sets"]), "sets_goal": int(view["goal_sets"]),
            "running": bool(prog["running"]), "resting": bool(prog["resting"]),
            "stopped": bool(prog["stopped"]), "next_at": int(prog["next_at"])}


def _live_items(conn, x_user, start, end):
    """이번 세트 상품별 상태 — 처음 신호가 온 순서의 역순(새 상품이 위).

    name = 새 이름이 왔다 · image = 새 이미지가 확정됐다(upload 신호 또는 기록의 after_image)
    saved = 상품명 기록(done)과 이미지 확정이 둘 다 끝났다 · fail = 실패 신호가 왔고 아직 저장 전
    """
    rows = conn.execute("SELECT * FROM live_signals WHERE x_user=? AND item_no!='' AND ts>=? AND ts<=? ORDER BY id",
                        (x_user, start, end)).fetchall()
    items = {}
    for r in rows:
        it = items.setdefault(r["item_no"], {"item_no": r["item_no"], "first": r["id"], "logged": False,
                                             "name": False, "image": False, "fail": False})
        for k in ("before_title", "after_title", "thumb", "after_thumb"):
            if r[k]:
                it[k] = r[k]
        it["name"] = it["name"] or bool(r["after_title"])
        it["image"] = it["image"] or r["stage"] == "upload" and not r["state"] or bool(r["after_thumb"])
        it["logged"] = it["logged"] or r["stage"] == "done" and not r["state"] and bool(r["after_title"])
        if r["state"] == "fail":
            it["fail"] = True
    out = []
    for it in sorted(items.values(), key=lambda x: -x["first"]):
        saved = it["logged"] and it["image"]
        out.append({"item_no": it["item_no"], "logged": it["logged"], "title": it.get("after_title") or "", "before_title": it.get("before_title") or "",
                    "thumb": it.get("after_thumb") or it.get("thumb") or "", "name": it["name"], "image": it["image"],
                    "saved": saved, "fail": it["fail"] and not saved})
    return out


def _live_steps(clean, ended, items, total, paid=False):
    """큰 6단계 = 세트 전체가 지금 일괄로 하는 단계. 완료는 세트 끝 보고가 와야만."""
    head = ["cur" if clean == "run" else clean or "todo"]
    if ended:
        return head + ["done"] * 5
    if clean == "run" and not items and not paid:
        return head + ["todo"] * 5
    if not items and not paid:                  # 결제가 확인됐으면 상품명 단계가 시작된 것(끝난 것은 아니다)
        return head + ["cur"] + ["todo"] * 4
    # 단계 k(1 상품명 · 2 이미지 · 3 저장)는 전체가 넘겼거나(실패·제외 포함) 어느 상품이 그 다음 단계로 갔으면 끝
    rank = [3 if i["saved"] else 2 if i["image"] else 1 if i["name"] else 0 for i in items]
    out = [i["fail"] or bool(i.get("result")) for i in items]
    top = max(rank, default=0)
    cur = next((1 + k for k in (1, 2, 3) if not (top > k or sum(1 for r, o in zip(rank, out) if r >= k or o) >= total)), 5)
    return head + ["done" if i < cur else "cur" if i == cur else "todo" for i in range(1, 6)]


def live_run_view(conn, x_user):
    """작업 화면이 보는 «이번 세트» — 오늘 마지막 세트 하나. 없으면 None.

    state: running 도는 중 · ended 끝 보고 옴 · lost 끝 보고 없이 신호가 끊김.
    clean: run·done·skip·fail · unknown = 시작 신호만 오고 결과가 없음 · '' = 아직.
    """
    run = conn.execute("SELECT * FROM schedule_runs WHERE x_user=? AND (ymd=? OR (ended_at=0 AND MAX(started_at, beat_at)>?))"
                       " ORDER BY started_at DESC, rowid DESC LIMIT 1",      # 04:00 을 넘겨 도는 세트도 놓치지 않는다
                       (x_user, workday_kst(), now() - SCHEDULE_RUN_STALE)).fetchone()
    if run is None:
        return None
    seen, ended, clean = max(run["started_at"], run["beat_at"]), run["ended_at"], run["clean"]
    state = "ended" if ended else "running" if now() - seen < LIVE_LOST_AFTER else "lost"
    if not clean and not (_cleanup_row(conn, x_user) or {"enabled": 0})["enabled"]:
        clean = "skip"                                   # 공간 확보를 꺼 두었다
    items = _live_items(conn, x_user, run["started_at"], ended or now())
    try:
        results = json.loads(run["results"] or "{}")
    except ValueError:
        results = {}
    results = results if isinstance(results, dict) else {}
    skips, nos = run_skips(run), _json(run["nos"]) or []
    # 카드 결과 = 추가 상품으로 건너뛴 블록 상품(완료 보고 전에도 «건너뜀·추가 상품») + 완료 보고
    marks = dict({no: ["excluded", why, ""] for no, why in skips.items() if no in nos}, **results)
    if marks:                                            # 완료 보고(finish)에 온 상품별 결과를 카드에도 — 신호가 없던 상품은 카드를 더한다
        known = {i["item_no"] for i in items}
        items += [{"item_no": no, "title": "", "before_title": "", "thumb": "", "name": False, "image": False,
                   "saved": False, "fail": False} for no in marks if no not in known]
        for i in items:
            st, why, raw = (list(marks.get(i["item_no"]) or []) + ["", "", ""])[:3]
            i["result"], i["reason"], i["reason_text"] = st, why, raw
    if not clean and (ended or items or run["paid_at"]):
        clean = "skip"
    elif clean == "run" and ended:                       # 삭제는 이미지를 기다리는 동안 다른 단계와 함께 돈다 — 끝까지 결과가 없을 때만 모름
        clean = "unknown"
    total = run["items"] or SCHEDULE_SET_SIZE
    steps = _live_steps(clean, ended, items, total, run["paid_at"] > 0)
    if not ended:                                        # 받은 블록의 나머지 상품 — 아직 시작 전
        known = {i["item_no"] for i in items}
        items += [{"item_no": no, "title": "", "before_title": "", "thumb": "", "name": False, "image": False,
                   "saved": False, "fail": False, "todo": True} for no in nos if no not in known]
    # 도는 동안 개수는 카드와 같은 근거(저장까지 끝난 상품) · 완료 보고·정산 뒤엔 서버가 센 수
    done = run["done_items"] if run["done_items"] >= 0 else sum(1 for i in items if i["saved"])
    step = next((s for s, st in reversed(list(zip(LIVE_STAGES, steps))) if st == "cur"), "")
    notice = _json(run["key_notice"])
    return {**({"code": KEY_NEEDED, "notice": notice} if notice else {}),
            "run_id": run["run_id"], "state": state, "started_at": run["started_at"], "ended_at": ended, "seen_at": seen,
            "stop": run["stop_at"] > 0, "clean": clean, "supplier": run["supplier"], "note": run["note"],
            "done": done, "failed": run["failed"], "total": total, "steps": steps, "items": items,
            "detail": run["detail"] if step and run["detail_step"] == step else "",
            "result": _live_result(results, ended, total, done, run["failed"]), "skipped": _live_skipped(skips, results, nos, total),
            "paid": run["paid_at"] > 0, "settled": run["settled_at"] > 0, "news_at": max(run["started_at"], run["news_at"]), "engine": _live_engine(_json(run["engine"])),
            "warn": gift_warn_text(run["warn"], ended)}


def _live_skipped(skips, results, nos, total):
    """«작업 17/20 · 건너뜀 3 — 추가 상품 1 · 품절 1 · 이미 전송 1» — 칸(cell) = 받은 블록 + 서버가 칸에서 뺀 것.
    건너뜀 = 칸에서 뺀 것 ∪ 추가 상품 ∪ 완료 보고의 제외(한 상품은 한 번만 · 앞의 사유가 이긴다). 없으면 None."""
    why = dict(skips)
    for no, v in results.items():
        if isinstance(v, list) and v and v[0] == "excluded":
            why.setdefault(no, (v[1:2] or ["other"])[0] or "other")
    if not why:
        return None
    count = {}
    for r in why.values():
        count[r] = count.get(r, 0) + 1
    return {"cell": total + sum(1 for no in skips if no not in nos), "n": len(why),
            "reasons": [{"reason": k, "n": n} for k, n in sorted(count.items(), key=lambda kv: -kv[1])],
            "items": [{"no": no, "reason": r} for no, r in list(why.items())[:QUEUE_BLOCK_MAX * 2]]}


def _live_result(results, ended, total, done, failed):
    """끝난 세트의 실제 상태 — 완료·제외(사유)·실패 · 아무 보고 없는 상품만 «결과 미확인»(왜 모르는지와 함께)."""
    if not results and not ended:
        return None
    count = {}
    reasons = {}
    for st, why in (v[:2] for v in results.values() if isinstance(v, list) and len(v) >= 2):
        count[st] = count.get(st, 0) + 1
        if st in ("excluded", "failed"):
            reasons[(st, why or "other")] = reasons.get((st, why or "other"), 0) + 1
    if results:
        done, failed = count.get("done", 0) + count.get("sent", 0), count.get("failed", 0)
    excluded = count.get("excluded", 0)
    unknown = max(0, total - done - excluded - failed)
    why = "" if not unknown else "partial" if results else "no_finish"
    top = sorted(reasons.items(), key=lambda kv: -kv[1])[:4]
    return {"done": done, "excluded": excluded, "failed": failed, "unknown": unknown, "why": why,
            "reasons": [{"state": k[0], "reason": k[1], "n": n} for k, n in top]}


def live_view(conn, x_user):
    rows = conn.execute("SELECT * FROM live_signals WHERE x_user=? ORDER BY id DESC",
                        (x_user,)).fetchall()
    ts = now()
    cur = {"stage": "idle", "state": "", "since": 0, "active": False}
    cur.update({k: "" for k in LIVE_FIELDS})
    if rows:
        last = rows[0]
        cur.update(stage=last["stage"], state=last["state"], since=int(last["ts"]))
        cur["active"] = last["stage"] != "idle" and ts - int(last["ts"]) < LIVE_IDLE_SEC
        if not cur["active"]:
            cur["stage"] = "idle"
        # 같은 상품의 앞 신호에서 빈 칸을 채운다(이름은 image 신호, 새 썸네일은 upload 신호에 온다)
        for r in rows if last["item_no"] else rows[:1]:
            if r["item_no"] != last["item_no"]:
                break
            for k in LIVE_FIELDS:
                if not cur[k] and r[k]:
                    cur[k] = r[k]
    # 공정별 평균 소요 = 그 신호부터 다음 신호까지(1초~30분만), 없으면 기본값
    spans = {}
    asc = list(reversed(rows))
    for a, b in zip(asc, asc[1:]):
        gap = int(b["ts"]) - int(a["ts"])
        # 대기열은 세트 시작 때 남고 곧 삭제로 넘어가기도 한다 — 그 짧은 틈과 실패한 공정은 평균에 넣지 않는다
        if a["stage"] in LIVE_AVG_DEFAULT and b["stage"] != "clean" and not a["state"] and 1 <= gap <= 1800:
            spans.setdefault(a["stage"], []).append(gap)
    avg = {k: int(sum(spans[k]) / len(spans[k])) if spans.get(k) else v for k, v in LIVE_AVG_DEFAULT.items()}
    return {"ok": True, "live": cur, "run": live_run_view(conn, x_user), "today": _live_today(conn, x_user),
            "avg": avg, "idle_after": LIVE_IDLE_SEC, "now": ts,
            "sending": send_summary(conn, x_user), "pairing": pairing_view(conn, x_user), **({"precise": precise_bar(conn, x_user)} if PRECISE_SHOW else {})}


@app.get("/api/live")
def live_get():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        body = live_view(conn, x_user)
        conn.commit()
        return jsonify(body)
    finally:
        conn.close()


def _live_item_signal(conn, x_user, run, data):
    stage, state = data["stage"], data.get("state")
    if run and stage == "clean":
        conn.execute("UPDATE schedule_runs SET clean='run' WHERE x_user=? AND run_id=?", (x_user, run["run_id"]))
        if run["paid_at"]:                               # 다른 단계와 함께 도는 중 — «지금 상품»을 밀어내지 않는다
            return
    elif run and state == "fail":
        last = conn.execute("SELECT item_no, state FROM live_signals WHERE x_user=? ORDER BY id DESC LIMIT 1",
                            (x_user,)).fetchone()
        if not (last and last["state"] == "fail" and last["item_no"] == _item_no(data.get("item_no"))):
            conn.execute("UPDATE schedule_runs SET failed=failed+1 WHERE x_user=? AND run_id=?", (x_user, run["run_id"]))
    live_record(conn, x_user, stage, state=state, **{k: data.get(k) for k in LIVE_FIELDS})
    if run and stage == "upload" and state != "fail":
        live_auto(conn, x_user, _live_count("이미지 저장", "image"), _item_no(data.get("item_no")))


@app.post("/api/live")
def live_post():
    """신호 하나 {stage, …} · 세부 줄 {detail, …} · 묶음 {items:[{stage, item_no, …}], detail?, engine?}(한 요청으로 여러 상품)."""
    data = request.get_json(silent=True)
    bulk = isinstance(data, dict) and ("items" in data or "engine" in data)
    items = data.get("items", []) if bulk else []
    only_detail = isinstance(data, dict) and "detail" in data            # 세부 한 줄만 — 신호 줄·큰 단계는 그대로
    good = isinstance(data, dict) and (data.get("stage") in LIVE_STAGES or (only_detail or bulk) and data.get("stage") is None)
    if not good or not isinstance(items, list) or len(items) > LIVE_ITEMS_MAX or not all(
            isinstance(i, dict) and i.get("stage") in ("name", "image", "upload", "done") and _item_no(i.get("item_no")) for i in items):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="stage 는 clean · queue · name · image · upload · done · idle 중 하나입니다(세부 한 줄만이면 detail)."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "live", 60, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        stage, state, run = data.get("stage"), data.get("state"), _open_run(conn, x_user)
        if data.get("run_id"):                           # 번호를 주면 그 세트 — 오래 조용했어도(Flow 대기 등) 끝나지 않았으면 다시 살아난다
            run = conn.execute("SELECT * FROM schedule_runs WHERE x_user=? AND run_id=? AND ended_at=0",
                               (x_user, _text(data["run_id"], 64))).fetchone()
            if run is None:
                return jsonify(ok=False, code="RUN_ENDED", error="끝났거나 없는 세트예요."), 409
        if run:                                          # 진행 신호도 «아직 도는 중» 알림이다
            conn.execute("UPDATE schedule_runs SET beat_at=?, news_at=? WHERE x_user=? AND run_id=?",
                         (now(), now(), x_user, run["run_id"]))
        engine = run and _live_engine(data.get("engine"))
        if engine:
            conn.execute("UPDATE schedule_runs SET engine=? WHERE x_user=? AND run_id=?",
                         (json.dumps(engine, ensure_ascii=False), x_user, run["run_id"]))
        for item in items:
            _live_item_signal(conn, x_user, run, item)
        if only_detail:
            if run:
                _set_detail(conn, x_user, run, _live_detail(data), stage, outside=True)
        elif stage == "clean" and state in LIVE_CLEAN_ENDS:
            if run:
                _clean_step(conn, x_user, run, state)
        elif stage:
            _live_item_signal(conn, x_user, run, data)
        conn.commit()
        return jsonify(ok=True, stop=bool(run and (run["stop_at"] or precise_passed(conn, x_user, run["run_id"]))))
    finally:
        conn.close()


@app.post("/api/live/stop")
def live_stop():
    """[중단하기] — 이 세트(run_id)에만 남긴다. 피클이 다음 신호의 응답(stop)에서 읽고 지금 상품까지만 마친다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    data = request.get_json(silent=True)
    run_id = _text(data.get("run_id"), 41).strip() if isinstance(data, dict) else ""
    conn = db()
    try:
        conn.execute("UPDATE schedule_runs SET stop_at=? WHERE x_user=? AND run_id=? AND ended_at=0 AND stop_at=0",
                     (now(), x_user, run_id))
        conn.commit()
        row = conn.execute("SELECT stop_at, ended_at FROM schedule_runs WHERE x_user=? AND run_id=?",
                           (x_user, run_id)).fetchone()
        if row is None or (row["ended_at"] and not row["stop_at"]):
            return jsonify(ok=False, code="RUN_ENDED", error="이미 끝난 세트예요."), 409
        return jsonify(ok=True, run_id=run_id, stop=True)
    finally:
        conn.close()


@app.get("/api/curation/img/<name>")
def curation_img(name):
    """백엔드가 받아 둔 가공 이미지 — <img src="api/curation/img/…"> 로만 쓰인다.

    데이터 폴더(DATA_DIR/curation/)에 없으면 저장소에 함께 둔 시드 그림(seed/crops/<name>)으로
    대신한다 — 뮤즈에서 git pull 만으로도 «최초·캡쳐·생성» 그림이 그대로 뜨도록.
    """
    if not CURATION_IMG_RE.match(name or ""):
        return jsonify(ok=False, code="BAD_REQUEST", error="이미지 이름이 올바르지 않습니다."), 400
    path = os.path.join(curation_dir(), name)
    if not os.path.isfile(path) or os.path.getsize(path) > CURATION_IMG_MAX:
        path = _seed_crop_file(name)
    if not path or not os.path.isfile(path) or os.path.getsize(path) > CURATION_IMG_MAX:
        return jsonify(ok=False, code="NOT_FOUND", error="이미지를 찾지 못했습니다."), 404
    resp = send_file(path, mimetype="image/jpeg", max_age=86400, conditional=True)
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


# --------------------------------------------------------------------------
# 상태 스냅샷 — GET api/export · POST api/import · 첫 기동 자동 시드
#
# 뮤즈에서는 저장소 사본의 시드로 작업이 이어진다.
# 그래서 피클에서 작업한 «전송전 가공내역 + 설정(use_flow·예약)» 을 JSON 한 장으로
# 내보내고(export) 그대로 다시 심고(import), 빈 DB 로 처음 뜰 때는 저장소에 들어 있는
# seed/nyangamo_state.json (+ seed/crops/*.jpg)을 딱 한 번 자동으로 심는다.
#
#   GET  api/export?images=path|seed|base64&limit=100&biz_id=…   (읽기 전용)
#   POST api/import {schema, app_settings, schedules, curation_logs}
#
# 비밀값(API 토큰·도매꾹 계정·쿠키·세션·연락처)은 스냅샷에 넣지 않는다 — 가공 기록과
# use_flow·예약 설정, 추가 상품 여부·요약만 담는다. 스냅샷 안의 x_user 는 무시하고 늘
# 이 요청의 사용자(X-User / 뮤즈 세션)에게 적재한다(남의 키로 쓰이지 않게).
# --------------------------------------------------------------------------
STATE_SCHEMA = "nyangamo-state/1"
EXPORT_LIMIT_DEFAULT = 100
EXPORT_LIMIT_MAX = 100
EXPORT_BUDGET = 170 * 1024            # 백엔드 응답 한도(192KB) 안쪽 — base64 를 끼워도 넘지 않게
SEED_STATE_NAME = "nyangamo_state.json"
SEED_DIR_ENV = "NYANGAMO_SEED_DIR"
SEED_SKIP_ENV = "NYANGAMO_SKIP_SEED"
SEED_USER_ENV = "NYANGAMO_SEED_USER"
SEED_META_KEY = "seed_done"
SEED_CURATION_MAX = 200               # 한 번에 받아들이는 가공 기록 상한
STATE_IMG_FIELDS = (("before", ("before_image", "before_image_url")),
                    ("after", ("after_image", "after_image_url")),
                    ("crop", ("crop_image", "crop_image_url")),
                    ("banner", ("banner_image", "banner_image_url")))
STATE_SEED_REF_RE = re.compile(r"^(?:\./)?seed/crops/([A-Za-z0-9._-]{1,80})$")


def seed_dir():
    """저장소에 함께 두는 시드 폴더. NYANGAMO_SEED_DIR → app.py 옆 seed/ → 한 단계 위 seed/.
    """
    raw = (os.environ.get(SEED_DIR_ENV) or "").strip()
    if raw:
        return raw
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (here, os.path.dirname(here)):
        path = os.path.join(base, "seed")
        if os.path.isdir(path):
            return path
    return os.path.join(here, "seed")


def _seed_crop_file(name):
    """seed/crops/<name> 파일 경로 — 없으면 빈 문자열."""
    if not CURATION_IMG_RE.match(name or ""):
        return ""
    path = os.path.join(seed_dir(), "crops", name)
    return path if os.path.isfile(path) else ""


def _seed_state_path():
    return os.path.join(seed_dir(), SEED_STATE_NAME)


def _seed_skipped():
    return (os.environ.get(SEED_SKIP_ENV) or "").strip().lower() in ("1", "true", "yes", "on")


def _meta_get(conn, key):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", (key,)).fetchone()
    return row["v"] if row is not None else ""


def _meta_set(conn, key, value):
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)",
                 (key, _text(value, 200), now()))
    conn.commit()


def _seed_owner():
    """요청 밖(앱 시작)에서도 알 수 있는 «이 배포의 주인» 키. 모르면 빈 문자열."""
    explicit = (os.environ.get(SEED_USER_ENV) or "").strip()[:USER_KEY_LIMIT]
    if explicit:
        return explicit
    mode = platform_mode()
    if mode not in ("muse", "web"):
        return ""
    default_user = (os.environ.get(DEFAULT_USER_ENV) or "").strip()[:USER_KEY_LIMIT]
    if not default_user:
        return ""
    return ("muse:" if mode == "muse" else "web:") + "local:" + default_user


def _read_seed_state(path=None):
    path = path or _seed_state_path()
    try:
        with open(path, encoding="utf-8") as fp:
            snap = json.load(fp)
    except (OSError, ValueError):
        return None
    return snap if isinstance(snap, dict) else None


def _local_image_file(rel):
    """api/curation/img/<name> 이면 그 파일(데이터 폴더 → seed/crops 순)의 경로. 아니면 ""."""
    prefix = "api/curation/img/"
    if not isinstance(rel, str) or not rel.startswith(prefix):
        return ""
    name = rel[len(prefix):]
    if not CURATION_IMG_RE.match(name):
        return ""
    path = os.path.join(curation_dir(), name)
    if os.path.isfile(path) and os.path.getsize(path) <= CURATION_IMG_MAX:
        return path
    seed = _seed_crop_file(name)
    if seed and os.path.getsize(seed) <= CURATION_IMG_MAX:
        return seed
    return ""


def _image_as_seed_ref(rel):
    """api/curation/img/<name> → seed/crops/<name> (저장소 스냅샷용 상대 경로)."""
    prefix = "api/curation/img/"
    if isinstance(rel, str) and rel.startswith(prefix):
        return "seed/crops/" + rel[len(prefix):]
    return rel


def _image_as_data_url(rel):
    path = _local_image_file(rel)
    if not path:
        return ""
    try:
        with open(path, "rb") as fp:
            raw = fp.read()
    except OSError:
        return ""
    mime = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/jpeg"
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))


def _export_curation(row):
    """curation_logs 한 줄 → 스냅샷 항목. DB id·x_user 는 넣지 않는다(다른 배포에서도 그대로 적재)."""
    keywords = _json(row["keywords"])
    if not isinstance(keywords, list):
        keywords = []
    return {
        "biz_id": row["biz_id"],
        "item_no": row["item_no"],
        "dome_no": _text(row["dome_no"], 40),
        "supplier_id": _text(row["supplier_id"], 64),
        "supplier_nick": _text(row["supplier_nick"], 80),
        "seller_name": _text(row["seller_name"], 80),
        "before_title": _text(row["before_title"], 200),
        "after_title": _text(row["after_title"], 200),
        "after_bytes": int(row["after_bytes"] or 0),
        "category": _text(row["category"], 120),
        "supply_price": row["supply_price"],
        "sale_price": row["sale_price"],
        "before_image": _text(row["before_image"], 300),
        "after_image": _text(row["after_image"], 300),
        "crop_image": _text(row["crop_image"], 300) if "crop_image" in row.keys() else "",
        "banner_image": _text(row["banner_image"], 300),
        "keywords": [k for k in keywords if isinstance(k, str)][:CURATION_KEYWORDS],
        "gift_enabled": bool(row["gift_enabled"]),
        "gift_summary": _text(row["gift_summary"], 80) or "없음",
        "market_status": _text(row["market_status"], 60),
        "sent": 1 if row["sent"] else 0,
        "note": _text(row["note"], 200),
        "created_at": int(row["created_at"] or 0),
        "updated_at": int(row["updated_at"] or 0),
    }


@app.get("/api/export")
def state_export():
    """이 사람의 상태 스냅샷(읽기 전용) — app_settings·schedules·curation_logs(최대 100건).

    images=path(기본) 저장된 상대 경로 그대로 · seed → seed/crops/<파일> 로 바꿔 저장소
    스냅샷에 넣기 좋게 · base64 → 로컬 파일을 data:image/... 로 끼워 넣기(응답 한도까지).
    """
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    biz_id = _text(request.args.get("biz_id"), 64).strip()
    if biz_id and not CURATION_BIZ_RE.match(biz_id):
        return jsonify(ok=False, code="BAD_REQUEST", error="사업자 번호가 올바르지 않습니다."), 400
    mode = _text(request.args.get("images"), 12).strip().lower() or "path"
    if mode not in ("path", "seed", "base64"):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="images 는 path · seed · base64 중 하나입니다."), 400
    try:
        limit = int(request.args.get("limit") or EXPORT_LIMIT_DEFAULT)
    except (TypeError, ValueError):
        limit = EXPORT_LIMIT_DEFAULT
    limit = max(1, min(EXPORT_LIMIT_MAX, limit))
    conn = db()
    try:
        where, args = "x_user=?", [x_user]
        if biz_id:
            where += " AND biz_id=?"
            args.append(biz_id)
        total = conn.execute("SELECT COUNT(*) AS n FROM curation_logs WHERE " + where,
                             args).fetchone()["n"]
        rows = conn.execute(
            "SELECT * FROM curation_logs WHERE " + where +
            " ORDER BY created_at DESC, id DESC LIMIT ?", args + [limit]).fetchall()
        logs = [_export_curation(r) for r in rows]
        cleanup = cleanup_summary(_cleanup_row(conn, x_user))
        sv = settings_view(_settings_row(conn, x_user))
        app_settings = {name: sv[name] for name in SETTINGS_DEFAULTS}
        app_settings["updated_at"] = int(sv["updated_at"])
        schedules = []
        sched_row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
        if sched_row is not None:
            sc = schedule_view(sched_row)
            schedules.append({"enabled": bool(sc["enabled"]), "start_time": sc["start_time"],
                              "goal_sets": int(sc["goal_sets"]), "rest_min": int(sc["rest_min"]),
                              "updated_at": int(sc["updated_at"])})
    finally:
        conn.close()
    body = {"ok": True, "schema": STATE_SCHEMA, "app": "nyangamo",
            "exported_at": datetime.now(KST).replace(microsecond=0).isoformat(),
            "platform": platform_name(), "images": mode, "biz_id": biz_id or None,
            "app_settings": app_settings, "schedules": schedules, "cleanup": cleanup, "curation_logs": logs,
            "total": total, "limit": limit, "has_more": total > len(logs)}
    if mode == "seed":
        for item in logs:
            for _, pair in STATE_IMG_FIELDS:
                key = pair[0]
                item[key] = _image_as_seed_ref(item.get(key, ""))
    elif mode == "base64":
        # 응답 한도(EXPORT_BUDGET) 안쪽에서만 data URL 로 바꾼다 — 넘으면 그 자리는 경로 그대로.
        header = {k: v for k, v in body.items() if k != "curation_logs"}
        used = len(json.dumps(header, ensure_ascii=False).encode("utf-8")) + 16
        used += sum(len(json.dumps(it, ensure_ascii=False).encode("utf-8")) + 2 for it in logs)
        truncated = False
        for item in logs:
            for _, pair in STATE_IMG_FIELDS:
                key = pair[0]
                old = item.get(key, "")
                if not old or old.lower().startswith("data:"):
                    continue
                data = _image_as_data_url(old)
                if not data:
                    continue
                if used + len(data) - len(old) > EXPORT_BUDGET:
                    truncated = True
                    continue
                used += len(data) - len(old)
                item[key] = data
        if truncated:
            body["images_truncated"] = True
    return jsonify(body)


def _snapshot_image(value, item_no, slot):
    """스냅샷의 그림 값 → 저장할 상대 경로. seed/crops/<파일> 은 api/curation/img/<파일> 로 맞춘다."""
    if not isinstance(value, str):
        return ""
    s = value.strip()
    m = STATE_SEED_REF_RE.match(s)
    if m:
        return "api/curation/img/" + m.group(1)
    return _curation_image(s, item_no, slot)


def _snapshot_older(raw, row):
    """백업보다 나중에 저장한 설정이 있으면 그 백업으로 되돌리지 않는다(켜 둔 자동 전송·예약이 꺼지던 길)."""
    at = _epoch(raw.get("updated_at"))
    return bool(row is not None and at and int(row["updated_at"] or 0) > at)


def _snapshot_settings(conn, x_user, snap, ts):
    raw = snap.get("app_settings")
    if raw is None:
        raw = snap.get("settings")
    if not isinstance(raw, dict):
        return 0
    # 틀린 값은 그 필드만 기존 값 유지 · 읽을 수 있는 필드가 하나도 없으면 심지 않는다
    values = {name: read(raw[name]) for name, (read, _msg) in SETTINGS_FIELDS.items() if name in raw}
    values = {name: v for name, v in values.items() if v is not None}
    if "auto_send" in values:                                  # 남겨 두고 확인하던 회원은 옮긴 뒤에도 그대로
        values["gift_auto_send"] = bool(values["auto_send"] and _bool_or_none(raw.get("gift_auto_send")))
    if not values or _snapshot_older(raw, _settings_row(conn, x_user)):
        return 0
    _settings_write(conn, x_user, values, _epoch(raw.get("updated_at")) or ts)
    return 1


def _snapshot_schedule(conn, x_user, raw, ts):
    """새 모양(start_time·goal_sets·rest_min)과 옛 모양(mode·times·interval_min) 둘 다 받는다.
    틀린 값은 그 필드만 기존 값 유지."""
    if not isinstance(raw, dict):
        return 0
    row = conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
    if _snapshot_older(raw, row):
        return 0
    cur = schedule_view(row)
    picked = {}
    enabled = _bool_or_none(raw.get("enabled"))
    if enabled is not None:
        picked["enabled"] = enabled
    start = raw.get("start_time")
    if start is None and isinstance(raw.get("times"), list) and raw.get("times"):
        start = raw.get("times")[0]
    if start is not None:
        picked["start_time"] = start
    if raw.get("goal_sets") is not None:
        picked["goal_sets"] = raw.get("goal_sets")
    if raw.get("rest_min") is not None:
        picked["rest_min"] = raw.get("rest_min")
    elif _text(raw.get("mode"), 12).strip().lower() == "interval" and raw.get("interval_min") is not None:
        picked["rest_min"] = raw.get("interval_min")
    view = dict(cur)
    for key, value in picked.items():
        one, err = _schedule_fields({key: value}, view)
        if not err:
            view = one
    if "goal_sets" not in picked and not cur["stored"]:
        # 옛 모양 스냅샷 — 옛 열도 같이 써 둬야 읽을 때 환산(회차 수 = 하루 세트)이 그 값으로 된다
        old_times = raw.get("times")
        old_mode = _text(raw.get("mode"), 12).strip().lower()
        if isinstance(old_times, list) or old_mode:
            valid = [t for t in (old_times or []) if isinstance(t, str) and TIME_HHMM_RE.match(t)]
            conn.execute(
                "INSERT INTO loop_schedule(x_user, mode, times) VALUES(?,?,?)"
                " ON CONFLICT(x_user) DO UPDATE SET mode=excluded.mode, times=excluded.times",
                (x_user, old_mode if old_mode in ("daily", "interval") else "daily",
                 json.dumps(valid[:SCHEDULE_GOAL_SETS_MAX])))
    if not cur["stored"]:
        # 새 값이 없던 사람에게 기본값을 «저장된 값»으로 굳히지 않는다 — 화면의 옛 목표·휴식 이관이 이긴다
        if "goal_sets" not in picked:
            view["goal_sets"] = 0
        if "rest_min" not in picked:
            view["rest_min"] = -1
    _schedule_write(conn, x_user, view, _epoch(raw.get("updated_at")) or ts)
    return 1


def _snapshot_curation(conn, x_user, raw, ts):
    """가공내역 한 건 적재(같은 x_user·biz_id·item_no 는 덮어쓴다). 'inserted' | 'updated' | ''."""
    if not isinstance(raw, dict):
        return ""
    biz_id = _text(raw.get("biz_id"), 64).strip()
    if not CURATION_BIZ_RE.match(biz_id or ""):
        return ""
    item_no = _item_no(raw.get("item_no"))
    if not item_no:
        return ""
    after_title = _text(raw.get("after_title"), 200).strip()
    if not after_title:
        return ""
    before_title = _text(raw.get("before_title"), 200).strip()
    after_bytes = _int_or_none(raw.get("after_bytes"))
    if not isinstance(after_bytes, int) or after_bytes <= 0:
        after_bytes = _euc_bytes(after_title)
    after_bytes = max(0, min(300, after_bytes))
    keywords = _curation_keywords(raw.get("keywords"))
    gift_enabled = bool(raw.get("gift_enabled"))
    gift_summary = _text(raw.get("gift_summary"), 80).strip() or ("사은품" if gift_enabled else "없음")
    market_status = _text(raw.get("market_status"), 60).strip()
    sent_flag = _bool_or_none(raw.get("sent"))
    if sent_flag is None:
        sent_flag = is_sent_status(market_status)
    images = {}
    for slot, keys in STATE_IMG_FIELDS:
        if not any(k in raw for k in keys):
            continue
        value = ""
        for key in keys:
            if raw.get(key):
                value = raw.get(key)
                break
        images[slot] = _snapshot_image(value, item_no, slot)
    fields = {
        "supplier_id": _text(raw.get("supplier_id"), 64).strip(),
        "supplier_nick": _text(raw.get("supplier_nick"), 80).strip(),
        "seller_name": _text(raw.get("seller_name"), 80).strip(),
        "dome_no": _text(raw.get("dome_no"), 40).strip(),
        "before_title": before_title,
        "after_title": after_title,
        "after_bytes": after_bytes,
        "category": _text(raw.get("category"), 120).strip(),
        "supply_price": _int_or_none(raw.get("supply_price")),
        "sale_price": _int_or_none(raw.get("sale_price")),
        "keywords": json.dumps(keywords, ensure_ascii=False),
        "gift_enabled": 1 if gift_enabled else 0,
        "gift_summary": gift_summary,
        "market_status": market_status,
        "sent": 1 if sent_flag else 0,
        "note": _text(raw.get("note"), 200).strip(),
    }
    row = conn.execute(
        "SELECT * FROM curation_logs WHERE x_user=? AND biz_id=? AND item_no=?",
        (x_user, biz_id, item_no)).fetchone()
    created_at = _epoch(raw.get("created_at")) or (int(row["created_at"] or 0) if row else 0) or ts
    updated_at = _epoch(raw.get("updated_at")) or ts
    if row is None:
        cols = {"x_user": x_user, "biz_id": biz_id, "item_no": item_no,
                "created_at": created_at, "updated_at": updated_at}
        cols.update(fields)
        for slot in images:
            cols["%s_image" % slot] = images[slot]
        names = list(cols.keys())
        conn.execute(
            "INSERT INTO curation_logs(%s) VALUES(%s) ON CONFLICT(x_user, biz_id, item_no) DO UPDATE SET "
            % (", ".join(names), ", ".join("?" for _ in names)) +
            ", ".join("%s=excluded.%s" % (n, n) for n in names if n not in ("x_user", "biz_id", "item_no")),
            [cols[n] for n in names])
        return "inserted"
    sets, args = [], []
    for key, value in fields.items():
        sets.append("%s=?" % key)
        args.append(value)
    for slot, value in images.items():
        sets.append("%s_image=?" % slot)
        args.append(value)
    sets.append("created_at=?")
    sets.append("updated_at=?")
    args.extend([created_at, updated_at, row["id"]])
    conn.execute("UPDATE curation_logs SET " + ", ".join(sets) + " WHERE id=?", args)
    return "updated"


def _apply_snapshot(conn, x_user, snap, ts=None):
    """스냅샷(dict)을 이 사용자에게 적재한다. idempotent — 같은 스냅샷을 두 번 넣어도 결과는 같다."""
    ts = now() if ts is None else int(ts)
    out = {"app_settings": 0, "schedules": 0,
           "curation_logs": {"inserted": 0, "updated": 0, "skipped": 0}}
    out["app_settings"] = _snapshot_settings(conn, x_user, snap, ts)
    sched_in = snap.get("schedules")
    if sched_in is None and "schedule" in snap:
        sched_in = [snap.get("schedule")]
    if isinstance(sched_in, dict):
        sched_in = [sched_in]
    if isinstance(sched_in, list):
        for raw in sched_in:
            out["schedules"] += _snapshot_schedule(conn, x_user, raw, ts)
    logs_in = snap.get("curation_logs")
    if isinstance(logs_in, list):
        for raw in logs_in[:SEED_CURATION_MAX]:
            result = _snapshot_curation(conn, x_user, raw, ts)
            if result == "inserted":
                out["curation_logs"]["inserted"] += 1
            elif result == "updated":
                out["curation_logs"]["updated"] += 1
            else:
                out["curation_logs"]["skipped"] += 1
        if len(logs_in) > SEED_CURATION_MAX:
            out["curation_logs"]["skipped"] += len(logs_in) - SEED_CURATION_MAX
    conn.commit()
    return out


@app.post("/api/import")
def state_import():
    """내보낸 스냅샷(JSON)을 이 사람에게 idempotent(upsert) 하게 적재한다."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 스냅샷(JSON)을 읽지 못했습니다."), 400
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    if not any(k in data for k in ("app_settings", "settings", "schedules", "schedule", "curation_logs")):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="app_settings · schedules · curation_logs 중 하나는 있어야 합니다."), 400
    conn = db()
    try:
        if not rate_ok(conn, x_user, "state_import", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        out = _apply_snapshot(conn, x_user, data)
        return jsonify(ok=True, schema=STATE_SCHEMA, applied=out,
                       settings=settings_view(_settings_row(conn, x_user)),
                       schedule=schedule_view(conn.execute(
                           "SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()),
                       total=conn.execute("SELECT COUNT(*) AS n FROM curation_logs WHERE x_user=?",
                                         (x_user,)).fetchone()["n"])
    finally:
        conn.close()


def _maybe_seed_on_empty_db(x_user=None):
    """첫 기동 자동 시드 — curation_logs 가 비어 있으면 seed/nyangamo_state.json 을 딱 한 번 심는다.

    - NYANGAMO_SKIP_SEED=1 이면 하지 않는다(테스트 격리).
    - 한 번 심었거나 이미 데이터가 있어 그만둔 기록이 app_meta.seed_done 에 남는다 — 그래서
      나중에 기록을 모두 지워도 시드가 되살아나지 않는다.
    - 요청 헤더로 사용자를 알 수 없으면(앱 시작) NYANGAMO_SEED_USER · 뮤즈/웹 기본 사용자로
      키를 정하고, 그것도 없으면 첫 개인 요청 때 그 사람에게 심는다.
    """
    if _seed_skipped():
        return {"seeded": False, "reason": "skip"}
    path = _seed_state_path()
    if not os.path.isfile(path):
        return {"seeded": False, "reason": "no_seed"}
    conn = db()
    try:
        if _meta_get(conn, SEED_META_KEY):
            return {"seeded": False, "reason": "already"}
        if conn.execute("SELECT COUNT(*) AS n FROM curation_logs").fetchone()["n"] > 0:
            _meta_set(conn, SEED_META_KEY, "existing")
            return {"seeded": False, "reason": "not_empty"}
        owner = _text(x_user, USER_KEY_LIMIT).strip() or _seed_owner()
        if not owner:
            return {"seeded": False, "reason": "no_user"}
        snap = _read_seed_state(path)
        if not snap:
            return {"seeded": False, "reason": "bad_seed"}
        counts = _apply_snapshot(conn, owner, snap)
        _meta_set(conn, SEED_META_KEY, "seeded:" + owner)
        return {"seeded": True, "owner": owner, "applied": counts}
    finally:
        conn.close()


def _seed_for_first_use(x_user):
    """개인 요청이 들어올 때 — 아직 시드를 안 심은 빈 DB 면 이 사람에게 심는다(실패해도 요청은 계속)."""
    if not x_user or _seed_skipped():
        return None
    try:
        return _maybe_seed_on_empty_db(x_user)
    except Exception:
        return None


# 첫 기동 자동 시드 — 빈 DB 면 seed/nyangamo_state.json 을 딱 한 번 심는다(실패해도 앱은 뜬다).
try:
    _SEED_BOOT = _maybe_seed_on_empty_db()
except Exception:
    _SEED_BOOT = {"seeded": False, "reason": "error"}
