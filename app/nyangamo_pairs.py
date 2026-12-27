# nyangamo_pairs.py — app.py 조각: 짝 찾기 — 기본 세트와 정밀모드가 같은 목록·같은 판정을 쓴다(다른 것은 보내는 템플릿뿐 — 한도는 둘 다 pair_cap).
# 메인 상품마다 같은 공급사의 추가 상품 전체에서 어울리는 것을 고른다. 고르는 일은 피클(scripts/pair_find.py), 여기는 목록·상한·결과 저장만.
# 한 번 매긴 결과는 pair_marks 에 남겨 다시 매기지 않는다 — 메인 상품의 이름이나 값이 바뀌었을 때만 다시.
# ⛔ 추가 상품 목록에는 옵션·재고가 없다 — 고른 짝만 pairs/check 로 도매매 상세를 본다.
import collections

PAIR_KINDS = ("basic", "adv")
PAIR_FEATURE = ("supplier_scan",)
PAIR_CHECK = 10                                # 한 번에 확인할 짝 — 상세 20개까지가 응답 시간(8초) 안
PAIR_KEEP = 3                                  # 메인 상품마다 남기는 짝(어울리는 순)
PAIR_RULE, PAIR_WIDE = 3, 2                    # 짝 기준의 판 — 기준을 바꾸면 PAIR_RULE 을, 넓혔으면 PAIR_WIDE 도 같이 올린다. 앞 판으로 겨우 붙인 짝(어울림 3)과, 더 좁던 판의 «짝 없음»은 다시 찾는다
PAIR_MAINS = 30                                # 한 번에 여는 메인 상품
PAIR_ASK = 20                                  # 출고지를 한 번에 묻는 상품
PAIR_AREA_KEEP, PAIR_OFF_KEEP = 30 * 86400, 86400      # 초 — 출고지는 잘 안 바뀌고 품절은 금방 풀린다
PAIR_HELD_KEEP, PAIR_HELD_BUDGET, PAIR_ITEMS_PAGE = 600, 6, 200      # 초·초·개 — 멈춘 칸을 기억하는 시간, 한 번에 읽는 시간, 서버의 한 쪽
PAIR_BUSY = 600                                # 초 — 이보다 오래 소식이 없으면 «상품결합 고르는 중»을 지운다


def _pair_marks(conn, x_user, kind, nos=None):
    rows = conn.execute("SELECT item_no, doc FROM pair_marks WHERE x_user=? AND kind=?", (x_user, kind)).fetchall()
    return {r["item_no"]: _json(r["doc"]) or {} for r in rows if nos is None or r["item_no"] in nos}


def _pair_cap(conn, x_user, kind):
    """메인 상품의 값·번호 → 추가 상품에 쓸 수 있는 금액. 기본과 정밀이 같은 셈이고 보내는 템플릿만 다르다."""
    look = _precise_look(conn, x_user)
    return lambda price, no: _precise_cap(look, price, no) if kind == "adv" else pair_cap(look, price, no)


def _pair_limits(conn, x_user, kind, biz_id):
    """상품 값·번호 → {cap, floor} | 실패 dict. 하한은 기본과 정밀이 같다."""
    cap = _pair_cap(conn, x_user, kind)
    if kind == "adv":
        return lambda price, no: {"cap": cap(price, no), "floor": PAIR_WON_MIN}
    settings = _gift_settings(conn, x_user, biz_id)
    if not settings or settings.get("ok") is False:
        return settings or {"ok": False, "feature_pending": True, "error": "상품결합 설정은 서버 배포 대기 중입니다."}
    return lambda price, no: {"cap": cap(price, no), "floor": PAIR_WON_MIN}


def _pair_mark_ok(look, mark, main):
    """매겨 둔 결과를 그대로 써도 되나 — 이름·값이 그때와 같고, 정해 둔 짝이 아직 최소 마진을 남긴다(하나도 안 남거나, 못 찾은 뒤에 한도가 늘거나 기준이 넓어졌거나, 앞 기준으로 겨우 붙인 짝뿐이면 다시 찾는다)."""
    if not mark or (mark.get("title"), mark.get("price")) != (main["title"], main["price"]):
        return None
    room = pair_room(look, main["price"], main["item_no"])
    rule = mark.get("rule") or 0
    picks = [p for p in mark.get("picks") or [] if (rule == PAIR_RULE or p.get("fit", 5) > 3) and main["floor"] <= p["price"] and gift_cost(look, main["item_no"], p["item_no"], p["price"]) <= room]
    return dict(mark, picks=picks) if picks or not mark.get("picks") and rule >= PAIR_WIDE and main["cap"] <= mark.get("cap", main["cap"]) else None


def _pair_drop(conn, x_user, kind, item_no, gift_no):
    """상세를 보고 뺀 추가 상품을 매겨 둔 결과에서도 지운다 — 다음에 같은 짝으로 돌아오지 않게."""
    mark = _pair_marks(conn, x_user, kind, {item_no}).get(item_no)
    if mark:
        mark["picks"] = [p for p in mark.get("picks") or [] if p["item_no"] != gift_no]
        conn.execute("UPDATE pair_marks SET doc=? WHERE x_user=? AND kind=? AND item_no=?", (json.dumps(mark, ensure_ascii=False), x_user, kind, item_no))


def _pair_pool(conn, x_user, body):
    message = second_call(conn, x_user, PAIR_FEATURE, "precise_pool", body)
    return message if not message.get("ok") else dict(message, rows=lambda key: _precise_list(
        message["res"], key, lambda r: (lambda c: c and dict(c, queue_id=_int_or_none(r.get("queue_id")), rank=_int_or_none(r.get("rank"))))(_precise_cand(dict(r, item_no=r.get("no"))))))


def _pair_open(write):
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return _precise_bad("사용자 식별자가 없습니다.", "NO_USER")
        if (health_state(conn).get("features") or {}).get(PAIR_FEATURE[0]) is not True:
            return second_fail({"feature_pending": True, "error": "공급사 상품 목록 받기는 서버 배포 대기 중입니다."})
        kind = data.get("kind") or "basic"
        if kind not in PAIR_KINDS or kind == "adv" and not PRECISE_SHOW:
            return _precise_bad("짝의 종류를 확인해 주세요.")
        if kind == "basic" and gift_old_way(conn, x_user):       # 예전 방식 회원 — 짝을 미리 찾지 않고 세트 안에서 고른다
            return second_fail({"feature_pending": True, "error": "최소 마진을 정하면 공급사 상품 전체에서 짝을 찾아요."})
        if not via_token:                                        # 예전 방식 회원의 세트는 위에서 끝났다 — 서명을 못 해도 그 세트는 막히지 않는다
            return _precise_bad("피클만 할 수 있습니다.", "FORBIDDEN", 403)
        out = write(conn, x_user, kind, data)
        conn.commit()
        return out
    finally:
        conn.close()


def _pair_held(conn, x_user, deep=()):
    """도는 중이거나 멈춘 칸의 상품 — 냥허브가 정밀로 내주지 않는다(IN_SET). 칸은 대기열 목록에서, 어느 상품이 그 칸인지는 항목의 상품 목록(cell_no)에서 읽는다.
    deep = 상품까지 볼 대기열 항목(200개씩 나눠 받는다 — 시간이 모자라면 다음 호출이 이어서). 부르는 쪽이 잠그지 않은 때만 부른다. → 적어 둔 것(_pair_held_memo)"""
    memo, until, biz = _pair_held_memo(conn, x_user), time.time() + PAIR_HELD_BUDGET, progress_biz(conn, x_user)
    if not memo:
        message = second_call(conn, x_user, ("sourcing",), "supplier_queue_list", {"biz_id": biz} if biz else {}, deadline=time.time() + 3, read_timeout=3)
        res = message["res"] if message.get("ok") else {}
        rows = res.get("queue") if isinstance(res.get("queue"), list) else res.get("items")
        if not isinstance(rows, list):
            return {}                                     # 못 읽었다 — 적어 두지 않아 다음에 다시 본다. 표시할 때 냥허브가 또 본다
        memo = {"at": now(), "biz": biz, "turn": [{"queue_id": q["id"], "supplier_name": _label(q.get("supplier_name"), 60)} for q in queue_turn(rows, res.get("start"), res.get("biz")) if type(q.get("id")) is int], "whole": [], "part": {}, "nos": {}, "page": {}}
        for q in rows:
            cells = [c for c in q.get("cells") if isinstance(c, dict)] if isinstance(q, dict) and isinstance(q.get("cells"), list) else []
            busy = [_int_or_none(c.get("no")) or i for i, c in enumerate(cells, 1) if c.get("status") not in ("waiting", "completed", None)]
            if busy and len(busy) == len(cells):
                memo["whole"].append(str(_int_or_none(q.get("id"))))
            elif busy:
                memo["part"][str(_int_or_none(q.get("id")))] = busy
    for q in dict.fromkeys(str(q) for q in deep):
        page = memo["page"].get(q, 1)
        while q in memo["part"] and page and until - time.time() > 1:
            message = second_call(conn, x_user, ("sourcing",), "supplier_items", {"queue_id": int(q), "page": page}, deadline=until, read_timeout=until - time.time())
            if not message.get("ok"):
                break
            rows = [r for r in message["res"].get("items") or [] if isinstance(r, dict)]
            memo["nos"].setdefault(q, []).extend(_item_no(r.get("item_no")) for r in rows if r.get("cell_no") in memo["part"][q])
            page = page + 1 if rows and page * PAIR_ITEMS_PAGE < (_int_or_none(message["res"].get("total")) or 0) else 0
            memo["page"][q] = page
    _precise_note(conn, x_user, "cells", json.dumps(memo))
    return memo


def _pair_held_memo(conn, x_user):
    """앞서 읽은 것 {at, whole: [통째로 못 쓰는 항목], part: {항목: [칸]}, nos: {항목: [상품번호]}, page: {항목: 이어서 받을 쪽(0 = 다 받음)}} — 오래됐으면 {}."""
    memo = _json(_precise_note(conn, x_user, "cells")) or {}
    return memo if now() - memo.get("at", 0) < PAIR_HELD_KEEP and memo.get("biz", "") == progress_biz(conn, x_user) else {}      # 차례는 사업자마다 다르다


def _pair_is_held(memo, queue_id, item_no):
    return bool(memo) and (str(queue_id) in memo["whole"] or item_no in memo["nos"].get(str(queue_id), ()))


@app.get("/api/pairs/mains")
def pairs_mains():
    """?kind=&queue_id=&page=&biz_id= — 메인 상품감 한 쪽과 매겨 둔 결과(mark). 정밀은 이미 만들거나 뺀 상품과 이름에 남의 상표가 든 상품을 뺀다(기본은 세트를 시작할 때 gift-skip 이 뺀다). queue_id 가 없으면 모든 공급사."""
    def read(conn, x_user, kind, data):
        limits = _pair_limits(conn, x_user, kind, _biz_id_from(data) or send_biz(conn, x_user)[0])
        if not callable(limits):
            return second_fail(limits)
        body = {k: int(data[k]) for k in ("queue_id", "page") if str(data.get(k) or "").isdigit()}
        got = _pair_pool(conn, x_user, body)
        if not got.get("ok"):
            return second_fail(got)
        used = {d["item_no"] for d in _precise_docs(conn, x_user)} if kind == "adv" else set()
        seen = collections.Counter(m.get("queue_id") for m in _pair_marks(conn, x_user, kind).values())      # 공급사마다 매겨 본 메인 상품 수 — 덜 본 공급사부터 보게
        rows = [dict({k: c[k] for k in ("item_no", "title", "price", "thumb", "queue_id", "rank")}, **limits(c["price"], c["item_no"])) for c in got["rows"]("mains") if c["item_no"] not in used and not (kind == "adv" and brand_in(c["title"]))]
        held = _pair_held(conn, x_user, [body["queue_id"]] if "queue_id" in body else ()) if kind == "adv" else {}
        rows = [r for r in rows if not _pair_is_held(held, r["queue_id"], r["item_no"])]
        whole = held.get("whole", ())                          # 칸이 모두 멈춘 공급사 — 메인 상품 0개로 알려 건너뛰게 한다
        marks = _pair_marks(conn, x_user, kind, {r["item_no"] for r in rows})
        look = _precise_look(conn, x_user)
        for r in rows:
            r["mark"] = _pair_mark_ok(look, marks.get(r["item_no"]), r)
        return jsonify(ok=True, has_more=bool(got["res"].get("has_more")), mains=rows, held_unread=kind == "adv" and (not held or any(held["page"].get(q, 1) for q in held["part"] if q == str(body.get("queue_id")))), suppliers=_precise_list(got["res"], "suppliers", lambda s: {
            "queue_id": _int_or_none(s.get("queue_id")), "supplier_id": _text(s.get("supplier_id"), 64), "supplier_name": _label(s.get("supplier_name"), 60),
            "state": _text(s.get("state"), 12), "mains": 0 if str(_int_or_none(s.get("queue_id"))) in whole else _set_count(s.get("mains_total")) or 0, "held": str(_int_or_none(s.get("queue_id"))) in whole, "subs": _set_count(s.get("subs_total")) or 0, "seen": seen[_int_or_none(s.get("queue_id"))]}))
    return _pair_open(read)


@app.get("/api/pairs/subs")
def pairs_subs():
    """?queue_id=&max=&page= — 그 공급사의 추가 상품감 한 쪽(낮은 가격부터)."""
    def read(conn, x_user, kind, data):
        got = _pair_pool(conn, x_user, {"queue_id": _int_or_none(data.get("queue_id")) or 0, "kind": "subs", "price_max": max(1, _int_or_none(data.get("max")) or 1), "page": _int_or_none(data.get("page")) or 1})
        if not got.get("ok"):
            return second_fail(got)
        return jsonify(ok=True, has_more=bool(got["res"].get("subs_has_more")), subs=[{k: c[k] for k in ("item_no", "title", "price", "thumb")} for c in got["rows"]("subs") if not brand_in(c["title"])])
    return _pair_open(read)


@app.post("/api/pairs/areas")
def pairs_areas():
    """{nos:[1~400], prices?:{번호: 값}} — 출고지 지문(같으면 한 상자)과 배송비 ship{번호: 원}(모르면 없음). 아는 것은 바로, 모르는 것은 20개만 도매매에 묻고 남은 수를 left 로.
    prices 를 주면 그 메인 상품의 한도를 배송비까지 셈해 caps 로. unread = 못 읽음(안 되는 상품이 아니다)."""
    def ask(conn, x_user, kind, data):
        nos = list(dict.fromkeys(_item_no(n) for n in data["nos"])) if isinstance(data.get("nos"), list) else []
        if not 1 <= len(nos) <= 400 or not all(n.isdigit() for n in nos):
            return _precise_bad("상품번호는 1~400개입니다.")
        t = now()
        have = {r["item_no"]: r for r in conn.execute("SELECT * FROM pair_items WHERE x_user=? AND at>?", (x_user, t - PAIR_AREA_KEEP)) if not r["off"] or r["at"] > t - PAIR_OFF_KEEP}
        miss, unread = [n for n in nos if n not in have], []
        if miss:
            got = second_call(conn, x_user, PAIR_FEATURE, "items_check", {"nos": miss[:PAIR_ASK]}, read_timeout=REQ_BUDGET)
            if not got.get("ok"):
                return second_fail(got)
            asked = _precise_list(got["res"], "items", lambda r: r)
            ship_save(conn, x_user, asked)
            for r in asked:
                no, area = _item_no(r.get("no")), _text(r.get("area"), 200)
                if r.get("state") == "unknown" and not area:
                    unread.append(no)
                    continue
                row = {"item_no": no, "area": hashlib.sha256(area.encode()).hexdigest()[:8] if area and r.get("bundle") == "y" else "", "off": int(r.get("state") in ("sold_out", "gone"))}
                have[no] = row
                conn.execute("INSERT OR REPLACE INTO pair_items(x_user, item_no, area, off, at) VALUES(?,?,?,?,?)", (x_user, no, row["area"], row["off"], t))
        ships, cap = margin_look(conn, x_user)["ships"], _pair_cap(conn, x_user, kind)
        prices = {n: _int_or_none(v) for n, v in (data.get("prices") if isinstance(data.get("prices"), dict) else {}).items() if n in nos}
        return jsonify(ok=True, items={n: "" if have[n]["off"] else have[n]["area"] for n in nos if n in have}, ship={n: ships[n] for n in nos if n in ships}, ship_guess=PRICE_SHIP,
                       caps={n: cap(v, n) for n, v in prices.items() if v and v > 0 and n in ships}, unread=unread, left=max(0, len(miss) - PAIR_ASK))
    return _pair_open(ask)


@app.post("/api/pairs/check")
def pairs_check():
    """{pairs:[{no, gift_no}], fresh?} — 묶음배송·출고지·옵션·재고를 도매매 상세로 확인한다. reason 이 unreadable 이면 못 읽은 것이라 다시 묻는다(안 되는 짝이 아니다)."""
    def ask(conn, x_user, kind, data):
        rows = data.get("pairs")
        pairs = [{"no": _item_no(p.get("no")), "gift_no": _item_no(p.get("gift_no"))} for p in rows if isinstance(p, dict)] if isinstance(rows, list) else []
        if not 1 <= len(pairs) <= PAIR_CHECK or not all(p["no"].isdigit() and p["gift_no"].isdigit() for p in pairs):
            return _precise_bad("결합은 1~%d개입니다." % PAIR_CHECK)
        got = second_call(conn, x_user, PAIR_FEATURE, "precise_check", {"pairs": pairs, "fresh": data.get("fresh") is True}, read_timeout=REQ_BUDGET)
        if not got.get("ok"):
            return second_fail(got)
        return jsonify(ok=True, items=_precise_list(got["res"], "items", lambda r: {
            "no": _item_no(r.get("no")), "gift_no": _item_no(r.get("gift_no")), "ok": r.get("ok") is True, "reason": _text(r.get("reason"), 24), "price": _gift_price(r.get("price")),
            "opt_code": _text(r.get("opt_code"), 40), "opt_name": _label(r.get("opt_name"), 60), "opt_count": _set_count(r.get("options")) or 0}))
    return _pair_open(ask)


@app.post("/api/pairs/now")
def pairs_now():
    """{done, total, dry?:[항목]} — 화면의 «상품결합 고르는 중 14/20». total 0 이면 지운다. dry = 메인 상품을 다 본 공급사(하루 동안 다음 공급사부터 본다)."""
    def write(conn, x_user, kind, data):
        if isinstance(data.get("dry"), list):
            dry = {**_auto_dry(conn, x_user), **{str(q): now() for q in data["dry"][:500] if type(q) is int}}
            _precise_note(conn, x_user, "dry", json.dumps(dry))
            return jsonify(ok=True)
        _precise_note(conn, x_user, "pairing", json.dumps({"kind": kind, "done": _set_count(data.get("done")) or 0, "total": _set_count(data.get("total")) or 0, "at": now()}))
        return jsonify(ok=True)
    return _pair_open(write)


def pairing_view(conn, x_user):
    p = _json(_precise_note(conn, x_user, "pairing") or "") or {}
    return {k: p[k] for k in ("kind", "done", "total")} if p.get("total") and now() - p["at"] < PAIR_BUSY else None


@app.post("/api/pairs/save")
def pairs_save():
    """{items:[{item_no, title, price, seen, picks:[{item_no, title, price, thumb, opt_code, opt_name, opt_count, fit(1~5), why, name}]}]} — 정해진 짝. picks 가 비면 «어울리는 짝이 없음»."""
    def write(conn, x_user, kind, data):
        rows = data.get("items")
        if not isinstance(rows, list) or not 1 <= len(rows) <= PAIR_MAINS:
            return _precise_bad("items 는 %d개까지입니다." % PAIR_MAINS)
        saved, cap = [], _pair_cap(conn, x_user, kind)
        for raw in rows:
            main = _precise_cand(raw)
            if not main:
                continue
            picks = [dict(c, name=_label(p.get("name"), 40), opt_count=_set_count(p.get("opt_count")) or 0) for p in (raw.get("picks") if isinstance(raw.get("picks"), list) else [])
                     for c in [_precise_cand(p)] if c and c["why"] and c["fit"] and c["item_no"] != main["item_no"]]
            picks.sort(key=lambda p: (-p["fit"], p["price"]))        # 어울림 먼저, 같으면 남는 돈이 많은 것(= 싼 추가 상품)
            doc = {"title": main["title"], "price": main["price"], "cap": cap(main["price"], main["item_no"]), "seen": _set_count(raw.get("seen")) or 0, "queue_id": _int_or_none(raw.get("queue_id")), "picks": picks[:PAIR_KEEP], "rule": PAIR_RULE, "at": now()}
            conn.execute("INSERT OR REPLACE INTO pair_marks(x_user, kind, item_no, doc, at) VALUES(?,?,?,?,?)", (x_user, kind, main["item_no"], json.dumps(doc, ensure_ascii=False), now()))
            saved.append(main["item_no"])
        return jsonify(ok=True, saved=saved)
    return _pair_open(write)


@app.get("/api/pairs/ahead")
def pairs_ahead():
    """쉬는 시간에 다음 짝을 미리 찾을지 — 늘 꺼짐. 앞 판 스크립트가 묻는 자리라 답만 남긴다."""
    return _pair_open(lambda conn, x_user, kind, data: jsonify(ok=True, on=False))
