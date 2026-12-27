/**
 * 공급사 대기열 화면 — 순서 목록은 앱 전체에 여기 하나다. 기본·정밀이 이 순서의 «이번 차례»부터 아래로 만든다.
 * 이번 차례(만드는 중이면 도는 곳) / 다음 / 지나온. 공급사마다 큰 단추는 상태에 맞는 하나이고, 가끔 쓰는 일은 ⋯ 창 한 곳(more).
 * 목록(ui.queue)은 index.html 이 받아 준다 — 새로 받을 때마다 draw 가 불리지만, 달라진 것이 없거나 끄는 중이면 그리지 않는다. 찾기 칸은 한 번만 만든다(한글을 치는 중에 갈아 치우지 않게).
 * 그 위에 겹쳐 여는 화면(enter/leave) — 공급사 추가(add) · 상품 보기(openItems) · 정밀 «이번 세트만» 고르기(pick). 폰의 뒤로 단추가 [←]와 같다.
 * 자리와 이번 차례는 api/sourcing/queue/place 하나로 바꾼다. 실패하면 목록을 다시 읽어 실제로 바뀌었는지부터 본다.
 */
window.Suppliers = function (ui) {
  "use strict";
  var api = ui.api, el = ui.el, clean = ui.clean, fmt = ui.fmt, id = ui.id, q = ui.queue, $ = function (n) { return document.getElementById(n); };
  var FILTERS = [["all", "전체"], ["todo", "할 곳"], ["left", "덜 한 곳"], ["fin", "다 한 곳"]], SORTS = [["mine", "내 순서"], ["old", "오래된 순"], ["left", "많이 남은 순"]];
  var CHEV = '<svg class="su-chev" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>', FINDER = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="6"/><path d="M15 15l5 5"/></svg>',
      BACK = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>', GRIP = '<svg viewBox="0 0 16 20" aria-hidden="true"><circle cx="5" cy="4" r="1.7"/><circle cx="11" cy="4" r="1.7"/><circle cx="5" cy="10" r="1.7"/><circle cx="11" cy="10" r="1.7"/><circle cx="5" cy="16" r="1.7"/><circle cx="11" cy="16" r="1.7"/></svg>',
      SHOP = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 10v9.5h16V10M3 9.5L5 4.5h14l2 5a3 3 0 0 1-6 0 3 3 0 0 1-6 0 3 3 0 0 1-6 0zM10 19.5v-5h4v5"/></svg>';
  var st = { f: "all", sort: "mine", menu: false, find: false, word: "", chk: {}, more: "", cell: "", pick: false, hit: "", drag: null, late: false, sig: "", keys: {}, skip: 0, then: null };
  var home = $("supHome"), box = {};

  // ---------- 작은 부품 ----------
  function josa(w, a, b) {
    var c = w.replace(/\([^)]*\)$/, "").slice(-1), n = c.charCodeAt(0) - 44032;
    return w + ((n >= 0 && n < 11172 ? n % 28 : /[013678lmnr]/i.test(c)) ? a : b);
  }
  function name(it) { return clean(ui.name(it), 40); }
  /** 알림·물음 안의 이름 — 길면 줄인다 */
  function brief(it) { var n = name(it); return n.length > 16 ? n.slice(0, 15) + "…" : n; }
  function btn(text, cls, key, run) {
    var b = el("button", cls, text);
    b.type = "button";
    b.setAttribute("data-k", key);
    st.keys[key] = b;
    b.addEventListener("click", function (ev) {
      ev.stopPropagation();
      if (st.menu && key !== "sort") { st.menu = false; draw(); }
      run();
    });
    return b;
  }
  function icon(svg, cls, key, label, run) {
    var b = btn("", cls, key, run);
    b.innerHTML = svg;
    b.setAttribute("aria-label", label);
    return b;
  }
  function fill(node, list) {
    node.innerHTML = "";
    list.filter(Boolean).forEach(function (n) { node.appendChild(n); });
    node.hidden = !node.children.length;
  }
  function title(text, sub) {
    var t = el("div", "su-tt");
    t.appendChild(el("h2", null, text));
    if (sub) t.appendChild(el("span", "su-s", sub));
    return t;
  }
  /** 한글을 다 친 뒤에만 부른다 */
  function typed(i, run) {
    var go = function (ev) { if (!ev.isComposing) run(String(i.value || "").trim()); };
    i.addEventListener("input", go);
    i.addEventListener("compositionend", function () { go({}); });
  }
  function finder(cls, run) {
    var i = el("input", cls);
    i.type = "search";
    i.setAttribute("placeholder", "공급사 이름 찾기");
    i.setAttribute("aria-label", "공급사 이름으로 찾기");
    i.setAttribute("autocomplete", "off");
    typed(i, function (v) { run(v.toLowerCase()); });
    return i;
  }
  function quiet() { $("toast").classList.remove("on"); }              // 알림이 새로 여는 창의 단추를 덮지 않게
  function on(key, run, type) { $(key).addEventListener(type || "click", run); }
  function msg(node, text, kind) { node.hidden = !text; node.className = "msg " + (kind || "warn"); node.textContent = text || ""; }

  // ---------- 겹쳐 여는 화면 ----------
  var layers = [];
  function shown(key) { return layers.some(function (l) { return l.node === $(key); }); }
  function enter(key, back, close) {
    var node = $(key), l = { node: node, close: close, from: document.activeElement, pushed: true };
    quiet();
    node.hidden = false;
    node.scrollTop = 0;
    document.documentElement.style.overflow = "hidden";
    try { history.pushState({ su: layers.length + 1 }, ""); } catch (e) { l.pushed = false; }
    layers.push(l);
    $(back).focus();
  }
  /** 위에서부터 n 겹을 닫는다 · then 은 기록까지 되돌린 뒤(바로 새 화면을 열면 늦게 온 «뒤로»가 그것을 닫는다) */
  function leave(n, then, byBack) {
    var out = layers.splice(Math.max(0, layers.length - n)), back = byBack ? 0 : out.filter(function (l) { return l.pushed; }).length;
    out.reverse().forEach(function (l) { l.node.hidden = true; if (l.close) l.close(); });
    if (!layers.length) document.documentElement.style.overflow = "";
    if (out.length && out[out.length - 1].from) out[out.length - 1].from.focus({ preventScroll: true });
    if (back) { st.skip++; st.then = then || null; history.go(-back); } else if (then) then();
  }
  function leaveAll(then) { leave(layers.length, then); }

  // ---------- 공급사 하나의 값 ----------
  /** 마지막으로 보낸 때, 보낸 적이 없으면 마지막으로 만든 때 — age 는 담은 때까지 세므로 쓰지 않는다 */
  function last(it) { return clean(it.last_sent_at) || clean(it.last_done_at); }
  function daysAgo(at) {
    var day = function (v) { return Date.parse(String(v || "").slice(0, 10) + "T00:00:00Z"); }, n = Math.round((day(q.now) - day(at)) / 86400000);
    return !isFinite(n) ? String(at).slice(5, 10) : n > 0 ? fmt(n) + "일 전" : "오늘";
  }
  function expect(it) {
    var raw = !(it.cells && it.cells.length) && it.expected_cells;
    return Array.isArray(raw) ? raw.map(function (n) { return Math.max(0, Math.floor(Number(n)) || 0); }) : [];
  }
  function sum(list) { return list.reduce(function (a, b) { return a + b; }, 0); }
  function left(it) { var p = ui.left(it); return ui.over(it) ? 0 : p && p.total ? p.left : sum(expect(it)); }
  function made(it) {
    var p = ui.left(it);
    return p ? p.total - p.left : Number((it.state_counts || {}).sent) || Number(it.done_count) || 0;
  }
  function half(it) { return !ui.over(it) && made(it) > 0; }
  function when(it) { return last(it) ? daysAgo(last(it)) : made(it) ? "" : "아직 안 함"; }
  /** 서버가 상품을 받는 중이면 어디까지(계약 — features.supplier_scan) */
  function scan(it) {
    var s = it.scan || {}, m = s.main || {};
    return s.state === "scanning" ? "상품 살펴보는 중 " + fmt(m.got || 0) + (m.goal ? "/" + fmt(m.goal) : "") : s.state === "waiting" ? "곧 상품을 살펴봐요" : s.state === "failed" ? "상품을 못 받았어요 · 저절로 다시 해요" : "";
  }

  /** 지금 목록을 셋으로 — top 이번 차례(만드는 중이면 도는 곳) · run 도는 곳 · jump 다음 세트부터 할 곳 */
  function view() {
    var rows = ui.rows(), turn = ui.turn(), run = ui.running(), top = run || turn[0] || null, now = rows.indexOf(turn[0]);
    return { rows: rows, turn: turn, run: run, top: top, jump: run && turn[0] && turn[0] !== run ? turn[0] : null,
             gone: function (it) { return now < 0 || rows.indexOf(it) < now || ui.over(it); }, pos: function (it) { return rows.indexOf(it) + 1; } };
  }
  function fits(it, f) { return f === "all" || (f === "left" ? half(it) : ui.over(it) === (f === "fin")); }
  function named(it, word) { return !word || (ui.name(it) + " " + clean(it.supplier_id)).toLowerCase().indexOf(word) >= 0; }
  function sorted(rows) {
    var out = rows.slice();
    if (st.sort === "left") out.sort(function (a, b) { return left(b) - left(a) || rows.indexOf(a) - rows.indexOf(b); });
    if (st.sort === "old") out.sort(function (a, b) { var x = last(a) || "9", y = last(b) || "9"; return x < y ? -1 : x > y ? 1 : rows.indexOf(a) - rows.indexOf(b); });
    return out;
  }

  // ---------- 그리기 ----------
  function build() {
    ["moved", "top", "tools", "filter", "err", "body", "act"].forEach(function (k) { box[k] = el("div", "su-" + k); home.appendChild(box[k]); });
    box.find = finder("su-inp", function (word) { st.word = word; draw(); });
    box.tools.appendChild(icon(BACK, "su-back", "find0", "찾기 닫기", function () { calm(); draw(); }));
    box.tools.appendChild(box.find);
    var full = $("supFullBody");
    box.pickFind = finder("su-inp", function (word) { st.pickWord = word; drawPick(); });
    box.pick = el("div", "su-body");
    full.appendChild(box.pickFind);
    full.appendChild(el("p", "su-s su-cap", "고른 곳은 이번 세트에만 써요. 끝나면 원래 순서로 돌아가요"));
    full.appendChild(box.pick);
  }
  /** 찾기·거르기·정렬을 처음대로 */
  function calm() { st.find = false; st.word = box.find.value = ""; st.chk = {}; st.f = "all"; st.sort = "mine"; }

  function draw() {
    if (st.drag) { st.late = true; return; }
    var want = ui.want(), sig = JSON.stringify([st.f, st.sort, st.menu, st.find, st.word, st.chk, st.hit, q.items, q.start, q.edit, q.busy, q.error, q.loaded, ui.note(), ui.perDay(), id((ui.running() || {}).id), want && want.moved,
                                               q.items.map(function (it) { return photo(clean(it.supplier_id, 64)); })]);
    if (sig === st.sig) return;
    st.sig = sig;
    var at = document.activeElement, key = at && at.getAttribute ? at.getAttribute("data-k") : "";
    st.keys = {};
    var v = view(), ready = !ui.note() && v.rows.length;
    home.classList.toggle("su-busy", !!q.busy);
    home.classList.toggle("su-lift", st.find && !!chosen(v).length);
    fill(box.moved, ready ? moved(v, want) : []);
    fill(box.top, st.find || !ready ? [] : head(v));
    box.tools.hidden = !st.find || !ready;
    fill(box.filter, ready ? filters(v) : []);
    fill(box.err, ready && q.error ? [el("span", null, "목록을 새로 받지 못했어요. " + clock() + "에 받은 목록이에요"), btn("다시", "su-lnk", "again", function () { ui.load(); })] : []);
    fill(box.body, ready ? lists(v) : empty());
    fill(box.act, st.find && ready ? bar(v) : []);
    $("supOrder").hidden = !ready || st.find;
    st.hit = "";
    if (key && st.keys[key] && st.keys[key] !== at) st.keys[key].focus({ preventScroll: true });
    drawMore();
    drawPick();
    drawAdd();
    drawHead();
  }
  function clock(at) {
    var d = new Date(at || q.at), h = d.getHours(), m = d.getMinutes();
    return (h < 12 ? "오전 " : "오후 ") + (h % 12 || 12) + ":" + (m < 10 ? "0" : "") + m;
  }
  function empty() {
    var note = ui.note(), card = el("div", "card su-empty");
    card.appendChild(el("p", null, note || "아직 담은 공급사가 없어요. 공급사를 추가하면 위에서부터 차례로 만들어요."));
    if (!note) card.appendChild(btn("+ 공급사 추가", "su-b go", "add", add));
    else if (note === q.error) card.appendChild(btn("다시 불러오기", "su-b", "again", function () { ui.load(); }));
    return [card];
  }
  function head(v) {
    var t = el("strong", "su-g", v.top ? "이번 차례 " + fmt(v.rows.length) + "곳 중 " + fmt(v.pos(v.top)) + "번째" : fmt(v.rows.length) + "곳");
    return [t, icon(FINDER, "su-b su-ic", "find", "공급사 이름 찾기, 여러 곳 고르기", function () { st.find = true; st.chk = {}; draw(); box.find.focus(); }), btn("+ 공급사 추가", "su-b go", "add", add)];
  }
  function filters(v) {
    var chips = el("div", "su-chips"), now = SORTS.filter(function (s) { return s[0] === st.sort; })[0];
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", "거르기");
    FILTERS.forEach(function (f) {
      var b = btn(f[1] + " ", "", "f:" + f[0], function () { st.f = f[0]; st.chk = {}; draw(); });
      b.appendChild(el("b", null, fmt(v.rows.filter(function (it) { return fits(it, f[0]); }).length)));
      b.setAttribute("aria-pressed", String(st.f === f[0]));
      chips.appendChild(b);
    });
    var go = btn("", "su-sort" + (st.sort === "mine" ? "" : " on"), "sort", function () { st.menu = !st.menu; quiet(); draw(); });
    go.innerHTML = "<span></span>" + CHEV;
    if (go.firstChild) go.firstChild.textContent = now[1];
    go.setAttribute("aria-label", "정렬: " + now[1]);
    go.setAttribute("aria-haspopup", "menu");
    go.setAttribute("aria-expanded", String(st.menu));
    var menu = st.menu && el("div", "su-menu");
    if (menu) {
      menu.setAttribute("role", "menu");
      SORTS.forEach(function (s) {
        var b = btn(s[1], "", "so:" + s[0], function () { st.sort = s[0]; draw(); });
        b.setAttribute("role", "menuitemradio");
        b.setAttribute("aria-checked", String(st.sort === s[0]));
        menu.appendChild(b);
      });
    }
    return [chips, go, menu];
  }
  function group(rows, v, drag) {
    var g = el("div", "su-list");
    rows.forEach(function (it) { g.appendChild(row(it, v, drag)); });
    if (drag) box.next = g;
    return g;
  }
  function lists(v) {
    var all = v.rows.filter(function (it) { return fits(it, st.f) && named(it, st.word); }), top = v.top && all.indexOf(v.top) >= 0 ? group([v.top], v) : null, rest = all.filter(function (it) { return it !== v.top; });
    box.next = null;
    if (!all.length) return [el("div", "card su-empty", st.word ? "이 이름의 공급사가 없어요" : "여기에 맞는 공급사가 없어요")];
    if (st.sort !== "mine" && !st.word && st.f !== "left" && st.f !== "fin") return [top, title(SORTS.filter(function (s) { return s[0] === st.sort; })[0][1] + " " + fmt(rest.length) + "곳", "할 순서는 그대로예요"), group(sorted(rest), v)];
    if (st.word || st.f === "left" || st.f === "fin") return [group(sorted(all), v)];
    var next = rest.filter(function (it) { return !v.gone(it); }), past = rest.filter(v.gone), days = Math.ceil(sum(v.turn.map(left)) / (ui.perDay() || 1));
    return [top || el("div", "card su-empty", "앞으로 할 곳이 없어요. 공급사를 추가하거나 아래에서 골라 주세요"),
            next.length ? title("다음 " + fmt(next.length) + "곳", "위에서부터 차례로" + (days ? " · 모두 약 " + fmt(days) + "일치" : "")) : null, next.length ? group(next, v, ui.can() && !st.find) : null,
            past.length ? title("지나온 " + fmt(past.length) + "곳") : null, past.length ? group(past, v) : null];
  }
  function row(it, v, drag) {
    var key = id(it.id), top = it === v.top, run = it === v.run, over = ui.over(it), off = ui.paused(it), gone = v.gone(it) && !top, pick = st.picking;
    var r = el("div", "su-row" + (top && !pick ? " top" : "") + (!top && (gone || off || over) ? " off" : "") + (st.hit === key ? " hit" : "")), h = el("div", "su-rh"), nm = el("button", "su-nm");
    r.setAttribute("data-qid", key);
    if (st.find && !pick) {
      var c = btn("", "su-ck", "ck:" + key, function () { if (st.chk[key]) delete st.chk[key]; else st.chk[key] = 1; draw(); });
      c.appendChild(el("i"));
      c.setAttribute("role", "checkbox");
      c.setAttribute("aria-checked", String(!!st.chk[key]));
      c.setAttribute("aria-label", name(it) + " 고르기");
      h.appendChild(c);
    } else if (drag && !off && it !== v.jump) {
      var g = icon(GRIP, "su-hd", "hd:" + key, name(it) + " 끌어서 옮기기, 위아래 화살표로도 옮겨요", function () {});
      grab(g, r, it);
      h.appendChild(g);
    } else h.appendChild(el("span", "su-sp"));
    h.appendChild(face(it));
    nm.type = "button";
    var l1 = el("span", "su-l1"), l2 = el("span", "su-l2"), p = ui.left(it), tag = run ? ["만드는 중", "now"] : top ? ["이번 차례", "now"] : it === v.jump ? null : over ? ["다 함", "ok"] : off && !gone ? ["쉼", ""] : half(it) ? ["덜 함", "w"] : off ? ["쉼", ""] : null;
    l1.appendChild(el("em", null, v.pos(it)));
    if (st.sort !== "mine" && !pick) l1.children[0].appendChild(el("small", null, "번째"));
    l1.appendChild(el("span", "su-t", ui.name(it)));
    if (tag) l1.appendChild(el("span", "su-tag " + tag[1], tag[0]));
    if (it.blocked) l1.appendChild(el("span", "su-tag bad", "막아 둠"));
    if (!run && when(it)) l1.appendChild(el("span", "su-ag", when(it)));
    if (scan(it)) l2.appendChild(el("span", "su-scan", scan(it)));
    else if (p && p.total > 0) {
      var thin = el("span", "su-thin"), i = el("i"), n = el("span", null, fmt(p.total) + "개 중 ");
      i.style.width = Math.min(100, Math.round((p.total - p.left) / p.total * 100)) + "%";
      thin.appendChild(i);
      n.appendChild(el("b", null, fmt(p.left) + "개 남음"));
      l2.appendChild(thin);
      l2.appendChild(n);
    } else l2.appendChild(el("span", null, "차례가 되면 상품을 받아요" + (sum(expect(it)) ? " · 약 " + fmt(sum(expect(it))) + "개" : "")));
    var s = it.supplier_summary || it, facts = [Number(s.avg_price) > 0 && "평균 " + fmt(Math.round(s.avg_price)) + "원", Number(s.ship_days) > 0 && "출고 " + ui.days(s.ship_days)].filter(Boolean);
    var l3 = el("span", "su-l3", run ? "지금 세트는 그대로, 바꾼 순서는 다음 세트부터" : facts.join(" · ") + (facts.length && !pick ? " · " : ""));
    if (!run && !pick) l3.appendChild(el("u", null, clean(it.supplier_id) ? "상품 ›" : "자세히 ›"));
    [l1, l2, l3].forEach(function (n) { nm.appendChild(n); });
    h.appendChild(nm);
    var act = pick ? (off || over ? null : btn("이걸로", "su-b", "pick:" + key, function () { choose(it); })) : action(it, v, gone);
    if (act) h.appendChild(act);
    h.addEventListener("click", function () { if (!pick) open(it); else if (!off && !over) choose(it); });
    r.appendChild(h);
    return r;
  }
  /** 이미 받아 둔 그 공급사 상품의 사진 — 없으면 "" */
  function photo(key) {
    var ok = function (it) { return /^https:/.test(it.thumb || ""); }, hit = key && ((I.id === key ? I.rows.filter(ok)[0] : null) || best.rows.concat(word.rows).filter(function (it) { return it.id === key && ok(it); })[0]);
    return hit ? hit.thumb : ui.photo(key);
  }
  function face(it) { return pic(photo(clean(it.supplier_id, 64))); }
  function pic(url) {
    var f = el("span", "su-ph");
    f.innerHTML = SHOP;
    if (!url) return f;
    var img = ui.thumb(url, "");
    img.addEventListener("load", function () { f.classList.add("on"); });
    img.addEventListener("error", function () { img.hidden = true; });
    f.appendChild(img);
    return f;
  }
  /** 공급사마다 큰 단추는 상태에 맞는 하나 */
  function action(it, v, gone) {
    var key = "do:" + id(it.id);
    if (!ui.can() || !id(it.id) || it === v.top) return null;
    if (it === v.jump) return el("span", "su-tag", "다음 세트");
    if (ui.over(it)) return ui.fresh(it) && !ui.own(it) ? btn("다시 하기", "su-b js-lock", key, function () { again(it); }) : null;      // 다시 하기는 모든 사업자의 회차를 바꾼다
    if (half(it) && (gone || st.f === "left" || st.sort !== "mine")) return btn("먼저 이어 하기", "su-b js-lock", key, function () { first([it]); });
    if (ui.paused(it) && !gone) return btn("다시 넣기", "su-b js-lock", key, function () { status([it], "pending", "다시 넣었어요 · " + fmt(v.pos(it)) + "번째 그대로예요"); });
    return btn("먼저 하기", "su-b js-lock", key, function () { first([it]); });
  }
  function open(it) { if (clean(it.supplier_id)) openItems(it); else more(it.id); }

  // ---------- 여러 곳 고르기(찾기 안에서) ----------
  function chosen(v) { return v.rows.filter(function (it) { return st.chk[id(it.id)]; }); }
  function bar(v) {
    var all = chosen(v), can = all.filter(function (it) { return !ui.over(it); }), keep = can.length < all.length ? "다 한 곳은 두고 " : "", card = el("div");
    if (!all.length || !ui.can()) return [];
    card.appendChild(el("strong", null, fmt(all.length) + "곳 선택"));
    card.appendChild(btn("먼저 하기", "su-b go js-lock", "many1", function () { if (can.length) first(can, keep + fmt(can.length) + "곳을 먼저 하게 했어요"); else ui.toast("다 한 곳은 [다시 하기]로 해 주세요"); }));
    card.appendChild(btn("쉬게 하기", "su-b js-lock", "many0", function () {
      var go = can.filter(function (it) { return !ui.paused(it); });
      if (go.length) status(go, "paused", keep + fmt(go.length) + "곳을 쉬게 했어요"); else ui.toast(can.length ? "이미 쉬고 있어요" : "다 한 곳은 쉬게 할 것이 없어요");
    }));
    return [card];
  }

  // ---------- 바꾸기 ----------
  function same(a, b) { return id(a) === id(b); }
  function free() { ui.free(); ui.render(); }
  function noAnswer(data) { return ["TIMEOUT", "OFFLINE", "NETWORK_ERROR", "BAD_RESPONSE"].indexOf(String(data && data.code || "")) >= 0; }
  /** 못 바꿨거나 답을 못 받았다 — 목록을 다시 읽어 실제로 바뀌었으면(applied) 된 것으로 말한다 */
  function lost(data, applied, done, fail) {
    var code = String(data && data.code || ""), gone = noAnswer(data);
    var why = data && data.feature_pending ? "이 서버에서는 아직 바꿀 수 없어요" : code === "CELL_ACTIVE" ? "지금 만드는 중이라 바꿀 수 없어요. 세트가 끝나면 다시 해 주세요" : gone ? "바뀌지 않았어요. 다시 눌러 주세요" : clean(data && (data.hint || data.error), 60) || "바꾸지 못했어요. 다시 눌러 주세요";
    ui.free();
    ui.load(function (got) {
      if (got && applied()) return done();
      if (fail) return fail(got);
      ui.toast(got || !gone ? why : "바뀌었는지 확인하지 못했어요. 잠시 뒤 목록을 다시 봐 주세요");
    });
  }
  function write(path, body, applied, done, fail) {
    if (q.busy) return;
    q.busy = path;
    ui.render();
    api("api/sourcing/queue/" + path, { method: "POST", body: body }).then(function (data) {
      if (!data || !data.ok) return lost(data, applied, done, fail);
      if (!data.queue || data.has_more) { ui.free(); return ui.load(done); }
      ui.adopt(data);
      free();
      done();
    });
  }
  function shot() {
    return { ids: ui.rows().map(function (it) { return it.id; }), start: q.start && { queue_id: q.start.queue_id, cell_id: q.start.cell_id }, off: ui.rows().filter(ui.paused).map(function (it) { return id(it.id); }) };
  }
  function undo(was) {
    write("place", { ids: was.ids, at: "set", start: was.start }, function () { return ui.rows().every(function (it, i) { return same(it.id, was.ids[i]); }) && (q.start ? !!was.start && same(q.start.queue_id, was.start.queue_id) : !was.start); }, function () {
      var woke = ui.rows().filter(function (it) { return was.off.indexOf(id(it.id)) >= 0 && !ui.paused(it); });
      if (woke.length) status(woke, "paused", "되돌렸어요", true); else ui.toast("되돌렸어요");
    });
  }
  function place(body, applied, say) {
    var was = shot();
    write("place", body, applied, function () { ui.toast(say(), "되돌리기", function () { undo(was); }); });
  }
  /** 이번 차례로 — 만드는 중이면 도는 세트는 그대로 두고 다음 세트부터 */
  function first(list, said, then) {
    var v = view(), it = list[0], was = v.run || v.turn[0], part = v.gone(it) && half(it), rest = left(it);
    if (q.busy) return;
    calm();
    place({ ids: list.map(function (x) { return x.id; }), at: "first" }, function () { return same((ui.turn()[0] || {}).id, it.id); }, function () {
      st.hit = id(it.id);
      draw();
      if (window.scrollTo && !then) window.scrollTo(0, 0);
      if (then) then();
      if (said) return said;
      if (v.run && !same(v.run.id, it.id)) return "지금 세트가 끝나면 " + josa(brief(it), "을", "를") + (part ? " 이어 해요" : " 해요");
      return "이번 차례는 " + josa(brief(it), "이에요", "예요") + (part ? ". " + fmt(view().pos(ui.item(it.id) || it)) + "번째로 옮겨 남은 " + fmt(rest) + "개를 이어서 해요" : was && !same(was.id, it.id) ? ". " + josa(brief(was), "은", "는") + " 그다음에 해요" : "");
    });
  }
  /** 쉬게 하기·다시 넣기 — 서버가 한 곳씩만 받아 차례로 보낸다 */
  function status(list, to, said, plain) {
    if (q.busy) return;
    var i = 0, part = false, ends = function () {
      st.chk = {};
      draw();
      ui.toast(said, plain ? "" : "되돌리기", plain ? null : function () { status(list, to === "paused" ? "pending" : "paused", "되돌렸어요", true); });
    };
    q.busy = "status";
    ui.render();
    (function next() {
      if (i === list.length) { free(); if (part) ui.load(ends); else ends(); return; }
      api("api/sourcing/queue/status", { method: "POST", body: { queue_id: list[i].id, status: to, lite: 1 } }).then(function (data) {
        if (!data || !data.ok) return lost(data, function () { return list.every(function (x) { var it = ui.item(x.id); return it && ui.paused(it) === (to === "paused"); }); }, ends);
        if (!ui.replace(data.item)) { if (data.queue && !data.has_more) ui.adopt(data); else part = true; }      // 옛 서버는 목록 전체를 준다
        i++;
        next();
      });
    })();
  }
  function again(it) {
    var n = (ui.left(it) || {}).total || 0;
    ui.ask(brief(it) + ", 다시 할까요?", [
      last(it) && "마지막 작업은 " + daysAgo(last(it)) + "이에요.",
      "상품 목록을 새로 받아 처음부터 다시 만들어요. 전에 보낸 상품도 다시 만들어요.",
      view().run ? "지금 세트가 끝나면 이곳을 해요." : "누르면 바로 이번 차례가 돼요.",
      "세트를 돌릴 때 세트권이 다시 쓰여요" + (n ? " · 상품 " + fmt(n) + "개라 약 " + fmt(Math.ceil(n / 20)) + "장" : "") + "."
    ], "다시 하기", function () {
      write("restart", { queue_id: it.id, expected_round: it.round }, function () { var now = ui.item(it.id); return !!now && !ui.over(now); }, function () { first([ui.item(it.id) || it]); });
    });
  }

  // ---------- 끌기 — 손잡이에서만. 나머지 자리는 그대로 스크롤된다 ----------
  function scrolled() { return window.pageYOffset || 0; }
  function grab(grip, r, it) {
    grip.addEventListener("pointerdown", function (ev) {
      if (q.busy || st.drag || ev.button > 0) return;
      ev.preventDefault();
      var y = scrolled(), mids = [].slice.call(box.next.children).map(function (n) { var b = n.getBoundingClientRect(); return { n: n, h: b.height, mid: b.top + b.height / 2 + y }; });
      var from = mids.map(function (m) { return m.n; }).indexOf(r), d = st.drag = { from: from, to: from, y: ev.clientY + y, at: ev.clientY, timer: 0 };
      try { grip.setPointerCapture(ev.pointerId); } catch (e) { /* 못 쓰는 브라우저는 손잡이 위에서만 */ }
      r.classList.add("drag");
      function move() {
        var dy = d.at + scrolled() - d.y, mid = mids[from].mid + dy;
        d.to = mids.filter(function (m) { return m.n !== r && m.mid < mid; }).length;
        r.style.transform = "translateY(" + dy + "px)";
        mids.forEach(function (m, i) { if (m.n !== r) m.n.style.transform = i < from && i >= d.to ? "translateY(" + (mids[from].h + 6) + "px)" : i > from && i <= d.to ? "translateY(-" + (mids[from].h + 6) + "px)" : ""; });
      }
      function slide(e) { d.at = e.clientY; move(); }
      function end(e) {
        ["pointermove", "pointerup", "pointercancel"].forEach(function (t) { grip.removeEventListener(t, t === "pointermove" ? slide : end); });
        clearInterval(d.timer);
        st.drag = null;
        r.classList.remove("drag");
        mids.forEach(function (m) { m.n.style.transform = ""; });
        if (e.type === "pointerup" && d.to !== from) drop(it, d.to);
        else if (st.late) draw();
        st.late = false;
      }
      grip.addEventListener("pointermove", slide);
      grip.addEventListener("pointerup", end);
      grip.addEventListener("pointercancel", end);
      d.timer = setInterval(function () {
        var by = d.at > window.innerHeight - 70 ? 9 : d.at < 150 ? -9 : 0;
        if (by) { window.scrollBy(0, by); move(); }
      }, 16);
    });
    grip.addEventListener("keydown", function (ev) {
      var by = ev.key === "ArrowUp" ? -1 : ev.key === "ArrowDown" ? 1 : 0, at = [].slice.call(box.next.children).indexOf(r) + by;
      if (!by) return;
      ev.preventDefault();
      if (!q.busy && at >= 0 && at < box.next.children.length) drop(it, at);
    });
  }
  /** «다음» 목록의 to 번째 자리로 */
  function drop(it, to) {
    var v = view(), before = [].slice.call(box.next.children).map(function (n) { return n.getAttribute("data-qid"); }).filter(function (k) { return k !== id(it.id); })[to - 1] || (v.jump ? "" : id((v.top || {}).id));
    if (!before) return first([it]);                                      // 만드는 중에 «다음 세트» 앞으로
    var body = { ids: [it.id], at: "next", after: ui.item(before).id }, was = shot(), rows = v.rows.filter(function (x) { return x !== it; });
    rows.splice(rows.indexOf(ui.item(before)) + 1, 0, it);
    rows.forEach(function (x, i) { x.position = i + 1; });                 // 놓은 자리에 바로 보인다 — 못 바꾸면 다시 읽은 목록으로 돌아온다
    var spot = rows.indexOf(it);
    write("place", body, function () { return same((ui.rows()[spot] || {}).id, it.id); }, function () { ui.toast(josa(brief(it), "을", "를") + " " + fmt(spot + 1) + "번째로 옮겼어요", "되돌리기", function () { undo(was); }); });
  }

  // ---------- ⋯ 창 — 가끔 쓰는 일과 자세한 값 ----------
  var LOOKS = { done: "만들었어요", run: "지금 만드는 중이에요", stop: "멈췄어요", fail: "만들지 못했어요", stale: "10분 넘게 소식이 없어요. 다른 곳에서 만들고 있는지 먼저 봐 주세요", wait: "아직 안 했어요" };
  var BIZ = [["ready", "할 것"], ["made", "만듦"], ["sent", "보냄"], ["live", "등록됨"], ["gone", "지워짐"], ["failed", "실패"], ["unknown", "보냄 · 사업자 모름"], ["others", "다른 사업자가 만듦"]];
  function more(key) { quiet(); st.more = id(key); st.cell = ""; drawMore(); $("supMoreSheet").classList.add("open"); }
  function closeMore() { st.more = ""; $("supMoreSheet").classList.remove("open"); }
  /** 창에서 한 가지를 누르면 창과 상품 화면을 닫고 목록에서 결과를 보인다 */
  function doing(run) { return function () { closeMore(); leaveAll(run); }; }
  function line(text, sub, key, run) {
    var b = btn("", "su-line js-lock", "m:" + key, doing(run)), t = el("span", null, text + " "), go = el("i", null, "›");
    if (sub) t.appendChild(el("small", null, sub));
    go.setAttribute("aria-hidden", "true");
    b.appendChild(t);
    b.appendChild(go);
    return b;
  }
  function drawMore() {
    var it = st.more && ui.item(st.more), v = view(), out = [], cells = it && it.cells || [], can = ui.can();
    if (!it) { if (st.more) closeMore(); return; }
    var gone = v.gone(it), over = ui.over(it), off = ui.paused(it), run = it === v.run, s = it.supplier_summary || it, body = $("supMoreBody"), at = document.activeElement, key = at && at.getAttribute ? at.getAttribute("data-k") : "";
    $("supMoreTitle").textContent = ui.name(it);
    if (clean(it.error_now)) out.push(el("p", "msg bad", clean(it.error_now, 160)));
    var main = action(it, v, gone && it !== v.top);
    if (can && main && main.addEventListener && main.className.indexOf("su-b") === 0) { main.className = "btn block js-lock"; main.addEventListener("click", function () { closeMore(); leaveAll(); }); out.push(main); }
    if (can && !v.run && !over && !off) out.push(line("이 공급사로 지금 시작", "", "go", function () {
      var go = function () { ui.tab("today"); };
      if (it === v.top) { go(); ui.toast("[지금 시작]을 누르면 " + brief(it) + "부터 만들어요"); } else first([it], "[지금 시작]을 누르면 " + brief(it) + "부터 만들어요", go);
    }));
    if (can && q.cellMode && ui.fresh(it)) {
      if (it.stopped_cells > 0) out.push(line("멈춘 세트 이어서 하기", fmt(it.stopped_cells) + "개", "resume", function () {
        write("resume", { queue_id: it.id }, function () { return !((ui.item(it.id) || {}).stopped_cells > 0); }, function () { first([ui.item(it.id) || it], "멈춘 세트를 다음에 이어서 해요"); });
      }));
      cells.forEach(function (c) { if (c.retry && !c.retry.state && id(c.id)) out.push(line(fmt(c.no) + "번째 세트에서 실패한 " + fmt(c.retry.n) + "개만 다시", "", "re" + c.id, function () { retry(it, c); })); });
    }
    if (can && !gone && !off && !run) {
      if (v.rows[v.rows.length - 1] !== it) out.push(line("맨 뒤로 보내기", "", "last", function () {
        place({ ids: [it.id], at: "last" }, function () { return same((ui.rows().slice(-1)[0] || {}).id, it.id); }, function () { return josa(brief(it), "을", "를") + " 맨 뒤로 옮겼어요"; });
      }));
      out.push(line("쉬게 하기", "자리는 그대로", "off", function () { status([it], "paused", josa(brief(it), "은", "는") + " 쉬어요"); }));
    }
    var dl = el("dl", "su-fx"), facts = [["묶음배송", ui.bundle(s.bundle).replace("묶음 ", "")], ["등급", clean(s.grade, 12)], ["마지막", when(it)], ["번호", clean(it.supplier_id, 40)]];
    facts.forEach(function (f) { if (f[1]) { dl.appendChild(el("dt", null, f[0])); dl.appendChild(el("dd", null, f[1])); } });
    out.push(dl);
    var biz = it.biz && BIZ.filter(function (w) { return Number(it.biz[w[0]]) > 0; }).map(function (w) { return w[1] + " " + fmt(it.biz[w[0]]); }).join(" · ");
    if (biz) out.push(el("p", "su-s", "이 사업자 · " + biz));
    if (!ui.own(it)) out = out.concat(sets(it, v, cells, can));
    body.innerHTML = "";
    out.forEach(function (n) { body.appendChild(n); });
    if (key && st.keys[key] && st.keys[key] !== at) st.keys[key].focus({ preventScroll: true });
  }
  function sets(it, v, cells, can) {
    var want = expect(it), no = el("div", "su-no");
    if (!q.cellMode || !cells.length) return want.length ? [el("h4", "su-h", "세트 " + fmt(want.length) + "개로 나눠서 해요"), el("p", "su-s", "차례가 되면 상품 목록부터 받아요")] : [];
    var keyOf = function (c, i) { return id(c.id) || "#" + i; }, at = cells.filter(function (c, i) { return keyOf(c, i) === st.cell; })[0] || cells.filter(function (c) { return ui.look(c) === "run"; })[0]
      || cells.filter(function (c) { return same(c.no, it.next_no); })[0] || cells.filter(function (c) { return ui.look(c) !== "done"; })[0] || cells[0];
    cells.forEach(function (c, i) {
      var b = btn(String(c.no || i + 1), ui.look(c), "c:" + keyOf(c, i), function () { st.cell = keyOf(c, i); drawMore(); });
      b.setAttribute("aria-pressed", String(c === at));
      b.setAttribute("aria-label", (c.no || i + 1) + "번째 세트 · " + LOOKS[ui.look(c)]);
      no.appendChild(b);
    });
    var look = ui.look(at), known = id(at.id) && at.version !== undefined && at.version !== null, n = fmt(at.no || cells.indexOf(at) + 1) + "번째 세트";
    var out = [el("h4", "su-h", "세트 " + fmt(cells.length) + "개로 나눠서 해요"), no, el("p", "su-s", n + " · 상품 " + fmt(at.n || 0) + "개 · " + LOOKS[look] + (look === "done" && clean(at.last_sent_at) ? " · " + daysAgo(at.last_sent_at) + " 보냄" : ""))];
    if (clean(at.stop_reason)) out.push(el("p", "msg bad", "멈춘 까닭: " + clean(at.stop_reason, 120)));
    if (at.redo_first) out.push(el("p", "su-s", "다음 세트가 이것부터 다시 만들어요"));
    if (at.retry && at.retry.state) out.push(el("p", "su-s", "실패한 " + fmt(at.retry.n) + "개는 " + (at.retry.state === "running" ? "다시 만드는 중이에요" : "다음 세트가 먼저 다시 해요")));
    if (!can) return out;
    var act = function (text, run) { out.push(btn(text, "btn ghost small js-lock", "cell", doing(run))); };
    if (look === "wait" && !ui.paused(it) && !ui.over(it)) act(n + "부터 하기", function () { from(it, at, n); });
    else if (look === "done" && known && ui.fresh(it)) act(n + " 다시 만들기", function () {
      ui.ask(n + "를 다시 만들까요?", ["이 세트의 상품 " + fmt(at.n || 0) + "개를 보낸 것까지 처음부터 다시 만들어요.", "다음 세트가 이것부터 하고, 원래 순서로 돌아가요.", "세트를 돌릴 때 세트권이 다시 쓰여요.", ui.paused(it) && "쉬는 공급사라 [다시 넣기]를 눌러야 돌아요."], "다시 만들기", function () { cellWrite("cell-redo", it, at, "다음 세트에 " + n + "부터 다시 만들어요"); });
    });
    else if (known && (look === "stale" || !ui.fresh(it) && look !== "run")) act(n + " 처음 상태로", function () {
      ui.ask(n + "를 처음 상태로 돌릴까요?", [look === "stale" ? "다른 곳에서 이미 보낸 상품이 기록에 없을 수 있어요. 다시 만들면 마켓에 두 번 올라갈 수 있어요." : "다시 돌리면 세트권이 새로 쓰여요."], "처음 상태로", function () { cellWrite("cell-reset", it, at, "처음 상태로 돌렸어요"); });
    });
    return out;
  }
  function cellOf(it, c) { return ((ui.item(it.id) || {}).cells || []).filter(function (x) { return same(x.id, c.id); })[0] || {}; }
  function cellWrite(path, it, c, said) {
    write(path, { cell_id: c.id, version: c.version, owner: clean(c.owner_id) }, function () { return ui.look(cellOf(it, c)) === "wait"; }, function () { ui.toast(said); });
  }
  function retry(it, c) {
    var r = c.retry;
    ui.ask("실패한 상품 " + fmt(r.n) + "개만 다시 할까요?", [
      r.charge ? "세트권 상품 " + fmt(r.charge) + "개분을 써요." + (r.free ? " 처음 다시 하는 " + fmt(r.free) + "개는 무료예요." : "") : "처음 다시 하는 것이라 세트권을 쓰지 않아요.",
      "다음 세트가 이 상품부터 하고, 원래 순서로 돌아가요.",
      "품절·금칙어·이미 보낸 상품은 빼고 해요.",
      ui.paused(it) && "쉬는 공급사라 [다시 넣기]를 눌러야 돌아요."
    ], "다시 하기", function () {
      write("cell-retry", { cell_id: c.id, charge: r.charge }, function () { var now = cellOf(it, c).retry; return !!(now && now.state); }, function () { ui.toast("다음 세트에 실패한 상품부터 해요"); });
    });
  }
  /** 이 세트부터 — 이번 차례로 옮기고 그 세트에서 시작한다 */
  function from(it, c, n) {
    var v = view(), ids = v.rows.filter(function (x) { return x !== it; }), at = v.turn[0] === it ? v.rows.indexOf(it) : v.turn[0] ? ids.indexOf(v.turn[0]) : ids.length;
    ids.splice(at, 0, it);
    calm();
    place({ ids: ids.map(function (x) { return x.id; }), at: "set", start: { queue_id: it.id, cell_id: id(c.id) ? c.id : null } }, function () { return !!q.start && same(q.start.queue_id, it.id) && same(q.start.cell_id, c.id); }, function () { return brief(it) + " " + n + "부터 해요"; });
  }

  // ---------- 정밀 «이번 세트만 다른 공급사» · 한 번만 알리는 말 ----------
  function drawPick() {
    if (!st.pick) return;
    var v = view(), rows = v.rows.filter(function (it) { return !ui.over(it) && named(it, st.pickWord); });
    st.picking = true;
    fill(box.pick, rows.length ? [group(rows, v)] : [el("div", "card su-empty", st.pickWord ? "이 이름의 공급사가 없어요" : "앞으로 할 공급사가 없어요")]);
    st.picking = false;
  }
  function pick() {
    st.pick = true;
    st.pickWord = box.pickFind.value = "";
    $("supFullTitle").textContent = "이번 정밀 세트만 할 곳 고르기";
    enter("supFull", "supFullBack", function () { st.pick = false; });
    drawPick();
  }
  function post(body, said) {
    if (st.posting) return;
    st.posting = true;
    api("api/precise/once", { method: "POST", body: body }).then(function (data) {
      st.posting = false;
      if (!data || !data.ok) return ui.toast(clean(data && data.error, 60) || "바꾸지 못했어요. 다시 눌러 주세요");
      if (st.pick) leave(1);
      ui.took(data);
      if (said) ui.toast(said);
    });
  }
  function choose(it) { post({ queue_id: it.id, supplier_name: name(it) }, "이번 정밀 세트만 " + brief(it) + "에서 만들어요"); }
  /** 0.1.24 전에 정밀용 공급사를 따로 골라 둔 회원에게 한 번 — 이제 정밀도 이 순서대로 한다 */
  function moved(v, want) {
    var list = want && want.moved || [], have = list.map(function (s) { return ui.item(s.queue_id); }).filter(function (it) { return it && !ui.over(it); }), names = list.slice(0, 2).map(function (s) { return clean(s.supplier_name, 20); }).join(", ") + (list.length > 2 ? " 외 " + fmt(list.length - 2) + "곳" : "");
    if (!list.length || !ui.can()) return [];
    var c = el("div", "su-note"), acts = el("div", "su-acts");
    c.appendChild(el("b", null, "정밀도 이제 내 순서대로 해요"));
    c.appendChild(el("p", null, "전에는 정밀만 따로 골라 둔 " + names + "에서 만들었어요."));
    if (have.length && have[0] !== v.turn[0]) acts.appendChild(btn(clean(name(have[0]), 14) + (have.length > 1 ? " 외 " + fmt(have.length - 1) + "곳" : "") + " 먼저 하기", "su-b go js-lock", "mv1", function () { first(have, "", function () { post({ seen: true }); }); }));
    acts.appendChild(btn("확인", "su-b", "mv0", function () { post({ seen: true }); }));
    c.appendChild(acts);
    return [c];
  }

  // ---------- 공급사 추가 — 상품 낱말(word)이나 도매매 베스트(best)로 찾은 상품을 공급사로 묶는다 ----------
  var CATS = [["01_00", "전체"], ["01_01", "패션잡화/화장품"], ["01_02", "의류/언더웨어"], ["01_03", "출산/유아동/완구"], ["01_04", "가구/생활/취미"], ["01_05", "스포츠/건강/식품"], ["01_06", "가전/휴대폰/산업"], ["02_00", "해외직배송상품"]];
  // # 이 붙은 것은 받은 공급사끼리만 다시 세운다(서버에 없는 정렬)
  var OWN = [["#ship", "출고 빠른 순"], ["#many", "상품 많은 순"]];
  var ORDERS = { best: [["rq", "인기순"], ["da", "최근 등록순"], ["aa", "낮은 가격순"], ["ad", "높은 가격순"]].concat(OWN),
                 word: [["", "추천순"], ["popular", "인기순"], ["newest", "최신순"], ["price_asc", "낮은 가격순"], ["price_desc", "높은 가격순"]].concat(OWN) };
  var NEW_MIN = 10, NEW_PAGES = 2, FILL_MS = 5000, FILL_MAX = 4, TYPE_MS = 800, TAP_MS = 400;      // 낱말 검색은 분당 20번까지
  var best = feed("best"), word = feed("word"), A = { q: "", off: ui.off(), kept: {}, judge: {}, busy: "", last: "", timer: 0 };
  function feed(kind) { return { kind: kind, q: "", cat: "01_00", so: ORDERS[kind][0][0], own: "", cats: CATS, rows: [], page: 0, more: false, seq: 0, loading: false, loaded: false, error: "", wait: 0, fill: {}, tries: {}, timer: 0, tap: 0, at: 0 }; }
  function now() { return A.q ? word : best; }

  /** 공급사 정보 — 냥허브에 모아 둔 것 → 미리보기 → 그 상품에 딸린 것. 0 과 null 은 모르는 값이다 */
  function sellerOf(it) {
    var has = function (o) { return o && typeof o === "object" && ["avg_price", "item_count", "ship_days", "bundle", "grade"].some(function (k) { return o[k] !== null && o[k] !== undefined && o[k] !== ""; }); };
    return has(it.supplier_summary) ? it.supplier_summary : it.seller_preview || it.item_seller || (it.supplier_summary === undefined && has(it) ? it : null);
  }
  function one(it) {
    return { no: clean(it.item_no, 32), title: clean(it.title, 200) || "(이름 없음)", price: it.price, thumb: clean(it.thumb, 500), id: clean(it.seller_id || it.supplier_id, 64), nick: clean(it.seller_nick || it.supplier_nick, 40),
             reg: !!(it.already_in_suppliers || it.registered), inq: !!it.already_in_queue, blocked: !!it.blocked, info: sellerOf(it), grade: it.grade };
  }
  function groups(f) {
    var by = {}, out = [];
    f.rows.forEach(function (it) {
      var key = it.id || "no" + it.no, g = by[key];
      if (!g) out.push(g = by[key] = { key: key, id: it.id, name: it.nick || it.id || "공급사", rows: [], info: it.info, grade: it.grade, reg: it.reg, inq: it.inq, blocked: it.blocked });
      g.rows.push(it);
      g.info = g.info || it.info;
      g.blocked = g.blocked || it.blocked;
    });
    return out;
  }
  function rowOf(key) { return key && ui.rows().filter(function (it) { return clean(it.supplier_id, 64) === key; })[0] || null; }
  /** 순서에 있나 — 받아 둔 순서가 있으면 그것만 믿는다(베스트 답은 하루까지 묵은 것) */
  function listed(g) { return q.loaded ? !!rowOf(g.id) : !!rowOf(g.id) || g.inq; }
  function bundled(g) { return ui.bundle((g.info || {}).bundle) !== "묶음 불가"; }
  function found(f) {
    var num = function (g, k, none) { return Number((g.info || {})[k]) || none; };
    var out = groups(f).filter(function (g) { return A.kept[g.key] || (A.off.exclude_queued === false || !listed(g)) && (A.off.bundle_ok === false || bundled(g)); });
    if (f.own === "#ship") out.sort(function (a, b) { return num(a, "ship_days", 99) - num(b, "ship_days", 99); });
    if (f.own === "#many") out.sort(function (a, b) { return num(b, "item_count", 0) - num(a, "item_count", 0); });
    return out;
  }
  function url(f, page, fresh) {
    return (f.kind === "best" ? "api/sourcing/best100?cat=" + encodeURIComponent(f.cat) + "&so=" + f.so : "api/sourcing/search?q=" + encodeURIComponent(f.q) + "&page=" + page + (f.so ? "&sort=" + f.so : "")) + (fresh ? "&refresh=1" : "");
  }
  function ask(f, fresh) {
    clearTimeout(f.timer);
    f.timer = f.page = 0;
    f.seq++;
    f.rows = [];
    f.more = false;
    f.fill = {};
    f.tries = {};
    A.kept = {};
    next(f, fresh, NEW_PAGES, 0);
  }
  /** 다음 쪽 — 이미 넣은 곳이 걸러져 새로 보일 곳이 적으면 두 쪽까지만 이어 받는다 */
  function next(f, fresh, auto, base) {
    var seq = f.seq, page = f.page + 1;
    f.loading = true;
    f.error = "";
    drawAdd();
    ui.hint("addCap");
    api(url(f, page, fresh)).then(function (d) {
      if (seq !== f.seq) return;
      f.loading = false;
      if (d && d.ok) {
        f.page = page;
        f.loaded = true;
        f.at = Number(d.fetched_at) * 1000 || 0;
        f.rows = f.rows.concat((d.items || []).map(one));
        f.more = f.kind === "word" && !!d.has_more;
        f.fill[page] = Number(d.seller_pending) || 0;
        if (d.tabs && d.tabs.length) f.cats = d.tabs.map(function (t) { return [clean(t.cat, 12), clean(t.name, 30)]; });
        if (f.more && auto > 0 && found(f).length - base < NEW_MIN) return next(f, false, auto - 1, base);
      } else if (ui.key(d, function () { if (seq === f.seq) next(f, fresh, auto, base); })) f.error = d.notice.title;
      else f.error = clean(d && d.error, 160) || "불러오지 못했어요";
      drawAdd();
      later(f);
    });
  }
  /** 공급사 정보를 덜 받은 쪽은 5초마다 조용히 다시 묻는다 — 쪽마다 네 번까지, 이 화면을 보는 동안만 */
  function later(f) {
    var page = Object.keys(f.fill).filter(function (p) { return f.fill[p] > 0 && (f.tries[p] || 0) < FILL_MAX; })[0];
    if (!page || f.timer || f.loading) return;
    f.timer = setTimeout(function () {
      var seq = f.seq;
      f.timer = 0;
      if (!shown("supAdd") || f !== now()) return;
      f.tries[page] = (f.tries[page] || 0) + 1;
      api(url(f, page, true)).then(function (d) {
        var got = {};
        if (seq !== f.seq) return;
        if (d && d.ok) {
          f.fill[page] = Number(d.seller_pending) || 0;
          (d.items || []).map(one).forEach(function (it) { if (it.info) got[it.id] = it.info; });
          f.rows.forEach(function (it) { it.info = it.info || got[it.id] || null; });
          drawAdd();
        }
        later(f);
      });
    }, FILL_MS);
  }
  function add() {
    if (shown("supAdd")) return;
    A.last = "";
    A.kept = {};
    enter("supAdd", "addBack", function () { form(""); });
    if (!q.loaded) ui.load();
    drawAdd();
    look();
  }
  /** 지금 볼 것이 없으면 받는다 */
  function look() {
    var f = now();
    if (!f.loading && !f.loaded) ask(f); else later(f);
  }
  function find(text) {
    clearTimeout(A.timer);
    if (text === A.q) return;
    A.q = text;
    if (text && word.q !== text) { word.q = text; word.loaded = false; word.loading = false; word.seq++; }
    drawAdd();
    look();
  }
  function drawAdd() {
    if (!shown("supAdd")) return;
    var f = now(), all = groups(f), list = found(f), box = $("addList"), end = [], at = $("supAdd").scrollTop, act = document.activeElement, key = act && act.getAttribute ? act.getAttribute("data-k") : "";
    var set = [f.kind === "best" && f.cat !== "01_00" && f.cats.filter(function (c) { return c[0] === f.cat; }).map(function (c) { return c[1]; })[0], (f.own || f.so) !== ORDERS[f.kind][0][0] && ORDERS[f.kind].filter(function (o) { return o[0] === (f.own || f.so); })[0][1],
               A.off.exclude_queued === false && "넣은 곳도 보기", A.off.bundle_ok === false && "묶음배송 안 되는 곳도"].filter(Boolean);
    badge("addFilter", set.length);
    $("addCap").textContent = [A.q ? "«" + A.q + "» 파는 곳" : "도매매 베스트에서 추천"].concat(set, list.length ? fmt(list.length) + "곳" : []).join(" · ");
    $("addFormGo").textContent = f.loading ? "찾는 중…" : fmt(list.length) + "곳 보기";
    box.innerHTML = "";
    list.forEach(function (g) { box.appendChild(card(g)); });
    if (f.loading) end.push(el("p", "su-s", list.length ? "더 찾는 중…" : "찾는 중…"));
    else if (f.error) end.push(el("p", "msg warn", f.error), btn("다시 시도", "su-b", "a:retry", function () { next(f, false, NEW_PAGES, list.length); }));
    else if (!list.length) end.push(el("p", "card su-empty", !all.length ? (A.q ? "«" + A.q + "» 파는 곳이 없어요. 다른 상품 이름으로 찾아 보세요." : "여기에는 상품이 없어요. 분류를 바꿔 보세요.") : all.every(listed) ? "모두 이미 순서에 넣은 공급사예요." : "거르기에 모두 걸러졌어요."),
      all.length && btn(all.every(listed) ? "넣은 곳도 보기" : "모두 보기", "su-b", "a:open", function () { A.off = { exclude_queued: false, bundle_ok: all.every(listed) ? A.off.bundle_ok : false }; keep(); }));
    if (!f.loading && !f.error && f.more) end.push(btn("더 찾기", "su-b", "a:more", function () { next(f, false, NEW_PAGES, list.length); }));
    if (!f.loading && !f.error && f.kind === "best" && f.at) end.push(el("p", "su-s", clock(f.at) + "에 받은 목록이에요"), btn("새로 받기", "su-lnk", "a:fresh", function () { ask(f, true); }));
    fill($("addEnd"), end);
    $("supAdd").scrollTop = at;
    drawAddForm();
    if (key && st.keys[key] && st.keys[key] !== act) st.keys[key].focus({ preventScroll: true });
  }
  function badge(key, n) {
    $(key).textContent = "거르기" + (n ? " " + n : "");
    $(key).className = "su-b su-fb" + (n ? " go" : "");
  }
  function worth(s) { return s ? [Number(s.avg_price) > 0 && "평균 " + fmt(Math.round(s.avg_price)) + "원", Number(s.ship_days) > 0 && "출고 " + ui.days(s.ship_days)].filter(Boolean) : []; }
  function card(g) {
    var it = rowOf(g.id), first = g.rows[0], s = g.info || {}, n = Number(s.item_count) || 0, j = A.judge[g.key] || {}, inq = listed(g), stop = g.blocked || j.blocked;
    var r = el("div", "su-row" + (inq || stop ? " off" : "")), h = el("div", "su-rh"), nm = el("button", "su-nm"), l1 = el("span", "su-l1"), l2 = el("span", "su-l3 su-l1b"), facts = worth(s), act = null;
    nm.type = "button";
    l1.appendChild(el("span", "su-t", g.name));
    if (stop) l1.appendChild(el("span", "su-tag bad", "막아 둠"));
    else if (!bundled(g)) l1.appendChild(el("span", "su-tag w", "묶음배송 안 됨"));
    l2.appendChild(el("span", "su-t", first.title));
    if (n > 1) l2.appendChild(el("span", null, "등 " + fmt(n) + "개"));
    if (!facts.length) facts = [Number(first.price) > 0 ? "이 상품 " + fmt(first.price) + "원" : ""].filter(Boolean);
    [l1, l2, el("span", "su-l3", facts.join(" · "))].forEach(function (x) { nm.appendChild(x); });
    h.appendChild(el("span", "su-sp"));
    h.appendChild(pic((g.rows.filter(function (x) { return /^https:/.test(x.thumb); })[0] || {}).thumb));
    h.appendChild(nm);
    act = put(g);
    if (act) h.appendChild(act);
    h.addEventListener("click", function () { if (it) openItems(it); else peek(g); });
    r.appendChild(h);
    if (j.note) r.appendChild(el("p", "su-s su-why", j.note));
    return r;
  }
  /** [순서에 넣기] — 이미 넣은 곳이면 몇 번째인지. 막아 둔 곳은 서버가 받지 않아 단추를 두지 않는다 */
  function put(g) {
    var it = rowOf(g.id), j = A.judge[g.key] || {}, b;
    if (it) return btn(fmt(view().pos(it)) + "번째 ›", "su-b", "see:" + g.key, function () { see(it.id); });
    if (listed(g)) return el("span", "su-tag", "이미 넣음");
    if (g.blocked || j.blocked || j.done) return null;
    b = btn(A.busy === g.key ? "넣는 중…" : "순서에 넣기", "su-b go js-lock", "put:" + g.key, function () { insert(g); });
    b.disabled = !!A.busy;
    return b;
  }
  /** 목록으로 돌아가 그 줄을 보인다 */
  function see(key) {
    leaveAll(function () {
      ui.tab("hub");
      calm();
      st.hit = id(key);
      draw();
      var r = [].slice.call(home.querySelectorAll(".su-row")).filter(function (n) { return n.getAttribute("data-qid") === id(key); })[0];
      if (r) r.scrollIntoView({ block: "center" });
    });
  }
  function insert(g) {
    if (A.busy || q.busy) return;
    A.busy = g.key;
    q.busy = "add";                                          // 넣는 동안 온 옛 목록이 새 줄을 지우지 않게
    ui.hint("addCap");
    ui.render();
    drawAdd();
    drawHead();
    api("api/sourcing/quick-add", { method: "POST", body: g.id ? { item_no: g.rows[0].no, supplier_id: g.id } : { item_no: g.rows[0].no } }).then(function (d) {
      var got = d && d.ok && d.queue, bad = d && d.judge && (d.judge.items || []).filter(function (x) { return !x.ok; }).map(function (x) { return [x.label || x.key, x.value].filter(Boolean).join(" "); }).join(" · ");
      var over = function (text, more) { A.busy = ""; A.judge[g.key] = more || {}; free(); drawAdd(); drawHead(); if (text) ui.toast(text); };
      if (got && (got.added || got.reason === "EXISTS")) {
        var key = got.id || (got.item || {}).id;
        A.kept[g.key] = 1;
        A.judge[g.key] = { note: got.added && (bad || got.judge === "bad") ? "확인할 점 · " + (bad || "믿을 만한지 낮게 나왔어요. 냥허브에서 봐 주세요") : "" };
        A.busy = "";
        if (got.added && got.item && q.loaded) { ui.insert(got.item); return spot(key); }
        ui.free();
        return ui.load(function (ok) {
          var it = ui.item(key) || rowOf(g.id);
          if (got.added && it) return spot(it.id);
          ui.toast(it ? "이미 순서에 있어요 · " + fmt(view().pos(it)) + "번째예요" : ok ? "넣었어요. 목록에 보이기까지 조금 걸려요" : "넣었어요. 몇 번째인지는 아직 확인하지 못했어요");
        });
      }
      if (noAnswer(d) && g.id) {                              // 답만 못 받았을 수 있다 — 목록에서 확인한다
        A.busy = "";
        ui.free();
        return ui.load(function (ok) {
          var it = rowOf(g.id);
          if (it) { A.kept[g.key] = 1; return spot(it.id); }
          over(ok ? "넣지 못했어요. 다시 눌러 주세요" : "넣었는지 확인하지 못했어요. 잠시 뒤 순서를 봐 주세요");
        });
      }
      if (d && d.ok && !got) return over("공급사만 등록했어요. 순서에는 냥허브에서 넣어 주세요", { done: true, note: "공급사만 등록했어요. 순서에는 냥허브에서 넣어 주세요" });
      if (got && got.reason === "JUDGE_BAD") return over("막아 둔 공급사라 넣지 않았어요", { blocked: true, note: "막아 둔 공급사예요. 냥허브에서 풀 수 있어요" });
      if (got) return over(got.reason === "BUSY" ? "지금 붐벼요. 잠시 뒤 다시 눌러 주세요" : "순서에 넣지 못했어요" + (got.message ? ": " + clean(got.message, 60) : ""));
      if (ui.key(d, function () { insert(g); })) return over("");
      over(String(d && d.code) === "RATE_LIMITED" ? "1분에 10곳까지 넣을 수 있어요. 잠시 뒤 다시 해 주세요" : clean(d && (d.hint || d.error), 60) || "넣지 못했어요. 다시 눌러 주세요");
    });
  }
  /** 맨 뒤에 들어간 새 공급사를 이번 차례 바로 다음으로 — 잇달아 넣으면 앞에 넣은 곳 바로 뒤 */
  function spot(key) {
    var v = view(), last = ui.item(A.last), it = ui.item(key), after = last && v.turn.indexOf(last) > 0 ? last : v.turn[0], show = function (say) { ui.toast(say, "보기", function () { see(key); }); };
    var said = function () { var now = ui.item(key); return now === view().turn[0] ? "넣었어요 · 바로 이번 차례예요" : fmt(view().pos(now)) + "번째에 넣었어요"; };
    ui.free();
    if (!ui.can() || !after || after === it) { ui.render(); drawAdd(); A.last = key; return show(said()); }
    write("place", { ids: [it.id], at: "next", after: after.id }, function () { return view().pos(ui.item(key)) === view().pos(ui.item(after.id)) + 1; }, function () { A.last = key; show(said()); }, function (got) {
      var now = ui.item(key);
      show(got && now ? "넣었지만 자리는 못 옮겼어요 · " + (now === ui.rows().slice(-1)[0] ? "맨 뒤 " : "") + fmt(view().pos(now)) + "번째예요" : "넣었지만 자리를 옮겼는지는 확인하지 못했어요");
    });
  }

  // 거르기 창 — 공급사 추가(addForm) · 상품 보기(itForm, 넓은 화면에서는 늘 보이는 왼쪽 칸)
  function form(key) {
    st.form = key;
    ["addForm", "itForm"].forEach(function (n) { $(n).classList.toggle("open", n === key); });
    if (key) { quiet(); $(key === "addForm" ? "addFormX" : "itFormX").focus(); }
  }
  function keep() { ui.off(A.off); A.kept = {}; drawAdd(); }
  /** 분류·정렬은 서버가 다시 뽑는다 — 이어 누르면 마지막 것만 */
  function refetch(f) {
    clearTimeout(f.tap);
    f.seq++;
    f.loading = true;
    f.rows = [];
    f.more = false;
    drawAdd();
    f.tap = setTimeout(function () { ask(f); }, TAP_MS);
  }
  function drawAddForm() {
    var f = now(), body = $("addFormBody"), out = [];
    var chips = function (name, list, cur, run) {
      var c = el("div", "su-chips wrapd");
      c.setAttribute("role", "group");
      c.setAttribute("aria-label", name);
      list.forEach(function (x) { var b = btn(x[1], "", name + ":" + x[0], function () { if (x[0] !== cur) run(x[0]); }); b.setAttribute("aria-pressed", String(x[0] === cur)); c.appendChild(b); });
      out.push(el("h4", "su-h", name), c);
    };
    var tick = function (text, k) {
      var l = el("label", "su-tg"), i = el("input");
      i.type = "checkbox";
      i.checked = A.off[k] !== false;
      i.setAttribute("data-k", "x:" + k);
      st.keys["x:" + k] = i;
      i.addEventListener("change", function () { A.off[k] = i.checked; keep(); });
      l.appendChild(i);
      l.appendChild(el("span", null, text));
      out.push(l);
    };
    if (f.kind === "best") chips("분류", f.cats, f.cat, function (v) { f.cat = v; refetch(f); });
    chips("정렬", ORDERS[f.kind], f.own || f.so, function (v) {
      f.own = v.charAt(0) === "#" ? v : "";
      if (f.own || f.so === v) return drawAdd();
      f.so = v;
      refetch(f);
    });
    tick("이미 넣은 공급사 빼고 보기", "exclude_queued");
    tick("묶음배송 안 되는 곳 빼고 보기", "bundle_ok");
    body.innerHTML = "";
    out.forEach(function (n) { body.appendChild(n); });
  }
  on("addFilter", function () { form("addForm"); });
  ["addFormX", "addFormGo", "itFormX", "itFormGo"].forEach(function (n) { on(n, function () { form(""); }); });
  ["addForm", "itForm"].forEach(function (n) { on(n, function (ev) { if (ev.target === $(n)) form(""); }); });
  on("addFormClear", function () {
    var f = now(), was = f.cat + f.so;
    f.cat = "01_00";
    f.so = ORDERS[f.kind][0][0];
    f.own = "";
    A.off = {};
    keep();
    if (was !== f.cat + f.so) refetch(f);
  });
  typed($("addQ"), function (v) { clearTimeout(A.timer); if (!v) find(""); else A.timer = setTimeout(function () { find(v); }, TYPE_MS); });
  on("addQ", function (ev) { if (ev.key === "Enter" && !ev.isComposing) { ev.preventDefault(); find(String(this.value || "").trim()); this.blur(); } }, "keydown");

  // ---------- 상품 보기 — 남은 / 만든 / 뺀 ----------
  // page·offset = 다음에 받을 자리 · at = 이어받는 장을 서버가 받은 때(장이 바뀌면 처음부터) · seq = 공급사를 바꾼 뒤 늦게 온 답을 버린다
  var TABS = [["left", "남은"], ["made", "만든"], ["out", "뺀"]], KINDS = { pending: "left", failed: "left", todo: "left", gone: "left", added: "made", made: "made", sent: "made", live: "made", unknown: "made", excluded: "out" };
  var STATES = { failed: ["실패", "bad"], added: ["만듦", "ok"], made: ["만듦", "ok"], sent: ["보냄", "ok"], live: ["등록됨", "ok"], gone: ["지워짐", "w"], unknown: ["보냄 · 사업자 모름", "w"], excluded: ["저절로 빠짐", ""] };
  var AUTO = 8, COND = ["itQ", "itSort", "itLo", "itHi", "itInc", "itExc", "itSet"], I = { id: "", rows: [], seq: 0 }, setN = -1;
  function openItems(it) {
    start({ id: clean(it.supplier_id, 64), queue: id(it.id), name: name(it), rows: [] });
    pull(false);
  }
  /** 아직 안 넣은 공급사 — 서버에는 순서에 넣은 곳의 상품만 있어, 찾아 둔 상품을 보인다 */
  function peek(g) { start({ id: g.id, group: g, name: g.name, rows: g.rows.map(function (it) { return { item_no: it.no, title: it.title, price: it.price, thumb: it.thumb }; }) }); }
  function start(o) {
    I = Object.assign({ queue: "", group: null, counts: null, tab: "left", picked: false, total: 0, page: 1, offset: 0, at: 0, more: false, loading: false, error: "", restarts: 0, auto: AUTO, seq: I.seq + 1 }, o);
    clear();
    if (!shown("supItems")) enter("supItems", "itBack", function () { form(""); I.seq++; });
    $("supItems").scrollTop = 0;
    drawItems();
  }
  function clear() { COND.forEach(function (n) { $(n).value = ""; }); $("itOth").checked = $("itLive").checked = false; }
  function kind(it) { return KINDS[ui.biz() && it.biz ? it.biz.state : it.state] || "left"; }
  function pull(more) {
    if (I.loading || !I.queue) return;
    ui.hint("itMsg");
    I.loading = true;
    I.error = "";
    if (!more) { I.page = 1; I.offset = I.at = 0; I.rows = []; }
    var seq = ++I.seq;
    drawItems();
    api("api/sourcing/supplier-items?supplier_id=" + encodeURIComponent(I.id) + "&queue_id=" + encodeURIComponent(I.queue) + "&page=" + I.page + (I.offset > 0 ? "&offset=" + I.offset + "&at=" + encodeURIComponent(String(I.at || 0)) : "")).then(function (d) {
      if (seq !== I.seq) return;
      I.loading = false;
      if (d && d.restart && I.restarts < 2) { I.restarts++; return pull(false); }
      if (d && d.ok) {
        var page = Number(d.next_page), off = Number(d.next_offset);
        I.rows = I.rows.concat(d.items || []);
        I.total = Number(d.total) || I.rows.length;
        I.counts = tally(ui.biz() ? d.biz_counts : d.state_counts);
        I.more = !!d.has_more;
        I.at = d.fetched_at || I.at;
        I.page = page > 0 ? page : I.page + 1;                // 옛 서버는 다음 자리를 안 준다
        I.offset = page > 0 && off > 0 ? off : 0;
        if (I.counts && !I.picked && !I.counts.left && I.counts.made) I.tab = "made";      // 다 한 곳은 만든 것부터
      } else if (ui.key(d, function () { if (seq === I.seq) pull(more); })) I.error = d.notice.title;
      else I.error = clean(d && d.error, 160) || "상품을 불러오지 못했어요";
      drawItems();
      onward();
    });
  }
  /** 서버가 센 수를 세 칸으로 — todo 에는 지워진 것(gone)이 이미 들어 있다 */
  function tally(c) {
    var n = function (k) { return Number(c[k]) || 0; };
    return !c ? null : c.todo !== undefined ? { left: n("todo") + n("failed"), made: n("made") + n("sent") + n("live") + n("unknown"), out: n("excluded") } : { left: n("pending") + n("failed"), made: n("added") + n("sent"), out: n("excluded") };
  }
  /** 보일 것이 적거나 끝에 가까우면 이어 받는다 — 드문 말을 찾느라 끝없이 받지 않게 몇 번까지만, 그 뒤는 단추 */
  function onward() {
    var f = $("supItems");
    if (!I.more || I.loading || I.error || I.auto <= 0) return;
    if (seen().length >= 20 && f.scrollTop + f.clientHeight < f.scrollHeight - 900) return;
    I.auto--;
    pull(true);
  }
  function words(key) { return String($(key).value || "").toLowerCase().split(/[\s,]+/).filter(Boolean); }
  function won(key) { return Number(String($(key).value || "").replace(/[^0-9]/g, "")) || 0; }
  function seen() {
    var look = words("itQ"), inc = words("itInc"), exc = words("itExc"), lo = won("itLo"), hi = won("itHi"), set = $("itSet").value, by = { low: 1, high: -1 }[$("itSort").value];
    var out = I.rows.filter(function (it) {
      var t = String(it.title || "").toLowerCase(), has = function (w) { return t.indexOf(w) >= 0; }, p = Number(it.price) || 0, b = it.biz || {};
      return (!I.counts || kind(it) === I.tab) && look.every(function (w) { return has(w) || String(it.item_no).indexOf(w) >= 0; }) && inc.every(has) && !exc.some(has) && (!lo || p >= lo) && (!hi || p > 0 && p <= hi)
        && (!set || same(it.cell_no, set)) && (!$("itOth").checked || (b.others || []).length > 0) && (!$("itLive").checked || b.state === "live");
    });
    return by ? out.sort(function (a, b) { return by * ((Number(a.price) || 0) - (Number(b.price) || 0)); }) : out;
  }
  function conds() {
    var lo = won("itLo"), hi = won("itHi"), said = function (n, a, b) { var w = words(n).join(", "); return w && a + w + b; };
    return [{ low: "낮은 가격순", high: "높은 가격순" }[$("itSort").value], (lo || hi) && (lo ? fmt(lo) + "원부터" : "") + (lo && hi ? " " : "") + (hi ? fmt(hi) + "원까지" : ""), said("itInc", "«", "» 있는 것"), said("itExc", "«", "» 없는 것"), $("itSet").value && $("itSet").value + "번째 세트",
            $("itOth").checked && "다른 사업자가 한 것", $("itLive").checked && "마켓에 등록된 것"].filter(Boolean);
  }
  function drawHead() {
    if (!shown("supItems")) return;
    var it = I.queue && ui.item(I.queue), v = view(), g = I.group, act = null, s = it ? it.supplier_summary || it : g && g.info || {}, grade = clean(s.grade || g && g.grade, 12);
    if (g && rowOf(g.id)) { openItems(rowOf(g.id)); return; }                       // 방금 순서에 넣었다
    $("itName").textContent = I.name;
    $("itSub").textContent = it ? fmt(v.rows.length) + "곳 중 " + fmt(v.pos(it)) + "번째" + (it === v.run ? " · 만드는 중" : it === v.top ? " · 이번 차례" : ui.over(it) ? " · 다 함" : ui.paused(it) ? " · 쉼" : "") : Number(s.item_count) ? "상품 " + fmt(s.item_count) + "개" : "";
    if (it) { act = action(it, v, v.gone(it) && it !== v.top); if (act && act.addEventListener && /su-b/.test(act.className)) { act.className = "su-b go js-lock"; act.addEventListener("click", function () { leaveAll(); }); } }
    else if (g) act = put(g);
    fill($("itDo"), [act]);
    $("supMore").hidden = !it;
    var facts = it ? [] : worth(s).concat(ui.bundle(s.bundle).replace("묶음", "묶음배송"), grade ? "등급 " + grade : "", g && g.reg ? "냥허브에 등록된 곳" : "").filter(Boolean);
    $("itFacts").hidden = !g;
    $("itFacts").textContent = facts.concat("순서에 넣으면 상품을 모두 받아요. 지금은 찾은 " + fmt(I.rows.length) + "개만 보여요").join(" · ");
  }
  function drawItems() {
    if (!shown("supItems")) return;
    drawHead();
    var rows = seen(), c = conds(), find = String($("itQ").value || "").trim(), end = [], cap = $("itCap"), narrow = c.length || find, sets = Math.max.apply(null, [0].concat(I.rows.map(function (it) { return Number(it.cell_no) || 0; }), ((ui.item(I.queue) || {}).cells || []).length)), set = $("itSet");
    if (setN !== sets) {
      var was = set.value;
      setN = sets;
      set.innerHTML = "";
      for (var i = 0; i <= sets; i++) { var o = el("option", null, i ? i + "번째 세트" : "모든 세트"); o.value = i ? String(i) : ""; set.appendChild(o); }
      set.value = was;
    }
    $("itSetBox").hidden = !sets;
    $("itBiz").hidden = !ui.biz();
    $("itFilter").hidden = $("itForm").hidden = !!I.group;
    fill($("itTabs"), I.counts ? TABS.map(function (t) {
      var b = btn(t[1] + " " + fmt(I.counts[t[0]]), "", "t:" + t[0], function () { I.tab = t[0]; I.picked = true; changed(); });
      b.setAttribute("aria-pressed", String(I.tab === t[0]));
      return b;
    }) : []);
    badge("itFilter", c.length);
    $("itFormGo").textContent = fmt(rows.length) + "개 보기";
    fill(cap, narrow ? [el("span", "su-g", c.concat(find ? "«" + find + "»" : [], fmt(rows.length) + "개").join(" · ")), btn("조건 지우기", "su-lnk", "i:clear", function () { clear(); changed(); })] : []);
    msg($("itMsg"), I.error);
    $("itList").innerHTML = "";
    rows.forEach(function (it) { $("itList").appendChild(item(it)); });
    if (I.loading) end.push(el("p", "su-s", I.rows.length ? "이어서 불러오는 중…" : "불러오는 중…"));
    else if (I.error) end.push(btn("다시 시도", "su-b", "i:retry", function () { pull(I.rows.length > 0); }));
    else {
      if (!rows.length) end.push(el("p", "card su-empty", I.more ? "받은 " + fmt(I.rows.length) + "개 중에는 없어요" : narrow ? "조건에 맞는 상품이 없어요" : !I.rows.length ? "아직 받은 상품이 없어요. 차례가 되면 상품을 받아요" : I.tab === "out" ? "저절로 빠진 상품이 없어요. 냥허브에서 직접 뺀 상품은 여기 안 나와요" : "여기에는 상품이 없어요"));
      if (I.more) end.push(btn("더 불러오기 · 아직 안 받은 " + fmt(Math.max(0, I.total - I.rows.length)) + "개", "su-b", "i:more", function () { I.auto = AUTO; pull(true); }));
      else if (rows.length && !I.group) end.push(el("p", "su-s", "여기까지예요 · " + fmt(rows.length) + "개"));
    }
    fill($("itEnd"), end);
  }
  function changed() { I.auto = AUTO; $("supItems").scrollTop = 0; drawItems(); onward(); }
  function tag(text, look) { return el("span", "su-tag " + (look || ""), text); }
  /** 어디로 올렸나 — 이 앱의 기록과 서버 상태를 합친 것. 서버만 아는 전송은 어느 쪽인지 모른다 */
  function where(it) {
    var up = it.state === "sent" || it.biz && ["sent", "live"].indexOf(it.biz.state) >= 0;
    return it.made === "adv" ? ["정밀로 올림", "now"] : it.made === "doing" ? ["정밀로 만드는 중", "now"] : it.made === "basic" ? ["기본으로 올림", "ok"] : up ? ["올림 · 확인 안 됨", "w"] : null;
  }
  function item(it) {
    var r = el("div", "su-it"), t = el("div", "su-g"), p = el("span", "su-l3"), tags = el("span", "su-tags"), b = ui.biz() && it.biz, made = ui.precise() ? where(it) : null, s = STATES[b ? b.state : it.state], acts = [];
    r.appendChild(pic(/^https:/.test(it.thumb || "") ? it.thumb : ""));
    t.appendChild(el("b", null, clean(it.title) || "(이름 없음)"));
    p.appendChild(el("strong", null, it.price === null || it.price === undefined ? "가격 모름" : fmt(it.price) + "원"));
    p.appendChild(el("span", null, " · " + clean(it.item_no, 20) + (it.cell_no ? " · " + fmt(it.cell_no) + "번째 세트" : "")));
    t.appendChild(p);
    if (made) tags.appendChild(tag(made[0], made[1]));
    if (s && (b || !made)) tags.appendChild(tag(b && b.state === "gone" && !b.at ? "스피드고에 없음" : s[0] + (b && b.state === "gone" ? " " + b.at.slice(5).replace("-", "/") : ""), s[1]));
    if (b) {
      (b.others || []).forEach(function (o) { tags.appendChild(tag((ui.bizName(o.id) || "다른 사업자") + "에서 " + (o.state === "live" ? "등록됨" : "보냄"))); });
      if (b.redo) tags.appendChild(tag("다음 세트에 먼저 해요", "now"));
      if (b.redo || ["gone", "failed", "unknown"].indexOf(b.state) >= 0) acts.push(redo(it, b));
    }
    if (tags.children.length) t.appendChild(tags);
    r.appendChild(t);
    if (ui.precise() && I.queue && kind(it) === "left" && !it.made && Number(it.price) > 0) {
      var up = btn("정밀로 만들기", "su-b js-lock", "adv:" + it.item_no, function () {
        var o = { item_no: it.item_no, title: it.title, price: it.price, thumb: it.thumb, queue_id: Number(I.queue), supplier_id: I.id, supplier_name: I.name };
        leaveAll(function () { ui.adv(o); });
      });
      up.setAttribute("data-demo", "sup-adv");
      acts.push(up);
    }
    if (acts.length) { var a = el("span", "su-do"); acts.forEach(function (x) { a.appendChild(x); }); r.appendChild(a); }
    return r;
  }
  function redo(it, b) {
    var go = btn(b.redo ? "취소" : ui.biz().redo_charge ? "다시 하기 · 상품 1개분" : "다시 하기 · 무료", "su-b js-lock", "redo:" + it.item_no, function () {
      go.disabled = true;
      api("api/sourcing/queue/biz-redo", { method: "POST", body: { biz_id: ui.biz().id, queue_id: I.queue, item_no: it.item_no, cancel: !!b.redo } }).then(function (d) {
        go.disabled = false;
        if (!d || !d.ok || !d.changed) return ui.toast(clean(d && d.error, 60) || "바꾸지 못했어요. 새로 고친 뒤 다시 해 주세요");
        b.redo = !b.redo;
        drawItems();
        ui.load();
      });
    });
    go.setAttribute("data-demo", "biz-redo");
    return go;
  }
  on("supMore", function () { more(I.queue); });
  on("itFilter", function () { form("itForm"); });
  on("itClear", function () { clear(); changed(); });
  on("supItems", onward, "scroll");
  ["itQ", "itLo", "itHi", "itInc", "itExc"].forEach(function (n) { typed($(n), changed); });
  ["itSort", "itSet", "itOth", "itLive"].forEach(function (n) { on(n, changed, "change"); });

  build();
  $("supMoreClose").addEventListener("click", closeMore);
  $("supMoreScrim").addEventListener("click", closeMore);
  ["supFullBack", "addBack", "itBack"].forEach(function (n) { on(n, function () { leave(1); }); });
  window.addEventListener("popstate", function () {
    var then = st.then;
    if (!st.skip) return leave(1, null, true);
    st.skip--;
    st.then = null;
    if (then) then();
  });
  document.addEventListener("click", function () { if (st.menu) { st.menu = false; draw(); } });
  document.addEventListener("keydown", function (ev) { if (ev.key !== "Escape") return; if (st.menu) { st.menu = false; draw(); } else if (st.more) closeMore(); else if (st.form) form(""); else leave(1); });
  return { draw: draw, add: add, pick: pick, once: function () { post({ queue_id: null }, "원래 순서대로 해요"); } };
};
