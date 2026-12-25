# nyangamo_biz.py — 도매매 아이디 하나 → 냥허브 사업자. 앱(app.py 조각)과 스크립트가 같은 파일을 읽는다 — 다른 조각·라이브러리에 기대지 않는다.

BIZ_WHY = {
    "none": "냥허브에 도매매 아이디 %s 사업자가 없어요 — 냥허브 [주문허브] 설정에서 사업자의 도매매 아이디를 넣어 주세요.",
    "empty": "냥허브 사업자에 도매매 아이디가 비어 있어요 — 냥허브 [주문허브] 설정에서 그 사업자에 도매매 아이디 %s 를 넣어 주세요.",
    "many": "냥허브에 도매매 아이디 %s 사업자가 둘 이상이에요 — 냥허브 [주문허브] 설정에서 하나만 남겨 주세요.",
    "choose": "도매매 아이디 %s 를 어느 사업자에 연결할지 아직 정하지 않았어요 — 냥아모 앱 맨 위 «사업자를 연결해 주세요»에서 한 번 골라 주세요.",
    "other": "그 사업자는 도매매 아이디 %s 의 사업자가 아니에요 — 사업자는 도매매 아이디로 저절로 정해져요.",
}


def domeme_mask(domeme_id):
    return domeme_id[:3 if len(domeme_id) > 5 else 1] + "***"


def biz_why(why, domeme_id):
    return BIZ_WHY[why] % domeme_mask(domeme_id)


def match_biz(rows, domeme_id, wanted=""):
    """서버가 정해 주지 않을 때(biz_connect 가 없는 옛 서버)만 쓴다. 보이는 사업자 [{id, name, domeme_id}] 에서 이 도매매 아이디의 것 → (사업자 | None, 까닭 "" | none | empty | many | other).

    같은 아이디(대소문자 무시)만. 빈 아이디는 같다고 보지 않는다 — 하나뿐인 사업자의 아이디가 비었으면 저절로 붙이지 않고 empty(회원이 연결한다).
    """
    key = str(domeme_id or "").strip().lower()
    of = lambda row: str(row.get("domeme_id") or "").strip().lower()
    mine = [r for r in rows if of(r) == key] if key else []
    if wanted:
        hit = next((r for r in mine if r["id"] == wanted), None)
        return hit, "" if hit else "other"
    return (mine[0], "") if len(mine) == 1 else (None, "many" if mine else "empty" if key and len(rows) == 1 and not of(rows[0]) else "none")
