"""냥아모 미니앱 백엔드 — catmad.kr/pickle-api.php 1차 계약 프록시.

원칙
- 미니앱 페이지는 네트워크가 막혀 있으므로 catmad.kr 는 전부 이 백엔드가 부른다.
- 개인 데이터(앱 토큰·권한 캐시·보유 rev)는 전부 X-User 컬럼으로 격리한다(DATA_DIR/nyangamo.db).
- /api/load 는 토큰도 본문도 개인 데이터도 싣지 않는다. health 결과와 기본 안내만.
- 프롬프트 본문(content)은 받지도, 저장하지도, 돌려주지도 않는다. 화이트리스트로 걸러낸다.
- catmad.kr 미배포(404·연결 실패)여도 크래시 없이 상태 JSON 을 돌려준다.
- 플랫폼은 피클/뮤즈/웹을 가린다(NYANGAMO_PLATFORM). 피클에서는 X-User 필수 규칙을 그대로 두고,
  뮤즈·웹에서만 플랫폼 세션으로 신원을 만든다 — 자세한 정책은 "플랫폼 어댑터" 절 참고.
"""

# 모듈 나눔 — 피클 미니앱 백엔드 업로드가 파일당 약 256KB 라 기능별 조각으로 나눈다.
# 조각을 이 순서대로 이 모듈의 이름공간에 그대로 읽어 들인다 — 예전 한 파일과 실행 순서·이름이 같아서
# `import app`(테스트·scripts/preview_local.py)와 mock.patch.object(app, …) 가 그대로 통하고, 조각끼리
# 서로 부르는 함수(앞 절이 뒤 절 함수를 쓰는 곳이 많다)도 import 순환 없이 그대로 돈다.
# 새 절은 맞는 조각에 넣고, 조각이 240KB 를 넘으면 또 나눈다(tests/test_app.py TestDeployFiles 가 지킨다).
import os

_NYANGAMO_PARTS = ("nyangamo_core.py", "nyangamo_biz.py", "nyangamo_sign.py", "nyangamo_hub.py", "nyangamo_price.py", "nyangamo_gift.py",
                   "nyangamo_curation.py", "nyangamo_words.py", "nyangamo_setup.py", "nyangamo_sets.py", "nyangamo_start.py", "nyangamo_precise.py", "nyangamo_pairs.py", "nyangamo_precise_auto.py", "nyangamo_send.py", "nyangamo_cpattrs.py", "nyangamo_precise_pay.py", "nyangamo_orderkey.py")
for _nyangamo_part in _NYANGAMO_PARTS:
    _nyangamo_part = os.path.join(os.path.dirname(os.path.abspath(__file__)), _nyangamo_part)
    with open(_nyangamo_part, encoding="utf-8") as _nyangamo_fp:
        exec(compile(_nyangamo_fp.read(), _nyangamo_part, "exec"), globals())
del _nyangamo_part, _nyangamo_fp
