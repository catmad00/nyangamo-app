# nyangamo_sign.py — «피클의 스크립트가 불렀나»를 가리는 서명. 앱(app/)과 스크립트(scripts/live_signal.py)가 같은 파일을 쓴다.
# mini-app call 은 헤더를 싣지 못해 토큰으로 가릴 수 없다. 앱이 회원마다 열쇠를 만들어 주고, 스크립트는 열쇠 대신 서명만 싣는다.
# 화면과 스크립트를 가르는 표시다 — 누구의 자료인지는 늘 X-User 가 정한다.
import hashlib
import hmac

BY_FIELD = "_by"            # GET 은 쿼리, 나머지는 본문의 칸
BY_KEEP = 15 * 60           # 초 — 서명한 때와 이만큼 어긋나면 받지 않는다


def by_sign(key, method, path, at):
    text = "%s /%s %d" % (method.upper(), path.split("?")[0].strip("/"), at)
    return "%d.%s" % (at, hmac.new(key.encode(), text.encode(), hashlib.sha256).hexdigest())


def by_signed(key, method, path, mark, now):
    at = mark.split(".")[0] if isinstance(mark, str) else ""
    if not key or not (at.isascii() and at.isdigit() and len(at) < 12) or abs(now - int(at)) > BY_KEEP:
        return False
    return hmac.compare_digest(by_sign(key, method, path, int(at)).encode(), mark.encode())
