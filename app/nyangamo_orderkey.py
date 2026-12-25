# ==========================================================================
# 도매꾹 발주 키 자동세팅 — 앱에서 한 번 묻고, 피클(scripts/domeggook_order_key.py)이 끝까지 한다. 계약 §29.5
#   GET  api/order-key                              지금 단계와 회원이 동의한 것
#   POST api/order-key/agree {what, on, phone?}     화면에서 회원만 — apply(발급·신청) · auto(저장하면 새 주문부터 자동 결제) · password(서버에 비밀번호 저장)
#   POST api/order-key/report {state, reason?}      피클이 단계 이름만 알린다
# ⛔ 키·비밀번호 값을 받는 칸을 만들지 말 것. ⛔ 세 동의를 하나로 묶거나 처음부터 켜 두지 말 것.
# 기록은 도매매 아이디마다 — 계정이 바뀌면 앞 계정의 동의는 쓰지 않는다.
# ==========================================================================
ORDER_KEY_SHOW = os.environ.get("NYANGAMO_ORDER_KEY") == "1"       # 회원에게는 아직 숨긴다
ORDER_KEY_LIVE = False                                              # 실제 도매꾹에서 발급·신청을 보내도 되나 — 첫 시험 승인 전에는 끈다
ORDER_KEY_AGREES = ("apply", "auto", "password")
ORDER_KEY_STATES = ("none", "key", "full", "wait", "approved", "deny", "login", "other", "contact", "unknown",      # 도매꾹에서 읽은 것
                    "saved", "need_password", "confirm", "invalid", "temporary", "by_hand")                          # 사업자에 저장한 결과
ORDER_KEY_APPLIED = ("wait", "approved", "deny", "saved")          # 신청이 끝났다 — 신청 동의와 연락처를 지운다
ORDER_KEY_AGREE_TTL = 86400
ORDER_PHONE_RE = re.compile(r"^0\d{8,10}$")


def _order_key_row(conn, x_user):
    account = _biz_account(conn, x_user).get("id") or ""
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("okey:" + x_user,)).fetchone()
    data = (_json(row["v"]) if row else None) or {}
    return data if account and data.get("acct") == account.lower() else {"acct": account.lower(), "state": ""}


def _order_key_save(conn, x_user, data):
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("okey:" + x_user, json.dumps(data, ensure_ascii=False), now()))
    conn.commit()


def order_key_view(conn, x_user):
    data = _order_key_row(conn, x_user)
    fresh = data.get("apply") and now() - data["apply"] < ORDER_KEY_AGREE_TTL
    biz = current_biz(conn, x_user, _biz_rows(conn, x_user)[0] or [])
    return {"live": ORDER_KEY_LIVE, "account": bool(data["acct"]), "state": data["state"], "reason": data.get("reason", ""), "at": data.get("at", 0),
            "agree": {"apply": bool(fresh), "auto": bool(data.get("auto")), "password": bool(data.get("password"))},
            "phone": data.get("phone", "") if fresh else "", "biz": {"id": biz["id"], "name": biz["name"]},
            "save": feature_state(conn, ("biz_order_key",)) is True}


def order_key_ready(conn, x_user):
    """여기서 발주 키 저장까지 마친 도매매 아이디들(소문자). 주문허브에서 직접 넣은 키는 모른다."""
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("okey_done:" + x_user,)).fetchone()
    return set((_json(row["v"]) if row else None) or [])


def _order_key_open(work, screen=False):
    if not ORDER_KEY_SHOW:
        return jsonify(ok=False, code="LOCKED", error="아직 열리지 않은 기능이에요."), 404
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user or screen and via_token:
            return jsonify(ok=False, code="FORBIDDEN", error="화면에서 직접 눌러 주세요."), 403
        data = request.get_json(silent=True)
        fail = work(conn, x_user, data if isinstance(data, dict) else {})
        return fail or jsonify(ok=True, **order_key_view(conn, x_user))
    finally:
        conn.close()


@app.get("/api/order-key")
def order_key():
    return _order_key_open(lambda conn, x_user, data: None)


@app.post("/api/order-key/agree")
def order_key_agree():
    def work(conn, x_user, data):
        what, on = data.get("what"), data.get("on")
        if what not in ORDER_KEY_AGREES or not isinstance(on, bool):
            return jsonify(ok=False, code="BAD_REQUEST", error="모르는 동의입니다."), 400
        row = _order_key_row(conn, x_user)
        if not row["acct"]:
            return jsonify(ok=False, code="BIZ_NO_ACCOUNT", error="도매매 계정을 먼저 확인해야 해요. 첫 점검이 끝난 뒤에 다시 눌러 주세요."), 409
        if what == "apply" and on:
            phone = re.sub(r"[\s-]", "", _text(data.get("phone"), 20))
            if not ORDER_PHONE_RE.match(phone):
                return jsonify(ok=False, code="BAD_PHONE", error="연락처를 숫자로 적어 주세요."), 400
            row["phone"] = phone
            row["at"] = now()
        for key in (what, *(("phone",) if what == "apply" and not on else ())):
            row.pop(key, None)
        if on:
            row[what] = now()
        _order_key_save(conn, x_user, row)
    return _order_key_open(work, screen=True)


@app.post("/api/order-key/report")
def order_key_report():
    def work(conn, x_user, data):
        if data.get("state") not in ORDER_KEY_STATES:
            return jsonify(ok=False, code="BAD_REQUEST", error="모르는 단계입니다."), 400
        row = _order_key_row(conn, x_user)
        if not row["acct"]:
            return jsonify(ok=False, code="BIZ_NO_ACCOUNT", error="도매매 계정을 아직 모릅니다."), 409
        row.update(state=data["state"], reason=_text(data.get("reason"), 300).strip(), at=now())
        if data["state"] in ORDER_KEY_APPLIED:
            row.pop("apply", None)
            row.pop("phone", None)
        if data["state"] == "saved":                               # 다음 저장은 다시 묻는다
            row.pop("auto", None)
            row.pop("password", None)
        done = order_key_ready(conn, x_user) - {row["acct"]} | ({row["acct"]} if data["state"] == "saved" else set())      # 다른 사업자를 보는 동안에도 «준비됨»으로 보이게
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("okey_done:" + x_user, json.dumps(sorted(done)), now()))
        _order_key_save(conn, x_user, row)
    return _order_key_open(work)
