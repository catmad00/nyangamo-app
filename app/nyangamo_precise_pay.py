# nyangamo_precise_pay.py — app.py 조각: 정밀모드의 세트권. 냥허브에 «정밀 표시 → 시작(세트권) → 완료(돌려받기) → 전송함»을 알린다.
# 실행(run) 하나 = 대기열 항목 하나의 상품 1~3개. 세트권은 피클이 첫 일을 시작할 때 쓴다 — 기본을 기다리는 동안에는 쓰지 않는다.
# 🔴 실행 번호는 부르기 «전에» 적는다. 답을 못 받아도 같은 번호로 다시 부르면 서버가 두 번 빼지 않는다.
# 돌려받을지는 서버가 정한다. 그림을 못 그린 상품은 한 번 무료로 다시 만들고(원본 사진에 + 동그라미), 그래도 안 되면 그 상품 몫만 돌아온다. 회원이 뺀 상품은 돌아오지 않는다.

PAY_FEATURE = ("precise",)
PAY_HOLD = 60 * 60             # 초 — 이만큼 지나면 같은 번호로 다시 불러 점유를 늘린다(서버 점유는 2시간)
PAY_KEEP = 60                  # 끝난 실행을 이만큼 기억한다(전송 결과를 며칠 뒤에 알린다)
PAY_UNIT = 20                  # 세트권 1장 = 상품 20개분
PAY_DEAD = ("PRECISE_TAKEN", "ALREADY_DONE", "NOT_FOUND", "RUN_DONE", "RUN_ID_USED", "ITEMS_MISMATCH", "PRECISE_REFUNDED")      # 시작(set_start)이 이렇게 거절하면 같은 실행으로는 다시 해도 안 된다
CANT_DAY = ("ALREADY_DONE", "NOT_IN_QUEUE", "LIVE", "OPTION")      # 상품 탓인 거절 — 하루 동안 고르지 않는다. 그 밖(IN_SET = 멈춘 세트 안 등)은 이번 예약에서만 비켜 가고 다음에 다시 묻는다
PAY_SAY = {"NO_SETS": "세트권이 모자라요. 세트권을 산 뒤 채팅에 «정밀모드 이어서 해 줘»라고 해 주세요.", "NOT_CONNECTED": "냥허브 연결이 끊겼어요. 다시 연결해 주세요."}


def pay_units(n):
    """정밀 상품 n개의 값(상품 개수) — 서버와 같은 셈: 1개 7 · 2개 14 · 3개 20."""
    return -(-n * PAY_UNIT * PRECISE_PLAN["sets"] // PRECISE_PLAN["items"])


def _pay_runs(conn, x_user, runs=None):
    """실행 {번호: {q, nos, tried, state('' · paid · done · lost), attempt, retry, at, why, back, held}} — runs 를 주면 바꾼다."""
    if runs is None:
        return _json(_precise_note(conn, x_user, "runs")) or {}
    done = [k for k, r in runs.items() if r["state"] in ("done", "lost")]
    for k in done[:-PAY_KEEP]:
        del runs[k]
    _precise_note(conn, x_user, "runs", json.dumps(runs, ensure_ascii=False))
    return runs


def _pay_edit(conn, x_user, fn):
    """실행 기록을 잠그고 고친다 — 서버를 부르는 동안 화면이 바꾼 것을 덮지 않게."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        runs = _pay_runs(conn, x_user)
        out = fn(runs)
        _pay_runs(conn, x_user, runs)
        conn.commit()
        return out
    except BaseException:
        conn.rollback()
        raise


def _pay_fail(message, title=""):
    code = str(message.get("code") or "UPSTREAM_ERROR")
    error = PAY_SAY.get(code) or message.get("error") or "냥허브가 답하지 않아요. 잠시 뒤 다시 해 주세요."
    status = 503 if message.get("feature_pending") or message.get("retryable") else 402 if code == "NO_SETS" else 409
    more = {k: message[k] for k in ("refused", "server_error") if message.get(k)}      # 냥허브가 한 말 그대로 — 까닭을 잃지 않게
    return jsonify(ok=False, code=code, error=(title + " — " if title else "") + error, feature_pending=bool(message.get("feature_pending")), **more), status


def _pay_by(via_token, data):
    """누가 고른 것을 만드나 — booked(예약이 고른 묶음) · on(회원이 고른 결합)."""
    return "booked" if via_token and data.get("auto") is True else "on"


def _pay_ready(d, by="on"):
    return bool(d.get(by) and not d["go"] and _precise_set(d))


def _pay_doc(conn, x_user, no, **new):
    doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == no), None)
    if doc:
        _precise_put(conn, x_user, {**doc, **new})
        conn.commit()


def _pay_refuse(conn, x_user, by, no, title, r, nope):
    """냥허브가 받지 않은 상품. 예약이 고른 것이면 까닭(code)과 함께 적고 PICK_AGAIN — 하나 때문에 예약을 접지 않는다. nope = 이번에 거절된 것 모두(응답에 싣는다)."""
    said, code = _label(r.get("message"), 80) or "지금은 만들 수 없는 상품이에요", _text(r.get("code"), 40) or "REFUSED"
    nope.append({"no": no, "code": code, "message": said})
    if by == "booked" and no:
        _pay_doc(conn, x_user, no, booked=False, cant=now(), cant_code=code, cant_say=said)
        if code == "IN_SET":                              # 적어 둔 «멈춘 칸»이 낡았다 — 다음에 고를 때 새로 읽는다
            _precise_note(conn, x_user, "cells", "")
            conn.commit()
        return _pay_fail({"code": "PICK_AGAIN", "error": said, "refused": nope}, title)
    return _pay_fail({"code": code, "error": said + " 빼고 다시 눌러 주세요.", "refused": nope}, title)


def _pay_cant(d, since):
    """이 상품을 지금은 고르지 않나 — since = 이번 예약을 연 때. 까닭 없이 적힌 것(앞 판)은 다시 묻는다."""
    code = d.get("cant_code")
    return bool(code) and (now() - d.get("cant", 0) <= 86400 if code in CANT_DAY else d.get("cant", 0) >= since)


def _pay_kept(conn, x_user, new=None):
    """다시 고르는 동안 남겨 둔 표시 {상품번호: 대기열 항목} — 되돌렸다가 다시 붙이면 그때마다 대기열 맨 뒤로 옮겨진다. new 를 주면 바꾸고 앞의 것을 돌려준다."""
    old = _json(_precise_note(conn, x_user, "kept")) or {}
    if new is not None and new != old:
        _precise_note(conn, x_user, "kept", json.dumps(new) if new else "")
        conn.commit()
    return old


def pay_mark(conn, x_user, via_token, data):
    """[만들기] 앞 — 고른 상품을 냥허브 대기열에 «정밀»으로 표시한다(기본 세트가 같은 상품을 또 만들지 않게). 하나라도 안 되면 아무것도 시작하지 않는다."""
    by = _pay_by(via_token, data)
    mine = [d for d in _precise_docs(conn, x_user) if d.get(by) and not d["go"]]
    docs = [d for d in mine if _pay_ready(d, by)]
    if not mine:
        return None
    if len(docs) < len(mine):
        return _precise_bad("추가 상품이나 개수를 아직 정하지 않은 결합이 있어요.", "NOT_SET", 409)
    if _pay_off(conn, x_user):
        return _pay_fail({"retryable": True})             # 앞서 뺀 상품의 표시를 아직 못 지웠다 — 순서가 바뀌면 새 표시가 지워진다
    lost = [d["item_no"] for d in docs if not isinstance(d.get("queue_id"), int)]
    where = {d["item_no"]: d["queue_id"] for d in docs if d["item_no"] not in lost}
    if lost:
        message = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_state", {"nos": lost})
        if not message.get("ok"):
            return _pay_fail(message)
        where.update({str(i.get("no")): i["queue_id"] for i in message["res"].get("items") or [] if isinstance(i, dict) and isinstance(i.get("queue_id"), int)})
    again, kept = False, _pay_kept(conn, x_user)
    title, fresh, bad, looked, nope = {d["item_no"]: _label(d["title"], 30) for d in docs}, {}, None, set(lost), []
    miss = next((no for no in title if no not in where), "")
    if miss:
        return _pay_refuse(conn, x_user, by, miss, title[miss], {"code": "NOT_IN_QUEUE", "message": "대기열에 없는 상품이에요."}, nope)
    work = [(q, [no for no in title if where[no] == q]) for q in sorted(set(where.values()))]
    while work and not bad:
        q, nos = work.pop(0)
        message = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_mark", {"queue_id": q, "nos": nos}, not_found_is_pending=False)
        if message.get("code") == "NOT_FOUND" and not message.get("feature_pending"):      # 그 항목이 통째로 없어졌다 — 상품마다 옮긴 곳을 찾는다
            message = {"ok": True, "res": {"refused": [{"no": n, "code": "NOT_IN_QUEUE", "message": "대기열에 없는 상품이에요."} for n in nos]}}
        if not message.get("ok"):
            bad, again = _pay_fail(message), False
            break
        fresh.setdefault(q, []).extend(str(n) for n in message["res"].get("marked") or [])
        for r in [r for r in message["res"].get("refused") or [] if isinstance(r, dict)]:
            no = str(r.get("no"))
            if r.get("code") == "NOT_IN_QUEUE" and no in title and no not in looked:      # 표시를 되돌리면 냥허브가 대기열 맨 뒤 새 항목으로 옮긴다 — 옮긴 곳을 찾아 이어서 표시한다
                looked.add(no)
                found = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_state", {"nos": [no]})
                if not found.get("ok"):
                    bad, again = _pay_fail(found), False
                    break
                to = next((i.get("queue_id") for i in found["res"].get("items") or [] if isinstance(i, dict) and str(i.get("no")) == no), None)
                if isinstance(to, int) and to != q:
                    where[no] = to
                    _pay_doc(conn, x_user, no, queue_id=to)
                    work.append((to, [no]))
                    continue
            bad, again = _pay_refuse(conn, x_user, by, no, title.get(no, ""), r, nope), by == "booked"
            if not again:
                break
    if again:                                             # 곧 남은 것으로 다시 고른다 — 붙인 표시는 두고, 끝내 안 고른 것만 나중에 지운다
        _pay_kept(conn, x_user, {**kept, **{no: q for q, nos in fresh.items() for no in nos}})
        return bad
    if bad:                                               # 이번에 새로 붙인 표시만 되돌린다
        _pay_unmark(conn, x_user, [(q, nos, "requeue") for q, nos in fresh.items() if nos])
        _pay_off(conn, x_user)
        return bad
    _precise_note(conn, x_user, "marks", json.dumps({**kept, **where}))      # 남겨 뒀지만 고르지 않은 표시는 pay_open 이 지운다
    _pay_kept(conn, x_user, {})
    return None


def _pay_bundled(conn):
    """냥허브가 공급사가 다른 상품을 한 묶음으로 세나."""
    return feature_state(conn, ("precise_bundle",), stale_ok=True) is True


def _pay_lots(conn, docs):
    """세트권을 세는 단위 — 3개씩. 같은 공급사끼리 붙여 실행 수를 줄인다. 묶음을 모르는 냥허브면 공급사마다 따로."""
    docs, one, size = sorted(docs, key=lambda d: d.get("queue_id") or 0), _pay_bundled(conn), PRECISE_PLAN["items"]
    groups = [docs] if one else [[d for d in docs if d.get("queue_id") == q] for q in dict.fromkeys(d.get("queue_id") for d in docs)]
    return [g[i:i + size] for g in groups for i in range(0, len(g), size)]


def pay_open(conn, x_user, docs):
    """표시를 마친 상품을 대기열 항목마다 실행 하나로 묶는다 → 시작할 상품. 부르는 쪽이 잠그고 있다."""
    where, runs, out = _json(_precise_note(conn, x_user, "marks")) or {}, _pay_runs(conn, x_user), []
    for lot in _pay_lots(conn, [dict(d, queue_id=where[d["item_no"]]) for d in docs if d["item_no"] in where]):
        bundle = "pb-" + uuid.uuid4().hex if _pay_bundled(conn) else ""    # 상품 3개 = 한 묶음 — 공급사가 달라 실행이 나뉘어도 세트권 1장
        for q in dict.fromkeys(d["queue_id"] for d in lot):
            mine = [d for d in lot if d["queue_id"] == q]
            rid = "pc-" + uuid.uuid4().hex
            runs[rid] = {"q": q, "nos": [d["item_no"] for d in mine], "tried": False, "state": "", "attempt": 1, "retry": [], "at": 0, "why": "", "back": 0, "held": 0, "bundle": bundle}
            out += [dict(d, run=rid, back="") for d in mine]
    gone = [[q, [no], "requeue"] for no, q in where.items() if no not in [d["item_no"] for d in out]]      # 표시하는 사이에 회원이 뺐다
    if gone:
        _precise_note(conn, x_user, "unmark", json.dumps((_json(_precise_note(conn, x_user, "unmark")) or []) + gone))
    _precise_note(conn, x_user, "marks", "")
    _pay_runs(conn, x_user, runs)
    return out


def pay_start(conn, x_user, via_token, data):
    """피클이 첫 일을 시작하기 직전 — 세트권을 쓴다. 못 쓰면 시작하지 않는다. 시작을 알리지 않고 결과부터 와도 쓴 뒤에 받는다."""
    if not via_token:
        return None
    if data.get("start") is True:
        _precise_pc_look(conn, x_user)
    doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
    if not doc or not doc["go"] or data.get("part") not in _precise_todo(doc, _precise_prefs(conn, x_user)) or _precise_basic(conn, x_user):
        return None                                       # 시작할 수 없는 일 — 까닭은 결과 창구가 말한다
    rid = doc.get("run") or ""
    run = _pay_runs(conn, x_user).get(rid)
    if not run:
        return _precise_bad("세트권을 쓴 기록이 없는 상품이에요. 상품을 빼고 다시 골라 주세요.", "NOT_PAID", 409)
    if run["state"] in ("done", "lost") or run["state"] == "paid" and (data.get("start") is not True or now() - run["at"] < PAY_HOLD):
        return None if run["state"] != "lost" else _precise_bad(run["why"] or "다른 곳에서 만들고 있는 상품이에요.", "BLOCK_LOST", 409)
    message = _pay_claim(conn, x_user, rid)
    return None if message.get("ok") else _pay_fail(message)


def _pay_claim(conn, x_user, rid):
    """set_start — 같은 번호로 몇 번을 불러도 세트권은 한 번만 빠지고, 놓친 상품을 다시 잡는다."""
    def tried(runs):
        runs[rid]["tried"] = True                         # 답을 못 받아도 썼을 수 있다
        return dict(runs[rid])
    run = _pay_edit(conn, x_user, tried)
    biz = send_biz(conn, x_user)[0]
    message = second_call(conn, x_user, PAY_FEATURE, "set_start", {"set_id": rid, "precise": {"queue_id": run["q"], "nos": run["nos"], **({"bundle": run["bundle"]} if run.get("bundle") else {})}, **({"biz_id": biz} if biz else {})}, not_found_is_pending=False)
    _sets_cache.pop(x_user, None)

    def told(runs):
        r = runs[rid]
        if message.get("ok"):
            r.update(state="paid", at=now(), why="")
        else:
            if message.get("code") == "NO_SETS" and r["state"] != "paid":
                r["tried"] = False                        # 빠진 것이 없다
            r["why"] = PAY_SAY.get(message.get("code")) or message.get("error") or "냥허브가 답하지 않아요."
            if message.get("code") in PAY_DEAD and r["state"] != "paid" and not message.get("feature_pending"):      # 이미 쓴 실행은 완료 보고로 끝나야 돌려받을 것을 돌려받는다
                r["state"] = "lost"
    _pay_edit(conn, x_user, told)
    return message


def pay_drop(conn, x_user, doc, after):
    """만들기로 한 상품을 뺀다. 세트권을 쓰기 전이면 표시까지 지운다 → 뺐나. 이미 썼으면 실행에 남아 «뺌»으로 끝난다(돌려받지 않는다). 부르는 쪽이 잠그고 있다."""
    runs = _pay_runs(conn, x_user)
    run = runs.get(doc.get("run") or "")
    if not run or run["tried"]:
        return False
    run["nos"].remove(doc["item_no"])
    if not run["nos"]:
        del runs[doc["run"]]
    _pay_runs(conn, x_user, runs)
    doc["run"] = ""
    _pay_unmark(conn, x_user, [(run["q"], [doc["item_no"]], after)])
    return True


def _pay_unmark(conn, x_user, rows):
    _precise_note(conn, x_user, "unmark", json.dumps((_json(_precise_note(conn, x_user, "unmark")) or []) + [list(r) for r in rows]))
    conn.commit()


def _pay_off(conn, x_user):
    """적어 둔 표시 지우기를 냥허브에 알린다 → 아직 남았나. 못 닿으면 적어 둔 채 다음에 다시."""
    rows = _json(_precise_note(conn, x_user, "unmark")) or []
    while rows:
        q, nos, after = rows[0]
        message = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_cancel", {"queue_id": q, "nos": nos, "after": after}, not_found_is_pending=False)
        if not message.get("ok") and _pay_later(message):
            return True
        rows = [r for r in _json(_precise_note(conn, x_user, "unmark")) or [] if r != rows[0]]
        _precise_note(conn, x_user, "unmark", json.dumps(rows) if rows else "")
        conn.commit()
    return False


def _pay_later(message):
    """다시 하면 될 수 있는 실패인가."""
    return bool(message.get("feature_pending") or message.get("retryable") or message.get("code") in ("NOT_CONNECTED", "BUSY", "RATE_LIMITED", "UPSTREAM_ERROR", "SERVER_ERROR"))


def _pay_results(conn, x_user, rid, run):
    """이 실행의 상품이 모두 끝났으면 완료 보고에 실을 줄 | None(아직)."""
    docs, prefs, look, out = {d["item_no"]: d for d in _precise_docs(conn, x_user)}, _precise_prefs(conn, x_user), _precise_look(conn, x_user), []
    notes = feature_state(conn, ("precise_notes",), stale_ok=True) is True
    for no in run["retry"] if run["attempt"] == 2 else run["nos"]:
        d = docs.get(no)
        if not d or not d["go"] or d.get("run") != rid:
            out.append({"no": no, "state": "excluded", "reason": "회원이 뺌"})
            continue
        if _precise_stage(d, prefs) not in ("look", "ok"):
            return None
        if d["photo"]["state"] == "failed":
            out.append({"no": no, "state": "failed", "reason": _label(d["photo"].get("note"), 80) or "그림을 그리지 못함"})
            continue
        if d["photo"]["state"] not in ("ready", "ok"):
            return None
        step = _precise_step(look, d)["step"] or "basic"
        tpl = look["basic"] if step == "basic" else step_want(step, "smartstore")
        out.append({"no": no, "state": "done", **({"group": step, "rate": tpl["rate"], "add_price": tpl["add_price"]} if notes else {})})
    return out


def _pay_finish(conn, x_user, rid):
    """완료 보고 하나. 못 닿으면 그대로 두고 다음에 다시 — 같은 보고를 두 번 해도 서버가 한 번만 센다."""
    run = _pay_runs(conn, x_user).get(rid)
    results = _pay_results(conn, x_user, rid, run) if run and run["state"] == "paid" else None
    if results is None:
        return
    body = {"run_id": rid, "attempt": run["attempt"], "results": results}
    message = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_finish", body, not_found_is_pending=False)
    if message.get("code") in ("RUN_RELEASED", "SET_NOT_PAID") and _pay_claim(conn, x_user, rid).get("ok"):      # 오래 걸려 놓쳤다 — 같은 번호로 다시 잡고 한 번 더
        message = second_call(conn, x_user, PAY_FEATURE, "supplier_queue_precise_finish", body, not_found_is_pending=False)
    _sets_cache.pop(x_user, None)                         # 돌려받은 것이 곧바로 보이게
    if not message.get("ok"):
        if not _pay_later(message):
            def lost(runs):
                runs[rid].update(state="lost", why=message.get("error") or "완료를 적지 못했어요.")
            _pay_edit(conn, x_user, lost)
        return
    res = message["res"]
    cost = res.get("cost") if isinstance(res.get("cost"), dict) else {}
    retry = [str(n) for n in res.get("retry") or []] if res.get("status") == "retry" else []

    def told(runs):
        r = runs[rid]
        if r["attempt"] != run["attempt"] or r["state"] != "paid":
            return                                        # 나란히 온 요청이 먼저 적었다
        docs = {d["item_no"]: d for d in _precise_docs(conn, x_user) if d.get("run") == rid and d["go"]}
        failed = retry or [x["no"] for x in results if x["state"] == "failed"]
        if retry:
            r.update(attempt=2, retry=retry, at=now())
        else:
            r.update(state="done", back=_set_count(cost.get("refunded_units")) or 0, held=_set_count(cost.get("held_units")) or 0)
        for no in failed:
            d = docs.get(no)
            if not d or d["photo"]["state"] != "failed":
                continue                                  # 그새 회원이 다른 그림을 골랐다
            d.update(_precise_blank(("photo",) + PRECISE_USES_PHOTO, d["photo"], "circle" if retry else ""))       # 무료로 한 번 더는 거의 늘 되는 길로 — 원본 사진에 + 동그라미
            if not retry:                                 # 돌려받고 끝 — 앱은 한 줄로 알리기만 하고 다시 권하지 않는다
                d.update(go=False, on=False, off=True, run="", ran=rid, back="그림을 만들지 못해 %s" % ("돌려받을 세트권을 확인하고 있어요" if r["held"] else "세트권을 돌려받았어요"))
            _precise_put(conn, x_user, d)
    _pay_edit(conn, x_user, told)


def _pay_sent(conn, x_user):
    """전송 결과를 냥허브에 알린다 — 다 간 상품은 nos, 일부만 간 상품은 part_nos, 마켓마다의 결과는 markets."""
    runs, groups, notes = _pay_runs(conn, x_user), {}, feature_state(conn, ("precise_notes",), stale_ok=True) is True
    coded, words = queue_part_on(conn, QUEUE_STATE_FEATURE[0]), {c: label for c, label, _ in SEND_CODES}
    why = lambda note: {"code": send_code(note)} if coded else {"reason": words.get(send_code(note), "그 밖의 까닭")}
    for d in _precise_docs(conn, x_user):
        if d.get("tell") and runs.get(d.get("run") or "", {}).get("state") == "done":
            groups.setdefault(d["run"], []).append(d)
    for rid, docs in groups.items():
        body, seen = {"run_id": rid, "nos": [], "part_nos": [], "markets": {}}, {}
        for d in docs:
            send = _send_of(d, d["tell"]) or {}
            rows, state = send.get("markets") or {}, _send_state(send)
            seen[d["item_no"]] = json.dumps(rows, sort_keys=True)
            if state in ("sent", "partial"):
                body["nos" if state == "sent" else "part_nos"].append(d["item_no"])
            if rows:
                body["markets"][d["item_no"]] = {m: {"ok": True} if v[0] else {"ok": False, **why(v[1])} for m, v in rows.items()}
        if not notes:
            del body["markets"]
        if body["nos"] or body["part_nos"] or body.get("markets"):
            message = second_call(conn, x_user, QUEUE_SENT_FEATURE, "supplier_queue_sent", body, not_found_is_pending=False)
            if not message.get("ok") and _pay_later(message):
                continue

        def told(_):
            for d in _precise_docs(conn, x_user):
                send = _send_of(d, d.get("tell")) or {}
                if d["item_no"] in seen and json.dumps(send.get("markets") or {}, sort_keys=True) == seen[d["item_no"]]:       # 그새 새 결과가 왔으면 다음에 또 알린다
                    _precise_put(conn, x_user, dict(d, tell=""))
        _pay_edit(conn, x_user, told)


def pay_sync(conn, x_user, via_token=False, data=None):
    """밀린 것을 냥허브에 알린다 — 표시 지우기 → 완료 → 전송. 할 것이 없으면 서버를 부르지 않는다."""
    _pay_off(conn, x_user)
    for rid, run in list(_pay_runs(conn, x_user).items()):
        if run["state"] == "paid":
            _pay_finish(conn, x_user, rid)
    _pay_sent(conn, x_user)


def pay_after(out):
    """창구가 끝난 뒤 밀린 것을 알린다. 이 회원의 답은 이미 정해졌다 — 알리지 못해도 답은 그대로."""
    if not isinstance(out, tuple):
        _precise_open(pay_sync, lock=False)
    return out


def pay_view(runs, doc):
    """화면에 보일 한 줄 — {paid, lost(이 상품은 더 만들 수 없다), why}."""
    run = runs.get(doc.get("run") or "") or {}
    return {"paid": bool(run.get("tried")), "lost": run.get("state") == "lost", "why": run.get("why") or ("추가 상품을 붙여 한 번 더 만들어요. 세트권은 더 쓰지 않아요." if run.get("attempt") == 2 and run.get("state") == "paid" and doc["item_no"] in run["retry"] else "")}


def pay_cost(conn, docs):
    """지금 고른 짝을 만들면 쓰는 양(상품 개수). 예비는 세지 않는다."""
    return sum(pay_units(len(lot)) for lot in _pay_lots(conn, [d for d in docs if d.get("on") and not d["go"]]))
