# nyangamo_send.py — app.py 조각: 전송 템플릿과 나눠 보내기.
# 판매가 배수는 스피드고 템플릿이 정한다 → 단계가 다른 상품은 묶음마다 템플릿을 따로 골라 따로 보낸다. 기본과 정밀이 같은 셈·같은 묶음 번호를 쓴다.
# 묶음 번호: basic(회원의 대표 템플릿 — 권장가격을 끈 회원) · nyang-단계-최소 마진-한도(nyangamo_gift.py step_pick)
# 만들고 고르는 것은 scripts/speedgo_templates.py, 여기는 «무엇을 어느 템플릿으로 보내나»와 마켓별 결과만 담는다.
# 상품이 한 번 보내지기 시작하면 그때의 제목·배수를 상품에 적어 두고, 다시 보낼 때도 그것을 쓴다(설정을 바꿔도 값이 섞이지 않게).
SEND_TPL_FRESH = 30 * 60       # 초 — 템플릿 확인은 이 안의 것만 믿는다(회원이 그새 고쳤을 수 있다)
SEND_GROUPS = 24               # 한 번에 올리는 템플릿 묶음 — 단계 9개에 설정을 바꾸기 전 것까지
AHEAD_LOOK = 100               # 미리 만들 단계를 고를 때 보는 요즘 가공 기록 수
SEND_LOST = 20 * 60            # 초 — 보내는 중인데 이만큼 소식이 없으면 결과를 모르는 것 — 저절로 또 보내지 않는다
SEND_READY = ("own", "exists", "created")
SEND_TPL_STATES = SEND_READY + ("would_create", "off", "needs_ai")
SEND_WHY = {      # 템플릿을 못 만든 까닭 · 전송 창이 안 맞는 까닭 → 회원에게 보이는 글
    "choose_default": "쓰시던 템플릿 중 하나를 스피드고에서 «대표»로 정해 주세요", "no_basic_template": "기본 템플릿이 아직 없어요",
    "need_shop_name": "사업자를 먼저 연결해 주세요", "need_as_phone": "설정에 A/S 전화번호를 넣어 주세요", "need_as_content": "설정의 «상품 페이지에 넣을 내 정보»를 확인해 주세요",
    "basic_blank": "대표 템플릿에 출고지·반품지가 비어 있어요", "no_shipping_place": "마켓에 출고지가 없어요", "no_return_place": "마켓에 반품지가 없어요",
    "no_policy": "마켓에 배송 정책이 없어요", "coupang_identity_unknown": "템플릿을 먼저 만들어 주세요", "choose_place": "출고지·반품지가 여럿이에요. 스피드고에서 대표 템플릿을 하나 만들어 주세요",
    "template_list_unreadable": "스피드고 템플릿 목록을 읽지 못했어요", "save_unverified": "만든 템플릿 값이 달라 쓰지 않았어요", "default_changed": "대표 템플릿이 바뀌었어요 — 확인해 주세요",
    "sale_promise": "대표 템플릿의 문구(상품명·상세·A/S 안내)에 «1+1» 같은 수량이나 행사 글이 있어요. 스피드고에서 그 글을 지워 주세요",
    "missing": "전송 창에 그 템플릿이 없어요", "leftover": "앞 묶음의 템플릿이 남아 있었어요", "not_selected": "다른 템플릿이 골라져 있었어요", "same_title": "같은 제목의 템플릿이 둘이에요",
    "rate": "배수가 달랐어요", "price": "추가금이나 할인이 달랐어요", "blank": "전송 창의 배수를 읽지 못했어요", "unread": "전송 창을 읽지 못했어요",
    "unchecked": "마켓이 골라지지 않았어요", "check_unread": "마켓이 골라졌는지 읽지 못했어요", "extra_market": "보내지 않을 마켓이 켜져 있었어요",
    "who_other": "피클 브라우저가 다른 스피드고 계정이었어요", "who_left": "피클 브라우저에 옛 스피드고 로그인이 남아 있었어요", "who_unread": "피클 브라우저의 스피드고 계정을 읽지 못했어요"}
SEND_LABELS = dict(SETUP_MARKETS)
SEND_OURS = ("[냥아모]", "[피클AI]")      # 우리가 만든 템플릿의 제목 머리 — 뒤는 앞 판이 지은 것. scripts/speedgo_setup_apply.py OURS 와 같은 값
SHOP_FP_RE = re.compile(r"^[0-9a-f]{16}$")
SHOP_SEEN = 200                # 어느 도매매 계정에서 본 상점인지 기억하는 수(지문만)
SHOP_KEEP = 8                  # 마켓마다 기억하는 «제 상점이 맞아요» 수 — 사업자를 오가도 다시 묻지 않는다


def send_biz(conn, x_user):
    """지금 보낼 수 있는 사업자 → (biz_id, 막는 까닭). biz_id None = 아직 몰라서 가리지 않는다.
    도매매 아이디는 아는데 맞는 사업자가 없거나 여럿이면 아무것도 보내지 않는다."""
    domeme_id = _biz_account(conn, x_user).get("id") or ""
    seen = conn.execute("SELECT payload FROM biz_cache WHERE x_user=?", (x_user,)).fetchone()
    if not domeme_id or seen is None:
        return None, ""
    cur = current_biz(conn, x_user, (_json(seen["payload"]) or {}).get("businesses") or [])
    if cur["id"] or cur["why"] == "empty":
        return cur["id"] or None, ""
    return "", biz_why(cur["why"], domeme_id)


def biz_busy(conn, x_user, domeme_id):
    """도매매 계정을 이것으로 바꿔도 되나 → 막는 글 | ''. 하던 일이 옛 계정과 새 계정에 나뉘지 않게."""
    old = _biz_account(conn, x_user).get("id") or ""
    if not old or old.lower() == domeme_id.lower():
        return ""
    moving = send_summary(conn, x_user)
    if (moving["n"] and not moving["stale"]) or _send_now(conn, x_user):
        return "마켓으로 보내는 중이라 도매매 계정을 바꾸지 않았어요. 전송이 끝난 뒤 다시 해 주세요."
    run = _precise_basic(conn, x_user)
    if (run and run["by"] != "pc" and not run["lost"]) or (PRECISE_SHOW and _precise_run(conn, x_user)["state"] == "run"):
        return "상품을 만드는 중이라 도매매 계정을 바꾸지 않았어요. 끝나거나 중단한 뒤 다시 해 주세요."
    return ""


def _send_park(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("send_park:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {}


def send_park(conn, x_user, old_id, new_id):
    """도매매 계정이 old → new 로 바뀐다. 앞 계정의 전송 대기는 내려서 적어 두고, 새 계정이 전에 적어 둔 것은 되살린다."""
    parks, ts = _send_park(conn, x_user), now()
    rows = conn.execute("SELECT id, send_queued_at, sent FROM curation_logs WHERE x_user=? AND send_state='queued'", (x_user,)).fetchall()
    conn.execute("UPDATE curation_logs SET send_state='', send_queued_at=0 WHERE x_user=? AND send_state='queued'", (x_user,))      # 새 계정 전송에 섞이지 않게
    parks[old_id.lower()] = [[r["id"], r["send_queued_at"], r["sent"]] for r in rows]
    for log_id, at, sent in parks.pop(new_id.lower(), []):
        row = conn.execute("SELECT * FROM curation_logs WHERE id=? AND x_user=? AND send_state='' AND sent=? AND archived=0", (log_id, x_user, sent)).fetchone()
        if row is not None and not send_missing(row):         # 그새 지웠거나 보냈거나 값이 빠진 상품은 되살리지 않는다
            conn.execute("UPDATE curation_logs SET send_state='queued', send_queued_at=? WHERE id=?", (at or ts, log_id))
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("send_park:" + x_user, json.dumps({k: v for k, v in parks.items() if v}), ts))


def biz_changed(conn, x_user, old_id, new_id):
    """도매매 계정이 바뀌었다 — 앞 계정에서 읽은 것(마켓 연결·템플릿)을 비운다. 공간 확보와 연락처는 사업자마다 따로 두고, 가공 기록·배수는 남고, 전송 대기는 그 계정으로 돌아오면 되살아난다."""
    contact_swap(conn, x_user, old_id, new_id)
    conn.execute("UPDATE speedgo_setup SET state_json='' WHERE x_user=?", (x_user,))
    cleanup_swap(conn, x_user, old_id, new_id)
    conn.execute("DELETE FROM app_meta WHERE k IN (?,?,?)", ("send_tpl:" + x_user, "keypull:" + x_user, "okey:" + x_user))
    send_park(conn, x_user, old_id, new_id)


# ---------- 템플릿 ----------
def _send_basic_want(conn, x_user):
    row = _setup_row(conn, x_user)
    return {e["market"]: {"rate": e["rate"], "add_price": e["add_price"]} for e in setup_effective(_setup_prefs_from(_json(row["prefs_json"]) if row else None))}


def _row_step(look, row):
    """이 가공 기록을 보낼 단계 {step, skip, why} — 일부 마켓에 이미 간 상품은 그때 적어 둔 단계로."""
    if look["nyang_price"] and row["gift_enabled"] and row["gift_price"] is None:
        return {"step": "", "skip": [], "why": "추가 상품 값을 몰라 판매가를 정하지 못했어요"}
    gift = int(row["gift_price"] or 0) if row["gift_enabled"] else None
    return step_pick(look, int(row["supply_price"] or 0), gift, row["item_no"], row["gift_item_no"], row["gift_why"].startswith("같이 씀"),
                     row["price_step"] if any(_market_dict(_json(row["sent_markets"])).values()) else "")


def _step_plan(steps):
    """단계 번호들 → 템플릿 준비 값. 회원의 대표 템플릿으로만 보내는 마켓은 값이 없다."""
    return [{"id": step, "kind": "nyang", "markets": {k: step_want(step, k) for k in SEND_LABELS if not own_only(k)}} for step in sorted(set(steps) - {"", "basic"})]


def _nyang_plan(conn, x_user):
    """지금 보낼 상품이 있는 단계만 — 단계 × 마켓을 한꺼번에 만들지 않는다."""
    look = margin_look(conn, x_user)
    rows = conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND send_state='queued'", (x_user,)).fetchall() if look["nyang_price"] else []
    return _step_plan(_row_step(look, r)["step"] for r in rows)


def _ahead_done(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("tpl_ahead:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {}


def precise_used(conn, x_user):
    """정밀을 쓰는 회원인가 — 예약을 켰거나 정밀로 만든 상품이 있다. 기본만 쓰는 회원에게는 정밀 전송의 준비를 권하지 않는다."""
    return PRECISE_SHOW and bool(_precise_plan_view(conn.execute("SELECT * FROM loop_schedule WHERE x_user=?", (x_user,)).fetchone())["on"] or _precise_docs(conn, x_user))


def send_todo(conn, x_user):
    """보내기 전에 막힐 것을 미리 [회원에게 보일 글] — 대표 템플릿을 만들 전화번호가 비었거나, 이 사업자 것이 아닐 수 있는 상점을 아직 확인하지 않았다."""
    state = (_json((_setup_row(conn, x_user) or {"state_json": ""})["state_json"]) or {}).get("markets") or []
    bare = [m for m in state if m.get("switch") is not False and m.get("status") == "connected" and not (m.get("templates") or {}).get("default")]
    out = ["설정의 «상품 페이지에 넣을 내 정보»에 A/S 전화번호를 넣어 주세요"] if bare and "as_phone" in setup_contact(conn, x_user)["missing"] else []
    names = [" ".join(filter(None, (s["label"], s["name"]))) for s in send_shops(conn, x_user) if s["state"] in SHOP_ASK]
    return out + (["설정의 «연결 상태»에서 상점을 보고 [내 상점이 맞아요]를 눌러 주세요: %s" % ", ".join(names)] if names else [])


def _ahead_steps(conn, x_user):
    """보내기 전에 미리 만들 단계 — 정밀과 권장가격을 쓰는 회원만, 요즘 만든 상품이 지금 설정으로 쓰는 단계만(만든 상품이 없으면 보통 단계). 이 도매매 계정에서 이미 준비한 것은 뺀다.
    전송 직전의 확인을 대신하지 않는다 — 그때 다시 읽는다."""
    look = margin_look(conn, x_user)
    if not look["nyang_price"] or not look["own"] or not precise_used(conn, x_user):
        return []
    use, docs = {}, _precise_docs(conn, x_user)
    for r in conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND archived=0 ORDER BY id DESC LIMIT ?", (x_user, AHEAD_LOOK)).fetchall():
        step = _row_step(look, {**dict(r), "sent_markets": ""})["step"]
        use[step] = use.get(step, 0) + 1
    for d in docs:
        step = _precise_step(look, d)["step"]
        use[step] = use.get(step, 0) + 1
    steps = sorted((s for s in use if s.startswith("nyang")), key=lambda s: -use[s])[:len(PRICE_STEPS)] or [step_id({"tier": "t%d" % s}, look) for s in PRICE_STEPS]
    done = _ahead_done(conn, x_user).get((_biz_account(conn, x_user).get("id") or "").lower()) or []
    return [s for s in steps if s not in done]


def send_old_way(conn, x_user):
    """전송도 앞 판 순서 그대로인가 — 템플릿을 싣지 않는다. 정밀을 쓰면 전송 창에 정밀 템플릿이 남을 수 있어 기본도 맞춰 보고 보낸다."""
    return gift_old_way(conn, x_user) and not _precise_docs(conn, x_user)


SEND_FULL = "등록 한도가 차서 이 마켓은 빼고 보냈어요 — 자리를 비운 뒤 다시 보내 주세요"
SEND_FULL_FRESH = 86400        # 초 — 한도 거절 뒤 등록 수를 다시 세지 못했을 때 «찼다»고 보는 시간


def send_room(conn, x_user):
    """남은 등록 자리 {마켓: 수} — 마켓이 한도로 거절해 실제 한도를 아는 곳만. 센 등록 수에 그 뒤 올라간 수를 더해 뺀다. 모르는 마켓은 싣지 않는다(짐작으로 막지 않는다)."""
    row, ts = _cleanup_row(conn, x_user), now()
    limits = _cleanup_limits(row)
    if not limits:
        return {}
    plan, reg = cleanup_plan_from(_json(row["plan_json"])), _json(row["registered_json"]) or {}
    counts, at, biz = _cleanup_counts(reg.get("counts")), int(reg.get("at") or 0), send_biz(conn, x_user)[0]
    went = [_market_dict(_json(r["sent_markets"])) for r in conn.execute("SELECT sent_markets FROM curation_logs WHERE x_user=? AND sent_at>? AND (? IS NULL OR biz_id=?)", (x_user, at, biz, biz)).fetchall()]
    went += [{m: v[0] for m, v in _send_of(d, biz)["markets"].items()} for d in (_precise_docs(conn, x_user) if PRECISE_SHOW else []) if (d.get("sent_at") or 0) > at and _send_of(d, biz)]
    out = {}
    for m, rec in limits.items():
        got = cleanup_learned(limits, m, plan["markets"][m]["limit"], ts)
        if rec.get("full", 0) > at and ts - rec["full"] < SEND_FULL_FRESH:
            out[m] = 0
        elif got and m in counts:
            out[m] = max(0, got[0] - counts[m] - sum(bool(w.get(m)) for w in went))
    return out


def _take_room(room, markets):
    """이 상품을 보낼 때 자리가 없는 마켓 — 나머지 마켓의 자리는 하나씩 쓴다."""
    full = [m for m in markets if room.get(m) == 0]
    for m in markets:
        if room.get(m):
            room[m] -= 1
    return full


def send_first(conn, x_user, rows):
    """전송 대기에서 지금 보낼 한 묶음 → (행들, 묶음 번호). 템플릿이 준비된 묶음부터, 같으면 오래 기다린 것부터.
    묶음 번호 = 단계 + 뺄 마켓(마진이 모자람 «단계!쿠팡» · 등록 한도가 참 «단계!쿠팡:full»). 회원이 마켓을 골라 다시 보내는 상품은 한도로 빼지 않는다. 정한 마진이 안 남는 상품은 보내지 않고 까닭을 적어 내린다. 내준 상품에는 단계를 적어 둔다."""
    look, room, groups = margin_look(conn, x_user), send_room(conn, x_user), {}
    for r in rows:
        got = _row_step(look, r)
        if not got["step"]:
            conn.execute("UPDATE curation_logs SET send_state=CASE WHEN sent=1 THEN 'partial' ELSE 'failed' END, send_note=?, send_act_at=?, updated_at=? WHERE id=?", (got["why"], now(), now(), r["id"]))
            continue
        full = [] if _json(r["send_markets"]) else _take_room(room, [m for m in room if m not in got["skip"]])
        groups.setdefault("!".join([got["step"]] + got["skip"] + [m + ":full" for m in full]), []).append(r)
    gid = next((g for g in groups if send_basic_view(conn, x_user, g)["ready"]), next(iter(groups), "basic"))
    conn.executemany("UPDATE curation_logs SET price_step=? WHERE id=?", [(gid.split("!")[0], r["id"]) for r in groups.get(gid, [])])
    conn.commit()
    return groups.get(gid, []), gid


def _send_report(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("send_tpl:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {"at": 0, "groups": {}}


# ---------- 상점 대조 ----------
# 그 도매매 계정에 이어진 상점은 회원이 직접 넣은 것이라 내 상점으로 본다. 다른 사업자의 상점으로 이미 알거나 냥허브 값과 다를 때만 멈추고 묻는다
SHOP_ASK = ("check", "other")


def _shop_oks(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("shop_ok:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {}


def send_shops(conn, x_user):
    """마지막으로 읽은 스피드고 상점 [{market, label, name, state, fp}] · state = same · mine(어긋나는 것 없음) · ok(회원이 확인함) · check(냥허브 값과 다르거나 못 물어봄) · other(다른 사업자의 상점)."""
    got, oks = _send_report(conn, x_user).get("shops") or {}, _shop_oks(conn, x_user)
    return [{"market": k, "label": SEND_LABELS[k], "name": got[k]["name"], "fp": got[k]["fp"], "state": "ok" if got[k]["match"] in SHOP_ASK and got[k]["fp"] in oks.get(k, []) else got[k]["match"]}
            for k in SEND_LABELS if k in got]


def _shop_why(shop):
    """이 마켓의 상점 때문에 정밀을 못 보내는 까닭 | ''."""
    if not shop:
        return "어느 상점으로 가는지 아직 확인하지 않았어요"
    if shop["state"] == "other":
        return "다른 사업자의 상점이 연결돼 있어요. 내 상점이 맞는지 확인해 주세요"
    return "내 상점이 맞는지 확인해 주세요" if shop["state"] == "check" else ""


def _shop_rows(conn, x_user, raw):
    """prepare 출력의 shops 에서 아는 것만. 모르는 모양은 버린다 — 버린 마켓은 «확인 안 됨»이 된다. 앞서 다른 도매매 계정에서 본 상점이면 냥허브가 몰라도 other."""
    fp_ok = lambda v: isinstance(v, str) and bool(SHOP_FP_RE.match(v))
    rows = {k: v for k, v in (raw if isinstance(raw, dict) else {}).items()
            if k in SEND_LABELS and isinstance(v, dict) and v.get("match") in ("same", "mine", "many") + SHOP_ASK and fp_ok(v.get("fp"))}      # many = 앞 판 스크립트
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("shop_seen:" + x_user,)).fetchone()
    seen, me, out = (_json(row["v"]) if row else None) or {}, _mark16((_biz_account(conn, x_user).get("id") or "").lower()), {}
    for k, v in rows.items():
        match, ids = "check" if v["match"] == "many" else v["match"], [i for i in v["ids"][:9] if fp_ok(i)] if isinstance(v.get("ids"), list) else []
        if match == "mine" and any(seen.get(i, me) != me for i in ids):
            match = "other"
        if match in ("same", "mine"):
            seen.update({i: me for i in ids})
        out[k] = {"match": match, "name": _label(v.get("name"), 100), "fp": v["fp"]}
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("shop_seen:" + x_user, json.dumps(dict(list(seen.items())[-SHOP_SEEN:])), now()))
    return out


def _mark16(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@app.post("/api/biz/shop-ok")
def shop_ok():
    """{market, fp} — [내 상점이 맞아요]. 회원만 누른다. 화면에 보인 그 상점(fp)이 지금도 그대로일 때만 적는다."""
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user or via_token:
            return jsonify(ok=False, code="FORBIDDEN", error="화면에서 직접 눌러 주세요."), 403
        data = request.get_json(silent=True)
        data = data if isinstance(data, dict) else {}
        shop = next((s for s in send_shops(conn, x_user) if s["market"] == data.get("market") and s["fp"] == data.get("fp")), None)
        if not shop:
            return jsonify(ok=False, code="SHOP_CHANGED", error="연결된 상점이 바뀌었어요. 채팅에 «템플릿 다시 확인해 줘»라고 해 주세요."), 409
        if shop["state"] in SHOP_ASK:
            oks = _shop_oks(conn, x_user)
            oks[shop["market"]] = (oks.get(shop["market"], []) + [shop["fp"]])[-SHOP_KEEP:]
            conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("shop_ok:" + x_user, json.dumps(oks), now()))
            conn.commit()
        return jsonify(ok=True, shops=send_shops(conn, x_user))
    finally:
        conn.close()


def _send_markets(report, group_id):
    """그 묶음의 마켓별 템플릿 [{market, label, state, title, why, make}] · make = 회원이 스피드고에서 직접 만들어야 한다 — 꺼 둔 마켓은 뺀다."""
    got = report["groups"].get(group_id) or {}
    return [{"market": k, "label": SEND_LABELS[k], "state": got[k]["status"], "title": got[k].get("title", ""), "why": SEND_WHY.get(got[k].get("reason"), "") if got[k]["status"] not in SEND_READY else "",
             "make": got[k].get("reason") == "coupang_identity_unknown"}
            for k in SEND_LABELS if k in got and got[k]["status"] != "off"]


def _send_window(report, group_id, markets):
    """전송 창과 맞춰 볼 값 — scripts/speedgo_templates.py window·check 의 입력."""
    got = report["groups"].get(group_id) or {}
    return {"kind": group_id.split("-")[0], "id": group_id, "markets": {k: {n: got[k].get(n) for n in ("title", "rate", "add_price", "discount", "free")} for k in markets}}


def _send_age(report, gid):
    """이 묶음을 확인한 지 몇 초 — 다른 묶음만 새로 확인했다고 이 묶음까지 새것으로 치지 않는다."""
    return now() - (report.get("when") or {}).get(gid, report["at"])


def _send_split(report, rows, shops, gid="basic"):
    """이 묶음의 마켓을 (보낼 마켓, 빼고 보낼 마켓 [{…, why}], 아예 못 보내는 까닭 | '') 으로. shops = send_shops.
    준비가 안 된 마켓 하나 때문에 나머지를 멈추지 않는다 — 그 마켓은 까닭과 함께 남아 나중에 거기만 다시 보낼 수 있다."""
    if not rows:
        return [], [], "템플릿을 아직 확인하지 않았어요"
    by = {s["market"]: s for s in shops}
    said = [dict(m, why=(m["why"] or "템플릿이 아직 없어요") if m["state"] not in SEND_READY else _shop_why(by.get(m["market"]))) for m in rows]
    good, held = [m for m in said if not m["why"]], [m for m in said if m["why"]]
    stale = _send_age(report, gid) >= SEND_TPL_FRESH
    return good, held, "%s — %s" % (held[0]["label"], held[0]["why"]) if not good else "템플릿을 다시 확인해야 해요" if stale else ""


# ---------- 정밀 묶음 ----------
def _send_of(doc, biz):
    return (doc.get("sends") or {}).get(biz)


SEND_OUT, SEND_THIN = "이번에는 빼고 보냈어요", "정한 마진이 안 남아 이 마켓은 빼고 보냈어요"


def _send_left_out(doc, market, why):
    """보내 보고 안 된 것이 아니라 처음부터 뺀 마켓인가 — 화면이 «실패»로 세지 않는다."""
    return why in (SEND_OUT, SEND_THIN) or market in (doc.get("bar") or {})


def _send_state(send):
    """상품 하나의 전송 상태: wait · sending · unknown(결과를 못 받음) · sent · partial · failed."""
    if not send:
        return "wait"
    if send.get("at"):
        return "sending" if now() - send["at"] < SEND_LOST else "unknown"
    good = [v[0] for v in send["markets"].values()]
    return "failed" if not any(good) else "sent" if all(good) else "partial"


# ---------- 전송 뒤 — 스피드고로 못 보내는 것: 스마트스토어 속성, 쿠팡 윙 속성. 쇼츠는 판매 페이지에 올리지 않는다(12-28) ----------
FILL_BOX = {"smartstore": "fill", "coupang": "fill_cp"}      # 상품의 전송 기록에서 마켓마다 적는 칸
FILL_TRIES = 3                 # 끊기거나 쿠팡 심사를 기다리느라 저절로 다시 하는 횟수 — 넘으면 «확인 필요»
FILL_LONG = 3600               # 초 — 쿠팡 창구가 심사 중이라고 하는 상품을 이만큼 지켜본다(횟수로 세지 않는다)
FILL_WAIT = 30 * 60            # 초 — 쿠팡이 아직 심사 중이라 못 고칠 때 다시 보기까지


def _fill_what(doc, market="smartstore"):
    """판매자센터에서 넣을 것 {attrs, shorts} | None — 적어 둔 속성이 없으면 할 일이 없다. shorts 는 바로 앞 판 스크립트가 읽는 빈칸."""
    attrs = [r for r in doc["attrs"].get("rows") or [] if r["market"] == market] if doc["attrs"].get("state") == "ready" else []
    return {"attrs": attrs, "shorts": ""} if attrs else None


def _fill_state(send, market="smartstore"):
    """want 넣을 차례 · doing 넣는 중 · done 다 넣음 · check 확인 필요 · '' 해당 없음.
    오래 끊긴 것은 다시 넣을 차례가 된다 — 이미 들어간 값은 두고 빈 것만 넣으므로 다시 해도 같다. 되풀이해 끊기면 회원에게 남긴다."""
    fill = (send or {}).get(FILL_BOX[market]) or {}
    if fill.get("state") == "doing" and now() - fill["at"] > SEND_LOST:
        return "want" if fill.get("tries", 0) < FILL_TRIES else "check"
    if market == "smartstore" and fill.get("state") == "check" and not fill.get("v") and re.search("쇼츠|영상", fill.get("why") or ""):      # 0.1.25 까지(v 가 없다) — 쇼츠를 못 올려 멈춘 것. 이제 올리지 않으니 속성이 들어갔으면 끝, 아니면 속성만 넣는다
        return "done" if "attrs" in fill else "want"
    return fill.get("state", "")


def _fill_all(send):
    """가공내역에 보일 한 줄 (상태, 까닭) — 가장 급한 마켓 것."""
    seen = {m: _fill_state(send, m) for m in FILL_BOX}
    state = next((s for s in ("check", "doing", "want", "done") if s in seen.values()), "")
    said = {m: send[FILL_BOX[m]].get("why") or "속성이 들어갔는지 확인해 주세요" for m, s in seen.items() if s == "check"}
    return state, " · ".join(w if w.startswith(SEND_LABELS[m]) else "%s %s" % (SEND_LABELS[m], w) for m, w in said.items())


@app.route("/api/precise/fill", methods=["GET", "POST"])
def precise_fill():
    """그 마켓에 실제로 간 우리 상품에만. market = smartstore(처음 값)·coupang. GET → {items:[{item_no, name, market, state}]} · POST {item_no, market, start:true, resume?} → 넣을 값(gate = 쿠팡 창구를 아는 앱 · resume = 넣다 끊긴 쿠팡을 이어서) · {item_no, market, product_no, attrs:[넣은 이름], skip:{이름: 까닭}, shorts:bool} 다시 읽어 확인한 결과
    · {item_no, market, later:true, wait:초} 마켓이 아직 심사 중이라 나중에(wait 가 없으면 30분) · {item_no, market, why} 못 넣음(피클만) · {item_no, again:true} 회원이 [다시 넣기] — 확인이 필요한 마켓 모두(market 을 주면 그것만, 피클이 부르면 비운 칸이 남은 «끝남»도)."""
    def write(conn, x_user, via_token, data):
        biz = send_biz(conn, x_user)[0]
        docs = {d["item_no"]: d for d in _precise_docs(conn, x_user) if _fill_all(_send_of(d, biz))[0]}
        name = lambda d: d["naming"].get("name") or d.get("name") or d["title"]
        if request.method == "GET":
            return jsonify(ok=True, items=[{"item_no": n, "name": name(d), "market": m, "state": _fill_state(_send_of(d, biz), m)} for n, d in docs.items() for m in FILL_BOX if _fill_state(_send_of(d, biz), m)])
        doc, market = docs.get(_item_no(data.get("item_no"))), data.get("market") or "smartstore"
        if data.get("again") is True:
            sent = _send_of(doc, biz) if doc else {}
            left = lambda m: {r["name"] for r in (_fill_what(doc, m) or {"attrs": []})["attrs"]} - set((sent.get(FILL_BOX[m]) or {}).get("attrs") or [])      # 적어 둔 값 가운데 안 들어간 것
            stuck = [m for m in FILL_BOX if doc and data.get("market") in (None, m) and (_fill_state(sent, m) == "check" or via_token and data.get("market") == m and _fill_state(sent, m) == "done" and left(m))]      # «끝남»은 피클이 마켓을 짚어 부를 때만 — 까닭을 적고 비운 칸을 뒤에 넣는다
            if not stuck:
                return _precise_bad("다시 넣을 것이 없어요.", "NOT_NOW", 409)
            for m in stuck:
                _send_of(doc, biz)[FILL_BOX[m]].update(state="want", why="", next=0, tries=0, since=0)
            _precise_put(conn, x_user, doc)
            return jsonify(ok=True, item_no=doc["item_no"], state="want", name=name(doc))
        if not via_token:
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        what = (_fill_what(doc, market) or {"attrs": [], "shorts": ""}) if doc and market in FILL_BOX and _fill_state(_send_of(doc, biz), market) else None      # 앞 판에서 쇼츠만 남은 것 — 빈 목록을 받아 바로 닫는다
        if not what:
            return _precise_bad("그 마켓에 보낸 상품이 아니거나 넣을 것이 없습니다.", "NOT_NOW", 409)
        fill, state = _send_of(doc, biz)[FILL_BOX[market]], _fill_state(_send_of(doc, biz), market)
        if data.get("start") is True:
            if state == "doing" and market == "coupang" and data.get("resume") is True:      # 넣다가 끊긴 것을 이어서 — 쿠팡은 먼저 읽고 빈칸만 넣으므로 다시 해도 같다. 시각은 그대로 — 되풀이해 끊기면 SEND_LOST 뒤 횟수를 세어 끝난다
                pass
            elif state != "want":
                return _precise_bad("지금 넣을 차례가 아닙니다.", "NOT_NOW", 409)
            else:
                fill.update(state="doing", at=now(), why="", tries=fill.get("tries", 0) + 1)
        elif state != "doing":
            return _precise_bad("start 를 먼저 부르세요.", "NOT_NOW", 409)
        elif data.get("later") is True:
            wait, over = FILL_WAIT, fill.get("tries", 0) >= FILL_TRIES
            if type(data.get("wait")) is int and 60 <= data["wait"] <= FILL_WAIT:      # 쿠팡 창구가 알려 준 만큼 — 길어질수록 뜸하게
                since = fill.get("since") or now()
                fill.update(since=since, tries=max(0, fill.get("tries", 1) - 1))
                wait, over = min(FILL_WAIT, max(data["wait"], now() - since)), now() - since >= FILL_LONG
            fill.update(state="check" if over else "want", next=now() + wait, why="심사가 길어져 속성이 들어갔는지 확인하지 못했어요" if over else "")
        elif data.get("why"):
            fill.update(state="check", v=2, why=_label(_no_private(data["why"]), 80) or "넣지 못했어요")
        else:
            put, skip = data.get("attrs") if isinstance(data.get("attrs"), list) else [], data.get("skip") if isinstance(data.get("skip"), dict) else {}
            left = [r["name"] for r in what["attrs"] if r["name"] not in put and r["name"] not in skip]
            if not re.fullmatch(r"\d{6,14}", str(data.get("product_no") or "")) or left:
                return _precise_bad("product_no(마켓 상품번호)와 속성마다 넣었는지(attrs)·못 넣은 까닭(skip)이 필요합니다: " + ", ".join(left))
            fill.update(state="done", why="", product_no=str(data["product_no"]), attrs=[n for n in put if isinstance(n, str)][:60],
                        skip={_label(k, 40): _label(v, 60) for k, v in list(skip.items())[:60]})
        _precise_put(conn, x_user, doc)
        return jsonify(ok=True, item_no=doc["item_no"], state=fill["state"], name=name(doc), **(dict(what, gate=market == "coupang") if data.get("start") is True else {}))
    return _precise_open(write)


FORM_KEEP = 60 * 86400          # 초 — 카테고리마다 받아 둔 마켓 속성 양식을 다시 쓰는 기간
FORM_CATS, FORM_ROWS, FORM_VALUES = 200, 30, 60


def _form_rows(raw):
    """속성 양식 [[이름, 'one'·'many'·'range', [고를 값…], 줄여서 뺀 값의 수]] — 빈 목록은 «칸이 없는 카테고리». 모르는 모양이면 None."""
    if not isinstance(raw, list) or len(raw) > FORM_ROWS:
        return None
    out = []
    for r in raw:
        if not (isinstance(r, list) and len(r) == 4 and isinstance(r[0], str) and r[0].strip() and r[1] in ("one", "many", "range") and isinstance(r[2], list) and all(isinstance(v, str) for v in r[2])):
            return None
        out.append([_label(r[0], 60), r[1], [_label(v, 60) for v in r[2][:FORM_VALUES]], max(0, _int_or_none(r[3]) or 0) + max(0, len(r[2]) - FORM_VALUES)])
    return out


@app.route("/api/precise/form", methods=["GET", "POST"])
def precise_form():
    """스마트스토어 속성 양식을 카테고리마다 한 번 받아 둔다(피클만 올린다). GET ?cats=번호,번호 → {forms:{번호: 양식}} 두 달 안의 것만 · POST {cat, rows}."""
    def write(conn, x_user, via_token, data):
        kept = {c: v for c, v in (_json(_precise_note(conn, x_user, "forms")) or {}).items() if now() - v["at"] < FORM_KEEP}
        if request.method == "GET":
            return jsonify(ok=True, forms={c: kept[c]["rows"] for c in (request.args.get("cats") or "").split(",")[:20] if c in kept})
        if not via_token:
            return _precise_bad("피클만 올릴 수 있습니다.", "FORBIDDEN", 403)
        cat, rows = str(data.get("cat") or ""), _form_rows(data.get("rows"))
        if not re.fullmatch(r"\d{4,12}", cat) or rows is None:
            return _precise_bad("cat(카테고리 번호)과 rows(속성 양식)가 필요합니다.")
        kept.pop(cat, None)
        kept[cat] = {"at": now(), "rows": rows}
        _precise_note(conn, x_user, "forms", json.dumps(dict(list(kept.items())[-FORM_CATS:]), ensure_ascii=False))
        return jsonify(ok=True, cat=cat, count=len(rows))
    return _precise_open(write)


@app.post("/api/precise/bar")
def precise_bar_market():
    """{item_no, market, why} — 이 상품은 그 마켓에 보내지 않는다(꼭 필요한 값을 자료에서 못 찾았을 때, 피클만). why 가 비면 푼다. 나머지 마켓은 그대로 간다."""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no")) and d["go"]), None)
        if not doc or data.get("market") not in SEND_LABELS:
            return _precise_bad("보낼 상품이나 마켓이 아닙니다.", "NOT_FOUND", 404)
        bar, why = {k: v for k, v in (doc.get("bar") or {}).items() if k != data["market"]}, _label(_no_private(data.get("why") or ""), 80)
        _precise_put(conn, x_user, dict(doc, bar={**bar, **({data["market"]: why} if why else {})}))
        return jsonify(ok=True)
    return _precise_open(write)


def _send_auto(conn, x_user):
    """자동 전송을 켰나 — 꺼져 있으면 회원이 [보내기]를 누른 상품만 보낸다."""
    return bool(_settings_values(_settings_row(conn, x_user))["auto_send"])


def _send_groups(conn, x_user, docs=None):
    """보낼 준비가 된 정밀 상품을 템플릿별로 묶는다. 한 번 보낸 상품은 그때의 템플릿 묶음에 남는다."""
    look, prefs, report = _precise_look(conn, x_user), _precise_prefs(conn, x_user), _send_report(conn, x_user)
    biz, shops, out, auto = send_biz(conn, x_user)[0], send_shops(conn, x_user), {}, _send_auto(conn, x_user)
    for d in docs if docs is not None else _precise_docs(conn, x_user):
        if not d["go"] or _precise_stage(d, prefs) != "ok":
            continue
        send = _send_of(d, biz)
        got = _precise_step(look, d, (send or {}).get("step", ""))
        gid = got["step"] or "none"
        tpl = step_want(gid, "smartstore") if gid.startswith("nyang") else dict(look["basic"], title="")
        g = out.setdefault(gid, {"id": gid, "kind": gid.split("-")[0], **{k: tpl[k] for k in ("title", "rate", "add_price", "discount")}, "items": []})
        g["items"].append({"skip": got["skip"], "only": d.get("only") or [], "item_no": d["item_no"], "title": _text(d["title"], 60), "state": _send_state(send), "ask": bool(d.get("ask") or auto and _send_state(send) == "wait"), "saved": (d.get("saved") or {}).get(biz) == _precise_key(d), "ship": look["ships"].get(d["item_no"]),
                           "markets": [{"market": k, "label": SEND_LABELS[k], "ok": v[0], "why": v[1], **({"price": send["prices"][k]} if k in send.get("prices", {}) else {})} for k, v in ((k, (send or {}).get("markets", {}).get(k)) for k in SEND_LABELS) if v],
                           "auto": d.get("auto") or 0, "fill": _fill_state(send), "fill_cp": _fill_state(send, "coupang"), "fill_next": (((send or {}).get("fill_cp") or {}).get("next") or 0) if _fill_state(send, "coupang") == "want" else 0, "why": got["why"] or (send or {}).get("why", "")})
    for g in out.values():
        g["markets"], g["held"], g["why"] = _send_split(report, _send_markets(report, g["id"]), shops, g["id"])
        if g["id"] == "none":
            g["why"] = "정한 마진이 안 남는 상품이에요"
        g["ready"] = not g["why"]
    return sorted(out.values(), key=lambda g: (g["kind"] != "nyang", -g["rate"]))


def _send_now(conn, x_user):
    """지금 정밀 상품을 보내는 중인가."""
    biz = send_biz(conn, x_user)[0] if PRECISE_SHOW else None
    return PRECISE_SHOW and any(_send_state(_send_of(d, biz)) == "sending" for d in _precise_docs(conn, x_user))


@app.get("/api/precise/templates")
def send_templates():
    """전송 템플릿 준비에 쓸 값 {plan:{groups, contact}} — scripts/speedgo_templates.py prepare 의 입력 그대로. 기본과, 지금 보내 달라고 한 상품(기본·정밀)이 있는 단계만 — 이미 보냈거나 회원이 아직 [보내기]를 누르지 않은 묶음은 뺀다.
    all=1 이면 정밀 상품이 있는 단계 모두."""
    def read(conn, x_user, via_token, data):
        row = _setup_row(conn, x_user)
        plan = {g["id"]: g for g in _nyang_plan(conn, x_user) + _step_plan(g["id"] for g in _send_groups(conn, x_user) if g["kind"] == "nyang" and (request.args.get("all") == "1" or any(i["ask"] and i["state"] in ("wait", "failed", "partial") for i in g["items"])))}
        contact = setup_contact(conn, x_user)
        return jsonify(ok=True, plan={"groups": [{"id": "basic", "kind": "basic", "markets": _send_basic_want(conn, x_user)}, *plan.values()],
                                      "contact": {k: contact[k] for k in SETUP_CONTACT_KEYS}})
    return _precise_open(read)


@app.get("/api/curation/template")
def send_basic_template():
    """기본 전송의 템플릿 준비 값 — 정밀이 잠긴 기기에서도 쓴다. 모양은 api/precise/templates 와 같고 묶음은 기본과 지금 보낼 상품이 있는 단계."""
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        ahead = request.args.get("ahead") == "1"
        steps = _ahead_steps(conn, x_user) if ahead else []
        if ahead and (not steps or precise_send_open(conn, x_user)):      # 정밀 전송이 잠긴 동안에는 템플릿도 미리 만들지 않는다
            return jsonify(ok=True, ahead=0, look=precise_used(conn, x_user), todo=send_todo(conn, x_user))
        row = _setup_row(conn, x_user)
        contact = setup_contact(conn, x_user)
        return jsonify(ok=True, ahead=len(steps), plan={"groups": [{"id": "basic", "kind": "basic", "markets": _send_basic_want(conn, x_user)}, *(_step_plan(steps) if ahead else _nyang_plan(conn, x_user))], "contact": {k: contact[k] for k in SETUP_CONTACT_KEYS}})
    finally:
        conn.close()


def _send_tpl_row(raw):
    if not isinstance(raw, dict) or raw.get("status") not in SEND_TPL_STATES:
        return None
    out = {"status": raw["status"], "title": _label(raw.get("title"), 80), "reason": raw["reason"] if isinstance(raw.get("reason"), str) and SETUP_REASON_RE.match(raw["reason"]) else "",
           "rate": _setup_float(raw.get("rate")), "add_price": _int_or_none(raw.get("add_price")), "discount": _int_or_none(raw.get("discount")), "free": raw["free"] if isinstance(raw.get("free"), bool) else None}
    if out["status"] in SEND_READY and (not out["title"] or None in (out["rate"], out["add_price"], out["discount"])):
        out.update(status="needs_ai", reason="save_unverified")          # 값을 모르는 템플릿은 있는 것이 아니다
    return out


@app.post("/api/curation/template")
def send_template_report():
    """{groups:{묶음:{마켓:{status, title, rate, add_price, discount, reason}}}, shops:{마켓:{match, name, fp}}, dry_run} — prepare 출력 그대로(피클만). 온 묶음만 바꾼다. 상점은 온 것으로 통째로 바꾼다."""
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user or not via_token:
            return jsonify(ok=False, code="FORBIDDEN", error="피클만 올릴 수 있습니다."), 403
        data = request.get_json(silent=True)
        groups = data.get("groups") if isinstance(data, dict) else None
        if not isinstance(groups, dict) or not (0 if data.get("ahead") is True else 1) <= len(groups) <= SEND_GROUPS or not all(isinstance(g, dict) and (k == "basic" or STEP_RE.match(str(k))) for k, g in groups.items()):
            return jsonify(ok=False, code="BAD_REQUEST", error="speedgo_templates.py prepare 의 출력을 그대로 보내 주세요."), 400
        kept = _send_report(conn, x_user)
        if now() - kept["at"] >= SEND_TPL_FRESH:
            kept.update(groups={}, when={})                 # 낡은 확인을 새 시각으로 되살리지 않는다
        for gid, rows in groups.items():
            kept["groups"][gid] = {k: v for k, v in ((k, _send_tpl_row(rows.get(k))) for k in SEND_LABELS) if v}
            for k, v in kept["groups"][gid].items():        # 우리 묶음은 배수·무료배송까지 이 묶음 것이어야 있는 것으로 친다
                want = step_want(gid, k) if gid != "basic" else None
                if want and v["status"] in SEND_READY and (any(v[n] != want[n] for n in ("rate", "add_price", "discount")) or v["free"] is not True or not v["title"].startswith(SEND_OURS)):
                    v.update(status="needs_ai", reason="save_unverified")
        kept.update(at=now() if groups else kept["at"], when={**{g: (kept.get("when") or {}).get(g, kept["at"]) for g in kept["groups"]}, **dict.fromkeys(groups, now())}, shops=_shop_rows(conn, x_user, data.get("shops")))
        if data.get("ahead") is True:                       # 못 만든 마켓이 있어도 다시 권하지 않는다 — 까닭은 보낼 때 다시 보인다
            who, done = (_biz_account(conn, x_user).get("id") or "").lower(), _ahead_done(conn, x_user)
            done[who] = list(dict.fromkeys((done.get(who) or []) + [g for g in groups if g != "basic"]))[-60:]
            conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("tpl_ahead:" + x_user, json.dumps(done), now()))
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("send_tpl:" + x_user, json.dumps(kept, ensure_ascii=False), now()))
        conn.commit()
        return jsonify(ok=True, groups={gid: _send_held(conn, x_user, kept, gid) for gid in groups}, todo=send_todo(conn, x_user))
    finally:
        conn.close()


def _basic_markets(conn, x_user, report, gid="basic"):
    """기본 묶음의 마켓 — 다른 사업자의 상점이 이어졌는데 확인받지 않은 마켓은 템플릿이 있어도 보내지 않는 것으로 친다. 확인이 안 된 상점(check)은 막지 않는다 — 화면이 이름을 보여 주고 묻는다."""
    other = {s["market"]: _shop_why(s) for s in send_shops(conn, x_user) if s["state"] == "other"}
    return [dict(m, state="other_shop", why=other[m["market"]]) if m["market"] in other else m for m in _send_markets(report, gid)]


def _send_held(conn, x_user, report, gid="basic"):
    """기본 묶음에서 못 보내는 첫 마켓과 까닭 | ''."""
    rows = _basic_markets(conn, x_user, report, gid)
    _, held, why = _send_split(report, rows, [{"market": m["market"], "state": "same"} for m in rows], gid)
    return "%s — %s" % (held[0]["label"], held[0]["why"]) if held else why


def send_basic_view(conn, x_user, gid="basic"):
    """기본 전송 때 고를 템플릿 — {ready, group, held:[{market, label, why}]}. 템플릿이 없거나 상점이 다르거나 마진이 모자라거나 등록 한도가 찬 마켓만 빼고 나머지는 보낸다(그 마켓은 실패로 보고한다)."""
    gid, *cut = gid.split("!")
    low = {c.split(":")[0]: SEND_FULL if ":" in c else "정한 마진이 안 남아 이 마켓은 빼고 보내요" for c in cut}
    report = _send_report(conn, x_user)
    rows = [dict(m, state="cut", why=low[m["market"]]) if m["market"] in low else m for m in _basic_markets(conn, x_user, report, gid)]
    good = [m["market"] for m in rows if m["state"] in SEND_READY]
    fresh = _send_age(report, gid) < SEND_TPL_FRESH
    return {"ready": bool(good) and fresh, "group": _send_window(report, gid, good) if fresh else None,
            "held": [{k: m[k] for k in ("market", "label", "why")} for m in rows if m["state"] not in SEND_READY]}


def precise_send_open(conn, x_user):
    """정밀 상품을 지금 마켓에 보내도 되나 → 막는 글 | ''. 냥허브가 한 번에 끄고 켜는 스위치라 저장해 둔 값을 쓰지 않고 그때마다 새로 묻는다. 못 읽어도 보내지 않는다."""
    if PRECISE_LOCK.get("market"):
        return "아직 보낼 수 없어요. " + PRECISE_LOCK["market"]
    row = get_user(conn, x_user)
    res = upstream("auth_whoami", token=row["app_token"], deadline=time.time() + REQ_BUDGET) if row is not None and row["app_token"] else {}
    if not res.get("success"):
        return "지금 보내도 되는지 냥허브에 확인하지 못했어요. 잠시 뒤 다시 해 주세요. 만든 상품은 그대로 있어요."
    features = res.get("features") if isinstance(res.get("features"), dict) else {}
    return "" if features.get("precise_send") is True else "정밀 상품 보내기를 잠시 멈췄어요. 만든 상품은 «보내기 전»에 그대로 있어요."


@app.post("/api/precise/send-ok")
def precise_send_ok():
    """피클이 전송 단추를 누르기 직전에 한 번 더 묻는다."""
    def ask(conn, x_user, via_token, data):
        why = precise_send_open(conn, x_user)
        return _precise_bad(why, "LOCKED", 409) if why else jsonify(ok=True)
    return _precise_open(ask, lock=False)


@app.post("/api/precise/send")
def precise_send():
    """{id, item_nos?, without?:[마켓]} — 묶음 하나를 보내기 시작한다(피클만) → {batches:[{item_nos, group}], held:[{label, why}] 빼고 보내는 마켓, recheck:[..]}. item_nos 를 주면 그 상품만, without 은 이번에 보내지 않을 마켓.
    이미 간 마켓은 뺀다. 그래서 상품마다 남은 마켓이 다르면 batches 가 나뉜다. recheck = 앞서 보냈는데 결과를 못 받은 상품 — 스피드고 전송 목록을 보고 결과부터 올린다."""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 보낼 수 있습니다.", "FORBIDDEN", 403)
        why = precise_send_open(conn, x_user)
        if why:
            return _precise_bad(why, "LOCKED", 409)
        biz, why = send_biz(conn, x_user)
        if not biz:                                         # 누구 스피드고로 보내는지 모르면 기록도 전송도 하지 않는다
            return _precise_bad(why or "도매매 계정과 사업자를 아직 맞추지 않았어요 — 스피드고 점검을 먼저 해 주세요.", "NO_BIZ", 409)
        docs = _precise_docs(conn, x_user)
        if send_moving(conn, x_user) or _send_now(conn, x_user):
            return _precise_bad("다른 전송이 끝난 다음에 보낼 수 있어요.", "SENDING", 409)
        g = next((g for g in _send_groups(conn, x_user, docs) if g["id"] == data.get("id")), None)
        if not g:
            return _precise_bad("보낼 묶음이 아니에요.", "NOT_FOUND", 404)
        if not g["ready"]:
            return _precise_bad(g["why"], "NO_TEMPLATE", 409)
        only = data.get("item_nos")
        if only is not None and not (isinstance(only, list) and only and set(map(str, only)) <= {i["item_no"] for i in g["items"]}):
            return _precise_bad("이 묶음에 없는 상품이에요.", "NOT_FOUND", 404)
        without = data.get("without") or []
        if not isinstance(without, list) or not all(isinstance(m, str) and m in SEND_LABELS for m in without):      # 못 알아들은 마켓을 그냥 보내지 않는다
            return _precise_bad("빼고 보낼 마켓을 읽지 못했습니다: %s 중에서." % "·".join(SEND_LABELS))
        g["held"] += [{**m, "why": SEND_OUT} for m in g["markets"] if m["market"] in without]
        report, on, batches, recheck, unsaved = _send_report(conn, x_user), [m["market"] for m in g["markets"] if m["market"] not in without], {}, [], []
        cut = []
        room = send_room(conn, x_user)
        for d in docs:
            item = next((i for i in g["items"] if i["item_no"] == d["item_no"]), None)
            if not item or not item["ask"] or only and d["item_no"] not in map(str, only):      # 회원이 아직 보내라고 하지 않았다
                continue
            if item["state"] == "unknown":
                recheck.append(d["item_no"])
                continue
            old = dict(_send_of(d, biz) or {"markets": {}}, step=g["id"])
            old["markets"] = {**old["markets"], **{m: [False, SEND_THIN] for m in item["skip"] if m in on and not (old["markets"].get(m) or [False])[0]},
                              **{m: [False, why] for m, why in (d.get("bar") or {}).items() if m in on and not (old["markets"].get(m) or [False])[0]},
                              **{m["market"]: [False, m["why"]] for m in g["held"] if not (old["markets"].get(m["market"]) or [False])[0]}}
            left = [m for m in on if m not in item["skip"] and m not in (d.get("bar") or {}) and not (old["markets"].get(m) or [False])[0] and (not d.get("only") or m in d["only"])]
            if left and item["saved"] and not d.get("only") and item["state"] == "wait":      # 처음 보내는 상품만 — 다시 보내기는 회원이 자리를 비우고 눌렀을 수 있다
                full = _take_room(room, left)
                old["markets"].update({m: [False, SEND_FULL] for m in full})
                left = [m for m in left if m not in full]
                cut += [m for m in full if m not in cut]
            if not left and without and not (set(d.get("bar") or {}) | set(item["skip"])) & set(on):      # 남은 마켓까지 빼기로 한 상품이면 까닭을 적고 끝낸다. 이번에만 빼고 보내는 것이라 부탁은 그대로 둔다
                continue
            if not left:                                    # 보낼 마켓이 하나도 없다 — 까닭만 적고 부탁은 거둔다(두면 같은 묶음을 끝없이 다시 낸다)
                d.setdefault("sends", {})[biz] = {**old, "at": 0, "why": ""}
                _precise_put(conn, x_user, dict(d, ask=False, only=[]))
                continue
            if not item["saved"]:                           # 마이박스에 정밀로 만든 것이 안 들어간 상품 — 보내면 공급사 원본이 나간다
                unsaved.append(d["item_no"])
                continue
            batches.setdefault(tuple(left), []).append(d["item_no"])
            d.setdefault("sends", {})[biz] = {**old, "at": now(), "why": "", "asked": left}
            _precise_put(conn, x_user, d)
        g["held"] += [{**m, "why": SEND_FULL} for m in g["markets"] if m["market"] in cut]
        return jsonify(ok=True, id=g["id"], held=[{k: m[k] for k in ("market", "label", "why")} for m in g["held"]], recheck=recheck, unsaved=unsaved, batches=[{"item_nos": nos, "group": _send_window(report, g["id"], ms)} for ms, nos in batches.items()])
    return _precise_open(write)


@app.post("/api/curation/supply")
def supply_now():
    """{items:[{item_no, price}]} — 보내기 직전에 스피드고에서 읽은 지금 공급가(기본·정밀 공용, 피클만). 앱이 알던 값과 다르면 고친다 → {changed:[{item_no, before, price}]}.
    판매가·남는 돈·템플릿 단계는 볼 때마다 이 값으로 셈하므로 따로 고칠 것이 없다. 지금 보내는 중인 상품은 두고 간다."""
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not via_token:
            return jsonify(ok=False, code="FORBIDDEN", error="피클만 올릴 수 있습니다."), 403
        rows = data.get("items")
        got = {_item_no(r.get("item_no")): _gift_price(r.get("price")) for r in rows if isinstance(r, dict)} if isinstance(rows, list) and len(rows) <= CURATION_PAGE_MAX else {}
        if not got or not all(no and price for no, price in got.items()):
            return jsonify(ok=False, code="BAD_REQUEST", error="items 에 상품번호와 공급가(1원 이상)를 넣어 주세요."), 400
        conn.execute("BEGIN IMMEDIATE")
        changed, biz = {}, send_biz(conn, x_user)[0]
        for d in _precise_docs(conn, x_user) if PRECISE_SHOW else []:
            price = got.get(d["item_no"])
            if price and price != d["price"] and _send_state(_send_of(d, biz)) != "sending":
                changed[d["item_no"]] = {"item_no": d["item_no"], "before": d["price"], "price": price}
                _precise_put(conn, x_user, dict(d, price=price))
        for no, price in got.items():
            for row in conn.execute("SELECT id, supply_price FROM curation_logs WHERE x_user=? AND item_no=? AND send_state!='sending' AND archived=0", (x_user, no)).fetchall():
                if row["supply_price"] != price:
                    changed.setdefault(no, {"item_no": no, "before": row["supply_price"], "price": price})
                    conn.execute("UPDATE curation_logs SET supply_price=? WHERE id=?", (price, row["id"]))
        conn.commit()
        return jsonify(ok=True, changed=list(changed.values()))
    finally:
        conn.close()


@app.post("/api/precise/ask-send")
def precise_ask_send():
    """{item_nos, fit?} — 회원이 가공내역에서 [보내기]를 눌렀다. 화면에서만 부른다. 안 간 마켓만 다시 간다. fit:true = 그중 다시 보내면 올라갈 만한 마켓만(send_fit)."""
    def write(conn, x_user, via_token, data):
        nos, prefs = data.get("item_nos"), _precise_prefs(conn, x_user)
        if via_token:
            return _precise_bad("화면에서 직접 눌러 주세요.", "FORBIDDEN", 403)
        docs, biz = {d["item_no"]: d for d in _precise_docs(conn, x_user)}, send_biz(conn, x_user)[0]
        if not isinstance(nos, list) or not nos or not all(isinstance(n, str) and n in docs and docs[n]["go"] and _precise_stage(docs[n], prefs) == "ok"
                                                           and _send_state(_send_of(docs[n], biz)) in ("wait", "partial", "failed") for n in nos):
            return _precise_bad("지금 보낼 수 없는 상품이 있어요. 화면을 다시 봐 주세요.", "NOT_NOW", 409)
        rows = {r["item_no"]: r for r in precise_rows(conn, x_user)} if data.get("fit") is True else {}
        fit = {n: send_fit(rows[n]) for n in nos if n in rows}
        nos = [n for n in nos if fit.get(n) != []]             # 먼저 풀어야 하는 마켓만 남은 상품은 그대로 둔다
        for n in nos:
            _precise_put(conn, x_user, dict(docs[n], ask=True, only=[m for m in fit.get(n, []) if m]))
        return jsonify(ok=True, count=len(nos))
    return _precise_open(write)


def precise_rows(conn, x_user):
    """가공내역에 함께 보일 정밀 상품 — 기본 가공 기록(curation_view)과 같은 칸. 맞춤가공에서 아직 확인하지 않은 상품은 넣지 않는다."""
    if not PRECISE_SHOW:
        return []
    prefs, biz, files, out = _precise_prefs(conn, x_user), send_biz(conn, x_user)[0], "api/precise/file/%s/" % _precise_box(x_user), []
    made = {r["item_no"]: r["updated_at"] for r in conn.execute("SELECT item_no, updated_at FROM precise_jobs WHERE x_user=?", (x_user,))}
    groups = {i["item_no"]: (g, i) for g in _send_groups(conn, x_user) for i in g["items"]}
    for d in _precise_docs(conn, x_user):
        stage = _precise_stage(d, prefs)
        if not d["go"] or stage != "ok" and not d.get("listed"):
            continue
        send, (g, i) = _send_of(d, biz) or {}, groups.get(d["item_no"], ({}, {}))
        state, gift = "held" if stage == "look" or stage != "ok" and d.get("hold") else _send_state(send), d["gift"] or {}
        note = d.get("hold") or ("다시 만든 그림을 확인해 주세요" if stage == "look" else "보낸 결과를 받지 못했어요" if state == "unknown" else i.get("why") or "")
        out.append({"id": "p" + d["item_no"], "kind": "precise", "item_no": d["item_no"], "biz_id": biz or "", "supplier_id": d["supplier_id"], "supplier_nick": d["supplier_name"], "seller_name": d["supplier_name"],
                    "before_title": d["title"], "after_title": d["naming"].get("name") or d.get("name") or d["title"], "before_image": (d["thumb"]),
                    "after_image": files + d["photo"]["file"] if d["photo"].get("file") else "" if d.get("lean") else (d["thumb"]),
                    "supply_price": d["price"], "keywords": [], "gift_enabled": bool(gift), "gift_summary": gift.get("title", ""), "gift_item_no": gift.get("item_no", ""), "gift_thumb": gift.get("thumb", ""), "way": d["photo"].get("style"),
                    "sent": state in ("sent", "partial"), "send_state": {"sending": "sending", "sent": "sent", "partial": "partial", "failed": "failed"}.get(state, "queued" if state == "wait" and i.get("ask") else ""),
                    "note": note, "held": state in ("held", "unknown"), "redo": stage not in ("ok", "look"), "missing": [], "shorts": d["shorts"].get("state") == "ready", "fill": _fill_all(send)[0], "fill_why": _fill_all(send)[1],
                    "sent_markets": {m: v[0] for m, v in (send.get("markets") or {}).items()}, "market_notes": {m: v[1] for m, v in (send.get("markets") or {}).items() if not v[0]},
                    "created_at": d.get("go_at") or made[d["item_no"]], "updated_at": made[d["item_no"]]})
    return out


@app.post("/api/precise/sent")
def precise_sent():
    """{item_nos, markets:{마켓:{ok, note, price?}}} 마켓별 결과(price = 스크립트가 전송 목록에서 읽은 판매가) · {item_nos, reason} 보내지 않음(전송 창이 안 맞음). 한 번 간 마켓은 실패로 되돌리지 않는다.
    이미 끝난 상품은 빠졌던 마켓이 뒤늦게 올라간 것(모두 ok)만 받는다 — 앱 밖에서 올라간 것을 모르면 같은 마켓에 또 보낸다.
    fix:true = 끝난 상품의 잘못 적힌 결과를 고친다(precise_run.py fix 가 전송 목록에서 확인한 것만). 실패로도 되돌리고, 부탁해 둔 다시 보내기는 거둔다."""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 결과를 올릴 수 있습니다.", "FORBIDDEN", 403)
        nos, biz = data.get("item_nos"), send_biz(conn, x_user)[0]
        docs = {d["item_no"]: d for d in _precise_docs(conn, x_user)}
        raw = data.get("markets") if isinstance(data.get("markets"), dict) else {}
        got = {k: [v.get("ok") is True, "" if v.get("ok") is True else _label(_no_private(v.get("note")), 80) or "사유를 받지 못했어요"] for k, v in raw.items() if k in SEND_LABELS and isinstance(v, dict)}
        price = {k: raw[k]["price"] for k, v in got.items() if v[0] and type(raw[k].get("price")) is int and 0 < raw[k]["price"] < 10 ** 9}      # 스크립트가 전송 목록에서 읽은 실제 판매가
        late, fix = bool(got) and all(v[0] for v in got.values()), data.get("fix") is True

        def fits(n):
            send = _send_of(docs.get(n) or {}, biz) or {}
            if fix:                                         # 보내는 중인 것은 제 결과로 적는다
                return bool(got) and bool(send.get("markets")) and not send.get("at")
            return send.get("at") or late and all(m in send.get("markets", {}) for m in got)
        if not isinstance(nos, list) or not nos or not all(isinstance(n, str) and fits(n) for n in nos) or not (got or data.get("reason")):
            return _precise_bad("보내는 중인 상품의 결과가 아닙니다 — item_nos 와 markets 나 reason 이 필요합니다.")
        for n in nos:
            send = _send_of(docs[n], biz)
            busy = send.get("at")
            for m in send.pop("asked", []) if got else []:
                if m not in got:                            # 답이 안 온 마켓은 갔다고 하지 않는다
                    send["markets"][m] = send["markets"].get(m) or [False, "결과를 받지 못했어요"]
            for m, v in got.items():
                if fix or not (send["markets"].get(m) or [False])[0]:
                    send["markets"][m] = v
                if fix and not v[0]:
                    send.pop(FILL_BOX.get(m), None)
            if price:                                   # markets 의 [ok, 까닭] 은 그대로 둔다 — 앞 판으로 되돌려도 읽힌다
                send["prices"] = {**send.get("prices", {}), **price}
            if send.get("prices"):                      # 안 올라간 마켓에 판매가를 보이지 않는다
                send["prices"] = {m: v for m, v in send["prices"].items() if (send["markets"].get(m) or [False])[0]}
            send.update(at=0, why="" if got else SEND_WHY.get(data["reason"], "") or _label(data["reason"], 80))
            if busy or fix or _send_state(send) == "sent":
                docs[n].update(ask=False, only=[])          # 다시 보내는 것은 회원이 또 누를 때만
            for m, box in FILL_BOX.items():
                if not data.get("fix") and (got.get(m) or [False])[0] and not send.get(box) and _fill_what(docs[n], m):
                    send[box] = {"state": "want", "why": "", "at": 0}
            if got:
                docs[n]["tell"] = biz                       # 냥허브에 알릴 결과(pay_sync)
                if fix or _send_state(send) == "sent":
                    docs[n]["sent_at"] = now() if _send_state(send) == "sent" else 0
            _precise_put(conn, x_user, docs[n])
        cleanup_full_seen(conn, x_user, {m: raw[m].get("note") for m, v in got.items() if not v[0]})
        return jsonify(ok=True, groups=_send_groups(conn, x_user))
    return pay_after(_precise_open(write))
