# nyangamo_gift.py — 냥아모 백엔드 조각(공급사 사은품 — 켜기·가격대·후보·AI 고르기). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

# ---------- 공급사 사은품 — 사용자는 공급사 켜기 + 가격대만, 사은품은 상품마다 AI 가 고른다 ----------
#   AI 토큰도 받는다(피클이 가공 중 candidates → gift_pick 을 부른다 · 가이드 «사은품 고르기»).
def _gift_supplier_id(source):
    return _label((source or {}).get("supplier_id"), 64)


def _gift_writer(conn):
    """(x_user, via_token, data) — 화면(X-User) 또는 AI 토큰. GET 은 쿼리, POST 는 본문."""
    x_user, via_token = curation_writer(conn)
    data = request.get_json(silent=True) if request.method == "POST" else dict(request.args)
    return x_user, via_token, (data if isinstance(data, dict) else {})


def _gift_drop_cache(conn, x_user, biz_id, only=None):
    """공급사 설정이 바뀌면 다(후보 캐시도 — 가격대가 바뀌었을 수 있다), 고르기만 했으면 목록(붙은 수)만."""
    if only:
        conn.execute("DELETE FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key=?", (x_user, biz_id, only))
    else:
        conn.execute("DELETE FROM gift_cache WHERE x_user=? AND biz_id=?", (x_user, biz_id))
    conn.commit()


# 이름에 들어 있으면 늘 빼는 말(지침 §0.1) — «운동화 세척솔»처럼 본품 보조용품일 수 있는 말은 넣지 않는다(그건 AI 가 본다)
GIFT_NEVER = re.compile("성인용품|콘돔|딜도|오나홀|러브젤|섹스|포켓몬|산리오|헬로키티|쿠로미|시나모롤|디즈니|카카오프렌즈|짱구")


def gift_why_text(raw):
    """AI 출력 줄 → 기록할 이유 한 줄. `gift: 번호|같이 씀|이유` · 옛 `gift: 번호|이유` · 이유만, 셋 다 읽는다."""
    raw = re.sub(r"^\s*(gift\s*:\s*)?(\d+\s*\|)?", "", str(raw or ""), flags=re.I)
    parts = [x.strip() for x in raw.split("|") if x.strip()]
    if parts and parts[0].lower() == "none":
        parts[0] = "맞는 것 없음"
    return _label(" · ".join(parts), 120)


def gift_prompt_lines(items):
    """AI 에 넘길 후보 줄 `번호|이름|가격` — 최대 40개, 이름 24자(옵션 상품은 뒤에 ·옵션명 12자). 이름 앞부분이 겹치는 건 뒤로(다양성 우선).

    사진은 넘기지 않는다(토큰 최소 — 배너 사진은 스크립트가 gift_thumb 로 붙인다).
    """
    seen, first, rest = set(), [], []
    for it in items:
        if GIFT_NEVER.search(it["title"].replace(" ", "")):
            continue
        name = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\|", " ", it["title"]).split())[:GIFT_PROMPT_NAME]
        key = name.replace(" ", "")[:4]
        opt = " ".join((it.get("opt_name") or "").replace("|", " ").split())[:12]
        line = "%s|%s|%s" % (it["item_no"], (name or it["item_no"]) + ("·" + opt if opt else ""), "" if it["price"] is None else it["price"])
        (rest if key in seen else first).append(line)
        seen.add(key)
    return (first + rest)[:GIFT_PROMPT_MAX]


# ---------- 사은품 통합 설정(서버 features.gift_global) — 판매가 기준 상한 하나 + 공급사별 «끄기» 예외 ----------
#   허용 상한 = min(최대 금액, max(스피드고 추가금액, 판매가 × ratio_pct%)) · 묶음배송 안 되는 공급사는 서버가 뺀다(NOT_MERGEABLE)
GIFT_GLOBAL_FEATURE = ("gift_global",)
FEATURE_WAIT["gift_global"] = "사은품 통합 설정은 서버 배포 대기 중입니다."
GIFT_SETTINGS_DEFAULT = {"active": False, "ratio_pct": 5, "max_price": 10000, "min_price": 0}
GIFT_RATIO_FEATURE = "gift_pick_ratio"
GIFT_RATIO_MAX = 30                  # 서버 includes/gift-suppliers.php 와 같은 값
GIFT_SET_PRICE_MAX = 100000


def gift_settings_view(raw):
    """통합 설정 화이트리스트 — 빈 칸은 기본값."""
    raw = raw if isinstance(raw, dict) else {}
    out = dict(GIFT_SETTINGS_DEFAULT)
    if isinstance(raw.get("active"), bool):
        out["active"] = raw["active"]
    for key, top in (("ratio_pct", GIFT_RATIO_MAX), ("max_price", GIFT_SET_PRICE_MAX), ("min_price", GIFT_SET_PRICE_MAX)):
        v = _int_or_none(raw.get(key))
        if v is not None and 0 <= v <= top:
            out[key] = v
    items = _int_or_none(raw.get("active_items"))      # 사은품이 이미 붙은 상품 수 — 설정을 바꿔도 그대로 나간다
    if items is not None and items >= 0:
        out["active_items"] = items
    return out


def _gift_add_price(conn, x_user):
    """스피드고 세팅 추가금액(원) — 사은품 가격대 기본 최대 · 통합 상한의 바닥."""
    return _setup_prefs_from(_json((_setup_row(conn, x_user) or {"prefs_json": ""})["prefs_json"]))["add_price"]


def gift_cap(settings, add_price, sale_price):
    """(상한 원, 근거 add_price|ratio|max) — 판매가를 모르면 비율 몫은 0."""
    ratio = (sale_price or 0) * settings["ratio_pct"] // 100
    base, why = (ratio, "ratio") if ratio > (add_price or 0) else (add_price or 0, "add_price")
    return (settings["max_price"], "max") if base > settings["max_price"] else (base, why)


# ---------- 예상 마진 — 덤 값은 판매가에 얹히지 않고 본품 마진에서 나간다 ----------
GIFT_FEE_PCT = 12                    # 마켓 수수료 가정(넉넉히 — 쿠팡 최대 10.8% + 부가세). scripts/precise_pick.py MARKET_FEE 와 같은 값
GIFT_DISCOUNT_GUESS = 5              # 템플릿 할인을 못 읽었을 때(%)
GIFT_ACTUAL_MAX = 300                # 실제 평균을 셀 최근 가공 기록 수


def _up10(won):
    return int(-(-round(won, 4) // 10) * 10)


def gift_pay(tpl, supply):
    """구매자가 내는 값 — (공급가 × 배수 + 추가금액)에서 할인을 뺀 것(10원 올림)."""
    return _up10(_up10(supply * tpl["rate"] + tpl["add_price"]) * (100 - tpl["discount"]) / 100)


def gift_margin(tpl, supply, gift=0):
    """결제가 대비 남는 비율(%) — 수수료·본품·덤 원가를 뺀다. 광고·반품·배송비는 안 뺀다."""
    pay = gift_pay(tpl, supply)
    return (pay * (100 - tpl["fee"]) / 100 - supply - gift) * 100 / pay if pay > 0 else 0.0


def gift_template(state, prefs):
    """마진을 셀 템플릿 — 켜 둔 마켓 중 남는 비율이 가장 낮은 곳. 스피드고 값을 못 읽은 칸이 있으면 guess=True(화면 «추정»)."""
    tpls = {m["market"]: ((m.get("templates") or {}).get("default") or {}, m.get("switch")) for m in state.get("markets") or []}
    rows = []
    for e in setup_effective(prefs):
        read, switch = tpls.get(e["market"], ({}, None))
        known = read.get("rate") is not None and read.get("add_price") is not None
        add = (read["add_price"] - (read.get("del_price") or 0)) if known else e["add_price"]
        rows.append((switch, {
            "market": e["market"], "label": e["label"], "rate": read["rate"] if known else e["rate"], "add_price": max(add, 0),
            "discount": GIFT_DISCOUNT_GUESS if read.get("discount") is None else read["discount"], "fee": GIFT_FEE_PCT,
            "guess": not known or read.get("discount") is None}))
    on = [t for switch, t in rows if switch is True] or [t for _s, t in rows if t["market"] == "smartstore"]
    return min(on, key=lambda t: gift_margin(t, 10000))


def gift_advice(tpl, rate):
    """권장 판매가 비율(%) — 덤이 본품 마진의 절반을 넘지 않는 값. 추가금액은 빼고 세어 비싼 본품에서도 지켜진다. rate = 상한을 셈하는 앱 판매가 배수."""
    left = tpl["rate"] * (100 - tpl["discount"]) / 100 * (100 - tpl["fee"]) / 100 - 1
    return max(0, min(GIFT_RATIO_MAX, int(left / 2 / rate * 100 + 1e-9)))


def _gift_calc(conn, x_user, biz_id):
    """설정 카드가 권장 비율·예상 마진을 그릴 값 — {template, sale, advice, actual}."""
    row = _setup_row(conn, x_user)
    prefs = _setup_prefs_from(_json(row["prefs_json"]) if row else None)
    tpl = gift_template((_json(row["state_json"]) if row else None) or {}, prefs)
    got = [gift_margin(tpl, int(r["supply_price"]), int(r["gift_price"])) for r in conn.execute(
        "SELECT supply_price, gift_price FROM curation_logs WHERE x_user=? AND biz_id=? AND gift_enabled=1 AND supply_price>0"
        " AND gift_price IS NOT NULL ORDER BY id DESC LIMIT ?", (x_user, biz_id, GIFT_ACTUAL_MAX))]
    return {"template": tpl, "sale": {"rate": prefs["rate"], "add_price": prefs["add_price"]}, "advice": gift_advice(tpl, prefs["rate"]),
            "actual": {"n": len(got), "avg": round(sum(got) / len(got), 1), "low": round(min(got), 1)} if got else None}


def _gift_sale(conn, x_user, biz_id, data, item_no):
    """본품 판매가 — 보낸 sale_price › 보낸 supply_price 로 계산 › 가공 기록의 판매가·공급가 › None.
    판매가 규칙(배수·추가금액)은 냥아모 스피드고 세팅에만 있어 여기서 계산해 싣는다(서버는 모르면 공급가 × 1.8 + 추가금액으로 추정)."""
    sale = _int_or_none(data.get("sale_price"))
    if sale is not None and sale > 0:
        return sale
    supply = _int_or_none(data.get("supply_price"))
    if (supply is None or supply <= 0) and item_no:
        row = _gift_log_row(conn, x_user, biz_id, item_no)
        if row is not None and int(row["sale_price"] or 0) > 0:
            return int(row["sale_price"])
        supply = int(row["supply_price"] or 0) if row is not None else None
    if not supply or supply <= 0:
        return None
    prefs = _setup_prefs_from(_json((_setup_row(conn, x_user) or {"prefs_json": ""})["prefs_json"]))
    return _up10(supply * prefs["rate"] + prefs["add_price"])


def _gift_precise(data):
    return data.get("precise") in (True, "1")


def _gift_precise_sale(data, look):
    """정밀모드 판매가(할인 전) — 보낸 공급가와 정밀모드 배수·추가금액으로만. 회원 배수나 가공 기록의 값은 일반모드 가격이라 쓰지 않는다. 공급가가 없으면 None."""
    supply = _int_or_none(data.get("supply_price"))
    return _up10(supply * look["precise_rate"] + look["precise_add"]) if supply and supply > 0 else None


def _gift_settings(conn, x_user, biz_id):
    """통합 설정(10분 캐시) — 옛 서버(gift_global 없음)면 None, 읽기 실패면 second_call 실패 dict."""
    cached = conn.execute("SELECT * FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key='settings'",
                          (x_user, biz_id)).fetchone()
    if cached is not None and int(cached["expires_at"] or 0) > now():
        return gift_settings_view(_json(cached["payload"]))
    message = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_get", {"biz_id": biz_id})
    if not message.get("ok"):
        return None if message.get("feature_pending") else message
    settings = gift_settings_view(message["res"].get("settings") or message["res"])
    conn.execute("INSERT OR REPLACE INTO gift_cache(x_user, biz_id, cache_key, payload, fetched_at, expires_at)"
                 " VALUES(?,?,'settings',?,?,?)",
                 (x_user, biz_id, json.dumps(settings), now(), now() + GIFT_TTL))
    conn.commit()
    return settings


@app.get("/api/gift/settings")
def gift_settings_get():
    """사은품 통합 설정 — `global:false` 면 옛 서버(공급사별 켜기·가격대 화면 그대로)."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id = _biz_id_from(data)
        if not biz_id:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자를 먼저 골라 주세요."), 400
        add_price = _gift_add_price(conn, x_user)
        settings = _gift_settings(conn, x_user, biz_id)
        if settings is None:
            return jsonify(ok=True, biz_id=biz_id, **{"global": False}, default_max=add_price)
        if settings.get("ok") is False:
            return second_fail(settings)
        return jsonify(ok=True, biz_id=biz_id, settings=settings, default_max=add_price, calc=_gift_calc(conn, x_user, biz_id), **{"global": True})
    finally:
        conn.close()


@app.post("/api/gift/settings/save")
def gift_settings_save():
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id = _biz_id_from(data)
        if not biz_id:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자를 먼저 골라 주세요."), 400
        body = {"biz_id": biz_id}
        if not all(k in data for k in ("active", "ratio_pct", "max_price")):
            # 화면은 만진 값만 보낸다 — 나머지는 캐시가 아니라 지금 서버 값으로 채운다
            _gift_drop_cache(conn, x_user, biz_id)
            saved = _gift_settings(conn, x_user, biz_id)
            if saved is None or saved.get("ok") is False:
                return second_fail(saved or {"feature_pending": True, "error": FEATURE_WAIT[GIFT_GLOBAL_FEATURE[0]]})
            data = dict(saved, **data)
        if not isinstance(data.get("active"), bool):
            return jsonify(ok=False, code="BAD_REQUEST", error="active 는 true/false 입니다."), 400
        body["active"] = data["active"]
        for key, low, top, label in (("ratio_pct", 0, GIFT_RATIO_MAX, "판매가 비율(0~30%)"),
                                     ("max_price", 0, GIFT_SET_PRICE_MAX, "최대 금액(0~100,000원)"),
                                     ("min_price", 0, GIFT_SET_PRICE_MAX, "최소 금액")):
            v = data.get(key, GIFT_SETTINGS_DEFAULT[key] if key == "min_price" else None)
            if not isinstance(v, int) or isinstance(v, bool) or not low <= v <= top:
                return jsonify(ok=False, code="BAD_REQUEST", error=label + "을 확인해 주세요."), 400
            body[key] = v
        if body["min_price"] > body["max_price"]:
            return jsonify(ok=False, code="BAD_REQUEST", error="최소 금액이 최대 금액보다 큽니다."), 400
        message = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_save", body, read_timeout=REQ_BUDGET)
        if not message.get("ok"):
            return second_fail(message)
        _gift_drop_cache(conn, x_user, biz_id)
        # 허용 금액이 바뀌면 «후보 없음(자동)» 판단도 달라진다 — 저장할 때 잊고 다음 세트에 다시 본다(묶음배송 불가는 그대로)
        conn.execute("DELETE FROM gift_fit WHERE x_user=? AND biz_id=? AND kind='none'", (x_user, biz_id))
        conn.commit()
        settings = gift_settings_view(message["res"].get("settings") or dict(body))
        return jsonify(ok=True, biz_id=biz_id, settings=settings)
    finally:
        conn.close()


# ---------- 공급사 적합 기억 — «사은품 줄 만한 것 없음»(AI 가 후보 줄을 처음 볼 때 같은 호출 안에서) ----------
GIFT_FIT_DAYS = 30


def _gift_fit(conn, x_user, biz_id):
    """30일 안에 적힌 공급사 → kind(none: 줄 만한 것 없음 · nomerge: 묶음배송 불가)."""
    since = now() - GIFT_FIT_DAYS * 86400
    return {r["supplier_id"]: r["kind"] for r in conn.execute(
        "SELECT supplier_id, kind FROM gift_fit WHERE x_user=? AND biz_id=? AND at>=?", (x_user, biz_id, since))}


def _gift_fit_set(conn, x_user, biz_id, sid, kind):
    if kind:
        conn.execute("INSERT OR REPLACE INTO gift_fit(x_user, biz_id, supplier_id, kind, at) VALUES(?,?,?,?,?)",
                     (x_user, biz_id, sid, kind, now()))
    else:
        conn.execute("DELETE FROM gift_fit WHERE x_user=? AND biz_id=? AND supplier_id=?", (x_user, biz_id, sid))
    conn.commit()


@app.post("/api/gift/fit")
def gift_fit():
    """{biz_id, supplier_id, fit:"none"|"ok"} — none 이면 다음 세트부터 30일 동안 후보 조회를 건너뛴다. ok 는 지운다."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, sid, fit = _biz_id_from(data), _gift_supplier_id(data), data.get("fit")
        if not biz_id or not sid or fit not in ("none", "ok"):
            return jsonify(ok=False, code="BAD_REQUEST", error="biz_id·supplier_id·fit(none|ok) 이 필요합니다."), 400
        _gift_fit_set(conn, x_user, biz_id, sid, "none" if fit == "none" else "")
        return jsonify(ok=True, biz_id=biz_id, supplier_id=sid, fit=fit)
    finally:
        conn.close()


def _gift_with_fit(conn, x_user, biz_id, suppliers):
    """목록에 «후보 없음(자동)» 표시를 얹는다 — 사은품 줄이 없는 공급사도 한 줄 만들어 보인다."""
    fit = _gift_fit(conn, x_user, biz_id)
    stub = {"supplier_name": "", "active": True, "min_price": 0, "max_price": None, "picked_count": 0, "updated_at": ""}
    have = {s["supplier_id"] for s in suppliers}
    out = list(suppliers) + [dict(stub, supplier_id=sid) for sid in sorted(set(fit) - have)]
    return [dict(s, fit_none=fit.get(s["supplier_id"]) == "none",
                 mergeable=s.get("mergeable", True) and fit.get(s["supplier_id"]) != "nomerge") for s in out]


@app.get("/api/gift/suppliers")
def gift_suppliers():
    """공급사 사은품 목록(사업자마다) — 대기열 공급사 카드의 배지·시트, 가공 중 AI 가 읽는다."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id = _biz_id_from(data)
        if not biz_id:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자를 먼저 골라 주세요."), 400
        # 가격대 기본 최대 = 스피드고 세팅 추가금액(그 안이면 마진이 그대로)
        default_max = _gift_add_price(conn, x_user)
        if data.get("refresh") not in ("1", "true", "yes"):
            cached = conn.execute(
                "SELECT * FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key='suppliers'",
                (x_user, biz_id)).fetchone()
            if cached is not None and int(cached["expires_at"] or 0) > now():
                payload = _json(cached["payload"]) or {}
                payload["suppliers"] = _gift_with_fit(conn, x_user, biz_id, payload.get("suppliers") or [])
                return jsonify(ok=True, biz_id=biz_id, cached=True, default_max=default_max, **payload)
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_supplier_list", {"biz_id": biz_id})
        if not message.get("ok"):
            return second_fail(message)
        raw = message["res"].get("suppliers")
        payload = {"suppliers": [s for s in (gift_supplier_view(i) for i in (raw if isinstance(raw, list) else []))
                                 if s][:GIFT_SUPPLIERS_MAX]}
        conn.execute(
            "INSERT OR REPLACE INTO gift_cache(x_user, biz_id, cache_key, payload, fetched_at, expires_at)"
            " VALUES(?,?,'suppliers',?,?,?)",
            (x_user, biz_id, json.dumps(payload, ensure_ascii=False), now(), now() + GIFT_TTL))
        conn.commit()
        payload["suppliers"] = _gift_with_fit(conn, x_user, biz_id, payload["suppliers"])
        return jsonify(ok=True, biz_id=biz_id, cached=False, default_max=default_max, **payload)
    finally:
        conn.close()


# 후보 조회는 서버가 도매꾹 목록+상세를 읽어 수 초~수십 초 걸린다 — 기본 응답 대기(3.5초)로는 늘 NETWORK_ERROR 였다.
# 피클은 요청당 10초라 그 안에서 기다리고, 못 받으면 뒤에서 더 길게 받아 캐시에 채운 뒤 «30초 뒤 다시»로 답한다.
GIFT_CAND_READ = 30.0 if os.environ.get("NYANGAMO_PLATFORM") in ("muse", "web") else 8.5
GIFT_WARM_READ = 45.0
GIFT_WARM_RETRY = 30
GIFT_WARN = "사은품 조회 실패 · 사은품 없이 진행"
GIFT_WAITING = "사은품 후보 받는 중 · 잠시 뒤 다시 조회"      # 아직 실패가 아니다 — 뒤에서 받기까지 못 하면 GIFT_WARN
GIFT_NOT_FAIL = ("NOT_MERGEABLE", "GIFT_OFF", "SUPPLIER_OFF", "NO_ROOM")
ERROR_STATUS.update({code: 409 for code in GIFT_NOT_FAIL})       # 사은품을 안 붙이는 까닭 — 실패가 아니다
GIFT_WARM = ThreadPoolExecutor(max_workers=2)
_gift_warming = {}


GIFT_EXCLUDED = (("other_area", "출고지 다름"), ("option", "주문할 옵션 없음·품절"), ("unit", "최소 수량 있음"), ("not_merge", "묶음배송 불가"),
                 ("price", "가격 다름"), ("other_seller", "다른 공급사"), ("same_as_main", "본품과 같음"),
                 ("unreadable", "읽기 실패"))


def gift_excluded_why(res):
    """후보 0개의 까닭 한 줄(gift_why 로 그대로 쓴다) — 서버 scanned·excluded{…} 개수 · limit.gift_max."""
    scanned = _int_or_none(res.get("scanned"))
    gift_max = _int_or_none((res.get("limit") if isinstance(res.get("limit"), dict) else {}).get("gift_max"))
    if scanned == 0:      # 도매꾹이 허용 금액으로 목록을 미리 거른다
        return "price 허용 금액(%s원) 안의 상품 없음" % "{:,}".format(gift_max) if gift_max is not None else "price 허용 금액 안의 상품 없음"
    ex = res.get("excluded") if isinstance(res.get("excluded"), dict) else {}
    parts = ["%s %d" % (label, n) for key, label in GIFT_EXCLUDED
             for n in [_int_or_none(ex.get(key)) or 0] if n > 0]
    if scanned and parts:
        return "excluded 후보 %d개 중 %s" % (scanned, " · ".join(parts))
    return "price 가격대 안 후보 0개"


def _gift_key(sid, top=0):
    """후보 캐시 열쇠 — 정밀모드(top)는 받은 금액 폭마다 따로."""
    return "cand:%s:%d" % (sid, top) if top else "cand:" + sid


def _gift_fetch(conn, x_user, biz_id, sid, read, top=0):
    """상류에서 후보를 받아 공급사별 10분 캐시에 넣는다 — {ok, payload} 또는 second_call 실패.
    top(정밀모드) = 이 금액까지만 받는다 — 서버가 상세를 보는 상품이 10개뿐이라 넓게 받으면 살 수 없는 값에 다 쓴다."""
    body = {"biz_id": biz_id, "supplier_id": sid}
    settings = _gift_settings(conn, x_user, biz_id)
    if settings and settings.get("ok") is not False:
        # shortcut: 서버 후보는 본품·판매가마다 상한이 달라지지만 분당 5번 한도라 공급사마다 한 번만 받는다 — 판매가를 «최대 금액까지
        # 닿는 값»으로 보내 넓게 받고 상품마다 gift_cap 으로 거른다(마진 가드는 gift_pick 이 다시 본다). 서버가 묶음 조회를 주면 바꾼다
        body.update(sale_price=(top or settings["max_price"]) * 100 // max(settings["ratio_pct"], 1) + 100,
                    add_price=_gift_add_price(conn, x_user))
    message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_supplier_candidates",
                          body, deadline=time.time() + read + 0.3, read_timeout=read)
    if not message.get("ok"):
        return message
    res = message["res"]
    raw = res.get("items") if isinstance(res.get("items"), list) else []
    items = [i for i in (gift_candidate_view(x) for x in raw) if i][:60]
    payload = {"items": items, "total": _int_or_none(res.get("total")) or len(items)}
    if res.get("reason") == "NO_ROOM":                 # 마진 가드로 줄 수 있는 금액이 없다
        payload["why"] = "no_room 마진이 모자라 줄 수 있는 금액 없음"
    elif not items:
        payload["why"] = gift_excluded_why(res)
    conn.execute(
        "INSERT OR REPLACE INTO gift_cache(x_user, biz_id, cache_key, payload, fetched_at, expires_at)"
        " VALUES(?,?,?,?,?,?)",
        (x_user, biz_id, _gift_key(sid, top), json.dumps(payload, ensure_ascii=False), now(), now() + GIFT_CAND_TTL))
    conn.commit()
    return {"ok": True, "payload": payload}


def _gift_warm(x_user, biz_id, sid, top=0):
    """뒤에서 길게 기다려 캐시를 채운다(같은 공급사는 한 번에 하나) — 다음 조회가 캐시에서 바로 나간다."""
    conn = db()
    try:
        message = _gift_fetch(conn, x_user, biz_id, sid, GIFT_WARM_READ, top)      # 받는 중 표시는 피클이 후보를 실제로 받아 갈 때만 지운다
        if not message.get("ok") and message.get("code") not in GIFT_NOT_FAIL:
            _run_warn(conn, x_user, sid, GIFT_WARN)
    except Exception:          # 뒤에서 도는 일 — 다음 조회가 다시 시도한다
        pass
    finally:
        conn.close()
        _gift_warming.pop((x_user, biz_id, sid, top), None)


def _gift_cached(conn, x_user, biz_id, sid, top=0):
    """10분 캐시에 든 후보 — 없거나 지났으면 None."""
    row = conn.execute("SELECT * FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key=?",
                       (x_user, biz_id, _gift_key(sid, top))).fetchone()
    return _json(row["payload"]) if row is not None and int(row["expires_at"] or 0) > now() else None


def _gift_warns(raw):
    """schedule_runs.warn → {공급사: 문구}. 옛 기록은 글 한 줄이라 공급사를 모른다("")."""
    data = _json(raw) if raw else None
    return data if isinstance(data, dict) else {"": raw} if raw else {}


def gift_warn_text(raw, ended):
    """작업 화면 경고 한 줄 — 한 공급사라도 실패면 실패, 받는 중인 채로 세트가 끝났어도 실패."""
    texts = list(_gift_warns(raw).values())
    return "" if not texts else GIFT_WARN if ended or GIFT_WARN in texts else texts[0]


def _run_warn(conn, x_user, sid, text):
    """가장 최근 세트에 그 공급사의 경고를 적거나(text) 지운다(""). 지울 때는 조용한 지 오래됐거나 끝난 세트여도 지운다 —
    «도는 중»인 세트만 고치면 나중에 성공해도 실패 문구가 남는다."""
    run = conn.execute("SELECT * FROM schedule_runs WHERE x_user=? ORDER BY started_at DESC, rowid DESC LIMIT 1", (x_user,)).fetchone()
    if run is None or text and (run["ended_at"] or now() - max(run["started_at"], run["beat_at"]) > SCHEDULE_RUN_STALE):
        return
    warns = _gift_warns(run["warn"])
    warns.pop("", None)
    warns.pop(sid, None)
    if text:
        warns[sid] = text
    conn.execute("UPDATE schedule_runs SET warn=? WHERE x_user=? AND run_id=?",
                 (json.dumps(warns, ensure_ascii=False) if warns else "", x_user, run["run_id"]))
    conn.commit()


@app.get("/api/gift/candidates")
def gift_candidates():
    """그 공급사 가격대 안의 합배송 되는 상품(최대 20) — AI 가 고를 후보 · [바꾸기] 목록.

    공급사마다 10분 캐시(가격대를 바꾸면 save 가 캐시를 버린다) — 세트 안 같은 공급사 상품들이 한 목록을 같이 쓴다.
    precise=1(정밀모드)은 본품 공급가(supply_price)가 있어야 하고 상한이 정밀모드 판매가 × 정밀모드 비율(설정 precise_*) — 응답 cap 이 그 값이다.
    item_no 를 주면 그 상품 자신만 뺀다. lines = AI 프롬프트에 넣을 압축 후보 줄.
    """
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, sid, item_no = _biz_id_from(data), _gift_supplier_id(data), _item_no(data.get("item_no"))
        if not biz_id or not sid:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자와 공급사가 필요합니다."), 400
        if item_no and not item_no.isdigit():
            return jsonify(ok=False, code="BAD_REQUEST", error="상품번호는 숫자입니다."), 400
        precise, top, look = _gift_precise(data), 0, settings_view(_settings_row(conn, x_user))
        sale = _gift_precise_sale(data, look) if precise else _gift_sale(conn, x_user, biz_id, data, item_no)
        settings = _gift_settings(conn, x_user, biz_id) if sale is not None else None
        if precise:
            if sale is None:
                return jsonify(ok=False, code="BAD_REQUEST", error="정밀모드는 본품 공급가가 필요합니다."), 400
            if not settings or settings.get("ok") is False:
                return second_fail(settings or {"feature_pending": True, "error": FEATURE_WAIT[GIFT_GLOBAL_FEATURE[0]]})
            settings = {**settings, "ratio_pct": look["precise_ratio"]}
            top = min(settings["max_price"], -(-gift_cap(settings, _gift_add_price(conn, x_user), sale)[0] // 1000) * 1000)
        kind = _gift_fit(conn, x_user, biz_id).get(sid)
        if kind and not (precise and kind == "none"):         # «줄 만한 것 없음»은 일반모드 상한으로 본 것이다
            _run_warn(conn, x_user, sid, "")
            # «줄 만한 것 없음»·묶음배송 불가로 적힌 공급사 — 30일 동안 서버를 부르지 않는다(분당 5번 한도)
            return jsonify(ok=True, biz_id=biz_id, supplier_id=sid, items=[], total=0, lines=[], cached=True,
                           skipped="no_fit" if kind == "none" else "not_mergeable",
                           why="no_fit 사은품 후보 없음(자동)" if kind == "none" else "not_mergeable 묶음배송 불가")
        payload = _gift_cached(conn, x_user, biz_id, sid, top)
        hit = payload is not None
        if not hit:
            if not via_token and not rate_ok(conn, x_user, "gift_candidates", 30, 60):
                return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 해 주세요."), 429
            job = (x_user, biz_id, sid, top)
            message = {"ok": False, "code": "GIFT_WARMING"} if job in _gift_warming else \
                _gift_fetch(conn, x_user, biz_id, sid, GIFT_CAND_READ, top)
            if not message.get("ok"):      # 기다리는 사이 겹친 요청이 먼저 받아 왔으면 그것을 쓴다(늦은 실패가 성공을 덮지 않게)
                late = _gift_cached(conn, x_user, biz_id, sid, top)
                message = {"ok": True, "payload": late} if late is not None else message
            if not message.get("ok"):
                if message.get("code") in ("NETWORK_ERROR", "BAD_RESPONSE", "GIFT_WARMING"):
                    _run_warn(conn, x_user, sid, GIFT_WAITING)       # 뒤에서 받기보다 먼저 적는다(늦게 적으면 실패 표시를 덮는다)
                    if message["code"] != "GIFT_WARMING" and job not in _gift_warming:
                        _gift_warming[job] = True                   # 먼저 적는다 — 일이 바로 끝나 지운 뒤에 다시 적히지 않게
                        GIFT_WARM.submit(_gift_warm, *job)
                    return jsonify(ok=False, code="GIFT_WARMING", retryable=True, retry_after=GIFT_WARM_RETRY,
                                   error="사은품 후보를 받는 중이에요 — %d초 뒤 다시 조회해 주세요." % GIFT_WARM_RETRY), 503
                code = message.get("code")
                if code == "NOT_MERGEABLE":
                    _gift_fit_set(conn, x_user, biz_id, sid, "nomerge")
                if code not in GIFT_NOT_FAIL:                      # 꺼짐·묶음배송 불가는 실패가 아니다(사은품 없이 정상 진행)
                    _run_warn(conn, x_user, sid, GIFT_WARN)
                return second_fail(message)
            payload = message["payload"]
        _run_warn(conn, x_user, sid, "")                             # 후보를 받아 갔다 — 앞선 실패 경고는 지운다
        busy = set_work_nos(conn, x_user)                       # 이번 세트에서 본품으로 작업하는 상품은 사은품이 될 수 없다
        items = [i for i in payload.get("items") or [] if i.get("item_no") != item_no]
        in_block = sum(1 for i in items if i.get("item_no") in busy)
        items = [i for i in items if i.get("item_no") not in busy]
        none_why = "in_block 후보가 모두 이번 세트 상품" if in_block and not items else payload.get("why") or "price 가격대 안 후보 0개"
        extra = ({} if items else {"why": none_why}) | ({"in_block": in_block} if in_block else {})
        if settings and settings.get("ok") is not False:      # 통합 설정이면 이 상품 판매가 기준 상한 안만
            cap, basis = gift_cap(settings, _gift_add_price(conn, x_user), sale)
            fit = [i for i in items if i.get("price") is not None and settings["min_price"] <= i["price"] <= cap]
            extra = {"cap": {"price": cap, "basis": basis}} | ({"in_block": in_block} if in_block else {})
            if not fit:
                extra["why"] = ("price 가격대 밖 %d개(상한 %s원)" % (len(items), "{:,}".format(cap))) if items \
                    else none_why
            items = fit
        lines = gift_prompt_lines(items)
        if items and not lines:
            extra["why"] = "excluded 후보 %d개 모두 성인용품·캐릭터 상품" % len(items)
        if via_token or not item_no:                   # 화면의 [바꾸기](item_no 로 조회)는 세트 진행이 아니다
            live_auto(conn, x_user, "사은품 후보 %d개 확인" % len(lines))
        return jsonify(ok=True, biz_id=biz_id, supplier_id=sid, items=items, total=payload.get("total", len(items)),
                       lines=lines, cached=hit, **extra)
    finally:
        conn.close()


@app.get("/api/gift/mains")
def gift_mains():
    """{biz_id, nos=번호,번호…} — 그 가운데 서브(사은품)가 이미 정해진 본품(꺼 둔 규칙도). 정밀모드는 이런 본품을 다시 고르지 않는다. 읽기만."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, nos = _biz_id_from(data), [n.strip() for n in _text(data.get("nos"), 4000).split(",") if n.strip()]
        if not biz_id or not 1 <= len(nos) <= 200 or not all(n.isdigit() for n in nos):
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자와 상품번호(숫자, 200개까지)가 필요합니다."), 400
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_list", {"biz_id": biz_id})
        if not message.get("ok"):
            return second_fail(message)
        rules = message["res"].get("rules")
        if not isinstance(rules, list):                      # 못 읽은 것을 «규칙 없음»으로 답하지 않는다
            return jsonify(ok=False, code="BAD_RESPONSE", retryable=True, error="사은품 규칙을 읽지 못했습니다."), 502
        mains = {_item_no(r.get("main_item_no")) for r in rules if isinstance(r, dict)}
        return jsonify(ok=True, biz_id=biz_id, has_rule=[n for n in nos if n in mains])
    finally:
        conn.close()


def set_work_nos(conn, x_user):
    """지금 도는 세트에서 본품으로 작업하는 상품 = 받은 블록 − 사은품으로 건너뛴 것(이미 사은품이라 다시 골라도 된다)."""
    run = _open_run(conn, x_user)
    skips = run_skips(run)
    return {no for no in (_json(run["nos"]) if run else None) or [] if no not in skips}


def _gift_log_row(conn, x_user, biz_id, item_no):
    return conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND biz_id=? AND item_no=?",
                        (x_user, biz_id, item_no)).fetchone()


def gift_redo(conn, row):
    """사용자가 사은품을 바꾸거나 뺐다 — 배너와 대표이미지에 옛 사은품이 남으므로 둘을 다시 만들 요청을 쌓고, 다 끝날 때까지 전송을 막는다.
    REPLACE 로 새 번호를 준다 — 피클이 앞 요청을 처리하던 중이면 그 ack 가 이 요청까지 지우지 않게."""
    conn.executemany("INSERT OR REPLACE INTO curation_regen(x_user, biz_id, item_no, part, created_at) VALUES(?,?,?,?,?)",
                     [(row["x_user"], row["biz_id"], row["item_no"], part, now()) for part in GIFT_REDO_PARTS])
    conn.execute("UPDATE curation_logs SET banner_wait=1 WHERE id=?", (row["id"],))


def gift_needs_check(row):
    """자동 전송이어도 사용자가 볼 사은품인가 — «같이 씀»·사진까지 본 «확실한 짝»·사용자가 직접 고른 것·사은품 없음은 그냥 보낸다."""
    return bool(row["gift_enabled"]) and not row["gift_why"].startswith(("같이 씀", "확실한 짝", "직접"))


def gift_send_hold(conn, x_user, log_id):
    """사은품이 새로 정해진 기록이 자동 전송으로 이미 대기에 올라 있으면 내린다(확인 필요한 것만 · 사은품 바로 전송이 켜져 있으면 둔다)."""
    row = conn.execute("SELECT * FROM curation_logs WHERE id=?", (log_id,)).fetchone()
    look = _settings_values(_settings_row(conn, x_user))
    if row["send_state"] == "queued" and gift_needs_check(row) and look["auto_send"] and not look["gift_auto_send"]:
        conn.execute("UPDATE curation_logs SET send_state='', send_queued_at=0 WHERE id=?", (log_id,))


@app.post("/api/gift/pick")
def gift_pick():
    """이 상품의 사은품을 정한다(AI 가 고름 · 화면 [바꾸기]) — 가공 기록에도 이름·가격·사진·이유를 적는다."""
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, sid = _biz_id_from(data), _gift_supplier_id(data)
        item_no, gift_no = _item_no(data.get("item_no")), _item_no(data.get("gift_item_no"))
        if not biz_id or not sid or not item_no.isdigit() or not gift_no.isdigit():
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="사업자·공급사·상품번호·사은품 상품번호(숫자)가 필요합니다."), 400
        precise, look = _gift_precise(data), settings_view(_settings_row(conn, x_user))
        if precise and _gift_precise_sale(data, look) is None:
            return jsonify(ok=False, code="BAD_REQUEST", error="정밀모드는 본품 공급가가 필요합니다."), 400
        if precise and (health_state(conn).get("features") or {}).get(GIFT_RATIO_FEATURE) is not True:
            return second_fail({"feature_pending": True, "error": "정밀모드 서브 고르기는 서버 배포 대기 중입니다."})
        if not via_token and not rate_ok(conn, x_user, "gift_pick", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 해 주세요."), 429
        if gift_no in set_work_nos(conn, x_user):
            return jsonify(ok=False, code="GIFT_IN_SET", error="이번 세트에서 본품으로 작업하는 상품이라 사은품으로 고를 수 없습니다."), 409
        why = gift_why_text(data.get("why"))
        body = {"biz_id": biz_id, "item_no": item_no, "supplier_id": sid, "gift_item_no": gift_no,
                "add_price": _gift_add_price(conn, x_user)}
        sale = _gift_precise_sale(data, look) if precise else _gift_sale(conn, x_user, biz_id, data, item_no)
        if sale is not None:                     # 서버가 후보와 같은 상한·마진 검사를 다시 한다
            body["sale_price"] = sale
        if precise:
            body["ratio_pct"] = look["precise_ratio"]
        if why:
            body["why"] = why
        opt = gift_option(data, "gift_")
        if opt["opt_code"]:
            body["gift_opt_code"] = opt["opt_code"]
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_pick", body)
        if not message.get("ok"):
            if message.get("code") == "NO_ROOM":        # 사은품 없이 간다 — 이미 붙은 사은품이 있으면 그 기록은 둔다
                conn.execute("UPDATE curation_logs SET gift_why='no_room 마진 부족', updated_at=?"
                             " WHERE x_user=? AND biz_id=? AND item_no=? AND gift_enabled=0", (now(), x_user, biz_id, item_no))
                conn.commit()
            return second_fail(message)
        rule = message["res"].get("rule") if isinstance(message["res"].get("rule"), dict) else {}
        title = _label(data.get("gift_title"), 80) or _label(rule.get("gift_title"), 80) or "사은품"
        price = _gift_price(data.get("gift_price"))
        price = price if price is not None else _gift_price(rule.get("gift_price"))
        thumb = _https_url(data.get("gift_thumb")) or _https_url(rule.get("gift_thumb"))
        row = _gift_log_row(conn, x_user, biz_id, item_no)
        if row is not None:
            changed = (row["gift_item_no"], row["gift_opt_code"]) != (gift_no, opt["opt_code"])
            conn.execute("UPDATE curation_logs SET gift_enabled=1, gift_summary=?, gift_item_no=?, gift_price=?,"
                         " gift_thumb=?, gift_why=?, gift_opt_code=?, gift_opt_name=?, gift_opt_count=?, updated_at=? WHERE id=?",
                         (title, gift_no, price, thumb, why, opt["opt_code"], opt["opt_name"] or _label(rule.get("opt_name"), 60),
                          opt["opt_count"], now(), row["id"]))
            if changed and data.get("manual") is True:
                gift_redo(conn, row)
            elif changed:
                gift_send_hold(conn, x_user, row["id"])
            row = conn.execute("SELECT * FROM curation_logs WHERE id=?", (row["id"],)).fetchone()
        _gift_drop_cache(conn, x_user, biz_id, "suppliers")     # 붙은 상품 수(picked_count)가 바뀐다
        return jsonify(ok=True, recorded=message["res"].get("recorded") is not False,
                       item=curation_view(row) if row is not None else None)
    finally:
        conn.close()


@app.post("/api/gift/pick-clear")
def gift_pick_clear():
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, item_no = _biz_id_from(data), _item_no(data.get("item_no"))
        if not biz_id or not item_no.isdigit():
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자와 상품번호(숫자)가 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "gift_pick", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 해 주세요."), 429
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_pick_clear",
                              {"biz_id": biz_id, "item_no": item_no})
        if not message.get("ok"):
            return second_fail(message)
        why = _label(data.get("why"), 120) or ("" if via_token else "직접 뺐어요")
        row = _gift_log_row(conn, x_user, biz_id, item_no)
        if row is not None:
            conn.execute("UPDATE curation_logs SET gift_enabled=0, gift_summary='없음', gift_item_no='',"
                         " gift_price=NULL, gift_thumb='', gift_why=?, gift_opt_code='', gift_opt_name='',"
                         " gift_opt_count=0, updated_at=? WHERE id=?",
                         (why, now(), row["id"]))
            if row["gift_enabled"] and data.get("manual") is True:
                gift_redo(conn, row)
            row = conn.execute("SELECT * FROM curation_logs WHERE id=?", (row["id"],)).fetchone()
        _gift_drop_cache(conn, x_user, biz_id, "suppliers")     # 붙은 상품 수(active_items)가 바뀐다
        _gift_drop_cache(conn, x_user, biz_id, "settings")
        return jsonify(ok=True, cleared=True, item=curation_view(row) if row is not None else None)
    finally:
        conn.close()
