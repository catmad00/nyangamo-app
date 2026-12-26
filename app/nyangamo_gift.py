# nyangamo_gift.py — 냥아모 백엔드 조각(공급사 추가 상품 — 켜기·가격대·후보·AI 고르기). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

# ---------- 공급사 추가 상품 — 사용자는 공급사 켜기 + 가격대만, 추가 상품은 상품마다 AI 가 고른다 ----------
#   AI 토큰도 받는다(피클이 가공 중 candidates → gift_pick 을 부른다 · 가이드 «추가 상품 고르기»).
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
GIFT_NEVER = re.compile("성인용품|콘돔|딜도|오나홀|러브젤|섹스")
# 남의 상표·캐릭터 — 새로 고르는 상품에만 쓴다(이미 만들었거나 올린 상품은 내리지 않는다). 평범한 말과 겹치는 이름(반스타킹·대리석 마블·폴로 넥·프라다 원단·샤넬 라인)은 빼거나 뒤 낱말로 가른다.
# 전자제품 이름은 «아이폰 호환»처럼 어디에 맞는지 알리는 말이라 넣지 않는다
BRAND_RE = re.compile("(?:나이키|아디다스|뉴발란스|언더아머|노스페이스|아크테릭스|파타고니아|룰루레몬|라코스테|랄프로렌|타미힐피거|캘빈클라인|스투시|슈프림|톰브라운|몽클레어|구찌|루이비통|에르메스|버버리|발렌시아가|발렌티노|"
                      "보테가베네타|크리스찬디올|까르띠에|롤렉스|크록스|스타벅스|프라다(?!천|원단|소재)|샤넬(?!라인|트위드|자켓|재킷))(?!호환|전용|용)|"
                      "포켓몬|피카츄|산리오|헬로키티|쿠로미|시나모롤|마이멜로디|폼폼푸린|디즈니|미키마우스|미니마우스|곰돌이푸(?!쉬|시)|스누피|도라에몽|짱구는|짱구캐릭터|카카오프렌즈|뽀로로|티니핑|스파이더맨|어벤져스|슈퍼마리오|지브리|토토로")
BRAND_EN_RE = re.compile(r"(?<![a-z])(?:nike|adidas|new balance|under armour|the north face|arc'?teryx|patagonia|lululemon|lacoste|ralph lauren|tommy hilfiger|calvin klein|stussy|thom browne|hood by air|moncler|gucci|louis vuitton|hermes|"
                         r"burberry|balenciaga|valentino|chanel|christian dior|cartier|rolex|crocs|starbucks|pokemon|pikachu|sanrio|hello kitty|disney|snoopy|doraemon|super mario)(?![a-z])", re.I)


def brand_in(title):
    """상품명에 든 남의 상표·캐릭터 이름 | ''."""
    hit = BRAND_RE.search(title.replace(" ", "")) or BRAND_EN_RE.search(title)
    return hit[0] if hit else ""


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
        if GIFT_NEVER.search(it["title"].replace(" ", "")) or brand_in(it["title"]):
            continue
        name = " ".join(re.sub(r"\[[^\]]*\]|\([^)]*\)|\|", " ", it["title"]).split())[:GIFT_PROMPT_NAME]
        key = name.replace(" ", "")[:4]
        opt = " ".join((it.get("opt_name") or "").replace("|", " ").split())[:12]
        line = "%s|%s|%s" % (it["item_no"], (name or it["item_no"]) + ("·" + opt if opt else ""), "" if it["price"] is None else it["price"])
        (rest if key in seen else first).append(line)
        seen.add(key)
    return (first + rest)[:GIFT_PROMPT_MAX]


# ---------- 상품결합 설정(서버 features.gift_global) — 켜기/끄기만 서버에 둔다 ----------
#   추가 상품 값의 한도는 앱이 정한다(아래 pair_cap — 최소 마진과 회원의 «추가 상품 한도 %»). 서버도 자기 식(비율·최대 금액)으로 한 번 더 거르므로, 최대 금액은 한 번 끝까지 열어 두고
#   한도는 add_price 칸에 실어 보낸다 — 서버의 상한 = min(최대 금액, max(add_price, 판매가 × 비율)).
GIFT_GLOBAL_FEATURE = ("gift_global",)
FEATURE_WAIT["gift_global"] = "상품결합 설정은 서버 배포 대기 중입니다."
GIFT_RATIO_FEATURE = "gift_min_margin"      # ratio_pct 0 을 받는 서버 — gift_pick_ratio 만 켜진 서버는 1~30 만 받는다
GIFT_OLD = {"ratio_pct": 5, "max_price": 10000, "min_price": 0}      # 예전 방식(settings_view 의 old_way)의 처음 값 — 서버와 같은 값
GIFT_SET_PRICE_MAX = 100000          # 서버가 받는 가장 큰 값(includes/gift-suppliers.php GIFT_PRICE_MAX)


def gift_settings_view(raw, old=False):
    """통합 설정에서 쓰는 것만. 옛 비율·최대 금액은 예전 방식 회원만 읽는다."""
    raw = raw if isinstance(raw, dict) else {}
    room = _int_or_none(raw.get("max_price"))
    out = {"active": raw.get("active") is True, "max_price": room if room is not None and 0 <= room <= GIFT_SET_PRICE_MAX else GIFT_SET_PRICE_MAX}
    if old:
        for key, top in (("ratio_pct", 30), ("max_price", GIFT_SET_PRICE_MAX), ("min_price", GIFT_SET_PRICE_MAX)):
            v = _int_or_none(raw.get(key))
            out[key] = v if v is not None and 0 <= v <= top else GIFT_OLD[key]
    items = _int_or_none(raw.get("active_items"))      # 추가 상품이 이미 붙은 상품 수 — 설정을 바꿔도 그대로 나간다
    if items is not None and items >= 0:
        out["active_items"] = items
    return out


# ---------- 예전 방식(old_way) — 최소 마진을 직접 저장하기 전의 기본모드. 셈은 앞 판과 같아야 한다(tests/test_app.py OldWay 가 견준다) ----------
def gift_old_way(conn, x_user):
    return settings_view(_settings_row(conn, x_user))["old_way"]


def _gift_add_price(conn, x_user):
    """스피드고 세팅 추가금액(원) — 예전 방식 한도의 바닥."""
    return _setup_prefs_from(_json((_setup_row(conn, x_user) or {"prefs_json": ""})["prefs_json"]))["add_price"]


def gift_cap(settings, add_price, sale_price):
    """예전 방식의 (한도 원, 근거 add_price|ratio|max) — 판매가를 모르면 비율 몫은 0."""
    ratio = (sale_price or 0) * settings["ratio_pct"] // 100
    base, why = (ratio, "ratio") if ratio > (add_price or 0) else (add_price or 0, "add_price")
    return (settings["max_price"], "max") if base > settings["max_price"] else (base, why)


def _gift_sale(conn, x_user, biz_id, data, item_no):
    """예전 방식의 본품 판매가 — 보낸 sale_price › 보낸 supply_price 로 계산 › 가공 기록의 판매가·공급가 › None."""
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
    return int(-(-round(supply * prefs["rate"] + prefs["add_price"], 4) // 10) * 10)


def gift_old_top(conn, x_user):
    """예전 방식 회원의 서버 «최대 금액» — 서버가 이보다 비싼 추가 상품을 받지 않으므로 정밀도 이 안에서 고른다. 못 읽었으면 처음 값."""
    row = conn.execute("SELECT payload FROM gift_cache WHERE x_user=? AND cache_key='settings' ORDER BY fetched_at DESC LIMIT 1", (x_user,)).fetchone()
    return gift_settings_view(_json(row["payload"]) if row else None, True)["max_price"]


# ---------- 상품의 판매가 — 셈은 nyangamo_price.py 한 곳. 여기는 회원의 설정·마켓·배송비를 모아 넘기기만 한다 ----------
SHIP_KEEP = 30 * 86400               # 초 — 알아낸 배송비를 쓰는 기간
MARGIN_EXAMPLES = (5000, 10000, 20000, 30000, 50000)
GIFT_WON_MAX = 10000                 # 원 — 본품이 비싸도 추가 상품은 여기까지(회원이 바꾸지 않는다)
GIFT_ROOM_UNIT = 100                 # 화면에 보이는 사은품 한도는 이 아래를 버린다(올리면 정한 마진이 깨진다)
GIFT_ASK_MAX = 60                    # 한 번에 물어보는 공급가 수
STEP_RE = re.compile(r"^nyang-(t\d\d|cap\+?|floor\+?)-(\d{1,2})-(\d{5,7})$")      # 판매가 단계 번호 — 단계·최소 마진·한도. 이것만으로 마켓마다의 템플릿 값이 정해진다


def ship_save(conn, x_user, rows):
    """서버가 준 [{no|item_no, ship_fee}] 에서 배송비를 적는다. 칸이 없으면 모르는 것이라 적지 않는다(0 은 무료·착불)."""
    got = [(x_user, _item_no(r.get("no") or r.get("item_no")), _int_or_none(r.get("ship_fee")), now()) for r in rows if isinstance(r, dict)]
    conn.executemany("INSERT OR REPLACE INTO item_ship(x_user, item_no, ship, at) VALUES(?,?,?,?)", [g for g in got if g[1] and g[2] is not None and 0 <= g[2] <= GIFT_SET_PRICE_MAX])
    conn.execute("DELETE FROM item_ship WHERE at<?", (now() - SHIP_KEEP,))


def gift_cost(look, item_no, gift_no, price):
    """추가 상품에 드는 돈 — 값 + 한 상자로 보낼 때 더 비싼 배송비가 붙는 몫(어느 쪽이 붙는지 몰라 덜 남는 쪽으로 센다)."""
    ships = look.get("ships", {})
    base = ships.get(item_no, PRICE_SHIP)
    return price + max(0, ships.get(gift_no, base) - base)


def own_templates(state, prefs, report=None):
    """켜 둔 마켓에서 회원이 쓰는 대표 템플릿. 못 읽은 값은 앱 설정으로, 배송비 칸은 «포함»으로 치고(덜 남는 쪽) guess=True.
    report = 보내기 전에 읽은 템플릿 묶음들 — 세팅 점검을 한 적이 없으면 어느 마켓으로 나갈지를 여기서 안다(스마트스토어만 세면 다른 마켓에서 마진이 모자라도 모른다)."""
    report = report or {}
    sent = {m for g in report.values() for m, r in g.items() if r.get("status") != "off"}
    seen = {m["market"]: m for m in state.get("markets") or []}
    rows = []
    for e in setup_effective(prefs):
        read = (seen.get(e["market"], {}).get("templates") or {}).get("default") or (report.get("basic") or {}).get(e["market"]) or {}
        known = read.get("rate") is not None and read.get("add_price") is not None
        rows.append((seen.get(e["market"], {}).get("switch"), {
            "market": e["market"], "label": e["label"], "rate": read["rate"] if known else e["rate"],
            "add_price": read["add_price"] - (read.get("del_price") or 0) if known else e["add_price"],
            "discount": PRICE_DISCOUNT[e["market"]] if read.get("discount") is None else read["discount"],
            "free": read.get("free") is not False,
            "guess": not known or read.get("discount") is None or read.get("free") is None}))
    return [t for switch, t in rows if switch is True] or [t for switch, t in rows if switch is None and t["market"] in sent] or [t for _s, t in rows if t["market"] == "smartstore"]


def margin_look(conn, x_user):
    """판매가를 셈할 때 쓰는 값 — 앱 설정 + own(켠 마켓의 회원 템플릿) + ships(아는 배송비)."""
    row = _setup_row(conn, x_user)
    return {**settings_view(_settings_row(conn, x_user)),
            "ships": {r["item_no"]: r["ship"] for r in conn.execute("SELECT item_no, ship FROM item_ship WHERE x_user=? AND at>?", (x_user, now() - SHIP_KEEP))},
            "own": own_templates((_json(row["state_json"]) if row else None) or {}, _setup_prefs_from(_json(row["prefs_json"]) if row else None), _send_report(conn, x_user)["groups"])}


def price_of(look, supply, gift=None, item_no="", gift_no="", best=False):
    """상품 하나의 판매가 — price_all 의 답 그대로. gift None = 단품, 숫자 = 그 값의 추가 상품을 붙임(늘 무료배송으로 센다).
    권장가격이면 쿠팡만 회원 템플릿으로 세고 모자라면 쿠팡만 뺀다(skip). 권장가격을 끈 회원은 모든 마켓이 회원 템플릿이고, 빼고 보내지 않으므로 하나라도 모자라면 ok 가 아니다."""
    steps = look["nyang_price"]
    own = {t["market"]: dict(t, free=gift is not None or t["free"]) for t in look["own"] if own_only(t["market"]) or not steps}
    got = price_all(supply, look.get("ships", {}).get(item_no), gift_cost(look, item_no, gift_no, gift) if gift else 0, [t["market"] for t in look["own"]], look["min_margin"], look["margin_cap"], best, own)
    if not steps and got["skip"]:
        got.update(ok=False, tier="", why=got["why"] or got["rows"][got["skip"][0]]["why"], skip=[])
    if not steps:
        got["gift_room"] = min(r["gift_room"] for r in got["rows"].values())
    return got


def price_lean(got):
    """보낼 마켓 가운데 가장 적게 남는 (마켓, 줄)."""
    return min(((m, r) for m, r in got["rows"].items() if m not in got["skip"]), key=lambda x: x[1]["left_pct"])


def pair_room(look, supply, item_no=""):
    """최소 마진이 남는 가장 큰 금액(원) — 이미 정한 짝은 여기까지 그대로 둔다."""
    room = price_of(look, supply, 0, item_no)["gift_room"]
    return min(room, look["gift_top"]) if "gift_top" in look else room


def pair_cap(look, supply, item_no=""):
    """새로 고르는 추가 상품의 한도(원) — 최소 마진이 남고, 본품 공급가의 gift_pct% 와 GIFT_WON_MAX 안. 0 이면 붙이지 않는다."""
    return min(pair_room(look, supply, item_no), supply * look["gift_pct"] // 100, GIFT_WON_MAX)


def pair_kept(conn, x_user, item_no, gift_no):
    """전에 정해 둔 짝인가 — 한도를 낮춰도 바꾸지 않는다(가공 기록 · 정밀 상품 · 매겨 둔 짝)."""
    return any(p.get("item_no") == gift_no for kind in PAIR_KINDS for p in _pair_marks(conn, x_user, kind, {item_no}).get(item_no, {}).get("picks") or []) \
        or any((d["gift"] or {}).get("item_no") == gift_no for d in _precise_docs(conn, x_user) if d["item_no"] == item_no) \
        or conn.execute("SELECT 1 FROM curation_logs WHERE x_user=? AND item_no=? AND gift_enabled=1 AND gift_item_no=?", (x_user, item_no, gift_no)).fetchone() is not None


def pair_paid(look):
    """추가 상품이 붙은 상품이 배송비를 따로 받는 회원 템플릿으로 나가는 마켓 이름들 — 보내기 전에 알린다. 회원 템플릿은 고치지 않는다."""
    return [t["label"] for t in look["own"] if not t["free"] and (own_only(t["market"]) or not look["nyang_price"])]


def margin_view(look):
    """설정 카드에 보이는 예 — 한 줄이 한 경우다: 공급가에 사은품을 한도까지 붙였을 때의 판매가와 남는 돈(공급가 + 사은품 + 배송비 + 수수료 + 남는 돈 = 판매가).
    한도는 켠 마켓 모두에서 지켜지는 값(100원 아래 버림, 0 이면 사은품 없이). 판매가는 스마트스토어(꺼 둔 회원은 켠 첫 마켓)의 것."""
    market = next((t["market"] for t in look["own"] if t["market"] == "smartstore"), look["own"][0]["market"])

    def row(supply):
        room = pair_cap(look, supply) // GIFT_ROOM_UNIT * GIFT_ROOM_UNIT
        r = price_of(look, supply, room)["rows"][market]
        return {"supply": supply, "gift_room": room, "pay": r["price"], "fee": r["fee"], "left": r["left"]}
    return {"rows": [row(s) for s in MARGIN_EXAMPLES], "market": SEND_LABELS[market], "ship": PRICE_SHIP, "fee_pct": PRICE_FEE[market] / 10, "guess": any(t["guess"] for t in look["own"] if own_only(t["market"]) or not look["nyang_price"])}


def send_low(look, supply, gift=0, item_no="", gift_no="", best=False):
    """이대로면 정한 마진이 안 남는 마켓 {label, pct, guess, why, skip} | None. skip = 그 마켓만 빼고 보낸다."""
    if not supply or supply <= 0:
        return None
    got = price_of(look, supply, gift or None, item_no, gift_no, best)
    bad = [(m, r) for m, r in got["rows"].items() if not r["ok"]]
    if not bad:
        return None
    m, r = min(bad, key=lambda x: x[1]["left_pct"])
    return {"label": SEND_LABELS[m], "pct": int(r["left_pct"] // 1), "guess": r["guess"], "why": r["why"], "skip": m in got["skip"]}


# ---------- 보낼 단계 — 상품에 적어 두고, 빠진 마켓만 다시 보낼 때 같은 값을 쓴다 ----------
def step_id(got, look):
    return "nyang-%s-%d-%d" % (got["tier"], look["min_margin"], look["margin_cap"])


def step_want(step, market):
    """단계 번호 → 그 마켓에 만들 템플릿 {title, rate, add_price, discount, free} | None(회원 템플릿으로만 보내는 마켓)."""
    if own_only(market):
        return None
    tier, margin, cap = STEP_RE.match(step).groups()
    want = price_tiers(market, int(margin), int(cap))[tier]
    return {"title": price_title(want), **want}


def step_pick(look, supply, gift=None, item_no="", gift_no="", best=False, kept=""):
    """보낼 상품의 {step, skip, why} — step 은 묶음 번호(권장가격을 끈 회원은 basic), 못 보내면 '' 와 까닭.
    kept = 앞서 일부 마켓에 보낼 때 적어 둔 단계 — 그때의 최소 마진과 한도로 아직 지켜지면 그대로, 그새 도매가가 올라 모자라면 새로 고른다."""
    if not look["nyang_price"]:
        return {"step": "basic", "skip": [], "why": ""}
    got = price_of(look, supply, gift, item_no, gift_no, best)
    if kept and STEP_RE.match(kept):
        margin, cap = (int(v) for v in STEP_RE.match(kept).groups()[1:])
        extra = gift_cost(look, item_no, gift_no, gift) if gift else 0
        rows = {t["market"]: price_pick(supply, look.get("ships", {}).get(item_no), extra, t["market"], margin, cap, own=step_want(kept, t["market"]) or dict(t, free=gift is not None or t["free"])) for t in look["own"]}
        if all(r["ok"] for m, r in rows.items() if not own_only(m)):
            return {"step": kept, "skip": [m for m, r in rows.items() if not r["ok"]], "why": ""}
    return {"step": step_id(got, look) if got["ok"] and got["tier"] != "own" else "basic" if got["ok"] else "", "skip": got["skip"], "why": got["why"]}


def _gift_supply(conn, x_user, biz_id, data, item_no, look):
    """본품 공급가 — 보낸 supply_price › 가공 기록 › 보낸 sale_price 를 스마트스토어 식으로 되돌린 값 › None."""
    supply = _int_or_none(data.get("supply_price"))
    if (supply is None or supply <= 0) and item_no:
        row = _gift_log_row(conn, x_user, biz_id, item_no)
        supply = int(row["supply_price"] or 0) if row is not None else None
    if supply and supply > 0:
        return supply
    sale = _int_or_none(data.get("sale_price"))
    tpl = look["own"][0]
    back = int((sale - tpl["add_price"]) / tpl["rate"]) if sale else 0
    return back if back > 0 else None


def _gift_keep(conn, x_user):
    """서버에도 적어 둘 최소 마진 — 받을 줄 모르는 서버이거나 회원이 설정을 저장한 적이 없으면 None(처음 값으로 서버의 값을 덮지 않게)."""
    row = _settings_row(conn, x_user)
    return settings_view(row)["min_margin"] if row is not None and row["updated_at"] and (health_state(conn).get("features") or {}).get(GIFT_RATIO_FEATURE) is True else None


def _gift_open(biz_id, raw, active, keep=None):
    """서버에 저장할 통합 설정 — 비율은 있던 값 그대로 두고(이 앱은 안 쓴다) 최대 금액만 끝까지 연다. keep = 최소 마진(받는 서버에만)."""
    ratio = _int_or_none((raw or {}).get("ratio_pct"))
    return {"biz_id": biz_id, "active": active, "ratio_pct": ratio if ratio is not None and 0 <= ratio <= 30 else 5, "min_price": 0, "max_price": GIFT_SET_PRICE_MAX,
            **({} if keep is None else {"min_margin": keep})}


def _gift_settings(conn, x_user, biz_id):
    """통합 설정(10분 캐시) — 옛 서버(gift_global 없음)면 None, 읽기 실패면 second_call 실패 dict."""
    old = gift_old_way(conn, x_user)
    cached = conn.execute("SELECT * FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key='settings'",
                          (x_user, biz_id)).fetchone()
    if cached is not None and int(cached["expires_at"] or 0) > now():
        return gift_settings_view(_json(cached["payload"]), old)
    message = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_get", {"biz_id": biz_id})
    if not message.get("ok"):
        return None if message.get("feature_pending") else message
    raw = message["res"].get("settings") or message["res"]
    settings = gift_settings_view(raw, old)
    keep = _gift_keep(conn, x_user)
    if not old and settings["active"] and (settings["max_price"] < GIFT_SET_PRICE_MAX or keep is not None and raw.get("min_margin") != keep):      # 예전의 «최대 금액»을 열고, 바뀐 최소 마진을 적어 둔다
        opened = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_save", _gift_open(biz_id, raw, True, keep), read_timeout=REQ_BUDGET)
        if opened.get("ok"):
            settings["max_price"] = GIFT_SET_PRICE_MAX
    conn.execute("INSERT OR REPLACE INTO gift_cache(x_user, biz_id, cache_key, payload, fetched_at, expires_at)"
                 " VALUES(?,?,'settings',?,?,?)",
                 (x_user, biz_id, json.dumps(settings), now(), now() + GIFT_TTL))
    conn.commit()
    return settings


@app.get("/api/gift/settings")
def gift_settings_get():
    """상품결합 설정 — `global:false` 면 옛 서버(공급사별 켜기·가격대 화면 그대로)."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id = _biz_id_from(data)
        if not biz_id:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자를 먼저 골라 주세요."), 400
        settings = _gift_settings(conn, x_user, biz_id)
        if settings is None:
            return jsonify(ok=True, biz_id=biz_id, **{"global": False})
        if settings.get("ok") is False:
            return second_fail(settings)
        look = margin_look(conn, x_user)
        if look["old_way"]:                            # caps 가 없으면 지침이 settings·default_max 로 셈한다
            return jsonify(ok=True, biz_id=biz_id, settings=settings, default_max=_gift_add_price(conn, x_user), **{"global": True})
        asked = [int(v) for v in _text(data.get("supply"), 1000).split(",") if v.strip().isdigit() and int(v) > 0][:GIFT_ASK_MAX]      # 세트 상품들의 공급가 — AI 가 본품 옆에 적는 한도
        return jsonify(ok=True, biz_id=biz_id, settings={k: v for k, v in settings.items() if k != "max_price"}, margin=margin_view(look),
                       **({"caps": {str(s): pair_cap(look, s) for s in asked}} if asked else {}), **{"global": True})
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
        if not isinstance(data.get("active"), bool):
            return jsonify(ok=False, code="BAD_REQUEST", error="active 는 true/false 입니다."), 400
        got = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_get", {"biz_id": biz_id})       # 비율은 서버에 있는 값 그대로 둔다
        if not got.get("ok"):
            return second_fail(got)
        raw, old = got["res"].get("settings") or got["res"], gift_old_way(conn, x_user)
        body = {"biz_id": biz_id, "active": data["active"], **{k: gift_settings_view(raw, True)[k] for k in GIFT_OLD}} if old \
            else _gift_open(biz_id, raw, data["active"], _gift_keep(conn, x_user))
        message = second_call(conn, x_user, GIFT_GLOBAL_FEATURE, "gift_settings_save", body, read_timeout=REQ_BUDGET)
        if not message.get("ok"):
            return second_fail(message)
        _gift_drop_cache(conn, x_user, biz_id)
        settings = gift_settings_view(message["res"].get("settings") or dict(body))
        return jsonify(ok=True, biz_id=biz_id, settings={k: v for k, v in settings.items() if k != "max_price"})
    finally:
        conn.close()


# ---------- 공급사 적합 기억 — «추가 상품 줄 만한 것 없음»(AI 가 후보 줄을 처음 볼 때 같은 호출 안에서) ----------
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
    """목록에 «후보 없음(자동)» 표시를 얹는다 — 추가 상품 줄이 없는 공급사도 한 줄 만들어 보인다."""
    fit = _gift_fit(conn, x_user, biz_id)
    stub = {"supplier_name": "", "active": True, "min_price": 0, "max_price": None, "picked_count": 0, "updated_at": ""}
    have = {s["supplier_id"] for s in suppliers}
    out = list(suppliers) + [dict(stub, supplier_id=sid) for sid in sorted(set(fit) - have)]
    return [dict(s, fit_none=fit.get(s["supplier_id"]) == "none",
                 mergeable=s.get("mergeable", True) and fit.get(s["supplier_id"]) != "nomerge") for s in out]


@app.get("/api/gift/suppliers")
def gift_suppliers():
    """공급사 추가 상품 목록(사업자마다) — 대기열 공급사 카드의 배지·시트, 가공 중 AI 가 읽는다."""
    conn = db()
    try:
        x_user, _, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id = _biz_id_from(data)
        if not biz_id:
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자를 먼저 골라 주세요."), 400
        if data.get("refresh") not in ("1", "true", "yes"):
            cached = conn.execute(
                "SELECT * FROM gift_cache WHERE x_user=? AND biz_id=? AND cache_key='suppliers'",
                (x_user, biz_id)).fetchone()
            if cached is not None and int(cached["expires_at"] or 0) > now():
                payload = _json(cached["payload"]) or {}
                payload["suppliers"] = _gift_with_fit(conn, x_user, biz_id, payload.get("suppliers") or [])
                return jsonify(ok=True, biz_id=biz_id, cached=True, **payload)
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
        return jsonify(ok=True, biz_id=biz_id, cached=False, **payload)
    finally:
        conn.close()


# 후보 조회는 서버가 도매꾹 목록+상세를 읽어 수 초~수십 초 걸린다 — 기본 응답 대기(3.5초)로는 늘 NETWORK_ERROR 였다.
# 피클은 요청당 10초라 그 안에서 기다리고, 못 받으면 뒤에서 더 길게 받아 캐시에 채운 뒤 «30초 뒤 다시»로 답한다.
GIFT_CAND_READ = 30.0 if os.environ.get("NYANGAMO_PLATFORM") in ("muse", "web") else 8.5
GIFT_WARM_READ = 45.0
GIFT_WARM_RETRY = 30
GIFT_WARN = "추가 상품 조회 실패 · 추가 상품 없이 진행"
GIFT_WAITING = "추가 상품 후보 받는 중 · 잠시 뒤 다시 조회"      # 아직 실패가 아니다 — 뒤에서 받기까지 못 하면 GIFT_WARN
GIFT_NOT_FAIL = ("NOT_MERGEABLE", "GIFT_OFF", "SUPPLIER_OFF", "NO_ROOM")
ERROR_STATUS.update({code: 409 for code in GIFT_NOT_FAIL})       # 추가 상품을 안 붙이는 까닭 — 실패가 아니다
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


GIFT_TOPS = (1000, 3000, 10000, 30000, GIFT_SET_PRICE_MAX)      # 후보를 받는 금액 폭 — 상품마다 한도가 달라도 같은 폭이면 한 번만 받는다


def _gift_key(sid, top):
    """후보 캐시 열쇠 — 받은 금액 폭마다 따로."""
    return "cand:%s:%d" % (sid, top)


def _gift_fetch(conn, x_user, biz_id, sid, read, top):
    """상류에서 후보를 받아 공급사별 10분 캐시에 넣는다 — {ok, payload} 또는 second_call 실패.
    top = 이 금액까지만 받는다 — 서버가 상세를 보는 상품이 10개뿐이라 넓게 받으면 살 수 없는 값에 다 쓴다. 상품마다의 한도는 받은 뒤에 거른다.
    top 0 = 예전 방식: 판매가를 «최대 금액까지 닿는 값»으로 보내 넓게 받는다."""
    body = {"biz_id": biz_id, "supplier_id": sid, "add_price": top}
    settings = _gift_settings(conn, x_user, biz_id)            # 옛 «최대 금액»이 서버에 남아 있으면 연다(예전 방식 회원은 읽기만)
    if not top:
        body["add_price"] = _gift_add_price(conn, x_user)
        if settings and settings.get("ok") is not False:
            body["sale_price"] = settings["max_price"] * 100 // max(settings["ratio_pct"], 1) + 100
    message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_supplier_candidates",
                          body, deadline=time.time() + read + 0.3, read_timeout=read)
    if not message.get("ok"):
        return message
    res = message["res"]
    raw = res.get("items") if isinstance(res.get("items"), list) else []
    items = [i for i in (gift_candidate_view(x) for x in raw) if i][:60]
    ship_save(conn, x_user, raw)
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


def _gift_warm(x_user, biz_id, sid, top):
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


def _gift_cached(conn, x_user, biz_id, sid, top):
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

    공급사와 금액 폭(GIFT_TOPS)마다 10분 캐시 — 세트 안 같은 공급사 상품들이 한 목록을 같이 쓴다.
    본품 공급가를 알면 최소 마진이 남는 금액(cap) 안의 것만, 모르면 받은 그대로 준다.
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
        look = margin_look(conn, x_user)
        supply = _gift_supply(conn, x_user, biz_id, data, item_no, look)
        cap = pair_cap(look, supply, item_no) if supply else None
        sale = _gift_sale(conn, x_user, biz_id, data, item_no) if look["old_way"] else None
        old = _gift_settings(conn, x_user, biz_id) if sale is not None else None      # 예전 방식의 비율·최대 금액 — 판매가를 모르면 받은 그대로 준다
        old = old if old and old.get("ok") is not False else None
        top = 0 if look["old_way"] else next(t for t in GIFT_TOPS if t >= min(GIFT_TOPS[1] if cap is None else cap, GIFT_TOPS[-1]))
        kind = _gift_fit(conn, x_user, biz_id).get(sid)
        if kind:
            _run_warn(conn, x_user, sid, "")
            # «줄 만한 것 없음»·묶음배송 불가로 적힌 공급사 — 30일 동안 서버를 부르지 않는다(분당 5번 한도)
            return jsonify(ok=True, biz_id=biz_id, supplier_id=sid, items=[], total=0, lines=[], cached=True,
                           skipped="no_fit" if kind == "none" else "not_mergeable",
                           why="no_fit 추가 상품 후보 없음(자동)" if kind == "none" else "not_mergeable 묶음배송 불가")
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
                                   error="추가 상품 후보를 받는 중이에요 — %d초 뒤 다시 조회해 주세요." % GIFT_WARM_RETRY), 503
                code = message.get("code")
                if code == "NOT_MERGEABLE":
                    _gift_fit_set(conn, x_user, biz_id, sid, "nomerge")
                if code not in GIFT_NOT_FAIL:                      # 꺼짐·묶음배송 불가는 실패가 아니다(추가 상품 없이 정상 진행)
                    _run_warn(conn, x_user, sid, GIFT_WARN)
                return second_fail(message)
            payload = message["payload"]
        _run_warn(conn, x_user, sid, "")                             # 후보를 받아 갔다 — 앞선 실패 경고는 지운다
        busy = set_work_nos(conn, x_user)                       # 이번 세트에서 본품으로 작업하는 상품은 추가 상품이 될 수 없다
        items = [i for i in payload.get("items") or [] if i.get("item_no") != item_no]
        in_block = sum(1 for i in items if i.get("item_no") in busy)
        items = [i for i in items if i.get("item_no") not in busy]
        none_why = "in_block 후보가 모두 이번 세트 상품" if in_block and not items else payload.get("why") or "price 가격대 안 후보 0개"
        extra = ({} if items else {"why": none_why}) | ({"in_block": in_block} if in_block else {})
        if old:
            cap, basis = gift_cap(old, _gift_add_price(conn, x_user), sale)
            fit = [i for i in items if i.get("price") is not None and old["min_price"] <= i["price"] <= cap]
            extra = {"cap": {"price": cap, "basis": basis}} | ({"in_block": in_block} if in_block else {})
            if not fit:
                extra["why"] = "price 가격대 밖 %d개(상한 %s원)" % (len(items), "{:,}".format(cap)) if items else none_why
            items = fit
        elif cap is not None and not look["old_way"]:
            look = margin_look(conn, x_user)               # 방금 받은 후보의 배송비까지
            fit = [i for i in items if i.get("price") is not None and gift_cost(look, item_no, i["item_no"], i["price"]) <= cap]
            extra = {"cap": {"price": cap, "keep": look["min_margin"]}} | ({"in_block": in_block} if in_block else {})
            if not fit:
                extra["why"] = "no_room 마진 부족" if not cap else "price %s원 안에 든 추가 상품이 없음" % "{:,}".format(cap) if items else none_why
            items = fit
        lines = gift_prompt_lines(items)
        if items and not lines:
            extra["why"] = "excluded 후보 %d개 모두 성인용품·상표나 캐릭터 상품" % len(items)
        if via_token or not item_no:                   # 화면의 [바꾸기](item_no 로 조회)는 세트 진행이 아니다
            live_auto(conn, x_user, "추가 상품 후보 %d개 확인" % len(lines))
        return jsonify(ok=True, biz_id=biz_id, supplier_id=sid, items=items, total=payload.get("total", len(items)),
                       lines=lines, cached=hit, **extra)
    finally:
        conn.close()


def set_work_nos(conn, x_user):
    """지금 도는 세트에서 본품으로 작업하는 상품 = 받은 블록 − 추가 상품으로 건너뛴 것(이미 추가 상품이라 다시 골라도 된다)."""
    run = _open_run(conn, x_user)
    skips = run_skips(run)
    return {no for no in (_json(run["nos"]) if run else None) or [] if no not in skips}


def _gift_log_row(conn, x_user, biz_id, item_no):
    return conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND biz_id=? AND item_no=?",
                        (x_user, biz_id, item_no)).fetchone()


def gift_redo(conn, row):
    """사용자가 추가 상품을 바꾸거나 뺐다 — 배너와 대표이미지에 옛 추가 상품이 남으므로 둘을 다시 만들 요청을 쌓고, 다 끝날 때까지 전송을 막는다.
    REPLACE 로 새 번호를 준다 — 피클이 앞 요청을 처리하던 중이면 그 ack 가 이 요청까지 지우지 않게."""
    conn.executemany("INSERT OR REPLACE INTO curation_regen(x_user, biz_id, item_no, part, created_at) VALUES(?,?,?,?,?)",
                     [(row["x_user"], row["biz_id"], row["item_no"], part, now()) for part in GIFT_REDO_PARTS])
    conn.execute("UPDATE curation_logs SET banner_wait=1 WHERE id=?", (row["id"],))


def gift_needs_check(row):
    """자동 전송이어도 사용자가 볼 추가 상품인가 — «같이 씀»·사진까지 본 «확실한 짝»·사용자가 직접 고른 것·추가 상품 없음은 그냥 보낸다."""
    return bool(row["gift_enabled"]) and not row["gift_why"].startswith(("같이 씀", "확실한 짝", "직접"))


def gift_send_hold(conn, x_user, log_id):
    """추가 상품이 새로 정해진 기록이 자동 전송으로 이미 대기에 올라 있으면 내린다(확인 필요한 것만 · 추가 상품 바로 전송이 켜져 있으면 둔다)."""
    row = conn.execute("SELECT * FROM curation_logs WHERE id=?", (log_id,)).fetchone()
    look = _settings_values(_settings_row(conn, x_user))
    if row["send_state"] == "queued" and gift_needs_check(row) and look["auto_send"] and not look["gift_auto_send"]:
        conn.execute("UPDATE curation_logs SET send_state='', send_queued_at=0 WHERE id=?", (log_id,))


def _gift_no_room(conn, x_user, biz_id, item_no):
    """추가 상품 없이 간다 — 이미 붙은 추가 상품이 있으면 그 기록은 둔다."""
    conn.execute("UPDATE curation_logs SET gift_why='no_room 마진 부족', updated_at=? WHERE x_user=? AND biz_id=? AND item_no=? AND gift_enabled=0", (now(), x_user, biz_id, item_no))
    conn.commit()


@app.post("/api/gift/pick")
def gift_pick():
    """이 상품의 추가 상품을 정한다(AI 가 고름 · 화면 [바꾸기]) — 가공 기록에도 이름·가격·사진·이유를 적는다."""
    conn = db()
    try:
        x_user, via_token, data = _gift_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
        biz_id, sid = _biz_id_from(data), _gift_supplier_id(data)
        item_no, gift_no = _item_no(data.get("item_no")), _item_no(data.get("gift_item_no"))
        if not biz_id or not sid or not item_no.isdigit() or not gift_no.isdigit():
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="사업자·공급사·상품번호·추가 상품 번호(숫자)가 필요합니다."), 400
        precise, look = data.get("precise") is True, _precise_look(conn, x_user)
        supply = _gift_supply(conn, x_user, biz_id, data, item_no, look)
        if precise and not supply:
            return jsonify(ok=False, code="BAD_REQUEST", error="정밀모드는 본품 공급가가 필요합니다."), 400
        old = look["old_way"] and not precise
        cap = (pair_room if pair_kept(conn, x_user, item_no, gift_no) else pair_cap)(look, supply, item_no) if supply and not old else None
        gift_won = _gift_price(data.get("gift_price"))
        if cap is not None and (cap <= 0 or gift_won is not None and gift_cost(look, item_no, gift_no, gift_won) > cap):
            _gift_no_room(conn, x_user, biz_id, item_no)
            return jsonify(ok=False, code="NO_ROOM", cap=cap, error="정한 한도를 지키면 %s 이 추가 상품은 붙이지 않아요."
                           % ("추가 상품에 쓸 돈이 없어" if cap <= 0 else "%s원까지라" % "{:,}".format(cap))), 409
        if not via_token and not rate_ok(conn, x_user, "gift_pick", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 해 주세요."), 429
        if gift_no in set_work_nos(conn, x_user):
            return jsonify(ok=False, code="GIFT_IN_SET", error="이번 세트에서 본품으로 작업하는 상품이라 추가 상품으로 고를 수 없습니다."), 409
        why = gift_why_text(data.get("why"))
        body = {"biz_id": biz_id, "item_no": item_no, "supplier_id": sid, "gift_item_no": gift_no,
                "add_price": min(GIFT_SET_PRICE_MAX, look["basic"]["add_price"] if cap is None else cap)}      # 공급가를 모르면 추가금액까지만
        if old:                                  # 예전 방식 — 서버가 제 비율·최대 금액으로 거른다
            sale = _gift_sale(conn, x_user, biz_id, data, item_no)
            body.update({"add_price": _gift_add_price(conn, x_user)}, **({} if sale is None else {"sale_price": sale}))
        if cap is not None:                      # 서버가 상한·마진을 다시 본다
            tpl = next(iter(price_of(look, supply, cap if gift_won is None else gift_won, item_no, gift_no)["rows"].values()))["tpl"]
            body["sale_price"] = 10 * _ceil(supply * round(tpl["rate"] * 100) + 100 * tpl["add_price"], 1000)
            if precise:
                body["precise"] = True           # 회원의 사은품 설정(기본 모드용)을 보지도 바꾸지도 않는다 — 한도는 앱이 보낸 값으로
            else:
                _gift_settings(conn, x_user, biz_id)           # 옛 «최대 금액»이 서버에 남아 있으면 연다
            if (health_state(conn).get("features") or {}).get(GIFT_RATIO_FEATURE) is True:
                body["ratio_pct"] = 0            # 한도는 add_price 하나로 — 옛 비율이 더 크게 잡지 않게
        if why:
            body["why"] = why
        opt = gift_option(data, "gift_")
        if opt["opt_code"]:
            body["gift_opt_code"] = opt["opt_code"]
        message = second_call(conn, x_user, GIFT_SUPPLIER_FEATURE, "gift_pick", body)
        if not message.get("ok"):
            if message.get("code") == "NO_ROOM":
                _gift_no_room(conn, x_user, biz_id, item_no)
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
