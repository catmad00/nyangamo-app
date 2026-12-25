/**
 * 냥아모 매출 카드 그림(1080×1350) — 만들기 화면·저장하는 그림·확인 페이지·명예의 전당이 모두 이것 하나로 그린다.
 * 받는 값은 서버 saleCardShown 의 모양 + 상품 사진 Image|null · 가린 네모.
 * 🔴 카드에 있는 것은 상품 사진·닉네임·매출 셋뿐이다(월 매출의 돌파 배지는 그 매출이 넘은 단계). ⛔ 상품명·가게 이름·주문 수·날수·예상 마진·마켓·말풍선·초대 코드를 그리지 말 것 — 밖에 퍼지는 그림이고 동의 문구가 셋만 약속한다. ⛔ 확인코드·세트권 보상·계산 기준 설명도 — 카드엔 성과만, 확인은 확인 페이지에서 한다.
 */
(function () {
    'use strict';

    const W = 1080, H = 1350, PAD = 60, FOOT = 1199;
    const CREAM = '#fff6ef', COVER = '#e7e5e2';   // 저장되는 그림의 색 — 화면 테마가 바뀌어도 같은 카드여야 해서 CSS 변수를 쓰지 않는다
    const LOOK = { first: { ink: '#160f12', glow: ['#c4512fd9', '#7a2b55cc', '#b9862a88'], point: '#ffb27a', soft: '#f0dbd1' }, month: { ink: '#07170f', glow: ['#c99a2ecc', '#0f7a4fcc', '#2f8f5f88'], point: '#ffd76a', soft: '#d5e6d8' } };
    const EARS = 'M.06 .13 C.05 .02 .11 -.015 .17 .03 L.33 .155 Q.5 .125 .67 .155 L.83 .03 C.89 -.015 .95 .02 .94 .13 C.945 .3 1 .4 1 .6 C1 .88 .84 1 .5 1 C.16 1 0 .88 0 .6 C0 .4 .055 .3 .06 .13 Z';
    /**
     * 월 매출 돌파 배지 — 단계(만원)마다 그림 하나(투명 바탕, 여백 없이 자른 것)와 그 그림의 빈 자리. 그림을 바꾸면 이 표만 고친다.
     * x·y = 글자 묶음의 가운데(그림 너비·높이에 대한 비율) · num = 숫자 크기, sub = «돌파» 크기, gap = 둘 사이(높이에 대한 비율) · max = 숫자가 넘지 못할 너비(너비에 대한 비율) · big = 그림을 자리보다 얼마나 키우나
     */
    const BADGE = {
        100: { file: 'badge-100.png', x: 0.5, y: 0.56, num: 0.3, sub: 0.118, gap: 0.216, max: 0.62, big: 1, ink: '#0b2417' },
        300: { file: 'badge-300.png', x: 0.5, y: 0.56, num: 0.3, sub: 0.118, gap: 0.216, max: 0.56, big: 1, ink: '#0b2417' },
        500: { file: 'badge-500.png', x: 0.5, y: 0.56, num: 0.3, sub: 0.118, gap: 0.216, max: 0.5, big: 1, ink: '#0b2417' },
        800: { file: 'badge-800.png', x: 0.5, y: 0.56, num: 0.3, sub: 0.118, gap: 0.216, max: 0.48, big: 1, ink: '#0b2417' },
        1000: { file: 'badge-1000.png', x: 0.5, y: 0.56, num: 0.3, sub: 0.118, gap: 0.216, max: 0.48, big: 1, ink: '#0b2417' },
    };
    const badgeOf = (c) => BADGE[parseInt(String(c.step || '').replace(/,/g, ''), 10)] || null;   // «1,000만원 돌파» → 1000
    const family = () => getComputedStyle(document.body).fontFamily;
    const canvas = (w, h) => Object.assign(document.createElement('canvas'), { width: Math.round(w), height: Math.round(h) });

    /** 세로 자리 — 첫 매출은 아래에 금액, 남는 가운데를 고양이 사진이 쓴다 · 월 매출은 금액이 위에 있다 */
    function layout(c) {
        const wonY = FOOT - 206, top = c.kind === 'month' ? 470 : 440, bottom = c.kind === 'month' ? FOOT - 40 : wonY - 20;
        const h = Math.min(640, bottom - top + 14), w = h / 0.9;
        return { wonY, cat: { x: (W - w) / 2, y: (top + bottom - h) / 2, w, h }, mid: (top + bottom) / 2 };
    }
    /** 고양이 얼굴 안의 사진 네모 — 사진을 통째로 넣고 귀·턱만 남긴다 */
    const inCat = (w, h) => { const s = w * 0.8; return { x: (w - s) / 2 - w * 0.008, y: h * 0.108, s }; };
    /** 카드 안의 사진 자리(가리기가 쓴다) */
    function photoBox(c) { const { cat } = layout(c), p = inCat(cat.w, cat.h); return { x: cat.x + p.x, y: cat.y + p.y, s: p.s }; }

    let kept = null;   // 마지막으로 만든 고양이 — 글자를 칠 때마다 사진을 다시 만들지 않게
    /** 고양이 얼굴 모양에 채울 그림 — 남는 귀·턱 자리는 사진 가장자리 색을 밖으로 늘여 잇는다 */
    function catFill(photo, masks, w, h) {
        const key = JSON.stringify([masks, w, h]);
        if (kept && kept.photo === photo && kept.key === key) return kept.cv;
        const n = 800, im = canvas(n, n), a = im.getContext('2d'), side = Math.min(photo.naturalWidth, photo.naturalHeight), k = n / 1000;
        a.fillStyle = '#fff'; a.fillRect(0, 0, n, n);
        a.drawImage(photo, (photo.naturalWidth - side) / 2, (photo.naturalHeight - side) / 2, side, side, 0, 0, n, n);
        a.fillStyle = COVER;
        for (const m of masks) a.fillRect(m.x * k, m.y * k, m.w * k, m.h * k);

        const cv = canvas(w, h), g = cv.getContext('2d'), { x, y, s } = inCat(w, h), e = 6, r = w - x - s + 4, b = h - y - s + 20;
        const cuts = [[0, 0, e, e, 0, 0, x, y], [n - e, 0, e, e, x + s, 0, r, y], [0, n - e, e, e, 0, y + s, x, b], [n - e, n - e, e, e, x + s, y + s, r, b],
            [0, 0, n, e, x, 0, s, y], [0, n - e, n, e, x, y + s, s, b], [0, 0, e, n, 0, y, x, s], [n - e, 0, e, n, x + s, y, r, s], [0, 0, n, n, x, y, s, s]];
        for (const cut of cuts) g.drawImage(im, ...cut);
        // 흐리게 — 작게 줄였다 키운다(사파리는 캔버스 filter 가 없다)
        let small = cv;
        for (const d of [2, 4, 8, 16]) { const t = canvas(w / d, h / d); t.getContext('2d').drawImage(small, 0, 0, t.width, t.height); small = t; }
        for (const d of [8, 4, 2]) { const t = canvas(w / d, h / d); t.getContext('2d').drawImage(small, 0, 0, t.width, t.height); small = t; }
        g.imageSmoothingQuality = 'high'; g.drawImage(small, 0, 0, w, h);
        const p = canvas(s, s), q = p.getContext('2d');   // 사진 가장자리를 살짝 녹여 이음새를 없앤다
        q.drawImage(im, 0, 0, s, s); q.globalCompositeOperation = 'destination-in';
        for (const [tx, ty] of [[s, 0], [0, s]]) { const f = q.createLinearGradient(0, 0, tx, ty); f.addColorStop(0, '#0000'); f.addColorStop(0.03, '#000'); f.addColorStop(0.97, '#000'); f.addColorStop(1, '#0000'); q.fillStyle = f; q.fillRect(0, 0, s, s); }
        g.drawImage(p, x, y);
        kept = { photo, key, cv };
        return cv;
    }

    /** 카드에 쓸 글자의 글꼴을 먼저 받는다 — 웹 글꼴은 글자마다 나뉘어 와서 실제 글을 넘겨야 한다 */
    const ready = (c) => Promise.all([600, 700, 800, 900].map(w => document.fonts.load(`${w} 40px ${family()}`, '첫매출드디어님월판매금액기록없음만원돌파catmad.kr/nyangamo0123456789,. ' + c.nick))).catch(() => {});

    function draw(cv, c, { photo = null, masks = [], logo = null, name = null, badge = null } = {}) {
        const g = cv.getContext('2d'), look = LOOK[c.kind], L = layout(c);
        g.setTransform(cv.width / W, 0, 0, cv.height / H, 0, 0);
        const font = (size, weight, tight) => { g.font = `${weight} ${size}px ${family()}`; if ('letterSpacing' in g) g.letterSpacing = (size * tight) + 'px'; };
        const wide = (t, size, weight, tight) => { font(size, weight, tight); return g.measureText(t).width; };
        /** mid = 글줄의 세로 가운데 · max 를 넘으면 줄인다. @return 너비 */
        const text = (t, x, mid, size, weight, color, { right = false, max = 0, tight = -0.03 } = {}) => {
            while (max && size > 24 && wide(t, size, weight, tight) > max) size -= 2;
            const w = wide(t, size, weight, tight);
            g.fillStyle = color; g.textAlign = 'left'; g.textBaseline = 'alphabetic'; g.fillText(t, right ? x - w : x, mid + size * 0.356);
            return w;
        };
        const round = (x, y, w, h, r, color) => { g.fillStyle = color; g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); };
        const glow = (x, y, rx, ry, color) => {
            g.save(); g.translate(x, y); g.scale(rx, ry);
            const f = g.createRadialGradient(0, 0, 0, 0, 0, 0.72); f.addColorStop(0, color); f.addColorStop(1, color.slice(0, 7) + '00');
            g.fillStyle = f; g.fillRect(-1, -1, 2, 2); g.restore();
        };
        g.fillStyle = look.ink; g.fillRect(0, 0, W, H);
        glow(W * 0.92, H * 0.92, 620, 460, look.glow[2]); glow(W * -0.06, H * 0.62, 700, 700, look.glow[1]); glow(W * 0.96, H * 0.04, 760, 620, look.glow[0]);

        // 로고 · 누구
        if (name) g.drawImage(name, PAD - 18, 29, 124 * name.naturalWidth / name.naturalHeight, 124);
        else text('냥아모', PAD, 94, 60, 800, CREAM);
        let size = 58;
        const who = () => wide(c.nick, size, 900, -0.04) + wide('님', size * 0.66, 700, -0.04) + size * 0.12;
        while (who() > 670 && size > 24) size -= 2;
        glow(W - PAD - who() * 0.35, 100, who() * 1.1, 135, look.ink + 'd8');   // 이름 뒤만 번짐을 누른다 — 월 매출의 금색 위에서 글자가 흐려졌다(명암비 4.5 이상)
        const nim = text('님', W - PAD, 94 + size * 0.1, size * 0.66, 700, look.soft, { right: true, tight: -0.04 });
        text(c.nick, W - PAD - nim - size * 0.12, 94, size, 900, CREAM, { right: true, tight: -0.04 });

        // 무엇을
        if (c.kind === 'month') {
            text(`${Number(c.month.slice(5))}월 매출`, PAD, 204, 104, 900, CREAM, { tight: -0.025 });
            if (c.step && !badge) { const w = wide(c.step, 50, 900, -0.025) + 64; round(W - PAD - w, 160, w, 88, 44, look.point); text(c.step, W - PAD - w + 32, 204, 50, 900, '#0b2417', { tight: -0.025 }); }
            text(c.amount, PAD - 6, 348, 196, 900, look.point, { max: W - PAD * 2, tight: -0.045 });
        } else {
            const mid = 288, x = PAD + text('드디어', PAD - 6, mid, 236, 900, look.point, { tight: -0.05 }) + 30;
            text('첫', x, mid - 72, 138, 900, CREAM, { tight: -0.025 }); text('매출', x, mid + 72, 138, 900, CREAM, { tight: -0.025 });
        }

        // 첫 매출 = 상품 사진 · 월 매출 = 돌파 배지, 100만원 아래면 «N월»(고양이 얼굴 모양)
        const k = L.cat, B = badgeOf(c), path = new Path2D();
        path.addPath(new Path2D(EARS), new DOMMatrix([k.w, 0, 0, k.h, k.x, k.y]));
        if (badge && B) {
            const s = Math.min((W - PAD * 2) / badge.naturalWidth, 600 / badge.naturalHeight) * B.big, w = badge.naturalWidth * s, bh = badge.naturalHeight * s;
            const x = W / 2 - w / 2, y = L.mid - bh / 2, num = c.step.split('원')[0], cx = x + w * B.x, cy = y + bh * B.y;
            let n = bh * B.num; while (n > 24 && wide(num, n, 900, -0.055) > w * B.max) n -= 2;
            const sub = bh * B.sub, gap = bh * B.gap, top = cy - gap / 2;
            g.drawImage(badge, x, y, w, bh);
            text(num, cx - wide(num, n, 900, -0.055) / 2, top, n, 900, B.ink, { tight: -0.055 });
            text('돌파', cx - wide('돌파', sub, 800, -0.02) / 2, top + gap, sub, 800, B.ink, { tight: -0.02 });
        } else if (c.kind === 'month') {
            const t = Number(c.month.slice(5)) + '월', n = k.w * 0.34;
            g.fillStyle = '#a9cdb6'; g.fill(path); text(t, k.x + k.w / 2 - wide(t, n, 900, -0.05) / 2, k.y + k.h * 0.58, n, 900, '#0b2417', { tight: -0.05 });
        } else {
            g.save(); g.clip(path);
            if (photo) g.drawImage(catFill(photo, masks, k.w * 2, k.h * 2), k.x, k.y, k.w, k.h);
            else { g.fillStyle = look.point; g.fillRect(k.x, k.y, k.w, k.h); if (logo) g.drawImage(logo, k.x + k.w * 0.27, k.y + k.h * 0.26, k.w * 0.46, k.w * 0.46); }
            g.restore();
        }

        // 금액 — 모르는 값은 지어내지 않는다
        if (c.kind === 'first') {
            text('첫 판매 금액', PAD, L.wonY + 23, 38, 700, look.soft, { tight: -0.02 });
            text(c.amount || '기록 없음', PAD - 4, L.wonY + 116, 136, 900, c.amount ? CREAM : look.soft, { max: W - PAD * 2, tight: -0.045 });
        }

        g.fillStyle = '#ffffff2e'; g.fillRect(PAD, FOOT, W - PAD * 2, 2);
        text('catmad.kr/nyangamo', PAD, FOOT + 66, 40, 700, look.soft, { tight: 0 });
        if ('letterSpacing' in g) g.letterSpacing = '0px';
    }

    const load = (src) => new Promise((ok, no) => { const i = new Image(); i.onload = () => ok(i); i.onerror = no; i.src = src; });

    /** 고양이·글자 로고와 이 카드의 배지 — base = 사이트 주소. 못 받아도 카드는 그린다(배지를 못 받으면 «N만원 돌파»를 글자로) */
    const art = async (base, c) => { const [logo, name, badge] = await Promise.all(['logo.png', 'logo-wide-dark.png', badgeOf(c)?.file].map(f => f ? load(base + 'assets/nyangamo/' + f).catch(() => null) : null)); return { logo, name, badge }; };

    // 공개 화면(확인 페이지·전당) — data-sale-card 가 붙은 캔버스를 보일 때 그린다
    const show = async (cv) => {
        const c = JSON.parse(cv.dataset.saleCard);
        const [photo, pics] = await Promise.all([cv.dataset.photo ? load(cv.dataset.photo).catch(() => null) : null, art(cv.dataset.base, c), ready(c)]);
        const w = Math.min(W, Math.round(cv.clientWidth * Math.min(devicePixelRatio || 1, 2))) || W;   // 전당은 여러 장이라 보이는 크기로만
        cv.width = w; cv.height = Math.round(w * H / W);
        draw(cv, c, { photo, ...pics });
        cv.dataset.drawn = '1';
    };
    window.SaleCard = { W, H, photoBox, ready, draw, load, art, show };

    const all = document.querySelectorAll('canvas[data-sale-card]');
    if (all.length) { const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { io.unobserve(e.target); show(e.target); } }), { rootMargin: '300px' }); all.forEach(cv => io.observe(cv)); }
})();
