# nyangamo_precise.py — 정밀모드(몇 개만 골라 제대로) — app.py 조각.
# 피클이 미리 짝지어 둔 추천 짝(메인 상품 + 추가 상품)에서 고른다(직접 고르면 추가 상품 1순위까지 저절로) → [만들기] 한 번 → 뒤에서 그림·속성·추가 이미지·쇼츠·세트 소개 → 마지막에 한 번 확인.
# 여기는 «고른 것과 만든 결과»만 담는다. 세트권은 nyangamo_precise_pay.py 한 곳. ⛔ 냥허브 추가 상품 규칙·스피드고·마켓에 쓰지 않는다 — 시험 전송 전까지 PRECISE_LOCK 이 막는다.
# PRECISE_SHOW(nyangamo_setup.py)가 꺼진 기기에서는 창구 전체가 404 다.
import hashlib

PRECISE_PLAN = {"items": 3, "sets": 1}         # 상품 3개에 세트권 1장 — 바꿀 곳은 여기 하나
PRECISE_LOCK = {"save": "", "market": ""}      # 까닭을 적으면 그 단계가 잠긴다 · 마켓 전송은 냥허브 스위치도 켜져 있어야 한다(precise_send_open)
PAIR_WON_MIN = 300                             # 원 — 이보다 싼 추가 상품은 고르지 않는다(기본·정밀 같이)
PRECISE_PAIRS = 24                             # 화면에 보내는 추천 짝 수 — 추가 상품 후보까지 실어 응답 상한(192KB) 안
PRECISE_PICS = 12                              # 크게 보기에 이어 붙이는 상세 사진 수
PRECISE_BYTES = 110 * 1024                     # 추천 짝에 쓸 응답 크기 — 넘으면 뒤 짝부터 뺀다(만드는 상품까지 합쳐 192KB 안)
PRECISE_SENT = 20                              # 화면에 보내는 «확인을 마친 상품» 수
PRECISE_SCAN = 20                              # 피클이 한 번에 짝지어 올리는 메인 상품 수
PRECISE_SETS = 5                               # 한 번에 고를 수 있는 세트 수 — 예비는 세트마다 하나(필요한 수의 3분의 1)
PRECISE_ROUNDS = 3                             # 모자랄 때 메인 상품을 바꿔 다시 찾는 횟수
PRECISE_QUIET = 5 * 60                         # 초 — 짝 찾기가 이만큼 소식이 없으면 «이어서 맞추기»
PRECISE_CANDS = (6, 8)                         # 피클이 어울리는 순서로 골라 오는 추가 상품 후보 수(모자라면 있는 만큼)
PRECISE_COLORS = (("black", "블랙", "#05070D"), ("white", "화이트", "#FFFFFF"), ("navy", "네이비", "#14243C"),
                  ("charcoal", "차콜", "#3B3F45"), ("warmgray", "웜그레이", "#6E665F"), ("cream", "크림", "#F5EFE4"))
PRECISE_FONTS = (("Pretendard", "기본체"), ("Black Han Sans", "검은고딕"), ("Do Hyeon", "도현"), ("Jua", "주아"), ("Hahmlet", "함렛"))
PRECISE_PREFS = {"intro": True, "extra": True, "shorts": False, "attrs": True,       # 이 화면에서만 바꾼다 — [설정]에 같은 칸을 두지 않는다
                 "color": "random", "own_color": "#7B3F8C", "font": "Pretendard"}
PRECISE_MAKES = ("naming", "photo", "attrs", "extra", "shorts", "intro")     # 만드는 순서 — 그림을 맡겨 놓고, 그림이 필요 없는 것을 나란히 한다
PRECISE_PARTS = ("cands",) + PRECISE_MAKES
PRECISE_DOING = {"cands": "추가 상품 찾는 중", "naming": "상품명 짓는 중", "photo": "그림 그리는 중", "attrs": "속성 찾는 중", "extra": "추가 이미지 자르는 중", "shorts": "쇼츠 만드는 중", "intro": "세트 소개 만드는 중"}      # 단계바 둘째 줄
PRECISE_USES_PHOTO = ("intro",)                # 대표이미지를 쓰는 것 — 그림이 나와야 만들고, 다시 그리면 이것만 같이 다시 만든다
PRECISE_WAYS = ("together", "circle")          # 함께 찍기(두 상품이 놓인 그림) · 사은품으로 붙이기(메인 그림에 사은품을 오려 붙임)
PRECISE_KEEP = (7, 30)                         # 일 — 다 보낸 상품은 그림을 먼저, 이름과 결과는 나중에 지운다. 안 보낸 것은 보낼 때까지 둔다
PRECISE_DRAWS = 3                              # 상품마다 새로 그리는 그림은 합쳐 3장(저절로 다시 그리는 것까지)
PRECISE_FILE_MAX = {"jpg": 170 * 1024, "mp4": 12 * 1024 * 1024}
PRECISE_PIECE = 120 * 1024                     # 그림·영상은 이 크기로 잘라 주고받는다 — 피클은 요청도 응답도 192KB 에서 끊는다(base64 는 4/3 배)
PRECISE_FILE_RE = re.compile(r"^[0-9]{1,20}-[a-z]+[0-9]?-[0-9a-f]{10}\.(jpg|mp4)$")
PRECISE_KNOWN = ("상품명", "옵션", "상세", "회원")           # 개수를 어디서 읽었나 — 이 밖이면 «추정»이라 회원에게 묻는다
PRECISE_MARKETS = ("smartstore", "coupang")
PRECISE_PC_FRESH = 3 * 60                      # 초 — PC 냥AI 현황은 이보다 오래된 답이면 모르는 것으로 본다


def _precise_prefs(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("precise:" + x_user,)).fetchone()
    saved = (_json(row["v"]) if row else None) or {}
    if not saved.get("film"):                               # 쇼츠를 늘 만들던 판에서 저장된 값 — 끈 뒤로 회원이 스스로 켠 것만 따른다
        saved.pop("shorts", None)
    return {k: saved[k] if k in saved and _precise_pref_ok(k, saved[k]) else v for k, v in PRECISE_PREFS.items()}       # 없어진 색을 골라 뒀으면 처음 값


def _precise_pref_ok(key, value):
    if isinstance(PRECISE_PREFS.get(key), bool):
        return isinstance(value, bool)
    if not isinstance(value, str):
        return False
    return {"color": value in ("random", "own") + tuple(c[0] for c in PRECISE_COLORS),
            "own_color": bool(HEX_COLOR_RE.match(value)), "font": value in dict(PRECISE_FONTS)}.get(key, False)


def _precise_docs(conn, x_user):
    rows = conn.execute("SELECT doc FROM precise_jobs WHERE x_user=? ORDER BY created_at, item_no", (x_user,)).fetchall()
    docs = [d for d in (_json(r["doc"]) for r in rows) if d]
    for d in docs:                                          # 상품명을 저장할 때 짓던 앞 판의 상품 — 만들기 시작한 것은 그대로 둔다
        d.setdefault("naming", {"state": "none" if d["go"] else ""})
    return docs


def _precise_prune(conn, x_user):
    """다 보낸 지 오래된 상품을 치운다. 언제 보냈는지 적히지 않은 앞 판의 상품은 건드리지 않는다."""
    for d in _precise_docs(conn, x_user):
        age = (now() - d["sent_at"]) / 86400 if d.get("sent_at") else 0
        if age > PRECISE_KEEP[1]:
            conn.execute("DELETE FROM precise_jobs WHERE x_user=? AND item_no=?", (x_user, d["item_no"]))
        elif age > PRECISE_KEEP[0] and not d.get("lean"):
            for p in ("photo", "extra", "shorts", "intro"):
                d[p] = {k: v for k, v in d[p].items() if k in ("state", "style", "tries")}
            _precise_put(conn, x_user, dict(d, lean=True))
        else:
            continue
        _precise_sweep(conn, x_user)


def _precise_put(conn, x_user, doc):
    conn.execute("INSERT INTO precise_jobs(x_user, item_no, doc, created_at, updated_at) VALUES(?,?,?,?,?)"
                 " ON CONFLICT(x_user, item_no) DO UPDATE SET doc=excluded.doc, updated_at=excluded.updated_at",
                 (x_user, doc["item_no"], json.dumps(doc, ensure_ascii=False), now(), now()))


def _precise_box(x_user):
    return hashlib.sha256(x_user.encode()).hexdigest()[:24]


def _precise_dir(x_user):
    path = os.path.join(data_base(), "precise", _precise_box(x_user))
    os.makedirs(path, exist_ok=True)
    return path


def _precise_sweep(conn, x_user):
    """어느 상품도 가리키지 않는 그림·영상을 지운다 — 이 사람 폴더 안, 이 앱이 붙인 이름만."""
    used = json.dumps(_precise_docs(conn, x_user))
    folder = _precise_dir(x_user)
    for name in os.listdir(folder):
        if PRECISE_FILE_RE.match(name) and name not in used:
            os.remove(os.path.join(folder, name))


def _precise_raw(x_user, value):
    """올린 그림·영상의 내용 — data: 주소이거나, 조각으로 먼저 올린 것(piece:<sha256>). 조각이 모자라거나 내용이 다르면 b''."""
    if isinstance(value, str) and re.match(r"^piece:[0-9a-f]{64}$", value):
        raw = b""
        for _, path in sorted(_precise_pieces(x_user, value[6:]).items()):
            with open(path, "rb") as fp:
                raw += fp.read()
        return raw if hashlib.sha256(raw).hexdigest() == value[6:] else b""
    head = re.match(r"^data:(?:image/(?:jpeg|png)|video/mp4);base64,", value) if isinstance(value, str) and len(value) <= 20 * 1024 * 1024 else None
    try:
        return base64.b64decode(value[head.end():], validate=True) if head else b""
    except ValueError:
        return b""


def _precise_pieces(x_user, sha):
    """{차례: 파일} — 올리다 끊긴 조각도 하루는 남아 이어 올린다."""
    folder = os.path.join(_precise_dir(x_user), "up")
    os.makedirs(folder, exist_ok=True)
    out = {}
    for name in os.listdir(folder):
        path = os.path.join(folder, name)
        if now() - os.path.getmtime(path) > 86400:
            os.remove(path)
        elif name.startswith(sha + "-") and name[len(sha) + 1:].isdigit():
            out[int(name[len(sha) + 1:])] = path
    return out


def _precise_save(x_user, item_no, slot, value):
    """그림(JPEG·PNG)·영상(MP4) → 파일 이름 | ''. 이름에 내용 해시가 들어가 다시 그리면 주소도 바뀐다."""
    raw = _precise_raw(x_user, value)
    kind = "mp4" if raw[4:8] == b"ftyp" else "jpg"
    if not raw or (kind == "mp4") != (slot in ("shorts", "small")):
        return ""
    try:
        if kind == "jpg":
            import io
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im.thumbnail((1000, 4000), Image.LANCZOS)
            for quality in (88, 80, 70, 60, 60, 60, 60):            # 피클은 192KB 넘는 응답을 끊는다 — 화질을 낮추고, 그래도 크면 크기를 줄인다
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=quality, optimize=True)
                raw = buf.getvalue()
                if len(raw) <= PRECISE_FILE_MAX["jpg"]:
                    break
                if quality == 60:
                    im = im.resize((im.width * 4 // 5, im.height * 4 // 5), Image.LANCZOS)
    except Exception:
        return ""
    if not raw or len(raw) > PRECISE_FILE_MAX[kind]:
        return ""
    name = "%s-%s-%s.%s" % (item_no, slot, hashlib.sha256(raw).hexdigest()[:10], kind)
    with open(os.path.join(_precise_dir(x_user), name), "wb") as fp:
        fp.write(raw)
    return name


def _precise_blank(parts=PRECISE_MAKES, photo=None, style=""):
    """아직 안 만든 자리. 앞에 그린 장수(photo.tries)는 이어 센다 — 다 썼으면 사은품으로 붙인다."""
    tries = (photo or {}).get("tries", 0)
    return {p: {"state": "", "style": (style or "together") if tries < PRECISE_DRAWS else "circle", "tries": tries} if p == "photo" else {"state": ""}
            for p in parts}


def _precise_way(doc):
    """그림 방식 — 회원이 고른 것, 없으면 추천: 한자리에서 같이 쓰는 짝(fit 5)만 함께 찍고, 애매하면 사은품으로 붙인다."""
    return doc.get("way") or _precise_way_ai(doc)


def _precise_way_ai(doc):
    return "together" if (doc["gift"] or {}).get("fit") == 5 else "circle"


def _precise_look(conn, x_user):
    look = margin_look(conn, x_user)
    row = _setup_row(conn, x_user)
    basic = setup_effective(_setup_prefs_from(_json(row["prefs_json"]) if row else None))[0]                       # 스마트스토어 값
    own = next((t for t in look["own"] if t["market"] == basic["market"]), {})                                     # 할인은 회원의 대표 템플릿에서 읽은 것
    return {**look, **({"gift_top": gift_old_top(conn, x_user)} if look["old_way"] else {}), "basic": {"rate": basic["rate"], "add_price": basic["add_price"], "discount": own.get("discount", PRICE_DISCOUNT[basic["market"]])}}


def _precise_cap(look, price, item_no=""):
    """추가 상품에 쓸 수 있는 금액 — 기본모드와 같은 셈(nyangamo_gift.py)."""
    return pair_cap(look, price, item_no)


def _precise_gift(doc, gift):
    """판매가 셈에 넘길 이 상품과 추가 상품의 값 — 찰떡은 어울림 5점."""
    gift = gift or {}
    return {"supply": doc["price"], "gift": gift.get("price"), "item_no": doc["item_no"], "gift_no": gift.get("item_no", ""), "best": gift.get("fit") == 5}


def _precise_doc_money(look, doc, gift=None):
    """이 상품에 추가 상품(gift: 자료 하나)을 붙였을 때 — 없으면 단품. 구매자 결제가(pay) · 실제로 남는 돈(won) · 비율(pct) 은 보낼 마켓 가운데 가장 적게 남는 곳.
    ok = 정한 마진이 지켜지나 · why = 안 되는 까닭 · skip = 마진이 모자라 빼고 보낼 마켓. 화면은 이 값을 보이기만 한다."""
    got = price_of(look, **_precise_gift(doc, gift))
    row = price_lean(got)[1]
    return {"pay": row["price"], "won": row["left"], "pct": int(row["left_pct"] // 1), "ok": got["ok"], "tier": got["tier"], "why": got["why"], "skip": [SEND_LABELS[m] for m in got["skip"]]}


def _precise_step(look, doc, kept=""):
    """이 상품을 보낼 단계 {step, skip, why} — 앞서 보낸 적이 있으면 그때의 단계(kept)."""
    return step_pick(look, kept=kept, **_precise_gift(doc, doc["gift"]))


def _precise_won(look, doc):
    first = doc["cands"]["items"]
    return _precise_doc_money(look, doc, first[0] if first else None)["won"]


def _precise_worth(look, main, sub):
    """추천할 만한 짝인가 — 최소 마진이 남고 · 너무 싸지 않다."""
    return PAIR_WON_MIN <= sub["price"] and _precise_fits(look, main, sub)


def _precise_fits(look, main, sub):
    """추가 상품이 메인 상품의 한도 안인가 — 배송비가 더 붙는 몫까지."""
    return gift_cost(look, main["item_no"], sub["item_no"], sub["price"]) <= _precise_cap(look, main["price"], main["item_no"])


def _precise_used(conn, x_user, but=""):
    """이번에 만드는 메인 상품 — 같은 상품을 다른 결합의 추가 상품으로 쓰지 않는다. 추천만 해 둔 메인 상품은 추가 상품으로 써도 된다."""
    return {d["item_no"] for d in _precise_docs(conn, x_user) if d["item_no"] != but and (d["go"] or d.get("on"))}


def _precise_choose(conn, x_user, docs, nos):
    """이번에 만들 결합 — 이 번호들만 고른 상태로 둔다."""
    for d in docs:
        if not d["go"] and bool(d.get("on")) != (d["item_no"] in nos):
            d["on"] = d["item_no"] in nos
            _precise_put(conn, x_user, d)


def _precise_cand(raw):
    no = _item_no(raw.get("item_no")) if isinstance(raw, dict) else ""
    price = _gift_price(raw.get("price")) if no.isdigit() else None
    if price is None or not _label(raw.get("title"), 80):
        return None
    return {"item_no": no, "title": _label(raw.get("title"), 80), "price": price, "thumb": _https_url(raw.get("thumb")),
            "opt_code": _text(raw.get("opt_code"), 40), "opt_name": _label(raw.get("opt_name"), 60), "opt_count": _set_count(raw.get("opt_count")) or 0,
            "why": _label(raw.get("why"), 60), "fit": _int_or_none(raw.get("fit")) if _int_or_none(raw.get("fit")) in range(1, 6) else 0}


def _precise_bare(doc):
    """추가 상품 없음으로 — 그릴 그림이 없으니 원본 대표이미지를 그대로 쓰고 세트 소개도 만들지 않는다."""
    doc.update(gift=None, bare=True, photo={"state": "ready", "style": "bare", "tries": doc["photo"].get("tries", 0)}, intro={"state": ""})


def _precise_set(doc):
    """만들 수 있게 정해졌나 — 추가 상품과 메인 상품 개수를 알거나, 추가 상품 없이 보내기로 했다."""
    return bool(doc.get("bare") or doc["gift"] and doc["count"]["from"])


def _precise_key(doc):
    """마이박스에 저장되는 것의 표 — 저장한 뒤에 그림·상품명·추가 이미지·쿠팡 옵션정보가 바뀌면 달라져 다시 저장한다."""
    name = doc["naming"].get("name")
    more = [doc["extra"].get("files") or [], [[r.get("name"), r.get("value")] for r in doc["attrs"].get("rows") or [] if r.get("market") == "coupang"]]
    return "|".join([doc["photo"].get("file") or "", doc["intro"].get("file") or "", (doc["gift"] or {}).get("item_no", ""), str(doc["count"]["n"])] + ([name] if name else [])
                    + ([hashlib.sha256(json.dumps(more, ensure_ascii=False).encode()).hexdigest()[:16]] if any(more) else []))


def _precise_todo(doc, prefs):
    """피클이 지금 할 일 — 만드는 순서대로. 그림을 쓰는 것은 그림이 나온 뒤에 들어온다."""
    if doc["cands"]["state"] == "asked":
        return ["cands"]
    if not (doc["go"] and _precise_set(doc)):
        return []
    drawn = doc["photo"]["state"] in ("ready", "ok")
    return [p for p in PRECISE_MAKES if prefs.get(p, True) and not doc[p]["state"] and not (doc.get("bare") and p in PRECISE_USES_PHOTO) and (drawn or p not in PRECISE_USES_PHOTO)]


def _precise_stage(doc, prefs):
    """상품이 어디까지 왔나 — cands(추가 상품 찾는 중) · none(추가 상품을 못 정함) · count(개수 확인) · pick(만들기 전) · make · look(확인할 차례) · ok(확인함)."""
    if doc["cands"]["state"] == "asked":
        return "cands"
    if not doc["gift"] and not doc.get("bare"):
        return "none"
    if not _precise_set(doc):
        return "count"
    if not doc["go"]:
        return "pick"
    return "make" if _precise_todo(doc, prefs) else "ok" if doc["photo"]["state"] == "ok" else "look"


def _precise_times(conn, x_user):
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("precise_times:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {}


def _precise_timed(conn, x_user, key, box):
    """시작 표시부터 결과까지 걸린 초를 적는다 — 남은 시간은 이 값으로만 말한다."""
    began = box.pop("at", 0)
    if began:
        times = _precise_times(conn, x_user)
        times[key] = (times.get(key) or [])[-8:] + [max(1, now() - began)]
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("precise_times:" + x_user, json.dumps(times), now()))


def _precise_clock(doc, part):
    return "circle" if part == "photo" and doc["photo"]["style"] == "circle" else part


def _precise_left(docs, prefs, times):
    """남은 초 | None(한 번도 안 재 본 일이 남아 있다). 나란히 하는 일도 더해서 길게 잡는다."""
    left = 0
    for d in docs:
        if d["stage"] not in ("cands", "make") or not d["go"]:
            continue
        parts = d["todo"] if d["stage"] == "make" else ["cands"] + [p for p in PRECISE_MAKES if prefs.get(p, True)]
        if "photo" in parts:
            parts = parts + [p for p in PRECISE_USES_PHOTO if prefs[p] and p not in parts]
        for p in parts:
            took = sorted(times.get(_precise_clock(d, p)) or [])
            if not took:
                return None
            left += max(5, took[len(took) // 2] - (now() - d[p]["at"] if d[p].get("at") else 0))
    return left


def _precise_note(conn, x_user, key, value=None):
    """회원마다 하나씩 적어 두는 값(''=없음) — value 를 주면 바꾼다."""
    if value is not None:
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("precise_%s:%s" % (key, x_user), value, now()))
        return value
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("precise_%s:%s" % (key, x_user),)).fetchone()
    return row["v"] if row else ""


def _precise_basic(conn, x_user):
    """지금 도는 기본 작업 {by: set(피클 세트)·live(세트 기록 없이 온 신호)·pc(PC 냥AI), run_id, lost} | None — 화면과 잠금이 이 값 하나만 본다.
    한 번에 하나만 하므로 정밀은 그다음 차례다. 멈춘 세트를 두고 [먼저 시작]을 눌렀으면 그 세트는 보지 않는다."""
    ts, row = now(), _open_run(conn, x_user)
    if row is not None:
        lost = ts - max(row["started_at"], row["beat_at"] or 0) > LIVE_LOST_AFTER
        return None if row["run_id"] == _precise_note(conn, x_user, "first") else {"by": "set", "run_id": row["run_id"], "lost": lost}
    last = conn.execute("SELECT ts, stage FROM live_signals WHERE x_user=? ORDER BY id DESC LIMIT 1", (x_user,)).fetchone()
    if last and last["stage"] != "idle" and ts - last["ts"] < LIVE_IDLE_SEC and live_run_view(conn, x_user) is None:
        return {"by": "live", "run_id": "", "lost": False}
    seen = conn.execute("SELECT payload, fetched_at FROM activity_cache WHERE x_user=?", (x_user,)).fetchone()
    if seen and ts - seen["fetched_at"] < PRECISE_PC_FRESH and (_json(seen["payload"]) or {}).get("state") == "running":
        # 방금 끝난 세트나 끝 보고 없이 멈춘 세트가 맡아 둔 칸은 PC 작업이 아니다
        mine = conn.execute("SELECT 1 FROM schedule_runs WHERE x_user=? AND (ended_at>=? OR ended_at=0 AND MAX(started_at, beat_at)>?)",
                            (x_user, seen["fetched_at"], ts - 86400)).fetchone()
        return None if mine else {"by": "pc", "run_id": "", "lost": False}
    return None


def precise_blocks(conn, x_user, run_id):
    """기본 세트를 새로 시작해도 되나 → 거절할 글 | ''. 정밀을 만드는 중이면 거절하고 «정밀 끝나면 기본»으로 적어 둔다. 이미 도는 세트는 막지 않는다."""
    if not PRECISE_SHOW or conn.execute("SELECT 1 FROM schedule_runs WHERE x_user=? AND run_id=?", (x_user, run_id)).fetchone():
        return ""
    if _precise_run(conn, x_user)["state"] != "run":
        return ""
    _precise_note(conn, x_user, "next", "1")
    conn.commit()
    return "정밀을 만드는 중이에요 — 끝나면 이어서 시작하세요."


def precise_passed(conn, x_user, run_id):
    """[먼저 시작]으로 건너뛴 세트가 되살아났고 정밀이 도는 중 — 그 세트는 지금 상품까지만 한다."""
    return bool(PRECISE_SHOW and run_id and run_id == _precise_note(conn, x_user, "first") and _precise_run(conn, x_user)["state"] == "run")


def precise_turn(conn, x_user):
    """기본 세트가 끝났을 때 이어서 할 일 — 기다리던 정밀이 있으면 precise."""
    return "precise" if PRECISE_SHOW and (_precise_run(conn, x_user)["state"] == "run" or precise_auto(conn, x_user).get("state") == "run") else ""


def _precise_pc_look(conn, x_user):
    """피클이 일을 시작하기 직전 — 앱을 닫아 두면 PC 냥AI 현황이 낡으므로 한 번 새로 읽는다. 못 읽으면 아는 값으로 간다."""
    if activity_cached(conn, x_user) is None:
        message = second_call(conn, x_user, ("sourcing",), "supplier_queue_list", {})
        if message.get("ok"):
            activity_store(conn, x_user, activity_view(message["res"]))


def _precise_run(conn, x_user, docs=None, prefs=None):
    """정밀 작업 한 줄 — 토글의 점·숫자와 단계바가 이 값만 본다. state: ''(없음) · run · wait(기본이 끝나기를 기다림) · stopped(오래 소식이 없음)."""
    prefs = prefs or _precise_prefs(conn, x_user)
    docs = [d for d in docs or _precise_docs(conn, x_user) if d["go"]]
    stages = [(_precise_stage(d, prefs), d) for d in docs]
    jobs = [(s, d) for s, d in stages if s != "ok"]
    todo, basic = [d for s, d in jobs if s in ("make", "cands")], _precise_basic(conn, x_user)
    seen = conn.execute("SELECT MAX(updated_at) FROM precise_jobs WHERE x_user=?", (x_user,)).fetchone()[0] or 0
    ended = conn.execute("SELECT MAX(ended_at) FROM schedule_runs WHERE x_user=?", (x_user,)).fetchone()[0] or 0
    held = _int_or_none(_precise_note(conn, x_user, "held")) or 0      # 마지막으로 기다린 때 — 기다리던 시간은 «멈춤»으로 세지 않는다
    if todo and basic and now() - held > 60:
        _precise_note(conn, x_user, "held", str(now()))
    runs = _pay_runs(conn, x_user)
    stuck = any((runs.get(d.get("run") or "") or {}).get("why") for d in todo)       # 세트권이 모자라거나 냥허브가 거절했다 — 기본을 막지 않는다
    state = "" if not todo else "wait" if basic else "stopped" if stuck or now() - max(seen, ended, held) > LIVE_LOST_AFTER else "run"
    doing = next((PRECISE_DOING[p] for d in todo for p in _precise_todo(d, prefs) if d[p].get("at")), "")
    return {"state": state, "done": sum(1 for s, _ in jobs if s == "look"), "total": len(jobs), "look": sum(1 for s, d in jobs if s == "look" and not d.get("auto") and not d.get("listed")),
            "now": "세트권을 쓰지 못했어요" if stuck else doing or ("다음 할 일로 넘어가는 중" if any(d[p]["state"] for _, d in jobs for p in PRECISE_MAKES) else "만들 준비를 하는 중"), "busy": basic is not None, "by": basic["by"] if basic else "", "lost": bool(basic and basic["lost"]),
            "next": bool(_precise_note(conn, x_user, "next"))}


def _precise_scan(conn, x_user, state=None):
    """짝 찾기를 피클에 부탁해 둔 때(초) — 0 이면 부탁한 것이 없다. state 를 주면 바꾼다."""
    if state is not None:
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("precise_scan:" + x_user, str(state), now()))
        return state
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("precise_scan:" + x_user,)).fetchone()
    return int(row["v"]) if row else 0


# ---------- 상품결합 — 몇 세트를 어느 공급사에서. 이번 것을 채우고, 바꿔 넣을 예비까지 둔다 ----------
def _precise_want(conn, x_user, value=None):
    """{sets, suppliers:[{queue_id, supplier_name}](빈 목록 = 모두), asked(짝을 채운 세트 수), had·round(되풀이를 끊는 셈), calls(부탁한 때), refill(예비를 채워 달라)}."""
    if value is not None:
        _precise_note(conn, x_user, "want", json.dumps(value, ensure_ascii=False))
        return value
    return {"sets": 2, "suppliers": [], "asked": 0, "had": 0, "round": 0, "calls": 0, "refill": False, **(_json(_precise_note(conn, x_user, "want")) or {})}


def _precise_state(conn, x_user):
    """(want, 이번에 만들 결합, 예비 — 권하는 차례, 이번에 만들 수 있는 수)."""
    want, look = _precise_want(conn, x_user), _precise_look(conn, x_user)
    docs = [d for d in _precise_docs(conn, x_user) if not d["go"] and not d.get("off")]
    on, shops = [d for d in docs if d.get("on")], {s["queue_id"] for s in want["suppliers"]}
    want["sets"] = min(PRECISE_SETS, max(want["sets"], -(-len(on) // PRECISE_PLAN["items"])))
    spare = [d for d in docs if not d.get("on") and not d.get("booked") and not d.get("skip") and not d.get("back") and (d["gift"] or d.get("bare")) and (not shops or d.get("queue_id") in shops)]
    return want, on, sorted(spare, key=lambda d: _precise_rank(look, d)), want["sets"] * PRECISE_PLAN["items"]


def _precise_fill(conn, x_user, sure=False):
    """빈 자리를 예비에서 바로 채운다(AI 를 부르지 않는다). 한 상품이 메인과 추가 상품으로 두 번 나가지 않게."""
    want, on, spare, top = _precise_state(conn, x_user)
    mains, gifts = {d["item_no"] for d in on}, {(d["gift"] or {}).get("item_no") for d in on}
    for d in spare:
        gift = (d["gift"] or {}).get("item_no")
        if len(mains) < top and d["item_no"] not in gifts and gift not in mains and (not sure or _precise_set(d)):
            _precise_put(conn, x_user, {**d, "on": True})
            mains.add(d["item_no"])
            gifts.add(gift)
    return top - len(mains)


def _precise_want_view(conn, x_user):
    want, on, spare, top = _precise_state(conn, x_user)
    auto = _precise_scan(conn, x_user) and _precise_note(conn, x_user, "scan_by") == "auto"      # 예약이 찾는 중 — 회원이 고르던 화면에는 보이지 않는다
    scan, open_ = 0 if auto else _precise_scan(conn, x_user), [d for d in on if not d["gift"] and not d.get("bare")]
    wait, keep = scan or want["calls"] and any(d["cands"]["state"] == "asked" for d in open_), want["sets"]
    seen = conn.execute("SELECT MAX(updated_at) FROM precise_jobs WHERE x_user=?", (x_user,)).fetchone()[0] or 0
    last = max(scan, want["calls"], seen, (_json(_precise_note(conn, x_user, "pairing") or "") or {}).get("at") or 0)
    need = max(0, top - len(on)) if scan or want["asked"] < want["sets"] or not on else 0
    return {"sets": want["sets"], "sets_max": PRECISE_SETS, "suppliers": want["suppliers"], "once": _auto_once(conn, x_user), "moved": [] if _precise_note(conn, x_user, "one_list") else want["suppliers"], "top": top, "keep": keep, "spare": len(spare), "refill": bool(want["refill"] and len(spare) < keep),
            "find": max(1, PRECISE_PLAN["items"] - _auto_near(conn, x_user)) if auto else max(0, top - len(on)) + max(0, keep - len(spare)),        # 피클이 새로 찾을 짝 수 — 빈 자리와 예비를 한 번에
            "need": need + len(open_), "matching": bool(wait), "stale": bool(wait and now() - last > PRECISE_QUIET)}


def _precise_view(conn, x_user):
    prefs = _precise_prefs(conn, x_user)
    docs, look, runs = _precise_docs(conn, x_user), _precise_look(conn, x_user), _pay_runs(conn, x_user)
    cost = pay_cost(conn, docs)
    for d in docs:
        d["pay"] = pay_view(runs, d)
        d["todo"] = _precise_todo(d, prefs)
        d["stage"] = _precise_stage(d, prefs)
        d["cap"] = _precise_cap(look, d["price"], d["item_no"])
        d["doing"] = [p for p in PRECISE_PARTS if d[p].get("at") and p in d["todo"]]
    jobs = [d for d in docs if d["go"]]
    sent = [d for d in jobs if d["stage"] == "ok"]
    for d in sent:                                          # 끝난 상품은 이름과 사진만
        d["cands"]["items"], d["attrs"] = [], {"state": d["attrs"]["state"], "rows": [r for r in d["attrs"].get("rows") or [] if r["market"] == "coupang"]}      # 쿠팡 것은 저장할 때 쓴다
    groups = _send_groups(conn, x_user)
    busy = {i["item_no"] for g in groups for i in g["items"] if i["ask"] and i["state"] != "sent" or i["state"] in ("sending", "unknown") or {i["fill"], i["fill_cp"]} & {"want", "doing"}}      # 보내거나 속성을 넣는 중인 것은 오래전에 찾아 둔 짝이어도 뺄 수 없다
    jobs = [d for d in jobs if d not in sent[:-PRECISE_SENT] or d["item_no"] in busy]
    pairs = sorted((d for d in docs if not d["go"] and not d.get("off")), key=lambda d: _precise_rank(look, d))
    soon = _auto_next(conn, x_user, look)
    more, pairs = len(pairs), [d for i, d in enumerate(pairs) if i < PRECISE_PAIRS or d.get("on") or d["item_no"] in soon]
    for d in jobs + pairs:
        d["skip"] = bool(d.get("skip"))
        d["way"], d["way_ai"] = _precise_way(d), _precise_way_ai(d)
        d["bare"], d["bare_money"] = bool(d.get("bare")), _precise_doc_money(look, d)
        for g in d["cands"]["items"] + ([d["gift"]] if d["gift"] else []):
            g["money"] = _precise_doc_money(look, d, g)
        for g in [d] + d["cands"]["items"] + ([d["gift"]] if d["gift"] else []):
            g.pop("pics", None)                             # 상세 사진 주소는 크게 볼 때만 GET api/precise/item
    for d in pairs:
        for part in PRECISE_MAKES:
            d.pop(part)
    room = PRECISE_BYTES
    for d in jobs + sorted(pairs, key=lambda d: (not d["on"], d["item_no"] not in soon)):      # 만드는 것과 고른 짝은 늘 싣는다 — 넘치면 추가 상품 후보를 빼고, 그래도 넘치면 예비부터 뺀다
        size = len(json.dumps(d, ensure_ascii=False).encode())
        keep = d["go"] or d["on"] or d["item_no"] in soon
        if size > room and keep:
            d["cands"] = dict(d["cands"], items=[])
            size = len(json.dumps(d, ensure_ascii=False).encode())
        if size > room and not keep:
            pairs.remove(d)
        else:
            room -= size
    return {"ok": True, "groups": groups, "shops": send_shops(conn, x_user), "files": "api/precise/file/%s/" % _precise_box(x_user), "plan": PRECISE_PLAN, "cost": cost, "draws": PRECISE_DRAWS, "left": _precise_left(jobs, prefs, _precise_times(conn, x_user)), "lock": PRECISE_LOCK, "prefs": prefs, "jobs": jobs, "pairs": pairs, "pairs_total": more, "clip_ask": bool(_precise_note(conn, x_user, "clip_off") and not _precise_note(conn, x_user, "clip_hide")), "backs": [{k: d[k] for k in ("item_no", "title", "thumb", "back")} for d in docs if d.get("back")], "scan": _precise_scan(conn, x_user), "want": _precise_want_view(conn, x_user), "pairing": pairing_view(conn, x_user), "run": precise_bar(conn, x_user, docs, prefs), "auto": auto_view(conn, x_user),
            "colors": [{"id": a, "name": b, "hex": c} for a, b, c in PRECISE_COLORS], "fonts": [{"id": a, "name": b} for a, b in PRECISE_FONTS]}


def _precise_rank(look, doc):
    """추천 차례 — 직접 고른 것, 추가 상품 있는 짝, 추가 상품 없는 상품 순. 그 안에서는 1순위 추가 상품이 더 어울리는 순, 같으면 남는 돈이 많은 순(추가 상품을 바꿔도 자리가 안 바뀐다)."""
    cands = doc["cands"]["items"]
    return not doc.get("by_me"), not cands, -(cands[0].get("fit") or 0) if cands else 0, -_precise_won(look, doc)


def _precise_bad(error, code="BAD_REQUEST", status=400):
    return jsonify(ok=False, code=code, error=error), status


def _precise_open(write, lock=True):
    """창구 공통 — 켜진 기기 + 회원. write(conn, x_user, via_token, data) 가 응답을 돌려준다."""
    if not PRECISE_SHOW:
        return _precise_bad("없는 기능입니다.", "NOT_FOUND", 404)
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return _precise_bad("사용자 식별자가 없습니다.", "NO_USER")
        if lock and request.method == "POST":
            conn.execute("BEGIN IMMEDIATE")          # 화면과 피클이 같은 상품을 함께 고쳐도 한쪽이 사라지지 않게
        out = write(conn, x_user, via_token, data)
        if not isinstance(out, tuple):
            conn.commit()
        return out
    finally:
        conn.close()


@app.get("/api/precise")
def precise_get():
    def read(conn, x_user, via_token, data):
        if via_token:                                       # 피클이 이어서 할 때 — 못 알린 완료·전송이 있으면 먼저 알린다
            pay_sync(conn, x_user)
        view = _precise_view(conn, x_user)
        turn = _auto_turn(conn, x_user) if via_token and _precise_scan(conn, x_user) and _precise_note(conn, x_user, "scan_by") == "auto" else []
        if turn:                                            # 예약이 찾는 짝 — 대기열 순서대로. suppliers 는 앞 판 스크립트가 읽는다
            view["want"].update(turn=[s["queue_id"] for s in turn], wide=max(1, precise_auto(conn, x_user).get("scanned") or 1), suppliers=turn)
        return jsonify(view)
    return _precise_open(read)


@app.post("/api/precise/prefs")
def precise_prefs():
    """{바꿀 값만} — 만들 것 켜기/끄기 · 쇼츠 색·글꼴."""
    def write(conn, x_user, via_token, data):
        if not data or not all(k in PRECISE_PREFS and _precise_pref_ok(k, v) for k, v in data.items()):
            return _precise_bad("설정 값을 다시 골라 주세요.")
        conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)",
                     ("precise:" + x_user, json.dumps({**_precise_prefs(conn, x_user), **data, "film": 1}), now()))
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


def _precise_main(raw):
    """메인 상품 하나 — 읽지 못하면 None."""
    it, sid = _precise_cand(raw), _gift_supplier_id(raw) if isinstance(raw, dict) else ""
    return it and it["price"] and sid and {
        "item_no": it["item_no"], "title": it["title"], "price": it["price"], "thumb": it["thumb"], "supplier_id": sid, "queue_id": _int_or_none(raw.get("queue_id")),
        "supplier_name": _label(raw.get("supplier_name"), 60), "count": {"n": 1, "from": ""}, "gift": None, "go": False, "on": False,
        "cands": {"state": "asked", "items": []}, **_precise_blank()} or None


@app.post("/api/precise/mains")
def precise_mains():
    """{items:[{item_no, title, price, thumb, supplier_id, supplier_name, queue_id}]} — 직접 고른 메인 상품(세트 수 × 3 까지)을 이번에 만들 결합으로. 고르는 순간 추가 상품 찾기를 시작한다."""
    def write(conn, x_user, via_token, data):
        rows, (want, _, _, top) = data.get("items"), _precise_state(conn, x_user)
        if not isinstance(rows, list) or not 1 <= len(rows) <= top:
            return _precise_bad("한 번에 %d개까지 고를 수 있어요." % top)
        items = [_precise_main(raw) for raw in rows]
        if not all(items):
            return _precise_bad("상품 정보를 읽지 못했어요 — 다시 골라 주세요.")
        nos = {i["item_no"] for i in items}
        if len(nos) != len(items):
            return _precise_bad("같은 상품을 두 번 골랐어요.")
        old = {d["item_no"]: d for d in _precise_docs(conn, x_user)}
        if any(d["go"] and (d["item_no"] in nos or (d["gift"] or {}).get("item_no") in nos) for d in old.values()):
            return _precise_bad("이미 만들고 있는 상품이에요.", "GIFT_IN_SET", 409)
        for it in items:                                    # 추천에 있던 상품이면 찾아 둔 추가 상품을 그대로 쓴다
            _precise_put(conn, x_user, {**old.get(it["item_no"], it), "off": False, "skip": False, "by_me": True})
        rest = [d["item_no"] for d in old.values() if d.get("on") and not d["go"] and d["item_no"] not in nos]       # 앞서 고른 짝은 자리가 남는 만큼 그대로
        _precise_choose(conn, x_user, _precise_docs(conn, x_user), nos | set(rest[:top - len(nos)]))
        _precise_want(conn, x_user, dict(want, asked=want["sets"]))      # 직접 고르기 시작했으면 그만큼만 만들 수도 있다
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/want")
def precise_want():
    """{sets(1~5)?, suppliers:[{queue_id, supplier_name}]?} — 몇 세트를 어느 공급사에서. 줄이면 뒤 짝부터, 공급사를 바꾸면 다른 공급사의 짝이 예비로 돌아간다(직접 고른 것은 남는다)."""
    def write(conn, x_user, via_token, data):
        want, on, _, _ = _precise_state(conn, x_user)
        sets, shops = data.get("sets", want["sets"]), data.get("suppliers", want["suppliers"])
        if type(sets) is not int or not 1 <= sets <= PRECISE_SETS or not isinstance(shops, list) or len(shops) > 500 or not all(isinstance(s, dict) and type(s.get("queue_id")) is int for s in shops):
            return _precise_bad("세트 수와 공급사를 다시 골라 주세요.")
        shops = [{"queue_id": s["queue_id"], "supplier_name": _label(s.get("supplier_name"), 60)} for s in shops]
        nos, look = {s["queue_id"] for s in shops}, _precise_look(conn, x_user)
        stay = sorted((d for d in on if not nos or d.get("by_me") or d.get("queue_id") in nos), key=lambda d: _precise_rank(look, d))[:sets * PRECISE_PLAN["items"]]
        _precise_choose(conn, x_user, _precise_docs(conn, x_user), {d["item_no"] for d in stay})
        if not _precise_note(conn, x_user, "one_list"):      # 0.1.24 전에는 예약도 이 공급사만 썼다 — 되돌릴 수 있게 그때 값을 남긴다
            _precise_note(conn, x_user, "want_before", json.dumps(want["suppliers"], ensure_ascii=False))
            _precise_note(conn, x_user, "one_list", str(now()))
        _precise_want(conn, x_user, dict(want, sets=sets, suppliers=shops, asked=0 if len(stay) < len(on) and sets >= want["sets"] else want["asked"]))
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/scan")
def precise_scan():
    """[상품결합] — 예비에서 먼저 채우고, 모자란 만큼만 피클에 부탁한다. {stop:true} = 그만 찾고 지금까지 된 것으로."""
    def write(conn, x_user, via_token, data):
        left, stop = 0 if data.get("stop") is True else _precise_fill(conn, x_user), data.get("stop") is True
        want, on, _, _ = _precise_state(conn, x_user)
        _precise_want(conn, x_user, dict(want, asked=want["sets"], had=len(on), round=0, calls=0 if stop else now()))
        _precise_scan(conn, x_user, now() if left > 0 else 0)
        _precise_note(conn, x_user, "scan_by", "")
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/pairs")
def precise_pairs():
    """{items:[{메인 상품 칸, cands:[추가 상품 후보 — 어울리는 순], count:{n, from}}], done?} — 피클이 지은 짝. 정해지는 대로 나눠 올려도 된다 — 오는 대로 빈 자리를 채운다.
    같은 짝이 다시 오면 개수·크기·사진만 고친다. 앱이 채운 짝에 빈 cands 가 오면 상세를 보고 뺀 것이라 그 짝을 거둔다. 회원이 고르거나 뺀 상품은 건드리지 않는다. more = 아직 모자라니 다른 메인 상품으로 한 번 더."""
    def write(conn, x_user, via_token, data):
        rows = data.get("items")
        if not via_token:
            return _precise_bad("피클만 결과를 올릴 수 있습니다.", "FORBIDDEN", 403)
        if not isinstance(rows, list) or len(rows) > PRECISE_SCAN:
            return _precise_bad("items 는 %d개까지입니다." % PRECISE_SCAN)
        look, old, kept = _precise_look(conn, x_user), {d["item_no"]: d for d in _precise_docs(conn, x_user)}, []
        fresh = not any(not d["go"] and not d.get("off") for d in old.values())
        for raw in rows:
            doc = _precise_main(raw)
            was = old.get(doc["item_no"]) if doc else None
            if not doc or was and (was["go"] or was.get("off") or was.get("by_me")):
                continue
            cands, subs = raw.get("cands"), []
            for c in ({**(_precise_cand(c) or {"why": ""}), **_precise_seen(c)} for c in (cands if isinstance(cands, list) else []) if isinstance(c, dict)):
                if c["why"] and c["item_no"] != doc["item_no"] and c["item_no"] not in {s["item_no"] for s in subs} and _precise_worth(look, doc, c):
                    subs.append(c)
            if was and was.get("on") and cands == [] and (was["gift"] or {}).get("by") == "auto":
                conn.execute("DELETE FROM precise_jobs WHERE x_user=? AND item_no=?", (x_user, doc["item_no"]))
                _pair_drop(conn, x_user, "adv", doc["item_no"], was["gift"]["item_no"])
                was = None
            if was and (was.get("on") or was.get("skip")):  # 이미 화면에 올라간 짝 — 바꾸지 않고 자세한 것만 채운다
                if was["gift"] and was["gift"].get("by") == "auto" and subs and subs[0]["item_no"] == was["gift"]["item_no"]:
                    _precise_found(was, subs, raw)
                    was.update(_precise_seen(raw))
                    _precise_put(conn, x_user, was)
                continue
            if subs or price_of(look, doc["price"], None, doc["item_no"])["ok"]:       # 맞는 추가 상품이 없으면 «추가 상품 없음»으로 권한다
                _precise_found(doc, subs, raw)
                doc.update(_precise_seen(raw))
                _precise_put(conn, x_user, doc)
                kept.append(doc["item_no"])
        scan, auto = _precise_scan(conn, x_user), _precise_note(conn, x_user, "scan_by") == "auto"
        if auto and scan:                                   # 예약이 부탁한 것은 예비로만 쌓인다 — 회원이 고르던 결합은 그대로
            if data.get("done") is True:
                _precise_scan(conn, x_user, 0)
                if not rows:                                # 더 볼 메인 상품이 없다 — 모자란 채로 간다
                    precise_auto(conn, x_user, dict(precise_auto(conn, x_user), scanned=AUTO_SCANS))
            return jsonify(ok=True, kept=kept, more=False)
        if fresh or scan:                                   # 회원은 바꿀 것만 누른다
            _precise_fill(conn, x_user, sure=not scan)
        want, on, _, top = _precise_state(conn, x_user)
        if fresh and not scan:
            _precise_want(conn, x_user, dict(want, asked=want["sets"]))
        if data.get("done") is True:
            more = bool(scan) and len(on) < top and len(on) > want["had"] and want["round"] + 1 < PRECISE_ROUNDS
            _precise_want(conn, x_user, dict(want, asked=want["sets"], refill=False, had=len(on), round=want["round"] + 1 if more else 0))
            _precise_scan(conn, x_user, scan if more else 0)
            return jsonify(ok=True, kept=kept, more=more)
        return jsonify(ok=True, kept=kept)
    return _precise_open(write)


def _precise_ask(action, build, view, before=None):
    """냥허브에서 읽기만 — 1차로 거른 상품 · 내 공급사 목록."""
    def read(conn, x_user, via_token, data):
        if before:
            before(conn, x_user)
        message = second_call(conn, x_user, ("precise",), action, build())
        return jsonify(dict(view(message["res"], _precise_look(conn, x_user)), ok=True)) if message.get("ok") else second_fail(message)
    return _precise_open(read)


def _precise_list(res, key, view):
    rows = res.get(key) if isinstance(res.get(key), list) else []
    return [v for v in (view(r) for r in rows if isinstance(r, dict)) if v]


@app.get("/api/precise/pool")
def precise_pool():
    """?queue_id=&page=&q= — AI 없이 규칙으로 1차로 거른 메인 상품감과 혼자 팔 때 남는 돈(money). 거르는 일은 냥허브가 미리 해 둔다."""
    word = _label(request.args.get("q"), 40)

    def item(r, look):
        c = _precise_cand(dict(r, item_no=r.get("no")))
        return c and not brand_in(c["title"]) and {"queue_id": _int_or_none(r.get("queue_id")), **{k: c[k] for k in ("item_no", "title", "price", "thumb")}, "money": _precise_doc_money(look, c)}
    gone = {}

    def left(conn, x_user):                                 # 이미 만들었거나 뺀 메인 상품은 «남은 상품»에서 뺀다
        for d in _precise_docs(conn, x_user):
            if d["go"] or d.get("off"):
                gone[d.get("queue_id")] = gone.get(d.get("queue_id"), 0) + 1
    return _precise_ask("precise_pool", lambda: {**{k: int(v) for k, v in request.args.items() if k in ("queue_id", "page") and v.isdigit()}, **({"q": word} if word else {})}, lambda res, look: {
        "suppliers": _precise_list(res, "suppliers", lambda r: {"queue_id": _int_or_none(r.get("queue_id")), "supplier_id": _text(r.get("supplier_id"), 64),
                                                                "supplier_name": _label(r.get("supplier_name"), 60), "state": _text(r.get("state"), 12),
                                                                "mains_total": max(0, (_set_count(r.get("mains_total")) or 0) - gone.get(_int_or_none(r.get("queue_id")), 0))}),
        "mains": _precise_list(res, "mains", lambda r: item(r, look) if word in (_text(r.get("title"), 200) or "") else None), "has_more": bool(res.get("has_more"))}, left)


@app.get("/api/precise/suppliers")
def precise_suppliers():
    """?q=&page= — 냥허브에 등록해 둔 내 공급사. 담기는 POST api/sourcing/quick-add."""
    return _precise_ask("supplier_mine", lambda: {"q": _label(request.args.get("q"), 40), "page": _int_or_none(request.args.get("page")) or 1}, lambda res, look: {
        "items": _precise_list(res, "items", lambda r: {"supplier_id": _text(r.get("supplier_id"), 64), "supplier_name": _label(r.get("supplier_name"), 60),
                                                        "queue_id": _int_or_none(r.get("queue_id")), "total": _set_count(r.get("total_products")) or 0, "queued": r.get("queued") is True}),
        "has_more": bool(res.get("has_more"))})


@app.post("/api/precise/fetch")
def precise_fetch():
    """{queue_id} — 방금 담은 공급사의 상품 목록을 받는다. 한 번에 몇 초씩이라 state 가 fetching 이면 화면이 retry_after 초 뒤 다시 부른다."""
    def go(conn, x_user, via_token, data):
        message = second_call(conn, x_user, ("precise",), "supplier_queue_fetch", {"queue_id": _int_or_none(data.get("queue_id")) or 0}, read_timeout=REQ_BUDGET)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        done = res.get("progress") if isinstance(res.get("progress"), dict) else {}
        return jsonify(ok=True, state=_text(res.get("state"), 12), items=_set_count(res.get("items")) or _set_count(done.get("items")) or 0,
                       wait=min(60, max(2, _int_or_none(res.get("retry_after")) or 5)), message=_label(res.get("message"), 80))
    return _precise_open(go, lock=False)                    # 바깥을 기다리는 동안 내 DB 를 잠그지 않는다


@app.get("/api/precise/item")
def precise_item():
    """?item_no=&sub= — 크게 보기: 메인 상품이나 추가 상품 하나의 크기·구성과 상세 사진 주소. 피클이 받아 둔 것만 — 없으면 빈 목록."""
    def read(conn, x_user, via_token, data):
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == request.args.get("item_no")), None)
        hit = next((g for g in [doc] + doc["cands"]["items"] if g["item_no"] == request.args.get("sub", doc["item_no"])), None) if doc else None
        if not hit:
            return _precise_bad("상품을 찾지 못했어요.", "NOT_FOUND", 404)
        return jsonify(ok=True, spec=hit.get("spec", ""), pics=hit.get("pics", []))
    return _precise_open(read)


@app.get("/api/precise/gifts")
def precise_gifts():
    """?item_no=&q=&page= — 추가 상품 [모두 보기]: 같은 공급사에서 규칙으로 거른 추가 상품감 전체(상한 안). 남는 돈까지 셈해 준다."""
    def read(conn, x_user, via_token, data):
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == request.args.get("item_no")), None)
        if not doc:
            return _precise_bad("상품을 찾지 못했어요.", "NOT_FOUND", 404)
        look, used, word = _precise_look(conn, x_user), _precise_used(conn, x_user) | {doc["item_no"]}, _label(request.args.get("q"), 40)
        cap = _precise_cap(look, doc["price"], doc["item_no"])
        message = second_call(conn, x_user, ("precise",), "precise_pool", {
            "queue_id": doc["queue_id"] or 0, "kind": "subs", "price_max": cap or None, "q": word, "page": _int_or_none(request.args.get("page")) or 1})
        if not message.get("ok"):
            return second_fail(message)
        rows = _precise_list(message["res"], "subs", lambda r: _precise_cand(dict(r, item_no=r.get("no"))))
        return jsonify(ok=True, has_more=bool(message["res"].get("subs_has_more")), items=[
            dict(c, money=_precise_doc_money(look, doc, c)) for c in rows if c["item_no"] not in used and not brand_in(c["title"]) and _precise_fits(look, doc, c) and word in c["title"]])
    return _precise_open(read)


def _precise_seen(raw):
    """크게 보기에 쓸 것 — 크기·구성 글과 상세 사진 주소(https 만)."""
    pics = raw.get("pics") if isinstance(raw.get("pics"), list) else []
    return {"spec": _label(raw.get("spec"), 100), "pics": [u for u in (_https_url(u) for u in pics[:PRECISE_PICS]) if u]}


def _precise_found(doc, items, data):
    """찾은 추가 상품 후보와 메인 상품 개수를 담고 1순위를 골라 둔다 — 회원은 바꿀 것만 누른다."""
    doc["cands"] = {"state": "ready" if items else "none", "items": items[:PRECISE_CANDS[1]], "note": _label(data.get("note"), 80)}
    count = data.get("count") if isinstance(data.get("count"), dict) else {}
    if _int_or_none(count.get("n")) in range(1, 21) and doc["count"]["from"] != "회원":
        doc["count"] = {"n": _int_or_none(count["n"]), "from": count.get("from") if count.get("from") in PRECISE_KNOWN[:3] else ""}
    if items:
        doc.update(gift={**items[0], "count": 1, "by": "auto"}, bare=False)
        if doc["photo"].get("style") == "bare":
            doc.update(_precise_blank(("photo",) + PRECISE_USES_PHOTO, doc["photo"]))
        doc["photo"]["style"] = _precise_way(doc)
    else:                                                   # 맞는 추가 상품이 없으면 억지로 붙이지 않는다
        _precise_bare(doc)


def _precise_low(conn, x_user, used=0):
    """예비가 절반 아래로 줄었으면 채워 달라고 적어 둔다 — 피클이 다음에 일할 때 한 번에 채운다(그것만으로 피클을 부르지 않는다). used = 곧 빠질 것."""
    want, _, spare, _ = _precise_state(conn, x_user)
    if (len(spare) - used) * 2 < want["sets"]:
        _precise_want(conn, x_user, dict(want, refill=True))


def _precise_act(conn, x_user, doc, data):
    """회원이 누른 것 하나 → 오류 글 | ''."""
    act, photo = data.get("act"), doc["photo"]
    if doc["go"] and (act in ("on", "swap", "pick", "count", "way") or act == "ask" and data.get("part") == "cands"):
        return "만들기를 시작하면 결합을 바꿀 수 없어요."
    if act == "way":                                        # 함께 찍기 | 사은품으로 붙이기
        if data.get("v") not in PRECISE_WAYS or not doc["gift"]:
            return "그림 방식을 다시 골라 주세요."
        doc["way"] = photo["style"] = data["v"]
    elif act == "ask":
        part = data.get("part")
        if part == "cands":
            doc["cands"].update(state="asked", note="")
        elif part in PRECISE_MAKES and part != "photo" and doc[part]["state"] in ("failed", "none", "ready"):
            doc[part] = {"state": ""}
        else:
            return "지금은 다시 할 수 없어요."
    elif act == "pick" and data.get("bare") is True:
        _precise_bare(doc)
    elif act == "pick":
        own = _precise_cand(data.get("item"))               # [모두 보기]에서 고른 추가 상품 — 후보 끝에 하나만 붙여 둔다
        if own and own["item_no"] != doc["item_no"] and _precise_fits(_precise_look(conn, x_user), doc, own) \
                and own["item_no"] not in {c["item_no"] for c in doc["cands"]["items"]}:
            doc["cands"].update(state="ready", items=[c for c in doc["cands"]["items"] if not c.get("own")] + [{**own, "own": True}])
        hit = next((c for c in doc["cands"]["items"] if c["item_no"] == _item_no(data.get("gift_item_no"))), None)
        if not hit:
            return "후보에 없는 상품이에요."
        if hit["item_no"] in _precise_used(conn, x_user, doc["item_no"]):
            return "이번에 만드는 메인 상품이라 추가 상품으로 쓸 수 없어요."
        if (doc["gift"] or {}).get("item_no") != hit["item_no"]:
            doc.pop("way", None)                            # 다른 상품이면 추천도 새로
        doc.update(gift={**hit, "count": 1, "by": "me"}, bare=False)
        doc.update(_precise_blank(("photo",) + PRECISE_USES_PHOTO, photo, _precise_way(doc)))
    elif act == "count":
        n = _int_or_none(data.get("n"))
        if n is None or not 1 <= n <= 20:
            return "개수는 1~20개로 넣어 주세요."
        if n != doc["count"]["n"]:
            doc.update(_precise_blank(photo=photo, style=_precise_way(doc)))
            if doc.get("bare"):
                _precise_bare(doc)
        doc["count"] = {"n": n, "from": "회원"}
    elif act == "on" and not doc["go"]:
        want, on, _, top = _precise_state(conn, x_user)
        if data.get("v") is True and len({d["item_no"] for d in on} | {doc["item_no"]}) > top:
            return "한 번에 %d개까지 만들 수 있어요. 바꿀 결합을 골라 주세요." % top
        doc.update(on=data.get("v") is True, skip=data.get("v") is not True)
    elif act == "swap" and doc.get("on") and not doc["go"]:       # 다른 결합 — 이 짝은 예비 맨 뒤로, 그 자리에 예비(to 를 주면 그것)
        _, _, spare, _ = _precise_state(conn, x_user)
        to = _item_no(data.get("to"))
        after = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == to and not d["go"] and not d.get("on") and not d.get("off") and (d["gift"] or d.get("bare"))), None) if to else next(iter(spare), None)
        if not after:
            return "바꿔 넣을 예비가 없어요."
        doc.update(on=False, skip=True)
        _precise_put(conn, x_user, doc)                       # 먼저 내린다 — 잠깐이라도 둘 다 서 있으면 세트 수가 하나 늘어난다
        _precise_put(conn, x_user, {**after, "on": True, "skip": False})
        _precise_low(conn, x_user, used=0 if after.get("skip") else 1)
    elif act == "off":                                    # 이 짝 빼기 — 다음에 찾을 때도 다시 권하지 않는다. 상품은 대기열에 그대로 있다
        if _send_state(_send_of(doc, send_biz(conn, x_user)[0])) != "wait":
            return "이미 보낸 상품이에요."
        if doc["go"]:
            pay_drop(conn, x_user, doc, "requeue")
        was = doc.get("on")
        doc.update(_precise_blank(), go=False, on=False, off=True, hold="", listed=False, ask=False)
        if was:                                             # 고른 짝을 빼면 예비가 바로 들어온다
            _precise_put(conn, x_user, doc)
            spare = next(iter(_precise_state(conn, x_user)[2]), None)
            if spare:
                _precise_put(conn, x_user, {**spare, "on": True})
            _precise_low(conn, x_user)
    elif act in ("redraw", "circle") and doc.get("bare"):
        return "추가 상품이 없는 상품은 원본 사진을 그대로 써요."
    elif act in ("redraw", "circle"):
        if photo["state"] not in ("ready", "ok", "failed"):
            return "지금 그리는 중이에요."
        style = "circle" if act == "circle" else photo["style"]
        if style == "together" and photo["tries"] >= PRECISE_DRAWS:
            return "함께 찍기는 한 상품에 %d장까지예요. 추가 상품 붙이기로 바꾸거나 이 상품을 빼 주세요." % PRECISE_DRAWS
        doc.update(_precise_blank(("photo",) + PRECISE_USES_PHOTO, photo, style), hold=doc.get("hold") and "새 그림을 확인해 주세요")
    else:
        return "알 수 없는 요청이에요."
    return ""


@app.post("/api/precise/make")
def precise_make():
    """[만들기] — 고른 결합 전부. 여기서부터 결합은 확정이다. 피클의 {auto:true} 는 예약이 고른 묶음(booked)만 — 회원이 고르던 결합은 건드리지 않는다."""
    def write(conn, x_user, via_token, data):
        by = _pay_by(via_token, data)
        docs = pay_open(conn, x_user, [d for d in _precise_docs(conn, x_user) if _pay_ready(d, by)])
        if not docs:
            return _precise_bad("만들 상품이 없어요. 상품을 다시 골라 주세요.", "NOT_NOW", 409)
        if not _precise_run(conn, x_user)["state"]:          # 지난번에 적어 둔 «끝나면 기본»은 이번 것이 아니다
            _precise_note(conn, x_user, "next", "")
        auto = precise_auto(conn, x_user) if by == "booked" else {}
        if auto.get("state") == "run":                       # 예약이 만드는 묶음 — 확인을 기다리지 않는다
            precise_auto(conn, x_user, dict(auto, made=auto["made"] + [[d["item_no"] for d in docs]], units=auto["units"] + pay_cost(conn, [dict(d, on=True, go=False) for d in docs]), scanned=0))
            _precise_note(conn, x_user, "once", "")          # «이번 세트만»은 여기까지
        began = now()                                        # 한 세트는 같은 때로 적는다 — 오늘 세트를 이것으로 묶어 센다
        for d in docs:
            _precise_put(conn, x_user, {**d, "go": True, "on": False, "booked": False, "hold": "", "go_at": began, "auto": auto["at"] if auto.get("state") == "run" else 0})
        for d in _precise_docs(conn, x_user):                # 앞 묶음에서 못 만든 상품의 안내는 여기까지
            if d.get("back"):
                _precise_put(conn, x_user, {**d, "back": ""})
        if by == "booked":
            return jsonify(_precise_view(conn, x_user))
        for d in _precise_docs(conn, x_user):                # 넘겨 본 짝도 다음 세트에는 다시 권한다
            if d.get("skip") and not d["go"]:
                _precise_put(conn, x_user, {**d, "skip": False})
        _precise_want(conn, x_user, dict(_precise_want(conn, x_user), asked=0, calls=0))
        _precise_scan(conn, x_user, 0)
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(pay_mark, lock=False) or pay_after(_precise_open(write))


@app.post("/api/precise/cancel")
def precise_cancel():
    """기본을 기다리던 예약을 거둔다 — 아직 세트권을 쓰지 않은 상품만 고른 짝으로 되돌린다."""
    def write(conn, x_user, via_token, data):
        for d in _precise_docs(conn, x_user):
            if d["go"] and not any(d[p]["state"] or d[p].get("at") for p in PRECISE_MAKES) and pay_drop(conn, x_user, d, "keep"):
                _precise_put(conn, x_user, {**d, "go": False, "on": True})
        return jsonify(_precise_view(conn, x_user))
    return pay_after(_precise_open(write))


@app.post("/api/precise/first")
def precise_first():
    """[먼저 시작] — 소식이 끊긴 기본 세트를 더 기다리지 않는다. 도는 세트는 건너뛸 수 없다."""
    def write(conn, x_user, via_token, data):
        if not _precise_run(conn, x_user)["lost"]:
            return _precise_bad("기본이 아직 돌고 있어요. 끝나면 저절로 시작해요.", "NOT_NOW", 409)
        _precise_note(conn, x_user, "first", _precise_basic(conn, x_user)["run_id"])
        _precise_note(conn, x_user, "held", str(now()))
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/next")
def precise_next():
    """{on} — 정밀이 끝나면 기본을 이어서 시작할지. 마지막 결과의 답(then)으로 피클이 받고, 기본 세트가 시작되면 지워진다."""
    def write(conn, x_user, via_token, data):
        _precise_note(conn, x_user, "next", "1" if data.get("on") is True else "")
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/keep")
def precise_keep():
    """{item_nos:[..]} — 마지막 확인. 다 만들어진 상품만 받는다(다시 그리는 상품은 빼고 먼저 보낼 수 있다)."""
    def write(conn, x_user, via_token, data):
        nos, prefs = data.get("item_nos"), _precise_prefs(conn, x_user)
        docs = {d["item_no"]: d for d in _precise_docs(conn, x_user)}
        if not isinstance(nos, list) or not nos or not all(
                isinstance(n, str) and n in docs and _precise_stage(docs[n], prefs) == "look" and docs[n]["photo"]["state"] == "ready" for n in nos):
            return _precise_bad("아직 확인할 수 없는 상품이 있어요. 화면을 다시 봐 주세요.", "NOT_NOW", 409)
        for n in nos:
            docs[n]["photo"]["state"] = "ok"
            docs[n].update(hold="", listed=True)             # 보류한 상품을 회원이 보고 보내기로 했다. listed = 가공내역에 넣었다(다시 만드는 동안에도 거기 남는다)
            _precise_put(conn, x_user, docs[n])
        return jsonify(_precise_view(conn, x_user))
    return _precise_open(write)


@app.post("/api/precise/do")
def precise_do():
    """{item_no, act: on(v)|swap(to?)|way(v)|off|ask(part)|pick(gift_item_no, item? | bare)|count(n)|redraw|circle} — 회원이 누른 것."""
    def write(conn, x_user, via_token, data):
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
        if not doc:
            return _precise_bad("고른 상품이 아니에요.", "NOT_FOUND", 404)
        error = _precise_act(conn, x_user, doc, data)
        if error:
            return _precise_bad(error, "NOT_NOW", 409)
        _precise_put(conn, x_user, doc)
        _precise_sweep(conn, x_user)
        return jsonify(_precise_view(conn, x_user))
    return pay_after(_precise_open(write))


def _precise_checked(box, check):
    """그림을 회원에게 보이기 전에 — 개수·모양이 틀리거나 크기가 ±10% 밖이면 한 번은 저절로 다시 그린다(그래도 상품마다 3장까지)."""
    drew = box["style"] == "together"
    box.update(tries=box["tries"] + drew, check={k: check.get(k) is True for k in ("count", "shape", "size")})
    wrong = not (box["check"]["count"] and box["check"]["shape"])
    if drew and not box.get("again") and box["tries"] < PRECISE_DRAWS and (wrong or not box["check"]["size"]):
        box.update(state="", again=True, spare=None if wrong else {"file": box["file"], "files": box["files"], "check": box["check"]})
        return
    if wrong and box.get("spare"):                      # 다시 그린 것이 더 나쁘다 — 크기만 아쉬웠던 앞 그림을 보인다
        box.update(box["spare"])
    elif wrong:                                         # 개수·모양이 틀린 그림은 보낼 수 없다
        box.update(state="failed", note=_label(check.get("note"), 80) or "원본과 다르게 그려졌어요")
    box["spare"] = None


def _precise_result(conn, x_user, doc, data):
    """피클이 만든 결과 하나를 담는다 → 오류 글 | ''."""
    part, prefs, no = data.get("part"), _precise_prefs(conn, x_user), doc["item_no"]
    if part not in PRECISE_PARTS:
        return "part 는 %s 중 하나입니다." % "·".join(PRECISE_PARTS)
    box = doc[part]
    if part not in _precise_todo(doc, prefs):
        return "지금 부탁한 일이 아닙니다 — GET api/precise 의 todo 를 다시 보세요."      # 회원이 그새 추가 상품을 바꿨다
    if data.get("start") is True and _precise_basic(conn, x_user):
        return "기본 세트가 도는 중이에요 — 그 세트를 끝낸 다음 시작하세요."
    if data.get("start") is True:                       # 지금 이 일을 시작한다 — 화면의 «지금 단계»와 걸린 시간이 여기서 나온다
        box["at"] = now()
        return ""
    _precise_timed(conn, x_user, _precise_clock(doc, part), box)
    if data.get("failed"):
        box.update(state="failed", note=_label(data.get("failed"), 80))
        return ""
    if part == "cands":
        look, mains, items = _precise_look(conn, x_user), _precise_used(conn, x_user) | {no}, []
        for raw in data.get("items") if isinstance(data.get("items"), list) else []:
            c = _precise_cand(raw)
            if c and _precise_fits(look, doc, c) and c["item_no"] not in mains and c["item_no"] not in {i["item_no"] for i in items}:
                items.append(c)
        _precise_found(doc, items, data)
        return ""
    if part == "naming":
        name = _label(data.get("name"), 80)
        if not name:
            return "name 에 상품명이 필요합니다."
        box.update(state="ready", name=name)
        return ""
    if part == "attrs":
        rows = []
        for raw in data.get("rows") if isinstance(data.get("rows"), list) else []:
            row = {k: _label(raw.get(k), 60) for k in ("market", "name", "value", "from")} if isinstance(raw, dict) else {}
            if row.get("market") in PRECISE_MARKETS and row["name"] and row["value"] and row["from"]:     # 근거 없는 값은 담지 않는다
                rows.append(row)
        box.update(state="ready" if rows else "none", rows=rows[:60])
        return ""
    files = [_precise_save(x_user, no, part + str(i) if part == "extra" else part, v)
             for i, v in enumerate(data.get("files") if isinstance(data.get("files"), list) else [], 1)]
    if not files or not all(files) or len(files) > (4 if part == "extra" else 1):
        return "files 는 그림(추가 이미지는 4장까지)이나 MP4 하나입니다 — 조각으로 올렸으면 빠진 조각이 없는지 보세요."
    box.update(state="ready", file=files[0], files=files, note="")
    if part == "photo":
        _precise_checked(box, data.get("check") if isinstance(data.get("check"), dict) else {})
    if part == "shorts":
        cover = _precise_save(x_user, no, "cover", data.get("cover"))
        small = _precise_save(x_user, no, "small", data.get("small"))      # 앱에서 트는 가벼운 것 — 없으면 원본을 튼다
        box.update(cover=cover, small=small, title=_label(data.get("title"), 40), color=_label(data.get("color"), 20),
                   font_missed=dict(PRECISE_FONTS).get(data.get("font_missed"), ""))      # 고른 글꼴을 못 받아 기본체로 만들었다 — 화면이 알린다
    return ""


@app.post("/api/precise/clip")
def precise_clip():
    """{off: bool, item_no?, folder?} 피클 — 쇼츠를 회원의 드라이브에 정리하려 했는데 연결이 안 돼 있었나, 정리했으면 그 폴더 번호 · {hide:true} 회원이 안내를 닫았다(다시 안 뜬다)."""
    def write(conn, x_user, via_token, data):
        if data.get("hide") is True:
            _precise_note(conn, x_user, "clip_hide", "1")
        elif via_token and isinstance(data.get("off"), bool):
            _precise_note(conn, x_user, "clip_off", "1" if data["off"] else "")
            doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
            if doc and doc["shorts"].get("state") == "ready" and re.fullmatch(r"[A-Za-z0-9_-]{10,80}", str(data.get("folder") or "")):
                doc["shorts"]["folder"] = data["folder"]
                _precise_put(conn, x_user, doc)
        else:
            return _precise_bad("off 나 hide 를 보내 주세요.")
        return jsonify(ok=True)
    return _precise_open(write)


@app.post("/api/precise/result")
def precise_result():
    """{item_no, part, start:true} 시작 · {item_no, part, …} 피클(AI 토큰)이 만든 결과. 화면에서는 부를 수 없다."""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 결과를 올릴 수 있습니다.", "FORBIDDEN", 403)
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
        if not doc:
            return _precise_bad("고른 상품이 아닙니다.", "NOT_FOUND", 404)
        error = _precise_result(conn, x_user, doc, data)
        if error:
            return _precise_bad(error, "NOT_NOW", 409)
        _precise_put(conn, x_user, doc)
        _precise_sweep(conn, x_user)
        return None

    def answer(conn, x_user, via_token, data):              # 완료를 알린 뒤의 할 일 — 못 그린 그림을 한 번 더 그리라는 답이 왔을 수 있다
        pay_sync(conn, x_user)
        doc, run = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no")))), _precise_run(conn, x_user)
        return jsonify(ok=True, item_no=doc["item_no"], todo=_precise_todo(doc, _precise_prefs(conn, x_user)),
                       then="basic" if run["next"] and not run["state"] else "")
    return _precise_open(pay_start, lock=False) or _precise_open(write) or _precise_open(answer, lock=False)


@app.route("/api/precise/piece", methods=["GET", "POST"])
def precise_piece():
    """POST {sha, i, data?} 조각 하나 올리기(피클만) → {have:[받은 차례]} — data 없이 부르면 어디까지 받았나만. 다 올린 뒤 결과의 files 에 piece:<sha>.
    GET ?name=&i= 만들어 둔 그림·영상 한 조각 → {n, data}."""
    def write(conn, x_user, via_token, data):
        sha, i = data.get("sha"), _int_or_none(data.get("i"))
        if not via_token:
            return _precise_bad("피클만 올릴 수 있습니다.", "FORBIDDEN", 403)
        if not isinstance(sha, str) or not re.match(r"^[0-9a-f]{64}$", sha):
            return _precise_bad("sha 는 파일 내용의 SHA-256 입니다.")
        have = _precise_pieces(x_user, sha)
        if data.get("data") is not None:
            try:
                raw = base64.b64decode(data["data"], validate=True)
            except (TypeError, ValueError):
                raw = b""
            if not raw or len(raw) > PRECISE_PIECE or i not in range(PRECISE_FILE_MAX["mp4"] // (64 * 1024)):
                return _precise_bad("조각은 %dKB 까지입니다." % (PRECISE_PIECE // 1024))
            path = os.path.join(_precise_dir(x_user), "up", "%s-%d" % (sha, i))
            with open(path + ".tmp", "wb") as fp:
                fp.write(raw)
            os.replace(path + ".tmp", path)
            have[i] = path
        return jsonify(ok=True, have=sorted(have))

    def read(conn, x_user, via_token, data):
        name, i = request.args.get("name") or "", _int_or_none(request.args.get("i")) or 0
        path = os.path.join(_precise_dir(x_user), name)
        if not PRECISE_FILE_RE.match(name) or not os.path.isfile(path):
            return _precise_bad("파일을 찾지 못했습니다.", "NOT_FOUND", 404)
        size = os.path.getsize(path)
        with open(path, "rb") as fp:
            fp.seek(max(0, i) * PRECISE_PIECE)
            return jsonify(ok=True, n=-(-size // PRECISE_PIECE), data=base64.b64encode(fp.read(PRECISE_PIECE)).decode())
    return _precise_open(write if request.method == "POST" else read, lock=False)


@app.post("/api/precise/saved")
def precise_saved():
    """{item_no, name, of?} — 확인을 마친 상품을 스피드고 마이박스에 저장했다(피클만). 이 기록이 있는 상품만 보낸다. 그림이나 추가 상품이 바뀌면 다시 저장해야 한다.
    name = 스피드고에 적은 이름 · of = 저장을 시작할 때 본 앱의 이름. 그새 회원이 이름을 고쳤으면 409 — 옛 이름을 «저장됨»으로 적지 않는다."""
    def write(conn, x_user, via_token, data):
        if not via_token:
            return _precise_bad("피클만 올릴 수 있습니다.", "FORBIDDEN", 403)
        if PRECISE_LOCK.get("save"):
            return _precise_bad("아직 저장할 수 없어요. " + PRECISE_LOCK["save"], "LOCKED", 409)
        biz, why = send_biz(conn, x_user)
        doc = next((d for d in _precise_docs(conn, x_user) if d["item_no"] == _item_no(data.get("item_no"))), None)
        if not biz or not doc or not doc["go"] or _precise_stage(doc, _precise_prefs(conn, x_user)) != "ok":
            return _precise_bad(why or "확인을 마친 상품이 아닙니다.", "NOT_NOW", 409)
        put, mine = _text(data.get("name"), 200).strip(), (doc.get("naming") or {}).get("name") or ""
        if put and mine and put != mine:
            if data.get("of") != mine if "of" in data else doc["naming"].get("reworded"):
                return _precise_bad("저장하는 동안 회원이 이름을 고쳤습니다 — 새 이름으로 다시 저장하세요." if "of" in data else "회원이 고친 이름은 앞 판 스크립트로 저장할 수 없습니다 — 되풀이하지 말고, 앱의 [업데이트]를 먼저 하라고 알리세요.", "NAME_CHANGED", 409)
            doc["naming"].update(name=put)                  # 저장하면서 고친 이름 — 화면과 스피드고가 같게
        doc.setdefault("saved", {})[biz] = _precise_key(doc)
        doc["name"] = _label(data.get("name"), 80) or doc.get("name", "")
        _precise_put(conn, x_user, doc)
        return jsonify(ok=True, item_no=doc["item_no"])
    return _precise_open(write)


@app.get("/api/precise/file/<box>/<name>")
def precise_file(box, name):
    """만든 그림 — <img> 요청에는 X-User 가 실리지 않아 주소(사람 해시 + 내용 해시)를 아는 것으로만 가린다. 영상은 한 번에 못 보내 GET api/precise/piece 로."""
    path = os.path.join(data_base(), "precise", box, name)
    if not PRECISE_SHOW or not re.match(r"^[0-9a-f]{24}$", box) or not PRECISE_FILE_RE.match(name) or not name.endswith("jpg") or not os.path.isfile(path):
        return _precise_bad("파일을 찾지 못했습니다.", "NOT_FOUND", 404)
    res = send_file(path, mimetype="image/jpeg", conditional=True)
    res.headers["Cache-Control"] = "private, max-age=86400"
    return res
