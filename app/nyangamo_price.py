# nyangamo_price.py — app.py 조각: 판매가 셈 한 곳(기본·정밀 공용). 화면은 같은 셈인 app/price.js 를 쓴다 — 한쪽을 고치면 다른 쪽도(scripts/test_price.py 가 숫자를 견준다).
# 회원은 최소 마진 하나만 정한다 → «남길 돈을 지키는 단계 가운데 판매가가 가장 싼 것»을 고른다. 전송 묶음이 상품마다 하나라 단계도 상품마다 하나다(price_all). 규칙의 정본 = docs/today-custom-flow.md §1·§2.
# 결제가 = (도매가 × 배수 + 추가금액)에서 할인을 뺀 것(두 번 다 10원 올림) + 배송비. 배송비에는 배수도 할인도 붙지 않는다(2026-12-25 실제 전송 목록에서 확인).
# 남는 돈 = 결제가 − 수수료(결제가 전체에) − 도매가 − 추가 상품 값 − 배송비. 한 개 주문으로 센다. 광고·반품은 넣지 않는다.
# 소수점 때문에 1원이 어긋나지 않게 모두 정수로 센다: 배수는 100배(1.8 → 180), 수수료는 천분율(6.6% → 66). 나눌 때는 회원이 덜 남는 쪽으로 올린다.
PRICE_MARGIN, PRICE_CAP = 25, 200000           # 처음 값: 최소 마진(%) · 마진 한도(원)
PRICE_CAPS = (50000, 1000000)                  # 회원이 정할 수 있는 마진 한도
PRICE_SAFE = 10                                # 판매가의 이만큼(%)은 한도와 상관없이 늘 남긴다
PRICE_BEST_PLUS = 10                           # 임시(12-25, 아직 정해지지 않음): 찰떡의 목표 마진을 이만큼(%p) 높인다. 0 이면 끈다
PRICE_SHIP = 3000                              # 배송비(원)를 모를 때 쓰는 어림
PRICE_SHIP_FEE = 33                            # 구매자가 따로 낸 배송비에 붙는 수수료(천분율, G마켓 공식 표) — 회원 템플릿만
PRICE_FEE = {"smartstore": 66, "coupang": 120, "elevenst": 130, "gmkt": 130, "iac": 130, "lotteon": 130}      # 천분율, 부가세 포함. 카테고리마다 달라 잡화에서 가장 높은 값
PRICE_FEE_GUESS = ("smartstore", "elevenst", "iac", "lotteon")      # 공식 표를 못 읽어 어림한 마켓(쿠팡·G마켓은 공식 표)
PRICE_DISCOUNT = {"smartstore": 5, "coupang": 5, "elevenst": 6, "gmkt": 4, "iac": 4, "lotteon": 5}      # 우리가 만드는 템플릿의 할인(%) — scripts/speedgo_setup_apply.py DISCOUNT 와 같은 값
COUPANG_OPEN = False                           # 쿠팡 템플릿도 저절로 만드나 — 스피드고에 처음 저장한 것(speedgo_templates.py coupang --apply)을 눈으로 확인한 뒤 연다. 닫혀 있으면 쿠팡은 회원의 대표 템플릿으로 센다
PRICE_STEPS, PRICE_ADD = (18, 21, 24, 27, 31), 2000      # 최소 마진 25% 일 때 스마트스토어 배수(10배) · 추가금액. 다른 마켓은 +0.2배
PRICE_EXTRA = 10000                            # 비싼 상품용에 추가 상품을 붙일 때 — 이 값까지 한 벌로


def _ceil(a, b):
    return -(-a // b)


def own_only(market):
    """이 마켓은 회원의 대표 템플릿으로만 보낸다(우리가 만들지 않는다)."""
    return market == "coupang" and not COUPANG_OPEN


def price_title(want):
    return "[냥아모] 권장가 %g배+%s원" % (want["rate"], "{:,}".format(want["add_price"]))


def price_tiers(market, margin=PRICE_MARGIN, cap=PRICE_CAP):
    """그 마켓의 템플릿 값 {단계: {rate, add_price, discount, free}} — t18~t31 보통 · cap 비싼 상품용 · floor 10% 안전선용(+ 가 붙은 것은 추가 상품을 붙일 때).
    t18~t31 은 최소 마진 25% 일 때의 배수로 지은 이름이다 — 최소 마진이 다르면 배수와 추가금액이 같이 움직인다."""
    f, d, m = PRICE_FEE[market], PRICE_DISCOUNT[market], max(margin, PRICE_SAFE) * 10
    base, rest = 1000 - f - PRICE_MARGIN * 10, 1000 - f - m
    add = 100 * _ceil(PRICE_ADD // 100 * (f + m) * base, rest * (f + PRICE_MARGIN * 10))
    out = {"t%d" % s: (10 * _ceil((s + (0 if market == "smartstore" else 2)) * base, rest), add) for s in PRICE_STEPS}
    a = (1000 - f) * (100 - d)                 # 결제가에서 수수료와 할인을 뺀 몫 — 배수를 이만큼만 두면 도매가가 달라도 남는 돈이 같다
    rate, edge = _ceil(10 ** 7, a), max(0, cap * rest // m - PRICE_SHIP)      # edge = 최소 마진 대신 한도가 걸리기 시작하는 도매가
    for name, extra in (("cap", 0), ("cap+", PRICE_EXTRA)):
        out[name] = rate, 100 * max(0, _ceil(((cap + extra) * 1000 + f * PRICE_SHIP) * 10000 - (rate * a - 10 ** 7) * edge, 10000 * a))
    rest = 1000 - f - PRICE_SAFE * 10
    b = rest * (100 - d)
    rate, edge = _ceil(10 ** 7, b), PRICE_CAPS[0] * rest // (PRICE_SAFE * 10) - PRICE_SHIP      # 가장 낮은 한도에서 셈해 한도와 상관없이 한 벌
    for name, extra in (("floor", 0), ("floor+", PRICE_EXTRA)):
        out[name] = rate, 100 * max(0, _ceil((extra * 1000 + (f + PRICE_SAFE * 10) * PRICE_SHIP) * 10000 - (rate * b - 10 ** 7) * edge, 10000 * b))
    return {k: {"rate": r / 100, "add_price": w, "discount": d, "free": True} for k, (r, w) in out.items()}


def price_keep(pay, margin, cap):
    """이 결제가에서 남겨야 하는 돈 — 최소 마진과 한도 중 작은 쪽, 단 10% 안전선."""
    return max(_ceil(pay * PRICE_SAFE, 100), min(_ceil(pay * margin, 100), cap))


def price_calc(tpl, cost, ship, market):
    """{pay 결제가, fee 수수료, left 추가 상품 값을 빼기 전 남는 돈}. 배송비를 따로 받는 템플릿이면 결제가에 배송비가 없다."""
    base = 10 * _ceil(cost * round(tpl["rate"] * 100) + 100 * tpl["add_price"], 1000)
    pay = 10 * _ceil(base * (100 - tpl["discount"]), 1000) + (ship if tpl["free"] else 0)
    fee = _ceil(pay * PRICE_FEE[market], 1000)
    return {"tpl": tpl, "pay": pay, "fee": fee, "left": pay - fee - cost - (ship if tpl["free"] else _ceil(ship * PRICE_SHIP_FEE, 1000))}


def _price_steps(cost, ship, market, margin, cap):
    """이 도매가에 써도 되는 단계 {단계: price_calc}. 비싼 상품용을 싼 상품에 쓰면 값이 터무니없어진다 → 가장 높은 보통 단계보다 비싸면 뺀다.
    안전선용은 안전선이 걸릴 만큼 비싼 상품에만(5% 여유 — 한도에서 안전선으로 넘어가는 자리가 비지 않게)."""
    rows = {k: price_calc(t, cost, ship, market) for k, t in price_tiers(market, margin, cap).items()}
    top = rows["t%d" % PRICE_STEPS[-1]]["pay"]
    return {k: r for k, r in rows.items() if r["pay"] <= top and (not k.startswith("floor") or r["pay"] * PRICE_SAFE >= cap * 95)}


def _won(n):
    return "{:,}원".format(n)


def _price_why(cost, ship, extra, room, single):
    if not cost or cost <= 0:
        return "도매가를 몰라 판매가를 정하지 못했어요"
    if extra and single:
        return "추가 상품이 비싸서 정한 마진이 안 남아요. %s까지 붙일 수 있어요" % _won(room) if room else "추가 상품을 붙이면 정한 마진이 안 남아요. 단품으로는 팔 수 있어요"
    return "배송비가 %s이라 정한 마진이 안 남아요" % _won(ship) if ship > PRICE_SHIP else "이 가격으로는 정한 마진이 안 남아요"


def price_all(cost, ship, extra, markets, margin=PRICE_MARGIN, cap=PRICE_CAP, pair_best=False, own=None):
    """상품 하나 — 켠 마켓 모두가 지켜지는 가장 싼 단계 하나. ship None = 모름(어림). extra = 추가 상품 값(없으면 0).
    own = {마켓: 회원 템플릿 {rate, add_price, discount, free, guess}} — 단계 대신 그 값으로 센다(쿠팡 · 권장가격을 끈 회원).
    쿠팡만 회원 템플릿이면 쿠팡이 모자라도 나머지는 보낸다: ok 는 True 로 두고 skip 에 쿠팡, rows.coupang.why 에 까닭. ok 가 False 인 줄의 숫자는 «이 값이면 이만큼 모자란다»이다.
    → {ok, tier, goal, gift_room, guess, skip, rows: {마켓: {ok, tier, tpl, price, fee, left, left_pct, goal, gift_room, guess, fee_guess, ship_guess, why}}, why}
    goal = 실제로 맞춘 마진(%). 찰떡의 높은 목표를 못 맞추면 최소 마진으로 내려간다. gift_room = 최소 마진에서 추가 상품에 쓸 수 있는 가장 큰 돈."""
    own, extra, known = own or {}, extra or 0, bool(cost and cost > 0)
    send, ship_guess = PRICE_SHIP if ship is None else ship, ship is None
    goals = ([margin + PRICE_BEST_PLUS] if pair_best and extra and PRICE_BEST_PLUS else []) + [margin]
    room_of = lambda r: r["left"] - price_keep(r["pay"], margin, cap)
    holds = lambda r, goal, more: r["left"] - more >= price_keep(r["pay"], goal, cap)
    mine = [m for m in markets if m not in own]
    steps = {m: _price_steps(cost, send, m, margin, cap) for m in mine} if known else {}
    both = [k for k in next(iter(steps.values()), {}) if all(k in s for s in steps.values())]
    pick = next(([min(good, key=lambda k: sum(steps[m][k]["pay"] for m in mine)), goal] for goal in goals
                 for good in [[k for k in both if all(holds(steps[m][k], goal, extra) for m in mine)]] if good), None)
    room = max([0] + [min(room_of(steps[m][k]) for m in mine) for k in both])
    single = any(all(holds(steps[m][k], margin, 0) for m in mine) for k in both)
    rows = {}
    for m in markets:
        guess = {"fee_guess": m in PRICE_FEE_GUESS, "ship_guess": ship_guess}
        guess["guess"] = guess["fee_guess"] or ship_guess or bool(own.get(m, {}).get("guess"))
        row = {"ok": False, "tier": "", "tpl": None, "price": 0, "fee": 0, "left": 0, "left_pct": 0, "goal": margin, "gift_room": room, **guess, "why": ""}
        if m in own:
            r = price_calc({k: own[m][k] for k in ("rate", "add_price", "discount", "free")}, cost, send, m) if known else None
            mroom, msingle = (max(0, room_of(r)), holds(r, margin, 0)) if r else (0, False)
            row.update(gift_room=mroom)
            tier, goal = "own", next((g for g in goals if r and holds(r, g, extra)), None)
        else:
            mroom, msingle = room, single
            tier, goal = pick or ("", None)
            r = steps[m][tier or "t%d" % PRICE_STEPS[-1]] if known else None      # 안 되면 가장 높은 보통 단계의 값 — 얼마나 모자란지 보이게(tier 와 tpl 은 비운다)
        if goal is None:
            row["why"] = _price_why(cost, send, extra, mroom, msingle)
        if r:
            left = r["left"] - extra
            row.update(tier=tier, tpl=r["tpl"] if tier else None, price=r["pay"], fee=r["fee"], left=left, left_pct=left * 1000 // r["pay"] / 10)
        if goal is not None:
            row.update(ok=True, goal=goal)
        rows[m] = row
    need = mine or [m for m in markets if m != "coupang"] or list(markets)
    must = need + [m for m in markets if m in own and m != "coupang" and m not in need]
    bad = next((rows[m] for m in must if not rows[m]["ok"]), None)
    return {"ok": bool(must) and not bad, "tier": pick[0] if pick else "own" if must and not mine and not bad else "", "goal": min([rows[m]["goal"] for m in must] or [margin]),
            "gift_room": min([rows[m]["gift_room"] for m in must] or [0]), "guess": any(r["guess"] for r in rows.values()),
            "skip": [m for m in markets if not rows[m]["ok"] and m not in must], "rows": rows, "why": bad["why"] if bad else ""}


def price_pick(cost, ship, extra, market, margin=PRICE_MARGIN, cap=PRICE_CAP, pair_best=False, own=None):
    """마켓 하나만 볼 때 — price_all 의 rows 한 줄."""
    return price_all(cost, ship, extra, [market], margin, cap, pair_best, {market: own} if own else None)["rows"][market]


def price_choose(cost, ship, extras, markets, margin=PRICE_MARGIN, cap=PRICE_CAP, own=None):
    """어울리는 순서로 준 추가 상품 [{extra, pair_best}] 에서 지켜지는 첫 것 → (몇째, price_all). 앞의 것이 안 되면 그보다 싼 다음 것, 모두 안 되면 단품(None)."""
    tried = None
    for i, e in enumerate(extras):
        if tried is None or e["extra"] < tried:
            got = price_all(cost, ship, e["extra"], markets, margin, cap, bool(e.get("pair_best")), own)
            if got["ok"]:
                return i, got
            tried = e["extra"]
    return None, price_all(cost, ship, 0, markets, margin, cap, False, own)
