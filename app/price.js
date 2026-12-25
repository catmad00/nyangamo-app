// price.js — 판매가 셈(화면용). app/nyangamo_price.py 와 같은 셈이다 — 한쪽을 고치면 다른 쪽도(scripts/test_price.py 가 1원까지 견준다). 까닭과 설명은 그쪽에 있다.
// nyPrice.pick({cost, ship, extra, market, margin, cap, pair_best, own}) · nyPrice.all({cost, ship, extra, markets, margin, cap, pair_best, own: {마켓: 회원 템플릿}})
var nyPrice = (function () {
  "use strict";
  var MARGIN = 25, CAP = 200000, CAP_LOW = 50000, SAFE = 10, BEST_PLUS = 10, SHIP = 3000, SHIP_FEE = 33, EXTRA = 10000;
  var FEE = { smartstore: 66, coupang: 120, elevenst: 130, gmkt: 130, iac: 130, lotteon: 130 };
  var FEE_GUESS = ["smartstore", "elevenst", "iac", "lotteon"];
  var DISCOUNT = { smartstore: 5, coupang: 5, elevenst: 6, gmkt: 4, iac: 4, lotteon: 5 };
  var STEPS = [18, 21, 24, 27, 31], ADD = 2000;

  function ceil(a, b) { return Math.ceil(a / b); }
  function or(v, d) { return v == null ? d : v; }
  function won(n) { return String(n).replace(/\B(?=(\d{3})+$)/g, ",") + "원"; }

  function tiers(market, margin, cap) {
    margin = or(margin, MARGIN); cap = or(cap, CAP);
    var f = FEE[market], d = DISCOUNT[market], m = Math.max(margin, SAFE) * 10, base = 1000 - f - MARGIN * 10, rest = 1000 - f - m, out = {};
    function put(name, rate, add) { out[name] = { rate: rate / 100, add_price: add, discount: d, free: true }; }
    var add = 100 * ceil(ADD / 100 * (f + m) * base, rest * (f + MARGIN * 10));
    STEPS.forEach(function (s) { put("t" + s, 10 * ceil((s + (market === "smartstore" ? 0 : 2)) * base, rest), add); });
    var a = (1000 - f) * (100 - d), rate = ceil(1e7, a), edge = Math.max(0, Math.floor(cap * rest / m) - SHIP);
    [["cap", 0], ["cap+", EXTRA]].forEach(function (h) {
      put(h[0], rate, 100 * Math.max(0, ceil(((cap + h[1]) * 1000 + f * SHIP) * 10000 - (rate * a - 1e7) * edge, 10000 * a)));
    });
    var low = 1000 - f - SAFE * 10, b = low * (100 - d), frate = ceil(1e7, b), fedge = Math.floor(CAP_LOW * low / (SAFE * 10)) - SHIP;
    [["floor", 0], ["floor+", EXTRA]].forEach(function (h) {
      put(h[0], frate, 100 * Math.max(0, ceil((h[1] * 1000 + (f + SAFE * 10) * SHIP) * 10000 - (frate * b - 1e7) * fedge, 10000 * b)));
    });
    return out;
  }

  function keep(pay, margin, cap) { return Math.max(ceil(pay * SAFE, 100), Math.min(ceil(pay * margin, 100), cap)); }

  function calc(tpl, cost, ship, market) {
    var base = 10 * ceil(cost * Math.round(tpl.rate * 100) + 100 * tpl.add_price, 1000);
    var pay = 10 * ceil(base * (100 - tpl.discount), 1000) + (tpl.free ? ship : 0), fee = ceil(pay * FEE[market], 1000);
    return { tpl: tpl, pay: pay, fee: fee, left: pay - fee - cost - (tpl.free ? ship : ceil(ship * SHIP_FEE, 1000)) };
  }

  function steps(cost, ship, market, margin, cap) {
    var t = tiers(market, margin, cap), rows = {}, out = {};
    Object.keys(t).forEach(function (k) { rows[k] = calc(t[k], cost, ship, market); });
    var top = rows["t" + STEPS[STEPS.length - 1]].pay;
    Object.keys(rows).forEach(function (k) {
      if (rows[k].pay <= top && (k.indexOf("floor") !== 0 || rows[k].pay * SAFE >= cap * 95)) out[k] = rows[k];
    });
    return out;
  }

  function why(cost, ship, extra, room, single) {
    if (!cost || cost <= 0) return "도매가를 몰라 판매가를 정하지 못했어요";
    if (extra && single) return room ? "추가 상품이 비싸서 정한 마진이 안 남아요. " + won(room) + "까지 붙일 수 있어요" : "추가 상품을 붙이면 정한 마진이 안 남아요. 단품으로는 팔 수 있어요";
    return ship > SHIP ? "배송비가 " + won(ship) + "이라 정한 마진이 안 남아요" : "이 가격으로는 정한 마진이 안 남아요";
  }

  function all(q) {
    var markets = q.markets, own = q.own || {}, margin = or(q.margin, MARGIN), cap = or(q.cap, CAP), extra = q.extra || 0, cost = q.cost, known = !!cost && cost > 0;
    var shipGuess = q.ship == null, send = or(q.ship, SHIP), goals = (q.pair_best && extra && BEST_PLUS ? [margin + BEST_PLUS] : []).concat([margin]);
    function roomOf(r) { return r.left - keep(r.pay, margin, cap); }
    function holds(r, goal, more) { return r.left - more >= keep(r.pay, goal, cap); }
    var mine = markets.filter(function (m) { return !own[m]; }), by = {}, pick = null, room = 0;
    if (known) mine.forEach(function (m) { by[m] = steps(cost, send, m, margin, cap); });
    var both = known && mine.length ? Object.keys(by[mine[0]]).filter(function (k) { return mine.every(function (m) { return by[m][k]; }); }) : [];
    function total(k) { return mine.reduce(function (n, m) { return n + by[m][k].pay; }, 0); }
    function keeps(goal, more) { return both.filter(function (k) { return mine.every(function (m) { return holds(by[m][k], goal, more); }); }); }
    goals.forEach(function (goal) {
      var good = pick ? [] : keeps(goal, extra);
      if (good.length) pick = [good.reduce(function (a, b) { return total(b) < total(a) ? b : a; }), goal];
    });
    both.forEach(function (k) { room = Math.max(room, Math.min.apply(null, mine.map(function (m) { return roomOf(by[m][k]); }))); });
    var single = keeps(margin, 0).length > 0, rows = {};
    markets.forEach(function (m) {
      var feeGuess = FEE_GUESS.indexOf(m) >= 0, r = null, tier = "", goal = null, mroom = room, msingle = single;
      if (own[m]) {
        tier = "own"; mroom = 0; msingle = false;
        if (known) {
          r = calc({ rate: own[m].rate, add_price: own[m].add_price, discount: own[m].discount, free: own[m].free }, cost, send, m);
          mroom = Math.max(0, roomOf(r)); msingle = holds(r, margin, 0);
          goals.forEach(function (g) { if (goal === null && holds(r, g, extra)) goal = g; });
        }
      } else if (pick) { tier = pick[0]; goal = pick[1]; r = by[m][tier]; }
      else if (known) r = by[m]["t" + STEPS[STEPS.length - 1]];
      var ok = goal !== null, left = r ? r.left - extra : 0;
      rows[m] = { ok: ok, tier: r ? tier : "", tpl: r && tier ? r.tpl : null, price: r ? r.pay : 0, fee: r ? r.fee : 0, left: left, left_pct: r ? Math.floor(left * 1000 / r.pay) / 10 : 0,
        goal: ok ? goal : margin, gift_room: mroom, guess: feeGuess || shipGuess || !!(own[m] && own[m].guess), fee_guess: feeGuess, ship_guess: shipGuess, why: ok ? "" : why(cost, send, extra, mroom, msingle) };
    });
    var rest = markets.filter(function (m) { return m !== "coupang"; }), need = mine.length ? mine : rest.length ? rest : markets;
    var must = need.concat(markets.filter(function (m) { return own[m] && m !== "coupang" && need.indexOf(m) < 0; }));
    var bad = must.filter(function (m) { return !rows[m].ok; })[0];
    function least(key, none) { return must.length ? Math.min.apply(null, must.map(function (m) { return rows[m][key]; })) : none; }
    return { ok: must.length > 0 && !bad, tier: pick ? pick[0] : must.length && !mine.length && !bad ? "own" : "", goal: least("goal", margin), gift_room: least("gift_room", 0),
      guess: markets.some(function (m) { return rows[m].guess; }), skip: markets.filter(function (m) { return !rows[m].ok && must.indexOf(m) < 0; }), rows: rows, why: bad ? rows[bad].why : "" };
  }

  function pick(q) {
    var one = {}, own = {};
    Object.keys(q).forEach(function (k) { one[k] = q[k]; });
    if (q.own) own[q.market] = q.own;
    one.markets = [q.market]; one.own = own;
    return all(one).rows[q.market];
  }

  return { pick: pick, all: all, tiers: tiers };
})();
