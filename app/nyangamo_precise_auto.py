# nyangamo_precise_auto.py — app.py 조각: 정밀 자동 예약. 켠 스위치가 동의다 — 짝을 고르고 만들고 저장·전송까지 확인 없이 간다.
# 회원이 맞춤가공에서 고르던 결합(on)은 건드리지 않고 따로 고른 것(booked)만 만든다. 마켓에 보내는 것은 자동 전송을 켰거나 회원이 [보내기]를 눌렀을 때만.
# 사람 대신 막는 관문을 못 넘은 상품은 보내지 않고 «보류»로 확인 단계에 남긴다(까닭과 함께). 나머지는 계속 간다.
# 어느 공급사인지는 냥허브 대기열 순서 하나를 기본 모드와 같이 쓴다(_auto_turn). 맞춤가공에서 고른 공급사(want.suppliers)는 예약에 쓰지 않는다.
# 새로 검사하는 것은 여기의 _auto_gate 하나. 짝의 값(_precise_worth)·그림 대조(_precise_checked)·계정(send_biz)·금지어와 필수 정보(speedgo_batch_apply.check)·전송 창(precise_run press)은 있던 것을 그대로 쓴다.
# 같은 메인 상품은 한 번만 만든다 — precise_jobs 의 열쇠가 메인 상품이고, 이미 올린 상품은 짝 후보에 들어오지 않는다.


AUTO_SCANS = 3                       # 세트 하나를 채우려고 짝을 찾는 횟수 — 찾은 짝이 판매 중이거나 냥허브가 받지 않아 빠지면 다음 후보로 채운다
AUTO_SAME = 60                       # 초 — 만들기로 넘어간 때가 이만큼 안이면 같은 세트
PRECISE_NOW_KEEP = 3600              # [정밀 지금 시작하기]를 누른 뒤 피클이 이만큼 안에 시작하지 않으면 없던 일로 한다


def precise_auto(conn, x_user, value=None):
    """돌고 있거나 마지막에 돈 예약 {day, lots, made: [[메인 상품…]], units, scanned, rested: [쉬고 있는 세트 차례, 다음 세트 시각], state: run·done·stop, why, at} | {} — value 를 주면 바꾼다."""
    if value is not None:
        _precise_note(conn, x_user, "auto", json.dumps(value, ensure_ascii=False))
        return value
    return _json(_precise_note(conn, x_user, "auto")) or {}


def _auto_docs(conn, x_user, a):
    return [d for d in _precise_docs(conn, x_user) if d.get("auto") and d["auto"] == a.get("at")]


def _auto_gate(look, doc):
    """다 만든 상품을 사람이 안 보고 보내도 되나 → 막는 까닭 | ''. 확실하지 않으면 막는다."""
    if doc["photo"]["state"] == "failed":
        return _label(doc["photo"].get("note"), 80) or "그림을 만들지 못했어요"
    check = doc["photo"].get("check") or {}
    wrong = "" if doc.get("bare") else next((why for k, why in (("count", "그림 속 개수가 다를 수 있어요"), ("shape", "그림의 모양이 원본과 다를 수 있어요"), ("size", "그림의 크기 비율을 봐 주세요")) if not check.get(k)), "")
    if wrong:
        return wrong
    money = _precise_doc_money(look, doc, doc["gift"])
    if not money["ok"]:
        return money["why"]
    return ""


def _auto_open(conn, x_user, docs, biz):
    """아직 손이 가야 하는 상품. 자동 전송이 꺼져 있으면 만들어 «보내기 전»에 두는 것까지가 끝이다 — 저장도 회원이 [보내기]를 누른 뒤에 한다."""
    send = _send_auto(conn, x_user)
    done = lambda d: d["photo"]["state"] == "ok" and (_send_state(_send_of(d, biz)) in ("sent", "partial", "failed") or not send and not d.get("ask"))
    return [d for d in docs if d["go"] and not d.get("hold") and not done(d)]


def _auto_rest(conn, x_user, a, minutes):
    """세트 하나를 끝낸 뒤 쉬는 중이면 다음 세트를 시작할 시각 | 0. 쉬는 시간은 세트를 끝낸 것을 처음 본 때부터 센다."""
    n = len(a["made"])
    if not n or not minutes:
        return 0
    if a.get("rested", [0])[0] != n:
        a["rested"] = [n, now() + minutes * 60]
        precise_auto(conn, x_user, a)
    return a["rested"][1] if a["rested"][1] > now() else 0


def auto_bar(conn, x_user, docs=None, prefs=None):
    """화면이 보는 정밀 작업 한 줄 — _precise_run 에(auto = 예약·[지금 시작]이 만드는 것, 없으면 맞춤가공), 예약·[지금 시작]이 도는 동안은 세트 사이(고르는 중·쉬는 중)도 «만드는 중»으로 잇는다. done·total 은 오늘 만들기로 한 수로 센다."""
    run, a = _precise_run(conn, x_user, docs, prefs), precise_auto(conn, x_user)
    if a.get("state") != "run" or run["state"] == "wait":
        return run
    mine, prefs = [d for d in _auto_docs(conn, x_user, a) if d["go"]], prefs or _precise_prefs(conn, x_user)
    run.update(auto=True, done=sum(1 for d in mine if d.get("hold") or _precise_stage(d, prefs) in ("look", "ok")), total=a["lots"] * PRECISE_PLAN["items"])
    if not run["state"]:
        rest = (a.get("rested") or [0, 0])[1]
        seen = conn.execute("SELECT MAX(updated_at) FROM precise_jobs WHERE x_user=?", (x_user,)).fetchone()[0] or 0
        sending = _send_auto(conn, x_user) and _auto_open(conn, x_user, mine, send_biz(conn, x_user)[0])      # 다 만들었지만 아직 다 보내지 않았다
        run.update(state="run" if now() - max(seen, a["at"], rest) <= LIVE_LOST_AFTER else "stopped", resting=rest if rest > now() else 0, now="다음 세트까지 쉬는 중" if rest > now() else "마켓에 보내는 중" if sending else "다음 세트의 상품을 고르는 중" if a["made"] else "상품을 고르는 중")
    return run


PRECISE_LINE = (("name", ("naming", "attrs")), ("image", ("photo", "extra", "intro")), ("shorts", ("shorts",)))      # 작업 화면의 단계 — 만드는 것을 셋으로 묶는다
PRECISE_WENT = {"sent": "보냈어요", "partial": "일부 마켓만 보냈어요", "failed": "보내지 못했어요", "sending": "보내는 중", "unknown": "보낸 결과를 확인하는 중"}


def precise_bar(conn, x_user, docs=None, prefs=None):
    """auto_bar + view — 만드는 중이거나 멈췄을 때 작업 화면이 그리는 것. 기본 세트(live_run_view)와 같은 모양이라 화면은 하나다.
    stages·steps = 지금 만드는 묶음의 단계 · items = 상품마다 끝난 것과 지금 하는 일 · left = 이 묶음의 남은 초(잰 적이 없으면 None) · set = [몇 번째, 모두]."""
    run, prefs, paid = auto_bar(conn, x_user, docs, prefs), prefs or _precise_prefs(conn, x_user), _pay_runs(conn, x_user).values()
    run["money"] = "%d/%d" % (sum(1 for r in paid if r["at"]), sum(r.get("back") or 0 for r in paid))      # 세트권이 빠지거나 돌아왔다 — 바뀌면 화면이 남은 수를 다시 읽는다
    if run["state"] not in ("run", "stopped"):
        return run
    a = precise_auto(conn, x_user) if run.get("auto") else {}
    docs = [d for d in (_auto_docs(conn, x_user, a) if a else _precise_docs(conn, x_user)) if d["go"] and (a or _precise_stage(d, prefs) != "ok")]
    if not a:                                             # 앞서 만들어 두고 아직 확인하지 않은 상품은 이번 묶음이 아니다 — 시계와 개수에 섞이지 않게
        since = min((d.get("go_at") or 0 for d in docs if _precise_todo(d, prefs)), default=0)
        docs = [d for d in docs if (d.get("go_at") or 0) >= since]
        run.update(done=sum(1 for d in docs if not _precise_todo(d, prefs)), total=len(docs))
    pick = a and run["now"].endswith("고르는 중")
    last = set(a["made"][-1]) if a and a["made"] else set()
    batch = [] if pick else [d for d in docs if d["item_no"] in last] if a else docs
    biz, runs, auto = send_biz(conn, x_user)[0], _pay_runs(conn, x_user), _send_auto(conn, x_user)
    sends = {d["item_no"]: _send_state(_send_of(d, biz)) for d in docs}
    open_ = [d for d in batch if not d.get("hold")]
    stages, steps = (["pick"], ["cur" if pick else "done"]) if a else ([], [])
    for key, parts in PRECISE_LINE:
        want = [(d, p) for d in open_ for p in parts if prefs.get(p, True) and not (d.get("bare") and p in PRECISE_USES_PHOTO)]
        if not any(prefs.get(p, True) for p in parts):
            continue
        ended = [bool(d[p]["state"]) for d, p in want]
        stages.append(key)
        steps.append("todo" if pick else "done" if all(ended) else "cur" if any(d[p].get("at") for d, p in want) else "todo")      # 상품을 하나씩 만든다 — 지금 하는 단계만 돈다
    if a and auto:
        went = [sends[d["item_no"]] for d in open_]
        stages.append("upload")
        steps.append("todo" if pick or "todo" in steps or "cur" in steps else "done" if all(w in ("sent", "partial", "failed") for w in went) else "cur")
    if "cur" not in steps and "todo" in steps:            # 하나를 끝내고 다음 것을 시작하기 직전
        steps[steps.index("todo")] = "cur"
    stages.append("done")
    steps.append("done" if a and "cur" not in steps else "todo")
    items = []
    for d in sorted(docs, key=lambda d: d not in batch):
        doing, stage, went = [PRECISE_DOING[p] for p in _precise_todo(d, prefs) if d[p].get("at")], _precise_stage(d, prefs), sends[d["item_no"]]
        say = d.get("hold") or (PRECISE_WENT.get(went) if went != "wait" else "보내기 전" if stage == "ok" else "" if stage == "look" else " · ".join(doing) or "차례를 기다리는 중")
        items.append({"item_no": d["item_no"], "title": d["naming"].get("name") or d["title"], "thumb": "api/precise/file/%s/%s" % (_precise_box(x_user), d["photo"]["file"]) if d["photo"].get("file") else d["thumb"],
                      "name": bool(d["naming"]["state"]), "image": d["photo"]["state"] in ("ready", "ok"), "shorts": d["shorts"]["state"] == "ready", "saved": went in ("sent", "partial"),
                      "fail": d["photo"]["state"] == "failed", "say": _label(say, 100), "bad": bool(d.get("hold")) or went in ("failed", "partial")})
    began = [runs[r]["at"] for r in {d.get("run") or d.get("ran") for d in batch} if r in runs and runs[r]["at"]]
    marks = ["name", "image"] + (["shorts"] if prefs.get("shorts", True) else []) + (["saved"] if a and auto else [])
    return dict(run, view={"run_id": "precise", "state": "running" if run["state"] == "run" else "lost", "started_at": min(began) if began else a.get("at", 0), "seen_at": 0, "stop": False,
                           "done": run["done"], "total": run["total"], "stages": stages, "steps": steps, "marks": marks, "items": items,
                           "left": _precise_left([dict(d, stage=_precise_stage(d, prefs), todo=_precise_todo(d, prefs)) for d in batch], prefs, _precise_times(conn, x_user)) if batch else None, "set": [min(len(a["made"]) + (1 if pick else 0), a["lots"]), a["lots"]] if a else None})


def _auto_sets(conn, x_user):
    """오늘(KST 04:00 경계) 예약·[지금 시작]이 돌린 세트 [[상품…]…] — 시작한 차례. 한 세트는 한꺼번에 만들기로 넘어간 것들이라 그때(go_at)로 묶는다: 상품이 셋보다 적은 세트도 세트 하나다. 맞춤가공에서 만든 것은 시간표의 세트가 아니라 세지 않는다."""
    day, out = workday_kst(), []
    docs = [d for d in _precise_docs(conn, x_user) if d.get("auto") and (d["go"] or d.get("ran")) and workday_kst(d["auto"]) == day]
    for d in sorted(docs, key=lambda d: d.get("go_at") or 0):
        if not out or (d.get("go_at") or 0) - (out[-1][-1].get("go_at") or 0) > AUTO_SAME:
            out.append([])
        out[-1].append(d)
    return out


def auto_today(conn, x_user):
    """«오늘» 카드의 숫자 — 모두 세트의 상품에서 한 번에 센다. today_items = 다 만든 상품 · today_failed = 그림이 안 됐거나 한 마켓이라도 못 올라간 상품 · today_ok = 다 만든 것에서 실패를 뺀 것
    today_starts = 세트마다 실제로 시작한 때 · today_sets = 세트마다 {at, items, open(만들거나 보내는 중), sent, wait(보내기 전), hold(보류), bad, why(실패한 곳), out(일부러 뺀 마켓)}."""
    prefs, runs, biz, sets = _precise_prefs(conn, x_user), _pay_runs(conn, x_user), send_biz(conn, x_user)[0], []
    made = ok = 0
    for docs in _auto_sets(conn, x_user):
        began = [runs[r]["at"] for r in {d.get("run") or d.get("ran") for d in docs} if r in runs and runs[r]["at"]]
        row = {"at": min(began) if began else 0, "items": len(docs), "open": 0, "sent": 0, "wait": 0, "hold": 0, "bad": 0, "why": [], "out": []}
        for d in docs:
            send = _send_of(d, biz) or next(reversed(list((d.get("sends") or {}).values())), None)      # 그새 다른 사업자로 바꿨어도 보낸 것은 보낸 것이다
            went, done = _send_state(send), d["go"] and bool(d.get("hold") or _precise_stage(d, prefs) in ("look", "ok"))
            if not d["go"] or d["photo"]["state"] == "failed":
                kind, why = "bad", ["그림"]
            elif went in ("failed", "partial"):
                miss = [m for m, v in send["markets"].items() if m in SEND_LABELS and not v[0]]
                out = [m for m in miss if _send_left_out(d, m, send["markets"][m][1])]
                row["out"] += [SEND_LABELS[m] for m in out if SEND_LABELS[m] not in row["out"]]
                kind, why = ("sent", []) if went == "partial" and out == miss else ("bad", [SEND_LABELS[m] for m in miss if m not in out] or ["전송"])
            else:
                kind, why = "hold" if d.get("hold") else "sent" if went == "sent" else "open" if not done or went in ("sending", "unknown") else "wait", []
            row[kind] += 1
            row["why"] += [w for w in why if w not in row["why"]]
            made += done
            ok += done and kind != "bad"
        sets.append(row)
    return {"today_items": made, "today_ok": ok, "today_failed": sum(r["bad"] for r in sets), "today_starts": [r["at"] for r in sets if r["at"]], "today_sets": sets}


def auto_view(conn, x_user):
    """화면의 한 줄 — {state, why, sent, held, units(상품 개수), at} | None(돈 적이 없다)."""
    a = precise_auto(conn, x_user)
    if not a:
        return None
    docs, biz, runs = _auto_docs(conn, x_user, a), send_biz(conn, x_user)[0], _pay_runs(conn, x_user)
    sent = [d for d in docs if d["go"] and _send_state(_send_of(d, biz)) in ("sent", "partial")]
    back = sum(runs[r]["back"] for r in {d.get("run") or d.get("ran") for d in docs} if r in runs)
    made = sum(len(m) for m in a["made"])
    return {"now": bool(a.get("now")), "state": a["state"], "why": a["why"], "at": a["at"], "sets": [min(max(1, len(a["made"])), a["lots"]), a["lots"]], "sent": len(sent), "made": made, "held": sum(1 for d in docs if d["go"] and d.get("hold")), "units": max(0, a["units"] - back)}


def _auto_look(conn, x_user, via_token, data):
    """다음 짝을 고르기 전에 멈춘 칸을 읽어 둔다 — 잠그기 전에(냥허브에 묻는 동안 화면을 막지 않게). 만들던 것이 있으면 묻지 않는다."""
    a = precise_auto(conn, x_user)
    if not via_token or data.get("stop") or data.get("begin") is not True and a.get("state") != "run":
        return
    if a.get("state") == "run" and (_auto_open(conn, x_user, _auto_docs(conn, x_user, a), send_biz(conn, x_user)[0]) or len(a["made"]) >= a["lots"]):
        return
    _pair_held(conn, x_user, [d["queue_id"] for d in _precise_docs(conn, x_user) if not d["go"] and not d.get("off") and isinstance(d.get("queue_id"), int)])
    conn.commit()


def _auto_why(conn, x_user, a):
    """하나도 못 만든 까닭 — 냥허브가 한 말 그대로 회원에게."""
    docs, held = [d for d in _precise_docs(conn, x_user) if not d["go"] and not d.get("off")], _pair_held_memo(conn, x_user)
    out = [d for d in docs if d.get("cant_code") and d.get("cant", 0) >= a["at"]]
    stuck = [d for d in docs if d in out and d["cant_code"] == "IN_SET" or d not in out and _pair_is_held(held, d.get("queue_id"), d["item_no"])]
    why = []
    if stuck:
        shops = [s for s in dict.fromkeys(_label(d.get("supplier_name"), 20) for d in stuck) if s]
        why.append("찾아 둔 짝 %d개는 멈췄거나 도는 중인 세트 안의 상품이라 만들지 않았어요%s. 냥허브 대기열에서 그 세트를 이어 하거나 처음부터로 돌리면 만들 수 있어요" % (len(stuck), "(%s)" % " · ".join(shops[:3]) if shops else ""))
    live = sum(d["cant_code"] == "LIVE" for d in out)
    if live:
        why.append("%d개는 이미 판매 중인 상품이라 뺐어요" % live)
    blank = len(_auto_pool(conn, x_user, _precise_look(conn, x_user))[2])
    if blank:
        why.append("찾아 둔 짝 %d개는 메인 상품이 몇 개인지 확실하지 않아 만들지 않았어요. 맞춤가공에서 개수를 정하면 만들 수 있어요" % blank)
    why += ["%s: %s" % (_label(d["title"], 20), d.get("cant_say") or d["cant_code"]) for d in out if d["cant_code"] not in ("IN_SET", "LIVE")][:2]
    if not why and held.get("whole"):
        why.append("공급사 %d곳은 대기열의 세트가 모두 멈춰 있어 건너뛰었고, 나머지에서는 어울리는 추가 상품을 찾지 못했어요" % len(held["whole"]))
    return ". ".join(why) or "어울리는 추가 상품을 찾지 못해 만들지 않았어요"


def _auto_dry(conn, x_user):
    """메인 상품을 다 본 공급사 {항목: 때} — 하루가 지나면 다시 본다."""
    return {q: at for q, at in (_json(_precise_note(conn, x_user, "dry")) or {}).items() if now() - at < 86400}


def _auto_once(conn, x_user):
    """«이번 정밀 세트만 다른 공급사로» {queue_id, supplier_name, at} | None — 세트 하나를 만들거나 하루가 지나면 풀린다."""
    once = _json(_precise_note(conn, x_user, "once")) or {}
    return once if once and now() - once["at"] < 86400 else None


def _auto_turn(conn, x_user):
    """정밀이 볼 공급사 차례 [{queue_id, supplier_name}] — 냥허브 대기열의 «지금» 자리부터. 앞 공급사에 만들 상품이 없으면 다음 공급사가 이어받는다. [] = 대기열을 아직 못 읽었다."""
    once, dry = _auto_once(conn, x_user), _auto_dry(conn, x_user)
    turn = [s for s in (_json(_precise_note(conn, x_user, "cells")) or {}).get("turn") or [] if str(s["queue_id"]) not in dry]
    return [{k: once[k] for k in ("queue_id", "supplier_name")}] + [s for s in turn if s["queue_id"] != once["queue_id"]] if once else turn


@app.post("/api/precise/once")
def precise_once():
    """{queue_id, supplier_name} 이번 정밀 세트만 이 공급사 · {queue_id: null} 풀기 · {seen: true} «정밀도 내 순서대로» 안내를 봤다."""
    def write(conn, x_user, via_token, data):
        if data.get("seen") is True:
            _precise_note(conn, x_user, "one_list", str(now()))
        elif data.get("queue_id") is None or type(data["queue_id"]) is int:
            _precise_note(conn, x_user, "once", json.dumps({"queue_id": data["queue_id"], "supplier_name": _label(data.get("supplier_name"), 60), "at": now()}, ensure_ascii=False) if data.get("queue_id") else "")
        else:
            return _precise_bad("공급사를 다시 골라 주세요.")
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


def _auto_pool(conn, x_user, look):
    """고를 수 있는 예비 짝을 추천 차례로 → (회원이 고르고 있는 결합, 만들 짝, 메인 상품 개수를 몰라 아직 못 만드는 짝). 값이 안 맞거나 어울리는 까닭이 없는 짝은 뺀다."""
    since, held = precise_auto(conn, x_user).get("at", 0), _pair_held_memo(conn, x_user)
    turn = {s["queue_id"]: k for k, s in enumerate(_auto_turn(conn, x_user))}
    docs = [d for d in _precise_docs(conn, x_user) if not d["go"] and not d.get("off") and not _pay_cant(d, since) and not _pair_is_held(held, d.get("queue_id"), d["item_no"])]
    if turn:                                        # 다 본 공급사에서 찾아 둔 짝도 이번 차례의 것이다
        turn.update({int(q): 0.5 if _auto_once(conn, x_user) else -1 for q in _auto_dry(conn, x_user) if int(q) not in turn and int(q) in {s["queue_id"] for s in held.get("turn") or []}})
        docs = [d for d in docs if d.get("on") or d.get("queue_id") in turn]
    mine = [d for d in docs if d.get("on")]
    rest = sorted((d for d in docs if not d.get("on") and d["gift"] and d["gift"].get("why") and _precise_worth(look, d, d["gift"])), key=lambda d: (turn.get(d.get("queue_id"), 0),) + _precise_rank(look, d))
    return mine, [d for d in rest if _precise_set(d)], [d for d in rest if not _precise_set(d)]


def _auto_choose(conn, x_user, look):
    """이번 묶음에 만들 짝."""
    mine, rest, _ = _auto_pool(conn, x_user, look)
    out, used = [], {n for d in mine for n in (d["item_no"], (d["gift"] or {}).get("item_no")) if n}
    for d in rest:                                  # 메인 상품이 다른 결합의 추가 상품으로 두 번 쓰이지 않게
        pair = {d["item_no"], (d["gift"] or {}).get("item_no")} - {None}
        if len(out) < PRECISE_PLAN["items"] and not pair & used:
            out.append(d)
            used |= pair
    return out


def _auto_blank(conn, x_user, look):
    """만들 짝이 모자랄 때 피클에게 메인 상품 개수를 물을 짝 — 이번에 이미 물은 것은 뺀다."""
    since = precise_auto(conn, x_user).get("at", 0)
    return [d for d in _auto_pool(conn, x_user, look)[2] if d.get("counted", 0) < since][:PRECISE_PLAN["items"] * 2]


def _auto_next(conn, x_user, look):
    """도는 예약이 곧 만들거나 개수를 물을 상품 — 화면에 보내는 짝을 줄일 때도 빼지 않는다(판매 중인지 보기·개수 적기가 그 목록을 쓴다)."""
    if precise_auto(conn, x_user).get("state") != "run":
        return set()
    return {d["item_no"] for d in _auto_choose(conn, x_user, look) + _auto_blank(conn, x_user, look)}


def _auto_near(conn, x_user):
    """이번 차례 공급사에서 이미 찾아 둔 짝 수 — 두 번째로 찾을 때부터는 어느 공급사 것이든 센다."""
    pick, turn = _auto_choose(conn, x_user, _precise_look(conn, x_user)), _auto_turn(conn, x_user)
    if not turn or (precise_auto(conn, x_user).get("scanned") or 0) > 1:
        return len(pick)
    mine = {str(turn[0]["queue_id"]), *(() if _auto_once(conn, x_user) else _auto_dry(conn, x_user))}
    return sum(str(d.get("queue_id")) in mine for d in pick)


def _auto_let_go(conn, x_user):
    """고르기만 하고 못 만든 짝은 예비로, 냥허브에 남겨 둔 표시는 지운다 — 기본 세트가 그 상품을 만들 수 있게."""
    for d in _precise_docs(conn, x_user):
        if d.get("booked"):
            _precise_put(conn, x_user, dict(d, booked=False))
    kept = _pay_kept(conn, x_user, {})
    if kept:
        _pay_unmark(conn, x_user, [(q, [no], "requeue") for no, q in kept.items()])


def _auto_stop(conn, x_user, a, why):
    """그만둔다 — 세트권을 쓰지 않은 상품은 예비로 되돌리고, 이미 쓴 상품은 회원이 이어서 보게 둔다."""
    _auto_let_go(conn, x_user)
    for d in _auto_docs(conn, x_user, a):
        if d["go"] and not any(d[p]["state"] or d[p].get("at") for p in PRECISE_MAKES) and pay_drop(conn, x_user, d, "keep"):
            _precise_put(conn, x_user, {**d, "go": False, "auto": 0})
            a["made"] = [[n for n in m if n != d["item_no"]] for m in a["made"]]
    a["units"] = sum(pay_units(len(m)) for m in a["made"] if m)
    return precise_auto(conn, x_user, dict(a, state="stop", why=_label(why, 160)))


@app.post("/api/precise/auto")
def precise_auto_step():
    """피클만. {begin:true, lots?} 예약 시각 — 오늘 것을 연다(lots = 이번에는 이만큼만) · {} 다음 할 일 · {hold, why} 이 상품은 보내지 않고 보류 · {live:[번호]} 스피드고에 이미 있는 메인 상품은 하루 동안 고르지 않는다 · {counts:{번호:{n, from}}} 메인 상품 개수(모르면 from 을 비운다) · {stop: 까닭} 그만둔다. can:["count"] = act count 를 아는 스크립트.
    → {act: todo(만들던 것 이어서) · count(개수를 모르는 짝의 개수 적기 — items) · scan(짝 찾기) · rest(세트 사이 쉬는 중 — next_at 까지) · make(고른 짝 만들기) · done · ''(도는 예약 없음), auto}"""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        a, look = precise_auto(conn, x_user), _precise_look(conn, x_user)
        plan = _precise_plan_view(conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone())
        answer = lambda act: jsonify(ok=True, act=act, auto=auto_view(conn, x_user))
        go = _json(_precise_note(conn, x_user, "auto_now")) or 0          # 회원이 방금 [정밀 지금 시작하기]를 눌렀다 — 예약이 꺼져 있어도, 오늘 것을 다 했어도 한 번 한다
        go = go if now() - go < PRECISE_NOW_KEEP and not plan["lock"] else 0
        left, most = [], max(1, _set_count(data.get("lots")) or SCHEDULE_LOTS_MAX)      # lots = 이번에는 이만큼만
        if data.get("begin") is True and a.get("state") == "run" and a["day"] != workday_kst():      # 어제 것이 끊긴 채 남았다 — 접고 오늘 것을 새로 연다
            _auto_stop(conn, x_user, a, "")
            left, a = [d for d in _auto_docs(conn, x_user, a) if d["go"] and not d.get("hold")], dict(a, state="stop")
        if data.get("begin") is True and a.get("state") != "run":
            if not plan["on"] and not go:
                return _precise_bad(plan["lock"] and "정밀 자동 예약은 아직 준비 중이에요." or "정밀 자동 예약이 꺼져 있어요.", "OFF", 409)
            if not go and a and a["day"] == workday_kst() and a["state"] == "done":
                return answer("done")
            lots = min(plan["lots"], most) - len(_auto_sets(conn, x_user))      # 그만둔 뒤 다시 열어도 회원이 정한 하루 세트 수(와 lots)를 넘기지 않는다
            if lots < 1 and not go:
                return answer("done")
            lots = max(1, lots)
            carry = [[d["item_no"] for d in left]] if left and most < SCHEDULE_LOTS_MAX else []      # «이번에는 이만큼만»이면 어제 쓰다 남은 세트도 한 세트로 센다
            a = precise_auto(conn, x_user, {"day": workday_kst(), "lots": lots, "made": carry, "units": 0, "scanned": 0, "state": "run", "why": "", "at": now(), "now": bool(go)})
            _precise_note(conn, x_user, "auto_now", "")
            for d in left:                                  # 세트권을 이미 쓴 것은 마저 만든다
                _precise_put(conn, x_user, dict(d, auto=a["at"]))
        elif data.get("begin") is True:
            if most < a["lots"]:
                a = precise_auto(conn, x_user, dict(a, lots=max(len(a["made"]), most)))
            _precise_note(conn, x_user, "auto_now", "")         # 이미 도는 중이면 누른 표시를 남겨 두지 않는다 — 끝난 뒤 한 번 더 돌지 않게
        if data.get("hold"):                                # 예약이 돌지 않아도 된다 — 회원이 [확인]에서 보내기로 하기 전에는 전송 묶음에 들지 않는다
            biz, prefs = send_biz(conn, x_user)[0], _precise_prefs(conn, x_user)
            d = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data["hold"]) and d["go"]), None)
            if not d or _send_state(_send_of(d, biz)) != "wait" or a.get("state") != "run" and _precise_stage(d, prefs) != "ok":
                return _precise_bad("보류할 수 있는 상품이 아닙니다.", "NOT_NOW", 409)
            d.update(hold=_label(data.get("why"), 100) or "확인이 필요해요", listed=True)
            if d["photo"]["state"] == "ok":
                d["photo"]["state"] = "ready"              # 확인 단계로 되돌린다
            _precise_put(conn, x_user, d)
        for d in _precise_docs(conn, x_user) if isinstance(data.get("live"), list) else []:      # 스피드고에 이미 올라가 있는 메인 상품 — 세트권을 쓰기 전에 뺀다
            if d["item_no"] in {_item_no(n) for n in data["live"][:200]} and not d["go"]:
                _precise_put(conn, x_user, dict(d, booked=False, cant=now(), cant_code="LIVE", cant_say="이미 판매 중인 상품이에요"))
        for d in _precise_docs(conn, x_user) if isinstance(data.get("unsold"), list) else []:      # 옵션 때문에 스마트스토어가 받지 않는 메인 상품
            if d["item_no"] in {_item_no(n) for n in data["unsold"][:200]} and not d["go"]:
                _precise_put(conn, x_user, dict(d, booked=False, cant=now(), cant_code="OPTION", cant_say="스마트스토어가 받지 않는 옵션이 있어요"))
        counts = data["counts"] if isinstance(data.get("counts"), dict) else {}
        for d in _precise_docs(conn, x_user):
            said = counts.get(d["item_no"])
            if isinstance(said, dict) and not d["go"] and not d["count"]["from"]:
                if _int_or_none(said.get("n")) in range(1, 21) and said.get("from") in PRECISE_KNOWN[:3] and said.get("drop") is not True:
                    d["count"] = {"n": _int_or_none(said["n"]), "from": said["from"]}
                _precise_put(conn, x_user, dict(d, counted=now(), spec=_label(said.get("spec"), 100) or d.get("spec", "")))
        if not a or a["state"] != "run":
            return answer("")
        biz, why = send_biz(conn, x_user)
        if data.get("stop") or not biz:
            _auto_stop(conn, x_user, a, data.get("stop") or why or "도매매 계정과 사업자를 아직 맞추지 않았어요")
            return answer("done")
        docs = _auto_docs(conn, x_user, a)
        prefs, runs = _precise_prefs(conn, x_user), _pay_runs(conn, x_user)
        for d in docs:
            gone = runs.get(d.get("run") or "", {})
            if d["go"] and not d.get("hold") and gone.get("state") == "lost" and _precise_stage(d, prefs) not in ("look", "ok"):      # 냥허브가 이 실행을 더는 받지 않는다 — 붙들고 있지 않는다
                d.update(hold=_label(gone.get("why"), 100) or "냥허브가 받지 않은 상품이에요", listed=True)
                _precise_put(conn, x_user, d)
            if d["go"] and not d.get("hold") and _precise_stage(d, prefs) == "look":
                if d["photo"]["state"] == "failed" and runs.get(d.get("run") or "", {}).get("state") == "paid":
                    continue                               # 무료로 한 번 더 만들지, 돌려받을지 냥허브가 정한다
                hold = _auto_gate(look, d)
                d.update(hold=hold, listed=True)
                if not hold:
                    d["photo"].update(state="ok")
                _precise_put(conn, x_user, d)
        if _auto_open(conn, x_user, docs, biz):
            return answer("todo")
        if (plan["on"] or a.get("now")) and len(a["made"]) < a["lots"]:      # 도는 중에 껐으면 만들던 것까지만
            wait = _auto_rest(conn, x_user, a, plan["rest"])
            if wait:
                return jsonify(ok=True, act="rest", next_at=wait, now=now(), auto=auto_view(conn, x_user))
            pick = _auto_choose(conn, x_user, look)
            blank = _auto_blank(conn, x_user, look) if len(pick) < PRECISE_PLAN["items"] and "count" in (data.get("can") or []) else []
            if blank:                                       # 찾아 둔 짝이 있는데 개수만 비었다 — 새로 찾거나 접기 전에 한 번 읽게 한다
                return jsonify(ok=True, act="count", items=[{"item_no": d["item_no"], "title": d["title"]} for d in blank], auto=auto_view(conn, x_user))
            far = not a["scanned"] and _auto_near(conn, x_user) < len(pick)      # 이번 차례에서 먼저 찾아 본다
            if (len(pick) < PRECISE_PLAN["items"] or far) and a["scanned"] < AUTO_SCANS and not _precise_scan(conn, x_user):
                precise_auto(conn, x_user, dict(a, scanned=a["scanned"] + 1))
                _precise_scan(conn, x_user, now())
                _precise_note(conn, x_user, "scan_by", "auto")
            if (len(pick) < PRECISE_PLAN["items"] or far or a["scanned"]) and _precise_scan(conn, x_user):
                return answer("scan")
            if pick:
                nos = {d["item_no"] for d in pick}
                for d in _precise_docs(conn, x_user):
                    if bool(d.get("booked")) != (d["item_no"] in nos):
                        _precise_put(conn, x_user, dict(d, booked=d["item_no"] in nos))
                return answer("make")
            a["why"] = "" if a["made"] else _auto_why(conn, x_user, a)
        _auto_let_go(conn, x_user)
        precise_auto(conn, x_user, dict(a, state="done"))
        return answer("done")
    return pay_after(_precise_open(lambda *z: pay_sync(*z) or _auto_look(*z), lock=False) or _precise_open(write))


@app.post("/api/precise/auto-now")
def precise_auto_now():
    """[정밀 지금 시작하기] — 확인 창에서 회원이 누른 때만. 피클은 이 표시 없이 꺼진 예약을 시작할 수 없다."""
    def write(conn, x_user, via_token, data):
        if via_token:
            return _precise_bad("앱에서 직접 눌러 주세요.", "FORBIDDEN", 403)
        if PRECISE_LOCK.get("save") or PRECISE_LOCK.get("market"):
            return _precise_bad("정밀 예약은 아직 준비 중이에요.", "OFF", 409)
        _precise_note(conn, x_user, "auto_now", json.dumps(now()))
        return jsonify(ok=True)
    return _precise_open(write)
