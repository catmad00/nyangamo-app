/**
 * 냥아모 정밀모드 화면 — 맞춤가공 탭(회원이 고르고 확인하는 곳)과, 예약·[지금 시작]이 만드는 것의 단계 창.
 * 홈(#pcHome)은 한 화면: ① 결합(AI 가 다 채우고, 마음에 안 드는 카드만 바꾼다) → ② 만드는 중(나가 있어도 됨) → ③ 확인 → 가공내역. 만들기를 시작하면 결합은 확정이고 ①은 보기만 한다. 다음 할 일은 늘 아래 단추 하나.
 * 예약이 만든 상품(auto)과 가공내역에 넣은 상품(listed)은 홈에 섞지 않는다 — 가공내역에서 눌러 같은 확인 화면(viewOne)으로 연다.
 * 고르는 일은 아래에서 올라오는 창 하나(#pcSheet)에서 — 창 위에 창을 쌓지 않고 창 안을 바꾼다. 고르면 닫힌다. 폰의 뒤로 단추는 창만 닫는다.
 * index.html 이 처음 필요할 때 한 번 불러온다. 값은 GET api/precise 하나로 그리고, 누른 것은 api/precise/do 로만 보낸다.
 * 세트권은 서버(nyangamo_precise_pay.py)만 쓴다 — 여기서는 얼마를 쓰는지와 못 쓴 까닭만 보인다. ⛔ 스피드고 저장·마켓 전송을 부르는 코드를 넣지 말 것.
 */
window.Precise = function (ui) {
  "use strict";
  var api = ui.api, el = ui.el, clean = ui.clean, fmt = ui.fmt, $ = function (id) { return document.getElementById(id); };
  var ASKS = [].slice.call($("pcAsks").children), CHAT = $("pcClipAsk").children[0], used = 0;       // 피클은 HTML 에 적힌 링크만 받는다 — 주소를 여기서 만들지 말 것
  var POLL_MS = 5000;
  var st = { data: null, view: "home", step: 0, no: "", part: "photo", busy: false, error: "", timer: 0, seq: 0, seen: {}, order: [], pending: null,
             pick: null, shop: null, pool: null, word: "", mine: null, clip: null, known: null, spare: false, drawn: null, used: 0, layer: null, skip: 0 };
  var MALL = "https://domeme.domeggook.com/s/";
  var DRIVE = "https://drive.google.com/drive/folders/";
  var home = $("pcHome"), sheet = $("pcSheet"), body = home;

  // ---------- 작은 부품 ----------
  function btn(text, cls, run, demo) {
    var b = el("button", "btn" + (cls ? " " + cls : ""), text);
    b.type = "button";
    if (demo) b.setAttribute("data-demo", demo);
    b.addEventListener("click", run);
    return b;
  }
  function post(path, value) { return send("api/precise/" + path, value); }
  /** 피클에 보내는 단추 — 누르는 순간 서버에 부탁을 적고, 링크가 채팅을 연다 */
  function ask(text, cls, run, demo) {
    var a = ASKS[used++];
    a.className = "btn" + (cls ? " " + cls : "");
    a.textContent = text;
    a.setAttribute("data-demo", demo || "");
    a.removeAttribute("aria-disabled");                          // 앞 화면에서 쓰던 표시
    a.onclick = function (e) { if (st.busy) e.preventDefault(); else setTimeout(run, 0); };      // 링크가 채팅을 연 다음에 화면을 다시 그린다
    return a;
  }
  function pic(url, cls, alt) {
    var ours = /^api\//.test(url || "");
    if (!url) return el("span", "pc-pic pc-none" + (cls ? " " + cls : ""), alt || "사진 없음");
    var img = document.createElement("img");
    img.className = "pc-pic" + (cls ? " " + cls : "");
    img.alt = alt || "";
    img.src = ours ? url : "api/sourcing/thumb?url=" + encodeURIComponent(url);
    img.addEventListener("error", function () { if (img.parentNode) img.parentNode.replaceChild(el("span", "pc-pic pc-none", "사진 없음"), img); });
    return img;
  }
  function fileUrl(name) { return st.data.files + name; }
  function head(text, sub) {
    var h = el("div", "pc-h");
    h.appendChild(el("span", null, text));
    if (sub) h.appendChild(el("small", null, sub));
    return h;
  }
  function foot(list) {
    var f = el("div", "pc-foot");
    list.forEach(function (b) { if (b) f.appendChild(b); });
    return f;
  }
  function wait(text) {
    var w = el("div", "pc-wait");
    var spin = el("span", "lspin");
    spin.setAttribute("aria-hidden", "true");
    w.appendChild(spin);
    w.appendChild(el("span", null, text));
    return w;
  }
  function pressed(b, on) { b.setAttribute("aria-pressed", String(on)); return b; }
  function plain(cls, demo, run, label) {
    var b = el("button", cls);
    b.type = "button";
    if (demo) b.setAttribute("data-demo", demo);
    if (label) b.setAttribute("aria-label", label);
    if (run) b.addEventListener("click", run);
    return b;
  }
  function still() { document.documentElement.classList.toggle("pc-page", st.view !== "home"); }
  function find(list, no) { return (list || []).filter(function (j) { return j.item_no === no; })[0] || null; }
  function job(no) { return find(st.data && st.data.jobs, no); }
  function pairOf(no) { return find(st.data && st.data.pairs, no); }

  // ---------- 서버 ----------
  function take(data) {
    if (data && data.ok) { st.raw = JSON.stringify(data); st.data = data; st.error = ""; ui.shops(data.shops); ui.badge(data); } else st.error = clean(data && data.error) || "읽지 못했어요. 다시 눌러 주세요.";
    return !!(data && data.ok);
  }
  function load() {
    var seq = ++st.seq;
    return api("api/precise").then(function (data) {
      if (seq !== st.seq) return;                 // 그새 누른 것이 있으면 늦은 답은 버린다
      if (st.view === "home" && data && data.ok && JSON.stringify(data) === st.raw) return;      // 달라진 것이 없으면 다시 그리지 않는다 — 사진이 깜빡인다
      take(data);
      render();
    });
  }
  function send(path, value) {
    st.busy = true;
    st.seq++;
    render(true);
    return api(path, { method: "POST", body: value }).then(function (data) {
      st.busy = false;
      var ok = take(data);
      render();
      if (!ok) ui.toast(st.error);
      return ok;
    });
  }
  function act(no, name, more) {
    var value = { item_no: no, act: name };
    for (var k in more || {}) value[k] = more[k];
    return send("api/precise/do", value);
  }
  /** 화면은 먼저 바꾸고 뒤에서 저장한다. [만들기]는 이것이 끝난 뒤에 간다 */
  function quiet(no, name, more) {
    var value = { item_no: no, act: name };
    for (var k in more || {}) value[k] = more[k];
    var turn = ++st.seq;
    st.pending = (st.pending || Promise.resolve()).then(function () { return api("api/precise/do", { method: "POST", body: value }); }).then(function (data) {
      if (data && data.ok && turn !== st.seq) return;             // 그새 또 바꿨다 — 마지막 것의 답만 쓴다
      if (!take(data)) ui.toast(st.error);
      render(true);
    });
  }
  function settled(run) { return (st.pending || Promise.resolve()).then(run); }
  function tick() {
    clearTimeout(st.timer);
    st.timer = setTimeout(tick, POLL_MS);
    if (!st.data) return;
    var one = st.view === "one";
    if (one && !st.busy && !document.hidden && (job(st.no) || { todo: [] }).todo.length) return void load();
    if ($("paneAdv").hidden) return;
    var wait = st.data.want.matching || st.data.jobs.concat(st.data.pairs).some(function (j) { return j.todo.length; });
    if (wait && !st.busy && st.view === "home" && !document.hidden && !(st.clip && st.clip.on())) load();      // 영상을 보는 동안에는 다시 그리지 않는다
  }

  // ---------- 상품 줄 ----------
  var NAMES = { naming: "상품명", photo: "대표 이미지", extra: "추가 이미지", intro: "소개 글", shorts: "쇼츠", attrs: "속성" }, PARTS = ["naming", "photo", "extra", "intro", "shorts", "attrs"];
  var DOING = { cands: "추가 상품 찾는 중", naming: "상품명 짓는 중", photo: "그림 그리는 중", attrs: "속성 찾는 중", extra: "추가 이미지 자르는 중", shorts: "쇼츠 만드는 중", intro: "소개 글 만드는 중" };
  var WAYS = { together: "함께 찍기", circle: "추가 상품 붙이기" };
  /** 회원이 맞춤가공에서 만드는 묶음 */
  function batch() { return st.data.jobs.filter(function (j) { return !j.auto && !j.listed && j.stage !== "ok"; }); }
  function all(stage) { return batch().filter(function (j) { return j.stage === stage; }); }
  function onNow() { var o = shown(); return o.map(pairOf).filter(function (p) { return p.on; }); }
  function doingOf(list) { return list.length ? list.map(function (p) { return DOING[p]; }).join(" · ") : "차례를 기다리는 중"; }
  function duo(j, cls) {
    var row = el("span", "pc-two" + (cls ? " " + cls : ""));
    row.appendChild(pic(j.thumb, "", "메인 상품"));
    if (!j.bare) row.appendChild(j.gift ? pic(j.gift.thumb, "", "추가 상품") : el("span", "pc-pic pc-none", "?"));
    return row;
  }
  function newName(j) { return clean(j.naming && j.naming.name || j.title, 120); }
  function nameOf(j) { return clean(j.title, 80) + (j.gift ? " + " + clean(j.gift.title, 70) : ""); }
  /** 얼마에 팔아 얼마 남나 — 서버가 셈한 값 */
  function moneyOf(j) { var m = (j.gift || { money: j.bare_money }).money; return fmt(m.pay) + "원에 팔아 " + fmt(m.won) + "원 남아요"; }
  function left(g) { return fmt(g.money.won) + "원 남음 · " + g.money.pct + "%"; }
  function setRow(title, sub, right) {
    var r = el("div", "pc-set"), t = el("span", null, title);
    t.appendChild(el("small", null, sub));
    r.appendChild(t);
    r.appendChild(right);
    return r;
  }
  function progress() {
    var run = st.data.run, rest = st.data.left, box = el("div", "pc-prog");
    if (run.state === "wait") {                    // 기본이 도는 동안은 차례만 잡아 둔다 — 진행 줄은 위에 하나뿐
      box.appendChild(el("p", "pc-say", run.lost ? "앞 작업이 멈췄어요" : "기본이 끝나면 저절로 시작해요"));
      if (run.lost) box.appendChild(ask("먼저 시작", "full", function () { post("first", {}); }, "pc-first"));
      box.appendChild(btn("예약됨 · 취소", "ghost full", function () { send("api/precise/cancel", {}).then(function (ok) { if (ok) toStep(1); }); }, "pc-cancel"));
      return box;
    }
    var stuck = all("make").filter(function (j) { return j.pay.why && (j.pay.lost || run.state === "stopped"); });
    if (stuck.length) {                            // 세트권이 모자라거나 냥허브가 거절했다 — 까닭과 그만둘 길
      box.appendChild(el("p", "pc-say", clean(stuck[0].pay.why, 160)));
      if (stuck.some(function (j) { return !j.pay.paid; })) box.appendChild(btn("만들기 취소", "ghost full", function () { send("api/precise/cancel", {}).then(function (ok) { if (ok) toStep(1); }); }, "pc-cancel"));
      stuck.filter(function (j) { return j.pay.lost; }).forEach(function (j) {
        box.appendChild(btn("빼기 · " + clean(j.title, 20), "ghost full", function () { act(j.item_no, "off"); }, "pc-off"));
      });
      return box;
    }
    box.appendChild(el("p", "pc-say", (rest === null ? "" : "길어도 약 " + Math.max(1, Math.ceil(rest / 60)) + "분 남았어요. ") + "나가셔도 계속 만들어요."));
    return box;
  }

  // ---------- 홈 — 지금 할 일 하나, 그 아래 접힌 줄 ----------
  var STEPS = ["결합", "만드는 중", "확인"];
  function counts() { var look = all("look").length, n = batch().length; return [n || onNow().length, n - look, look]; }
  function stepNow() { var n = counts(); return n[1] ? 2 : n[2] ? 3 : 1; }
  function toStep(n) { st.step = n; if (n === 3) st.no = ""; go("home"); }
  /** 머리 — 세 단계와 지금 자리. 할 것이 있는 단계는 눌러서 옮겨 간다 */
  function stepHead(right) {
    var h = el("div", "pc-step"), n = counts();
    STEPS.forEach(function (name, i) {
      var on = i + 1 === st.step, b = plain(on ? "now" : n[i] ? "has" : "", on ? "" : "pc-step-" + (i + 1), function () { if (!on) toStep(i + 1); });
      if (on) b.setAttribute("aria-current", "step");
      b.appendChild(el("i", null, String(i + 1)));
      b.appendChild(el("span", null, name + (on && right ? " " + right : "")));
      b.disabled = !on && i > 0 && !n[i];
      h.appendChild(b);
    });
    return h;
  }
  /** 못 만들어 돌려받은 상품 — 다음에 만들 때 없어진다 */
  function backLines(card) {
    st.data.backs.forEach(function (j) { if (!j.auto) card.appendChild(el("p", "pc-msg warn", clean(j.title, 24) + " — " + clean(j.back, 120))); });
  }
  function viewHome() {
    if (!st.step || st.step > 1 && !counts()[st.step - 1]) st.step = stepNow();
    var card = el("section", "pc-focus"), n = counts(), bar = el("div", "pc-next"), made = batch().length;
    body.appendChild(stepHead([made ? "" : n[0] + "/" + st.data.want.top, n[1] + "개", n[2] + "개"][st.step - 1]));
    body.appendChild(card);
    var next = [made ? viewFixed : viewPairs, viewMaking, viewCheck][st.step - 1](card);      // 다음 할 일 하나 — 늘 화면 아래 같은 자리에
    viewRows();
    if (!next) return;
    if (st.busy && next.tagName === "BUTTON") next.disabled = true;
    if (st.step === 1 && !made) bar.appendChild(ui.bizTag(true));
    if (next.note) bar.appendChild(next.note);
    bar.appendChild(next);
    body.appendChild(bar);
  }
  function lineRow(title, sub, run, demo) {
    var b = plain("pc-line1", demo, run);
    b.appendChild(el("span", null, title));
    b.appendChild(el("small", null, sub + " ›"));
    return b;
  }
  function viewRows() {
    var box = el("div", "pc-lines"), send = [].concat.apply([], st.data.groups.map(function (g) { return g.items; })).filter(function (i) { return i.state === "wait"; }).length;
    if (send) box.appendChild(lineRow("보내기 전", send + "개", toShip, "pc-ship"));
    box.appendChild(lineRow("정밀 설정", "", openOpts, "pc-opts"));
    body.appendChild(box);
  }
  function toShip() { ui.made("wait", "precise"); }
  /** 만들기를 시작한 뒤의 ① — 무엇을 만드는지 보기만 */
  function viewFixed(card) {
    var list = el("div", "pc-items");
    backLines(card);
    card.appendChild(el("p", "pc-say", "만들기를 시작해서 보기만 할 수 있어요"));
    batch().forEach(function (j) {
      var r = el("div", "pc-item fixed"), t = el("span", "pc-itxt");
      r.appendChild(duo(j));
      t.appendChild(el("b", null, clean(j.title, 80)));
      t.appendChild(el("small", null, j.gift ? "+ " + clean(j.gift.title, 70) : "추가 상품 없이"));
      if (j.gift) t.appendChild(el("strong", null, WAYS[j.photo.style]));
      r.appendChild(t);
      list.appendChild(r);
    });
    card.appendChild(list);
    return btn(all("make").length ? "만드는 중 보기" : "확인하기", "full", function () { toStep(stepNow()); }, "pc-back-now");
  }

  // ---------- ① 상품결합 — 공급사와 세트 수만 정하면 AI 가 다 채운다. 회원은 마음에 안 드는 카드만 누른다 ----------
  /** 짝을 바꾸거나 다시 읽어도 차례는 그대로 — 새 짝은 뒤에 붙는다 */
  function shown() {
    var nos = st.data.pairs.map(function (p) { return p.item_no; });
    st.order = st.order.filter(function (no) { return nos.indexOf(no) >= 0; });
    nos.forEach(function (no) { if (st.order.indexOf(no) < 0) st.order.push(no); });
    return st.order;
  }
  /** 예비 — 짝까지 맞춰 둔 것. 만들기와 세트권에는 세지 않는다. 한 번 넘겨 본 것은 뒤로 */
  function reserve() {
    var shops = st.data.want.suppliers.map(function (s) { return s.queue_id; });
    var list = shown().map(pairOf).filter(function (p) { return !p.on && (p.gift || p.bare) && (!shops.length || shops.indexOf(p.queue_id) >= 0); });
    return list.filter(function (p) { return !p.skip; }).concat(list.filter(function (p) { return p.skip; }));
  }
  /** 새로 들어온 짝을 나간 짝의 자리에 — 목록이 밀리지 않는다 */
  function seat(was, before) {
    var now = onNow().filter(function (p) { return before.indexOf(p.item_no) < 0; })[0];
    if (!now) return "";
    var at = st.order.indexOf(was);
    st.order = st.order.filter(function (n) { return n !== now.item_no; });
    st.order.splice(at < 0 ? st.order.length : at, 0, now.item_no);
    return now.item_no;
  }
  /** 짝 하나를 바꾸고(다른 결합 · 빼기 · 예비 넣기) 그 자리에 앉힌다 → 새 짝 번호 */
  function change(no, name, more) {
    var before = onNow().map(function (p) { return p.item_no; });
    return settled(function () { return act(no, name, more); }).then(function (ok) { return ok ? { now: seat(no, before) } : null; });
  }
  function unitOf(n) {
    var sets = Math.floor(n / 20), rest = n % 20;
    return "세트권 " + (sets ? sets + "장" : "") + (sets && rest ? " + " : "") + (rest ? "상품 " + rest + "개분" : "");
  }
  /** 값 — 시작할 때 쓴다. 상품을 나중에 빼면 돌아오지 않는다는 것까지 누르기 전에 */
  function costOf(n) {
    return unitOf(n) + "을 시작할 때 써요. 그림을 못 만든 상품 몫은 돌려받고, 시작한 뒤에 직접 뺀 상품은 돌려받지 않아요.";
  }
  function shopName(list) { return list.length ? (clean(list[0].supplier_name, 24) || "공급사") + (list.length > 1 ? " 외 " + (list.length - 1) + "곳" : "") : "모든 공급사"; }
  function shopLine(list, run) {
    var b = plain("pc-shop", "pc-shop", run);
    b.appendChild(el("span", null, "공급사"));
    b.appendChild(el("b", null, shopName(list)));
    b.appendChild(el("i", null, "▾"));
    return b;
  }
  // 보기 그림(텀블러 · 세척솔) — 사진 대신 그려 넣는다
  var CUP = '<rect x="28" y="12" width="24" height="7" rx="3" fill="#8A97AD"/><path d="M25 19h30l-3.4 46a4 4 0 0 1-4 3.6H32.4a4 4 0 0 1-4-3.6z" fill="#4C6FA8"/><path d="M26.6 34h26.8l-1.1 15H27.7z" fill="#DCE6F5"/><path d="M31 23l2 40" stroke="#fff" stroke-opacity=".45" stroke-width="2.4" stroke-linecap="round"/>';
  var BRUSH = '<path d="M40 40v26" stroke="#C48A3F" stroke-width="5" stroke-linecap="round"/><circle cx="40" cy="67" r="4.4" fill="none" stroke="#C48A3F" stroke-width="2.6"/><rect x="31" y="12" width="18" height="30" rx="8" fill="#F2D9A8"/><path d="M31 19h18M31 25h18M31 31h18M31 37h18" stroke="#D9AE62" stroke-width="2"/>';
  function stepper(n, max, run, unit, demo) {
    var box = el("div", "pc-num");
    [["−", -1], ["", 0], ["+", 1]].forEach(function (x) {
      if (!x[1]) return box.appendChild(el("b", null, n + unit));
      var k = plain("", demo + (x[1] > 0 ? "-up" : "-down"), function () { run(n + x[1]); }, x[1] > 0 ? "하나 더" : "하나 빼기");
      k.textContent = x[0];
      k.disabled = st.busy || n + x[1] < 1 || n + x[1] > max;
      box.appendChild(k);
    });
    return box;
  }
  /** 결합이 무엇인지 — 보기 그림 하나와 고르는 기준 한 줄 */
  function showHow(card) {
    var fig = el("div", "pc-how"), row = el("div", "pc-howrow");
    fig.setAttribute("role", "img");
    fig.setAttribute("aria-label", "예시 — 메인 상품 텀블러와 추가 상품 세척솔을 한 세트 상품으로 결합해요");
    [["메인 상품", CUP], ["+"], ["추가 상품", BRUSH], ["="], ["한 세트 상품", CUP + BRUSH]].forEach(function (x, i) {
      if (!x[1]) return row.appendChild(el("b", null, x[0]));
      var c = el("span", i === 4 ? "set" : null), art = el("i");
      art.innerHTML = '<svg viewBox="0 0 80 80" aria-hidden="true">' + (i === 4 ? '<g transform="translate(-13 0)">' + CUP + '</g><g transform="translate(17 0)">' + BRUSH + "</g>" : x[1]) + "</svg>";
      c.appendChild(art);
      c.appendChild(el("small", null, x[0]));
      row.appendChild(c);
    });
    fig.appendChild(row);
    card.appendChild(fig);
    card.appendChild(el("p", "pc-say pc-rule", "같이 쓰고 같이 보낼 수 있는 상품을 AI가 골라요."));
  }
  function viewPairs(card) {
    var d = st.data, w = d.want, on = onNow(), spare = reserve(), empty = w.top - on.length, seen = st.known, p = st.pool;
    backLines(card);
    card.appendChild(shopLine(w.suppliers, function () { openShops("many"); }));
    card.appendChild(setRow("세트 수", "상품 " + w.top + "개 · 세트권 " + w.sets + "장", stepper(w.sets, w.sets_max, function (n) { post("want", { sets: n }); }, "세트", "pc-sets")));
    if (!on.length && !w.matching) {
      if (!p) loadPool();
      if (p && !p.loading && !p.suppliers.length) {
        card.appendChild(el("p", "pc-msg warn", p.error || "대기열에 맞춤가공할 공급사가 아직 없어요. 공급사를 먼저 담아 주세요."));
        card.appendChild(btn("공급사 추가", "ghost full", openSups, "pc-sups"));
      } else showHow(card);
    }
    if (w.matching) {
      var line = el("div", "pc-now"), spin = el("span", "lspin");
      spin.setAttribute("aria-hidden", "true");
      line.appendChild(spin);
      line.appendChild(el("span", null, w.top + "개 중 " + (on.length - on.filter(open).length) + "개 결합했어요 · 다른 탭을 봐도 이어져요"));
      line.appendChild(plain("lnkbtn", "pc-stop", function () { post("scan", { stop: true }); })).textContent = "그만 찾기";
      card.appendChild(line);
    }
    var list = el("div", "pc-items");
    on.forEach(function (j) { list.appendChild(itemRow(j, seen && !seen[j.item_no])); });
    if (empty > 0 && (on.length || w.matching)) {
      var hole = el("div", "pc-hole");
      hole.appendChild(el("span", null, w.matching ? "남은 " + empty + "자리를 찾고 있어요" : "빈 자리 " + empty + "개"));
      if (!w.matching && !w.need) hole.appendChild(ask("더 찾기", "ghost small", function () { post("scan", {}); }, "pc-scan-more"));
      list.appendChild(hole);
    }
    card.appendChild(list);
    st.known = {};
    d.pairs.forEach(function (j) { st.known[j.item_no] = true; });
    if (spare.length) viewSpare(card, spare);
    if (w.matching) return w.stale ? ask("상품결합 이어서 하기", "full", function () { post("scan", {}); }, "pc-scan") : off("상품결합 중 · " + (on.length - on.filter(open).length) + "/" + w.top);
    if (w.need) return (w.spare >= w.need && !on.some(open) ? btn : ask)((on.length ? "상품결합 이어서 · " : "상품결합 시작 · ") + w.need + "개", "full", function () { settled(function () { return post("scan", {}); }); }, "pc-scan");
    var lack = on.filter(function (j) { return j.gift && !j.count.from; });
    if (lack.length) return btn("메인 상품 개수 정하기 · " + lack.length + "개", "full", function () { go("pair", lack[0].item_no); }, "pc-count-go");
    var make = ask((d.run.busy ? "기본 끝나면 만들기 · " : "만들기 · ") + unitOf(d.cost), "full", function () {
      settled(function () { return post("make", {}); }).then(function (ok) { if (ok) toStep(2); });
    }, "pc-make");
    make.note = el("div", "pc-note");
    var i = plain("pc-i", "pc-cost", function () { st.info = !st.info; render(true); }, "세트권 안내");
    i.textContent = "ⓘ";
    i.setAttribute("aria-expanded", String(!!st.info));
    make.note.appendChild(el("span", null, "만들기 시작하면 결합을 바꿀 수 없어요"));
    make.note.appendChild(i);
    if (st.info) make.note.appendChild(el("p", "pc-say", costOf(d.cost)));
    return make;
  }
  /** 추가 상품이 아직 없는 메인 상품 — 직접 고른 것. AI 가 그것만 맞춘다 */
  function open(j) { return !j.gift && !j.bare; }
  function off(text) { var b = btn(text, "full", function () {}, "pc-busy"); b.disabled = true; return b; }
  function itemRow(j, fresh) {
    var b = plain("pc-item" + (fresh ? " new" : ""), j.on ? "pc-item" : "pc-spare-item", function () { go("pair", j.item_no); }), t = el("span", "pc-itxt");
    b.appendChild(duo(j));
    t.appendChild(el("b", null, clean(j.title, 80)));
    t.appendChild(el("small", null, j.gift ? "+ " + clean(j.gift.title, 70) : j.bare ? "추가 상품 없이" : "추가 상품은 AI가 고를 차례예요"));
    if (j.gift && !j.count.from && !st.data.want.matching) t.appendChild(el("strong", "warn", "메인 상품 개수를 확인해 주세요"));
    else if (!open(j)) t.appendChild(el("strong", null, fmt((j.gift || { money: j.bare_money }).money.won) + "원 남아요" + (j.gift ? " · " + WAYS[j.way] : "")));
    b.appendChild(t);
    b.appendChild(el("i", null, "›"));
    return b;
  }
  function viewSpare(card, spare) {
    var b = plain("pc-fold", "pc-spare", function () { st.spare = !st.spare; render(true); });
    b.setAttribute("aria-expanded", String(!!st.spare));
    b.appendChild(el("span", null, "예비 " + spare.length + "개"));
    b.appendChild(el("small", null, st.spare ? "접기 ▴" : "바꿔 넣을 수 있어요 ▾"));
    card.appendChild(b);
    if (!st.spare) return;
    var list = el("div", "pc-items");
    spare.forEach(function (j) { list.appendChild(itemRow(j)); });
    card.appendChild(list);
    card.appendChild(el("p", "pc-say", "예비는 세트권을 쓰지 않아요. 남으면 다음 세트에 먼저 써요."));
  }

  // ---------- 창 — 짝 하나 ----------
  function cell(label, node, run, demo) {
    var b = plain("pc-cell", demo, run);
    b.appendChild(node);
    b.appendChild(el("span", "pc-lab", label));
    b.disabled = !run;
    return b;
  }
  function empty(text) { var n = el("span", "pc-pic pc-none duo"); n.appendChild(el("b", null, "+")); n.appendChild(el("span", null, text)); return n; }
  function viewPair() {
    var j = pairOf(st.no), row = el("div", "pc-duo"), say = el("div", "pc-sub"), spare = reserve(), on = onNow();
    if (!j) return go("home");
    row.appendChild(cell(j.on ? "메인 바꾸기" : "메인 상품", pic(j.thumb, "duo", clean(j.title, 60)), j.on ? function () { openMain(j); } : null, "pc-mains"));
    row.appendChild(el("span", "pc-plus", "+"));
    row.appendChild(cell(j.on ? "추가 상품 바꾸기" : "추가 상품", j.gift ? pic(j.gift.thumb, "duo", clean(j.gift.title, 60)) : empty(j.bare ? "추가 상품 없음" : "눌러서 고르기"), j.on ? function () { openGift(j.item_no); } : null, "pc-pick"));
    body.appendChild(row);
    if (j.on) body.appendChild(el("p", "pc-say", "직접 고르기 — 바꿀 사진을 누르세요"));
    say.setAttribute("aria-live", "polite");
    say.appendChild(el("b", null, nameOf(j)));
    if (!open(j)) say.appendChild(el("strong", null, moneyOf(j)));
    say.appendChild(el("small", "why", j.gift ? j.gift.why || "직접 골랐어요" : j.bare ? "추가 상품 없이" : "[상품결합]을 누르면 AI가 이 상품의 추가 상품을 골라요"));
    body.appendChild(say);
    if (j.gift && !j.count.from && !st.data.want.matching) countRow(body, j);
    if (!j.on) return viewSwapIn(j, on);
    if (j.gift) wayRow(j);
    var next = btn(spare.length ? "다른 결합 · 예비 " + spare.length + "개" : "다른 결합 · 예비 없음", "", function () {      // 이 짝은 예비 맨 뒤로 가고, 창은 새 짝을 보인다
      change(j.item_no, "swap", { to: spare[0].item_no }).then(function (r) { if (r && r.now) go("pair", r.now); });
    }, "pc-swap");
    next.disabled = !spare.length;
    body.appendChild(foot([btn("빼기", "ghost", function () {          // 다시 권하지 않는다. 예비가 바로 그 자리에 들어온다
      change(j.item_no, "off").then(function (r) { if (!r) return; go("home"); ui.toast(r.now ? "뺐어요 · 예비로 채웠어요" : "뺐어요"); });
    }, "pc-off"), next]));
  }
  /** 예비를 누르면 — 빈 자리가 있으면 바로, 없으면 바꿀 짝을 누른다 */
  function viewSwapIn(j, on) {
    if (on.length < st.data.want.top) return body.appendChild(foot([btn("이 결합 넣기", "full", function () { act(j.item_no, "on", { v: true }).then(function (ok) { if (ok) go("home"); }); }, "pc-put")]));
    var grid = el("div", "pc-slots");
    body.appendChild(head("어느 결합과 바꿀까요?", "누르면 바로 바뀌어요"));
    on.forEach(function (p) {
      var b = plain("pc-slot", "pc-put", function () { change(p.item_no, "swap", { to: j.item_no }).then(function (r) { if (r) go("home"); }); }, clean(p.title, 60) + "과 바꾸기");
      b.appendChild(duo(p));
      grid.appendChild(b);
    });
    body.appendChild(grid);
  }
  /** 그림을 어떻게 만들지 — 이 결합의 사진으로 모양을 미리 보인다. AI 가 고른 것이 처음 값 */
  function wayRow(j) {
    var box = el("div", "pc-ways");
    box.setAttribute("role", "radiogroup");
    box.setAttribute("aria-label", "그림 방식");
    Object.keys(WAYS).forEach(function (k) {
      var b = plain("pc-way", "pc-way-" + k, function () { if (j.way !== k) act(j.item_no, "way", { v: k }); }), art = el("span", "art " + k);
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", String(j.way === k));
      art.appendChild(pic(j.thumb, "", ""));
      art.appendChild(pic(j.gift.thumb, "", ""));
      b.appendChild(art);
      b.appendChild(el("b", null, WAYS[k]));
      b.appendChild(el("small", null, j.way_ai === k ? "AI 추천" : ""));
      box.appendChild(b);
    });
    body.appendChild(box);
  }
  function countRow(card, j) {
    card.appendChild(setRow("한 번에 보내는 메인 상품", "확실하지 않아요 — 맞춰 주세요", stepper(j.count.n, 20, function (n) { act(j.item_no, "count", { n: n }); }, "개", "pc-count")));
    card.appendChild(btn(j.count.n + "개가 맞아요", "ghost full", function () { act(j.item_no, "count", { n: j.count.n }); }, "pc-count-ok"));
  }

  // ---------- 창 — 공급사 고르기. 수백 곳이라 이름으로 찾고, 보이는 만큼만 그린다 ----------
  function loadPool() {
    st.pool = { suppliers: [], loading: true };
    return api("api/precise/pool").then(function (data) {
      st.pool = data && data.ok ? data : { suppliers: [], error: clean(data && data.error) || "공급사를 불러오지 못했어요." };
      if (st.view === "shops") paintShops(); else render(true);
    });
  }
  /** mode: many = 짝을 찾을 공급사들(홈) · one = 메인 상품을 볼 한 곳(고르기 창) */
  function openShops(mode) {
    var picked = {};
    if (mode === "many") st.data.want.suppliers.forEach(function (s) { picked[s.queue_id] = s; });
    st.shop = { mode: mode, picked: picked, word: "", n: 0 };
    go("shops");
    if (!st.pool || !st.pool.suppliers.length) loadPool();
  }
  /** 최근에 짝을 만든 공급사 먼저, 그다음 대기열 순서 */
  function shopRows() {
    var seen = {}, word = st.shop.word.toLowerCase(), by = {}, all = st.pool ? st.pool.suppliers : [];
    all.forEach(function (s) { by[s.queue_id] = s; });
    var recent = st.data.want.suppliers.concat(st.data.jobs.slice().reverse(), st.data.pairs.filter(function (p) { return p.on || p.by_me; })).map(function (d) { return by[d.queue_id]; });
    recent = recent.filter(function (s) { return s && !seen[s.queue_id] && (seen[s.queue_id] = true); }).slice(0, 5);
    var rows = recent.concat(all.filter(function (s) { return recent.indexOf(s) < 0; }));
    return { recent: word ? 0 : recent.length, rows: word ? rows.filter(function (s) { return String(s.supplier_name || s.supplier_id).toLowerCase().indexOf(word) >= 0; }) : rows };
  }
  function viewShops() {
    var q = st.shop, many = q.mode === "many", i = el("input", "pc-sup"), list = el("div", "pc-list");
    i.id = "pcFindShop"; i.type = "search"; i.placeholder = "공급사 이름으로 찾기"; i.value = q.word;
    i.setAttribute("aria-label", "공급사 이름으로 찾기");
    i.addEventListener("input", function () { q.word = i.value.trim(); paintShops(); });
    body.appendChild(i);
    list.id = "pcShops";
    list.addEventListener("scroll", function () { if (list.scrollTop + list.clientHeight > list.scrollHeight - 300) moreShops(); });
    body.appendChild(list);
    var add = btn("+ 공급사 추가", "ghost", openSups, "pc-sups");
    q.ok = many ? btn("", "", function () {
      var picked = Object.keys(q.picked).map(function (k) { return { queue_id: q.picked[k].queue_id, supplier_name: q.picked[k].supplier_name }; });
      post("want", { suppliers: picked }).then(function (ok) { if (ok) go("home"); });
    }, "pc-shop-ok") : null;
    body.appendChild(foot([add, q.ok]));
    paintShops();
  }
  function paintShops() {
    var list = $("pcShops"), q = st.shop, p = st.pool || {};
    if (!list) return;
    list.textContent = "";
    q.n = 0;
    q.got = shopRows();
    if (p.error) list.appendChild(el("p", "pc-msg warn", p.error));
    if (p.loading) return void list.appendChild(wait("공급사를 불러오는 중"));
    if (!q.word) list.appendChild(shopRow(null));
    if (!q.got.rows.length) list.appendChild(el("p", "pc-say", q.word ? "«" + q.word + "»이 들어간 공급사가 대기열에 없어요." : "대기열에 공급사가 없어요. [공급사 추가]를 눌러 주세요."));
    moreShops();
    shopOk();
  }
  function moreShops() {
    var q = st.shop, list = $("pcShops"), end = Math.min(q.got.rows.length, q.n + 40);
    for (; q.n < end; q.n++) {
      if (q.got.recent && (q.n === 0 || q.n === q.got.recent)) list.appendChild(el("p", "pc-cap", q.n ? "대기열 순서" : "최근 쓴 공급사"));
      list.appendChild(shopRow(q.got.rows[q.n]));
    }
  }
  /** s 가 null 이면 «모든 공급사» */
  function shopRow(s) {
    var q = st.shop, many = q.mode === "many";
    var b = plain("pc-shoprow", s ? "pc-shop-row" : "pc-shop-all", function () {
      if (!many) return pickShop(s);
      if (!s) q.picked = {}; else if (q.picked[s.queue_id]) delete q.picked[s.queue_id]; else q.picked[s.queue_id] = s;
      [].forEach.call($("pcShops").querySelectorAll(".pc-shoprow"), function (n) { n.setAttribute("aria-checked", String(n.isOn())); });
      shopOk();
    });
    b.isOn = function () { return many ? s ? !!q.picked[s.queue_id] : !Object.keys(q.picked).length : (st.pick.shop ? st.pick.shop.queue_id : null) === (s ? s.queue_id : null); };
    b.setAttribute("role", many ? "checkbox" : "radio");
    b.setAttribute("aria-checked", String(b.isOn()));
    b.appendChild(el("i"));
    b.appendChild(el("b", null, s ? clean(s.supplier_name, 40) || s.supplier_id : "모든 공급사"));
    if (s) b.appendChild(el("small", null, s.state === "scanning" ? "살펴보는 중" : "남은 상품 " + fmt(s.mains_total) + "개"));
    return b;
  }
  function shopOk() { var n = Object.keys(st.shop.picked).length; if (st.shop.ok) st.shop.ok.textContent = n ? n + "곳에서 찾기" : "모든 공급사에서 찾기"; }

  // ---------- 창 — 직접 고르기. 메인·추가 같은 부품: 왼쪽 사진 줄, 오른쪽 큰 사진 ----------
  /** 메인 바꾸기 — 그 짝의 공급사에서 팔기 좋은 순서로 */
  function openMain(j) {
    st.pick = { kind: "main", no: j.item_no, chip: "all", shop: { queue_id: j.queue_id, supplier_id: j.supplier_id, supplier_name: j.supplier_name }, every: false, q: "", grid: false, items: [], more: null, loading: false, error: "", sel: "", top: 0 };
    go("pick");
    loadPick();
  }
  function openGift(no) {
    var j = pairOf(no);
    st.pick = { kind: "gift", no: no, chip: j.cands.items.length > 1 ? "ai" : "all", q: "", grid: false, items: [], more: null, loading: false, error: "", sel: j.gift ? j.gift.item_no : "", top: 0 };
    go("pick");
    loadPick();
  }
  function pickShop(s) { st.pick.shop = s; st.pick.every = false; st.pick.sel = ""; go("pick"); loadPick(); }
  /** 상품을 읽는다 — AI 추천은 이미 받아 둔 것이라 묻지 않는다 */
  function loadPick(more) {
    var p = st.pick, page = more ? "&page=" + more.page + (more.offset ? "&offset=" + more.offset + "&at=" + more.at : "") : "", key, url, s = p.shop;
    if (!more) { p.items = []; p.more = null; p.top = 0; }
    p.error = "";
    if (p.chip === "ai") { p.loading = false; return render(true); }
    key = p.loading = [p.chip, s && s.queue_id, p.every, p.q, page].join("|");
    render(true);
    url = p.kind === "gift" ? "api/precise/gifts?item_no=" + p.no + "&q=" + encodeURIComponent(p.q) + (page || "&page=1")
      : p.every && s ? "api/sourcing/supplier-items?supplier_id=" + encodeURIComponent(s.supplier_id) + "&queue_id=" + s.queue_id + page
      : "api/precise/pool?q=" + encodeURIComponent(p.q) + (s ? "&queue_id=" + s.queue_id : "") + page;
    api(url).then(function (data) {
      if (st.pick !== p || p.loading !== key) return;              // 다른 것으로 바꾼 뒤 늦게 온 답
      p.loading = false;
      if (data && data.ok) {
        p.items = p.items.concat((data.items || data.mains).filter(function (i) { return Number(i.price) > 0 && (!i.state || i.state === "pending" || i.state === "failed"); }).map(function (i) {
          return s && !i.queue_id ? { item_no: i.item_no, title: i.title, price: Number(i.price), thumb: i.thumb, queue_id: s.queue_id } : i;
        }));
        p.more = data.has_more ? { page: data.next_page || (more ? more.page : 1) + 1, offset: data.next_offset, at: data.fetched_at } : null;
      } else p.error = clean(data && data.error) || "상품을 불러오지 못했어요.";
      if (p.more && !pickRows().length && (p.dig = (p.dig || 0) + 1) < 6) return loadPick(p.more);      // 찾는 말이 다음 쪽에 있을 수 있다
      p.dig = 0;
      if (p.kind === "main" && s && !p.every && !p.q && !p.error && !p.items.length) { p.every = true; return loadPick(); }      // 팔기 좋은 것이 없으면 그 공급사 전체를 보인다
      if (st.view === "pick") render(true);
    });
  }
  function pickRows() {
    var p = st.pick, j = p.kind === "gift" ? pairOf(p.no) : null;
    return (p.chip === "ai" ? j.cands.items : p.items).filter(function (i) { return !p.q || i.title.indexOf(p.q) >= 0; });
  }
  /** 메인으로 또 고를 수 없는 까닭 */
  function taken(r) { return job(r.item_no) ? "이미 만들고 있어요" : (pairOf(r.item_no) || {}).on ? "이미 고른 상품이에요" : ""; }
  function chip(text, on, run, demo) { var b = pressed(plain("bcchip", demo, run), on); b.textContent = text; return b; }
  function viewPick() {
    var p = st.pick, gift = p.kind === "gift", j = pairOf(p.no);
    if (!j) return go("home");
    var rows = pickRows(), now = find(rows, p.sel) || !gift && rows.filter(function (r) { return !taken(r); })[0] || rows[0] || null, i = rows.indexOf(now), tools = el("div", "pc-bar");
    if (!gift) body.appendChild(shopLine(p.shop ? [p.shop] : [], function () { openShops("one"); }));
    body.appendChild(findBox(p));
    if (gift && (j.cands.items.length > 1 || j.cands.state !== "ready")) [["ai", "AI 추천"], ["all", "전체"]].forEach(function (c) {
      tools.appendChild(chip(c[1], p.chip === c[0], function () { if (p.chip !== c[0]) { p.chip = c[0]; loadPick(); } }, "pc-chip-" + c[0]));
    });
    tools.appendChild(el("small", null, gift ? "메인 · " + clean(j.title, 40) : p.every ? "이 공급사 상품 모두" : "팔기 좋은 상품"));
    if (p.shop) tools.appendChild(plain("lnkbtn", "pc-every", function () { p.every = !p.every; loadPick(); })).textContent = p.every ? "좋은 것만" : "모두 보기";
    if (rows.length) tools.appendChild(plain("lnkbtn", "pc-grid", function () { p.grid = !p.grid; render(true); })).textContent = p.grid ? "크게 보기" : "모아 보기";
    body.appendChild(tools);
    var area = el("div", "pc-area" + (p.grid ? " grid" : "")), rail = el("div", "pc-rail");
    rail.id = "pcRail";
    rail.setAttribute("role", "radiogroup");
    rail.setAttribute("aria-label", gift ? "추가 상품" : "메인 상품");
    rows.forEach(function (r) {
      var b = plain("pc-th", gift ? "pc-gift" : "pc-main", function () { p.sel = r.item_no; p.grid = false; render(true); }, clean(r.title, 60));
      b.setAttribute("role", "radio");
      b.setAttribute("aria-checked", String(r === now));
      b.appendChild(pic(r.thumb, "", ""));
      if (p.grid) b.appendChild(el("small", null, fmt(r.price) + "원"));
      rail.appendChild(b);
    });
    if (p.more && !p.loading) rail.appendChild(plain("pc-th more", "pc-more", function () { loadPick(p.more); })).textContent = "더 보기";
    if (p.loading && rows.length) rail.appendChild(el("span", "pc-th more", "받는 중"));
    rail.addEventListener("scroll", function () { p.top = rail.scrollTop; });
    if (rows.length) area.appendChild(rail);
    if (!rows.length) area.appendChild(pickNone(p, j));
    else if (!p.grid) area.appendChild(pickBig(p, rows, i));
    body.appendChild(area);
    if (!p.grid) pickFoot(p, j, now);
    rail.scrollTop = p.top;
  }
  function findBox(p) {
    var i = el("input", "pc-sup"), hold = 0;
    i.id = "pcFind"; i.type = "search"; i.placeholder = "상품 이름으로 찾기"; i.value = p.q;
    i.setAttribute("aria-label", "상품 이름으로 찾기");
    i.addEventListener("input", function () { p.q = i.value.trim(); clearTimeout(hold); hold = setTimeout(function () { if (st.pick === p) loadPick(); }, 300); });
    return i;
  }
  /** 고를 것이 정말 없을 때 — 까닭과 할 일 */
  function pickNone(p, j) {
    var box = el("div", "pc-nil"), say = function (t) { box.appendChild(el("p", "pc-say", t)); };
    if (p.loading) box.appendChild(wait("상품을 불러오는 중"));
    else if (p.error) { box.appendChild(el("p", "pc-msg warn", p.error)); box.appendChild(btn("다시 불러오기", "ghost full", function () { loadPick(); }, "pc-again")); }
    else if (p.q || p.more) {
      say(p.q ? "«" + p.q + "»이 들어간 상품이 " + (p.more ? "아직 안 보여요." : "없어요. 다른 말로 찾아 주세요.") : "여기까지는 맞는 상품이 없어요.");
      if (p.more) box.appendChild(btn("더 찾아보기", "ghost full", function () { loadPick(p.more); }, "pc-more"));
    } else if (p.kind === "gift" && p.chip === "ai") {
      say(j.cands.state === "asked" ? "어울리는 상품을 AI가 골라 드려요. 기다리지 않고 [전체]에서 바로 골라도 돼요." : j.cands.note || "값이 맞고 어울리는 상품을 찾지 못했어요. [전체]에서 골라 주세요.");
      box.appendChild(ask(j.cands.state === "asked" ? "AI 추천 받기" : "다시 찾아 달라고 하기", "ghost full", function () { act(j.item_no, "ask", { part: "cands" }); }, "pc-cands"));
    } else if (p.kind === "gift") say("이 메인 상품 값에 맞는 추가 상품이 이 공급사에 없어요. [추가 상품 없이]로 만들거나 다른 메인 상품을 골라 주세요.");
    else {
      say(p.shop ? "이 공급사에는 지금 만들 수 있는 상품이 없어요. 다 만들었거나 아직 살펴보는 중이에요." : "대기열에 만들 상품이 아직 없어요. 공급사를 더 담아 주세요.");
      box.appendChild(btn(p.shop ? "다른 공급사 고르기" : "공급사 추가", "ghost full", p.shop ? function () { openShops("one"); } : openSups, "pc-other-shop"));
    }
    return box;
  }
  function pickBig(p, rows, i) {
    var g = rows[i], gift = p.kind === "gift", box = el("div", "pc-big");
    box.appendChild(tap(pic(g.thumb, "big", clean(g.title, 80)), "크게 보기", function () { st.zoom = i; go("zoom"); }, "pc-zoom"));
    if (p.chip === "ai" && i < 3 && !g.own) box.appendChild(el("span", "pc-tag", "AI 추천"));
    box.appendChild(el("b", "pc-name", clean(g.title, 120)));
    box.appendChild(el("p", "pc-price", "공급가 " + fmt(g.price) + "원" + (g.opt_name ? " · " + clean(g.opt_name, 40) : "")));
    if (g.money) box.appendChild(el("p", "pc-won", gift ? left(g) : "혼자 팔아도 " + fmt(g.money.won) + "원 남음"));
    if (gift && g.why) box.appendChild(el("p", "pc-say", g.why));
    return box;
  }
  function pickFoot(p, j, now) {
    var list = [], gift = p.kind === "gift", twin = !gift && now && taken(now);
    if (gift) list.push(btn("추가 상품 없이", "ghost", function () { takeGift(j, null); }, "pc-bare"));
    if (now) {
      var ok = btn(twin || "이 상품으로", "", function () { if (gift) takeGift(j, now); else takeMain(now); }, gift ? "pc-gift-ok" : "pc-main-ok");
      if (twin) ok.disabled = true;
      list.push(ok);
    }
    if (list.length) body.appendChild(foot(list));
  }
  /** 메인 상품을 정한다 — 바꾸던 짝의 자리에 앉는다. 짝은 [상품결합]이 이 상품만 찾는다. gift = 공급사 목록에서 왔으면 바로 추가 상품을 고른다 */
  function takeMain(it, gift) {
    var was = gift ? null : pairOf(st.pick.no), known = pairOf(it.item_no), s = (st.pick && st.pick.shop) || find2(it.queue_id) || it, before = onNow().map(function (p) { return p.item_no; });
    if (known && known.on) return openGift(it.item_no);
    return settled(function () { return was ? act(was.item_no, "on", { v: false }) : true; }).then(function (ok) {
      return ok && (known && !open(known) ? act(it.item_no, "on", { v: true })
        : post("mains", { items: [{ item_no: it.item_no, title: it.title, price: Number(it.price), thumb: it.thumb, queue_id: it.queue_id, supplier_id: s.supplier_id, supplier_name: s.supplier_name }] }));
    }).then(function (ok) {
      if (!ok) return;
      st.step = 1;
      if (was) seat(was.item_no, before);
      if (gift) openGift(it.item_no); else go("home");
    });
  }
  function find2(id) { return (st.pool ? st.pool.suppliers : []).filter(function (s) { return s.queue_id === id; })[0] || null; }
  function takeGift(j, g) {
    j.gift = g;
    j.bare = !g;
    st.drawn = null;                                  // 뒤 목록도 바로 바꾼다
    go("home");
    if (batch().length) ui.toast("다음에 만들 결합에 넣었어요");
    quiet(j.item_no, "pick", g ? { gift_item_no: g.item_no, item: g } : { bare: true });
  }
  function tap(node, label, run, demo) {
    var b = plain("pc-tap", demo, run, label);
    b.appendChild(node);
    return b;
  }
  /** 옆으로 미는 사진 줄 — 한 장씩 멈춘다. 세로로 넘길 때는 움직이지 않는다(브라우저가 방향을 가른다). done(i) = 멈춘 자리 */
  function slider(nodes, at, done) {
    var box = el("div", "pc-slide"), timer = 0;
    nodes.forEach(function (n) { box.appendChild(n); });
    box.at = at;
    box.to = function (i, now) {
      i = Math.max(0, Math.min(nodes.length - 1, i));
      box.scrollTo({ left: i * box.clientWidth, behavior: now ? "auto" : "smooth" });
      box.at = i;
      if (!now) done(i);
    };
    box.addEventListener("scroll", function () {
      clearTimeout(timer);
      timer = setTimeout(function () {
        var i = box.clientWidth ? Math.round(box.scrollLeft / box.clientWidth) : box.at;
        if (i !== box.at) { box.at = i; done(i); }
      }, 90);
    });
    return box;
  }
  function settle(root) { [].forEach.call(root.querySelectorAll(".pc-slide"), function (s) { if (s.at) s.to(s.at, true); }); }
  // ---------- 창 — 크게 보기. 상세 사진은 받아 둔 것이 있을 때만 이때 불러온다 ----------
  /** 옆으로 넘겨 본다 — [이 상품 고르기]를 누르면 멈춘 상품이 고르기 창에서도 골라져 있다 */
  function viewZoom() {
    var p = st.pick, subs = pickRows(), i = st.zoom, gift = p.kind === "gift";
    var name = el("h4"), price = el("p", "pc-zprice"), spec = el("p", "pc-say"), more = el("div", "pc-long"), num = el("small", "pc-znum"), link = el("a", "pc-out golink", "도매매에서 보기");
    link.target = "_blank";
    link.rel = "noopener";
    var strip = slider(subs.map(function (g) { return pic(g.thumb, "zoom", clean(g.title, 80)); }), i, paint);
    function paint(k) {
      i = k;
      var g = subs[i];
      name.textContent = clean(g.title, 200);
      price.textContent = "공급가 " + fmt(g.price) + "원" + (g.opt_name ? " · " + clean(g.opt_name, 60) : "") + (gift ? " · " + left(g) : "");
      num.textContent = subs.length > 1 ? (i + 1) + " / " + subs.length + " · 옆으로 밀면 다음 상품" : "";
      spec.textContent = more.innerHTML = "";
      link.href = MALL + g.item_no;
      api("api/precise/item?item_no=" + (gift ? p.no + "&sub=" : "") + g.item_no).then(function (data) {
        if (subs[i] !== g || !data || !data.ok) return;
        spec.textContent = clean(data.spec, 100);
        data.pics.forEach(function (u) { more.appendChild(pic(u, "long", "상세 사진")); });
      });
    }
    [strip, num, name, price, spec, more, link].forEach(function (n) { body.appendChild(n); });
    body.appendChild(foot([btn("이 상품 고르기", "full", function () { p.sel = subs[i].item_no; go("pick"); }, "pc-zoom-ok")]));
    paint(i);
  }

  // ---------- ② 만드는 중 ----------
  function making(j) { return j.stage === "make"; }
  /** 상품 하나 — 사진, 이름, 지금 하는 일. 다 된 것은 누르면 확인으로 */
  function jobRow(j) {
    var done = j.stage === "look", b = plain("pc-item", "pc-job", done ? function () { st.step = 3; check(j.item_no); } : null), t = el("span", "pc-itxt");
    b.appendChild(duo(j));
    t.appendChild(el("b", null, newName(j)));
    t.appendChild(el("small", null, done ? "다 만들었어요" : doingOf(j.doing)));
    b.appendChild(t);
    if (done) b.appendChild(el("i", null, "›"));
    b.disabled = !done;
    return b;
  }
  function viewMaking(card) {
    var jobs = batch(), look = all("look").length, run = st.data.run, list = el("div", "pc-items");
    backLines(card);
    card.appendChild(progress());
    jobs.forEach(function (j) { list.appendChild(jobRow(j)); });
    card.appendChild(list);
    return look ? btn("확인하기 · " + look + "개", "full", function () { toStep(3); }, "pc-look")
      : off(run.state === "wait" ? "기본이 끝나면 시작해요" : run.state === "stopped" ? "멈췄어요 — 위를 봐 주세요" : "만드는 중 · " + jobs.length + "개 중 " + look + "개");
  }

  // ---------- 공급사 추가 — 냥허브에 등록해 둔 내 공급사 ----------
  function openSups() { st.word = ""; st.mine = null; go("sups"); loadSups(); }
  function loadSups() {
    var word = st.word;
    api("api/precise/suppliers?q=" + encodeURIComponent(word)).then(function (data) {
      if (word !== st.word) return;
      st.mine = data && data.ok ? data.items : [];
      st.error = data && data.ok ? "" : clean(data && data.error) || "공급사를 불러오지 못했어요.";
      if (st.view === "sups") paintSups();
    });
  }
  function viewSups() {
    body.appendChild(el("p", "pc-say", "냥허브에 등록해 둔 공급사예요. 담으면 대기열에도 들어가요."));
    var i = el("input", "pc-sup");
    i.id = "pcFindSup"; i.type = "search"; i.placeholder = "공급사 이름으로 찾기"; i.value = st.word;
    i.setAttribute("aria-label", "공급사 이름으로 찾기");
    i.addEventListener("input", function () { st.word = i.value.trim(); clearTimeout(viewSups.t); viewSups.t = setTimeout(loadSups, 300); });
    body.appendChild(i);
    var list = el("div");
    list.id = "pcSups";
    body.appendChild(list);
    paintSups();
  }
  /** 담은 공급사의 상품을 끝까지 받는다 — 서버가 몇 초씩 나눠 받으라고 알려 준다 */
  function fetchSup(q, id) {
    if (!id) { q.say = q.say || "담김 ✓"; return paintSups(); }
    q.say = q.say || "상품 받는 중…";
    paintSups();
    api("api/precise/fetch", { method: "POST", body: { queue_id: id } }).then(function (data) {
      var state = data && data.ok ? data.state : data && data.retryable && (q.tries = (q.tries || 0) + 1) < 24 ? "fetching" : "failed";
      if (state === "fetching") {
        if (data.items) q.say = "받는 중 " + fmt(data.items) + "개";
        setTimeout(function () { fetchSup(q, id); }, (data.wait || 5) * 1000);
      } else {
        q.say = state === "ready" ? "상품 " + fmt(data.items) + "개 ✓" : "나중에 다시 받아요";
        q.id = id;
        if (state !== "ready") ui.toast(clean(data && (data.message || data.error)) || "상품을 받지 못했어요. 잠시 뒤 다시 열어 주세요.");
      }
      if (st.view === "sups") paintSups();
    });
  }
  function paintSups() {
    var list = $("pcSups");
    list.innerHTML = "";
    if (st.error) list.appendChild(el("p", "pc-msg warn", st.error));
    if (!st.mine) return void list.appendChild(wait("공급사를 불러오는 중"));
    st.mine.forEach(function (q) {
      list.appendChild(setRow(clean(q.supplier_name, 40) || q.supplier_id, "상품 " + fmt(q.total) + "개", q.queued ? el("span", "pc-in", q.say || "담김 ✓") : btn("담기", "small", function () {
        api("api/sourcing/quick-add", { method: "POST", body: { supplier_id: q.supplier_id } }).then(function (data) {
          if (!(data && data.ok)) return ui.toast(clean(data && data.error) || "담지 못했어요. 다시 눌러 주세요.");
          q.queued = true;
          if (data.queue && !data.queue.added && data.queue.reason !== "EXISTS") { q.say = "담지 못함"; ui.toast(clean(data.queue.message) || "대기열에 담지 못한 공급사예요."); }
          fetchSup(q, data.queue && data.queue.id || q.queue_id);
        });
      }, "pc-sup-add")));
    });
    if (!st.mine.length && !st.error) list.appendChild(el("p", "pc-say", "맞는 공급사가 없어요."));
  }

  // ---------- ③ 확인 — 넘겨 보고 한 번에 ----------
  function checks(j) {
    var k = j.photo.check || {}, ul = el("ul", "pc-check"), g = j.gift;
    if (k.size === undefined) return ul;
    [["count", "메인 상품 " + j.count.n + "개 + 추가 상품 " + g.count + "개가 맞아요", "개수가 달라요"], ["shape", "두 상품 모양이 원본과 같아요", "모양이 원본과 달라요"],
      ["size", "실제 크기 비율과 비슷해요", "크기는 직접 봐 주세요"]].forEach(function (c) {
      var li = el("li", k[c[0]] ? null : "no");
      li.appendChild(el("i", null, k[c[0]] ? "✓" : "!"));
      li.appendChild(el("span", null, k[c[0]] ? c[1] : c[2]));
      ul.appendChild(li);
    });
    return ul;
  }
  function own(file, cls, alt) {
    var img = document.createElement("img");
    if (cls) img.className = cls;
    img.alt = alt || "";
    img.src = fileUrl(file);
    return img;
  }
  function shot(j) { return own(j.photo.file, "pc-shot", "메인 상품과 추가 상품을 함께 담은 대표이미지"); }
  function check(no) { st.no = no; st.part = "photo"; st.drop = false; go("home", no); }
  function mark(j) { return j.item_no + (j.photo.file || ""); }          // 그림이 바뀌면 다시 봐야 한다
  function viewCheck(card) {
    var jobs = batch(), j = find(jobs, st.no) || all("look")[0], no = j.item_no, tabs = el("div", "pc-slots");
    st.no = no;
    backLines(card);
    if (j.stage === "look") st.seen[mark(j)] = true;
    var can = all("look").filter(function (x) { return x.photo.state === "ready"; }), at = jobs.indexOf(j), rest = can.filter(function (x) { return !st.seen[mark(x)]; });
    var next = rest.filter(function (x) { return jobs.indexOf(x) > at; })[0] || rest[0];          // 보던 자리의 다음부터
    jobs.forEach(function (x) {
      var b = pressed(plain("pc-slot", "pc-tab", function () { check(x.item_no); }, clean(x.title, 40)), x === j);
      b.appendChild(x.photo.file ? own(x.photo.file) : pic(x.thumb));
      b.appendChild(el("small", null, x.stage === "look" ? (x.photo.state === "failed" ? "! 그림" : st.seen[mark(x)] ? "봤어요" : "볼 차례") : "만드는 중"));
      tabs.appendChild(b);
    });
    if (jobs.length > 1) card.appendChild(tabs);
    viewOne(card, j);
    return next ? btn("좋아요 · 다음 상품", "full", function () { check(next.item_no); }, "pc-next")
      : can.length ? btn("가공내역에 넣기 · " + can.length + "개", "full", function () {
        post("keep", { item_nos: can.map(function (x) { return x.item_no; }) }).then(function (ok) { if (!ok) return; ui.toast("가공내역에 넣었어요"); if (!batch().length) toShip(); else ui.rows(); });
      }, "pc-keep") : null;
  }
  /** 이미 마켓으로 간(가는 중인) 상품 — 보기만 */
  function gone(j) { return st.data.groups.some(function (g) { return g.items.some(function (i) { return i.item_no === j.item_no && i.state !== "wait"; }); }); }
  /** 만든 것 하나 — 이름, 만든 것들, 다시·빼기. 맞춤가공의 ③과 가공내역에서 누른 창이 같이 쓴다 */
  function viewOne(card, j) {
    var say = el("div", "pc-sub"), seg = el("div", "pc-seg"), fix = !gone(j), naming = j.naming || {};
    say.appendChild(el("b", null, newName(j)));
    if (naming.state === "failed") say.appendChild(el("small", "why", clean(naming.note, 100) || "상품명을 짓지 못했어요"));
    if (j.gift || j.bare) say.appendChild(el("strong", null, moneyOf(j)));
    if (!naming.state) say.appendChild(el("small", null, "상품명 짓는 중"));
    else if (fix) say.appendChild(ask("상품명 다시", "ghost small", function () { act(j.item_no, "ask", { part: "naming" }); }, "pc-rename"));
    if (j.hold) card.appendChild(el("p", "pc-msg warn", j.hold));
    card.appendChild(say);
    var parts = PARTS.filter(function (p) { return p !== "naming"; }).filter(function (p) { return p === "photo" || (st.data.prefs[p] || j[p].state) && !(p === "intro" && j.bare); });
    if (parts.indexOf(st.part) < 0) st.part = "photo";
    seg.setAttribute("role", "group");
    seg.setAttribute("aria-label", "만든 것 하나씩 보기");
    parts.forEach(function (p) {
      var s = j[p].state, b = pressed(plain("", "pc-part-" + p, function () { st.part = p; render(true); }), st.part === p);
      b.appendChild(el("span", null, NAMES[p]));
      if (s === "failed" || s === "none") b.appendChild(el("i", null, "!"));
      seg.appendChild(b);
    });
    card.appendChild(seg);
    if (st.part === "photo") viewPhoto(card, j, fix); else viewPart(card, j, st.part, fix);
    if (!fix) return;
    if (!st.drop) return void (card.appendChild(plain("lnkbtn pc-drop", "pc-off", function () { st.drop = true; render(true); })).textContent = "이 상품 빼기");
    card.appendChild(el("p", "pc-msg warn", "빼면 없어지고, 쓴 세트권은 돌려받지 않아요"));
    card.appendChild(foot([btn("그대로 두기", "ghost", function () { st.drop = false; render(true); }, "pc-off-no"), btn("빼기", "", function () {
      st.drop = false;
      act(j.item_no, "off").then(function (ok) { if (!ok) return; ui.toast("뺐어요"); ui.rows(); if (st.view === "one") close(); });
    }, "pc-off-yes")]));
  }
  /** 가공내역에서 누른 상품 하나 */
  function viewOneSheet() {
    var j = job(st.no);
    if (!j) return go("home");
    viewOne(body, j);
    body.appendChild(foot([j.stage === "look" && j.photo.state === "ready" ? btn("이대로 좋아요", "full", function () {
      post("keep", { item_nos: [j.item_no] }).then(function (ok) { if (!ok) return; close(); ui.made("wait", "precise"); });
    }, "pc-keep") : null]));
  }
  function viewPhoto(card, j, fix) {
    var p = j.photo, no = j.item_no, ready = p.state && p.file, circle = p.style === "circle", tools = el("div", "pc-tools");
    if (j.bare) {
      card.appendChild(pic(j.thumb, "pc-shot", "메인 상품 대표이미지"));
      return void card.appendChild(el("p", "pc-say", "추가 상품이 없어 원본 대표이미지를 그대로 써요."));
    }
    if (!p.state) return void card.appendChild(wait(circle ? "추가 상품을 붙이고 있어요" : "두 상품을 함께 찍고 있어요"));
    if (p.state === "failed") card.appendChild(el("p", "pc-msg warn", (p.note || "그리지 못했어요") + " — 이 그림은 보내지 않아요. 아래에서 골라 주세요."));
    if (ready) {
      var box = el("div", "pc-shotbox");
      box.appendChild(shot(j));
      box.appendChild(duo(j, "mini"));
      card.appendChild(box);
      card.appendChild(el("p", "pc-say", WAYS[p.style] + " · 작은 사진이 실물이에요"));
      if (!circle) card.appendChild(checks(j));
    }
    if (!fix) return;
    if (circle || p.tries < st.data.draws) tools.appendChild(ask("그림 다시", "ghost", function () { act(no, "redraw"); }, "pc-redraw"));
    if (!circle) tools.appendChild(ask("추가 상품 붙이기", "ghost", function () { act(no, "circle"); }, "pc-circle"));
    card.appendChild(tools);
  }

  // ---------- 쇼츠 — 한 번에 받을 수 있는 크기가 작아 조각으로 받아 잇는다. 볼 때는 가벼운 것, 저장은 원본 ----------
  function pull(name, say) {
    var parts = [], n = 1, next = 1, got = 0;
    function one(i, left) {
      return api("api/precise/piece?name=" + encodeURIComponent(name) + "&i=" + i).then(function (r) {
        if (!(r && r.ok && r.data)) { if (left) return one(i, left - 1); throw new Error("piece"); }
        var raw = atob(r.data), b = new Uint8Array(raw.length);
        for (var k = 0; k < raw.length; k++) b[k] = raw.charCodeAt(k);
        parts[i] = b; n = r.n; got++;
        say(Math.round(got / n * 100));
      });
    }
    function lane() { return next < n ? one(next++, 2).then(lane) : Promise.resolve(); }
    return one(0, 2).then(function () { return Promise.all([lane(), lane(), lane()]); }).then(function () { return URL.createObjectURL(new Blob(parts, { type: "video/mp4" })); });
  }
  /** 화면을 다시 그려도 받아 둔 영상과 저장 단추를 그대로 쓴다 */
  function clip(d, no) {
    var box = el("div"), v = document.createElement("video"), note = el("p", "pc-say"), a = el("a", "btn full", "폰에 저장"), urls = [], saving = false;
    v.className = "pc-video"; v.controls = true; v.setAttribute("playsinline", "");
    if (d.cover) v.poster = fileUrl(d.cover);
    function keep(url) { urls.push(url); return url; }
    function show() {
      pull(d.small || d.file, function (p) { note.textContent = "영상 가져오는 중 " + p + "%"; }).then(function (url) { note.textContent = d.title || ""; v.src = keep(url); }).catch(function () {
        note.textContent = "영상을 가져오지 못했어요 ";
        note.appendChild(plain("lnkbtn", "pc-clip-again", show)).textContent = "다시 가져오기";
      });
    }
    v.addEventListener("error", function () { note.textContent = "이 폰에서는 앱 안 재생이 안 돼요. 저장하거나 채팅으로 받아서 봐 주세요."; });
    a.setAttribute("role", "button"); a.tabIndex = 0;
    a.setAttribute("download", "nyangamo-" + no + ".mp4");
    a.setAttribute("data-demo", "pc-save");
    a.addEventListener("click", function (e) {
      if (a.hasAttribute("href")) return;              // 다 받아 둔 뒤에는 그냥 내려받는 링크다
      e.preventDefault();
      if (saving) return;
      saving = true;
      pull(d.file, function (p) { a.textContent = "저장 준비 중 " + p + "%"; }).then(function (url) {
        a.href = keep(url);
        a.textContent = "폰에 저장";
        note.textContent = "저장을 시작했어요. 폰에 안 보이면 [폰에 저장]을 한 번 더 누르거나 채팅으로 받아 주세요.";
        a.click();
      }).catch(function () { a.textContent = "저장 못 했어요 · 다시"; }).then(function () { saving = false; });
    });
    [v, note, a, CHAT].forEach(function (x) { box.appendChild(x); });
    show();
    return { file: d.file, box: box, on: function () { return !v.paused && !v.ended; }, drop: function () { v.pause(); urls.forEach(function (u) { URL.revokeObjectURL(u); }); } };
  }

  // ---------- 만든 것들 — 대표 이미지 말고 하나씩 ----------
  function viewPart(card, j, key, fix) {
    var d = j[key];
    if (d.state === "ready") SHOW[key](d, card, j);
    else if (d.state) card.appendChild(el("p", "pc-msg warn", d.note || (key === "attrs" ? "상세에서 확실한 값을 찾지 못해 비워 뒀어요" : "만들지 못했어요")));
    else return void card.appendChild(wait(j.doing.indexOf(key) >= 0 ? "만드는 중이에요" : "차례를 기다리고 있어요"));
    if (fix) card.appendChild(ask(NAMES[key] + " 다시", "ghost full", function () { act(j.item_no, "ask", { part: key }); }, "pc-redo"));
  }
  /** 드라이브가 연결되지 않아 쇼츠를 정리하지 못했을 때만 — 닫으면 다시 안 뜬다 */
  function driveAsk(box) {
    if (!st.data.clip_ask) return;
    var row = el("div", "pc-drive");
    row.appendChild(el("span", null, "드라이브에 클립용 폴더(영상 + 커버 + 제목·태그 요약)를 자동으로 정리하려면 연결하세요"));
    row.appendChild($("pcDriveAsk").firstElementChild.cloneNode(true));
    var no = btn("닫기", "ghost", function () {
      st.data.clip_ask = false;
      row.remove();
      api("api/precise/clip", { method: "POST", body: { hide: true } });
    }, "pc-drive-no");
    row.appendChild(no);
    box.appendChild(row);
  }
  var KEPT = "앱에 저장했어요. 마켓에는 아직 함께 가지 않아요";
  var SHOW = {
    intro: function (d, box, j) {
      box.appendChild(own(d.file, "pc-tall", "소개 글"));
      box.appendChild(el("p", "pc-say", "상세 맨 위에 들어가요 · 메인 상품 " + j.count.n + "개 + 추가 상품 " + j.gift.count + "개"));
    },
    extra: function (d, box, j) {
      var s = el("div", "pc-strip");
      d.files.forEach(function (f, i) { s.appendChild(own(f, "", "추가 이미지 " + (i + 1))); });
      box.appendChild(s);
      box.appendChild(el("p", "pc-say", KEPT));
    },
    shorts: function (d, box, j) {
      if (!st.clip || st.clip.file !== d.file) { if (st.clip) st.clip.drop(); st.clip = clip(d, j.item_no); }
      if (d.font_missed) box.appendChild(el("p", "pc-msg warn", "고른 글꼴 «" + clean(d.font_missed, 20) + "»을 받지 못해 기본체로 만들었어요. [쇼츠 다시]를 누르면 다시 받아 봐요"));
      box.appendChild(st.clip.box);
      box.appendChild(el("p", "pc-say", d.folder ? "내 구글 드라이브 «냥아모-클립»에 저장했어요. 올리고 싶은 곳에 직접 올려 보세요" : "앱에 저장했어요. 마켓에는 올리지 않아요"));
      if (d.folder) {
        var go = el("a", "lnkbtn", "드라이브에서 열기");
        go.href = DRIVE + encodeURIComponent(d.folder);
        go.target = "_blank";
        go.rel = "noopener";
        box.appendChild(go);
      }
      driveAsk(box);
    },
    attrs: function (d, box, j) {
      [["smartstore", "스마트스토어"], ["coupang", "쿠팡"]].forEach(function (m) {
        var rows = d.rows.filter(function (r) { return r.market === m[0]; });
        if (!rows.length) return;
        var t = el("table", "pc-attr");
        rows.forEach(function (r) { var tr = el("tr"); tr.appendChild(el("td", null, r.name)); tr.appendChild(el("td", null, r.value)); tr.appendChild(el("td", null, r.from)); t.appendChild(tr); });
        box.appendChild(el("b", null, m[1]));
        box.appendChild(t);
      });
      box.appendChild(el("p", "pc-say", KEPT));
    }
  };

  /** 만들 것·쇼츠 모양은 톱니바퀴의 [더 보기]에서 정한다 */
  function openOpts() { ui.options(); }

  // ---------- 그리기 — 홈은 늘 뒤에 있고, 고르는 일은 아래에서 올라오는 창 하나에서. 창 위에 창을 쌓지 않고 창 안을 바꾼다 ----------
  var TITLES = { sups: "공급사 추가", shops: "공급사 고르기", one: "만든 것 확인", zoom: "크게 보기" }, VIEWS = { pair: viewPair, pick: viewPick, zoom: viewZoom, shops: viewShops, sups: viewSups, one: viewOneSheet };
  /** 창 안에서 한 칸 앞 — 없으면(홈에서 바로 열었으면) 닫기만 있다 */
  function prev() { return st.view === "zoom" ? "pick" : st.view === "sups" && st.shop ? "shops" : st.view === "shops" && st.shop.mode === "one" ? "pick" : st.view === "pick" && pairOf(st.pick.no) ? "pair" : ""; }
  function paintHome(stay) {
    home.innerHTML = "";
    body = home;
    used = 0;
    if (!st.data) return body.appendChild(st.error ? el("p", "pc-msg warn", st.error) : wait("불러오는 중"));
    viewHome();
    settle(home);
    if (!stay && render.step && render.step !== st.step + st.no) window.scrollTo(0, 0);       // 단계나 상품을 옮기면 맨 위부터
    render.step = st.step + st.no;
    st.drawn = st.data;
    st.used = used;
  }
  function render(stay) {
    var box = $("pcBody"), top = box.scrollTop, key = st.view + st.no, main = st.view === "home", typing = document.activeElement && document.activeElement.id === "pcFind";
    if (main || st.drawn !== st.data) paintHome(stay);        // 창이 떠 있는 동안 뒤 목록은 값이 바뀔 때만 다시 그린다
    if (!st.data) main = true;
    box.innerHTML = "";
    sheet.classList.toggle("open", !main);
    still();
    if (main) { free(); render.key = ""; return; }
    hold(close);
    body = box;
    used = st.used;
    ["pick", "shops", "zoom"].forEach(function (v) { sheet.classList.toggle(v, st.view === v); });
    $("pcTitle").textContent = st.view === "pick" ? (st.pick.kind === "gift" ? "추가 상품 고르기" : "메인 상품 고르기") : st.view === "pair" ? (pairOf(st.no) || {}).on ? "이 결합 바꾸기" : "예비 결합" : TITLES[st.view];
    $("pcBack").hidden = !prev();
    VIEWS[st.view]();
    if (st.view === "home") return;                    // 그릴 것이 없어져 홈으로 돌아갔다
    settle(box);
    if (typing && $("pcFind")) { $("pcFind").focus(); $("pcFind").setSelectionRange(99, 99); }        // 찾는 말을 치는 동안 자판이 내려가지 않게
    box.scrollTop = stay || key === render.key ? top : 0;
    render.key = key;
  }
  function go(view, no) { st.view = view; st.error = ""; if (no) st.no = no; render(); }
  function close() { var was = st.view; st.shop = null; go("home"); if (was === "one") ui.rows(); }
  function back() {
    var to = prev();
    if (st.view === "sups" && to) st.pool = null;                      // 새로 담은 공급사가 목록에 보이게
    if (st.view === "shops") st.shop = null;
    if (to === "pair") st.no = st.pick.no;
    go(to || "home");
    if (to === "shops" && !st.pool) loadPool();
  }
  /** 폰의 뒤로 단추 — 창이 떠 있으면 창만 닫는다. 창을 열 때 기록 한 칸을 쌓고, 단추로 닫으면 그 칸을 되돌린다 */
  function hold(run) {
    if (!st.layer) try { history.pushState({ pc: 1 }, ""); } catch (e) { return; }       // 기록을 못 쓰는 화면에서는 [닫기]만
    st.layer = run;
  }
  function free() { if (st.layer) { st.layer = null; st.skip = (st.skip || 0) + 1; history.back(); } }
  window.addEventListener("popstate", function () {
    if (st.skip) { st.skip--; return; }
    var run = st.layer;
    st.layer = null;
    if (run) run();
  });
  $("pcBack").addEventListener("click", back);
  $("pcClose").addEventListener("click", close);
  $("pcScrim").addEventListener("click", close);

  return { one: function (it) {
             load().then(function () {
               if (!job(it.item_no) || job(it.item_no).lean) return ui.compare(it);        // 보낸 지 오래돼 그림을 치운 상품은 이름과 결과만
               st.part = "photo"; st.drop = false;
               go("one", it.item_no);
               tick();
             });
           },
           /** 공급사 상품 목록에서 [정밀로 만들기] — 메인 칸이 채워진 채 바로 추가 상품 고르기로 */
           main: function (it) {
             (st.data ? Promise.resolve() : load()).then(function () {
               var j = job(it.item_no);
               if (!st.data) return;
               if (j) return j.auto || j.listed ? toShip() : toStep(stepNow());
               return takeMain(it, true);
             });
           },
           open: function () { st.step = 0; st.no = ""; st.pick = st.shop = st.known = null; go("home"); load(); tick(); } };
};
