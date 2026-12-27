# nyangamo_words.py — app.py 조각: 마켓이 돌려보낸 제한 단어 — 이름에서 빼거나 바꾸고, 그렇게 하기로 한 것을 기억해 다음 이름에도 쓴다.
# 마켓은 다른 낱말 속에 든 것까지 막는다(코스 → 코스터). 그래서 막힌 말(word)이 아니라 그 말이 든 낱말(old)을 통째로 다룬다 — 토막이 남지 않게.
# 이름만 고친다. 보내는 것은 언제나 회원이 [다시 보내기]를 눌렀을 때.
WORD_RE = re.compile(r"제한된\s*단어\s*\(([^)]{1,80})(?:\)|$)|상품명\s*금칙어\s*«([^»]{1,80})(?:»|$)")
WORD_FIXED = "이름을 고쳤어요 · 다시 보내기 전"
WORD_KEEP, WORD_NAMES = 60, 30                 # 기억하는 규칙 수 · 한 번에 묻는 이름 수
# 뜻이 통하는 다른 말 — 회원에게 미리 채워 보일 것. 두 번째는 첫 번째가 이미 이름에 있을 때
WORD_SWAP = {"코스터": "받침", "트레이": "쟁반", "파우치": "주머니", "스트랩": "끈", "홀더": "거치대", "매트": "깔개", "타월": "수건", "타올": "수건", "브러쉬": "솔", "브러시": "솔", "박스": "상자",
             "바스켓": "바구니", "글러브": "장갑", "머플러": "목도리", "램프": "조명", "라이트": "조명", "체어": "의자", "테이블": "탁자", "쿠션": "방석", "로프": "밧줄", "후크": "고리", "보틀": "물병", "미러": "거울",
             "캐비닛": "수납장", "랙": "선반", "커버": "덮개", "케이스": "보관함", "시저": "가위", "나이프": "칼", "스툴": "의자", "행거": "옷걸이", "키친": "주방", "펜던트": "목걸이", "슬리퍼": "실내화", "블라인드": "가림막"}


def send_words(note):
    """마켓 거절 글에 적힌 제한 단어들."""
    hit = WORD_RE.search(_no_private(note))
    words = [_label(v, 20).strip() for v in re.split(r"[,/·|]", hit[1] or hit[2])] if hit else []
    if len(words) > 1 and hit[0][-1] not in ")»":        # 긴 글이 잘려 저장됐다 — 마지막 말은 토막일 수 있다
        words.pop()
    return list(dict.fromkeys(filter(None, words)))


def _words_doc(conn, x_user, doc=None):
    """{rules:[{word, old, new, markets, at}], renamed:[가공 기록 id]} — 회원마다 하나. renamed = 이름만 앱에서 고쳐 스피드고에는 아직 옛 이름인 기본 상품."""
    if doc is not None:
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("send_words:" + x_user, json.dumps(doc, ensure_ascii=False), now()))
        return doc
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("send_words:" + x_user,)).fetchone()
    return {"rules": [], "renamed": [], **((_json(row["v"]) if row else None) or {})}


def _word_old(name, word):
    """이름에서 막힌 말이 든 낱말 — 붙여 쓴 말이면 그 안의 아는 낱말(실리콘코스터 → 코스터). 막힌 말 자체가 아는 낱말이면 붙은 낱말째(수납박스)."""
    got = next((w for w in name.split() if word.lower() in w.lower()), "")
    return next((k for k in WORD_SWAP if word in k and word != k and k in got), got)


def word_swap(old, word):
    """바꿀 말로 권하는 것 — 붙은 낱말이면 그 부분만(수납박스 → 수납상자). 없으면 ''."""
    new = WORD_SWAP.get(old) or next((old.replace(k, v) for k, v in WORD_SWAP.items() if word in k and k in old), "")
    return "" if word.lower() in new.lower() else new


def word_fix(name, rules):
    """이름에 규칙을 댄다 → 고친 이름. new 가 비었거나 이미 이름에 있는 말이면 그 낱말을 통째로 뺀다.
    막힌 말이 그대로 한 낱말인 규칙(약 → 제)은 그 낱말에만 — 그 말이 든 다른 낱말(치약·약속)은 건드리지 않는다."""
    def fits(r, w):
        return r["old"].lower() == w.lower() if r["old"].lower() == r["word"].lower() else r["old"].lower() in w.lower()
    for r in rules:
        out, had = [], [w for w in name.split() if not fits(r, w)]
        for w in name.split():
            if fits(r, w):
                w = re.sub(re.escape(r["old"]), lambda m: r["new"], w, flags=re.I) if r["new"] else ""
                if r["word"].lower() in w.lower():         # 규칙이 다루지 못한 자리에 막힌 말이 남았다
                    w = ""
                w = " ".join(p for p in w.split() if p not in had and p not in out)
            if w:
                out.append(w)
        name = " ".join(out)
    return name


def _word_bad(name):
    """고친 이름을 쓸 수 없는 까닭 | ''."""
    return "이름이 너무 짧아져요" if len(name.split()) < 2 else "이름이 %dbyte 를 넘어요" % SETTINGS_FIXED["name_out_bytes"] if _euc_bytes(name) > SETTINGS_FIXED["name_out_bytes"] else ""


def _word_rules(doc, markets):
    """이 마켓들로 보낼 때 쓸 규칙 — 마켓을 모르면(빈 목록) 모두."""
    return [r for r in doc["rules"] if not r["markets"] or not markets or set(r["markets"]) & set(markets)]


def _word_hits(row, word):
    """그 단어로 막힌 마켓들."""
    return [m for m, note in _missed_notes(row).items() if word in send_words(note)]


def _word_done(notes, before, name):
    """거절 글에서 이번에 이름에서 없앤 말을 뺀다 — 다 없어지면 «고쳤어요». 처음부터 이름에 없던 말은 남겨 둔다."""
    def one(note):
        words = send_words(note)
        left = [w for w in words if w.lower() not in before.lower() or w.lower() in name.lower()]
        return note if left == words else "제한된 단어(%s)" % ", ".join(left) if left else WORD_FIXED
    return {m: one(n) for m, n in notes.items()}


def _word_rows(conn, x_user):
    """안 올라간 상품 — 기본 줄과 정밀 dict. 다른 사업자로 만든 것은 뺀다."""
    biz = send_biz(conn, x_user)[0]
    rows = conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND archived=0 AND send_state IN ('failed','partial') AND (? IS NULL OR biz_id=?)", (x_user, biz, biz)).fetchall()
    return rows + [p for p in precise_rows(conn, x_user) if p["send_state"] in ("failed", "partial") and not p["held"] and not p["redo"]]


def _word_rename(conn, x_user, doc, row, name):
    """앱의 이름을 고친다. 스피드고에는 보내기 직전에 스크립트가 적는다(정밀은 이름이 바뀌면 저절로 다시 저장된다)."""
    if isinstance(row, dict):
        d = next(d for d in _precise_docs(conn, x_user) if d["item_no"] == row["item_no"])
        for send in (d.get("sends") or {}).values():
            left = _word_done({m: v[1] for m, v in (send.get("markets") or {}).items() if not v[0]}, row["after_title"] or "", name)
            for m, note in left.items():
                send["markets"][m] = [False, note]
        d["naming"].update(name=name, reworded=True)
        return _precise_put(conn, x_user, d)
    note = _word_done({"": row["send_note"]}, row["after_title"], name)[""]
    notes = _word_done(_market_notes(_json(row["market_notes"])), row["after_title"], name)
    conn.execute("UPDATE curation_logs SET after_title=?, after_bytes=?, market_notes=?, send_note=?, updated_at=? WHERE id=?",
                 (name, _euc_bytes(name), json.dumps(notes, ensure_ascii=False) if notes else "", note, now(), row["id"]))
    doc["renamed"] = [i for i in doc["renamed"] if i != row["id"]][-199:] + [row["id"]]


@app.get("/api/words")
def words_get():
    """기억한 제한 단어."""
    return _word_open(lambda conn, x_user, by_script, data: jsonify(ok=True, rules=_words_doc(conn, x_user)["rules"]))


def _word_open(write):
    conn = db()
    try:
        x_user, by_script = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        data = request.get_json(silent=True) if request.method == "POST" else {}
        if not isinstance(data, dict):
            return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
        if request.method == "POST":
            conn.execute("BEGIN IMMEDIATE")
        out = write(conn, x_user, by_script, data)
        if not isinstance(out, tuple):
            conn.commit()
        return out
    finally:
        conn.close()


@app.post("/api/words")
def words_fix():
    """{word, old, new, keep, dry} — 안 올라간 상품의 이름에서 old 를 new 로(비면 뺀다). dry = 바뀔 모습만, keep = 다음 이름에도. {drop:{word, old}} = 기억한 것을 지운다. 화면에서만 부른다."""
    def write(conn, x_user, by_script, data):
        doc = _words_doc(conn, x_user)
        if by_script:
            return jsonify(ok=False, code="FORBIDDEN", error="화면에서 직접 골라 주세요."), 403
        if isinstance(data.get("drop"), dict):
            doc["rules"] = [r for r in doc["rules"] if (r["word"], r["old"]) != (data["drop"].get("word"), data["drop"].get("old"))]
            return jsonify(ok=True, rules=_words_doc(conn, x_user, doc)["rules"])
        word, old, new = (" ".join(_label(data.get(k), 20).split()) for k in ("word", "old", "new"))
        if not word or word.lower() not in old.lower() or " " in old:
            return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 낱말을 확인해 주세요."), 400
        if word.lower() in new.lower():
            return jsonify(ok=False, code="STILL_THERE", error="«%s»에도 제한 단어 «%s»가 들어 있어요." % (new, word)), 400
        rule, items, markets = {"word": word, "old": old, "new": new}, [], set()
        for row in _word_rows(conn, x_user):
            hits, before = _word_hits(row, word), row["after_title"]
            after = word_fix(before, [rule]) if hits else before
            if after == before:
                continue
            bad = _word_bad(after)
            items.append({"item_no": row["item_no"], "before": before, "after": after, "bad": bad})
            if not bad:
                markets.update(hits)
                if not data.get("dry"):
                    _word_rename(conn, x_user, doc, row, after)
        good = [i for i in items if not i["bad"]]
        if not data.get("dry"):
            if not good:
                return jsonify(ok=False, code="NOTHING", error=items[0]["bad"] + " — 다른 말로 바꿔 주세요." if items else "고칠 상품이 없어요. 화면을 다시 봐 주세요."), 409
            if data.get("keep") is True:
                had = next((r for r in doc["rules"] if (r["word"], r["old"]) == (word, old)), None)
                on = [] if "" in markets or had and not had["markets"] else sorted(markets | set(had["markets"] if had else []))
                for d in _precise_docs(conn, x_user) if PRECISE_SHOW else []:        # 만들어 두고 아직 안 보낸 정밀 — 기본은 보내기 직전에 댄다
                    name = d["naming"].get("name") or ""
                    after = word_fix(name, [rule])
                    if after != name and not d.get("sends") and not _word_bad(after):
                        d["naming"].update(name=after, reworded=True)
                        _precise_put(conn, x_user, d)
                doc["rules"] = ([r for r in doc["rules"] if r is not had] + [dict(rule, markets=on, at=now())])[-WORD_KEEP:]
            _words_doc(conn, x_user, doc)
        return jsonify(ok=True, items=items, count=len(good), rules=doc["rules"])
    return _word_open(write)


@app.post("/api/words/check")
def words_check():
    """스크립트가 이름을 정하거나 보내기 전에 부른다.
    {names:[…]} → names[{name, left:[{word, old}]}] 기억한 규칙을 댄 이름. left = 막힌 말이 들었지만 정해 둔 말이 아니라 AI 가 다른 말로 고칠 것.
    {queue:true} → rename[{id, item_no, name}] 전송 대기인 기본 상품에 규칙을 대고, 스피드고의 이름을 고칠 것. {saved:[id…]} = 고쳤다."""
    def write(conn, x_user, by_script, data):
        doc, out = _words_doc(conn, x_user), {"ok": True, "rules": []}
        if isinstance(data.get("names"), list):
            rules = _word_rules(doc, [])
            out["rules"], out["names"] = rules, []
            for raw in data["names"][:WORD_NAMES]:
                name = word_fix(" ".join(_text(raw, 200).split()), rules)
                out["names"].append({"name": name, "left": [{"word": w, "old": _word_old(name, w)} for w in dict.fromkeys(r["word"] for r in rules) if w.lower() in name.lower()]})
        if isinstance(data.get("saved"), list):
            doc["renamed"] = [i for i in doc["renamed"] if i not in data["saved"]]
            _words_doc(conn, x_user, doc)
        if data.get("queue") is True:
            biz, out["rename"] = send_biz(conn, x_user)[0], []
            for row in conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND send_state='queued' AND (? IS NULL OR biz_id=?) ORDER BY send_queued_at, id", (x_user, biz, biz)).fetchall():
                name = word_fix(row["after_title"], _word_rules(doc, _market_list(_json(row["send_markets"]))))
                if name != row["after_title"] and not _word_bad(name):
                    _word_rename(conn, x_user, doc, row, name)
                elif row["id"] not in doc["renamed"]:
                    continue
                else:
                    name = row["after_title"]
                out["rename"].append({"id": row["id"], "item_no": row["item_no"], "name": name})
            _words_doc(conn, x_user, doc)
        return jsonify(out)
    return _word_open(write)
