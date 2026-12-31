# nyangamo_sets.py — 냥아모 백엔드 조각(세트권 · 포인트로 세트권 구매 · 초대 코드 · 대기열 블록 받아가기). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# 서버 pickle-api sets_status · sets_buy · set_start · set_finish · invite_redeem 을 X-User 별로 그대로 잇는다.
# 세트권과 포인트는 따로다 — 세트는 세트권만 쓰고(없으면 402 NO_SETS), 포인트는 세트권·프롬프트를 살 때만 빠진다.
# 피클 AI 도 세트 시작·끝에 부르므로 화면(X-User) 또는 AI 토큰(curation_writer)을 받는다.

SETS_FEATURE = ["sets"]
QUEUE_FEATURE = ["queue_take"]
QUEUE_SENT_FEATURE = ["queue_sent"]
QUEUE_PART_FEATURE = ["queue_sent_part"]        # 일부 마켓만 성공한 상품도 받는 서버(계약 §28.4)
# 서버가 상품 목록을 직접 받는 동안(최대 36초쯤)까지 기다린다. 피클 미니앱은 요청을 10초에 끊으므로
# 그 전에 «다시 부르세요»로 답한다 — 같은 run_id 로 다시 부르면 받던 자리부터 잇는다
QUEUE_NEXT_READ = 45.0 if os.environ.get("NYANGAMO_PLATFORM") in ("muse", "web") else 9.0
QUEUE_BLOCK_MAX = 29               # 한 블록 최대 상품 수(서버 PICKLE_SET_BLOCK_MAX)
QUEUE_STATE_FEATURE = ["send_state"]             # 상품별 전송 상태와 마켓별 까닭을 받는 서버(계약 §28.4)
QUEUE_DONE_KEEP = 30 * 86400       # 서버가 실행 기록을 지우는 때(PICKLE_KEEP_DAYS)와 같다
QUEUE_SENT_GIVE_UP = ("ROUND_CHANGED", "RUN_NOT_FOUND", "BAD_INPUT")      # 전송 보고 — 다시 해도 안 되는 것만 버린다
QUEUE_RESULT_STATES = ("done", "sent", "excluded", "failed")
# 제외·실패 사유 분류 — 피클은 이 키로 보내고(지침 §7.3), 글로 와도 낱말로 가른다. 화면은 이 짧은 우리말만, 원문은 카드를 눌러서
RESULT_WHY = (("gift", "추가 상품", ("사은품", "gift")), ("removed", "직접 뺌", ("직접 뺌", "removed")),
              ("sold_out", "품절", ("품절", "sold", "재고")), ("already_sent", "이미 전송", ("기전송", "이미 전송", "already", "전송완료")), ("precise", "정밀", ("정밀", "고급", "precise")),
              ("other_biz", "다른 사업자가 함", ("다른 사업자",)),
              ("brand", "상표", ("상표", "brand")), ("banned", "금칙어", ("금칙", "ban")), ("duplicate", "중복", ("중복", "dup")),
              ("no_category", "카테고리 불가", ("카테고리", "category")), ("other", "기타", ()))


def result_why(reason):
    """사유 → 분류 키(gift·removed·sold_out·already_sent·brand·banned·duplicate·no_category·other) · 빈 사유는 ''."""
    text = " ".join(str(reason or "").split()).lower()
    if not text:
        return ""
    for key, _, words in RESULT_WHY:
        if text == key or any(w in text for w in words):
            return key
    return "other"
BUY_FEATURE = ["sets_buy", "sets"]   # 구매 액션만 늦게 배포돼도 sets 전체를 «배포 대기»로 접지 않게 따로 표시
SETS_BUY_MAX = 100
SETS_TTL = 20                      # 세트 잔액 짧은 캐시(초) — 시작·끝·초대 입력 뒤엔 바로 버린다
SET_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{6,64}$")
INVITE_CODE_RE = re.compile(r"^[A-Za-z0-9]{4,16}$")
PAY_CODE_RE = re.compile(r"DP[34679ABCDEFGHJKMNPQRTUVWXY]{6}")       # 서버 generateMemberCode 와 같은 글자
CHARGE_URL_RE = re.compile(r"https://smartstore\.naver\.com/catmad/products/[0-9]{1,20}")
_sets_cache = {}                   # shortcut: 프로세스 메모리 캐시 — 여러 프로세스로 돌리면 DB 캐시로 바꾼다

ERROR_STATUS.update({
    "INSUFFICIENT_POINTS": 402, "NO_SETS": 402, "BUY_ID_REUSED": 409, "PAYMENT_UNKNOWN": 503, "PAYMENT_FAILED": 502,
    "SET_NOT_FOUND": 404, "SET_NOT_PAID": 409, "REFUND_PENDING": 503,
    "INVITE_NOT_FOUND": 404, "INVITE_SELF": 400, "INVITE_ALREADY": 409,
    "ITEMS_MISMATCH": 409, "RUN_NOT_FOUND": 404, "BLOCK_LOST": 409, "RUN_RELEASED": 409, "RUN_DONE": 409,
    "RUN_NOT_DONE": 409, "ROUND_CHANGED": 409, "BUSY": 503, "SERVER": 500,
    "FINISH_REQUIRED": 503, "SET_CLOSED": 409,
})
SECOND_MESSAGES.update({
    "INSUFFICIENT_POINTS": "포인트가 부족해요. 냥아모 화면 위 세트권·포인트 › [포인트 충전]에서 충전해 주세요.",
    "NO_SETS": "세트권이 없어요 · 포인트로 세트권을 사 주세요.",
    "PAYMENT_UNKNOWN": "결제 확인 중이에요. 잠시 뒤 [다시 확인]을 눌러 주세요.",
    "REFUND_PENDING": "환불을 처리하는 중입니다. 잠시 뒤 같은 세트 번호로 다시 시도해 주세요.",
    "INVITE_NOT_FOUND": "없는 초대 코드예요. 글자를 다시 확인해 주세요.",
    "INVITE_SELF": "내 초대 코드는 넣을 수 없어요.",
    "INVITE_ALREADY": "이미 초대 코드를 넣었어요.",
})
FEATURE_WAIT["sets"] = "세트권은 서버 배포 대기 중입니다."
FEATURE_WAIT["sets_buy"] = "세트권 구매는 곧 열려요."
FEATURE_WAIT["queue_take"] = "대기열 블록 받아가기는 서버 배포 대기 중입니다."
FEATURE_WAIT["flow"] = "Flow 도구 주소는 서버 배포 대기 중입니다."
FLOW_FEATURE = ["flow"]
# 서버 관리자 «냥AI 자동화판»(냥AI·냥아모 공용) 주소만 통과 — 그 칸이 정본이라 부를 때마다 받는다
FLOW_TOOL_RE = re.compile(r"^https://flow\.google\.com/[A-Za-z0-9/_.-]{1,200}$")
# 자체 AI 폴백 대표이미지 프롬프트(냥AI 마켓 공개·0P · Flow 도구 Nano Banana 3 프롬프트와 같은 원문) — id 는 서버 flow_status 가 준다
PROMPT_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
THUMB_PROMPT_TTL = 3600             # 본문은 한 시간 재사용 — 서버 prompt_fetch 하루 상한(30)을 상품명 실행 몫으로 남긴다
THUMB_PROMPT_MAX = 8000
_thumb_prompt_cache = {}            # x_user → (만료, {id, title, content, content_hash})


def _set_count(value, cap=10 ** 9):
    n = _int_or_none(value)
    return None if n is None else max(0, min(n, cap))


SALE_KEY_RE = re.compile(r"[A-Za-z0-9]{1,32}")
SALE_PHOTO_RE = re.compile(r"data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}")
SALE_PHOTO_MAX = 150_000            # 응답 192KB 상한 안
FEATURE_WAIT["nickname"] = "닉네임 바꾸기는 서버 배포 대기 중입니다."
FEATURE_WAIT["sale_card"] = "첫 매출 카드는 서버 배포 대기 중입니다."
FEATURE_WAIT["sale_hall"] = "명예의 전당은 곧 열려요."
ERROR_STATUS.update({"NICKNAME_INVALID": 400, "NICKNAME_TAKEN": 409, "SALE_CARD_NONE": 404})
BETA_DATE_RE = re.compile(r"^20\d\d-\d\d-\d\d$")


def _beta_view(res, key, flag):
    """베타 덩어리(daily · sale_proof) — 옛 서버면 None(화면이 그 줄을 안 보인다)."""
    b = res.get(key)
    if not isinstance(b, dict):
        return None
    until = b.get("until") if isinstance(b.get("until"), str) and BETA_DATE_RE.fullmatch(b["until"]) else ""
    return {"on": b.get("on") is True, "sets": _set_count(b.get("sets"), 100) or 0, "until": until, flag: b.get(flag) is True}


def _sale_proof_view(res):
    """첫 매출 인증 — state(none 아직 · ready 카드를 만들면 받음(옛 서버는 카페 글만 남음) · pending 확인 중 · given)는 서버가 줄 때만 싣는다(옛 서버 = 화면이 옛 순서로 안내)."""
    view = _beta_view(res, "sale_proof", "given")
    state = res["sale_proof"].get("state") if view else None
    if state in ("none", "ready", "pending", "given"):
        view["state"] = state
        view["given"] = view["given"] or state == "given"        # 받고 탈퇴했다가 다시 가입한 회원 — 서버 원장엔 없어도 받은 사람이다
    card = res["sale_proof"].get("card") if view else None       # 만들 수 있는 첫 매출 카드 — 옛 서버면 안 싣는다(축하 카드 없음)
    if isinstance(card, dict) and isinstance(card.get("key"), str) and SALE_KEY_RE.fullmatch(card["key"]):
        view["card"] = {"key": card["key"], "made": card.get("made") is True, "seen": card.get("seen") is True}
    return view


def sale_card_view(res):
    """축하 카드 미리보기 — sale-card-draw.js 가 읽는 값만. 모양이 다르면 None(화면이 안 띄운다)."""
    c, key, photo = res.get("card"), res.get("key"), res.get("photo")
    if not isinstance(c, dict) or c.get("kind") != "first" or not isinstance(key, str) or not SALE_KEY_RE.fullmatch(key):
        return None
    words = {k: _text(c.get(k) or "", 40) for k in ("amount", "nick")}
    if not words["nick"]:
        return None
    ok = isinstance(photo, str) and len(photo) <= SALE_PHOTO_MAX and SALE_PHOTO_RE.fullmatch(photo)
    return {"key": key, "photo": photo if ok else None,
            "card": dict(words, kind="first", month="")}


def sets_view(res):
    """sets_status 응답 화이트리스트."""
    only = lambda key, rule: res[key] if isinstance(res.get(key), str) and rule.fullmatch(res[key]) else ""
    inv = res.get("invite") if isinstance(res.get("invite"), dict) else {}
    return {
        "free_sets": _set_count(res.get("free_sets")) or 0,
        "free_items": _set_count(res.get("free_items")) or 0,       # 장으로 안 떨어지는 남은 개수(0~19)
        "set_price": _set_count(res.get("set_price")),
        "set_items": _set_count(res.get("set_items")),
        "points": res.get("points") if isinstance(res.get("points"), (int, float)) else None,
        "pay_code": only("pay_code", PAY_CODE_RE),                  # 빈 값 = 모른다(옛 서버)
        "charge_url": only("charge_url", CHARGE_URL_RE),
        "invite": {
            "code": _text(inv.get("code"), 16) or None,
            "invite_sets": _set_count(inv.get("invite_sets")),
            "invited": _set_count(inv.get("invited")) or 0,
            "rewarded": _set_count(inv.get("rewarded")) or 0,
            "inviter_cap": _set_count(inv.get("inviter_cap")),        # 보상받을 수 있는 친구 수 — None = 모른다(옛 서버)
            "redeemed": bool(inv.get("redeemed")),
            "redeem_rewarded": bool(inv.get("redeem_rewarded")),
        },
        "daily": _beta_view(res, "daily", "today_given"),           # 베타: 매일 무료 1장(계약 §25.1.1)
        "sale_proof": _sale_proof_view(res),                        # 베타: 첫 매출 인증 10장
    }


def _charge_view(res):
    """개수로 차감한 세트에만 오는 값 — 뺀 수 · 돌려준 수 · 남은 개수."""
    return {k: _set_count(res[k]) for k in ("charged_items", "refunded_items", "free_items") if _set_count(res.get(k)) is not None}


def _sets_writer(conn):
    x_user, _ = curation_writer(conn)
    data = request.get_json(silent=True) if request.method == "POST" else {}
    return x_user, (data if isinstance(data, dict) else {})


def _token(conn, x_user):
    row = get_user(conn, x_user)
    return row["app_token"] if row else None


@app.get("/api/sets")
def sets_status():
    conn = db()
    try:
        x_user, _ = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        hit, fresh = _sets_cache.get(x_user), request.args.get("refresh") in ("1", "true")
        if hit and hit[0] > now() and not fresh:
            return jsonify(ok=True, cached=True, **hit[1])
        token = _token(conn, x_user)
        charge = fresh and request.args.get("charge") == "1"      # 충전하고 돌아온 사람 — 서버가 새 결제를 확인하고 답한다(옛 서버는 무시)
        message = second_call(conn, x_user, SETS_FEATURE, "sets_status", {"charge_check": True} if charge else {},
                              read_timeout=GIFT_CAND_READ if charge else None)
        if not message.get("ok"):
            return second_fail(message)
        if _token(conn, x_user) != token:                # 묻는 사이 계정이 바뀌었다 — 앞 계정의 결제코드·잔액을 보이지도 담지도 않는다
            return jsonify(ok=False, code="ACCOUNT_CHANGED", retryable=True, error="연결한 계정이 바뀌었어요. 다시 열어 주세요."), 409
        view = sets_view(message["res"])
        _sets_cache[x_user] = (now() + SETS_TTL, view)
        return jsonify(ok=True, cached=False, **view)
    finally:
        conn.close()


@app.get("/api/sale-card")
def sale_card():
    """첫 매출 카드 미리보기 {key, card, photo} — 저장하는 것은 없다."""
    conn = db()
    try:
        x_user, _ = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        message = second_call(conn, x_user, ["sale_card"], "sale_card_preview", {})
        if not message.get("ok"):
            return second_fail(message)
        view = sale_card_view(message["res"])
        if not view:
            return jsonify(ok=False, code="SALE_CARD_NONE", error="보여 줄 카드가 없습니다."), 404
        return jsonify(ok=True, **view)
    finally:
        conn.close()


HALL_KINDS = ("first", "month")
HALL_MONTH_RE = re.compile(r"20\d\d-(?:0[1-9]|1[0-2])")
HALL_CODE_RE = re.compile(r"[A-Z0-9]{8}")
CARD_WORDS = ("kind", "month", "code", "nick", "amount")          # 공개되는 것 = 상품이미지·닉네임·매출뿐 — 서버가 더 실어도 옮기지 않는다
CARD_VIEW = ("kind", "month", "name", "status", "saved", "rev", "pic", "masks", "nick", "hub_nick", "nick_state", "nick_why", "nick_max", "renamed", "amount", "reward", "has_photo", "gone")
CARD_STEPS = {"make": (), "list": (), "nick": (), "photo": ("kind", "month"), "image": ("kind", "month"), "rename": ("kind", "month"), "down": ("kind", "month"),
              "save": ("kind", "month", "nick", "masks", "pic", "photo"), "publish": ("kind", "month", "agree", "consent", "rev")}


def hall_card(c):
    """공개 카드 한 장 — sale-card-draw.js 가 읽는 값만. 모양이 다르면 None."""
    if not isinstance(c, dict) or c.get("kind") not in HALL_KINDS or not HALL_CODE_RE.fullmatch(str(c.get("code") or "")) or not c.get("nick"):
        return None
    return dict({k: _text(c.get(k) or "", 60) for k in CARD_WORDS}, photo=c.get("photo") is True, mine=c.get("mine") is True)


def my_card(c):
    """내 카드 — 화면이 쓰는 칸만 옮긴다. 판단과 문구는 서버 것 그대로."""
    if not isinstance(c, dict) or c.get("kind") not in HALL_KINDS:
        return None
    ask = c.get("consent") if isinstance(c.get("consent"), dict) else {}
    ask = {k: _text(ask.get(k) or "", 200) for k in ("ver", "text")}            # 동의 글자와 판 번호 — 둘 다 있어야 올릴 수 있다
    return dict({k: c[k] for k in CARD_VIEW if k in c}, shown=hall_card(c.get("shown")), consent=ask if ask["ver"] and ask["text"] else None)


def _person_call(conn, names, action, payload, **more):
    """사람이 앱 화면에서 누른 것만 — AI 토큰으로는 부르지 못한다. → (서버 답 | None, 실패 응답 | None)"""
    x_user = user_key()
    if not x_user:
        return None, (jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400)
    message = second_call(conn, x_user, names, action, payload, **more)
    return (message["res"], None) if message.get("ok") else (None, second_fail(message))


def _no_store(body):
    resp = make_response(body)
    resp.headers["Cache-Control"] = "no-store"          # 내린 카드·바뀐 닉네임이 남지 않게 — 앱은 따로 저장하지 않는다
    return resp


@app.get("/api/hall")
def sale_hall():
    """명예의 전당 한 달 — 열 때마다 서버에서 새로 받는다."""
    kind, month = request.args.get("kind") or "first", request.args.get("month") or ""
    offset = request.args.get("offset") or "0"
    if kind not in HALL_KINDS or (month and not HALL_MONTH_RE.fullmatch(month)) or not re.fullmatch(r"\d{1,4}", offset):
        return jsonify(ok=False, code="BAD_REQUEST", error="다시 열어 주세요."), 400
    conn = db()
    try:
        res, bad = _person_call(conn, ["sale_hall"], "sale_hall", dict({"kind": kind, "offset": int(offset)}, **({"month": month} if month else {})))
        if bad:
            return bad
        at = {k: res[k] if isinstance(res.get(k), str) and HALL_MONTH_RE.fullmatch(res[k]) else "" for k in ("month", "first", "last")}
        cards = [c for c in map(hall_card, res.get("cards") if isinstance(res.get("cards"), list) else []) if c]
        return _no_store(jsonify(ok=True, kind=kind, cards=cards, more=res.get("more") is True, has_mine=res.get("has_mine") is True, **at))
    finally:
        conn.close()


@app.get("/api/hall/photo")
def sale_hall_photo():
    code = request.args.get("code") or ""
    if not HALL_CODE_RE.fullmatch(code):
        return jsonify(ok=False, code="BAD_REQUEST", error="카드를 다시 골라 주세요."), 400
    conn = db()
    try:
        res, bad = _person_call(conn, ["sale_hall"], "sale_hall_photo", {"code": code})
        return bad or _no_store(jsonify(ok=True, photo=_card_photo(res.get("photo"))))
    finally:
        conn.close()


def _card_photo(photo):
    return photo if isinstance(photo, str) and len(photo) <= SALE_PHOTO_MAX and SALE_PHOTO_RE.fullmatch(photo) else None


@app.post("/api/sale-card")
def sale_card_step():
    """내 카드 한 걸음 {step, …} — 판정·지급·문구는 서버가 한다(여기서 세트권을 세지 않는다)."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    step = data.get("step")
    if not isinstance(step, str) or step not in CARD_STEPS:
        return jsonify(ok=False, code="BAD_REQUEST", error="다시 눌러 주세요."), 400
    conn = db()
    try:
        res, bad = _person_call(conn, ["sale_hall"], "sale_card", dict({k: data[k] for k in CARD_STEPS[step] if k in data}, step=step), read_timeout=GIFT_CAND_READ)
        if bad:
            return bad
        _sets_cache.pop(user_key(), None)               # 세트권·카드 상태가 바뀌었을 수 있다
        if res.get("state") in ("error", "no_sale") and not isinstance(res.get("card"), dict):
            return _no_store(jsonify(ok=False, code="CARD", state=res["state"], error=_text(res.get("message") or "", 200) or "다시 눌러 주세요."))
        out = {k: res[k] for k in ("state", "result", "sets", "got", "nick", "pic", "wait", "miss") if k in res}
        out["error"] = _text(res.get("message") or "", 200)
        out["month_on"] = res.get("prep") is not None          # 월 매출 카드를 여는 서버만 — null 이면 월 매출 칸을 숨긴다
        photo = res.get("photo") or (("data:image/jpeg;base64," + res["image"]) if isinstance(res.get("image"), str) and res["image"] else None)
        if step in ("photo", "image"):
            out["photo"] = _card_photo(photo)
        out["card"] = my_card(res.get("card"))
        out["months"] = [c for c in map(my_card, res["months"] if isinstance(res.get("months"), list) else []) if c]
        return _no_store(jsonify(ok=res.get("state") != "error", **out))
    finally:
        conn.close()


@app.route("/api/nickname", methods=["GET", "POST"])
def nickname():
    """냥허브 회원 닉네임 — GET 지금 이름·추천 · POST {nickname} 저장. 규칙은 서버가 본다.
    사람이 앱 화면에서 누른 것만 받는다 — AI 토큰(curation_writer)으로는 이름을 못 바꾼다."""
    data = request.get_json(silent=True) if request.method == "POST" else {}
    data = data if isinstance(data, dict) else {}
    conn = db()
    try:
        x_user = user_key()
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        if request.method == "GET":
            message = second_call(conn, x_user, ["nickname"], "nickname_get", {})
            if not message.get("ok"):
                return second_fail(message)
            res = message["res"]
            state = res.get("state") if res.get("state") in ("ok", "real", "bad", "none") else "ok"
            return jsonify(ok=True, state=state, max=_set_count(res.get("max"), 40),
                           **{k: _text(res.get(k) or "", 200) for k in ("nickname", "message", "suggest")})
        want = data.get("nickname")
        if not isinstance(want, str) or not want.strip():
            return jsonify(ok=False, code="NICKNAME_INVALID", error="닉네임을 적어 주세요."), 400
        message = second_call(conn, x_user, ["nickname"], "nickname_set", {"nickname": want[:60]})
        if not message.get("ok"):
            return second_fail(message)
        got = _text(message["res"].get("nickname") or "", 120)
        user = dict(_json(get_user(conn, x_user)["user_json"]) or {}, nickname=got)      # 다음 whoami 를 기다리지 않고 바로
        conn.execute("UPDATE user_state SET user_json=? WHERE x_user=?", (json.dumps(user, ensure_ascii=False), x_user))
        conn.commit()
        return jsonify(ok=True, nickname=got)
    finally:
        conn.close()


@app.get("/api/flow/tool")
def flow_tool():
    """냥아모용 Flow 도구 주소 {tool_url, ready} — 비면 관리자 칸이 비었거나 서버 배포 전(그땐 자체 AI 로)."""
    conn = db()
    try:
        x_user, _ = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        message = second_call(conn, x_user, FLOW_FEATURE, "flow_status", {})
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        url = str(res.get("tool_url") or "").strip()
        pid = str(res.get("thumb_prompt_id") or "").strip()
        return jsonify(ok=True, tool_url=url if FLOW_TOOL_RE.match(url) else "", ready=res.get("ready") is True,
                       thumb_prompt_id=pid if PROMPT_ID_RE.match(pid) else "")
    finally:
        conn.close()


@app.get("/api/flow/thumb-prompt")
def flow_thumb_prompt():
    """자체 AI 폴백용 대표이미지 프롬프트 본문 — 냥AI 마켓 공개·0P 원문이라 X-User 로 받는다(mini-app call 은 토큰 헤더를 못 싣는다).
    flow_status 의 thumb_prompt_id → prompt_fetch. 사람마다 한 시간 메모리 캐시."""
    conn = db()
    try:
        x_user, _ = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        hit = _thumb_prompt_cache.get(x_user)
        if hit and hit[0] > now():
            return jsonify(ok=True, cached=True, **hit[1])
        message = second_call(conn, x_user, FLOW_FEATURE, "flow_status", {})
        if not message.get("ok"):
            return second_fail(message)
        pid = str(message["res"].get("thumb_prompt_id") or "").strip()
        if not PROMPT_ID_RE.match(pid):
            return jsonify(ok=False, code="NO_PROMPT", error="대표이미지 프롬프트가 아직 없습니다(서버 배포 전) — 지침 §4.3 의 예전 방식으로."), 200
        message = second_call(conn, x_user, FLOW_FEATURE, "prompt_fetch", {"prompt_id": pid}, not_found_is_pending=False)
        if not message.get("ok"):
            return second_fail(message)
        prompt = message["res"].get("prompt") if isinstance(message["res"].get("prompt"), dict) else {}
        content = prompt.get("content") if isinstance(prompt.get("content"), str) else ""
        if not content.strip() or len(content) > THUMB_PROMPT_MAX or str(prompt.get("id") or "") != pid:
            return jsonify(ok=False, code="BAD_PROMPT", error="받은 프롬프트가 비었거나 너무 깁니다."), 502
        view = {"id": pid, "title": _text(prompt.get("title"), 80), "content": content,
                "content_hash": _text(prompt.get("content_hash"), 64)}
        _thumb_prompt_cache[x_user] = (now() + THUMB_PROMPT_TTL, view)
        return jsonify(ok=True, cached=False, **view)
    finally:
        conn.close()


@app.post("/api/sets/buy")
def sets_buy():
    """포인트로 세트권 사기 — 실제 포인트가 빠지므로 화면(X-User)만 받는다(AI 토큰으로는 못 산다)."""
    conn = db()
    try:
        x_user = user_key()
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        count = _int_or_none(data.get("count"))
        if count is None or not (1 <= count <= SETS_BUY_MAX):
            return jsonify(ok=False, code="BAD_INPUT", error="세트권은 1~%d장까지 살 수 있어요." % SETS_BUY_MAX), 400
        # buy_id 는 화면이 [구매]마다 새로 만들고 503 재시도엔 같은 값 — 같은 번호는 한 번만 결제된다
        buy_id = _text(data.get("buy_id"), 64).strip()
        if not SET_ID_RE.match(buy_id):
            return jsonify(ok=False, code="BAD_INPUT", error="구매 번호(buy_id)는 영문·숫자·_.:- 6~64자입니다."), 400
        token = _token(conn, x_user)
        message = second_call(conn, x_user, BUY_FEATURE, "sets_buy", {"count": count, "buy_id": buy_id})
        had = _sets_cache.pop(x_user, (0, {}))[1]
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        view = sets_view(res)
        for key in ("pay_code", "charge_url"):           # 구매 응답에 안 실려 와도 알던 값을 잃지 않는다
            view[key] = view[key] or had.get(key) or ""
        if _token(conn, x_user) == token:
            _sets_cache[x_user] = (now() + SETS_TTL, view)
        else:                                            # 사는 사이 계정이 바뀌었다 — 앞 계정 코드를 새 계정 화면에 주지 않는다
            view["pay_code"] = ""
        return jsonify(ok=True, buy_id=_text(res.get("buy_id"), 64) or buy_id, count=_set_count(res.get("count")) or count,
                       points_used=res.get("points_used") if isinstance(res.get("points_used"), (int, float)) else None,
                       points_after=res.get("points_after") if isinstance(res.get("points_after"), (int, float)) else None,
                       **view)
    finally:
        conn.close()


@app.post("/api/sets/start")
def sets_start():
    conn = db()
    try:
        x_user, data = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        set_id = _text(data.get("set_id"), 64).strip()
        if not SET_ID_RE.match(set_id):
            return jsonify(ok=False, code="BAD_INPUT",
                           error="세트 번호(set_id)는 영문·숫자·_.:- 6~64자입니다."), 400
        body = {"set_id": set_id}
        if data.get("items") is not None:                  # 받은 블록의 상품 수 — 그만큼만 빠진다(옛 서버는 무시하고 1장)
            body["items"] = _int_or_none(data["items"])
            if body["items"] is None or not (1 <= body["items"] <= QUEUE_BLOCK_MAX):
                return jsonify(ok=False, code="BAD_INPUT", error="items 는 1~%d 입니다." % QUEUE_BLOCK_MAX), 400
        message = second_call(conn, x_user, SETS_FEATURE, "set_start", body)
        _sets_cache.pop(x_user, None)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        if res.get("status") in ("done", "refunded"):      # 이미 정산한 번호 — 이대로 가공하면 차감 없이 돈다
            return jsonify(ok=False, code="SET_CLOSED", status=res["status"],
                           error="이미 끝난 세트 번호예요. 새 run_id 로 블록을 다시 받아 주세요."), 409
        if res.get("status") == "paid":                    # 세트 번호 = run_id — 작업 화면을 상품명 단계로 넘긴다
            conn.execute("UPDATE schedule_runs SET paid_at=?, items=CASE WHEN items=0 THEN ? ELSE items END"
                         " WHERE x_user=? AND run_id=? AND paid_at=0 AND ended_at=0", (now(), body.get("items") or 0, x_user, set_id))
            conn.commit()
            live_auto(conn, x_user, "세트권 결제 확인")
        return jsonify(ok=True, set_id=_text(res.get("set_id"), 64) or set_id,
                       status=_text(res.get("status"), 16), paid_with=_text(res.get("paid_with"), 16),
                       points_used=res.get("points_used") if isinstance(res.get("points_used"), (int, float)) else 0,
                       free_sets=_set_count(res.get("free_sets")) or 0,
                       points_after=res.get("points_after") if isinstance(res.get("points_after"), (int, float)) else None,
                       **_charge_view(res))
    finally:
        conn.close()


@app.post("/api/sets/finish")
def sets_finish():
    conn = db()
    try:
        x_user, data = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        set_id = _text(data.get("set_id"), 64).strip()
        done = _int_or_none(data.get("done_items"))
        if not SET_ID_RE.match(set_id) or done is None or not (0 <= done <= 1000):
            return jsonify(ok=False, code="BAD_INPUT",
                           error="set_id 와 done_items(0~1000)를 보내 주세요."), 400
        message = second_call(conn, x_user, SETS_FEATURE, "set_finish",
                              {"set_id": set_id, "done_items": done}, not_found_is_pending=False)
        _sets_cache.pop(x_user, None)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        real = _set_count(res.get("done_items"))           # 블록이 있는 세트는 서버가 정산에 쓴 수가 온다 — 보낸 값보다 이 값을 믿는다
        if real is not None:
            conn.execute("UPDATE schedule_runs SET done_items=? WHERE x_user=? AND run_id=?", (real, x_user, set_id))
            conn.commit()
        conn.execute("UPDATE schedule_runs SET settled_at=? WHERE x_user=? AND run_id=? AND settled_at=0", (now(), x_user, set_id))
        run_close(conn, x_user, set_id, done)              # 정산까지 됐으면 끝난 세트다 — 끝 보고를 잊어도 화면이 멈춰 있지 않게
        return jsonify(ok=True, set_id=set_id, status=_text(res.get("status"), 16), done_items=done if real is None else real,
                       paid_with=_text(res.get("paid_with"), 16),
                       points_used=res.get("points_used") if isinstance(res.get("points_used"), (int, float)) else 0,
                       free_sets=_set_count(res.get("free_sets")) or 0,
                       refunded=bool(res.get("refunded")), invite_rewarded=bool(res.get("invite_rewarded")),
                       **_charge_view(res))
    finally:
        conn.close()


@app.post("/api/invite/redeem")
def invite_redeem():
    conn = db()
    try:
        x_user, data = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        code = _text(data.get("code"), 16).strip().upper()
        if not INVITE_CODE_RE.match(code):
            return jsonify(ok=False, code="BAD_INPUT", error="초대 코드는 영문·숫자 6자예요."), 400
        message = second_call(conn, x_user, SETS_FEATURE, "invite_redeem", {"code": code},
                              not_found_is_pending=False)
        _sets_cache.pop(x_user, None)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        return jsonify(ok=True, redeemed=bool(res.get("redeemed")), invite_sets=_set_count(res.get("invite_sets")))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 대기열 블록 — 실행(run_id) 하나 = 블록 하나 = 공급사 하나. run_id 는 set_id·schedule/run 과 같은 값을 쓴다.
#   GET  api/sourcing/queue/peek                     맡지 않고 다음 블록만
#   POST api/sourcing/queue/next    {run_id}         맡기 · 같은 run_id 로 다시 부르면 같은 블록 + 점유 연장
#   POST api/sourcing/queue/finish  {run_id, results:[{no, state, reason?}]}
#   POST api/sourcing/queue/sent    {run_id, nos}    전송 확인(보통은 전송 결과 보고에서 저절로)
#   POST api/sourcing/queue/release {run_id}         시작 못 한 블록 반납
# --------------------------------------------------------------------------
def _queue_block(raw):
    if not isinstance(raw, dict):
        return None
    nos = [n for n in (_item_no(v) for v in (raw.get("nos") if isinstance(raw.get("nos"), list) else [])[:QUEUE_BLOCK_MAX]) if n]
    # 서버가 칸에서 뺀 상품(이미 전송·직접 뺌) — 칸 경계는 그대로라 «작업 17/20 · 건너뜀 3» 의 근거
    skipped = [{"no": n, "reason": why} for s in (raw.get("skipped") if isinstance(raw.get("skipped"), list) else [])[:QUEUE_BLOCK_MAX]
               if isinstance(s, dict) for n, why in [(_item_no(s.get("no")), result_why(s.get("reason")))] if n.isdigit() and n not in nos]
    return {"block_id": _text(raw.get("block_id"), 64), "queue_id": _int_or_none(raw.get("queue_id")),
            "supplier_id": _text(raw.get("supplier_id"), 64), "supplier_name": _label(raw.get("supplier_name"), 60),
            "round": _int_or_none(raw.get("round")), "start": _int_or_none(raw.get("start")), "nos": nos, "count": len(nos),
            "skipped": skipped, **({"biz": raw["biz"]} if raw.get("biz") in ("new", "redo") else {}), **({"retry": True} if raw.get("retry") is True else {})}      # 못 만든 상품만 다시 받은 블록


SET_SKIPS = {"gift": "gift 사은품으로 쓰는 상품", "brand": "brand 이름에 상표가 든 상품"}      # 세트를 시작할 때 앱이 빼는 것 — 작업하지 않고 세트권도 쓰지 않는다


def run_skips(run):
    """schedule_runs.skips → {상품번호: 사유 키} — 칸에서 작업하지 않는 상품(없거나 깨졌으면 빈 dict)."""
    data = _json(run["skips"]) if run is not None else None
    return data if isinstance(data, dict) else {}


def queue_take_view(res):
    """supplier_queue_next(peek 포함) 응답 화이트리스트 — 줄 것이 없으면 reason·message(받는 중이면 retry_after·supplier·progress · 본인 도매꾹 키가 없으면 code·notice)."""
    out = {"block": _queue_block(res.get("block")), "remaining": _set_count(res.get("remaining")) or 0,
           "above": _set_count(res.get("above")) or 0}
    if res.get("status"):
        out["status"] = _text(res["status"], 12)
    if res.get("lease_until"):
        out["lease_until"] = _text(res["lease_until"], 20)
    if out["block"] is None:
        out.update(reason=_text(res.get("reason"), 24), message=_label(res.get("message"), 120))
        if _set_count(res.get("retry_after")) is not None:
            out["retry_after"] = _set_count(res["retry_after"], 86400)
        sup = res.get("supplier")
        if isinstance(sup, dict):
            out["supplier"] = {"queue_id": _int_or_none(sup.get("queue_id")), "supplier_id": _text(sup.get("supplier_id"), 64),
                               "supplier_name": _label(sup.get("supplier_name"), 60)}
        if isinstance(res.get("progress"), dict):
            out["progress"] = {k: _set_count(res["progress"].get(k)) for k in ("pages_done", "pages", "items")}
        notice = key_notice_view(res) if res.get("code") == KEY_NEEDED else None
        if notice:
            out.update(code=KEY_NEEDED, notice=notice)
    return out


def _queue_run(conn, build, action, view, features=QUEUE_FEATURE, **call):
    """블록 액션 공통 — 사람·run_id 확인 → 상류 → view(x_user, run_id, res). build(data) = 더 보낼 값 | 오류문."""
    x_user, data = _sets_writer(conn)
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    run_id = _text(data.get("run_id"), 64).strip()
    if not SET_ID_RE.match(run_id):
        return jsonify(ok=False, code="BAD_INPUT", error="run_id 는 영문·숫자·_.:- 6~64자입니다."), 400
    body = build(data)
    if isinstance(body, str):
        return jsonify(ok=False, code="BAD_INPUT", error=body), 400
    wait = precise_blocks(conn, x_user, run_id) if action == "supplier_queue_next" else ""
    if wait:
        return jsonify(ok=False, code="PRECISE_BUSY", error=wait), 409
    biz = send_biz(conn, x_user)[0]                          # 서버가 «이미 보냄»을 사업자별로 가르는 값(옛 서버는 무시한다)
    message = second_call(conn, x_user, features, action, dict(body, run_id=run_id, **({"biz_id": biz} if biz else {})), not_found_is_pending=False, **call)
    if not message.get("ok"):
        return second_fail(message)
    return jsonify(ok=True, run_id=run_id, **view(x_user, run_id, message["res"]))


@app.get("/api/sourcing/queue/peek")
def sourcing_queue_peek():
    conn = db()
    try:
        x_user, _ = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        message = second_call(conn, x_user, QUEUE_FEATURE, "supplier_queue_next", {"peek": True, **({"biz_id": biz} if (biz := send_biz(conn, x_user)[0]) else {})})
        if not message.get("ok"):
            return second_fail(message)
        return jsonify(ok=True, **queue_take_view(message["res"]))
    finally:
        conn.close()


@app.post("/api/sourcing/queue/next")
def sourcing_queue_next():
    conn = db()

    def view(x_user, run_id, res):
        out = queue_take_view(res)
        # 작업 화면의 공급사·전체 개수·기다리는 까닭도 여기서 채운다(피클이 따로 보내지 않게) · 부르는 것 자체가 «아직 도는 중»
        block, page, note = out["block"], out.get("progress") or {}, ""
        if not block:
            note = "상품 목록 받는 중" if out["reason"] == "fetching" else out["message"]
            if page.get("pages"):
                note += " %d/%d쪽" % (page["pages_done"] or 0, page["pages"])
        name = (block or out.get("supplier") or {}).get("supplier_name") or ""
        if block and RUN_ID_RE.match(run_id):
            run_begin(conn, x_user, run_id)                # 시작 보고 없이 블록부터 받아도 작업 화면이 뜨게
        conn.execute("UPDATE schedule_runs SET beat_at=?, note=?, key_notice=?, supplier=COALESCE(NULLIF(?,''), supplier), items=COALESCE(?, items)"
                     " WHERE x_user=? AND run_id=? AND ended_at=0",
                     (now(), note, json.dumps(out["notice"], ensure_ascii=False) if out.get("notice") else "", name,
                      block["count"] if block else None, x_user, run_id))
        skips = {s["no"]: s["reason"] or "other" for s in block["skipped"]} if block else {}
        if block and conn.execute("UPDATE schedule_runs SET nos=?, news_at=?, skips=? WHERE x_user=? AND run_id=? AND ended_at=0 AND nos=''",
                                  (json.dumps(block["nos"]), now(), json.dumps(skips) if skips else "", x_user, run_id)).rowcount:
            live_auto(conn, x_user, "상품 %d개 받음" % block["count"])
        conn.commit()
        run = conn.execute("SELECT stop_at FROM schedule_runs WHERE x_user=? AND run_id=?", (x_user, run_id)).fetchone()
        return dict(out, stop=bool(run and run["stop_at"]))

    try:
        return _queue_run(conn, lambda data: {}, "supplier_queue_next", view,
                          deadline=time.time() + QUEUE_NEXT_READ, read_timeout=QUEUE_NEXT_READ)
    finally:
        conn.close()


@app.post("/api/sourcing/queue/finish")
def sourcing_queue_finish():
    conn = db()
    done_nos, sent_rows = [], {}

    def build(data):
        rows = data.get("results")
        if not isinstance(rows, list) or len(rows) > QUEUE_BLOCK_MAX:
            return "results 는 받은 상품 전부를 담은 배열입니다."
        x_user, run_id = curation_writer(conn)[0], _text(data.get("run_id"), 64).strip()
        run = conn.execute("SELECT nos, skips FROM schedule_runs WHERE x_user=? AND run_id=?", (x_user, run_id)).fetchone()
        skips = run_skips(run)
        told = {_item_no(r.get("no")) for r in rows if isinstance(r, dict)}
        # 추가 상품이거나 상표 때문에 건너뛴 상품은 피클이 빼먹어도 제외로 채운다 — 세트 정산이 작업한 수만 차감한다(서버 set_finish)
        rows = rows + [{"no": no, "state": "excluded", "reason": SET_SKIPS[skips[no]]}
                       for no in (_json(run["nos"]) if run else None) or [] if skips.get(no) in SET_SKIPS and no not in told]
        if not rows:
            return "results 는 받은 상품 전부를 담은 배열입니다."
        out = []
        for r in rows:
            no, state = (_item_no(r.get("no")), r.get("state")) if isinstance(r, dict) else ("", "")
            if not no or state not in QUEUE_RESULT_STATES:
                return "results 는 [{no, state: done · sent · excluded · failed, reason?}] 입니다."
            out.append({"no": no, "state": state, "reason": _text(r.get("reason"), 200)})
            sent_rows[no] = [state, result_why(out[-1]["reason"]), " ".join(out[-1]["reason"].split())[:60]]
            if state == "done":
                done_nos.append(no)
        # 상품별 결과는 상류 답과 상관없이 먼저 남긴다(409 BLOCK_LOST 로 답해도 서버엔 기록된다) — 작업 화면이
        # «완료 16 · 제외 4(금칙어 3)»처럼 실제 상태로 보이게
        conn.execute("UPDATE schedule_runs SET results=? WHERE x_user=? AND run_id=?",
                     (json.dumps(sent_rows, ensure_ascii=False), x_user, run_id))
        conn.commit()
        return {"results": out, **({"reports_part": True} if queue_part_on(conn) else {})}

    def view(x_user, run_id, res):
        if not res.get("already"):
            # 이미 «전송완료»로 적힌 상품이 먼저 왔을 수도 있다 — 전송 보고가 오면 그때 맞춘다
            conn.executemany("INSERT OR IGNORE INTO queue_done(x_user, run_id, item_no, ts) VALUES(?,?,?,?)",
                             [(x_user, run_id, no, now()) for no in done_nos])
            conn.executemany("INSERT OR IGNORE INTO queue_state(x_user, run_id, item_no, ts) VALUES(?,?,?,?)",
                             [(x_user, run_id, no, now()) for no in done_nos])
        done = _set_count(res.get("done_items")) or 0
        conn.execute("UPDATE schedule_runs SET done_items=? WHERE x_user=? AND run_id=?", (done, x_user, run_id))
        # 세트 도중에 자동 전송을 켰으면 그 전에 기록한 상품은 대기에 안 올라가 있다 — 이번 세트 것만 지금 올린다
        auto_send_queue(conn, x_user, conn.execute(
            "SELECT c.* FROM curation_logs c JOIN schedule_runs r ON r.x_user=c.x_user AND r.run_id=?"
            " WHERE c.x_user=? AND c.updated_at>=r.started_at AND c.item_no IN (%s)" % (",".join("?" * len(done_nos)) or "''"),
            [run_id, x_user] + done_nos).fetchall())
        conn.commit()
        return {"status": _text(res.get("status"), 12), "already": bool(res.get("already")),
                **{k: _set_count(res.get(k)) or 0 for k in ("done_items", "sent", "excluded", "failed")}}

    try:
        return _queue_run(conn, build, "supplier_queue_finish", view)
    finally:
        conn.close()


@app.post("/api/sourcing/queue/release")
def sourcing_queue_release():
    conn = db()
    try:
        def view(x_user, run_id, res):
            run_close(conn, x_user, run_id, 0)             # 반납한 번호는 다시 쓰지 않는다
            return {"released": bool(res.get("released"))}
        return _queue_run(conn, lambda data: {}, "supplier_queue_release", view)
    finally:
        conn.close()


@app.post("/api/sourcing/queue/gift-skip")
def sourcing_queue_gift_skip():
    """{run_id, biz_id} — 받은 블록 중 이미 추가 상품으로 쓰는 상품(서버 추가 상품 규칙 active 의 gift_item_no)은 «건너뜀·추가 상품»으로, 이름에 남의 상표가 든 상품(짝을 정할 때 적어 둔 상품명으로 본다)은 «건너뜀·상표»로.
    본품으로 또 등록하지 않는다 · 칸 경계·결제는 그대로 · 완료 보고 때 excluded 로 저절로 채운다. 여러 번 불러도 같다."""
    conn = db()
    try:
        x_user, data = _sets_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        run_id, biz_id = _text(data.get("run_id"), 64).strip(), _biz_id_from(data)
        if not SET_ID_RE.match(run_id) or not biz_id:
            return jsonify(ok=False, code="BAD_INPUT", error="run_id 와 biz_id 가 필요합니다."), 400
        run = conn.execute("SELECT nos, skips FROM schedule_runs WHERE x_user=? AND run_id=?", (x_user, run_id)).fetchone()
        nos = (_json(run["nos"]) if run else None) or []
        if not nos:
            return jsonify(ok=False, code="NO_BLOCK", error="이 세트의 블록을 먼저 받아 주세요."), 409
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_list", {"biz_id": biz_id})
        if not message.get("ok"):
            return second_fail(message)
        rules = message["res"].get("rules")
        gifts = {_item_no(r.get("gift_item_no")) for r in rules if isinstance(r, dict) and r.get("active")} if isinstance(rules, list) else set()
        skips = run_skips(run)
        names = {no: str(m.get("title") or "") for no, m in _pair_marks(conn, x_user, "basic", set(nos)).items()}
        skips.update({no: "gift" if no in gifts else "brand" for no in nos if no not in skips and (no in gifts or brand_in(names.get(no, "")))})
        conn.execute("UPDATE schedule_runs SET skips=? WHERE x_user=? AND run_id=?", (json.dumps(skips) if skips else "", x_user, run_id))
        conn.commit()
        return jsonify(ok=True, run_id=run_id, skipped=[no for no in nos if skips.get(no) in SET_SKIPS])
    finally:
        conn.close()


@app.post("/api/sourcing/queue/sent")
def sourcing_queue_sent():
    conn = db()

    def build(data):
        nos = [n for n in (_item_no(v) for v in data.get("nos") or []) if n] if isinstance(data.get("nos"), list) else []
        return {"nos": nos} if 1 <= len(nos) <= QUEUE_BLOCK_MAX else "nos 는 상품번호 배열입니다."

    try:
        return _queue_run(conn, build, "supplier_queue_sent", features=QUEUE_SENT_FEATURE,
                          view=lambda u, r, res: {k: _set_count(res.get(k)) or 0 for k in ("updated", "sent", "done")})
    finally:
        conn.close()


def _sent_biz(conn, x_user, nos):
    """그 상품들을 보낸 사업자 — 전송 기록에 하나로 남아 있을 때만 싣는다."""
    rows = conn.execute("SELECT DISTINCT biz_id FROM curation_logs WHERE x_user=? AND sent=1 AND item_no IN (%s)" % ",".join("?" for _ in nos), [x_user, *nos]).fetchall()
    return {"biz_id": rows[0]["biz_id"]} if len(rows) == 1 else {}


def queue_part_on(conn, name=QUEUE_PART_FEATURE[0]):
    """서버가 일부 성공(또는 상태)을 받는다고 «지금» 알렸을 때만 — 모르거나 꺼졌으면 묻지 않고 예전처럼."""
    feats = health_state(conn).get("features")
    return isinstance(feats, dict) and feats.get(name) is True


def _state_of(row, gift_auto):
    """가공 기록 한 줄 → 서버에 알릴 (상태, 시도한 마켓마다의 결과). 까닭은 코드만."""
    done, notes = _market_dict(_json(row["sent_markets"])), _market_notes(_json(row["market_notes"]))
    markets = {m: {"ok": True} if ok else {"ok": False, "code": send_code(notes.get(m, ""))} for m, ok in done.items()}
    now_is = row["send_state"]
    if now_is == "sending":
        return {"state": "sending"}, markets
    if now_is == "sent":
        return {"state": "sent"}, {m: v for m, v in markets.items() if v["ok"]}      # 옛 실패가 섞이면 서버가 일부로 적는다
    if now_is == "partial" or any(done.values()):              # 다시 보내려고 줄을 세워도 이미 간 마켓은 간 것이다
        return {"state": "part"}, markets
    if now_is == "failed":
        return {"state": "failed", **({} if markets else {"code": send_code(row["send_note"])})}, markets
    code = "missing" if send_missing(row) else "gift_check" if gift_needs_check(row) and not gift_auto else "review"
    return {"state": "held", "code": code}, {}


def send_state_sync(conn, x_user, deadline=None):
    """상품마다 지금 상태가 서버에 알린 것과 다르면 알린다 — 세트가 끝날 때 · 전송을 시작하고 끝낼 때 · 앱을 열 때. → 아직 못 알린 수

    전부·일부 성공 보고(nos·part_nos)와 섞지 않는다. 여기서 실패해도 그쪽과 전송 기록은 그대로다."""
    if not conn.execute("SELECT 1 FROM queue_state WHERE x_user=?", (x_user,)).fetchone() or not queue_part_on(conn, QUEUE_STATE_FEATURE[0]):
        return 0
    conn.execute("DELETE FROM queue_state WHERE x_user=? AND ts<?", (x_user, now() - QUEUE_DONE_KEEP))
    conn.commit()
    gift_auto, runs = _settings_values(_settings_row(conn, x_user))["gift_auto_send"], {}
    for r in conn.execute("SELECT q.run_id, q.said, c.* FROM queue_state q JOIN curation_logs c ON c.id=(SELECT MAX(id) FROM curation_logs"
                          " WHERE x_user=q.x_user AND item_no=q.item_no AND created_at>=q.ts-86400) WHERE q.x_user=? ORDER BY q.ts", (x_user,)).fetchall():
        state, markets = _state_of(r, gift_auto)
        text = json.dumps([state, markets], ensure_ascii=False, sort_keys=True)
        if text != r["said"]:
            runs.setdefault((r["run_id"], r["biz_id"]), []).append((r["item_no"], state, markets, text))
    left, deadline = sum(map(len, runs.values())), deadline or time.time() + REQ_BUDGET
    for (run_id, biz), rows in runs.items():
        for i in range(0, len(rows), QUEUE_BLOCK_MAX):
            part = rows[i:i + QUEUE_BLOCK_MAX]
            if time.time() > deadline - 2:
                return left
            tried = {no: markets for no, _, markets, _ in part if markets}
            message = second_call(conn, x_user, QUEUE_STATE_FEATURE, "supplier_queue_sent", {"run_id": run_id, "states": {no: state for no, state, _, _ in part},
                                  **({"markets": tried} if tried else {}), **({"biz_id": biz} if biz else {})}, deadline=deadline, not_found_is_pending=False)
            if not message.get("ok") and message.get("code") not in QUEUE_SENT_GIVE_UP:
                return left
            conn.executemany("UPDATE queue_state SET said=? WHERE x_user=? AND run_id=? AND item_no=?", [(text, x_user, run_id, no) for no, _, _, text in part])
            conn.commit()
            left -= len(part)
    return left


@app.post("/api/curation/send-state")
def curation_send_state():
    """앱을 열 때 한 번 — 못 알린 전송 상태가 있으면 지금 알린다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        if not rate_ok(conn, x_user, "send_state", 6, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        return jsonify(ok=True, left=send_state_sync(conn, x_user))
    finally:
        conn.close()


def queue_part_sync(conn, x_user, item_nos, deadline):
    """일부 마켓만 성공한 상품을 서버에 알린다 — 완료 표시·차감·재시도는 그대로다. 전부 성공 보고와 섞지 않아 여기서 실패해도 그쪽은 안 바뀐다."""
    if item_nos:
        conn.execute("UPDATE queue_done SET part=1 WHERE x_user=? AND part=0 AND item_no IN (%s)" % ",".join("?" for _ in item_nos), [x_user, *item_nos])
        conn.commit()
    runs = {}
    for r in conn.execute("SELECT run_id, item_no FROM queue_done WHERE x_user=? AND part=1 AND sent=0 ORDER BY ts", (x_user,)).fetchall():
        runs.setdefault(r["run_id"], []).append(r["item_no"])
    if not runs or not queue_part_on(conn):
        return
    for run_id, nos in runs.items():
        if time.time() > deadline - 2:
            break
        message = second_call(conn, x_user, QUEUE_PART_FEATURE, "supplier_queue_sent", {"run_id": run_id, "nos": [], "part_nos": nos, **_sent_biz(conn, x_user, nos)},
                              deadline=deadline, not_found_is_pending=False)
        if not message.get("ok") and message.get("code") not in QUEUE_SENT_GIVE_UP:
            break
        conn.execute("UPDATE queue_done SET part=2 WHERE x_user=? AND run_id=? AND part=1 AND item_no IN (%s)" % ",".join("?" for _ in nos), [x_user, run_id, *nos])
        conn.commit()


def queue_sent_sync(conn, x_user, item_nos, part_nos=()):
    """전송이 확인된 상품을 서버 대기열 장부에 sent 로 — 전송 기록은 이미 저장됐으므로 실패해도 남겨 두고 다음 보고 때 다시 한다.

    → {"sent": 올린 수, "pending": 아직 못 올린 수}
    """
    conn.execute("DELETE FROM queue_done WHERE x_user=? AND ts<?", (x_user, now() - QUEUE_DONE_KEEP))     # 서버도 잊은 실행
    marks = ",".join("?" for _ in item_nos)
    if item_nos:
        conn.execute("UPDATE queue_done SET sent=1 WHERE x_user=? AND item_no IN (%s)" % marks, [x_user, *item_nos])
        conn.commit()
    runs = {}
    for r in conn.execute("SELECT run_id, item_no FROM queue_done WHERE x_user=? AND sent=1 ORDER BY ts", (x_user,)).fetchall():
        runs.setdefault(r["run_id"], []).append(r["item_no"])
    sent, deadline = 0, time.time() + REQ_BUDGET
    for run_id, nos in runs.items():
        if time.time() > deadline - 2:
            break
        message = second_call(conn, x_user, QUEUE_SENT_FEATURE, "supplier_queue_sent", {"run_id": run_id, "nos": nos, **_sent_biz(conn, x_user, nos)},
                              deadline=deadline, not_found_is_pending=False)
        if message.get("ok"):
            sent += len(nos)
        elif message.get("code") not in QUEUE_SENT_GIVE_UP:
            break
        conn.execute("DELETE FROM queue_done WHERE x_user=? AND run_id=? AND sent=1", (x_user, run_id))
        conn.commit()
    queue_part_sync(conn, x_user, part_nos, deadline)
    send_state_sync(conn, x_user, deadline)
    left = conn.execute("SELECT COUNT(*) AS n FROM queue_done WHERE x_user=? AND sent=1", (x_user,)).fetchone()["n"]
    return {"sent": sent, "pending": left}
