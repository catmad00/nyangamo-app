# nyangamo_hub.py — 냥아모 백엔드 조각(2차: 사업자·도매매 소싱·베스트100·대기열·작업 현황·대기열 조작·썸네일 프록시). app.py 가 순서대로 같은 이름공간에 읽어 들인다 — 따로 import 하지 않는다.
# (피클 미니앱 업로드가 파일당 약 256KB 라 기능별로 나눈다.)

# ==========================================================================
# 2차 — 사업자 · 도매매 키워드 소싱 · 자동 발주 설정 · 사은품 규칙
#
# 계약: biz_list · domea_sourcing · supplier_quick_add ·
# supplier_queue_list · order_owner · order_settings · gift_supplier_* · gift_pick ·
# gift_pick_clear. 서버가 아직 이 기능을 안 올렸으면(features false 또는
# UNKNOWN_ACTION/404) 크래시 없이 {ok:false, feature_pending:true} 로 답한다.
# order_verify · order_report · gift_order 는 예약 실행(피클 AI)이 직접 부르는 몫이라
# 미니앱 라우트를 두지 않는다(계약서에만 기록).
# ==========================================================================
SOURCING_SIZE = 20          # domea_sourcing 은 20개 단위
DOMEME_ID_RE = re.compile(r"^[A-Za-z0-9._@-]{2,64}$")
BIZ_TTL = 300               # 사업자 목록
SOURCING_TTL = 300          # 도매매 검색 결과(서버도 5분 캐시)
GIFT_TTL = 60               # 공급사 사은품 목록
GIFT_CAND_TTL = 600         # 공급사별 사은품 후보(세트 하나가 같이 쓴다)
GIFT_PROMPT_MAX, GIFT_PROMPT_NAME = 40, 24    # AI 에 넘기는 후보 줄 수 · 이름 글자 수
GIFT_SUPPLIERS_MAX = 200         # 사업자당 공급사 사은품 상한(서버와 같음)
QUICK_ADD_PER_MIN = 10      # supplier_quick_add 분당 상한(계약)

PENDING_CODES = {"UNKNOWN_ACTION", "BAD_ACTION", "NOT_IMPLEMENTED", "FEATURE_DISABLED",
                 "ENDPOINT_MISSING", "ACTION_NOT_FOUND", "NOT_FOUND", "UNSUPPORTED_ACTION"}

# 오류에 딸려 오는 숫자 — 402 포인트 부족(필요·보유) · 402 세트권 부족(필요 개수·남은 장·개수) · 409 블록 상품 수 · 늦은 보고 반영 수
ERROR_NUMBERS = ("need", "have", "need_items", "free_sets", "free_items", "items", "applied")

ERROR_STATUS = {
    "FORBIDDEN_BIZ": 403, "BIZ_NOT_FOUND": 403,
    # 2차 최종 계약: 앱에서 올리기·자동 켜기는 웹 전용 → 403 WEB_ONLY
    "WEB_ONLY": 403,
    "DUPLICATE": 409, "DAILY_CAP": 409, "DOMEGGOOK_KEY_REQUIRED": 409,
    # 대기열 조작: 순서·칸이 그사이 바뀜 / 다른 PC 작업 중 / 그 항목 없음
    "CONFLICT": 409, "CELL_ACTIVE": 409, "NOT_ENABLED": 409, "NOT_FOUND": 404,
    "BAD_INPUT": 400, "BAD_MARKET": 400, "BAD_RECEIVER": 400,
    "RATE_LIMITED": 429, "TOO_MANY_REQUESTS": 429,
    # 도매매 베스트100 · 공급사 상품
    "DOMEME_UNAVAILABLE": 503,
    "BAD_REQUEST": 400, "BAD_VERSION": 400, "INVALID_PARAM": 400,
    "CAPS_REQUIRED": 400, "GIFT_RULE_LIMIT": 409, "RULE_EXISTS": 409,
    # 공급사 사은품(gift_supplier_*) — 사은품 상품 품절·못 씀 / 도매매 읽기 실패 / 사업자당 상한
    "GIFT_GONE": 409, "GIFT_UNUSABLE": 409, "GIFT_RULES_FULL": 409, "ITEM_READ_FAILED": 502,
}

# 서버 코드별 화면 문구(서버 한 줄보다 사용자가 바로 할 일을 먼저)
SECOND_MESSAGES = {
    "WEB_ONLY": "앱에서는 낮추기만 됩니다. 완전 자동 켜기·하루 상한 올리기·발주 주체 변경은 "
                "냥허브 웹 주문허브 → 사업자 ⋯ 메뉴에서 해 주세요.",
    "DAILY_CAP": "오늘 발주 상한을 넘었습니다. 내일 이어서 하거나 냥허브 웹에서 상한을 확인해 주세요.",
    "DUPLICATE": "이미 발주된 주문입니다.",
    "CELL_ACTIVE": "다른 PC에서 이 칸을 작업 중입니다. 그쪽이 끝난 뒤 다시 시도해 주세요.",
    "CONFLICT": "목록이 그사이 바뀌었습니다. 새로 고친 뒤 다시 시도해 주세요.",
    "NOT_FOUND": "대기열에서 그 항목을 찾지 못했습니다. 목록을 새로 고쳐 주세요.",
    "NOT_ENABLED": "이 계정은 칸 방식이 아니라 칸 조작을 쓸 수 없습니다.",
}

FEATURE_WAIT = {
    "queue_edit": "냥허브 대기열 조작은 서버 배포 대기 중입니다. 배포되면 여기서 바로 바꿀 수 있습니다.",
    "businesses": "사업자 연동(2차)은 서버 배포 대기 중입니다. 배포되면 이 화면이 바로 열립니다.",
    "sourcing": "도매매 키워드 소싱(2차)은 서버 배포 대기 중입니다. 배포되면 여기서 바로 찾을 수 있습니다.",
    "orders": "자동 발주 설정(2차)은 서버 배포 대기 중입니다.",
    "gift_supplier": "공급사 사은품은 서버 배포 대기 중입니다. 배포되면 여기서 바로 정할 수 있습니다.",
}

# 응답에 절대 싣지 않는 키(본문·자격증명 계열)
SECRET_KEYS = ("content", "content_preview", "body", "prompt_text", "text",
               "password", "passwd", "pw", "cred_enc", "token", "secret",
               "api_key", "domeme_pw", "order_key")


def _int_or_none(value):
    num = _num(value)
    if num is None:
        return None
    try:
        return int(num)
    except (TypeError, ValueError):
        return None


def generic_view(obj, max_keys=30, str_limit=200):
    """서버가 돌려준 사업자/공급사/대기열 요약을 스칼라 값만 남겨 안전하게 옮긴다.

    중첩 값은 버린다 — 본문·자격증명이 섞여 나가지 않게 하는 마지막 방어선.
    """
    if not isinstance(obj, dict):
        return {}
    out = {}
    for key, value in obj.items():
        name = str(key)
        if name.lower() in SECRET_KEYS:
            continue
        if len(out) >= max_keys:
            break
        if isinstance(value, bool) or value is None:
            out[name] = value
        elif isinstance(value, (int, float)):
            out[name] = value
        elif isinstance(value, str):
            out[name] = _text(value, str_limit)
    return out


QUEUE_COUNT_KEYS = ("pending", "running", "failed", "done", "total", "skipped", "blocked")
QUEUE_AGE_KINDS = ("day", "week", "old", "none")      # 경과 배지 4색(하루·일주일·오래·기록 없음)
QUEUE_LOOKS = ("done", "run", "stop", "fail", "wait", "stale")   # 칸 네모 6색

# 대기열 응답에 남기는 필드(응답 한도 192KB — 계약 §12).
# 화면이 읽지 않는 값(도매매 id·수집 시각·가격대·정렬 보조)은 아예 내리지 않는다.
# `last_error` 는 내리지 않는다 — 화면은 «지금 오류»(`error_now`)만 쓴다.
# 옛 오류가 계속 남아 있으면 «이미 끝난 429» 가 지금 오류처럼 보인다. 그만큼 응답도 가벼워진다.
QUEUE_TEXT_KEYS = ("item_no", "supplier_id", "supplier_name", "business_name", "title", "item_title",
                   "kind", "status", "last_sent_at", "last_completed_at", "last_run_at", "last_done_at")
QUEUE_TEXT_LIMIT = {"supplier_name": 80, "title": 80, "item_title": 80, "business_name": 40}
QUEUE_ERROR_LIMIT = 300                     # 지금 오류 원문 — 화면은 1줄로 접고 눌렀을 때 전문을 보여 준다
QUEUE_NUM_KEYS = ("total_count", "done_count", "next_set_no", "cell_done", "fetch_wait", "sort_order",
                  "round", "stopped_cells")
# 목록 받기 전 — 칸이 아직 없고 «앞으로 생길 칸별 상품 수»만 온다.
# 화면은 그 개수만큼 점선 빈 칸을 그리고, 누르면 «블록 #i · 약 n개 · 목록 받기 전» 을 안내한다.
QUEUE_INT_LIST_KEYS = ("expected_cells",)
QUEUE_CELL_MAX = 200                       # 항목 하나에 그릴 칸 수 상한
QUEUE_PAGE_MAX = 200                       # 한 번에 넘기는 항목 수 상한(예전 «60건 컷» 계약)
QUEUE_RESPONSE_BUDGET = 140 * 1024         # 한 장 JSON 목표 — 플랫폼 한도 192KB 안쪽 여유


def _blank(value):
    """응답에서 키째 지울 값 — None·""·False. 숫자 0 과 빈 배열·빈 dict 는 살린다.

    화면은 어차피 falsy 를 «없음» 으로 읽으므로 같은 뜻이고, JSON 만 가벼워진다.
    단 `version: 0` 처럼 0 이 뜻을 갖는 값은 지우면 안 된다(초기화 요청에 그대로 되돌려 준다).
    """
    if value is None:
        return True
    if isinstance(value, bool):
        return value is False
    return isinstance(value, str) and value == ""


def _slim(out):
    """빈 값을 키째 지운다(위 _blank 참고)."""
    return {k: v for k, v in out.items() if not _blank(v)}


def _scalar(value, limit=80):
    """숫자는 숫자로, 글자는 잘라서. 중첩·불리언·빈 값은 None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip()
        return _text(text, limit) if text else None
    return None


def _id_value(value):
    """항목·칸 id — 숫자면 숫자로, 아니면 짧은 글자로(둘 다 서버가 쓰는 형태)."""
    num = _int_or_none(value)
    if num is not None:
        return num
    text = _text(value, 64).strip()
    return text or None


def _counts_view(raw, limit=12):
    """상태별 개수 dict → 숫자만 평평하게(화면이 «대기 N개»를 그릴 수 있게)."""
    if not isinstance(raw, dict):
        return None
    clean = {}
    for key, value in raw.items():
        name = _text(key, 20).strip().lower()
        if not name or name in SECRET_KEYS or len(clean) >= limit:
            continue
        num = _int_or_none(value)
        if num is not None:
            clean[name] = num
    return clean


def age_view(age):
    """경과 배지 — {at, what, hours, text, fresh}. fresh 는 day|week|old|none 만 남긴다."""
    if not isinstance(age, dict):
        return None
    fresh = _text(age.get("fresh"), 8).strip().lower()
    if fresh not in QUEUE_AGE_KINDS:
        fresh = ""
    return {
        "at": _text(age.get("at"), 32) or None,
        "what": _text(age.get("what"), 40) or None,
        "hours": _num(age.get("hours")),
        "text": _text(age.get("text"), 40),
        "fresh": fresh,
    }


def cell_view(cell, tip_limit=200):
    """대기열 칸 하나 — 웹 공급사 대기열과 같은 look 6값만 인정한다.

    화면이 실제로 쓰는 값만 내리고(계약 §12), 빈 값은 키째 지운다 — 192KB 응답 한도 안에서
    대기열이 100개 넘게 늘어도 버틸 수 있게. `owner`(PC 표시 이름)·`heartbeat_at` 은 상세에서
    빼기로 한 값이라 보내지 않는다.
    id 가 None 이면 아직 서버 행이 없는 대기 칸(초기화·시작점을 걸 수 없다) — null 이어도 남긴다.
    version 은 0 이라도 그대로 되돌려 준다(초기화 요청에 그대로 쓰는 값).
    """
    if not isinstance(cell, dict):
        return None
    look = _text(cell.get("look"), 8).strip().lower()
    if look not in QUEUE_LOOKS:
        look = ""
    out = {
        "no": _int_or_none(cell.get("no")),
        "start": _int_or_none(cell.get("start")),
        "n": _int_or_none(cell.get("n")),
        "status": _text(cell.get("status"), 20),
        "look": look,
        "word": _text(cell.get("word"), 40),
        "tip": _text(cell.get("tip"), tip_limit),
        "stop_reason": _text(cell.get("stop_reason"), 200),
        "owner_id": _text(cell.get("owner_id"), 80),      # reset 에 쓰는 주인 pc_id(없으면 보낸다 X)
        "sent": _int_or_none(cell.get("sent")),
        "stale": True if cell.get("stale") else None,
        "last_sent_at": _text(cell.get("last_sent_at"), 32),
        "redo_first": True if cell.get("redo_first") else None,      # [이 칸 다시 가공] — 다음 세트가 먼저 받는다
    }
    version = _int_or_none(cell.get("version"))
    if version is not None:
        out["version"] = version
    out = _slim(out)
    out["id"] = _id_value(cell.get("id"))          # null 이어도 남긴다 — «아직 서버 행 없음»
    return out


def start_view(start):
    """시작점 — {queue_id, cell_id, at} 또는 None(설정 안 됨)."""
    if not isinstance(start, dict):
        return None
    queue_id = _id_value(start.get("queue_id"))
    if queue_id is None:
        return None
    return {
        "queue_id": queue_id,
        "cell_id": _id_value(start.get("cell_id")),
        "at": _text(start.get("at"), 32) or None,
    }


def supplier_summary_view(raw, fallback=None):
    """공급사 요약 — {avg_price, item_count, ship_days, bundle, grade}. 값이 없으면 None.

    bundle 은 y/n 글자와 불리언을 모두 받는다(불리언이면 그대로 뜻이 통한다).
    fallback 은 항목 최상위에 같은 이름이 흩어져 내려온 경우(옛 응답).
    """
    if not isinstance(raw, dict):
        raw = {}
    if not raw and isinstance(fallback, dict):
        raw = fallback
    out = {}
    price = _num(raw.get("avg_price"))
    if price is not None:
        out["avg_price"] = price
    count = _int_or_none(raw.get("item_count"))
    if count is not None:
        out["item_count"] = count
    days = _days_num(raw.get("ship_days"))
    if days is not None:
        out["ship_days"] = days
    if "bundle" in raw:
        value = raw.get("bundle")
        if isinstance(value, bool):
            out["bundle"] = value
        else:
            text = _text(value, 20).strip()
            low = text.lower()
            if low in ("y", "yes", "true", "1", "가능", "묶음"):
                out["bundle"] = True
            elif low in ("n", "no", "false", "0", "불가", "없음"):
                out["bundle"] = False
            elif low in ("c", "cond", "conditional", "조건", "조건부"):
                out["bundle"] = "c"          # 조건부 — 불가로 접지 않는다(fed2a7a2)
            elif text:
                out["bundle"] = text
    grade = _text(raw.get("grade"), 12).strip()
    if grade:
        out["grade"] = grade
    return out or None


# ---------- 미등록 공급사 미리보기 ----------
# `sourcing_best100` 이 서버 DB 에 없는 공급사도 보여 주려고 각 줄에 두 가지를 더 싣는다.
#   seller_preview {avg_price, item_count, ship_days, bundle, grade} — 그 공급사 상품을 훑어 만든 요약
#   item_seller    {ship_days, bundle, grade}                     — 그 상품 하나만 보고 읽은 값
# 그리고 최상위에 seller_pending(아직 수집 중인 공급사 수)이 온다 — 0 이 될 때까지 화면이 다시 묻는다.
# bundle 은 `y`(가능)/`n`(불가)/`c`(조건부) 세 글자로 접어 둔다. `c` 를 불가로 뭉개면 판단이 틀어진다.
BUNDLE_CODE_TEXT = {
    "y": ("y", "yes", "true", "1", "가능", "묶음", "묶음가능"),
    "n": ("n", "no", "false", "0", "불가", "없음", "묶음불가"),
    "c": ("c", "cond", "conditional", "조건", "조건부", "묶음조건부"),
}


def bundle_code(value):
    """묶음배송 — y(가능)·n(불가)·c(조건부). 모르는 값·빈 값은 None(칩을 생략한다)."""
    if isinstance(value, bool):
        return "y" if value else "n"
    text = _text(value, 20).strip().lower()
    if not text:
        return None
    for code, words in BUNDLE_CODE_TEXT.items():
        if text in words:
            return code
    return None


def seller_bits_view(raw):
    """출고일·묶음·등급 — `item_seller` 정규화. 값이 하나도 없으면 None(null).

    ship_days 는 `_days_num` 으로 소수(0.2·0.4)를 살린다. grade 는 숫자 1 을 «1» 글자로 맞춘다
    (supplier_summary 와 같은 모양 — 화면이 ⭐ 뒤에 그대로 붙인다).
    """
    if not isinstance(raw, dict):
        return None
    out = {}
    days = _days_num(raw.get("ship_days"))
    if days is not None:
        out["ship_days"] = days
    bundle = bundle_code(raw.get("bundle"))
    if bundle:
        out["bundle"] = bundle
    grade = _text(raw.get("grade"), 12).strip()
    if grade:
        out["grade"] = grade
    return out or None


def seller_preview_view(raw):
    """미등록 공급사 미리보기 — `seller_bits_view` + 평균단가·상품수. 값이 없으면 None(null).

    값 `0` 은 «모름» 이라 그대로 내려 보내고 화면이 칩을 생략한다(수를 지어내지 않는다).
    """
    if not isinstance(raw, dict):
        return None
    out = seller_bits_view(raw) or {}
    price = _num(raw.get("avg_price"))
    if price is not None:
        out["avg_price"] = price
    count = _int_or_none(raw.get("item_count"))
    if count is not None:
        out["item_count"] = count
    return out or None


def _int_list(value, limit=QUEUE_CELL_MAX):
    """정수 배열 — 숫자만 골라 앞에서부터(그 밖의 값·중첩은 버린다).

    자리 번호가 뜻을 갖는 배열이라 빈 값을 지우지 않고 0 으로 둔다(칸 번호가 밀리지 않게).
    """
    if not isinstance(value, list):
        return []
    out = []
    for one in value[:limit]:
        num = _int_or_none(one)
        out.append(num if num is not None else 0)
    return out


def error_now_text(value, limit=QUEUE_ERROR_LIMIT):
    """지금 오류 — 글자만 받고(중첩·불리언은 버린다) 한 줄로 접어 자른다.

    남는 오류가 없으면 빈 값(화면은 그때 오류 줄 자체를 그리지 않는다).
    """
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def queue_view(item, tip_limit=200):
    """대기열 줄 — 화면이 실제로 쓰는 값만 남긴다(응답 경량화).

    state_counts·cell_counts 는 중첩 dict 라 숫자만 골라 평평하게.
    age·cells 는 경과 배지와 네모 칸 줄(조작 계약)에 쓰는 값이다.
    화면이 읽지 않는 필드(정렬 보조·수집 시각·도매매 id·가격대·옛 `last_error` 등)와 빈 값은 키째 지운다.
    `error_now`만 남긴다 — 화면은 «지금 오류»만 그리고, 없다고 그 줄을 그리지 않는다.
    supplier_summary 는 중첩으로만 보낸다 — 같은 값을 항목 최상위에 또 싣지 않는다.
    """
    if not isinstance(item, dict):
        return generic_view(item)
    out = {}
    for key in QUEUE_TEXT_KEYS:
        out[key] = _text(item.get(key), QUEUE_TEXT_LIMIT.get(key, 80))
    out["error_now"] = error_now_text(item.get("error_now"))      # 빈 값이면 아래 _slim 이 키째 지운다
    for key in QUEUE_INT_LIST_KEYS:
        values = _int_list(item.get(key))
        if values:
            out[key] = values
    for key in QUEUE_NUM_KEYS:
        out[key] = _int_or_none(item.get(key))
    state_counts = _counts_view(item.get("state_counts"))
    if state_counts:
        out["state_counts"] = state_counts
    cells = []
    for cell in (item.get("cells") if isinstance(item.get("cells"), list) else [])[:QUEUE_CELL_MAX]:
        one = cell_view(cell, tip_limit=tip_limit)
        if one is not None:
            cells.append(one)
    out["cells"] = cells                       # 빈 배열도 남긴다(화면이 «안 왔다»와 구분한다)
    out["cell_counts"] = _counts_view(item.get("cell_counts")) or {}
    summary = supplier_summary_view(item.get("supplier_summary"), item)
    if summary:
        out["supplier_summary"] = summary
    out = _slim(out)
    # 화면이 «없음»을 알아야 하는 값은 지우지 않는다(없으면 같은 뜻이지만 계약이 흔들린다)
    out["id"] = _id_value(item.get("id"))
    out["position"] = _int_or_none(item.get("position"))
    out["age"] = age_view(item.get("age"))
    out.setdefault("cells", [])
    out.setdefault("cell_counts", {})
    out["cell_total"] = _int_or_none(item.get("cell_total"))
    if "finished" in item:                       # 이 키가 곧 «새 서버» 표시 — 거짓도 남긴다(다시 켜기·멈춘 칸 다시 하기를 보일지)
        out["finished"] = bool(item["finished"])
    return out


def next_cell_no(item, start):
    """다음에 실제로 받을 칸 번호(없으면 None) — 다시 가공 우선 칸 → 시작점 칸부터 첫 대기 칸.

    시작점 값은 «여기부터»일 뿐이라 이미 끝난 칸일 수 있다. 서버처럼 시작점 위로는 돌아가지 않는다.
    """
    cells = [c for c in (item.get("cells") if isinstance(item.get("cells"), list) else []) if isinstance(c, dict)]
    waits = [i for i, c in enumerate(cells) if _cell_look_of(c) == "wait"]
    first = next((i for i in waits if cells[i].get("redo_first")), None)
    if first is None:
        begin = 0
        if start and start.get("cell_id") is not None and str(start["queue_id"]) == str(_id_value(item.get("id"))):
            begin = next((i for i, c in enumerate(cells) if str(_id_value(c.get("id"))) == str(start["cell_id"])), 0)
        first = next((i for i in waits if i >= begin), None)
    return None if first is None else (_int_or_none(cells[first].get("no")) or first + 1)


def queue_edit_enabled(conn, res):
    """이 응답의 queue_edit — 서버가 불 값을 우선하고, 없으면 health 기능 플래그를 본다."""
    flag = res.get("queue_edit") if isinstance(res, dict) else None
    if isinstance(flag, bool):
        return flag
    return feature_state(conn, ("queue_edit",)) is True


def _json_bytes(value):
    """화면으로 나가는 바이트 수 — jsonify 와 같은 모양(UTF-8·구분자 군더더기 없이)으로 잰다."""
    try:
        return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    except (TypeError, ValueError):
        return 0


def _shrink_item(item, budget):
    """한 줄이 혼자 예산을 넘을 때(칸이 수백 개) — 칸을 줄이고 표시를 남긴다.

    id·position·status·age 같은 줄 정보는 그대로 두고 cells 만 반으로 줄여 가며 맞춘다.
    """
    cells = item.get("cells") if isinstance(item.get("cells"), list) else []
    keep = len(cells)
    while cells and keep > 0 and _json_bytes(item) > budget:
        keep = keep // 2
        item = dict(item, cells=cells[:keep], cells_cut=True)
    return item


def queue_page(queue, offset=0, limit=None, budget=QUEUE_RESPONSE_BUDGET):
    """목록을 예산 안으로 나눈다 — 42건은 한 장에, 100건 넘게 늘어도 192KB 를 넘지 않게.

    돌려주는 것: (이번 장, has_more). 합계·개수는 전체 그대로다(화면은 «더»를 이어 받는다).
    """
    if queue is None:
        return None, False
    out, used, has_more = [], 0, False
    for item in queue[max(0, offset):]:
        if limit is not None and len(out) >= limit:
            has_more = True
            break
        size = _json_bytes(item)
        if not out and size > budget:               # 칸이 비정상적으로 많은 한 줄
            item = _shrink_item(item, budget)
            size = _json_bytes(item)
        if out and used + size > budget:
            has_more = True
            break
        out.append(item)
        used += size
    return out, has_more


def queue_payload(conn, res, offset=0, limit=None):
    """supplier_queue_list(또는 쓰기 액션의 같은 모양) → 화면이 쓰는 한 덩어리.

    queue 가 응답에 아예 없으면 None 으로 둔다 — «비었다»와 «안 왔다»를 화면이 구분해야
    (쓰기 성공 뒤 재조회 없이 목록을 지워 버리는 일이 없다).
    응답이 예산(140KB)을 넘을 것 같으면 `has_more`·`next_offset` 을 실어 나눠 보낸다 —
    화면은 그 값으로 다음 장을 이어 받아 목록을 끝까지 그린다.
    """
    raw = res.get("queue") if isinstance(res.get("queue"), list) else None
    if raw is None and isinstance(res.get("items"), list):
        raw = res.get("items")
    queue, start = None, start_view(res.get("start"))
    if raw is not None:
        queue = [dict(queue_view(r), next_no=next_cell_no(r, start)) for r in raw[:QUEUE_PAGE_MAX] if isinstance(r, dict)]
    total = _int_or_none(res.get("total"))
    if total is None and queue is not None:
        total = len(queue)
    page, has_more = queue_page(queue, offset, limit)
    out = {
        "queue": page,
        "total": total,
        "now": _text(res.get("now"), 32) or None,
        "cell_mode": bool(res.get("cell_mode")),
        "start": start,
        "queue_edit": queue_edit_enabled(conn, res),
    }
    if has_more:
        out["has_more"] = True
        out["next_offset"] = max(0, offset) + len(page or [])
        out["returned"] = len(page or [])
    return out


# ---------- 기능 플래그(2차) ----------
def feature_state(conn, names, stale_ok=False):
    """2차 기능이 켜져 있나. True / False(명시적으로 꺼짐) / None(모름 → 한 번 불러 본다)."""
    health = health_state(conn, stale_ok=stale_ok)
    feats = health.get("features") if isinstance(health.get("features"), dict) else {}
    for name in names:
        row = conn.execute("SELECT ready FROM feat2 WHERE feature=?", (name,)).fetchone()
        if row is not None and int(row["ready"] or 0) == 1:
            return True
    known = [name for name in names if name in feats]
    if any(bool(feats[name]) for name in known):
        return True
    if known:
        return False
    return None


def mark_feature(conn, names, ready):
    name = names[0]
    conn.execute("INSERT OR REPLACE INTO feat2(feature, ready, checked_at) VALUES(?,?,?)",
                 (name, 1 if ready else 0, now()))
    conn.commit()


def effective_features(conn, stale_ok=False):
    """health 의 features + 이 기기에서 실제로 확인된 2차 기능(한 번이라도 성공한 것)."""
    health = health_state(conn, stale_ok=stale_ok)
    out = dict(DEFAULT_FEATURES)
    raw = health.get("features") if isinstance(health.get("features"), dict) else {}
    for key, value in raw.items():
        out[_text(key, 32)] = bool(value)
    for row in conn.execute("SELECT feature, ready FROM feat2"):
        if int(row["ready"] or 0) == 1:
            out[row["feature"]] = True
    return out


KEY_NEEDED = "DOMEGGOOK_KEY_REQUIRED"
KEY_REGISTER_URL = "https://catmad.kr/mypage.php#connections"      # 키를 넣는 곳 — 냥허브 마이페이지 «연결»
KEY_ISSUE_RE = re.compile(r"^https://(?:[a-z0-9-]+\.)*domeggook\.com/[^\s\"'<>]*$")


def key_notice_view(res):
    """응답의 도매꾹 키 등록 안내(계약 §29.4) — 문구는 서버 것 그대로, 아는 칸만. 모양이 아니면 None(옛 서버). bad = 키가 있지만 도매꾹이 받지 않는다."""
    raw = res.get("notice")
    if not isinstance(raw, dict) or not _label(raw.get("title")):
        return None
    url, day = _text(raw.get("issue_url"), 300).strip(), _label(raw.get("from"), 10)
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    return {"title": _label(raw["title"]), "issue_url": url if KEY_ISSUE_RE.match(url) else "",
            "steps": [s for s in (_label(x, 300) for x in steps[:8]) if s], "note": _label(raw.get("note"), 400),
            "required": raw.get("required") is True, "from": day if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) else "",
            "register_url": KEY_REGISTER_URL, **({"bad": True} if res.get("key_state") == "invalid" else {})}


def second_call(conn, x_user, names, action, payload=None, deadline=None,
                not_found_is_pending=True, read_timeout=None):
    """2차 액션 호출. {ok, res} / {ok:False, feature_pending, ...} / {ok:False, code, ...}.

    not_found_is_pending=False 는 대기열 조작처럼 서버가 «그 항목 없음»(404 NOT_FOUND)을
    뜻으로 돌려주는 액션에 쓴다(그때는 배포 대기로 바꾸지 않고 404 그대로 전한다).
    """
    state = feature_state(conn, names)
    if state is False:
        return {"ok": False, "feature_pending": True, "code": "FEATURE_PENDING",
                "error": FEATURE_WAIT.get(names[0], "서버 배포 대기 중입니다.")}
    row = get_user(conn, x_user)
    if row is None or not row["app_token"]:
        return {"ok": False, "code": "NOT_CONNECTED",
                "error": "먼저 catmad.kr 계정을 연결해 주세요."}
    health = health_state(conn)
    if not health.get("server_deployed"):
        return {"ok": False, "feature_pending": True, "code": "SERVER_NOT_DEPLOYED",
                "error": FEATURE_WAIT.get(names[0], "서버 배포 대기 중입니다.")}
    res = upstream(action, payload or {}, token=row["app_token"],
                   deadline=deadline or (time.time() + REQ_BUDGET), read_timeout=read_timeout)
    if res.get("success"):
        mark_feature(conn, names, True)
        return {"ok": True, "res": res}
    code = str(res.get("code") or "")
    pending = (res.get("_http") == 404 and not code.endswith("_NOT_FOUND")) or code in PENDING_CODES
    if pending and code == "NOT_FOUND" and not not_found_is_pending and res.get("_http") != 404:
        pending = False              # 서버가 살아 있는데 «그 항목이 없다»고 답한 것
    if pending:
        mark_feature(conn, names, False)
        return {"ok": False, "feature_pending": True,
                "code": code or "FEATURE_PENDING",
                "error": FEATURE_WAIT.get(names[0], "서버 배포 대기 중입니다.")}
    if note_auth_failure(conn, x_user, res):
        return {"ok": False, "code": "NOT_CONNECTED",
                "error": "로그인이 만료되었습니다. 다시 연결해 주세요."}
    message = SECOND_MESSAGES.get(code) or prompt_error_text(res)
    return {"ok": False, "code": code or "UPSTREAM_ERROR",
            "error": message,
            "why": _label(res.get("why")) or None,         # 사은품 못 씀(409) 같은 사유 한 줄
            "server_error": _text(res.get("error") or "", 200) or None,
            **{k: res[k] for k in ERROR_NUMBERS if isinstance(res.get(k), (int, float))},
            "notice": key_notice_view(res) if code == KEY_NEEDED else None,
            "retryable": code in ("NETWORK_ERROR", "BAD_RESPONSE")}


def second_fail(message):
    """second_call 의 실패를 페이지가 읽을 수 있는 응답으로."""
    if message.get("feature_pending"):
        return jsonify(ok=False, feature_pending=True,
                       code=message.get("code") or "FEATURE_PENDING",
                       error=message.get("error")), 200
    code = str(message.get("code") or "UPSTREAM_ERROR")
    status = ERROR_STATUS.get(code, 401 if code == "NOT_CONNECTED" else 502)
    body = dict(ok=False, code=code, error=message.get("error"),
                retryable=bool(message.get("retryable")))
    for key in ("why", "notice"):
        if message.get(key):
            body[key] = message[key]
    for key in ERROR_NUMBERS:
        if message.get(key) is not None:
            body[key] = message[key]
    if code == "NOT_CONNECTED":
        body["connected"] = False
    return jsonify(body), status


def rate_ok(conn, x_user, action, limit, window=60):
    ts = now()
    row = conn.execute(
        "SELECT window_start, count FROM rate_limit WHERE x_user=? AND action=?",
        (x_user, action)).fetchone()
    if row is None or ts - int(row["window_start"] or 0) >= window:
        conn.execute(
            "INSERT OR REPLACE INTO rate_limit(x_user, action, window_start, count) VALUES(?,?,?,1)",
            (x_user, action, ts))
        conn.commit()
        return True
    if int(row["count"] or 0) >= limit:
        return False
    conn.execute("UPDATE rate_limit SET count=count+1 WHERE x_user=? AND action=?",
                 (x_user, action))
    conn.commit()
    return True


# ---------- 응답 화이트리스트(2차) ----------
def biz_view(item):
    if not isinstance(item, dict):
        return None
    biz_id = _text(item.get("id") or item.get("biz_id"), 64)
    if not biz_id:
        return None
    return {
        "id": biz_id,
        "name": _text(item.get("name"), 80),
        "domeme_id": _text(item.get("domeme_id"), 64),
        "domeme_linked": bool(item.get("domeme_linked")),
    }


def sourcing_view(item):
    if not isinstance(item, dict):
        return None
    item_no = _text(item.get("item_no") or item.get("itemNo") or item.get("id"), 32)
    if not item_no:
        return None
    view = {
        "item_no": item_no,
        "title": _text(item.get("title") or item.get("name"), 200),
        "price": _num(item.get("price")),
        "thumb": _text(item.get("thumb") or item.get("image"), 300),
        "supplier_id": _text(item.get("supplier_id"), 64),
        "supplier_nick": _text(item.get("supplier_nick") or item.get("supplier"), 80),
        "registered": bool(item.get("registered")),
        "blocked": bool(item.get("blocked")),
    }
    if "supplier_summary" in item:       # 옛 서버는 키가 없다 — 베스트100과 같은 모양으로만 싣는다
        view["supplier_summary"] = supplier_summary_view(item.get("supplier_summary"))
        view["seller_preview"] = seller_preview_view(item.get("seller_preview"))
    return view


def judge_view(judge):
    if not isinstance(judge, dict):
        return None
    level = _text(judge.get("level"), 8).lower()
    if level not in ("good", "warn", "bad"):
        level = ""
    items = []
    for row in (judge.get("items") or [])[:12]:
        if not isinstance(row, dict):
            continue
        items.append({
            "key": _text(row.get("key"), 32),
            "label": _text(row.get("label"), 40),
            "ok": bool(row.get("ok")),
            "value": _text(row.get("value"), 80),
        })
    return {"level": level, "items": items}


def _label(value, limit=120):
    """화면에 그대로 쓸 짧은 이름 — dict/list 같은 값은 글자로 만들지 않고 버린다."""
    if isinstance(value, (dict, list, tuple, set)):
        return ""
    return _text(value, limit).strip()


def _item_no(value):
    """도매매 상품번호 — 숫자로 오면 '12345678.0' 같은 꼬리를 만들지 않는다."""
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float)):
        try:
            if isinstance(value, float) and not math.isfinite(value):
                return ""
            return str(int(round(value)))
        except (ValueError, OverflowError):
            return ""
    return _text(value, 32).strip()


GIFT_SUPPLIER_FEATURE = ("gift_supplier", "gift")


def _https_url(value, limit=500):
    s = _text(value, limit).strip()
    return s if s.startswith("https://") else ""


def _gift_price(value):
    price = _int_or_none(value)
    return price if price is not None and price >= 0 else None


def gift_supplier_view(raw):
    """공급사 사은품 한 줄(화이트리스트) — 켜짐 · 가격대 · 붙은 상품 수. 사은품은 상품마다 AI 가 고른다."""
    if not isinstance(raw, dict):
        return None
    sid = _label(raw.get("supplier_id"), 64)
    if not sid:
        return None
    live = _gift_price(raw.get("active_items"))            # 지금 사은품이 실리는 상품 수 — 옛 서버엔 없다(picked_count 로 대신)
    return {"supplier_id": sid, "supplier_name": _label(raw.get("supplier_name"), 80),
            "active": raw.get("active") is not False,
            "min_price": _gift_price(raw.get("min_price")) or 0, "max_price": _gift_price(raw.get("max_price")),
            "picked_count": _gift_price(raw.get("picked_count")) or 0,
            **({"active_items": live} if live is not None else {}),
            "mergeable": raw.get("mergeable") is not False,       # 묶음배송 안 되는 공급사(서버 gift_global) — 사은품 못 붙임
            "updated_at": _text(raw.get("updated_at"), 40)}


def gift_option(raw, prefix=""):
    """옵션 세 칸 — 옵션 상품이면 고른 옵션 코드·이름과 옵션 수(가격은 옵션 추가금 포함), 아니면 ""·0."""
    return {"opt_code": _label(raw.get(prefix + "opt_code"), 64), "opt_name": _label(raw.get(prefix + "opt_name"), 60),
            "opt_count": _gift_price(raw.get(prefix + "opt_count")) or 0}


def gift_candidate_view(raw):
    if not isinstance(raw, dict) or not _item_no(raw.get("item_no")):
        return None
    return {"item_no": _item_no(raw.get("item_no")), "title": _label(raw.get("title")),
            "price": _gift_price(raw.get("price")), "thumb": _https_url(raw.get("thumb")), **gift_option(raw)}


def _biz_id_from(source):
    return _text((source or {}).get("biz_id"), 64).strip()


# ---------- 사업자 ----------
# 사업자는 고르지 않는다 — 스크립트가 알려 준 도매매 아이디(스피드고에 로그인하는 계정) 하나로 정한다(nyangamo_biz.match_biz)
def _biz_rows(conn, x_user, force=False):
    """보이는 사업자(5분 캐시) → (목록, None) | (None, second_call 실패)."""
    cached = conn.execute("SELECT * FROM biz_cache WHERE x_user=?", (x_user,)).fetchone()
    if not force and cached is not None and int(cached["expires_at"] or 0) > now():
        return (_json(cached["payload"]) or {}).get("businesses") or [], None
    message = second_call(conn, x_user, ("businesses",), "biz_list", {})
    if not message.get("ok"):
        return None, message
    res = message["res"]
    raw = res.get("businesses")
    if not isinstance(raw, list):
        raw = res.get("data") if isinstance(res.get("data"), list) else []
    rows = [b for b in (biz_view(i) for i in raw) if b]
    conn.execute("INSERT OR REPLACE INTO biz_cache(x_user, payload, fetched_at, expires_at) VALUES(?,?,?,?)",
                 (x_user, json.dumps({"businesses": rows}, ensure_ascii=False), now(), now() + BIZ_TTL))
    conn.commit()
    return rows, None


def _biz_account(conn, x_user):
    """스크립트가 알려 준 도매매 아이디 {id, biz} — biz 는 같은 아이디의 사업자가 여럿일 때 정해 준 것."""
    row = conn.execute("SELECT v FROM app_meta WHERE k=?", ("domeme:" + x_user,)).fetchone()
    return (_json(row["v"]) if row else None) or {}


def save_biz_account(conn, x_user, domeme_id, biz=""):
    old = _biz_account(conn, x_user)
    if old.get("id", "").lower() == domeme_id.lower() and not biz:
        biz = old.get("biz") or ""
    conn.execute("INSERT OR REPLACE INTO app_meta(k, v, updated_at) VALUES(?,?,?)",
                 ("domeme:" + x_user, json.dumps({"id": domeme_id, "biz": biz}), now()))
    conn.commit()


def current_biz(conn, x_user, rows):
    """지금 쓰는 사업자 하나 {id, name, domeme_id, known, why}. 아이디를 아직 모르면(known false) 마지막으로 가공한 사업자를 보여만 준다."""
    account = _biz_account(conn, x_user)
    domeme_id = account.get("id") or ""
    if domeme_id:
        hit, why = match_biz(rows, domeme_id, account.get("biz") or "")
        if why == "other":                           # 정해 둔 사업자가 사라졌다 — 아이디로 다시 찾는다
            hit, why = match_biz(rows, domeme_id)
    else:
        last = conn.execute("SELECT biz_id FROM curation_logs WHERE x_user=? ORDER BY updated_at DESC, id DESC LIMIT 1", (x_user,)).fetchone()
        hit, why = next((r for r in rows if last and r["id"] == last["biz_id"]), rows[0] if len(rows) == 1 else None), ""
    return {"id": hit["id"] if hit else "", "name": hit["name"] if hit else "",
            "domeme_id": domeme_id, "known": bool(domeme_id), "why": why}


@app.get("/api/biz/list")
def biz_list():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    force = request.args.get("refresh") in ("1", "true", "yes")
    conn = db()
    try:
        if force:
            health_state(conn, force=True)
        rows, fail = _biz_rows(conn, x_user, force)
        if fail:
            return second_fail(fail)
        return jsonify(ok=True, businesses=rows, current=current_biz(conn, x_user, rows))
    finally:
        conn.close()


@app.post("/api/biz/account")
def biz_account():
    """{domeme_id, biz_id?} — 세트를 시작할 때 스크립트가 금고의 도매매 아이디를 알린다 → {biz:{id, name}}. 맞는 사업자가 없으면 409."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True)
    domeme_id = data.get("domeme_id") if isinstance(data, dict) else None
    if not isinstance(domeme_id, str) or not DOMEME_ID_RE.match(domeme_id.strip()):
        return jsonify(ok=False, code="BAD_REQUEST", error="도매매 아이디(domeme_id)가 필요합니다."), 400
    domeme_id, wanted = domeme_id.strip(), _biz_id_from(data)
    conn = db()
    try:
        if not rate_ok(conn, x_user, "biz_account", 30, 60):
            return jsonify(ok=False, code="RATE_LIMITED", error="잠시 뒤에 다시 시도해 주세요."), 429
        rows, fail = _biz_rows(conn, x_user, True)
        if fail:
            return second_fail(fail)
        hit, why = match_biz(rows, domeme_id, wanted)
        if why != "other":                           # 틀린 사업자 번호는 정해 둔 것을 바꾸지 않는다
            save_biz_account(conn, x_user, domeme_id, wanted)
            now_biz = current_biz(conn, x_user, rows)
            hit, why = (now_biz if now_biz["id"] else None), now_biz["why"]
        if not hit:
            return jsonify(ok=False, code="BIZ_" + why.upper(), error=biz_why(why, domeme_id)), 409
        return jsonify(ok=True, biz={"id": hit["id"], "name": hit["name"]})
    finally:
        conn.close()


# ---------- 도매매 키워드 소싱 ----------
# 화면 정렬 → 도매매 so 코드(서버 PICKLE_DOMEA_SORTS) — 서버는 이 코드만 받는다
SOURCING_SORTS = {"popular": "ha", "newest": "da", "price_asc": "aa", "price_desc": "ad"}


@app.get("/api/sourcing/search")
def sourcing_search():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    q = _text(request.args.get("q"), 40).strip()
    if not q:
        return jsonify(ok=False, code="BAD_REQUEST", error="찾을 키워드를 입력해 주세요."), 400
    page = _int_or_none(request.args.get("page")) or 1
    page = max(1, min(50, page))
    sort = _text(request.args.get("sort"), 16).strip().lower()
    if sort not in SOURCING_SORTS:
        sort = ""
    force = request.args.get("refresh") in ("1", "true", "yes")
    cache_key = "%s|%d|%s" % (q, page, sort)
    conn = db()
    try:
        if not force:
            cached = conn.execute(
                "SELECT * FROM sourcing_cache WHERE x_user=? AND cache_key=?",
                (x_user, cache_key)).fetchone()
            if cached is not None and int(cached["expires_at"] or 0) > now():
                payload = _json(cached["payload"]) or {}
                payload["cached"] = True
                return jsonify(ok=True, **payload)
        body = {"q": q, "page": page}
        if sort:
            body["sort"] = SOURCING_SORTS[sort]
        # 서버가 공급사 정보까지 붙이느라 기본 대기(3.5초)를 넘을 수 있다 — 베스트100과 같은 한도
        message = second_call(conn, x_user, ("sourcing",), "domea_sourcing", body,
                              deadline=time.time() + BEST100_BUDGET, read_timeout=BEST100_BUDGET)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        raw = res.get("items") if isinstance(res.get("items"), list) else res.get("results")
        items = [i for i in (sourcing_view(r) for r in (raw or [])) if i]
        total = _int_or_none(res.get("total"))
        if total is None:
            total = len(items)
        page_out = _int_or_none(res.get("page")) or page
        payload = {
            "q": q,
            "page": page_out,
            "total": total,
            "items": items,
            "sort": sort or None,
            "has_more": len(items) >= SOURCING_SIZE or page_out * SOURCING_SIZE < total,
            "fetched_at": now(),
        }
        seller_pending = _int_or_none(res.get("seller_pending"))
        if seller_pending is not None:       # 키가 없으면 싣지 않는다 — 화면이 «공급사 정보를 안 주는 옛 서버»로 안다
            payload["seller_pending"] = max(0, seller_pending)
        conn.execute("DELETE FROM sourcing_cache WHERE x_user=? AND expires_at<?",
                     (x_user, now()))
        conn.execute(
            "INSERT OR REPLACE INTO sourcing_cache(x_user, cache_key, payload, fetched_at, expires_at)"
            " VALUES(?,?,?,?,?)",
            (x_user, cache_key, json.dumps(payload, ensure_ascii=False), now(),
             now() + (BEST100_SHORT_TTL if seller_pending else SOURCING_TTL)))
        conn.commit()
        payload["cached"] = False
        return jsonify(ok=True, **payload)
    finally:
        conn.close()


def quick_add_queue_view(raw):
    """supplier_quick_add 의 queue 결과 — {added, judge?, id?, reason?, message?, item?}. 모양이 틀리면 None.

    서버 확정: judge(good|warn|bad) 는 늘 실린다 · 블랙리스트 = added:false reason JUDGE_BAD ·
    신뢰 낮음 = added:true judge:bad · 그 밖 reason EXISTS·NOT_FOUND·QUEUE_FAILED·BUSY.
    """
    if not isinstance(raw, dict) or "added" not in raw:
        return None
    out = {"added": bool(raw.get("added"))}
    judge = _text(raw.get("judge"), 8).strip().lower()
    if judge in ("good", "warn", "bad"):
        out["judge"] = judge
    qid = raw.get("id")
    if isinstance(qid, (int, str)) and not isinstance(qid, bool) and str(qid).strip():
        out["id"] = qid if isinstance(qid, int) else _text(qid, 40)
    if not out["added"]:
        out["reason"] = _text(raw.get("reason"), 40) or "FAILED"
        if raw.get("message"):
            out["message"] = _text(raw.get("message"), 120)
    if isinstance(raw.get("item"), dict):
        out["item"] = queue_view(raw["item"])
    return out


@app.get("/api/domeggook-key")
def domeggook_key():
    """쓸 수 있는 도매꾹 키가 있나 — 없거나 도매꾹이 안 받으면(key_state invalid) 서버의 등록 안내(notice)까지. 키 값은 오가지 않는다."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    conn = db()
    try:
        message = second_call(conn, x_user, ("domeggook_key",), "domeggook_key_status")
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        has = res.get("has_key") is True and res.get("key_state") != "invalid"
        if has:                                              # 키가 없어 멈췄던 세트의 안내는 여기서 끝난다
            conn.execute("UPDATE schedule_runs SET key_notice='' WHERE x_user=? AND key_notice<>''", (x_user,))
            conn.commit()
        pull = None if has else conn.execute("SELECT v FROM app_meta WHERE k=?", ("keypull:" + x_user,)).fetchone()
        return jsonify(ok=True, has_key=has, notice=None if has else key_notice_view(res),
                       pull=pull["v"] if pull else "")
    finally:
        conn.close()


KEY_PULLS = ("asked", "saved", "none", "issued", "fresh", "invalid", "login", "temporary")


@app.post("/api/domeggook-key")
def domeggook_key_pull():
    """[스피드고에서 가져오기]의 결과 이름만 적는다 — asked(지금 눌렀다)는 지난 결과를 지운다. ⛔ 키 값을 받는 칸을 만들지 말 것."""
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True)
    result = data.get("result") if isinstance(data, dict) else None
    if result not in KEY_PULLS:
        return jsonify(ok=False, code="BAD_REQUEST", error="모르는 결과입니다."), 400
    conn = db()
    try:
        conn.execute("DELETE FROM app_meta WHERE k=?", ("keypull:" + x_user,))
        if result != "asked":
            conn.execute("INSERT INTO app_meta(k, v, updated_at) VALUES(?,?,?)", ("keypull:" + x_user, result, now()))
        conn.commit()
        return jsonify(ok=True)
    finally:
        conn.close()


@app.post("/api/sourcing/quick-add")
def sourcing_quick_add():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    supplier_id = _text(data.get("supplier_id"), 64).strip()
    item_no = _text(data.get("item_no"), 32).strip()
    if not supplier_id and not item_no:
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="공급사 ID나 상품번호 중 하나가 필요합니다."), 400
    conn = db()
    try:
        if not rate_ok(conn, x_user, "supplier_quick_add", QUICK_ADD_PER_MIN):
            return jsonify(ok=False, code="RATE_LIMITED", retryable=True,
                           error="등록은 분당 10회까지 됩니다. 잠시 뒤 다시 시도해 주세요."), 429
        # queue=1 — 공급사 등록 + 냥허브 대기열 추가까지. 옛 서버는 옵션을 모르고 queue 키 없이 답한다
        body = {"queue": 1}
        if supplier_id:
            body["supplier_id"] = supplier_id
        if item_no:
            body["item_no"] = item_no
        message = second_call(conn, x_user, ("sourcing",), "supplier_quick_add", body)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        supplier = generic_view(res.get("supplier") if isinstance(res.get("supplier"), dict) else {})
        out = dict(ok=True, item_no=item_no or None, supplier_id=supplier_id or None,
                   supplier=supplier, judge=judge_view(res.get("judge")),
                   message=_text(res.get("message"), 120) or None)
        queue_out = quick_add_queue_view(res.get("queue"))
        if queue_out is not None:            # 없으면 키를 싣지 않는다 — 화면이 «옛 서버(공급사만)»로 안다
            out["queue"] = queue_out
        return jsonify(**out)
    finally:
        conn.close()


# ---------- 도매매 베스트100(인기상품DB) · 공급사 상품 ----------
# 옛 «카테고리 인기 100»(ca·categories 트리)을 폐기하고
# 진짜 도매매 인기상품DB 로 바뀌었다 — 카테고리 8개 고정 · 정렬 4종 · 필터 3종.
BEST100_TTL = 86400          # 화면 필터는 클라이언트에서 거르고,
                             # 새로 받고 싶을 때만 refresh=1 로 캐시를 건너뛴다
BEST100_SHORT_TTL = 90       # 가격 미조회(price_missing>0)·공급사 수집 중(seller_pending>0) 응답은 90초만
                             # — 비어 있는 값이 하루 굳지 않게(화면은 그동안 5초마다 조용히 다시 묻는다)
BEST100_SIZE = 100
BEST100_CATS = (
    ("01_00", "전체"),
    ("01_01", "패션잡화/화장품"),
    ("01_02", "의류/언더웨어"),
    ("01_03", "출산/유아동/완구"),
    ("01_04", "가구/생활/취미"),
    ("01_05", "스포츠/건강/식품"),
    ("01_06", "가전/휴대폰/산업"),
    ("02_00", "해외직배송상품"),
)
BEST100_SORTS = (("rq", "인기상품순"), ("da", "최근등록순"),
                 ("aa", "낮은가격순"), ("ad", "높은가격순"))
BEST100_FILTERS = ("exclude_registered", "exclude_queued", "dedupe_supplier")
BEST100_CAT_CODES = tuple(code for code, _ in BEST100_CATS)
BEST100_SORT_CODES = tuple(code for code, _ in BEST100_SORTS)
BEST100_CAT_NAME = dict(BEST100_CATS)
BEST100_SORT_NAME = dict(BEST100_SORTS)
BEST100_BUDGET = 9.0        # 인기상품DB 첫 조회는 서버가 수 초 걸린다(실측 3.8초 초과) — 앱 한도(10초) 안쪽
# 서버 supplier_items 한 장 = 200건(PICKLE_SUPPLIER_ITEMS_PAGE) — ⛔ 이 값을 서버와 다르게 두지 말 것(2쪽이 61~200 을 건너뛴다)
SUPPLIER_ITEMS_PER_PAGE = 200
SUPPLIER_ITEMS_MAX = 200
SUPPLIER_ITEM_STATES = ("pending", "added", "sent", "excluded", "failed")   # 이번 회차 상품 상태
SUPPLIER_ITEMS_BUDGET_BYTES = 140 * 1024   # 한 응답 목표 — 넘으면 같은 장을 offset 으로 나눠 준다
SUPPLIER_ITEMS_TTL = 600          # 한 번 받으면 10분은 다시 안 묻는다(서버가 ~9초 걸린다)
SUPPLIER_ITEMS_BUDGET = 9.0       # 앱 요청 한도(10초) 안쪽 — 서버가 8.9~9.8초 걸린다


def _flag(value):
    """쿼리 불리언 — 1/true/yes/on 만 참(그 밖의 값·빈 값은 거짓)."""
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _best100_cat(value):
    """카테고리 코드 — 8개 고정 목록에 없으면 기본(01_00 전체)."""
    code = re.sub(r"[^0-9A-Za-z_]", "", _text(value, 12).strip())[:12]
    return code if code in BEST100_CAT_CODES else BEST100_CAT_CODES[0]


def _best100_so(value):
    """정렬 코드 — 4종에 없으면 기본(rq 인기상품순)."""
    code = re.sub(r"[^a-z]", "", _text(value, 4).strip().lower())[:4]
    return code if code in BEST100_SORT_CODES else BEST100_SORT_CODES[0]


def best100_view(item):
    """인기상품DB 한 줄 — price 는 null 을 그대로 둔다(화면은 «—»).

    supplier_summary 는 있으면 정규화한 dict, 없으면 None(null) — 화면은 None 이면
    top-level grade 만 ⭐ 로 보여 준다.
    """
    if not isinstance(item, dict):
        return None
    item_no = _item_no(item.get("item_no") or item.get("itemNo"))
    if not item_no:
        return None
    view = {
        "rank": _int_or_none(item.get("rank")),
        "item_no": item_no,
        "title": _label(item.get("title") or item.get("name"), 200),
        "price": _num(item.get("price")),
        "thumb": _text(item.get("thumb") or item.get("image"), 300),
        "seller_id": _text(item.get("seller_id"), 64),
        "seller_nick": _label(item.get("seller_nick"), 60),
        "grade": _int_or_none(item.get("grade")),      # 없으면 null → 화면에서 생략
        "already_in_suppliers": bool(item.get("already_in_suppliers")),
        "already_in_queue": bool(item.get("already_in_queue")),
        "link": "https://domeme.domeggook.com/s/" + item_no,
    }
    # 공급사 요약 — 서버 DB 에 이미 수집된 공급사만 값이 있고,
    # 수집 전이면 서버가 supplier_summary 자체를 null 로 준다. 그때는 top-level grade 만 남긴다.
    # 0 은 «모름»으로 오므로 그대로 내려 보내고 화면이 «-» 로 바꾼다(값을 지어내지 않는다).
    view["supplier_summary"] = supplier_summary_view(item.get("supplier_summary"))
    # 미등록 공급사(서버 DB 에 아직 없음) — 화면은 supplier_summary → seller_preview → item_seller 순으로
    # 하나만 골라 1줄로 보여 준다. 여기서는 셋을 그대로 내려 보내고 고르는 일은 화면이 한다.
    view["seller_preview"] = seller_preview_view(item.get("seller_preview"))
    view["item_seller"] = seller_bits_view(item.get("item_seller"))
    return view


def best100_tabs(res):
    """카테고리 탭 — 서버가 준 8개 고정 목록, 없으면 앱이 아는 목록."""
    raw = res.get("tabs") if isinstance(res.get("tabs"), list) else []
    out = []
    for row in raw[:8]:
        if not isinstance(row, dict):
            continue
        code = _text(row.get("cat") or row.get("code"), 12).strip()
        name = _label(row.get("name"), 40)
        if code and name:
            out.append({"cat": code, "name": name})
    if out:
        return out
    return [{"cat": code, "name": name} for code, name in BEST100_CATS]


def supplier_item_view(item):
    if not isinstance(item, dict):
        return None
    item_no = _text(item.get("item_no") or item.get("itemNo"), 32).strip()
    if not item_no:
        return None
    return {
        "item_no": item_no,
        "title": _label(item.get("title") or item.get("name"), 200),
        "thumb": _text(item.get("thumb") or item.get("image"), 300),
        "price": _num(item.get("price")),
        "collected_at": _text(item.get("collected_at"), 32) or None,
        "link": "https://domeme.domeggook.com/s/" + item_no,
        **({"state": item["state"]} if item.get("state") in SUPPLIER_ITEM_STATES else {}),
        **({"cell_no": _int_or_none(item["cell_no"])} if item.get("cell_no") else {}),
    }


@app.get("/api/sourcing/best100")
def sourcing_best100():
    """도매매 베스트100(인기상품DB) — cat·so·필터 3종을 그대로 넘기고 응답 모양을 지킨다.

    캐시는 24시간(BEST100_TTL) 두고, refresh=1 이면 건너뛰고 새로 받는다.
    """
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    cat = _best100_cat(request.args.get("cat"))
    so = _best100_so(request.args.get("so"))
    filters = {name: _flag(request.args.get(name)) for name in BEST100_FILTERS}
    force = request.args.get("refresh") in ("1", "true", "yes")
    cache_key = "best100|%s|%s|%s" % (
        cat, so, "".join("1" if filters[name] else "0" for name in BEST100_FILTERS))
    conn = db()
    try:
        if not force:
            cached = conn.execute(
                "SELECT * FROM sourcing_cache WHERE x_user=? AND cache_key=?",
                (x_user, cache_key)).fetchone()
            if cached is not None and int(cached["expires_at"] or 0) > now():
                payload = _json(cached["payload"]) or {}
                payload["cached"] = True
                return jsonify(ok=True, **payload)
        body = {"cat": cat, "so": so}
        for name in BEST100_FILTERS:
            if filters[name]:
                body[name] = True
        message = second_call(conn, x_user, ("sourcing",), "sourcing_best100", body,
                              deadline=time.time() + BEST100_BUDGET,
                              read_timeout=BEST100_BUDGET)
        if not message.get("ok"):
            if str(message.get("code") or "") == "NETWORK_ERROR":
                return jsonify(ok=False, code="TIMEOUT", retryable=True,
                               error="도매매 인기상품DB 조회가 서버에서 오래 걸립니다(수 초). "
                                     "잠시 뒤 [다시 시도]를 눌러 주세요."), 200
            return second_fail(message)
        res = message["res"]
        raw = res.get("items") if isinstance(res.get("items"), list) else []
        items = [i for i in (best100_view(r) for r in raw[:BEST100_SIZE]) if i]
        price_missing = _int_or_none(res.get("price_missing"))
        if price_missing is None:
            price_missing = sum(1 for i in items if i["price"] is None)
        # seller_pending — 공급사 정보를 아직 모으는 중인 수. 없으면 0(옛 서버: 화면이 다시 묻지 않는다)
        seller_pending = _int_or_none(res.get("seller_pending"))
        if seller_pending is None or seller_pending < 0:
            seller_pending = 0
        payload = {"cat": cat,
                   "cat_name": _label(res.get("cat_name"), 40) or BEST100_CAT_NAME[cat],
                   "so": so, "so_name": BEST100_SORT_NAME[so],
                   "tabs": best100_tabs(res), "filters": filters,
                   "items": items, "price_missing": price_missing,
                   "seller_pending": seller_pending,
                   "total": len(items), "fetched_at": now()}
        conn.execute("DELETE FROM sourcing_cache WHERE x_user=? AND expires_at<?",
                     (x_user, now()))
        # 채워지기를 기다리는 값이 있으면(가격 미조회 · 공급사 수집 중) 90초만 두고 다시 받는다.
        # 화면이 곧바로 refresh=1 로 다시 묻는데 24시간 캐시가 그 답을 막으면 안 된다.
        ttl = BEST100_SHORT_TTL if ((price_missing or 0) > 0 or seller_pending > 0) else BEST100_TTL
        conn.execute(
            "INSERT OR REPLACE INTO sourcing_cache(x_user, cache_key, payload, fetched_at, expires_at)"
            " VALUES(?,?,?,?,?)",
            (x_user, cache_key, json.dumps(payload, ensure_ascii=False), now(),
             now() + ttl))
        conn.commit()
        payload["cached"] = False
        return jsonify(ok=True, **payload)
    finally:
        conn.close()


@app.get("/api/sourcing/supplier-items")
def sourcing_supplier_items():
    """공급사 상품 팝업 — 대기열에 담아 둔 공급사의 상품 목록.

    서버 한 장(200건)을 통째로 캐시하고, 화면에는 140KB 안쪽으로 잘라 준다.
    다음 자리는 `next_page`·`next_offset`(같은 장의 남은 부분이면 offset>0).
    """
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    supplier_id = _text(request.args.get("supplier_id"), 64).strip()
    if not supplier_id:
        return jsonify(ok=False, code="BAD_INPUT", error="공급사 ID가 필요합니다."), 400
    queue_id = _int_or_none(request.args.get("queue_id"))      # 있으면 «이 대기열 항목이 돌 상품»만
    page = _int_or_none(request.args.get("page")) or 1
    page = max(1, min(50, page))
    offset = _int_or_none(request.args.get("offset")) or 0
    offset = max(0, min(SUPPLIER_ITEMS_MAX, offset))
    at = _int_or_none(request.args.get("at"))
    force = request.args.get("refresh") in ("1", "true", "yes")
    cache_key = "supplier_items3|%s|%s|%d" % (supplier_id, queue_id or "", page)
    conn = db()
    try:
        payload = None
        cached_hit = False
        if offset > 0:
            # 같은 장 이어받기 — 만료와 상관없이 처음 준 그 장(at = 받은 시각)만 쓴다.
            # ⛔ 새로 받은 장에 옛 offset 을 대지 말 것(누락·중복) — 없거나 다르면 처음부터 다시 받게 한다
            cached = conn.execute(
                "SELECT * FROM sourcing_cache WHERE x_user=? AND cache_key=?",
                (x_user, cache_key)).fetchone()
            payload = _json(cached["payload"]) if cached is not None else None
            if not isinstance(payload, dict) or at is None or _int_or_none(payload.get("fetched_at")) != at:
                return jsonify(ok=False, code="RESTART", restart=True,
                               error="공급사 상품 목록이 새로 바뀌어 처음부터 다시 받습니다."), 200
            return jsonify(ok=True, cached=True, **supplier_items_slice(payload, offset))
        if not force:
            cached = conn.execute(
                "SELECT * FROM sourcing_cache WHERE x_user=? AND cache_key=?",
                (x_user, cache_key)).fetchone()
            if cached is not None and int(cached["expires_at"] or 0) > now():
                payload = _json(cached["payload"]) or None
                cached_hit = isinstance(payload, dict)
        if not cached_hit:
            # 이 액션은 서버가 약 9초 걸린다(실측) — 앱 요청 한도(10초) 안쪽으로 넉넉히 준다
            message = second_call(conn, x_user, ("sourcing",), "supplier_items",
                                  {"supplier_id": supplier_id, "page": page, **({"queue_id": queue_id} if queue_id else {})},
                                  deadline=time.time() + SUPPLIER_ITEMS_BUDGET,
                                  read_timeout=SUPPLIER_ITEMS_BUDGET)
            if not message.get("ok"):
                if str(message.get("code") or "") == "NETWORK_ERROR":
                    return jsonify(ok=False, code="TIMEOUT", retryable=True,
                                   error="공급사 상품 조회가 서버에서 오래 걸립니다(약 10초). "
                                         "잠시 뒤 [다시 시도]를 눌러 주세요."), 200
                return second_fail(message)
            res = message["res"]
            raw = res.get("items") if isinstance(res.get("items"), list) else []
            items = [i for i in (supplier_item_view(r) for r in raw[:SUPPLIER_ITEMS_MAX]) if i]
            total = _int_or_none(res.get("total"))
            if total is None:
                total = len(items)
            payload = {"supplier_id": supplier_id,
                       "supplier_nick": _label(res.get("supplier_nick"), 80) or None,
                       "page": _int_or_none(res.get("page")) or page, "total": total,
                       "items": items, "raw_count": len(raw), "fetched_at": now()}
            counts = _counts_view(res.get("state_counts"))
            if counts and _int_or_none(res.get("queue_id")) == queue_id:      # 옛 서버는 queue_id 를 모른다 — 상태 칩을 숨긴다
                payload["state_counts"] = counts
            conn.execute("DELETE FROM sourcing_cache WHERE x_user=? AND expires_at<?", (x_user, now()))
            conn.execute(
                "INSERT OR REPLACE INTO sourcing_cache(x_user, cache_key, payload, fetched_at, expires_at)"
                " VALUES(?,?,?,?,?)",
                (x_user, cache_key, json.dumps(payload, ensure_ascii=False), now(),
                 now() + SUPPLIER_ITEMS_TTL))
            conn.commit()
        return jsonify(ok=True, cached=cached_hit, **supplier_items_slice(payload, offset))
    finally:
        conn.close()


def supplier_items_slice(payload, offset=0, budget=SUPPLIER_ITEMS_BUDGET_BYTES):
    """캐시한 한 장 → 화면에 줄 한 덩어리(140KB 안쪽). 남으면 같은 장 offset, 다 줬으면 다음 장."""
    items = payload.get("items") if isinstance(payload.get("items"), list) else []
    page = _int_or_none(payload.get("page")) or 1
    total = _int_or_none(payload.get("total"))
    if total is None:
        total = len(items)
    out, used = [], 0
    for item in items[max(0, offset):]:
        size = _json_bytes(item)
        if out and used + size > budget:
            break
        out.append(item)
        used += size
    end = max(0, offset) + len(out)
    body = {"supplier_id": payload.get("supplier_id"),
            "supplier_nick": payload.get("supplier_nick"),
            "page": page, "offset": max(0, offset), "total": total, "items": out,
            "fetched_at": payload.get("fetched_at")}
    if payload.get("state_counts"):
        body["state_counts"] = payload["state_counts"]
    if end < len(items):                                   # 같은 장에 남은 것
        body.update(has_more=True, next_page=page, next_offset=end)
    # ⛔ 걸러 낸 개수(items)로 다음 장을 판정하지 말 것 — 번호 없는 행을 버리면 200 미만이 되어 나머지가 사라진다
    elif (_int_or_none(payload.get("raw_count")) or len(items)) > 0 and page * SUPPLIER_ITEMS_PER_PAGE < total:
        body.update(has_more=True, next_page=page + 1, next_offset=0)
    else:
        body["has_more"] = False
    return body


@app.get("/api/sourcing/queue")
def sourcing_queue():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    status = _text(request.args.get("status"), 20).strip().lower()
    # 응답이 192KB 를 넘어 통째로 버려지지 않게 — 목록이 길면 offset 으로 나눠 보낸다
    offset = _int_or_none(request.args.get("offset"))
    offset = max(0, offset) if offset is not None else 0
    limit = _int_or_none(request.args.get("limit"))
    if limit is not None and limit > 0:
        limit = min(limit, QUEUE_PAGE_MAX)
    else:
        limit = None
    conn = db()
    try:
        if request.args.get("refresh") in ("1", "true", "yes"):
            health_state(conn, force=True)
        body = {}
        if status:
            body["status"] = status
        message = second_call(conn, x_user, ("sourcing",), "supplier_queue_list", body)
        if not message.get("ok"):
            return second_fail(message)
        res = message["res"]
        payload = queue_payload(conn, res, offset=offset, limit=limit)
        if payload["queue"] is None:            # 목록이 빈 응답도 «0건»으로 전한다
            payload["queue"] = []
        if payload["total"] is None:
            payload["total"] = len(payload["queue"])
        return jsonify(ok=True, status=status or None, **payload)
    finally:
        conn.close()


# ---------- 상단 «작업 현황» — 진행률·현재 칸·시작점 ----------
# 화면 맨 위 알약이 10~15초마다 가볍게 묻는 곳. 대기열 전체(최대 140KB)를 매번 주고받으면
# 폰도 catmad.kr 도 무겁다 — «지금 도는 항목·현재 칸·시작점»만 골라 수백 바이트로 답한다.
# 같은 사람이 잇달아 새로고침해도 ACTIVITY_TTL 안에서는 catmad.kr 에 한 번만 묻는다.
ACTIVITY_TTL = 8                # 초 — 이 안의 폴링은 저장된 답을 그대로 준다
ACTIVITY_MAX = 3                # 한 번에 보여 줄 «작업 중» 항목 수
ACTIVITY_POS_UNKNOWN = 10 ** 6  # position 이 없는 항목은 맨 뒤로
ACTIVITY_DEFAULT_STAGE = "상품 가공·전송 중"


def _status_code(value):
    """서버 상태값 → 화면 공통 코드(영어 코드와 한글 상태를 모두 받는다)."""
    s = _text(value, 20).strip().lower().replace(" ", "")
    if s in ("running", "진행", "진행중"):
        return "running"
    if s in ("done", "completed", "complete", "완료"):
        return "done"
    if s in ("paused", "stopped", "중지", "꺼짐", "멈춤"):
        return "paused"
    if s in ("failed", "fail", "error", "실패"):
        return "failed"
    if s in ("pending", "대기", "대기중"):
        return "pending"
    return s


def _cell_look_of(cell):
    """칸 하나의 look 6값 — 서버의 look 을 먼저 믿고, 없으면 status 로 접는다."""
    if not isinstance(cell, dict):
        return ""
    look = _text(cell.get("look"), 8).strip().lower()
    if look in QUEUE_LOOKS:
        return look
    code = _status_code(cell.get("status"))
    return {"done": "done", "running": "run", "paused": "stop", "failed": "fail"}.get(code, "wait")


def activity_row(item, cells, next_no=None):
    """항목 하나 → 알약 한 줄. «지금 도는 칸»(없으면 첫 미완료 칸)의 진행률까지 계산한다.

    pct 는 그 칸이 보낸 수(cell.sent) / 칸 크기(cell.n) → 없으면 항목 전체(done/total).
    둘 다 모르면 pct 키를 넣지 않는다 — 화면은 그때 «진행 중»만 보이고 막대는 흐리게 둔다.
    """
    cells = [c for c in (cells or []) if isinstance(c, dict)]
    run = None
    for cell in cells:
        if _cell_look_of(cell) == "run":
            run = cell
            break
    here = run
    if here is None:
        for cell in cells:
            if _cell_look_of(cell) != "done":
                here = cell
                break
    row = {
        "queue_id": _id_value(item.get("id")),
        "position": _int_or_none(item.get("position")),
        "name": _text(item.get("supplier_name") or item.get("title") or item.get("item_title")
                      or item.get("business_name"), 60),
        "done": _int_or_none(item.get("done_count")),
        "total": _int_or_none(item.get("total_count")),
        "cell_no": _int_or_none(here.get("no")) if here else None,
        "cell_start": _int_or_none(here.get("start")) if here else None,
        "cell_n": _int_or_none(here.get("n")) if here else None,
        "cell_sent": _int_or_none(here.get("sent")) if here else None,
        "cell_word": _text(here.get("word"), 40) if here else "",
        "cell_look": _cell_look_of(here) if here else "",
        "next_no": next_no,
    }
    if not cells:
        row["stage"] = "목록 수집 중"          # 목록 받기 전 — 칸이 아직 없다
        return _slim(row)
    pct = None
    if here and row["cell_sent"] is not None and row["cell_n"]:
        pct = 100.0 * row["cell_sent"] / row["cell_n"]
    elif row["done"] is not None and row["total"]:
        pct = 100.0 * row["done"] / row["total"]
    row["stage"] = row["cell_word"] or ACTIVITY_DEFAULT_STAGE
    if pct is not None:
        row["pct"] = max(0, min(100, int(round(pct))))
    return _slim(row)


def activity_live(item, cells):
    """이 항목이 «지금 실제로 도는 중»인가.

    칸 하나라도 run 이면 도는 중이다. 항목 status 만 running 인 경우에는
      · 칸이 아직 없다(목록부터 받는 중)  → 도는 중
      · 첫 미완료 칸이 대기(wait)          → 도는 중
      · 첫 미완료 칸이 멈춤·실패·신호없음  → **도는 중이 아니다**
    마지막 규칙이 없으면, 몇 달 전 실패로 status 만 running 으로 남은 «좀비» 항목이
    «작업 중 · 멈춤» 처럼 서로 어긿나는 말로 상단에 뜼다(실서버에서 확인).
    """
    cells = [c for c in (cells or []) if isinstance(c, dict)]
    first = None
    for cell in cells:
        look = _cell_look_of(cell)
        if look == "run":
            return True
        if first is None and look != "done":
            first = look
    if _status_code(item.get("status")) != "running":
        return False
    if not cells:
        return True                     # 목록부터 받는 중
    return first == "wait"


def activity_view(res):
    """supplier_queue_list 응답 → 알약이 쓰는 최소값(state·live·start·counts)."""
    raw = res.get("queue") if isinstance(res.get("queue"), list) else None
    if raw is None and isinstance(res.get("items"), list):
        raw = res.get("items")
    raw = [item for item in (raw or [])[:QUEUE_PAGE_MAX] if isinstance(item, dict)]
    live, start = [], start_view(res.get("start"))
    counts = {"total": 0, "open": 0, "done": 0, "work": 0}
    for item in raw:
        counts["total"] += 1
        cells = (item.get("cells") if isinstance(item.get("cells"), list) else [])[:QUEUE_CELL_MAX]
        if item.get("finished") or _status_code(item.get("status")) == "done":
            counts["done"] += 1
        else:
            counts["open"] += 1
        if not activity_live(item, cells):
            continue
        counts["work"] += 1
        live.append(activity_row(item, cells, next_cell_no(item, start)))
    live.sort(key=lambda row: row.get("position") if isinstance(row.get("position"), int)
              else ACTIVITY_POS_UNKNOWN)
    if start:
        # 시작점에 항목 이름·실제로 받을 칸 번호를 붙여 화면이 바로 읽게 한다
        for item in raw:
            if str(_id_value(item.get("id"))) != str(start["queue_id"]):
                continue
            start["name"] = _text(item.get("supplier_name") or item.get("title"), 60)
            start["next_no"] = next_cell_no(item, start)
            break
    body = {
        "ok": True,
        "state": "running" if live else ("start" if start else "idle"),
        "counts": counts,
        "live": live[:ACTIVITY_MAX],
        "more": max(0, len(live) - ACTIVITY_MAX),
        "start": start,
        "now": _text(res.get("now"), 32) or None,
        "cell_mode": bool(res.get("cell_mode")),
        "fetched_at": now(),
    }
    return _slim(body)


def activity_cached(conn, x_user, force=False):
    """저장된 알약 답(ACTIVITY_TTL 안) — 없으면 None."""
    if force:
        return None
    row = conn.execute("SELECT payload, fetched_at FROM activity_cache WHERE x_user=?",
                       (x_user,)).fetchone()
    if row is None or now() - int(row["fetched_at"] or 0) >= ACTIVITY_TTL:
        return None
    body = _json(row["payload"])
    return body if isinstance(body, dict) else None


def activity_store(conn, x_user, body):
    conn.execute("INSERT OR REPLACE INTO activity_cache(x_user, payload, fetched_at) VALUES(?,?,?)",
                 (x_user, json.dumps(body, ensure_ascii=False), now()))
    conn.commit()


@app.get("/api/sourcing/activity")
def sourcing_activity():
    """상단 알약용 진행 현황 — 대기열 전체 대신 «지금 도는 것»만 작게.

    읽기 전용이다(쓰기 액션 0). `refresh=1` 은 저장된 답을 건너뛰고 catmad.kr 에 다시 묻는다.
    """
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    force = request.args.get("refresh") in ("1", "true", "yes")
    conn = db()
    try:
        cached = activity_cached(conn, x_user, force)
        if cached is not None:
            cached["cached"] = True
            return jsonify(**cached)
        message = second_call(conn, x_user, ("sourcing",), "supplier_queue_list", {})
        if not message.get("ok"):
            return second_fail(message)      # 실패는 저장하지 않는다 — 다음 폴링이 다시 묻는다
        body = activity_view(message["res"])
        activity_store(conn, x_user, body)
        body["cached"] = False
        return jsonify(**body)
    finally:
        conn.close()


# ---------- 대기열 조작 ----------
# 순서 변경·끄기/켜기·칸 초기화·시작점 지정. 모두 냥AI 자동화와 같은 대기열을 바꾸는 일이라
# 실패 코드(409 CONFLICT · 409 CELL_ACTIVE · 403 FORBIDDEN_BIZ ·
# 404 NOT_FOUND · 409 NOT_ENABLED)를 상태코드와 서버 문구 그대로 화면에 전한다.
QUEUE_WRITE_PER_MIN = 45        # 버튼 연타로 남의 대기열을 두드리지 않게
# 끄기/켜기는 lite=1 로 한 항목만 받으니 기본 읽기 한도(3.5초)보다 조금 더 기다린다 —
# 쓰기는 됐는데 «연결 못 함»으로 보이는 일을 줄인다(그래도 끊기면 maybe_applied 로 알린다)
QUEUE_STATUS_READ_TIMEOUT = 6.0


def queue_fail(message):
    """대기열 쓰기 실패 — 서버 코드·문구를 그대로, 화면용 한 줄은 hint 로 따로."""
    if message.get("feature_pending"):
        return jsonify(ok=False, feature_pending=True,
                       code=message.get("code") or "FEATURE_PENDING",
                       error=message.get("error")), 200
    code = str(message.get("code") or "UPSTREAM_ERROR")
    status = ERROR_STATUS.get(code, 401 if code == "NOT_CONNECTED" else 502)
    server_text = _text(message.get("server_error") or "", 200)
    body = dict(ok=False, code=code,
                error=server_text or message.get("error"),
                hint=SECOND_MESSAGES.get(code),
                retryable=bool(message.get("retryable")))
    if code == "NOT_CONNECTED":
        body["connected"] = False
    return jsonify(body), status


def queue_write(x_user, action, body, read_timeout=None):
    """쓰기 공통 — 기능 확인은 second_call 이 하고, 성공하면 바뀐 뒤 목록을 돌려준다.

    서버가 `item`(lite=1 응답 — 목록 한 항목과 같은 모양)만 주면 그 하나만 넘긴다(목록 키는 싣지 않는다 —
    `start` 를 빈 값으로 실으면 화면이 시작점을 지워 버린다).
    """
    conn = db()
    try:
        if not rate_ok(conn, x_user, action, QUEUE_WRITE_PER_MIN):
            return jsonify(ok=False, code="RATE_LIMITED", retryable=True,
                           error="대기열 조작은 분당 %d회까지 됩니다. 잠시 뒤 다시 시도해 주세요."
                           % QUEUE_WRITE_PER_MIN), 429
        message = second_call(conn, x_user, ("queue_edit", "sourcing"), action, body,
                              not_found_is_pending=False, read_timeout=read_timeout)
        if not message.get("ok"):
            if body.get("lite") and str(message.get("code") or "") == "NETWORK_ERROR":
                # 보냈는데 답을 못 받았다 — 서버에는 반영됐을 수 있다(화면이 목록을 다시 읽어 맞춘다)
                return jsonify(ok=False, code="TIMEOUT", maybe_applied=True, retryable=True,
                               error="반영됐을 수 있습니다. 새로고침으로 확인해 주세요."), 200
            return queue_fail(message)
        # 다시 켜기·다시 가공이면 상품 상태가 통째로 바뀐다 — [공급사 상품 보기]가 옛 상태를 보이지 않게
        conn.execute("DELETE FROM sourcing_cache WHERE x_user=? AND cache_key LIKE 'supplier_items3|%'", (x_user,))
        conn.commit()
        res = message["res"]
        has_list = isinstance(res.get("queue"), list) or isinstance(res.get("items"), list)
        if isinstance(res.get("item"), dict) and not has_list:
            out = {"item": queue_view(res["item"]), "queue_edit": queue_edit_enabled(conn, res)}
            if "start" in res:
                out["start"] = start_view(res.get("start"))
            if res.get("now"):
                out["now"] = _text(res.get("now"), 32)
            return jsonify(ok=True, changed=True, **out)
        payload = queue_payload(conn, res)
        return jsonify(ok=True, changed=True, **payload)
    finally:
        conn.close()


def _queue_id(value):
    """항목 id — 숫자면 숫자, 아니면 짧은 글자, 빈 값이면 None."""
    return _id_value(value)


@app.post("/api/sourcing/queue/reorder")
def sourcing_queue_reorder():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    raw = data.get("ids")
    if not isinstance(raw, list) or not raw:
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="바꿀 순서가 없습니다."), 400
    ids, seen = [], set()
    for value in raw[:500]:
        item_id = _queue_id(value)
        if item_id is None:
            return jsonify(ok=False, code="BAD_REQUEST",
                           error="순서를 바꿀 항목 id 가 비었습니다."), 400
        key = str(item_id)
        if key in seen:                  # 같은 항목을 두 번 보내면 서버가 409 — 미리 걸러 낸다
            continue
        seen.add(key)
        ids.append(item_id)
    if not ids:
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 순서가 없습니다."), 400
    return queue_write(x_user, "supplier_queue_reorder", {"ids": ids})


@app.post("/api/sourcing/queue/status")
def sourcing_queue_status():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    queue_id = _queue_id(data.get("queue_id"))
    if queue_id is None:
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 항목이 없습니다."), 400
    status = _text(data.get("status"), 12).strip().lower()
    if status not in ("paused", "pending"):
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="상태는 paused(끄기) 또는 pending(켜기)만 됩니다."), 400
    body = {"queue_id": queue_id, "status": status}
    if _flag(data.get("lite")):
        body["lite"] = 1          # 서버가 알면 바뀐 항목 하나만, 모르면 예전처럼 목록 전체
    return queue_write(x_user, "supplier_queue_status", body,
                       read_timeout=QUEUE_STATUS_READ_TIMEOUT)


def queue_cell_write(action):
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    cell_id = _queue_id(data.get("cell_id"))
    if cell_id is None:
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 칸이 없습니다."), 400
    body = {"cell_id": cell_id, "owner": _text(data.get("owner"), 80).strip()}
    body["version"] = _int_or_none(data.get("version"))   # 읽은 칸 값을 그대로 되돌려 준다
    return queue_write(x_user, action, body)


@app.post("/api/sourcing/queue/cell-reset")
def sourcing_queue_cell_reset():
    return queue_cell_write("supplier_queue_cell_reset")


@app.post("/api/sourcing/queue/cell-redo")
def sourcing_queue_cell_redo():
    """끝난 칸을 보낸 상품까지 다시 — 다음 세트가 한 번 먼저 받는다(시작점은 그대로)."""
    return queue_cell_write("supplier_queue_cell_redo")


def queue_item_write(action, *extra):
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    queue_id = _queue_id(data.get("queue_id"))
    if queue_id is None:
        return jsonify(ok=False, code="BAD_REQUEST", error="바꿀 항목이 없습니다."), 400
    return queue_write(x_user, action, {"queue_id": queue_id, **{k: _int_or_none(data.get(k)) for k in extra}})


@app.post("/api/sourcing/queue/restart")
def sourcing_queue_restart():
    """끝난 공급사를 새 회차로 — 대기열 맨 뒤 · 보낸 상품도 다시(그사이 회차가 바뀌었으면 409)."""
    return queue_item_write("supplier_queue_restart", "expected_round")


@app.post("/api/sourcing/queue/resume")
def sourcing_queue_resume():
    """멈춤·실패 칸을 대기로 — 보낸 상품은 그대로 둔다."""
    return queue_item_write("supplier_queue_resume")


@app.post("/api/sourcing/queue/start")
def sourcing_queue_start():
    x_user = user_key()
    if not x_user:
        return jsonify(ok=False, code="NO_USER", error="사용자 식별자가 없습니다."), 400
    data = request.get_json(silent=True) or {}
    if "queue_id" not in data:
        return jsonify(ok=False, code="BAD_REQUEST", error="시작점을 걸 항목이 없습니다."), 400
    if data.get("queue_id") is None:            # 시작점 해제
        return queue_write(x_user, "supplier_queue_start", {"queue_id": None})
    queue_id = _queue_id(data.get("queue_id"))
    if queue_id is None:
        return jsonify(ok=False, code="BAD_REQUEST", error="시작점을 걸 항목이 없습니다."), 400
    body = {"queue_id": queue_id, "cell_id": _queue_id(data.get("cell_id"))}
    return queue_write(x_user, "supplier_queue_start", body)


# ---------- 도매매 썸네일 프록시 ----------
# 미니앱 화면(웹뷰)은 바깥 호스트 이미지를 그릴 수 없어서, 도매매 CDN 이미지만
# 백엔드가 대신 받아 넘긴다. 화면에서는 56px 로만 쓰이므로 받은 김에 줄여서
# 작은 JPEG 로 돌려준다 — 응답이 가볍고 원본을 그대로 흘리지 않는다.
THUMB_HOSTS = ("domeggook.com", "domeme.com")
THUMB_MIME = ("image/jpeg", "image/png", "image/webp")
# 확장자 없는 CDN 주소(_img_330?hash=…)는 Content-Type 이 octet-stream 으로 온다.
# 헤더만 보고 막으면 멀쩡한 썸네일이 502 가 되므로, 이때는 바이트를 받아 내용으로 판단한다.
THUMB_OPAQUE_MIME = ("application/octet-stream", "binary/octet-stream")
THUMB_SIZE = 112                 # 화면 56px 의 2배(레티나)
THUMB_TIMEOUT = (2.5, 5.0)       # 연결 2.5초 · 응답 5초
THUMB_MAX_IN = 4 * 1024 * 1024   # 원본 상한
THUMB_MAX_OUT = 180 * 1024       # 백엔드 응답 한도(192KB) 안쪽


def _thumb_url(value):
    """도매매 CDN 의 https 이미지 주소만 통과시킨다(SSRF 방지)."""
    s = _text(value, 500).strip()
    if not s or not s.lower().startswith("https://"):
        return ""
    parts = s.split("/")
    if len(parts) < 4 or "@" in parts[2]:        # userinfo 로 호스트를 속이는 주소는 거부
        return ""
    host = parts[2].split(":")[0].lower()
    if not host or not any(host == h or host.endswith("." + h) for h in THUMB_HOSTS):
        return ""
    return s


def _thumb_from_cache(conn, item_no):
    """상품번호만 왔을 때 — 검색 캐시에 그 상품 썸네일 주소가 있으면 쓴다.

    도매매 이미지 주소에는 해시 폴더가 섞여 있어 상품번호로 만들 수 없다.
    """
    key = _item_no(item_no)
    if not key:
        return ""
    for row in conn.execute("SELECT payload FROM sourcing_cache ORDER BY fetched_at DESC LIMIT 300"):
        payload = _json(row["payload"]) or {}
        for item in (payload.get("items") or []):
            if isinstance(item, dict) and _item_no(item.get("item_no")) == key:
                url = _thumb_url(item.get("thumb") or item.get("image"))
                if url:
                    return url
    return ""


def _thumb_image_mime(raw):
    """받은 바이트가 실제 이미지인지 확인해 MIME 을 돌려준다(아니면 빈 값).

    도매매 CDN 이 확장자 없는 주소를 `application/octet-stream` 으로 내려 주므로
    헤더 대신 내용을 본다. 시그니처로 먼저 보고, 그 밖의 형식은 Pillow 로 열어 본다.
    """
    mime = _thumb_magic_mime(raw)
    if mime:
        return mime
    try:
        import io
        from PIL import Image
    except Exception:
        return ""                       # Pillow 가 없으면 시그니처 확인까지가 전부
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.verify()
            fmt = (im.format or "").upper()
    except Exception:
        return ""
    return {"JPEG": "image/jpeg", "MPO": "image/jpeg", "PNG": "image/png",
            "WEBP": "image/webp", "GIF": "image/gif", "BMP": "image/bmp"}.get(fmt, "")


def _thumb_magic_mime(raw):
    """Pillow 없이 볼 때의 최소 확인 — 알려진 이미지 시그니처만 통과."""
    if raw[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    if raw[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


def _thumb_small(raw):
    """받은 이미지를 화면 크기(112px) JPEG 로 줄인다. PIL 이 없거나 실패하면 원본 그대로."""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.mode in ("RGBA", "LA", "P"):     # 투명 배경은 회색 카드 위에서 흰색으로
            im = im.convert("RGBA")
            im.thumbnail((THUMB_SIZE, THUMB_SIZE), Image.LANCZOS)
            canvas = Image.new("RGB", im.size, (255, 255, 255))
            canvas.paste(im, mask=im.split()[3])
            im = canvas
        else:
            im = im.convert("RGB")
            im.thumbnail((THUMB_SIZE, THUMB_SIZE), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82, optimize=True, progressive=True)
        data = buf.getvalue()
        if data and len(data) <= THUMB_MAX_OUT:
            return data, "image/jpeg"
    except Exception:
        pass
    return raw, ""


@app.get("/api/sourcing/thumb")
def sourcing_thumb():
    """도매매 썸네일 대신 받기 — 화면은 <img src="api/sourcing/thumb?url=…"> 로 부른다.

    url 은 *.domeggook.com · *.domeme.com 의 https 이미지만 통과(그 밖은 400).
    item_no 만 오면 검색 캐시에서 그 상품의 썸네일 주소를 찾아 쓴다.
    로그인 없이 부를 수 있다(공개 썸네일이라 <img> 요청에 X-User 를 실을 수 없다).
    """
    url = _thumb_url(request.args.get("url"))
    if not url:
        item_no = _item_no(request.args.get("item_no"))
        if item_no:
            conn = db()
            try:
                url = _thumb_from_cache(conn, item_no)
            finally:
                conn.close()
    if not url:
        return jsonify(ok=False, code="BAD_REQUEST",
                       error="도매매 이미지 주소가 아닙니다."), 400
    try:
        res = requests.get(url, timeout=THUMB_TIMEOUT, stream=True,
                           headers={"User-Agent": "nyangamo/1.0",
                                    "Referer": "https://domeggook.com/"})
    except Exception:
        return jsonify(ok=False, code="UPSTREAM_ERROR",
                       error="이미지를 받지 못했습니다."), 502
    try:
        if not res.ok:
            return jsonify(ok=False, code="NOT_FOUND",
                           error="이미지를 찾지 못했습니다."), 404
        mime = (res.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        opaque = (not mime) or mime in THUMB_OPAQUE_MIME
        if not opaque and mime not in THUMB_MIME:
            return jsonify(ok=False, code="BAD_CONTENT",
                           error="이미지가 아닙니다."), 502
        raw = b""
        for chunk in res.iter_content(16384):
            raw += chunk
            if len(raw) > THUMB_MAX_IN:
                break
    finally:
        res.close()
    if not raw:
        return jsonify(ok=False, code="NOT_FOUND",
                       error="이미지를 찾지 못했습니다."), 404
    if len(raw) > THUMB_MAX_IN:
        return jsonify(ok=False, code="TOO_LARGE", error="이미지가 너무 큽니다."), 502
    data, out_mime = _thumb_small(raw)
    if not out_mime:
        # Pillow 로 줄이지 못했다(없거나 변환 실패) — 그래도 진짜 이미지일 때만 넘긴다.
        # 헤더가 octet-stream 이어도 여기서 내용으로 걸러지므로 비이미지는 그대로 502.
        out_mime = _thumb_image_mime(raw)
        if not out_mime:
            return jsonify(ok=False, code="BAD_CONTENT",
                           error="이미지가 아닙니다."), 502
        if len(data) > THUMB_MAX_OUT:
            return jsonify(ok=False, code="TOO_LARGE", error="이미지가 너무 큽니다."), 502
    resp = make_response(data)
    resp.headers["Content-Type"] = out_mime
    resp.headers["Cache-Control"] = "public, max-age=86400"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


# ⛔ 발주 라우트(/api/order/owner · /api/order/settings)를 되살리지 말 것 — 발주·CS 는 주문허브 한 곳
