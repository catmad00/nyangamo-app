# nyangamo_curation.py — 냥아모 백엔드 조각(가공 완료 내역(전/후 비교)·마켓 전송). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

# --------------------------------------------------------------------------
# 가공 완료 내역 — 전/후 비교 (로컬 기록 · catmad.kr 를 거치지 않는다)
#
#   GET  /api/curation/list?biz_id=…&offset=0&limit=10   이 사람의 완료 내역
#   POST /api/curation/log                               가공 1건 적재(같은 상품은 덮어쓴다)
#   GET  /api/curation/img/<name>                        백엔드가 받아 둔 이미지
#
# 이미지: 화면은 네트워크가 막혀 있어 바깥 URL 을 그릴 수 없다. 그래서 값은
#   - 미니앱에 함께 올린 파일  assets/curation/<파일>.jpg
#   - 백엔드가 받아 둔 파일    api/curation/img/<파일>.jpg
# 두 가지 상대 경로만 받는다. 도매매 CDN 주소가 오면 백엔드가 직접 받아
# 데이터 폴더에 줄여 저장하고 두 번째 형태로 돌려준다(핫링크 차단 회피).
# --------------------------------------------------------------------------
CURATION_PAGE_MAX = 50
CURATION_KEYWORDS = 10
CURATION_KEYWORD_LEN = 24
CURATION_IMG_MAX = 190 * 1024        # 백엔드 응답 한도(192KB) 안쪽
CURATION_IMG_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}$")
CURATION_REL_RE = re.compile(r"^(assets/[A-Za-z0-9._/-]+|api/curation/img/[A-Za-z0-9._-]+)$")
CURATION_BIZ_RE = re.compile(r"^biz_[A-Za-z0-9]{4,32}$")
CURATION_IMG_HOSTS = ("domeggook.com", "domemedb.com")
# 자동 롤링 정리 — 하루 100건씩 쌓여도 서버·목록이 무한정 커지지 않게.
CURATION_KEEP_DAYS = 7               # 이보다 오래된 기록은 지운다
CURATION_KEEP_MAX = 200              # 사람별 최신 이 건수만 남긴다
CURATION_IMG_MIN_AGE = 3600          # 방금 저장한 이미지(줄이 붙기 전)는 건드리지 않는다
CURATION_DELETE_MAX = 100            # 한 번에 지울 수 있는 건수
SEND_QUIET_SEC = 3600                # 전송 중인데 이만큼 소식이 없으면 멈춘 것으로 보고 잠금·배지를 푼다(묶음 하나를 보내는 동안 ack 가 없다)
SEND_RECENT_SEC = 86400              # 끝난 전송을 카드에 되살리는 기간
SEND_UNSURE = "앞서 보냈는데 결과를 못 받음"      # 결과 없이 다시 줄 세운 상품 — 피클이 스피드고 전송 목록부터 본다(item 의 recheck)
SEND_NOTES_MAX = 20000               # 카드 응답에 싣는 마켓별 사유 합(글자) — 넘으면 한 줄 사유만(응답 192KB 상한)
# 마켓 전송 필수값 — 스피드고 수정 폼의 itemName · categoryVal(스마트스토어 카테고리 코드). 브랜드는 비어도 마켓이 받는다
SEND_REQUIRED = ("after_title", "ss_cate_code")
SS_CATE_RE = re.compile(r"^\d{6,10}$")
# 마켓별 전송 기록 — 하나라도 성공이면 목록 «대기»에서 빠지고(sent·partial), 부분완료는 빠진 마켓만 [재전송]
CURATION_MARKETS = ("smartstore", "coupang", "elevenst", "gmkt", "iac", "lotteon")
CURATION_ARCHIVE_DAYS = 7            # sent·partial 이고 마지막 전송이 이보다 오래면 archived=1(목록에서 감춤, 지우지 않음)
CURATION_STATES = ("wait", "check", "partial", "done")      # 보내기 전 · 확인 필요 · 부분완료 · 완료 — 한 상품은 한 칸에만


def _market_dict(raw):
    """{마켓: bool} — 아는 마켓만, 값은 bool 또는 {ok}."""
    out = {}
    if isinstance(raw, dict):
        for key in CURATION_MARKETS:
            if key in raw:
                val = raw[key]
                out[key] = bool(val.get("ok")) if isinstance(val, dict) else bool(val)
    return out


def _market_notes(raw):
    """{마켓: 사유} — 아는 마켓의 빈칸 아닌 사유만."""
    raw = raw if isinstance(raw, dict) else {}
    notes = {m: _no_private(raw.get(m))[:60].strip() for m in CURATION_MARKETS}
    return {m: note for m, note in notes.items() if note}


# 마켓 거절 글 → (코드, 화면에 보일 말, 거르는 모양). 위에서부터 먼저 맞는 것. 코드는 계약 §28.4
SEND_CODES = (
    ("account", "판매자 계정 제한", r"(?:계정|판매자|셀러|스토어)[^.]{0,20}(?:제한|정지|위반)|이용\s*(?:정지|제한)"),
    ("limit", "등록 한도가 참", r"limit_full|등록\s*한도|최대[^.]{0,12}개까지|최대\s*판매\s*수량"),
    ("policy", "판매 제한 상품", r"판매\s*(?:금지|제한|불가)|KC\s*인증|안전\s*인증|지식\s*재산|상표권|저작권"),
    ("login", "마켓 연결·로그인", r"로그인|연동|토큰|세션|hmac|api\s*key|인증\s*(?:실패|오류|만료|키)|IP\s*(?:등록|차단|주소)"),
    ("category", "카테고리", r"카테고리"),
    ("option", "옵션·속성", r"옵션|속성"),
    ("brand", "브랜드·제조사", r"브랜드|제조사"),
    ("shipping", "배송·반품지", r"배송|반품|출고지|택배"),
    ("image", "이미지", r"이미지|사진"),
    ("name", "상품명·금칙어", r"상품명|금칙어|금지어|제한된\s*단어|태그|검색어"),
    ("price", "가격", r"가격|판매가|할인|마진"),
    ("timeout", "결과를 못 받음", r"시간\s*초과|결과를?\s*(?:받지|못)|응답\s*(?:없|이\s*없)|time\s*-?out"),
)
SEND_STUCK = ("account", "limit", "policy", "login", "name", "category")      # 마켓·이름에서 먼저 풀어야 하는 까닭 — 그대로 다시 보내면 또 막힌다
SEND_PRIVATE_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+|https?://\S+|0\d{1,2}[-\s]?\d{3,4}[-\s]?\d{4}|[A-Za-z0-9_-]{20,}|\d{9,}")


def _no_private(note):
    """자르기 전에 가린다 — 잘린 뒤에는 키 토막을 알아볼 수 없다."""
    return SEND_PRIVATE_RE.sub("…", " ".join(_text(note, 600).split()))


def send_code(note):
    """마켓 거절 글 하나 → 까닭 코드. ⛔ 서버에는 코드와 SEND_CODES 의 말만 보낸다 — 마켓 글에는 사람 이름이 섞일 수 있다."""
    if send_words(note):                    # «제한된 단어(브랜드)» — 괄호 안의 말을 까닭으로 읽지 않는다
        return "name"
    return next((c for c, _, pat in SEND_CODES if re.search(pat, _no_private(note), re.I)), "other")


def _missed_notes(row):
    """안 올라간 마켓과 거절 글 {마켓: 글} — 마켓별 결과가 없는 전부 실패는 {"": 글}. row = 기본 줄 또는 정밀 dict."""
    fine = isinstance(row, dict)
    done, notes = (row["sent_markets"], row["market_notes"]) if fine else (_market_dict(_json(row["sent_markets"])), _market_notes(_json(row["market_notes"])))
    rest = "" if notes else row["note"] if fine else row["send_note"]              # 마켓별 글이 하나도 없으면 상품에 적힌 글이 까닭이다
    left = {m: notes.get(m) or rest for m, ok in done.items() if not ok}
    return left or ({"": row["note"] if fine else row["send_note"]} if row["send_state"] == "failed" else {})


def send_fit(row):
    """다시 보내면 올라갈 만한 마켓 [마켓 | ""(모두)] — 먼저 풀어야 하는 까닭으로 막힌 마켓은 뺀다."""
    return [m for m, note in _missed_notes(row).items() if send_code(note) not in SEND_STUCK]


def send_missed(rows):
    """안 올라간 것 한눈에(기본 줄 + 정밀 dict) — {count, ids·fine(바로 보낼 만한 기본·정밀 상품번호), stuck:{ids, fine}(먼저 풀어야 하는 것), lack(필수값이 빈 것), whys:[{code, label, n, markets, word?, old?, swap?}]}. 까닭마다 한 줄, 많은 것부터.
    n = 상품 수 · word = 마켓이 알려 준 제한 단어 · old = 이름에서 그 말이 든 낱말(없으면 이름 밖의 말이다) · swap = 바꿀 말로 권하는 것."""
    labels, by = {c: label for c, label, _ in SEND_CODES}, {}
    for r in rows:
        name = r["after_title"] or ""
        for m, note in _missed_notes(r).items():
            words = send_words(note)
            words = [w for w in words if w.lower() in name.lower()] or words[:1]
            for w in words or [""]:
                code = "fixed" if note == WORD_FIXED else send_code(note)
                hit = by.setdefault((code, w), {"nos": set(), "markets": set(), "old": ""})
                hit["nos"].add(r["item_no"])
                hit["markets"].add(m)
                hit["old"] = hit["old"] or w and _word_old(name, w)
    order = [""] + list(CURATION_MARKETS)
    out = [{"code": c, "label": WORD_FIXED if c == "fixed" else labels.get(c, ""), "n": len(h["nos"]), "markets": sorted(h["markets"], key=order.index), **({"word": w, "old": h["old"], "swap": word_swap(h["old"], w)} if w else {})}
           for (c, w), h in by.items()]
    lack = [int(r["id"]) for r in rows if not isinstance(r, dict) and send_missing(r)]
    go, stuck = {"ids": [], "fine": []}, {"ids": [], "fine": []}
    for r in rows:
        to = go if send_fit(r) else stuck
        if isinstance(r, dict):
            if not r["held"] and not r["redo"]:
                to["fine"].append(r["item_no"])
        elif int(r["id"]) not in lack:
            to["ids"].append(int(r["id"]))
    return {"count": len(rows), **go, "stuck": stuck, "lack": lack, "whys": sorted(out, key=lambda x: (not x.get("word"), -x["n"]))}


def _market_list(raw):
    items = raw if isinstance(raw, list) else []
    return [m for m in CURATION_MARKETS if m in {_text(v, 16).strip().lower() for v in items}]


def send_missing(row):
    return [key for key in SEND_REQUIRED if not _text(row[key], 200).strip()]


def _send_fields(data):
    """보낸 전송 필수값만 검사해 돌려준다 — (값들, 오류 문구)."""
    out = {}
    if "brand" in data:
        out["brand"] = _text(data.get("brand"), 40).strip()
    if "ss_cate_code" in data:
        code = _text(data.get("ss_cate_code"), 16).strip()
        if code and not SS_CATE_RE.match(code):
            return None, "스마트스토어 카테고리 코드는 숫자 6~10자리입니다."
        out["ss_cate_code"] = code
    return out, None
CURATION_SENT_WORDS = {"sent", "transmitted", "transferred", "moved", "market_sent",
                       "sent_to_market"}


def is_sent_status(value):
    """마켓에 «전송 완료» 된 상태인가 — 전송전 가공내역에서 감추고 삭제 대상에서 빼는 기준.

    "마이박스 저장 완료 · 전송 대기" 는 아직 전송 전이다(공백을 지우고 «전송완료» 만 본다).
    """
    raw = _text(value, 80).strip().lower()
    if not raw:
        return False
    squashed = raw.replace(" ", "").replace("_", "")
    if "전송완료" in squashed or "전송됨" in squashed:
        return True
    return squashed in CURATION_SENT_WORDS


def curation_dir():
    path = os.path.join(data_base(), "curation")
    os.makedirs(path, exist_ok=True)
    return path


def _kst_text(epoch):
    try:
        return datetime.fromtimestamp(int(epoch), KST).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OSError):
        return ""


def _euc_bytes(text):
    """상품명 바이트 — 스피드고가 보는 EUC-KR 기준(못 담는 글자는 UTF-8 로 대신)."""
    try:
        return len(text.encode("euc-kr"))
    except UnicodeEncodeError:
        return len(text.encode("utf-8"))


def _curation_keywords(value):
    if isinstance(value, str):
        raw = re.split(r"[,/|\n]+", value)
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raw = []
    out = []
    for item in raw:
        word = _label(item, CURATION_KEYWORD_LEN).strip()
        if not word or word in out:
            continue
        out.append(word)
        if len(out) >= CURATION_KEYWORDS:
            break
    return out


def _rel_image(value):
    """미니앱 안에서 그릴 수 있는 상대 경로만 통과시킨다."""
    s = re.sub(r"\?v=\d+$", "", _text(value, 300).strip().replace("\\", "/"))     # 목록이 붙인 판 표시는 떼고 저장
    if not s or ".." in s or s.startswith("/"):
        return ""
    return s if CURATION_REL_RE.match(s) else ""


def _save_image(raw, dest):
    """받은 이미지를 1000px 이하 JPEG 로 줄여 저장한다(PIL 이 없으면 그대로)."""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((1000, 1000), Image.LANCZOS)
        buf = io.BytesIO()
        for quality in (82, 74, 66, 58):
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
            if buf.tell() <= 150 * 1024:
                break
        data = buf.getvalue()
    except Exception:
        data = raw
    if not data or len(data) > CURATION_IMG_MAX:
        return False
    tmp = dest + ".tmp"
    with open(tmp, "wb") as fp:
        fp.write(data)
    os.replace(tmp, dest)
    return True


def _remote_image(url, item_no, slot):
    url = _text(url, 400).strip()
    if not url.lower().startswith("https://"):
        return ""
    parts = url.split("/")
    host = parts[2].split(":")[0].lower() if len(parts) > 2 else ""
    if not any(host == h or host.endswith("." + h) for h in CURATION_IMG_HOSTS):
        return ""
    name = "%s-%s.jpg" % (_item_no(item_no) or "item", slot)
    if not CURATION_IMG_RE.match(name):
        return ""
    try:
        res = requests.get(url, timeout=(2.5, 4.0), stream=True,
                           headers={"User-Agent": "nyangamo/1.0"})
        if not res.ok:
            return ""
        mime = (res.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        opaque = mime in THUMB_OPAQUE_MIME           # 확장자 없는 원본 주소(_img_760?hash=…)가 이렇게 온다 — 내용으로 가린다
        if mime and not mime.startswith("image/") and not opaque:
            return ""
        raw = res.content[: CURATION_IMG_MAX * 8]
        if not raw or opaque and not _thumb_image_mime(raw):
            return ""
        if not _save_image(raw, os.path.join(curation_dir(), name)):
            return ""
    except Exception:
        return ""
    return "api/curation/img/" + name


def _data_image(value, item_no, slot):
    """`data:image/...;base64,…` 로 온 그림을 받아 데이터 폴더에 JPEG 로 줄여 저장한다.

    DB·목록 응답에는 긴 data 주소를 남기지 않고 다른 이미지와 같은 상대 경로
    (`api/curation/img/<상품번호>-<자리>.jpg`)만 돌려준다 — 응답 한도(192KB) 안쪽.
    """
    if not isinstance(value, str):
        return ""
    s = value.strip()
    head = re.match(r"^data:image/[A-Za-z0-9.+-]+;base64,", s, re.I)
    if not head:
        return ""
    payload = s[head.end():]
    if not payload or len(payload) > CURATION_IMG_MAX * 8:
        return ""
    try:
        raw = base64.b64decode(payload, validate=False)
    except Exception:
        return ""
    if not raw or len(raw) > CURATION_IMG_MAX * 8:
        return ""
    name = "%s-%s.jpg" % (_item_no(item_no) or "item", slot)
    if not CURATION_IMG_RE.match(name):
        return ""
    if not _save_image(raw, os.path.join(curation_dir(), name)):
        return ""
    return "api/curation/img/" + name


def _curation_image(value, item_no, slot):
    rel = _rel_image(value)
    if rel:
        return rel
    if isinstance(value, str) and value.strip().lower().startswith("data:image/"):
        return _data_image(value, item_no, slot)
    s = _text(value, 400).strip()
    if s.lower().startswith("http"):
        return _remote_image(s, item_no, slot)
    return ""


def _curation_img_refs(conn):
    """남아 있는 줄이 가리키는 데이터 폴더 이미지 이름들(전체 사람 기준)."""
    refs = set()
    prefix = "api/curation/img/"
    rows = conn.execute(
        "SELECT before_image AS a, after_image AS b, banner_image AS c, crop_image AS d"
        " FROM curation_logs").fetchall()
    for row in rows:
        for value in (row["a"], row["b"], row["c"], row["d"]):
            if isinstance(value, str) and value.startswith(prefix):
                refs.add(value[len(prefix):])
    return refs


def _prune_curation_images(conn, ts=None):
    """어느 줄도 가리키지 않는 `curation/*.jpg` 를 지운다.

    이미지는 이름이 `<상품번호>-<자리>.jpg` 라 사람끼리 겹칠 수 있으므로,
    참조는 이 사람이 아니라 **전체 줄** 을 보고 센다. 방금 저장한 파일(줄이 붙기 전)과
    규칙에 맞지 않는 이름(.tmp 등)은 건드리지 않는다.
    """
    ts = now() if ts is None else int(ts)
    folder = curation_dir()
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    if not names:
        return 0
    refs = _curation_img_refs(conn)
    removed = 0
    for name in names:
        if name in refs or name.endswith(".tmp") or not CURATION_IMG_RE.match(name):
            continue
        path = os.path.join(folder, name)
        try:
            if not os.path.isfile(path):
                continue
            if ts - int(os.path.getmtime(path)) < CURATION_IMG_MIN_AGE:
                continue                       # 방금 쓴 파일 — 줄이 곧 붙는다
            os.remove(path)
            removed += 1
        except OSError:
            continue
    return removed


def prune_curation_logs(conn, x_user=None, keep_days=CURATION_KEEP_DAYS,
                        keep_max=CURATION_KEEP_MAX, now_ts=None):
    """보낸 기록을 (a) 7일 초과 / (b) 사람별 최신 200건 초과분에서 지운다. 안 보낸 기록은 보낼 때까지 둔다.

    `POST /api/curation/log` 가 한 건을 저장한 뒤 부른다. 돌려주는 값:
    `{"rows": 지운 줄 수, "files": 지운 이미지 수}`.
    """
    ts = now() if now_ts is None else int(now_ts)
    cutoff = ts - max(1, int(keep_days)) * 86400
    if x_user:
        users = [x_user]
    else:
        users = [r[0] for r in conn.execute("SELECT DISTINCT x_user FROM curation_logs").fetchall()]
    removed = 0
    for who in users:
        cur = conn.execute("DELETE FROM curation_logs WHERE x_user=? AND sent=1 AND created_at < ?",
                           (who, cutoff))
        removed += cur.rowcount or 0
        cur = conn.execute(
            "DELETE FROM curation_logs WHERE x_user=? AND sent=1 AND id NOT IN ("
            "SELECT id FROM curation_logs WHERE x_user=? ORDER BY created_at DESC, id DESC LIMIT ?)",
            (who, who, max(1, int(keep_max))))
        removed += cur.rowcount or 0
    conn.commit()
    return {"rows": removed, "files": _prune_curation_images(conn, ts)}


def _img_ver(rel):
    """받아 둔 그림 주소에 파일 수정 시각을 붙인다 — 같은 이름으로 덮어써도 앱이 옛 그림(캐시 하루)을 쓰지 않게."""
    path = _local_image_file(rel)
    return "%s?v=%d" % (rel, int(os.path.getmtime(path))) if path else rel


def curation_view(row):
    keywords = _json(row["keywords"])
    if not isinstance(keywords, list):
        keywords = []
    gift_enabled = bool(row["gift_enabled"])
    seller_name = _text(row["seller_name"], 80)
    seller_id = _text(row["supplier_id"], 64)
    return {
        "id": row["id"],
        "biz_id": row["biz_id"],
        "item_no": row["item_no"],
        "dome_no": _text(row["dome_no"], 40),
        "supplier_id": row["supplier_id"],
        "supplier_nick": row["supplier_nick"],
        "seller_name": seller_name,
        # 화면에 그대로 쓰는 한 줄 — «공급사: 이름(아이디)»
        "seller_text": (seller_name + ("(%s)" % seller_id if seller_id and seller_name != seller_id else ""))
                       if (seller_name or seller_id) else "",
        "before_title": row["before_title"],
        "after_title": row["after_title"],
        "after_bytes": int(row["after_bytes"] or 0),
        "category": row["category"],
        "supply_price": row["supply_price"],
        "sale_price": row["sale_price"],
        "before_image": _img_ver(row["before_image"]),
        "after_image": _img_ver(row["after_image"]),
        "crop_image": _img_ver(row["crop_image"]) if "crop_image" in row.keys() else "",
        "banner_image": _img_ver(row["banner_image"]),
        "banner_color": row["banner_color"] if "banner_color" in row.keys() else "",
        "keywords": [k for k in keywords if isinstance(k, str)][:CURATION_KEYWORDS],
        "gift_enabled": gift_enabled,
        "gift_summary": _text(row["gift_summary"], 80) or ("없음" if not gift_enabled else "사은품"),
        "market_status": row["market_status"],
        "sent": bool(row["sent"]),
        "brand": row["brand"],
        "ss_cate_code": row["ss_cate_code"],
        "send_state": row["send_state"],
        "send_note": row["send_note"],
        "sent_markets": _market_dict(_json(row["sent_markets"])),
        "market_notes": _market_notes(_json(row["market_notes"])),
        "send_markets": _market_list(_json(row["send_markets"])),
        "sent_at": int(row["sent_at"] or 0),
        "recheck": row["send_state"] == "queued" and row["send_note"] == SEND_UNSURE,
        "missing": send_missing(row),
        "gift_item_no": row["gift_item_no"],
        "gift_price": row["gift_price"],
        "gift_thumb": row["gift_thumb"],
        "gift_why": row["gift_why"],
        "gift_opt_code": row["gift_opt_code"],
        "gift_opt_name": row["gift_opt_name"],
        "gift_opt_count": int(row["gift_opt_count"] or 0),
        "gift_check": not row["sent"] and not row["send_state"] and gift_needs_check(row),   # 자동 전송(추가 상품 바로 전송 끔)이면 «상품결합 확인»
        "banner_wait": bool(row["banner_wait"]),
        "note": row["note"],
        "created_at": int(row["created_at"] or 0),
        "created_text": _kst_text(row["created_at"]),
        "updated_at": int(row["updated_at"] or 0),
    }


def our_upload(value):
    """스피드고로 올린(가공한) 그림 주소인가 — 공급사 원본은 /upload/item/ 아래라 «전» 사진으로 쓸 수 있다."""
    return "/upload/speedgo" in _text(value, 900).lower().replace("%2f", "/")


def _before_guess(conn, x_user, item_no, signals=True):
    """원본 상품명·썸네일을 이 사람 기록에서 찾는다 — 작업 화면 신호 → 검색·공급사 목록 캐시. 못 찾은 칸은 ""."""
    title = image = ""
    for r in conn.execute("SELECT before_title, title, thumb FROM live_signals WHERE x_user=? AND item_no=?"
                          " ORDER BY id DESC LIMIT 30", (x_user, item_no)) if signals else ():
        title = title or r["before_title"] or r["title"]
        image = image or ("" if our_upload(r["thumb"]) else r["thumb"])
    if title and image:
        return title, image
    for r in conn.execute("SELECT payload FROM sourcing_cache WHERE x_user=? AND payload LIKE ? LIMIT 5",
                          (x_user, '%%"item_no": "%s"%%' % item_no)):
        found = _before_pick((_json(r["payload"]) or {}).get("items"), item_no)
        title, image = title or found[0], image or found[1]
    return title, image


def _before_pick(items, item_no):
    """도매매 목록(검색·공급사 상품)에서 이 상품의 (이름, 썸네일 화면 주소)."""
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and str(it.get("item_no") or "") == item_no:
            return _text(it.get("title"), 200).strip(), _live_image(it.get("thumb"))
    return "", ""


def _before_supplier(conn, x_user, item_no, supplier_id="", title=""):
    """이 상품번호의 (원본명, 썸네일) — 대기열에 담은 그 공급사의 상품 목록, 없으면 원본명 검색에서 번호가 같은 것.

    ⛔ 검색어에 상품번호를 넣지 말 것 — 도매매 검색은 상품명만 찾아 번호로는 늘 0건이다."""
    until = time.time() + BEST100_BUDGET

    def ask(action, body):
        left = until - time.time()
        message = second_call(conn, x_user, ("sourcing",), action, body, deadline=until, read_timeout=left) if left > 1 else {}
        return message["res"] if message.get("ok") else {}

    found, page, more = ("", ""), 1, bool(supplier_id)
    while more and not found[1]:
        res = ask("supplier_items", {"supplier_id": supplier_id, "page": page})
        found, page = _before_pick(res.get("items"), item_no), page + 1
        more = bool(res.get("items")) and (page - 1) * SUPPLIER_ITEMS_MAX < (_int_or_none(res.get("total")) or 0)
    if not found[1] and title:
        found = _before_pick(ask("domea_sourcing", {"q": title[:50].strip(), "page": 1}).get("items"), item_no)
    return found


def _before_fill(conn, x_user, row, guess=None):
    """원본명·전 이미지가 빈 기록을 채워 둔다(빈 칸만) — 채웠으면 다시 읽은 줄, 아니면 그대로."""
    if row["before_title"] and row["before_image"]:
        return row
    title, image = guess or _before_guess(conn, x_user, row["item_no"])
    sets = [(k, v) for k, v in (("before_title", title), ("before_image", image)) if v and not row[k]]
    if not sets:
        return row
    conn.execute("UPDATE curation_logs SET %s WHERE id=?" % ", ".join("%s=?" % k for k, _ in sets),
                 [v for _, v in sets] + [row["id"]])
    conn.commit()
    return conn.execute("SELECT * FROM curation_logs WHERE id=?", (row["id"],)).fetchone()


def _run_results(conn, x_user, since):
    """최근 세트 완료 보고에서 제외·실패한 상품 → {상품번호: (시작 시각, state, 사유 키, 원문)} — 늦은 세트가 이긴다."""
    out = {}
    for run in conn.execute("SELECT started_at, results FROM schedule_runs WHERE x_user=? AND results!='' AND started_at>?"
                            " ORDER BY started_at", (x_user, since)).fetchall():
        try:
            rows = json.loads(run["results"])
        except ValueError:
            continue
        for no, v in (rows.items() if isinstance(rows, dict) else ()):
            if isinstance(v, list) and len(v) >= 3 and v[0] in ("excluded", "failed"):
                out[no] = (run["started_at"], v[0], v[1], v[2])
    return out


def curation_state(item, auto):
    """가공내역의 칸. 실패했거나 까닭이 있어 남긴 것, 전송 뒤 속성·쇼츠를 못 넣은 것은 «확인 필요» — 자동 전송을 켰으면 필수값이 빠졌거나 결합을 봐야 해서 못 나간 것도."""
    if item["send_state"] == "sent" and item.get("fill") == "check":      # 정밀은 올라간 뒤 속성·쇼츠까지 확인돼야 끝이다
        return "check"
    if item["send_state"] in ("sent", "partial"):
        return "done" if item["send_state"] == "sent" else "partial"
    if item["send_state"] == "failed" or item.get("held") or auto and (item["missing"] or item.get("look")):
        return "check"
    return "done" if item["sent"] else "wait"


def _basic_state(r, auto, gift_look):
    return curation_state({"send_state": r["send_state"], "sent": r["sent"], "missing": send_missing(r), "look": gift_look and not r["send_state"] and gift_needs_check(r)}, auto)


def _today_basic(conn, x_user):
    """오늘 끝난 기본 세트마다 한 줄 — schedule_progress 의 today_made_sets 와 같은 기록(끝났고 0개가 아닌 실행)에서.
    items 는 끝 보고의 상품 수(null = 안 보낸 옛 보고). 상품은 그 세트가 «done»으로 보고한 번호의 가공 기록 — 같은 상품을 또 만들었으면 늦은 세트의 것이다."""
    runs = conn.execute("SELECT started_at, ended_at, done_items, supplier, nos, results FROM schedule_runs WHERE x_user=? AND ymd=? AND ended_at>0 AND done_items<>0"
                        " ORDER BY ended_at, rowid", (x_user, workday_kst())).fetchall()
    if not runs:
        return []
    logs, auto, gift_look, taken, out = {}, _send_auto(conn, x_user), not _settings_values(_settings_row(conn, x_user))["gift_auto_send"], set(), []
    for r in conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND archived=0 AND updated_at>=? ORDER BY updated_at DESC, id DESC", (x_user, min(r["started_at"] for r in runs))):
        logs.setdefault(r["item_no"], r)
    for run in reversed(runs):
        told = {no: v for no, v in (_json(run["results"]) or {}).items() if isinstance(v, list) and len(v) > 1}
        nos = [no for no, v in told.items() if v[0] == "done"] if told else [_text(no, 20) for no in _json(run["nos"]) or []]
        rows = [logs[no] for no in nos if no in logs and no not in taken and logs[no]["updated_at"] >= run["started_at"]]
        taken.update(r["item_no"] for r in rows)
        states, cut = [_basic_state(r, auto, gift_look) for r in rows], {}
        for v in told.values():
            if v[0] in ("excluded", "failed"):
                cut[v[1]] = cut.get(v[1], 0) + 1
        out.append({"at": run["started_at"], "items": run["done_items"] if run["done_items"] > 0 else None, "supplier": run["supplier"] or next((r["supplier_nick"] for r in rows if r["supplier_nick"]), ""),
                    "cut": cut, "ids": [r["id"] for r in rows], "wait_ids": [r["id"] for r, s in zip(rows, states) if s == "wait"],
                    "states": {s: states.count(s) for s in CURATION_STATES if s in states}, "shots": [_img_ver(r["after_image"] or r["before_image"]) for r in rows[:4]]})
    return out[::-1]


def _today_precise(conn, x_user):
    """오늘 정밀 세트마다 한 줄 — 카드의 today_sets 그대로에 공급사와 가공내역의 상품을 붙인다."""
    made, out = {r["item_no"]: r for r in precise_rows(conn, x_user)}, []
    for row, docs in zip(auto_today(conn, x_user)["today_sets"], _auto_sets(conn, x_user)):
        rows = [made[d["item_no"]] for d in docs if d["item_no"] in made]
        names = list(dict.fromkeys(d["supplier_name"] for d in docs if d.get("supplier_name")))
        out.append(dict(row, supplier=" · ".join(names), ids=[r["id"] for r in rows], wait_ids=[r["id"] for r in rows if curation_state(r, False) == "wait"], shots=[r["after_image"] or r["before_image"] for r in rows[:4]]))
    return out


@app.get("/api/today/sets")
def today_sets():
    """?kind=basic|precise — «오늘 만든 세트». 상품은 api/curation/list?ids= 로 펼칠 때 읽는다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    kind = "precise" if request.args.get("kind") == "precise" else "basic"
    conn = db()
    try:
        return jsonify(ok=True, kind=kind, sets=(_today_precise if kind == "precise" else _today_basic)(conn, x_user))
    finally:
        conn.close()


@app.get("/api/curation/list")
def curation_list():
    """?state=wait|check|partial|done · kind=all|basic|precise(처음 basic) · item_no · biz_id · ids(그 기록들만 — «오늘 만든 세트» 하나) · offset · limit · include_sent.
    counts = 이 거르기의 칸마다 수, kinds = {basic, precise}마다의 counts(오늘 작업 카드가 본다)."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    biz_id = _text(request.args.get("biz_id"), 64).strip()
    if biz_id and not CURATION_BIZ_RE.match(biz_id):
        return jsonify(ok=False, code="BAD_REQUEST", error="사업자 번호가 올바르지 않습니다."), 400
    try:
        offset = max(0, int(request.args.get("offset") or 0))
    except (TypeError, ValueError):
        offset = 0
    try:
        limit = int(request.args.get("limit") or 10)
    except (TypeError, ValueError):
        limit = 10
    limit = max(1, min(CURATION_PAGE_MAX, limit))
    include_sent = str(request.args.get("include_sent") or "").strip().lower() in {
        "1", "true", "yes", "on"}
    state = _text(request.args.get("state"), 12).strip().lower() or "wait"
    if state not in CURATION_STATES:
        state = "wait"
    kind = request.args.get("kind") if request.args.get("kind") in ("all", "precise") else "basic"
    where, args = "x_user=? AND archived=0", [x_user]
    item_no = _item_no(request.args.get("item_no"))      # 저장 스크립트가 한 상품의 추가 상품을 읽는다
    if item_no:
        where += " AND item_no=?"
        args.append(item_no)
    if biz_id:
        where += " AND biz_id=?"
        args.append(biz_id)
    conn = db()
    try:
        # 7일 정리 — 전송 끝난(sent·partial) 지 오래된 기록은 지우지 않고 목록에서만 감춘다
        conn.execute("UPDATE curation_logs SET archived=1 WHERE x_user=? AND archived=0"
                     " AND send_state IN ('sent','partial') AND sent_at>0 AND sent_at<?",
                     (x_user, now() - CURATION_ARCHIVE_DAYS * 86400))
        conn.commit()
        gift_look = not _settings_values(_settings_row(conn, x_user))["gift_auto_send"]
        auto, kinds, every = _send_auto(conn, x_user), {}, {"basic": [], "precise": []}
        for r in conn.execute("SELECT * FROM curation_logs WHERE " + where + " ORDER BY created_at DESC, id DESC", args):
            every["basic"].append((_basic_state(r, auto, gift_look), r["created_at"] or 0, r))
        if not item_no:
            _precise_prune(conn, x_user)
            conn.commit()
            every["precise"] = [(curation_state(p, auto), p["created_at"], p) for p in precise_rows(conn, x_user) if not biz_id or p["biz_id"] == biz_id]
        if request.args.get("ids") is not None:
            only = set(_text(request.args.get("ids"), 2000).split(","))
            every = {key: [x for x in got if str(x[2]["id"]) in only] for key, got in every.items()}
        for key, got in every.items():
            kinds[key] = {s: sum(1 for x in got if x[0] == s) for s in CURATION_STATES}
        seen = every["basic"] + every["precise"] if kind == "all" else every[kind]
        counts = {s: sum(1 for x in seen if x[0] == s) for s in CURATION_STATES}
        sent_hidden = counts["partial"] + counts["done"]
        picked = sorted((x for x in seen if include_sent or x[0] == state), key=lambda x: -x[1])
        total, rows = len(picked), [x[2] for x in picked[offset:offset + limit]]
        extra, rows = {n: r for n, r in enumerate(rows) if isinstance(r, dict)}, [r for r in rows if not isinstance(r, dict)]
        rows = [_before_fill(conn, x_user, r) for r in rows]      # 원본이 빈 옛 기록 — 이 사람 신호·캐시로 채워 둔다
        items = [dict(curation_view(r), kind="basic") for r in rows]
        why = _run_results(conn, x_user, now() - CURATION_ARCHIVE_DAYS * 86400) if items else {}
        look = margin_look(conn, x_user) if items else None
        for it, r in zip(items, rows):
            if not it["sent"] and not look["old_way"]:               # 보내기 전에만 알린다(최소 마진을 정한 회원만)
                it["low"] = send_low(look, int(r["supply_price"] or 0), int(r["gift_price"] or 0) if r["gift_enabled"] else 0, r["item_no"], r["gift_item_no"])
                it["paid"] = pair_paid(look) if r["gift_enabled"] else []
            hit = why.get(r["item_no"])
            if hit and hit[0] >= int(r["created_at"] or 0) - 3600:        # 이 기록을 만든 세트(또는 그 뒤)의 결과만
                it["run_result"] = {"state": hit[1], "reason": hit[2], "text": hit[3]}
        for n, p in sorted(extra.items()):                           # 정밀 상품은 제자리에 끼운다
            items.insert(n, p)
        missed = None
        if state in ("partial", "check") and not offset:
            missed = send_missed([r for s, _, r in seen if s == state and r["send_state"] in ("partial", "failed")])
        return jsonify(ok=True, missed=missed, words=_words_doc(conn, x_user)["rules"] if state in ("partial", "check") and not offset else None, biz_id=biz_id or None, total=total, offset=offset, limit=limit,
                       include_sent=include_sent, state=state, kind=kind, counts=counts, kinds=kinds, sent_hidden=sent_hidden,
                       has_more=offset + len(items) < total, items=items)
    finally:
        conn.close()


def agent_key(conn, x_user, make=False):
    """이 회원의 스크립트가 서명할 때 쓰는 열쇠 | '' — make 면 없을 때 만든다. 부르는 쪽이 저장(commit)한다."""
    k = "by_key:" + x_user
    if make:
        conn.execute("INSERT OR IGNORE INTO app_meta(k, v, updated_at) VALUES(?,?,?)", (k, uuid.uuid4().hex + uuid.uuid4().hex, now()))
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", (k,)).fetchone()
    return row["v"] if row else ""


def _by_script(conn, x_user):
    """스크립트가 서명해 부른 것인가(nyangamo_sign.py) — 한 요청에 한 번만 본다. 서명 칸은 떼어 내 창구에 보이지 않는다."""
    if "by_script" not in g:
        data = request.args if request.method == "GET" else request.get_json(silent=True)
        mark = (data.get if request.method == "GET" else data.pop)(BY_FIELD, "") if isinstance(data, dict) else ""
        g.by_script = bool(mark and x_user) and by_signed(agent_key(conn, x_user), request.method, request.path, mark, now())
    return g.by_script


def curation_writer(conn):
    """(누구 것인가, 피클이 불렀나) — 앱이 붙인 X-User 와 스크립트의 서명, 또는 NYANGAMO_AI_TOKEN 을 가진 호출(헤더를 실을 수 있는 곳)."""
    expected = (os.environ.get("NYANGAMO_AI_TOKEN") or "").strip()
    token = (request.headers.get("X-Nyangamo-Token") or "").strip()
    if expected and token and token == expected:
        data = request.get_json(silent=True) or {}
        hint = _text(data.get("x_user"), 128).strip() or (request.headers.get("X-User") or "").strip()[:128]
        if hint:
            return hint, True
        rows = conn.execute("SELECT x_user FROM user_state ORDER BY created_at LIMIT 2").fetchall()
        return (rows[0]["x_user"] if len(rows) == 1 else ""), True
    x_user = user_key()
    return x_user, _by_script(conn, x_user)


@app.post("/api/curation/before")
def curation_before():
    """전/후 시트가 원본이 빈 기록을 열 때 — 이 사람 신호·캐시, 그래도 없으면 공급사 상품 목록·도매매 검색으로
    원본명·썸네일을 찾아 기록에 채운다(한 번 채우면 다음부터 목록에 실려 온다).
    스크립트는 {missing:true} 로 원본 사진이 빈 번호를 묻고, 기억해 둔 주소를 {item_no, before_image} 로 하나씩 채운다(빈칸만).
    {item_no, fix:true, supplier_id?} = 잘못 들어간 «전» 사진 바로잡기 — 서버가 그 번호의 원본을 직접 찾았을 때만 바꾼다."""
    data = request.get_json(silent=True)
    data = data if isinstance(data, dict) else {}
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        if data.get("missing"):
            return jsonify(ok=True, item_nos=[r["item_no"] for r in conn.execute(
                "SELECT DISTINCT item_no FROM curation_logs WHERE x_user=? AND archived=0 AND before_image=''", (x_user,))])
        item_no = _item_no(data.get("item_no"))
        if item_no and data.get("fix") is True:
            if not rate_ok(conn, x_user, "curation_before", 20, 60):
                return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
            row = conn.execute("SELECT supplier_id, before_title FROM curation_logs WHERE x_user=? AND item_no=? ORDER BY supplier_id='', id DESC",
                               (x_user, item_no)).fetchone()
            image = row and (_before_guess(conn, x_user, item_no, signals=False)[1] or _before_supplier(
                conn, x_user, item_no, _text(data.get("supplier_id"), 64).strip() or row["supplier_id"], row["before_title"])[1])
            done = conn.execute("UPDATE curation_logs SET before_image=? WHERE x_user=? AND item_no=?",
                                (image, x_user, item_no)).rowcount if image else 0
            conn.commit()
            return jsonify(ok=True, filled=done)
        if item_no:
            rows = conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND item_no=? AND before_image=''", (x_user, item_no)).fetchall()
            url = "" if our_upload(data.get("before_image")) else data.get("before_image")
            image = (_remote_image(url, item_no, "before") or _live_image(url)) if rows else ""
            for r in rows:
                _before_fill(conn, x_user, r, ("", image))
            return jsonify(ok=True, filled=len(rows) if image else 0)
        row = conn.execute("SELECT * FROM curation_logs WHERE x_user=? AND id=?",
                           (x_user, _int_or_none(data.get("id")))).fetchone()
        if row is None:
            return jsonify(ok=False, code="NOT_FOUND", error="가공 기록을 찾지 못했습니다."), 404
        guess = _before_guess(conn, x_user, row["item_no"])
        if not ((row["before_title"] or guess[0]) and (row["before_image"] or guess[1])) \
                and rate_ok(conn, x_user, "curation_before", 20, 60):
            found = _before_supplier(conn, x_user, row["item_no"], row["supplier_id"], row["before_title"] or guess[0])
            guess = (guess[0] or found[0], guess[1] or found[1])
        row = _before_fill(conn, x_user, row, guess)
        return jsonify(ok=True, before_title=row["before_title"], before_image=row["before_image"])
    finally:
        conn.close()


def redo_in_set(conn, x_user, row):
    """보낸 적 있는 상품이 지금 도는 세트에 다시 실려 왔나 — 마지막 전송 뒤에 시작한 실행의 상품인지로 가른다.

    이 구분이 없으면 다시 가공해도 «전송완료»로 남아 대기·자동 전송에 못 오르고, 반대로 재생성(그 단계만 고침)까지
    대기로 돌리면 이미 간 마켓에 또 보낸다.
    """
    if not (row["sent"] or row["send_state"] in ("sent", "partial", "failed")):
        return False
    runs = conn.execute("SELECT nos FROM schedule_runs WHERE x_user=? AND ended_at=0 AND started_at>? AND nos<>''",
                        (x_user, max(int(row["sent_at"] or 0), int(row["send_act_at"] or 0)))).fetchall()
    return any(row["item_no"] in (_json(r["nos"]) or []) for r in runs)


def auto_send_queue(conn, x_user, rows):
    """자동 전송이 켜져 있으면 보낼 수 있는 기록을 전송 대기로 — 필수값이 빠졌거나 추가 상품을 확인할 상품(자동 전송을 예전에 켜 두고 다시 켜지 않은 회원)은 남긴다. 올린 수."""
    look = _settings_values(_settings_row(conn, x_user))
    biz = send_biz(conn, x_user)[0]
    rows = [r for r in rows if (biz is None or r["biz_id"] == biz) and not (r["sent"] or r["send_state"] or send_missing(r) or (gift_needs_check(r) and not look["gift_auto_send"]))]
    if not rows or not look["auto_send"]:
        return 0
    send_batch_open(conn, x_user)
    conn.executemany("UPDATE curation_logs SET send_state='queued', send_queued_at=? WHERE id=?",
                     [(now(), r["id"]) for r in rows])
    return len(rows)


@app.post("/api/curation/log")
def curation_log():
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        biz_id = _text(data.get("biz_id"), 64).strip()
        if not CURATION_BIZ_RE.match(biz_id or ""):
            return jsonify(ok=False, code="BAD_REQUEST", error="사업자 번호(biz_id)가 필요합니다."), 400
        item_no = _item_no(data.get("item_no"))
        if not item_no:
            return jsonify(ok=False, code="BAD_REQUEST", error="상품번호(item_no)가 필요합니다."), 400
        after_title = _text(data.get("after_title"), 200).strip()
        if not after_title:
            return jsonify(ok=False, code="BAD_REQUEST", error="새 상품명(after_title)이 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "curation_log", 120, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429

        before_title = _text(data.get("before_title"), 200).strip()
        had = conn.execute("SELECT before_image, after_title FROM curation_logs WHERE x_user=? AND biz_id=? AND item_no=?",
                           (x_user, biz_id, item_no)).fetchone()
        if had and before_title == had["after_title"]:
            before_title = ""        # 이미 가공한 상품을 다시 읽어 온 값 — 우리가 지은 이름은 원본명이 아니다
        after_bytes = _int_or_none(data.get("after_bytes"))
        after_bytes = _euc_bytes(after_title) if not isinstance(after_bytes, int) or after_bytes <= 0 \
            else max(0, min(300, after_bytes))
        keywords = _curation_keywords(data.get("keywords"))
        gift_enabled = bool(data.get("gift_enabled"))
        gift_summary = _text(data.get("gift_summary"), 80).strip()
        given = set(data) - ({"before_title"} if not before_title else set())   # 빈 원본명으로 지우지 않는다
        gift_no = _item_no(data.get("gift_item_no"))
        if "gift_item_no" in data:          # AI 가 고른 추가 상품(가이드 «추가 상품 고르기») — 빈 값이면 안 고름
            if gift_no and not gift_no.isdigit():
                return jsonify(ok=False, code="BAD_REQUEST", error="추가 상품 번호는 숫자입니다."), 400
            gift_enabled, gift_summary = bool(gift_no), _label(data.get("gift_title"), 80) if gift_no else ""
            given |= {"gift_enabled", "gift_summary", "gift_price", "gift_thumb", "gift_why",
                      "gift_opt_code", "gift_opt_name", "gift_opt_count"}
        if gift_enabled and not gift_summary:
            gift_summary = "사은품"
        images = {}
        for slot, keys in (("before", ("before_image", "before_image_url")),
                           ("after", ("after_image", "after_image_url")),
                           ("crop", ("crop_image", "crop_image_url")),
                           ("banner", ("banner_image", "banner_image_url"))):
            value = ""
            for key in keys:
                if data.get(key):
                    value = data.get(key)
                    break
            if slot == "before" and (our_upload(value) or had and had["before_image"] and str(value).lower().startswith("http")):
                value = ""           # 가공해 올린 그림은 원본이 아니고, 원본은 바뀌지 않는다 — 스크립트가 매번 실어 와도 다시 받지 않는다(응답 시간)
            images[slot] = _curation_image(value, item_no, slot)
            if slot == "before" and not images[slot]:
                images[slot] = _live_image(value)        # 지금 못 받았어도 주소는 안다 — 화면이 열 때 프록시로 받는다

        send_fields, send_err = _send_fields(data)
        if send_err:
            return jsonify(ok=False, code="BAD_REQUEST", error=send_err), 400
        # 보낸 항목만 덮어쓴다 — 빠진 항목은 INSERT 기본값 / 기존 값을 그대로 둔다.
        market_status = _text(data.get("market_status"), 60).strip()
        offered = {
            "supplier_id": _text(data.get("supplier_id"), 64).strip(),
            "supplier_nick": _text(data.get("supplier_nick"), 80).strip(),
            "seller_name": _text(data.get("seller_name"), 80).strip(),
            "dome_no": _text(data.get("dome_no"), 40).strip(),
            "before_title": before_title,
            "after_bytes": after_bytes,
            "category": _text(data.get("category"), 120).strip(),
            "supply_price": _int_or_none(data.get("supply_price")),
            "sale_price": _int_or_none(data.get("sale_price")),
            "keywords": json.dumps(keywords, ensure_ascii=False),
            "gift_enabled": 1 if gift_enabled else 0,
            "gift_summary": gift_summary or "없음",
            "gift_item_no": gift_no if gift_enabled else "",
            "gift_price": _gift_price(data.get("gift_price")) if gift_no else None,
            "gift_thumb": _https_url(data.get("gift_thumb")) if gift_no else "",
            "gift_why": gift_why_text(data.get("gift_why")),
            **{"gift_" + k: v for k, v in gift_option(data if gift_no else {}, "gift_").items()},
            "market_status": market_status,
            "note": _text(data.get("note"), 200).strip(),
            # 배너에 쓴 강조색 — 팔레트 이름이나 #RRGGBB 로 받아 색으로 남긴다(auto 는 «고른 색»이 아니라 버린다)
            "banner_color": (lambda c: c if c and c != "auto" else "")(banner_color_of(data.get("banner_color"))),
        }
        offered.update(send_fields)
        if "market_status" in data:
            # 전송 완료로 바뀌면 목록에서 감추도록 표시를 같이 바꿔 둔다
            offered["sent"] = 1 if is_sent_status(market_status) else 0
        ts = now()
        row = conn.execute(
            "SELECT * FROM curation_logs WHERE x_user=? AND biz_id=? AND item_no=?",
            (x_user, biz_id, item_no)).fetchone()
        if row is None:
            cols = {"x_user": x_user, "biz_id": biz_id, "item_no": item_no,
                    "after_title": after_title,
                    "before_image": images["before"], "after_image": images["after"],
                    "crop_image": images["crop"], "banner_image": images["banner"],
                    "created_at": ts, "updated_at": ts}
            cols.update(offered)
            cur = conn.execute(
                "INSERT INTO curation_logs(%s) VALUES(%s)"
                % (", ".join(cols.keys()), ", ".join("?" for _ in cols)),
                list(cols.values()))
            item_id, created = cur.lastrowid, True
        else:
            sets, args = ["after_title=?", "after_bytes=?"], [after_title, after_bytes]
            if redo_in_set(conn, x_user, row):           # 지난 전송 결과를 비워 처음 가공한 상품처럼 «대기»부터 다시
                offered["sent"] = 0
                given |= {"market_status"}               # 안 왔으면 빈 값 — 옛 «전송완료» 글자를 지운다
                sets.append("created_at=?")              # 처음 만든 날로 두면 아래 7일 정리가 방금 다시 만든 기록을 지운다
                args.append(ts)
                sets += ["%s=0" % k for k in ("archived", "sent_at", "send_queued_at", "send_act_at")]
                sets += ["%s=''" % k for k in ("send_state", "sent_markets", "market_notes", "send_markets", "send_note")]
            for key, value in offered.items():
                if key == "after_bytes":              # 위에서 제목과 함께 넣었다
                    continue
                if key == "sent" or key in given:    # 보낸 항목만(sent 는 market_status 를 따라간다)
                    sets.append("%s=?" % key)
                    args.append(value)
            for slot in ("before", "after", "crop", "banner"):   # 이미지가 없으면 기존 것을 지우지 않는다
                if images[slot]:
                    sets.append("%s_image=?" % slot)
                    args.append(images[slot])
            sets.append("updated_at=?")
            args.append(ts)
            args.append(row["id"])
            conn.execute("UPDATE curation_logs SET " + ", ".join(sets) + " WHERE id=?", args)
            item_id, created = row["id"], False
        saved = _before_fill(conn, x_user, conn.execute("SELECT * FROM curation_logs WHERE id=?", (item_id,)).fetchone())
        # 자동 전송(맞춤설정 auto_send)이면 필수값이 다 찬 기록을 바로 전송 대기로 올린다
        # (같은 타겟으로 고른 추가 상품은 gift_auto_send 가 꺼져 있으면 남겨 둔다 — 화면 «상품결합 확인» 배지, 사용자가 [선택 전송])
        if row is not None and row["gift_item_no"] != saved["gift_item_no"]:
            gift_send_hold(conn, x_user, item_id)
            saved = conn.execute("SELECT * FROM curation_logs WHERE id=?", (item_id,)).fetchone()
        if auto_send_queue(conn, x_user, [saved]):
            saved = conn.execute("SELECT * FROM curation_logs WHERE id=?", (item_id,)).fetchone()
        conn.commit()
        # 저장할 때마다 이 사람 기록을 7일·최신 200건으로 굴린다(참조 끊긴 이미지도 함께).
        pruned = prune_curation_logs(conn, x_user)
        live_record_quiet(conn, x_user, "done", item_no=item_no, before_title=saved["before_title"],
                          after_title=saved["after_title"], thumb=saved["before_image"],
                          after_thumb=saved["after_image"])
        live_auto(conn, x_user, _live_count(*(("이미지 저장", "image") if images["after"] else ("상품명 저장", "logged"))), item_no)
        return jsonify(ok=True, created=created, item=curation_view(saved), pruned=pruned)
    finally:
        conn.close()


def delete_queue_view(row):
    return {
        "id": int(row["id"]),
        "biz_id": row["biz_id"],
        "item_no": row["item_no"],
        "dome_no": row["dome_no"],
        "seller_id": row["seller_id"],
        "seller_name": row["seller_name"],
        "title": row["title"],
        "status": row["status"],
        "requested_at": int(row["requested_at"] or 0),
        "requested_text": _kst_text(row["requested_at"]),
        "done_at": int(row["done_at"] or 0),
        "note": row["note"],
    }


def _delete_ids(raw, limit=CURATION_DELETE_MAX):
    """지울 항목 id 목록 — 숫자만, 중복 제거, 상한까지."""
    if not isinstance(raw, list):
        return []
    out = []
    for value in raw:
        num = _int_or_none(value)
        if num is not None and num > 0 and num not in out:
            out.append(num)
        if len(out) >= limit:
            break
    return out


@app.post("/api/curation/delete")
def curation_delete():
    """전송전 가공내역에서 고른 항목을 지우고, 마이박스 삭제 큐에 «대기»로 넣는다.

    실제 마이박스 삭제는 피클(스피드고 스크립트)이 delete-queue 를 읽어서 하고,
    끝난 뒤 ack 로 완료 처리한다. 여기서는 기록만 지운다.
    """
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        ids = _delete_ids(data.get("ids"))
        if not ids:
            return jsonify(ok=False, code="BAD_REQUEST", error="지울 항목(ids)이 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "curation_delete", 60, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        marks = ", ".join("?" for _ in ids)
        rows = conn.execute(
            "SELECT * FROM curation_logs WHERE x_user=? AND id IN (%s)" % marks,
            [x_user] + ids).fetchall()
        if not rows:
            return jsonify(ok=False, code="NOT_FOUND", error="지울 항목을 찾지 못했습니다."), 404
        ts = now()
        queued = []
        for row in rows:
            seller_id = _text(row["supplier_id"], 64)
            seller_name = _text(row["seller_name"], 80) or _text(row["supplier_nick"], 80)
            title = _text(row["after_title"], 200) or _text(row["before_title"], 200)
            dome_no = _text(row["dome_no"], 40)
            exists = conn.execute(
                "SELECT id FROM curation_delete_queue WHERE x_user=? AND biz_id=? AND item_no=?",
                (x_user, row["biz_id"], row["item_no"])).fetchone()
            if exists is None:
                conn.execute(
                    "INSERT INTO curation_delete_queue(x_user, biz_id, item_no, dome_no, seller_id,"
                    " seller_name, title, status, requested_at, done_at, note)"
                    " VALUES(?,?,?,?,?,?,?,'pending',?,0,'')",
                    (x_user, row["biz_id"], row["item_no"], dome_no, seller_id, seller_name, title, ts))
            else:
                conn.execute(
                    "UPDATE curation_delete_queue SET dome_no=?, seller_id=?, seller_name=?, title=?,"
                    " status='pending', requested_at=?, done_at=0 WHERE id=?",
                    (dome_no, seller_id, seller_name, title, ts, exists["id"]))
            queued.append({"item_no": row["item_no"], "dome_no": dome_no,
                           "biz_id": row["biz_id"], "seller_id": seller_id,
                           "seller_name": seller_name})
        deleted_ids = [int(row["id"]) for row in rows]
        conn.execute("DELETE FROM curation_logs WHERE x_user=? AND id IN (%s)"
                     % ", ".join("?" for _ in deleted_ids), [x_user] + deleted_ids)
        conn.commit()
        remaining = conn.execute(
            "SELECT COUNT(*) AS n FROM curation_logs WHERE x_user=? AND sent=0",
            (x_user,)).fetchone()["n"]
        pending = conn.execute(
            "SELECT COUNT(*) AS n FROM curation_delete_queue WHERE x_user=? AND status='pending'",
            (x_user,)).fetchone()["n"]
        return jsonify(ok=True, deleted=deleted_ids, count=len(deleted_ids),
                       deleted_mybox_pending=queued, delete_queue_pending=pending,
                       total=remaining)
    finally:
        conn.close()


@app.get("/api/curation/delete-queue")
def curation_delete_queue():
    """마이박스 삭제 대기 목록 — 피클의 스피드고 스크립트가 이걸 읽어 실제 삭제를 한다."""
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        status = _text(request.args.get("status"), 12).strip().lower() or "pending"
        if status not in ("pending", "done", "failed", "all"):
            status = "pending"
        try:
            limit = int(request.args.get("limit") or 50)
        except (TypeError, ValueError):
            limit = 50
        limit = max(1, min(CURATION_DELETE_MAX, limit))
        where, args = "x_user=?", [x_user]
        if status != "all":
            where += " AND status=?"
            args.append(status)
        rows = conn.execute(
            "SELECT * FROM curation_delete_queue WHERE " + where +
            " ORDER BY requested_at, id LIMIT ?", args + [limit]).fetchall()
        pending = conn.execute(
            "SELECT COUNT(*) AS n FROM curation_delete_queue WHERE x_user=? AND status='pending'",
            (x_user,)).fetchone()["n"]
        return jsonify(ok=True, status=status, pending=pending, count=len(rows),
                       items=[delete_queue_view(r) for r in rows])
    finally:
        conn.close()


@app.post("/api/curation/delete-queue/ack")
def curation_delete_queue_ack():
    """삭제 큐의 항목을 완료/실패로 표시한다 — 스피드고에서 실제로 지운 뒤 부른다."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        status = _text(data.get("status"), 12).strip().lower() or "done"
        if status not in ("done", "failed", "pending"):
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="status 는 done · failed · pending 중 하나입니다."), 400
        note = _text(data.get("note"), 200)
        ids = _delete_ids(data.get("ids"))
        if not ids and data.get("id") is not None:
            ids = _delete_ids([data.get("id")])
        if not ids:
            item_no = _item_no(data.get("item_no"))
            biz_id = _text(data.get("biz_id"), 64).strip()
            if not item_no:
                return jsonify(ok=False, code="BAD_REQUEST",
                               error="ids 또는 item_no 가 필요합니다."), 400
            where, args = "x_user=? AND item_no=?", [x_user, item_no]
            if biz_id:
                where += " AND biz_id=?"
                args.append(biz_id)
            found = conn.execute("SELECT id FROM curation_delete_queue WHERE " + where,
                                 args).fetchall()
            ids = [int(r["id"]) for r in found]
            if not ids:
                return jsonify(ok=False, code="NOT_FOUND",
                               error="삭제 큐에서 그 항목을 찾지 못했습니다."), 404
        marks = ", ".join("?" for _ in ids)
        ts = now()
        conn.execute(
            "UPDATE curation_delete_queue SET status=?, done_at=?, note=? WHERE x_user=?"
            " AND id IN (%s)" % marks,
            [status, 0 if status == "pending" else ts, note, x_user] + ids)
        conn.commit()
        pending = conn.execute(
            "SELECT COUNT(*) AS n FROM curation_delete_queue WHERE x_user=? AND status='pending'",
            (x_user,)).fetchone()["n"]
        return jsonify(ok=True, acked=ids, count=len(ids), pending=pending)
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 마켓 전송 — 전송전 가공내역 [선택 전송] → 전송 대기(send_state=queued) → 피클이
# send-queue 를 읽어 스피드고로 보내고 ack 로 결과를 남긴다 (guides/speedgo-curation-rules.md §6)
# --------------------------------------------------------------------------
@app.post("/api/curation/fields")
def curation_fields():
    """전송 필수값(브랜드명·스마트스토어 카테고리 코드)만 고친다 — 확인 시트의 [저장]."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        item_id = _int_or_none(data.get("id"))
        fields, err = _send_fields(data)
        if err or not item_id or not fields:
            return jsonify(ok=False, code="BAD_REQUEST",
                           error=err or "id 와 brand · ss_cate_code 중 하나가 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "curation_fields", 120, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        sets = ", ".join("%s=?" % key for key in fields)
        old = conn.execute("SELECT ss_cate_code, market_notes FROM curation_logs WHERE x_user=? AND id=?", (x_user, item_id)).fetchone()
        cur = conn.execute("UPDATE curation_logs SET %s, updated_at=? WHERE x_user=? AND id=?" % sets,
                           list(fields.values()) + [now(), x_user, item_id])
        if old and fields.get("ss_cate_code", old["ss_cate_code"]) != old["ss_cate_code"]:      # 카테고리를 고쳤다 — 그 때문에 막혔던 마켓은 이제 바로 다시 보낼 수 있다
            notes = _market_notes(_json(old["market_notes"]))
            conn.execute("UPDATE curation_logs SET market_notes=? WHERE x_user=? AND id=?",
                         (json.dumps({m: "" if send_code(n) == "category" else n for m, n in notes.items()}, ensure_ascii=False), x_user, item_id))
        if not cur.rowcount:
            return jsonify(ok=False, code="NOT_FOUND", error="그 항목을 찾지 못했습니다."), 404
        conn.commit()
        row = conn.execute("SELECT * FROM curation_logs WHERE id=?", (item_id,)).fetchone()
        return jsonify(ok=True, item=curation_view(row))
    finally:
        conn.close()


@app.post("/api/curation/send-queue")
def curation_send_queue_add():
    """고른 항목을 전송 대기로 올린다 — 필수값이 빠진 항목이 하나라도 있으면 아무것도 올리지 않는다. fit:true = 다시 보내면 올라갈 만한 마켓에만(send_fit)."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        ids = _delete_ids(data.get("ids"))
        if not ids:
            return jsonify(ok=False, code="BAD_REQUEST", error="보낼 항목(ids)이 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "curation_send", 60, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        rows = conn.execute(
            "SELECT * FROM curation_logs WHERE x_user=? AND (sent=0 OR send_state='partial') AND id IN (%s)"
            % ", ".join("?" for _ in ids), [x_user] + ids).fetchall()
        if not rows:
            return jsonify(ok=False, code="NOT_FOUND", error="보낼 항목을 찾지 못했습니다."), 404
        biz, why = send_biz(conn, x_user)
        if why or (biz and any(r["biz_id"] != biz for r in rows)):
            return jsonify(ok=False, code="OTHER_BIZ", error=why or "지금 도매매 계정의 상품이 아닌 것이 있어요. 다른 사업자로 만든 상품은 빼고 골라 주세요."), 409
        lacking = [{"id": int(r["id"]), "item_no": r["item_no"], "missing": send_missing(r)}
                   for r in rows if send_missing(r)]
        if lacking:
            return jsonify(ok=False, code="MISSING_FIELDS", items=lacking,
                           error="필수값이 빠진 항목이 %d건 있습니다." % len(lacking)), 400
        queued = [int(r["id"]) for r in rows]
        asked = _market_list(data.get("markets"))
        send_batch_open(conn, x_user)
        for r in rows:
            # 부분완료 재전송 = 아직 안 간 마켓만(고른 마켓이 없으면 기록에서 실패한 마켓)
            done = _market_dict(_json(r["sent_markets"]))
            todo = asked or ([m for m, ok in done.items() if not ok] if any(done.values()) else [])
            fit = send_fit(r) if data.get("fit") is True else None
            if fit is not None and "" not in fit:
                todo = fit
            todo = [m for m in todo if not done.get(m)]
            if (asked or fit == []) and not todo:                             # 고른 마켓에 이미 다 갔다 — 빈 목록으로 줄을 세우면 «모든 마켓»이 되어 두 번 올라간다
                queued.remove(int(r["id"]))
                continue
            conn.execute("UPDATE curation_logs SET send_state='queued', send_note=?, send_queued_at=?,"
                         " send_markets=? WHERE id=?",
                         (SEND_UNSURE if r["send_state"] == "sending" else "", now(), json.dumps(todo) if todo else "", int(r["id"])))
        conn.commit()
        waiting = conn.execute("SELECT COUNT(*) AS n FROM curation_logs WHERE x_user=?"
                               " AND send_state='queued'", (x_user,)).fetchone()["n"]
        return jsonify(ok=True, queued=queued, count=len(queued), waiting=waiting)
    finally:
        conn.close()


@app.get("/api/curation/send-queue")
def curation_send_queue():
    """전송 대기 목록 — 피클이 읽어 스피드고로 보낸다(오래 기다린 것부터, 최대 50건).
    추가 상품을 바꿔 배너·대표이미지를 다시 만들 상품은 빼고 held 로 센다 — 재생성 ack 가 오면 저절로 실린다."""
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        biz, why = send_biz(conn, x_user)
        queued = conn.execute(                               # 지금 도매매 계정의 것만 — 다른 사업자의 상품은 새 계정으로 보내지 않는다
            "SELECT * FROM curation_logs WHERE x_user=? AND send_state='queued' AND banner_wait=0"
            " AND (? IS NULL OR biz_id=?) ORDER BY send_queued_at, id LIMIT 50", (x_user, biz, biz)).fetchall()
        held = conn.execute("SELECT COUNT(*) AS n FROM curation_logs WHERE x_user=? AND send_state='queued'"
                            " AND banner_wait=1", (x_user,)).fetchone()["n"]
        if send_old_way(conn, x_user):
            return jsonify(ok=True, count=len(queued), held=held, why=why, items=[curation_view(r) for r in queued])
        rows, group = send_first(conn, x_user, queued)       # 템플릿이 다른 상품은 한 번에 못 보낸다 — 한 묶음씩 준다
        return jsonify(ok=True, count=len(rows), more=len(queued) - len(rows), held=held, why=why, template=send_basic_view(conn, x_user, group), items=[curation_view(r) for r in rows])
    finally:
        conn.close()


SEND_ACT = "CASE WHEN send_act_at>0 THEN send_act_at ELSE updated_at END"     # 옛 기록엔 send_act_at 이 없다
SEND_SHOWN = ("(send_state='queued' OR (send_state IN ('sending','sent','partial','failed') AND %s>=?))" % SEND_ACT)


def send_from(conn, x_user):
    user = get_user(conn, x_user)
    return max(int(user["send_from"] or 0) if user else 0, now() - SEND_RECENT_SEC)


def send_summary(conn, x_user):
    """지금 전송 한 줄 — 진행 카드·배지·버튼 잠금이 함께 읽는 가벼운 값(api/live 에도 실린다).
    n = 전송 중 · since = 그중 가장 먼저 시작한 때 · stale = 마지막 소식이 SEND_QUIET_SEC 넘게 없음."""
    row = conn.execute(
        "SELECT COUNT(*) AS total, SUM(send_state='queued') AS queued, SUM(send_state='sending') AS n,"
        " SUM(send_state IN ('sent','partial')) AS sent, SUM(send_state='failed') AS failed,"
        " MIN(CASE WHEN send_state='sending' THEN {0} END) AS since,"
        " MAX(CASE WHEN send_state<>'queued' THEN {0} END) AS at"
        " FROM curation_logs WHERE x_user=? AND {1}".format(SEND_ACT, SEND_SHOWN),
        (x_user, send_from(conn, x_user))).fetchone()
    out = {k: int(row[k] or 0) for k in ("total", "queued", "n", "sent", "failed", "since")}
    out["stale"] = out["n"] > 0 and now() - int(row["at"]) >= SEND_QUIET_SEC
    return out


def send_moving(conn, x_user):
    s = send_summary(conn, x_user)
    return bool(s["queued"] or (s["n"] and not s["stale"]))


def send_batch_open(conn, x_user):
    """전송 대기·시작 직전에 부른다 — 움직이는 전송이 없으면 새 묶음이라, 카드에서 지난 묶음을 뺀다."""
    if not send_moving(conn, x_user):
        ensure_user(conn, x_user)
        conn.execute("UPDATE user_state SET send_from=MAX(send_from, ?) WHERE x_user=?", (now(), x_user))


@app.get("/api/curation/send-status")
def curation_send_status():
    """전송 상세 — 진행 중(대기·전송 중) + 닫지 않은 최근 묶음의 결과. 새로고침·재입장해도 여기서 되살린다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        rows = conn.execute(
            "SELECT *, %s AS act FROM curation_logs WHERE x_user=? AND %s ORDER BY send_queued_at, id LIMIT ?"
            % (SEND_ACT, SEND_SHOWN), (x_user, send_from(conn, x_user), CURATION_KEEP_MAX)).fetchall()
        items, room = [], SEND_NOTES_MAX
        for r in rows:
            notes = _market_notes(_json(r["market_notes"]))
            room -= sum(map(len, notes.values()))
            items.append({"id": int(r["id"]), "item_no": r["item_no"],
                          "title": _text(r["after_title"] or r["before_title"], 60),
                          "img": _img_ver(r["after_image"] or r["before_image"]), "send_state": r["send_state"],
                          "send_note": _text(r["send_note"], 80), "market_notes": notes if room >= 0 else {},
                          "sent_markets": _market_dict(_json(r["sent_markets"])), "act_at": int((r["send_queued_at"] if r["send_state"] == "queued" else r["act"]) or 0)})
        return jsonify(ok=True, now=now(), sending=send_summary(conn, x_user), items=items)
    finally:
        conn.close()


@app.post("/api/curation/send-status/close")
def curation_send_status_close():
    """끝난 전송 상세 [닫기] — 이 묶음은 다시 뜨지 않는다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        if send_moving(conn, x_user):
            return jsonify(ok=False, code="SENDING", error="아직 전송 중이에요."), 409
        ensure_user(conn, x_user)
        conn.execute("UPDATE user_state SET send_from=? WHERE x_user=?", (now() + 1, x_user))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


@app.post("/api/curation/send-queue/ack")
def curation_send_queue_ack():
    """전송 진행·결과 {ids | item_nos(+biz_id), status?, note?, markets?}
    sending = 보내기 시작 · done = 전송완료 · failed = 모든 마켓 실패(사유 한 줄).
    markets = {마켓: {ok, note}} 이 오면 상품마다 기록에 합쳐 상태를 정한다 —
    전부 성공 sent · 일부 성공 partial(목록 «대기»에서 빠지고 빠진 마켓만 [재전송]) · 전부 실패 failed.
    item_nos 는 냥아모 밖(스크립트·스피드고 직접)으로 보낸 상품도 전송 완료를 찍게 한다."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        status = _text(data.get("status") or data.get("state"), 12).strip().lower()
        status = "done" if status == "sent" else status
        raw_markets = data.get("markets") if isinstance(data.get("markets"), dict) else {}
        markets = _market_dict(raw_markets)
        if markets and status != "sending":
            status = "markets"
        ids = _delete_ids(data.get("ids"))
        raw_nos = data.get("item_nos") if isinstance(data.get("item_nos"), list) else []
        nos = list(dict.fromkeys(n for n in (_item_no(v) for v in raw_nos[:CURATION_DELETE_MAX]) if n))
        if status not in ("sending", "done", "failed", "markets") or not (ids or nos):
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="ids 또는 item_nos 와 status(sending · done · failed)가 필요합니다."), 400
        picks, args = [], [x_user]
        if ids:
            picks.append("id IN (%s)" % ", ".join("?" for _ in ids))
            args += ids
        if nos:
            picks.append("item_no IN (%s)" % ", ".join("?" for _ in nos))
            args += nos
        where = "x_user=? AND (%s)" % " OR ".join(picks)
        biz_id = _text(data.get("biz_id"), 64).strip()
        if biz_id:
            where += " AND biz_id=?"
            args.append(biz_id)
        if status == "markets":
            why = _market_notes({m: v.get("note") for m, v in raw_markets.items()
                                 if isinstance(v, dict) and not markets.get(m)})
            notes = "; ".join("%s %s" % (m, why[m]) for m in raw_markets if m in why)
            cleanup_full_seen(conn, x_user, {m: raw_markets[m].get("note") for m in why})
            count, all_sent, part_sent = 0, [], []
            for row in conn.execute("SELECT id, item_no, sent_markets, market_notes FROM curation_logs WHERE " + where, args).fetchall():
                merged = _market_dict(_json(row["sent_markets"]))
                for m, ok in markets.items():
                    merged[m] = ok or merged.get(m) is True     # 한 번 간 마켓은 실패로 되돌리지 않는다
                good = [m for m, ok in merged.items() if ok]
                kept = {m: n for m, n in _market_notes(_json(row["market_notes"])).items() if m not in markets}
                kept = {m: n for m, n in dict(kept, **why).items() if not merged.get(m)}
                state = "sent" if len(good) == len(merged) else "partial" if good else "failed"
                conn.execute(
                    "UPDATE curation_logs SET sent_markets=?, send_markets='', send_state=?, sent=?,"
                    " market_status=CASE WHEN ? THEN '전송완료' ELSE market_status END, send_note=?,"
                    " market_notes=?, sent_at=?, send_act_at=?, updated_at=? WHERE id=?",
                    (json.dumps(merged), state, 1 if good else 0, 1 if good else 0,
                     "" if state == "sent" else (notes or _no_private(data.get("note")))[:120],
                     json.dumps(kept, ensure_ascii=False) if kept else "", now(), now(), now(), int(row["id"])))
                count += 1
                if state == "sent":
                    all_sent.append(row["item_no"])
                elif state == "partial":
                    part_sent.append(row["item_no"])
            conn.commit()
            return jsonify(ok=True, status="markets", count=count, queue=queue_sent_sync(conn, x_user, all_sent, part_sent))
        if status == "done":
            sets, vals = "market_status='전송완료', sent=1, send_state='sent', send_note='', market_notes='', send_markets='', sent_at=?", [now()]
        elif status == "failed":
            # 이미 간 마켓이 있으면 «전부 실패»가 아니다 — 다음에도 안 간 마켓만 다시 보낸다
            sets, vals = "send_state=CASE WHEN sent_markets LIKE '%: true%' THEN 'partial' ELSE 'failed' END, market_notes='', send_note=?", [_no_private(data.get("note"))[:120].strip()]
        else:
            if _send_now(conn, x_user):
                return jsonify(ok=False, code="PRECISE_SENDING", error="정밀 상품을 보내는 중이에요 — 끝난 다음에 보내세요."), 409
            send_batch_open(conn, x_user)
            sets, vals = "send_state='sending', send_note=''", []
            biz, why = send_biz(conn, x_user)
            if biz is not None:
                where += " AND biz_id=?"
                args.append(biz)
            where += " AND (sent=0 OR send_state='queued')"
        cur = conn.execute("UPDATE curation_logs SET %s, send_act_at=?, updated_at=? WHERE %s" % (sets, where), vals + [now(), now()] + args)
        conn.commit()
        if status != "done":
            send_state_sync(conn, x_user)
            return jsonify(ok=True, status=status, count=cur.rowcount)
        all_sent = [r["item_no"] for r in conn.execute("SELECT item_no FROM curation_logs WHERE " + where, args).fetchall()]
        return jsonify(ok=True, status=status, count=cur.rowcount, queue=queue_sent_sync(conn, x_user, all_sent))
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 재생성 요청 큐 — 전후 비교 [재생성] → POST api/curation/regen 으로 쌓고, 링크는 고정 문구
# «냥아모: 재생성 요청 처리해 줘» 하나. 피클은 GET api/curation/regen 으로 읽어 그 상품의 그 단계만
# 다시 하고(guides/speedgo-curation-rules.md §6.2) ack 로 지운다. 같은 상품·단계는 한 줄로 합친다.
# --------------------------------------------------------------------------
REGEN_PARTS = {"name": "상품명", "image": "대표이미지", "banner": "상단 배너", "thumb": "대표이미지 추가 상품 다시 얹기", "all": "상품명·대표이미지·상단 배너 전체"}
GIFT_REDO_PARTS = ("banner", "thumb")     # 추가 상품이 바뀌면 둘 다 — 다 끝나야 전송 보류가 풀린다
REGEN_MAX = 50              # 사람당 쌓아 두는 요청 상한


def regen_view(row):
    return {"id": int(row["id"]), "biz_id": row["biz_id"], "item_no": row["item_no"], "part": row["part"],
            "part_label": REGEN_PARTS.get(row["part"], row["part"]), "created_at": int(row["created_at"] or 0)}


@app.post("/api/curation/regen")
def curation_regen_add():
    """{id 또는 item_no(+biz_id), part} — 가공 기록이 있는 상품만 받는다."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, via_token = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        part = _text(data.get("part"), 12).strip()
        item_id, item_no = _int_or_none(data.get("id")), _item_no(data.get("item_no"))
        if part not in REGEN_PARTS or not (item_id or item_no):
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="id 또는 item_no 와 part(name · image · banner · thumb · all)가 필요합니다."), 400
        if not via_token and not rate_ok(conn, x_user, "curation_regen", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        if item_id:
            row = conn.execute("SELECT biz_id, item_no FROM curation_logs WHERE x_user=? AND id=?",
                               (x_user, item_id)).fetchone()
        else:
            biz_id = _text(data.get("biz_id"), 64).strip()
            row = conn.execute("SELECT biz_id, item_no FROM curation_logs WHERE x_user=? AND item_no=?"
                               + (" AND biz_id=?" if biz_id else "") + " ORDER BY updated_at DESC LIMIT 1",
                               [x_user, item_no] + ([biz_id] if biz_id else [])).fetchone()
        if row is None:
            return jsonify(ok=False, code="NOT_FOUND", error="그 가공 기록을 찾지 못했습니다."), 404
        key = (x_user, row["biz_id"], row["item_no"], part)
        found = conn.execute("SELECT * FROM curation_regen WHERE x_user=? AND biz_id=? AND item_no=? AND part=?",
                             key).fetchone()
        if found is None:
            count = conn.execute("SELECT COUNT(*) AS n FROM curation_regen WHERE x_user=?", (x_user,)).fetchone()["n"]
            if count >= REGEN_MAX:
                return jsonify(ok=False, code="QUEUE_FULL",
                               error="재생성 요청이 %d건 쌓여 있어요. 피클이 처리한 뒤 다시 눌러 주세요." % REGEN_MAX), 409
            cur = conn.execute("INSERT INTO curation_regen(x_user, biz_id, item_no, part, created_at) VALUES(?,?,?,?,?)",
                               key + (now(),))
            conn.commit()
            found = conn.execute("SELECT * FROM curation_regen WHERE id=?", (cur.lastrowid,)).fetchone()
        pending = conn.execute("SELECT COUNT(*) AS n FROM curation_regen WHERE x_user=?", (x_user,)).fetchone()["n"]
        return jsonify(ok=True, request=regen_view(found), pending=pending)
    finally:
        conn.close()


@app.get("/api/curation/regen")
def curation_regen_list():
    """쌓인 재생성 요청(오래된 것부터) — 피클이 읽어 처리한다."""
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        rows = conn.execute("SELECT * FROM curation_regen WHERE x_user=? ORDER BY created_at, id LIMIT ?",
                            (x_user, REGEN_MAX)).fetchall()
        return jsonify(ok=True, count=len(rows), items=[regen_view(r) for r in rows])
    finally:
        conn.close()


@app.post("/api/curation/regen/ack")
def curation_regen_ack():
    """{ids:[…]} — 처리한 요청을 지운다(done)."""
    data = request.get_json(silent=True) or {}
    if not isinstance(data, dict):
        return jsonify(ok=False, code="BAD_REQUEST", error="보낸 내용을 읽지 못했습니다."), 400
    conn = db()
    try:
        x_user, _ = curation_writer(conn)
        if not x_user:
            return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 401
        ids = _delete_ids(data.get("ids"), REGEN_MAX)
        if not ids:
            return jsonify(ok=False, code="BAD_REQUEST", error="ids 가 필요합니다."), 400
        marks = ", ".join("?" for _ in ids)
        cur = conn.execute("DELETE FROM curation_regen WHERE x_user=? AND id IN (%s)" % marks, [x_user] + ids)
        conn.execute("UPDATE curation_logs SET banner_wait=0 WHERE x_user=? AND banner_wait=1 AND (biz_id, item_no) NOT IN"
                     " (SELECT biz_id, item_no FROM curation_regen WHERE x_user=? AND part IN (?,?))", (x_user, x_user) + GIFT_REDO_PARTS)
        conn.commit()
        left = conn.execute("SELECT COUNT(*) AS n FROM curation_regen WHERE x_user=?", (x_user,)).fetchone()["n"]
        return jsonify(ok=True, done=cur.rowcount, pending=left)
    finally:
        conn.close()
