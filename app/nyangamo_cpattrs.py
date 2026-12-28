# ---------- 쿠팡 속성(검색옵션) — 냥허브 창구 coupang_attrs_* 를 거친다(계약 = docs/nyangamo-api-contract.md §31) ----------
# 창구가 없거나 이 회원에게 안 열렸거나 회원이 켜지 않았으면 state=blocked 로 답하고, 스크립트는 지금처럼 윙 화면으로 간다.
CP_ATTRS_FEATURE = ("coupang_attrs",)
FEATURE_WAIT["coupang_attrs"] = "쿠팡 속성 넣기는 서버 배포 대기 중입니다."
CP_ATTRS_BUSY = ("RATE_LIMITED", "TOO_MANY_REQUESTS", "SERVER_ERROR")
CP_ATTRS_UNSENT = ("NOT_CONNECTED", "BAD_INPUT")      # 쿠팡에 보내기 전에 돌려보낸 것이 분명한 답
CP_ATTRS_KEYS = ("state", "code", "message", "retry_after", "filled", "blank", "kept", "product", "also_changed")


def _cp_attrs_there(conn):
    return (health_state(conn, stale_ok=True).get("features") or {}).get(CP_ATTRS_FEATURE[0]) is True


def _cp_consent(conn, x_user, body, deadline=None):
    got = second_call(conn, x_user, CP_ATTRS_FEATURE, "coupang_attrs_consent", body, deadline=deadline)
    if not got["ok"]:
        return None, got
    res = got["res"]
    lines = res.get("lines") if isinstance(res.get("lines"), list) else []
    return {"on": res.get("on") is True, "ver": res.get("ver") if isinstance(res.get("ver"), (int, str)) else "", "title": _label(res.get("title"), 80), "lines": [s for s in (_label(x, 300) for x in lines[:12]) if s]}, None


@app.route("/api/precise/cp-attrs", methods=["GET", "POST"])
def precise_cp_attrs():
    """GET → {can, on, ver, title, lines} — can = 이 회원에게 쓰기가 열렸다(아니면 화면이 줄을 숨긴다) · POST {on, ver}: 회원이 켜고 끈다. 글은 서버 것 그대로."""
    def go(conn, x_user, via_token, data):
        off = jsonify(ok=True, can=False, on=False)
        if request.method == "POST":
            if via_token:
                return _precise_bad("회원이 앱에서 직접 켜고 끕니다.", "FORBIDDEN", 403)
            if data.get("on") is True and not data.get("ver"):
                return _precise_bad("안내 글을 다시 읽어 주세요.")
        elif not _cp_attrs_there(conn):
            return off
        else:
            who = second_call(conn, x_user, CP_ATTRS_FEATURE, "auth_whoami")
            if not who["ok"] or not isinstance(who["res"].get("features"), dict) or who["res"]["features"].get("coupang_attrs_fill") is not True:
                return off
        view, bad = _cp_consent(conn, x_user, {} if request.method == "GET" else {"on": True, "ver": data["ver"]} if data.get("on") is True else {"on": False})
        return second_fail(bad) if bad else jsonify(ok=True, can=True, **view)
    return _precise_open(go, lock=False)


@app.post("/api/precise/cp-attrs/run")
def precise_cp_attrs_run():
    """피클만 — {item_no, product_no, attrs:[{name, value | values:{옵션번호: 값}, from}], write:bool}. write 없이 = 읽기만(회원이 켰는지부터 본다). 답은 창구의 것에서 아는 칸만.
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
        if not write:                               # 켜지 않은 회원의 상품은 읽지도 않는다
            view, bad = _cp_consent(conn, x_user, {}, until)
            if bad and (bad.get("retryable") or bad.get("code") in CP_ATTRS_BUSY):
                return jsonify(ok=True, state="later", code="busy", message="", retry_after=60)
            if bad or not view["on"]:
                return blocked("off" if bad else "no_consent")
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
