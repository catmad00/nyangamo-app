#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""기본 전송 직전 확인 — 전송 대기 목록을 읽기 «전에» 한 번. 정밀은 precise_run.py send 가 스스로 한다.

    python3 scripts/presend.py

- 상품명 금칙어: 걸린 상품은 앱에 까닭을 적고 이번 전송에서 뺀다. 이름을 여기서 고치지 않는다.
- 제한 단어: 회원이 고친 이름과, 기억해 둔 규칙을 댄 이름을 스피드고에 먼저 적는다.
- 공급가: 스피드고의 지금 값을 읽어 앱 값과 맞춘다 — 판매가 단계(템플릿)와 남는 돈이 그 값으로 다시 셈된다.
마켓 등록 한도는 앱이 대기 목록을 내줄 때 스스로 본다. 확인하지 못한 것이 있어도 전송은 막지 않고 알린다.
종료코드: 0 이어서 대기 목록을 읽는다 · 2 사용법·계정 · 3 연결 실패 · 4 로그인 실패 · 10 보낼 것이 없음
"""
from __future__ import annotations

import sys

import speedgo_mybox_edit as sme
from nyangamo_api_client import NyangamoClient, NyangamoError
from nyangamo_set import EXIT_NETWORK, Halt, _set_biz, app_call

EXIT_AUTH, EXIT_NONE = 4, 10


def call(app, method, path, body=None):
    got = app(method, path, body)
    if not got.get("ok"):
        raise Halt(EXIT_NETWORK, "앱에 확인하지 못했습니다: %s — 같은 명령을 다시 실행하세요." % (got.get("error") or got.get("code")))
    return got


def banned(app, items, client, biz) -> tuple[set, list]:
    """금칙어가 든 상품은 까닭을 적어 대기에서 내린다 → (내린 id, 알릴 줄)."""
    try:
        got = client.ban_check([i["title"] or i["item_no"] for i in items], chunk=True, truncate=True, biz_id=biz or None)
    except (NyangamoError, ValueError) as exc:
        return set(), ["금칙어를 확인하지 못했습니다(%s) — 그대로 보냅니다" % str(exc)[:80]]
    off, said = set(), []
    for row in got["results"]:
        k = row.get("text_index")
        if row.get("ok", True) or not isinstance(k, int) or k >= len(items):
            continue
        words = " · ".join(dict.fromkeys(str(h.get("word") if isinstance(h, dict) else h) for h in row.get("hits") or []))
        call(app, "POST", "api/curation/send-queue/ack", {"ids": [items[k]["id"]], "status": "failed", "note": "상품명 금칙어 «%s» — 이름을 고친 뒤 보내 주세요" % words[:40]})
        off.add(items[k]["id"])
        said.append("금칙어로 뺌: %s (%s)" % (items[k]["item_no"], words))
    if (got.get("checked") or {}).get("ban") == "unavailable":
        said.append("금칙어 목록 일부를 읽지 못했습니다 — 읽은 것으로만 확인했습니다")
    return off, said


def supply(app, nos, editor) -> list:
    """지금 공급가를 앱에 맞춘다 → 알릴 줄. 화면을 못 읽은 상품은 알리기만 한다."""
    editor.ensure_login()
    now, why = editor.supply(nos)
    changed = call(app, "POST", "api/curation/supply", {"items": [{"item_no": n, "price": p} for n, p in now.items()]})["changed"] if now else []
    lost = [n for n in nos if n not in now]
    return ["공급가가 바뀜: %s %s원 → %s원" % (c["item_no"], format(c["before"] or 0, ","), format(c["price"], ",")) for c in changed] \
        + (["마이박스에서 공급가를 읽지 못한 상품: %s (%s) — 품절이거나 빠졌을 수 있으니 마이박스에 있는지 보고 보냅니다" % (" ".join(lost), why)] if lost else [])


def reword(app, editor) -> list:
    """회원이 고친 이름과, 기억한 제한 단어를 댄 이름을 스피드고에 적는다 → 알릴 줄. 못 적은 상품은 대기에서 내린다 — 옛 이름으로 가면 또 막힌다."""
    got = app("POST", "api/words/check", {"queue": True})
    if not got.get("ok"):
        if got.get("code") in ("HTTP_404", "NOT_FOUND") or "404" in str(got.get("error")):      # 이 창구가 없는 앞 판 앱
            return []
        raise Halt(EXIT_NETWORK, "제한 단어를 확인하지 못했습니다(%s) — 옛 이름으로 나갈 수 있어 보내지 않습니다. 한 번 더 부르고, 또 이러면 멈추고 알립니다" % (got.get("error") or got.get("code")))
    said, saved = [], []
    for r in got.get("rename") or []:
        try:
            res = sme.run(editor, r["item_no"], sme.Edits(name=r["name"]), confirm=True, upload_only_file=None, extra_file=None, allow={"itemName"})
            why = "저장 뒤에도 옛 이름" if res.mismatches else ""
        except sme.SpeedgoError as exc:
            if exc.code == EXIT_AUTH:
                raise Halt(EXIT_AUTH, "스피드고 로그인이 안 됩니다: %s" % exc.message) from None
            why = exc.message
        if why:
            call(app, "POST", "api/curation/send-queue/ack", {"ids": [r["id"]], "status": "failed", "note": "고친 이름을 스피드고에 저장하지 못했어요"})
            said.append("이름을 고치지 못해 뺌: %s (%s)" % (r["item_no"], why))
        else:
            saved.append(r["id"])
            said.append("이름 고침: %s → %s" % (r["item_no"], r["name"]))
    if saved:
        call(app, "POST", "api/words/check", {"saved": saved})
    return said


def check(app=app_call, editor=None, client=None, account=None) -> str:
    biz = (account or (lambda: _set_biz(app, "")))()        # 금고 계정이 지금 사업자와 다르면 여기서 멈춘다
    waiting = lambda: [i for i in call(app, "GET", "api/curation/send-status")["items"] if i["send_state"] == "queued"]
    if not waiting():
        raise Halt(EXIT_NONE, "확인할 상품이 없습니다 — 그대로 대기 목록을 읽으세요.")
    ed = editor or sme.Editor()
    words, items = reword(app, ed), waiting()                # 이름을 고친 뒤의 목록
    if not items:
        return "\n".join(words + ["보낼 상품이 없습니다."])
    off, said = banned(app, items, client or NyangamoClient(), biz)
    nos = list(dict.fromkeys(i["item_no"] for i in items if i["id"] not in off))
    for k in range(0, len(nos), 50):
        try:
            said += supply(app, nos[k:k + 50], ed)
        except sme.SpeedgoError as exc:
            if exc.code == EXIT_AUTH:
                raise Halt(EXIT_AUTH, "스피드고 로그인이 안 됩니다: %s" % exc.message) from None
            said.append("지금 공급가를 읽지 못했습니다(%s) — 판매가는 스피드고가 지금 공급가로 셈합니다" % exc.message)
            break
    return "\n".join(["확인한 상품 %d개 · 보낼 상품 %d개" % (len(items), len(nos))] + words + said + ["이어서 대기 목록을 읽어 보냅니다." if nos else "보낼 상품이 없습니다."])


def main() -> int:
    if len(sys.argv) > 1:
        print(__doc__)
        return 2
    try:
        print(check())
        return 0
    except Halt as exc:
        print(str(exc))
        return exc.code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
