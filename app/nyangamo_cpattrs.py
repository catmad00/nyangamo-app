# ---------- 쿠팡 속성(검색옵션) — 냥허브 창구 coupang_attrs_* 를 거친다(계약 = docs/nyangamo-api-contract.md §31) ----------
# 켜고 끄는 단추는 없다(12-28) — 냥허브가 이 회원에게 된다고 하고 본인 쿠팡 키가 있으면 바로 쓴다. 안 열린 회원은 state=blocked, 스크립트는 윙 화면으로 간다.
CP_ATTRS_FEATURE = ("coupang_attrs",)
FEATURE_WAIT["coupang_attrs"] = "쿠팡 속성 넣기는 서버 배포 대기 중입니다."
CP_ATTRS_BUSY = ("RATE_LIMITED", "TOO_MANY_REQUESTS", "SERVER_ERROR")
CP_ATTRS_UNSENT = ("NOT_CONNECTED", "BAD_INPUT")      # 쿠팡에 보내기 전에 돌려보낸 것이 분명한 답
CP_ATTRS_KEYS = ("state", "code", "message", "retry_after", "filled", "blank", "kept", "product", "also_changed", "fix")
CP_FORM_KEYS = ("state", "code", "message", "retry_after", "fix", "category", "category_from", "form")


def _cp_attrs_there(conn):
    return (health_state(conn, stale_ok=True).get("features") or {}).get(CP_ATTRS_FEATURE[0]) is True


def _cp_can(conn, x_user, feature, deadline=None):
    """이 회원에게 열렸나 → (True·False, 잠깐 탈이 난 것인가)."""
    who = second_call(conn, x_user, CP_ATTRS_FEATURE, "auth_whoami", deadline=deadline)
    if not who["ok"]:
        return False, bool(who.get("retryable") or who.get("code") in CP_ATTRS_BUSY)
    features = who["res"].get("features")
    return isinstance(features, dict) and features.get(feature) is True, False


@app.post("/api/precise/cp-form")
def precise_cp_form():
    """피클만 — {item_no} → 그 상품이 갈 쿠팡 카테고리의 칸 {state, category, form:[{name, need, input, values, left, units, group, buy}]}. 읽기만. 카테고리는 공급사 상품명으로 고른 추천이다."""
    def go(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        blocked = jsonify(ok=True, state="blocked", code="off", message="")
        biz = send_biz(conn, x_user)[0]
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
        if not biz or not doc:
            return _precise_bad("만들고 있는 상품이 아닙니다.", "NOT_FOUND", 404)
        until = time.time() + REQ_BUDGET
        if not _cp_attrs_there(conn) or not _cp_can(conn, x_user, "coupang_attrs_form", until)[0]:
            return blocked
        got = second_call(conn, x_user, CP_ATTRS_FEATURE, "coupang_attrs_form", {"biz_id": biz, "name": doc["title"][:200]}, deadline=until, read_timeout=REQ_BUDGET)
        return jsonify(ok=True, **{k: got["res"][k] for k in CP_FORM_KEYS if k in got["res"]}) if got["ok"] else blocked
    return _precise_open(go, lock=False)


@app.post("/api/precise/cp-attrs/run")
def precise_cp_attrs_run():
    """피클만 — {item_no, product_no, attrs:[{name, value | values:{옵션번호: 값}, from}], write:bool}. write 없이 = 읽기만(이 회원에게 열렸는지부터 본다). 답은 창구의 것에서 아는 칸만.
    쿠팡으로 보낸 우리 상품에만, 만들 때 적어 둔 속성의 이름에만 쓴다."""
    def go(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        blocked = lambda code: jsonify(ok=True, state="blocked", code=code, message="")
        if not _cp_attrs_there(conn):
            return blocked("off")
        biz = send_biz(conn, x_user)[0]
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
        if not biz or not doc or _fill_state(_send_of(doc, biz), "coupang") != "doing":
            return _precise_bad("start 를 먼저 부르세요.", "NOT_NOW", 409)
        known = {r["name"] for r in (_fill_what(doc, "coupang") or {}).get("attrs") or []}
        attrs = [r for r in data.get("attrs") or [] if isinstance(r, dict) and r.get("name") in known][:60] if isinstance(data.get("attrs"), list) else []
        if not re.fullmatch(r"\d{6,14}", str(data.get("product_no") or "")) or not attrs:
            return _precise_bad("product_no(쿠팡 상품번호)와 attrs 가 필요합니다.")
        write, until = data.get("write") is True, time.time() + REQ_BUDGET      # 쿠팡을 읽고 넣고 다시 읽는 데 4초 안팎이라 처음 값(3.5초)으로는 끊긴다
        if not write:                               # 안 열린 회원의 상품은 읽지도 않는다
            can, busy = _cp_can(conn, x_user, "coupang_attrs_fill", until)
            if busy:
                return jsonify(ok=True, state="later", code="busy", message="", retry_after=60)
            if not can:
                return blocked("off")
        got = second_call(conn, x_user, CP_ATTRS_FEATURE, "coupang_attrs_fill" if write else "coupang_attrs_preview",
                          {"biz_id": biz, "product_no": str(data["product_no"]), "item_no": doc["item_no"], "attrs": attrs}, deadline=until, read_timeout=REQ_BUDGET)
        if got["ok"]:
            return jsonify(ok=True, **{k: got["res"][k] for k in CP_ATTRS_KEYS if k in got["res"]})
        if not write and (got.get("retryable") or got.get("code") in CP_ATTRS_BUSY):
            return jsonify(ok=True, state="later", code="busy", message="", retry_after=60)
        if write and not got.get("feature_pending") and got.get("code") not in CP_ATTRS_UNSENT:      # 보냈는데 답을 못 받았거나 도중에 탈이 났다 — 쿠팡에 들어갔을 수 있어 윙에서 또 넣지 않고 나중에 읽는다
            return jsonify(ok=True, state="later", code="unknown", message="", retry_after=600)
        return blocked("off")
    return _precise_open(go, lock=False)
