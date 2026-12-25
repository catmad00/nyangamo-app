"""처음 쓰는 사람 안내 — «다음 할 일» 하나를 계산하는 한 곳 · 상품 필터. app.py 가 같은 이름공간에 읽어 들인다.

  GET  api/next                  지금 할 일 하나 {step, n, total, title, what, button, action, skip, block, done[]}
  POST api/next {ack: 단계}      «확인했어요 · 없어요 · 나중에» — 데이터로 알 수 없는 것만 적는다(START_ACKS)
  POST api/agent-token           스크립트용 토큰(저장하지 않음)
  POST api/agent-key             스크립트가 앱을 부를 때 서명하는 열쇠
  GET/POST api/sourcing/filter   냥허브 상품 필터(가격대 · 기본 제외) — 앞으로 담는 공급사부터 적용

세트를 끝낸 적이 있는 사람에게는 처음부터 «끝»이다. 화면 카드와 scripts/nyangamo_next.py 가 이 답 하나를 같이 읽는다.
"""

START_FEATURE = ["start_guide"]
FILTER_FEATURE = ["sourcing_filter"]
FEATURE_WAIT["sourcing_filter"] = "상품 필터는 서버 배포 대기 중입니다."
START_OLD_USER = 14 * 86400          # 세트 기록은 14일만 남는다 — 이보다 오래 연결해 둔 사람은 기록이 없어도 쓰던 사람
START_ACKS = ("invite", "shipping", "filter", "flow", "result", "send", "auto")
START_SHIP_REASONS = ("no_shipping_place", "no_return_place", "no_policy")
FILTER_PRICE_MAX = 10 ** 8
# 단계 → (제목, 쉬운 말 한 줄, 버튼, 화면이 할 일). ask = 피클 채팅으로 이어 가기(고정 문구 하나) · key = 키 시트를 열며 가져오기 · run = [지금 시작]과 같은 문구
START_STEPS = {
    "connect": ("냥허브 연결", "상품을 고르고 가공하는 냥허브와 이 앱을 이어요", "로그인 코드 받기", "connect"),
    "invite": ("추천 코드", "친구에게 받은 코드가 있으면 넣어 주세요 · 나중에 세트권 화면에서도 넣을 수 있어요", "추천 코드 넣기", "invite"),
    "account": ("도매매 계정", "피클이 보안 카드로 도매매 아이디·비밀번호를 받아 금고에만 넣어요", "도매매 계정 등록", "ask"),
    "check": ("스피드고 점검", "마켓이 어디까지 연결됐는지 읽기만 해요 · 약 2분", "점검하기", "ask"),
    "market": ("마켓 세팅", "상품을 올릴 마켓을 스피드고에 연결해요 · 한 곳만 돼도 시작할 수 있어요", "마켓 연결하기", "ask"),
    "shipping": ("마켓 배송 설정", "출고지·반품지·배송비가 맞는지 한 번 확인해요", "배송 설정 확인", "ask"),
    "domeggook": ("도매꾹 키", "스피드고에 저장된 키를 찾아 냥허브에 넣어요 · 없으면 새로 발급해서 스피드고와 냥허브에 넣어요", "스피드고에서 가져오기", "key"),
    "filter": ("상품 필터", "성인·허가 필요한 상품은 자동으로 빼요", "필터 확인하기", "ask"),
    # 대표이미지는 사용자 본인 구글 계정의 Flow 로 그린다(크레딧도 그 계정) — 가입·로그인 여부는 알 길이 없어 «했어요»로 넘긴다
    "flow": ("Google Flow 가입", "대표이미지를 그리는 구글 Flow 에 내 구글 계정으로 한 번 로그인해요 · 1~2분", "Flow 가입하기", "ask"),
    "supplier": ("첫 공급사", "AI 가 인기 상품에서 시작하기 좋은 공급사 한 곳을 골라 담아요", "AI 가 골라 담기", "ask"),
    "set": ("첫 세트", "세트권 1장으로 상품 20개의 이름·사진·상세를 만들어요", "첫 세트 시작", "run"),
    "result": ("결과 확인", "바뀐 상품명과 사진을 전후로 견줘 볼 수 있어요", "결과 보기", "result"),
    "send": ("마켓 전송", "마음에 들면 마켓에 올려요 · 보내기 전에 꼭 물어봐요", "마켓에 보내기", "ask"),
    "auto": ("매일 자동 작업", "정한 시각마다 AI 가 알아서 다음 상품을 만들어요", "자동 작업 켜기", "ask"),
}
START_SKIP = {"invite": "추천 코드 없어요", "flow": "나중에 할게요", "send": "나중에 보낼게요", "auto": "나중에 할게요"}


def _start_state(conn, x_user):
    row = conn.execute("SELECT state_json FROM start_guide WHERE x_user=?", (x_user,)).fetchone()
    return (_json(row["state_json"]) if row else None) or {}


def _start_save(conn, x_user, state):
    conn.execute("INSERT OR REPLACE INTO start_guide(x_user, state_json, updated_at) VALUES(?,?,?)",
                 (x_user, json.dumps(state, ensure_ascii=False), now()))
    conn.commit()


def start_ack(conn, x_user, step):
    state = _start_state(conn, x_user)
    if step not in state.get("ack", []):
        _start_save(conn, x_user, dict(state, ack=[*state.get("ack", []), step]))


def _start_set_done(conn, x_user, since=0):
    """상품을 하나라도 만든 세트가 끝난 적이 있나(done_items -1 = 수를 안 보낸 옛 보고)."""
    return conn.execute("SELECT 1 FROM schedule_runs WHERE x_user=? AND ended_at>? AND done_items<>0 LIMIT 1",
                        (x_user, since)).fetchone() is not None


def _start_used(conn, x_user, user, connected_markets):
    """이 안내가 생기기 전부터 쓰던 사람 — 처음 부를 때 한 번만 본다."""
    sched = conn.execute("SELECT enabled FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
    old = user is not None and 0 < int(user["created_at"] or 0) < now() - START_OLD_USER
    return (_start_set_done(conn, x_user) or bool(sched and sched["enabled"]) or bool(old and connected_markets)
            or conn.execute("SELECT 1 FROM curation_logs WHERE x_user=? LIMIT 1", (x_user,)).fetchone() is not None)


def filter_view(raw):
    """상품 필터 화이트리스트. 모양이 아니면 None(옛 서버)."""
    if not isinstance(raw, dict) or "defaults_on" not in raw:
        return None
    return {"price_min": _set_count(raw.get("price_min")) or 0, "price_max": _set_count(raw.get("price_max")) or 0,
            "exclude_adult": raw.get("exclude_adult") is not False, "defaults_on": bool(raw.get("defaults_on")),
            "defaults_count": _set_count(raw.get("defaults_count")), "banned_count": _set_count(raw.get("banned_count")),
            "saved": bool(raw.get("saved"))}


def filter_text(f):
    low, high = f["price_min"], f["price_max"]
    price = "{:,}원부터 {:,}원까지만 담아요".format(low, high) if low and high else "{:,}원 이상만 담아요".format(low) if low \
        else "{:,}원 이하만 담아요".format(high) if high else "가격 제한은 없어요"
    return "%s 자동으로 빼요 · %s" % ("성인·허가 필요한 상품은" if f["defaults_on"] else "성인 상품은", price)


def start_next(conn, x_user):
    """→ (응답, 실패 message). 서버 답을 못 받았으면 단계를 지어내지 않고 실패를 그대로 돌려준다."""
    state, user = _start_state(conn, x_user), get_user(conn, x_user)
    setup = setup_view(conn, x_user)
    markets = setup["state"]["markets"]
    linked = sum(m["status"] == "connected" for m in markets)
    if not state.get("began"):
        state = dict(state, began=now(), done=_start_used(conn, x_user, user, linked))
        _start_save(conn, x_user, state)
    connected = user is not None and bool(user["app_token"])
    if state.get("done"):
        return {"step": "done", "n": 0, "total": 0, "title": "처음 세팅 끝", "what": "", "done": []}, None
    acks, set_ok, since = state.get("ack", []), bool(state.get("set_ok")), state.get("since", 0)
    if not set_ok and _start_set_done(conn, x_user, since):
        state = dict(state, set_ok=True)
        _start_save(conn, x_user, state)
        set_ok = True
    hub = None                                         # None = 아직 안 물었거나 옛 서버(그 값으로 정하는 단계는 빠진다)
    if connected and not set_ok:
        message = second_call(conn, x_user, START_FEATURE, "start_status", {})
        if message.get("ok"):
            hub = message["res"]
        elif message.get("code") == "NOT_CONNECTED":
            connected = False
        elif not message.get("feature_pending") or message.get("code") == "SERVER_NOT_DEPLOYED":     # 옛 서버가 아니라 못 닿은 것
            return None, message
    flt = filter_view(hub.get("filter")) if hub else None
    invite = hub.get("invite") if hub and isinstance(hub.get("invite"), dict) else {}
    if since and invite.get("can_redeem") is False and not invite.get("redeemed"):     # 바꾼 계정도 첫 세트를 끝낸 계정이다
        _start_save(conn, x_user, dict(state, done=True))
        return {"step": "done", "n": 0, "total": 0, "title": "처음 세팅 끝", "what": "", "done": []}, None
    sets_left = _set_count(hub.get("sets_left")) if hub else None
    ship = [m for m in markets if m["status"] == "needs_human" and m["reason"] in START_SHIP_REASONS]
    waiting = any(m["status"] == "waiting" for m in markets)
    stage = setup["stage"] if isinstance(setup["stage"], dict) and setup["stage"].get("step") == "status" else {}
    login_bad = stage.get("exit_code") == 4
    rows = conn.execute("SELECT COUNT(*) AS n, SUM(sent=1 OR send_state IN ('sent','partial')) AS sent,"
                        " SUM(send_state='failed') AS failed FROM curation_logs WHERE x_user=? AND created_at>=?", (x_user, since)).fetchone()
    sched = conn.execute("SELECT enabled FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone()
    # 단계 → 끝났나. 빠진 단계(옛 서버 · 추천 코드를 넣을 수 없는 사람)는 세지 않는다
    steps = [("connect", connected)]
    if invite.get("can_redeem") is True and not invite.get("redeemed") and "invite" not in acks:
        steps.append(("invite", False))
    steps += [("account", setup["reported"] or bool(stage and not login_bad)), ("check", setup["reported"]),
              ("market", linked > 0 or bool(ship and not waiting)), ("shipping", linked > 0 and "shipping" in acks)]
    if not connected or set_ok or (hub and isinstance(hub.get("domeggook_key"), bool)):
        steps.append(("domeggook", bool(hub and hub["domeggook_key"])))
    if not connected or set_ok or flt:
        steps.append(("filter", "filter" in acks))
    if settings_view(_settings_row(conn, x_user))["use_flow"]:              # Flow 를 끈 사람에게는 없는 단계
        steps.append(("flow", "flow" in acks))
    if not connected or set_ok or (hub and _set_count(hub.get("queue_todo")) is not None):
        steps.append(("supplier", bool(hub and _set_count(hub.get("queue_todo")))))
    if set_ok:                                        # 첫 세트를 끝냈으면 대기열이 비어도 앞 단계로 돌아가지 않는다
        steps = [(key, key != "connect" or ok) for key, ok in steps]
    steps += [("set", set_ok), ("result", "result" in acks or not rows["n"]),
              ("send", bool(rows["sent"]) or "send" in acks or not rows["n"]), ("auto", "auto" in acks or bool(sched and sched["enabled"]))]
    at = next((i for i, (_, ok) in enumerate(steps) if not ok), None)
    if at is None:
        _start_save(conn, x_user, dict(state, done=True))
        return {"step": "done", "n": len(steps), "total": len(steps), "title": "처음 세팅 끝", "what": "이제 매일 알아서 돌아가요" if sched and sched["enabled"] else "",
                "done": [key for key, _ in steps]}, None
    key = steps[at][0]
    title, what, button, action = START_STEPS[key]
    block, sub = "", ""
    if key == "account" and login_bad:
        block = "도매매에 로그인하지 못했어요 · 아이디·비밀번호를 다시 확인해 주세요"
    elif key == "market":
        sub = "contact" if "as_phone" in setup["contact"]["missing"] else "template" if waiting else ""
        if waiting:
            what, button = "마켓은 연결됐어요 · 상품을 올릴 때 쓸 기본 틀만 만들면 돼요", "기본 틀 만들기"
    elif key == "shipping" and ship:
        block = " · ".join("%s: %s" % (m["label"], m["reason_text"] or "배송 설정이 비어 있어요") for m in ship)
    elif key == "filter":
        what = filter_text(flt)
    elif key == "set":
        last = conn.execute("SELECT done_items FROM schedule_runs WHERE x_user=? AND ended_at>? ORDER BY ended_at DESC LIMIT 1", (x_user, since)).fetchone()
        if schedule_progress(conn, x_user)["running"]:
            sub, what, button, action = "running", "AI 가 첫 세트를 만들고 있어요 · 20개면 40분쯤 걸려요", "작업 화면 보기", "live"
        elif sets_left == 0:
            sub, block, button, action = "no_sets", "세트권이 없어요 · 1장이면 상품 20개를 만들어요", "세트권 사기", "buy"
        elif last is not None:
            block = "지난 세트에서는 완성된 상품이 없었어요 · 다시 시작할 수 있어요"
    elif key == "send":
        if send_moving(conn, x_user):
            sub, what, button, action = "running", "마켓에 보내는 중이에요", "전송 현황 보기", "result"
        elif rows["failed"]:
            block = "보내지 못한 상품이 %d개 있어요 · 사유를 보고 다시 보낼 수 있어요" % rows["failed"]
    hub_url = _https_url(hub.get("hub_url")) if hub else ""
    return {"step": key, "sub": sub, "n": at + 1, "total": len(steps), "title": title, "what": what, "button": button, "action": action,
            "skip": START_SKIP.get(key) if sub != "running" else None, "block": block, "done": [k for k, _ in steps[:at]],
            # 마켓이 한 곳도 안 되면 세트를 돌려도 올릴 곳이 없다 — 화면이 [지금 시작]을 잠근다
            "hold_start": key in ("account", "check", "market") or (key == "shipping" and not linked),
            "contact_missing": setup["contact"]["missing"], "filter": flt, "sets_left": sets_left,
            "hub_url": hub_url if (hub_url or "").startswith("https://catmad.kr/") else ""}, None


@app.route("/api/next", methods=["GET", "POST"])
def start_guide():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if request.method == "POST":
            data = request.get_json(silent=True)
            step = data.get("ack") if isinstance(data, dict) else None
            if step not in START_ACKS:
                return jsonify(ok=False, code="BAD_REQUEST", error="ack 는 %s 중 하나입니다." % " · ".join(START_ACKS)), 400
            if step == "shipping" and not any(m["status"] == "connected" for m in setup_view(conn, x_user)["state"]["markets"]):
                return jsonify(ok=False, code="MARKET_FIRST", error="연결된 마켓이 한 곳은 있어야 해요."), 409
            start_ack(conn, x_user, step)
        body, message = start_next(conn, x_user)
        return second_fail(message) if message else jsonify(ok=True, **body)
    finally:
        conn.close()


@app.route("/api/sourcing/filter", methods=["GET", "POST"])
def sourcing_filter():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        body, action = {}, "sourcing_filter_get"
        if request.method == "POST":
            data = request.get_json(silent=True)
            body = {k: data[k] for k in ("price_min", "price_max", "defaults_on") if k in data} if isinstance(data, dict) else {}
            if not body or not all(isinstance(v, bool) if k == "defaults_on" else type(v) is int and 0 <= v <= FILTER_PRICE_MAX for k, v in body.items()):
                return jsonify(ok=False, code="BAD_REQUEST", error="공급가는 0 이상 정수(0 = 제한 없음), 허가 상품 빼기는 켜기/끄기입니다."), 400
            if len(body) < 3:                          # 안 보낸 칸은 지금 값 그대로
                message = second_call(conn, x_user, FILTER_FEATURE, action, {})
                if not message.get("ok"):
                    return second_fail(message)
                now_set = filter_view(message["res"]) or {}
                body = dict({k: now_set[k] for k in ("price_min", "price_max", "defaults_on") if k in now_set}, **body)
            if body.get("price_max") and body.get("price_min", 0) > body["price_max"]:
                return jsonify(ok=False, code="BAD_REQUEST", error="가장 싼 공급가가 더 커요."), 400
            action = "sourcing_filter_set"
        message = second_call(conn, x_user, FILTER_FEATURE, action, body)
        if not message.get("ok"):
            return second_fail(message)
        view = filter_view(message["res"])
        if view is None:
            return jsonify(ok=False, code="BAD_RESPONSE", error="필터 값을 읽지 못했어요."), 502
        if request.method == "POST":
            start_ack(conn, x_user, "filter")
        return jsonify(ok=True, filter=view)
    finally:
        conn.close()


@app.post("/api/agent-token")
def agent_token():
    """스크립트용 토큰을 앱의 연결로 대신 받는다 — 부르는 곳은 nyangamo_api_client.py auth-app 하나(화면에서 쓰지 말 것). 저장·기록하지 않고 지나가기만 한다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "agent_token", 5, 600):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        message = second_call(conn, x_user, ["worker_token"], "worker_token", {})
        if not message.get("ok"):
            return second_fail(message)
        res = jsonify(ok=True, token=message["res"].get("token"), device_name=_text(message["res"].get("device_name"), 64))
        res.headers["Cache-Control"] = "no-store"
        return res
    finally:
        conn.close()


@app.post("/api/agent-key")
def agent_key_get():
    """{key} — 스크립트가 서명할 열쇠(회원마다 하나 · 부를 때마다 같다). 부르는 곳은 scripts/live_signal.py 하나(화면에서 쓰지 말 것)."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
    conn = db()
    try:
        if not rate_ok(conn, x_user, "agent_key", 20, 600):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        res = jsonify(ok=True, key=agent_key(conn, x_user, make=True))
        conn.commit()
        res.headers["Cache-Control"] = "no-store"
        return res
    finally:
        conn.close()
