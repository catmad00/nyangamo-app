#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""짝 찾기 — 메인 상품마다 같은 공급사의 추가 상품 전체에서 가장 어울리는 하나를 정한다. 기본 세트와 정밀모드가 같은 기준·같은 금액 한도로 쓴다.

    python3 scripts/pair_find.py next [--kind basic|adv] [--ahead] [--mains N] [--no N]   다음에 만들 몫의 메인 상품을 낸다(이미 정한 상품은 빠진다 · --no = 회원이 고른 메인 상품 하나의 후보 여럿)
    python3 scripts/pair_find.py words --file words.json   같이 쓸 물건의 낱말을 넣는다 → 공급사 전체에서 찾아 값·출고지·품절을 거른 짧은 후보를 낸다
    python3 scripts/pair_find.py rank --file rank.json     고른 후보를 넣는다 → 옵션·재고를 확인하고 사진 시트를 낸다
    python3 scripts/pair_find.py look --file look.json     사진 판정을 넣는다 → 아닌 짝은 다음 후보로 바꿔 다시 시트, 다 정해지면 저장
    (정밀) 끝에 찍히는 precise_run.py pairs --count 로 메인 상품 개수·크기를 적으며 올린다. --file 은 JSON 글 그대로 · «-»(표준입력) · 파일 경로

AI 는 공급사 목록을 읽지 않는다 — 무엇이 어울리는지만 정하고 찾기·거르기는 여기서 한다(목록을 통째로 읽히면 메인 20개에 9만 토큰이 든다).
같은 메인 상품은 한 번만 매긴다(앱 pair_marks). 세트권을 쓰지 않는다. 종료코드 0 = 정해졌거나 나온 글대로 이어서 · 3 = 같은 명령을 다시 · 10 = 할 것이 없음.
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import sys
import time

from concurrent.futures import ThreadPoolExecutor

import goods_page as gp
import login_sets
import nyangamo_set as ns
from speedgo_check import on_sale
from speedgo_mybox_delete import EXIT_AUTH, SpeedgoError
from nyangamo_set import Halt, app_call, read_json, write_json

ME = "python3 scripts/pair_find.py"
EXIT_USAGE, EXIT_NETWORK, EXIT_NONE = 2, 3, 10
MAINS, MAINS_MAX, SUPPLIERS = 9, 30, 3   # 정밀이 한 번에 보는 메인 상품과 공급사 — 앱이 «몇 짝을 찾아라»를 주면 그 수에 맞춘다(spread)
SHORT = 10                               # 메인 상품마다 보여 주는 후보
REFILL = 6                               # 이미 판매 중인 메인 상품을 빼고 다시 채우는 횟수
TRIES = 4                                # 메인 상품마다 보는 후보
ROUNDS = 4                               # 사진 시트를 다시 내는 횟수 — 그래도 안 맞으면 «어울리는 짝이 없음»
KEEP_PAIRS = 2 * 3600                    # 올리지 않은 짝 파일을 이어 쓰는 시간 — 지난 것을 되살리지 않는다
CHECK = 8                                # 한 번에 확인할 짝(상세 16개 안 — 응답 8초)
PER_SHEET, COLS, TILE = 12, 4, 180
PER_LOOK = 6                             # 정밀은 시트 한 장씩 판정한다 — 정해진 짝이 앱에 바로 올라간다
FRESH = 1800                             # 초 — 이보다 오래전에 정한 짝은 만들기 직전에 다시 확인한다
BRIEF = 26                               # 후보로 보여 주는 제목 길이
PAGES = 12                               # 추가 상품 목록 쪽(100개씩)
VARIANT = re.compile(r"\([^)]*\)|\[[^\]]*\]|\d+(?:\.\d+)?\s*(?:mm|cm|ml|kg|g|l|m|p|호|종|색|개입|개|매|장|인용|단|구|인치)?|"
                     r"블랙|화이트|그레이|네이비|베이지|핑크|브라운|레드|블루|그린|옐로우|퍼플|민트|아이보리|투명|검정|흰색|회색|대형|중형|소형|특대|미니|랜덤|색상|\b(?:xs|s|m|l|xl|xxl)\b", re.I)
# 손님이 골라야 맞는 치수(신발 250·250-255mm, 옷 S~5XL·44~99)와 충전 단자·기종 — 하나로 정해 보내면 못 쓰는 사은품이 된다. FREE·ml·cm 는 아니다
SIZED = re.compile(r"(?<!\d)2[0-9][05]\s*(?:mm\b|[-~]\s*2[0-9][05]|$)|(?<![A-Za-z0-9])(?:XS|S|M|L|X{1,4}L|[2-6]XL)(?![A-Za-z0-9])|(?<!\d)(?:44|55|66|77|88|99)(?:반|\s*사이즈|$)|[58]\s*핀(?!셋)|(?<![A-Za-z])C\s*타입|라이트닝|(?:아이폰|갤럭시|에어팟|버즈)\s*[A-Za-z]*\d", re.I)
HOW_WORDS = """메인 상품마다 «같은 자리에서 같은 일에 같이 쓰는» 물건을 떠올려, 그 물건의 이름 낱말을 어울리는 순서로 10개쯤 적는다. 프로그램이 그 공급사 상품명에서 그 낱말을 찾는다.
- «파는 것»에 있는 이름을 먼저 쓰고, 거기 없어도 꼭 어울리는 것은 더 적는다.
- 상품명에 실제로 쓰일 짧은 이름으로(○ 보조배터리·넥워머·병솔 ✗ 겨울 용품·청소). 이것 없이는 아쉬운 것 → 같은 자리에서 함께 쓰는 것 → 닦고 보관하는 것 → 메인 상품으로 하는 그 일을 하는 동안이나 바로 앞뒤에 누구나 손이 가는 소모품·소품(운동할 때 → 수건, 책상 정리할 때 → 케이블 타이) 차례. 자리만 같은 물건은 적지 않는다. 메인 상품과 같은 물건은 적지 않는다."""
HOW_RANK = """메인 상품마다 후보에서 어울리는 순서로 최대 %d개를 고른다(똑같이 어울리면 검정·흰색·투명처럼 색을 덜 타는 생활 소품 먼저 — 색은 랜덤으로 보낸다. 그다음은 싼 것 먼저).
- 5 = 이것 없이는 아쉬운 짝(화로대+집게) · 4 = 같은 자리에서 함께 쓴다 · 3 = 그 메인 상품을 닦고 보관하는 데 쓰거나, 메인 상품으로 하는 그 일을 하는 동안이나 바로 앞뒤에 누구나 쓰는 소모품·소품(운동 → 땀 수건, 책상 정리함 → 케이블 타이).
- **가능하면 붙인다** — 5·4가 없으면 3을 후보 끝까지 찾는다. «메인 상품으로 ○○하면서(하기 전에·하고 나서 바로) 이것으로 △△한다»를 한 문장으로 말해 본다. ○○은 메인 상품이 하는 일, △△은 그 추가 상품이 본디 하는 일이고, 둘이 한 장면으로 이어져야 한다. 자리만 같고 하는 일이 다르면(같은 책상이라도 숫자를 세는 계산기와 먼지를 터는 솔), 이으려고 메인 상품에 없는 일을 끼워 넣어야 하면, 사는 사람(성별·나이·취미)만 비슷하거나 «집에서·겨울에»처럼 넓은 말로만 이어지면 고르지 않는다.
- 메인 상품에 이미 든 것 · 함께 쓰기에 개수가 모자라거나 크기가 안 맞는 것 · 맞아야 하는데 모르는 것 · 사이즈나 기종을 손님이 골라야 하는 것(옷·신발·케이스) · 메인 상품과 같은 물건은 뺀다. 끝까지 봐도 없을 때만 []."""
FROM = ("", "상품명", "옵션", "상세")          # 개수를 읽은 곳 — 앱이 아는 말
READ_FOR = 150                            # 초 — 상세를 읽는 시간. 남은 것은 AI 가 화면에서 본다
HOW_COUNT = """할 일: 메인 상품 개수와 크기 적기 — 아래 글로 확실하면 시트를 열지 않는다. 글에 없고 개수나 «맞아야 하는 크기»(신발·옷·끼우는 것)를 알아야 할 때만 그 상품의 시트를 연다.
- n = 한 번에 보내는 메인 상품 개수, from = 읽은 곳(«상품명»·«옵션»·«상세» 가운데 하나만, 그대로). 서로 다르거나 짐작이면 from 을 "" 로(최소 구매수량은 개수가 아니다). spec = 크기·구성 한 줄, 적힌 그대로.
- 추가 상품이 메인 상품 하나에 쓰기에 모자라거나 안 맞으면 "drop":true."""
HOW_LOOK = """칸마다 왼쪽 메인 상품 · 오른쪽 추가 상품. 같이 쓰거나, 메인 상품으로 하는 그 일을 하는 동안이나 바로 앞뒤에 쓰는 것이 한 장면으로 그려지면 ["이유 한 줄", "추가 상품 이름"], 자리만 같고 하는 일이 다르거나 · 이미 들어 있거나 · 상품명과 옵션에 적힌 개수·크기로는 메인 상품 하나에 쓰기에 모자라거나 안 맞거나 · 사진 속 물건이 이름과 다르거나 · 어느 쪽이든 유명 상표의 로고·글자나 캐릭터가 보이거나 · 맞아야 하는 크기인데 모르면 "no".
이유는 손님이 읽을 말. 이름은 원 상품명에 있는 단어로 «수식어+지칭어» 1~3단어·16자."""
HOW_CLEAN = """어울리는 짝인데 오른쪽 사진에 글자·다른 물건·손이 겹쳤거나 여러 개가 겹쳐 있으면 셋째 자리에 "no" 를 더 적는다: ["이유", "이름", "no"]. 짝을 버리는 것이 아니라, 똑같이 어울리는 다음 후보의 사진이 더 깨끗한지만 본다."""


def key_of(title: str) -> str:
    """색·크기만 다른 상품을 하나로 보는 열쇠."""
    return re.sub(r"[^가-힣a-z]", "", VARIANT.sub(" ", title.lower()))


def goods(pool: list) -> list:
    """이 공급사가 파는 물건의 이름만 — 상품명마다 낱말 하나(다른 낱말의 끝에 자주 나오는 것이 물건 이름이다: 쪽가위·꽃가위 → 가위)."""
    rows = [[w for w in re.findall(r"[가-힣]+", re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", s["title"].split("/")[0])) if len(w) > 1] for s in pool]        # 빗금 뒤는 검색용으로 되풀이한 낱말
    ends = collections.Counter(w[k:] for w in {w for row in rows for w in row} for k in range(len(w) - 1))
    return list(dict.fromkeys(max(reversed(row), key=lambda w: 0 if w[-1] in "용형식" else ends[w]) for row in rows if row))


def spot(word: str, title: str):
    """상품명에 그 물건이 있나 → 앞설수록 작은 값(낱말이 이름 끝에 오면 먼저 · 제목 앞쪽이 먼저) | None."""
    parts = re.findall(r"[가-힣a-z0-9]+", title.lower())
    ends = [k for k, p in enumerate(parts) if p.endswith(word)]
    if ends:
        return 0, ends[0]
    at = "".join(parts).find(word) if len(word) > 1 else -1         # 한 글자 낱말(솔·컵)은 이름 끝에서만
    return None if at < 0 else (1, at)


def brief(title: str, size: int = BRIEF) -> str:
    """짧은 제목 — 되풀이한 낱말과 공급사 꼬리표(-H·-T1)를 빼고 앞에서부터."""
    out = []
    for word in re.sub(r"\s*-[A-Z]{1,2}\d?(?=[/\s]|$)|[/,|·_]+", " ", title).split():
        if len(" ".join(out + [word])) > size and out:
            break
        if not any(word in w for w in out):
            out.append(word)
    return " ".join(out)


class Finder:
    def __init__(self, app=app_call, root=None, clock=time.time, photo=None, goods=None, live=None, page=None):
        self.app, self.root, self.clock = app, root or os.path.join(ns.ROOT, "pairs"), clock
        self.photo, self.goods = photo, goods or gp.gather
        self.page = page or (gp.read if goods is None else lambda no: {})      # 상품 화면의 글만 — 메인 상품의 옵션을 미리 본다
        self.live = live or on_sale                      # 이미 판매 중인 번호 — 정밀 메인 상품에서 뺀다
        self.dry = []                                    # 볼 메인 상품이 없던 공급사 — 앱이 하루 동안 다음 공급사부터 본다
        os.makedirs(self.root, exist_ok=True)

    def path(self, name):
        return os.path.join(self.root, name)

    def load(self):
        return read_json(self.path("state.json")) or {}

    def save(self, state):
        write_json(self.path("state.json"), state)

    def call(self, method, path, body=None):
        for n in range(3):
            got = self.app(method, path, body)
            if got.get("ok"):
                return got
            if got.get("code") not in ("NETWORK_ERROR", "UPSTREAM_ERROR", "BUSY", "RATE_LIMITED", "SERVER_ERROR"):
                break
            time.sleep(0 if self.photo else 2 * (n + 1))
        soon = got.get("feature_pending") or got.get("code") in ("NETWORK_ERROR", "UPSTREAM_ERROR", "BUSY", "RATE_LIMITED", "SERVER_ERROR")
        raise Halt(EXIT_NETWORK if soon else EXIT_USAGE, "결합할 상품을 찾지 못했습니다: %s — %s" % (got.get("error") or got.get("code"), "잠시 뒤 같은 명령을 다시 실행하세요." if soon else "멈추고 회원에게 알리세요."))

    def now(self, state, clear=False):
        """화면의 «상품결합 고르는 중 14/20»."""
        total = 0 if clear else len(state["mains"])
        self.app("POST", "api/pairs/now", {"kind": state["kind"], "done": sum(1 for m in state["mains"] if m["done"]), "total": total})

    # ---- 1. 메인 상품과 추가 상품 목록 ----
    def pages(self, path, key, stop=PAGES):
        rows, page, first = [], 1, None
        while page <= stop:
            got = self.call("GET", "%s&page=%d" % (path, page))
            first = first or got
            rows += got[key]
            if not got.get("has_more"):
                break
            page += 1
        return rows, first or {}

    def basic_mains(self, nos, queue_id, biz=""):
        """이 칸의 상품 → (아직 안 정한 것, 정해진 것 {번호: 결과}). 목록에서 못 찾은 상품은 짝 없이 간다."""
        rows, _ = self.pages("api/pairs/mains?kind=basic&queue_id=%d%s" % (queue_id, "&biz_id=" + biz if biz else ""), "mains", 30)
        have = {r["item_no"]: r for r in rows}
        done = {no: have[no]["mark"] if no in have else {"picks": [], "lost": True} for no in nos if no not in have or have[no]["mark"]}
        return [have[no] for no in nos if no not in done], done

    def spread(self, mains):
        """메인 상품을 몇 개 볼까 · 어느 공급사에서 · 예약이면 (대기열 차례, 한 번에 볼 공급사 수). 셋 중 하나쯤은 짝이 없으니 찾을 짝보다 넉넉히."""
        want = self.call("GET", "api/precise").get("want") or {}
        return (mains or min(MAINS_MAX, max(6, -(-want["find"] * 4 // 3))) if want.get("find") else mains or MAINS, {s["queue_id"] for s in want.get("suppliers") or []},
                (want.get("turn") or [], want.get("wide") or 1))

    def adv_mains(self, want, only=(), line=((), 1)):
        """짝을 찾을 메인 상품. 예약(line)은 대기열 차례대로 — 앞 공급사에 볼 것이 없으면 다음 공급사로 넘어간다.
        회원이 맞춤가공에서 찾을 때는 고른 공급사들(없으면 모두)에서 고르게, 덜 본 공급사부터. 공급사가 수백 개라도 볼 만큼만 연다."""
        rows, first = self.pages("api/pairs/mains?kind=adv", "mains", 1)
        turn, wide = line
        shops = [s for s in first.get("suppliers") or [] if s["mains"] and s["subs"] and s["state"] == "ready" and (not only or s["queue_id"] in only)]
        stuck = [s["supplier_name"] for s in first.get("suppliers") or [] if s.get("held") and (not only or s["queue_id"] in only)]
        if stuck:
            print("대기열의 세트가 모두 멈췄거나 도는 중이라 건너뛴 공급사 %d곳: %s" % (len(stuck), " · ".join(stuck[:5])))
        rest = sorted((s for s in shops if s["queue_id"] in turn), key=lambda s: turn.index(s["queue_id"])) if turn else sorted(shops, key=lambda s: s.get("seen") or 0)
        room, most, unread, dry, picked = [], wide if turn else max(SUPPLIERS, len(only)), [], [], []

        def more(need):                                  # 볼 만큼 찰 때까지 공급사를 연다
            while rest and (len(room) < most or sum(len(left) for *_, left in room) < need):
                s, rows, left, page, got = rest.pop(0), 0, [], 1, {}
                while len(left) < want and page <= PAGES:        # 앞쪽을 다 봤으면 뒤쪽까지
                    got = self.call("GET", "api/pairs/mains?kind=adv&queue_id=%d&page=%d" % (s["queue_id"], page))
                    rows, page = rows + len(got["mains"]), page + 1
                    unread.extend([s["supplier_name"]] if got.get("held_unread") else [])
                    left += [r for r in got["mains"] if not r["mark"] and r["cap"] >= r["floor"]]
                    if not got.get("has_more"):
                        break
                if left:
                    room.append((rows - len(left), len(room), left))
                elif not got.get("has_more") and not got.get("held_unread"):
                    dry.append(s)
        more(want)
        if not turn:
            room = sorted(room)[:most]
        for go in range(REFILL):                         # 이미 팔고 있는 상품을 빼고 모자란 만큼 다음 것으로 채운다
            if turn and go:
                more(want - len(picked))
            fresh = []
            while len(picked) + len(fresh) < want and any(left for *_, left in room):
                for *_, left in room:
                    if left and len(picked) + len(fresh) < want:
                        fresh.append(left.pop(0))
            sold = self.sold([m["item_no"] for m in fresh])
            sold |= self.unsold([m["item_no"] for m in fresh if m["item_no"] not in sold])
            picked += [m for m in fresh if m["item_no"] not in sold]
            if not sold:
                break
        if unread:
            print("멈춘 세트 안의 상품인지 다 읽지 못한 공급사: %s — 만들기 직전에 냥허브가 다시 봅니다." % " · ".join(dict.fromkeys(unread)))
        if turn and dry:
            print("만들 메인 상품이 없어 다음 공급사로 넘어갔습니다: %s" % " · ".join(s["supplier_name"] for s in dry[:5]))
            self.dry = [s["queue_id"] for s in dry]
        names = {s["queue_id"]: s for s in shops}
        return [dict(m, supplier_id=names[m["queue_id"]]["supplier_id"], supplier_name=names[m["queue_id"]]["supplier_name"]) for m in picked]

    def sold(self, nos):
        """이미 어느 마켓에든 올라가 있는 번호. 로그인이 안 되면 멈춘다 — 만들어도 보내지 못한다. 목록만 못 읽으면 알리고 간다(만들기 직전에 또 본다)."""
        try:
            got = self.live(nos) if nos else {}
        except (SpeedgoError, ValueError, OSError) as exc:
            if getattr(exc, "code", None) == EXIT_AUTH:
                raise Halt(EXIT_AUTH, "스피드고 로그인이 안 돼 짝을 찾지 않았습니다 — 이미 판매 중인 상품을 가릴 수 없고, 만들어도 보내지 못합니다: %s" % getattr(exc, "message", exc)) from None
            print("이미 판매 중인지 보지 못했습니다(%s) — 만들기 직전에 다시 봅니다." % str(getattr(exc, "message", exc))[:60])
            return set()
        if got:
            print("이미 판매 중이라 뺀 메인 상품: %s" % " ".join(got))
        return set(got)

    def unsold(self, nos):
        """옵션 때문에 스마트스토어가 받지 않을 번호 — 세트권과 그림을 쓰기 전에 거른다. 못 읽은 것은 그대로 둔다."""
        def one(no):
            try:
                return self.page(no).get("off") or ""
            except (gp.NoPage, OSError, ValueError):
                return ""
        with ThreadPoolExecutor(3) as pool:
            got = {no: why for no, why in zip(nos, pool.map(one, nos)) if why}
        if got:
            print("스마트스토어가 받지 않을 옵션이라 뺀 메인 상품: " + " · ".join("%s(%s)" % kv for kv in got.items()))
        return set(got)

    def one_main(self, no):
        """회원이 정밀모드에서 직접 고른 메인 상품 하나."""
        job = next((j for j in self.call("GET", "api/precise").get("jobs") or [] if j["item_no"] == no), None)
        if not job or "cands" not in job["todo"] or not job.get("queue_id"):
            raise Halt(EXIT_USAGE, "추가 상품을 찾을 상품이 아닙니다 — todo 를 다시 보세요.")
        return [dict({k: job.get(k) for k in ("item_no", "title", "price", "thumb", "queue_id", "cap", "supplier_id", "supplier_name")}, floor=300)]

    def subs(self, queue_id, mains):
        """그 공급사의 추가 상품 전체 — 이번 메인 상품과 색·크기만 다른 것은 뺀다."""
        rows, _ = self.pages("api/pairs/subs?queue_id=%d&max=%d" % (queue_id, max(m["cap"] for m in mains)), "subs")
        floor, skip, seen, out = min(m["floor"] for m in mains), {m["item_no"] for m in mains}, set(), []
        for r in rows:
            key = key_of(r["title"]) or r["item_no"]
            if r["price"] >= floor and r["item_no"] not in skip and key not in seen:
                seen.add(key)
                out.append(r)
        return out, len(rows)

    def open(self, kind, mains, one=False):
        """공급사마다 추가 상품 전체를 받아 두고(AI 에게는 안 보인다) 메인 상품만 낸다."""
        state = {"kind": kind, "began": int(self.clock()), "round": 0, "mains": [], "pool": {}, "subs": {}, "seen": 0, "looked": 0, "shown": {}, "one": one}
        caps = self.areas(state, [m["item_no"] for m in mains], {m["item_no"]: m["price"] for m in mains})
        mains = [dict(m, cap=caps.get(m["item_no"], m["cap"])) for m in mains]      # 배송비를 알면 한도가 바뀐다 — 목록을 받기 전에
        for qid in dict.fromkeys(m["queue_id"] for m in mains):
            group = [m for m in mains if m["queue_id"] == qid]
            subs, _ = self.subs(qid, group)
            state["pool"][str(qid)], state["seen"] = subs, state["seen"] + len(subs)
            for m in group:
                state["mains"].append(dict(m, id="M%d" % (len(state["mains"]) + 1), words=[], short=[], picks=[], tried=[], at=0, ok=[], done=not subs, seen=len(subs), mark=None))
        self.now(state)
        if all(m["done"] for m in state["mains"]):
            return self.finish(state)
        return self.ask(state, self.words_text(state, [m for m in state["mains"] if not m["done"]]))

    def ask(self, state, text):
        """AI 가 할 일 — 끊겼다 다시 시작해도 같은 글이 나오게 적어 둔다."""
        state["todo"] = text
        self.save(state)
        return text

    # ---- 2. 낱말 → 짧은 후보 ----
    def words_text(self, state, mains):
        lines = ["할 일: 짝 고르기 — 메인 상품 %d개" % len(mains), HOW_WORDS]
        for qid in dict.fromkeys(str(m["queue_id"]) for m in mains):
            lines += ["%s %s" % (m["id"], brief(m["title"], 44)) for m in mains if str(m["queue_id"]) == qid] + ["  파는 것: " + " ".join(goods(state["pool"][qid]))]
        return "\n".join(lines
                         + ["적어서 %s words --file '{\"M1\":[\"보조배터리\",\"넥워머\"],\"M2\":[]}'" % ME])

    def left(self, state, data):
        """아직 안 정한 메인 상품 — 판정에 빠진 것이 있으면 멈춘다."""
        if not state.get("mains") or state.get("saved"):
            raise Halt(EXIT_USAGE, "고르던 결합이 없습니다 — next 부터.")
        todo = [m for m in state["mains"] if not m["done"]]
        lost = [m["id"] for m in todo if not isinstance(data, dict) or not isinstance(data.get(m["id"]), list)]
        if lost:
            raise Halt(EXIT_USAGE, "빠진 메인 상품이 있습니다: %s — 맞는 것이 없으면 [] 로 적으세요." % " ".join(lost))
        return todo

    def areas(self, state, nos, prices=None):
        """출고지와 배송비를 모르는 상품만 묻는다(앱이 기억한다). 못 읽은 것은 모르는 채로 둔다 — 짝 확인이 다시 본다. → prices 를 준 메인 상품의 한도"""
        known, ship, caps = state.setdefault("areas", {}), state.setdefault("ship", {}), {}
        nos = [n for n in dict.fromkeys(nos) if n not in known]
        while nos:
            got = self.call("POST", "api/pairs/areas", dict({"kind": state["kind"], "nos": nos[:400]}, **({"prices": {n: prices[n] for n in nos[:400]}} if prices else {})))
            ship.update(got.get("ship") or {}, guess=got.get("ship_guess") or 0)
            caps.update(got.get("caps") or {})
            known.update(got["items"], **{n: None for n in got["unread"]})
            rest = [n for n in nos if n not in known]
            if len(rest) == len(nos):
                break
            nos = rest
        return caps

    @staticmethod
    def fits(state, m, item_no, price):
        """한도 안인가 — 한 상자로 보낼 때 더 비싼 배송비가 붙는 몫까지(앱 gift_cost 와 같은 셈)."""
        ship = state.get("ship") or {}
        base = ship.get(m["item_no"], ship.get("guess", 0))
        return m["floor"] <= price and price + max(0, ship.get(item_no, base) - base) <= m["cap"]

    def found(self, state, m):
        """낱말마다 번갈아 한 개씩 — 한 낱말이 자리를 다 차지하지 않게. 값·출고지·품절은 여기서 거른다."""
        areas, home, lines = state.get("areas") or {}, (state.get("areas") or {}).get(m["item_no"]), []
        for word in m["new"]:
            hits = []
            for s in state["pool"][str(m["queue_id"])]:
                at = spot(word, s["title"]) if self.fits(state, m, s["item_no"], s["price"]) and s["item_no"] not in m["tried"] else None
                area = areas.get(s["item_no"])
                if at and not (area is not None and (not area or home and area != home)):
                    hits.append((at, s["price"], s["item_no"], s))
            lines.append([h[-1] for h in sorted(hits, key=lambda h: h[:3])])
        out = []
        for k in range(SHORT):                           # 낱말마다 하나씩 돌아가며 — 자리가 남으면 더
            for hits in lines:
                if k < len(hits) and hits[k] not in out:
                    out.append(hits[k])
        return out[:SHORT]

    def words(self, data):
        state = self.load()
        todo = self.left(state, data)
        for m in todo:
            m["new"] = [w for w in dict.fromkeys(re.sub(r"[^가-힣a-z0-9]", "", str(w).lower()) for w in data[m["id"]][:14]) if w and w not in m["words"]]
        self.areas(state, [m["item_no"] for m in todo])
        for m in todo:                                   # 본품이 품절이거나 묶음배송이 안 되면 후보를 볼 것도 없다
            if state["areas"].get(m["item_no"]) == "":
                m.update(done=True, off="main")
        todo = [m for m in todo if not m["done"]]
        for _ in range(3):                               # 출고지가 달라 빠진 자리를 다음 것으로 채운다
            self.areas(state, [s["item_no"] for m in todo for s in self.found(state, m)])
        ids = {s["item_no"]: k for k, s in state["subs"].items()}
        for m in todo:
            m["short"] = []
            for s in self.found(state, m):
                if s["item_no"] not in ids:
                    ids[s["item_no"]] = "S%d" % (len(ids) + 1)
                    state["subs"][ids[s["item_no"]]] = dict(s, queue_id=m["queue_id"])
                m["short"].append(ids[s["item_no"]])
            m["words"] += m.pop("new")
            m["done"] = not m["short"] and bool(state.get("again"))
        for m in state["mains"]:
            m.pop("new", None)
        todo = [m for m in todo if m["short"]]
        if not todo:
            return self.step(state)
        lines = ["할 일: 후보에서 고르기", HOW_RANK % TRIES]
        for m in todo:
            lines.append("%s %s" % (m["id"], brief(m["title"], 30)))
            lines += ["  %s %d %s" % (k, state["subs"][k]["price"], brief(state["subs"][k]["title"])) for k in m["short"]]       # 겹쳐도 제목째 — 번호만 적으면 놓친다
        return self.ask(state, "\n".join(lines + ["적어서 %s rank --file '{\"M1\":[[\"S12\",5],[\"S3\",4]],\"M2\":[]}'" % ME]))

    # ---- 3. 고른 후보 → 확인 → 사진 ----
    def rank(self, data):
        state = self.load()
        none, open_ = [], [m for m in state.get("mains") or [] if not m["done"]]
        some = isinstance(data, dict) and any(isinstance(data.get(m["id"]), list) for m in open_)
        for m in open_ if isinstance(data, dict) else []:      # 적지 않은 상품은 «맞는 것 없음» — 하나도 안 맞는 파일이면 left 가 멈춘다
            if m["id"] not in data and (some or not m["short"]):
                data[m["id"]] = []
                none += [m["id"]] if m["short"] else []
        bad = []
        for m in self.left(state, data):
            picks = []
            for row in data[m["id"]][:TRIES]:
                k, fit = (row[0], row[1]) if isinstance(row, list) and len(row) > 1 else (row, 0)
                if k not in m["short"] or not isinstance(fit, int) or not 3 <= fit <= 5:
                    bad.append("%s %s" % (m["id"], k))
                    continue
                picks.append(dict({x: state["subs"][k][x] for x in ("item_no", "title", "price", "thumb")}, fit=fit, why="", name=""))
            m.update(picks=sorted(picks, key=lambda p: -p["fit"]), at=0)      # 같은 점수면 적은 순서 그대로 — 점수보다 촘촘한 어울림이다
        if state.get("one") and state["mains"][0]["picks"]:      # 회원에게 보일 후보 여럿 — 후보마다 한 칸씩 본다
            m = state["mains"][0]
            state["mains"] = [dict(m, id="M%d" % (k + 1), picks=[p]) for k, p in enumerate(m["picks"])]
        self.save(state)
        said = "버린 줄(후보에 없는 번호·점수가 3~5 가 아님): %s\n" % " · ".join(bad) if bad else ""
        said += "적지 않아 «맞는 것 없음»으로 본 메인 상품: %s\n" % " ".join(none) if none else ""
        return said + self.step(state)

    def check(self, state):
        """지금 후보를 도매매 상세로 확인하고 안 되는 것은 다음 후보로 — 다 되거나 후보가 없을 때까지."""
        blind = 0
        while True:
            now = [m for m in state["mains"] if not m["done"] and m["at"] < len(m["picks"]) and not m["picks"][m["at"]].get("checked")]
            if not now:
                break
            got = {}
            for k in range(0, len(now), CHECK):
                pairs = [{"no": m["item_no"], "gift_no": m["picks"][m["at"]]["item_no"]} for m in now[k:k + CHECK]]
                for r in self.call("POST", "api/pairs/check", {"kind": state["kind"], "pairs": pairs})["items"]:
                    got[r["no"]] = r
            lost = 0
            for m in now:
                r, p = got.get(m["item_no"]) or {"reason": "unreadable"}, m["picks"][m["at"]]
                if r.get("ok") and not SIZED.search((r.get("opt_name") or "").strip()):
                    p.update(checked=True, **{k: r[k] for k in ("opt_code", "opt_name", "opt_count")})
                    if r.get("price"):
                        p["price"] = r["price"]
                    if not self.fits(state, m, p["item_no"], p["price"]):      # 옵션 값까지 더하니 상한을 넘는다
                        m["at"] += 1
                elif r.get("reason") == "unreadable":
                    lost += 1
                elif (r.get("reason") or "").startswith("main_"):
                    m.update(done=True, off=r["reason"])
                else:
                    m["at"] += 1
            self.save(state)
            blind = blind + 1 if lost else 0
            if blind >= 3:                               # 못 읽은 것을 «안 됨»으로 적지 않는다
                raise Halt(EXIT_NETWORK, "도매매 상세를 읽지 못했습니다(%d개) — 잠시 뒤 같은 명령을 다시 실행하세요." % lost)
        for m in state["mains"]:
            if not m["done"] and m["at"] >= len(m["picks"]):
                m["done"] = True

    def step(self, state):
        self.check(state)
        for m in state["mains"]:                         # 똑같이 어울리는 후보가 더 없다 — 사진이 덜 깨끗해도 가장 어울리던 짝을 쓴다(대표이미지는 그 사진을 보고 그린다)
            if m.get("spare") and not m["ok"] and (m["done"] or m["picks"][m["at"]]["fit"] < m["spare"]["fit"] or state["round"] >= ROUNDS):
                m.update(ok=[m.pop("spare")], done=True)
        self.save(state)
        self.tell(state)
        self.now(state)
        ask = [m for m in state["mains"] if not m["done"]]
        if ask and state["round"] < ROUNDS:
            return self.sheets(state, ask)
        return self.again(state) or self.finish(state)

    def again(self, state):
        """후보가 없었거나 고른 것이 모두 안 된 상품은 다른 낱말로 한 번만 더 찾는다. 후보를 보고도 고를 것이 없다고 한 상품은 단품이다."""
        dry = [m for m in state["mains"] if not m["ok"] and not m.get("off") and m["seen"] and (m["picks"] or not m["short"])]
        if state.get("again") or not dry or len(dry) < len(state["mains"]) and state.get("one"):
            return ""
        if state.get("one"):
            state["mains"] = dry = dry[:1]
        for m in dry:
            m.update(tried=[state["subs"][k]["item_no"] for k in m["short"]], picks=[], short=[], at=0, done=False)
        state.update(again=True, round=min(state["round"], ROUNDS - 2))
        self.now(state)
        return self.ask(state, "\n".join(["할 일: 다른 낱말로 한 번 더 찾기 — 아직 짝이 없는 상품. «파는 것»에서 다시 보고, 없으면 []."]
                                        + ["%s %s · 이미 찾은 낱말: %s" % (m["id"], brief(m["title"], 30), " ".join(m["words"])) for m in dry] + ["적어서 %s words --file '{\"M1\":[\"낱말\"]}'" % ME]))

    def sheets(self, state, ask):
        from PIL import Image
        from detail_top import draw_sheet
        photo, tiles, shown = self.photo, [], {}
        if not photo:
            from pair_check import photo
        for m in ask:
            p = m["picks"][m["at"]]
            left, right = photo(m["thumb"]), photo(p["thumb"])
            if not (left and right):                     # 사진을 못 보면 정하지 않는다 — 다음 후보로
                m["at"] += 1
                continue
            im = Image.new("RGB", (TILE * 2, TILE), "white")
            im.paste(left.resize((TILE, TILE)), (0, 0))
            im.paste(right.resize((TILE, TILE)), (TILE, 0))
            tiles.append((len(tiles) + 1, im))
            shown[str(len(tiles))] = m["id"]
        if not tiles:
            return self.step(state)
        files = []
        state["round"] += 1
        size = PER_LOOK if state["kind"] == "adv" and not state.get("one") else PER_SHEET
        for k in range(0, len(tiles), size):
            files.append(self.path("sheet%d-%d.jpg" % (state["round"], k // size + 1)))
            draw_sheet(tiles[k:k + size], files[-1], TILE * 2, COLS)
        lots = [files] if size == PER_SHEET else [[f] for f in files]
        nos = list(shown)
        rest = [[f, nos] if size == PER_SHEET else [f, nos[k * size:(k + 1) * size]] for k, f in enumerate(lots)]
        state.update(rest=rest, all=shown, looked=state["looked"] + len(tiles))
        return self.next_sheet(state)

    @staticmethod
    def whole(pick):
        """제목째와 보낼 옵션 — 개수·크기는 제목 끝에 적힌 것이 많아 줄이지 않는다."""
        return pick["title"] + (" · 옵션 %s" % pick["opt_name"] if pick.get("opt_name") else "")

    def next_sheet(self, state):
        files, nos = state["rest"].pop(0)
        shown = state["shown"] = {k: state["all"][k] for k in nos}
        by = {m["id"]: m for m in state["mains"]}
        return self.ask(state, "\n".join(["할 일: 사진으로 확인 — %s" % " · ".join(files), HOW_LOOK] + ([HOW_CLEAN] if state["kind"] == "adv" and not state.get("one") else []) + ["%s. %s + %s" % (k, by[i]["title"], self.whole(by[i]["picks"][by[i]["at"]])) for k, i in shown.items()]
                         + ["적어서 %s look --file '{\"1\":[\"실 끝을 바로 잘라요\",\"미니 가위\"],\"2\":\"no\"}'" % ME]))

    # ---- 3. 사진 판정 → 저장 ----
    def look(self, data):
        state = self.load()
        shown = state.get("shown") or {}
        fine = lambda v: v == "no" or isinstance(v, list) and (len(v) == 2 or len(v) == 3 and v[2] == "no" and state["kind"] == "adv") and str(v[0]).strip()
        if not shown or not isinstance(data, dict) or set(shown) - set(data) or not all(fine(data[k]) for k in shown):
            raise Halt(EXIT_USAGE, "시트의 모든 칸(%s)을 [\"이유\",\"이름\"] 이나 \"no\" 로 적으세요." % (" ".join(shown) or "없음"))
        by = {m["id"]: m for m in state["mains"]}
        for k, i in shown.items():
            m = by[i]
            pick = dict(m["picks"][m["at"]], why="같이 씀|" + str(data[k][0]).strip(), name=str(data[k][1]).strip()) if data[k] != "no" else None
            if pick and (len(data[k]) == 2 or state.get("one")):
                m.update(ok=[pick], done=True)
                m.pop("spare", None)
            else:
                m["at"] += 1
                if pick and not m.get("spare"):
                    m["spare"] = pick
        state["shown"] = {}
        self.save(state)
        self.tell(state)
        if state.get("rest"):
            self.now(state)
            return self.next_sheet(state)
        return self.step(state)

    def rows(self, mains):
        return [dict({k: m.get(k) for k in ("item_no", "title", "price", "thumb", "supplier_id", "supplier_name", "queue_id")}, count={"n": 1, "from": ""}, spec="", pics=[], cands=m["ok"]) for m in mains]

    def tell(self, state):
        """정해진 짝부터 앱에 올린다 — 회원 화면의 빈 자리가 하나씩 찬다. 개수와 사진은 끝에 채워 다시 올린다. 못 올려도 끝에 다시 가니 멈추지 않는다."""
        new = [m for m in state["mains"] if m["ok"] and not m.get("told")] if state["kind"] == "adv" and not state.get("one") else []
        if new and self.app("POST", "api/precise/pairs", {"items": self.rows(new)}).get("ok"):
            for m in new:
                m["told"] = True
            self.save(state)

    def finish(self, state):
        for m in state["mains"]:
            m["done"] = True
        if state.get("one"):
            return self.finish_one(state)
        rows = [dict({k: m[k] for k in ("item_no", "title", "price", "seen", "queue_id")}, picks=m["ok"]) for m in state["mains"]]       # 짝을 못 짓는 상품도 적는다 — 다음에 다시 찾지 않게
        if rows and not state.get("saved"):
            self.call("POST", "api/pairs/save", {"kind": state["kind"], "items": rows})
        state.update(saved=True, took=state.get("took") or int(self.clock()) - state["began"])
        self.save(state)
        self.now(state, clear=True)
        good, off = [m for m in state["mains"] if m["ok"]], [m for m in state["mains"] if m.get("off")]
        said = "상품결합을 다 정했습니다 — 결합 %d개 · 어울리는 추가 상품이 없어 단품 %d개%s · %d초 · 찾아본 추가 상품 %d개 · 사진으로 본 짝 %d개" % (
            len(good), len(state["mains"]) - len(good) - len(off), " · 품절이나 묶음배송 안 되는 메인 상품 %d개" % len(off) if off else "", state["took"], state["seen"], state["looked"])
        if state["kind"] == "basic":
            return said + "\n이어서 python3 scripts/nyangamo_set.py start"
        old, mine = read_json(self.path("pairs.json")) or {}, {m["item_no"] for m in good}
        left = [r for r in old.get("items") or [] if r["item_no"] not in mine] if not old.get("sent") and self.clock() - old.get("at", 0) < KEEP_PAIRS else []      # 앞 묶음을 올리기 전에 이어 찾았으면 채운 것까지 함께 남긴다
        rows = self.rows(good)
        told = self.details(rows)
        write_json(self.path("pairs.json"), {"at": int(self.clock()), "items": left + rows})
        if not rows:
            return said + "\n" + self.upload()
        return "\n".join([said, HOW_COUNT, told, "적어서 python3 scripts/precise_run.py pairs --file %s --count '{\"%s\":{\"n\":1,\"from\":\"상품명\",\"spec\":\"20×30cm\"}}' --done --next" % (self.path("pairs.json"), rows[0]["item_no"])])

    def upload(self):
        return "이어서 python3 scripts/precise_run.py pairs --file %s --done --next" % self.path("pairs.json")

    def details(self, rows):
        """메인·추가 상품의 상세를 동시에 읽어 사진 주소를 채우고 → AI 가 읽을 글. 못 읽었거나 시간이 넘으면 비워 두고 알린다."""
        end, got = time.time() + READ_FOR, {}

        def one(no):
            if time.time() > end:
                return "시간이 모자라 읽지 않음"
            try:
                return self.goods(no)
            except (gp.NoPage, OSError, ValueError) as exc:
                return str(exc)[:60]
        nos = list(dict.fromkeys(n for r in rows for n in [r["item_no"]] + [c["item_no"] for c in r["cands"]]))
        with ThreadPoolExecutor(3) as pool:
            got = dict(zip(nos, pool.map(one, nos)))
        out = []
        for r in rows:
            for name, x in [("메인 상품", r)] + [("  + 추가 상품", c) for c in r["cands"]]:
                g = got[x["item_no"]]
                if isinstance(g, dict):
                    x["pics"] = g["pics"][:gp.SHOWN]
                    out.append(gp.tell(g, name))
                else:
                    out.append("%s %s %s: 상세를 읽지 못했습니다(%s) — 화면에서 직접 봅니다" % (name, x["item_no"], x.get("title") or "", g))
        return "\n".join(out)

    def finish_one(self, state):
        found = [p for m in state["mains"] for p in m["ok"]]
        state["saved"] = True
        self.save(state)
        self.now(state, clear=True)
        write_json(self.path("cands.json"), {"items": found, "count": {"n": 1, "from": ""}})
        return "후보 %d개를 %s 에 적었습니다 — 메인 상품 개수(count)를 읽은 그대로 채워 cands 자리에 올리세요." % (len(found), self.path("cands.json"))


def fill_counts(have, data) -> None:
    """AI 가 적은 개수·크기를 짝 목록에 — 적지 않은 상품은 개수를 모르는 것으로 두고 앱이 회원에게 묻는다."""
    rows = {r["item_no"]: r for r in (have or {}).get("items") or []}
    if not rows or not isinstance(data, dict) or set(data) - set(rows) or not all(isinstance(v, dict) and type(v.get("n")) is int and v["n"] > 0 for v in data.values()):
        raise Halt(EXIT_USAGE, "상품번호(%s)마다 {\"n\":개수,\"from\":\"읽은 곳\",\"spec\":\"…\"} 로 적으세요." % (" ".join(rows) or "없음"))
    odd = sorted({str(v.get("from") or "") for v in data.values()} - set(FROM))
    if odd:
        raise Halt(EXIT_USAGE, "from 은 %s 가운데 하나이거나 \"\" 입니다(지금 %s)." % ("·".join(FROM[1:]), " ".join(odd)))
    for no, v in data.items():
        rows[no].update(count={"n": v["n"], "from": str(v.get("from") or "")}, spec=str(v.get("spec") or "")[:100])
        if v.get("drop") is True:
            rows[no]["cands"] = []


def ready(app, nos, queue_id, biz="", root=None):
    """기본 세트를 시작해도 되나 → ({번호: 결과} 모두 정해짐, '') | (None, 할 일 글). 서버가 목록을 따로 받지 않는 판이면 ({}, '')."""
    f = Finder(app, root)
    left, done = f.basic_mains(nos, queue_id, biz)
    if not left:
        return done, ""
    state = f.load()
    if state.get("kind") == "basic" and not state.get("saved") and {m["item_no"] for m in state["mains"]} == {m["item_no"] for m in left}:
        return None, state.get("todo") or f.step(state)
    return None, f.open("basic", left)


def recheck(app, done, now):
    """미리 정해 둔 짝을 만들기 직전에 새로 확인한다 → (안 되는 짝을 뺀 결과, 품절·내려간 메인 상품). 못 읽은 것은 그대로 둔다."""
    done, off = {no: dict(r, picks=[dict(p, main_price=r.get("price")) for p in r.get("picks") or []]) for no, r in done.items()}, []
    pairs = [{"no": no, "gift_no": p["item_no"]} for no, r in done.items() if now - (r.get("at") or 0) > FRESH for p in r["picks"]]
    for k in range(0, len(pairs), CHECK):
        got = app("POST", "api/pairs/check", {"kind": "basic", "pairs": pairs[k:k + CHECK], "fresh": True})
        for r in got.get("items") or []:
            if r["ok"] or r["reason"] == "unreadable":
                continue
            if r["reason"] in ("main_gone", "main_sold_out"):
                off.append(r["no"])
            done[r["no"]]["picks"] = [p for p in done[r["no"]]["picks"] if p["item_no"] != r["gift_no"]]
    return done, sorted(set(off))


def dry(f) -> str:
    """표시도 세트권도 쓰지 않고 — 지금 시작하면 어느 메인 상품이 냥허브에서 받아질 자리인지 읽기만 한다."""
    mains = f.adv_mains(*f.spread(6))        # 실제 시작과 같은 길 — 회원이 고른 공급사만
    return "\n".join(["마른 실행 — 만들 수 있는 메인 상품 %d개(아무것도 표시하거나 쓰지 않았습니다)" % len(mains)] + ["  대기열 %s %s | %s | %s" % (m["queue_id"], m["supplier_name"], m["item_no"], m["title"][:30]) for m in mains])


def command(f, a) -> str:
    if a.cmd == "dry":
        return dry(f)
    if a.cmd in ("words", "rank", "look"):
        return getattr(f, a.cmd)(ns.given(a.file))
    if a.ahead and not f.call("GET", "api/pairs/ahead").get("on"):
        raise Halt(EXIT_NONE, "«상품결합 미리 해 두기»가 꺼져 있습니다 — 미리 찾지 않습니다.")
    if a.no:
        return f.open("adv", f.one_main(a.no), one=True)
    if a.kind == "adv":
        mains = f.adv_mains(*f.spread(a.mains))
        if f.dry:
            f.app("POST", "api/pairs/now", {"kind": "adv", "dry": f.dry})
    else:
        block = f.call("GET", "api/sourcing/queue/peek").get("block") or {}
        mains = f.basic_mains([str(n) for n in block["nos"]], block["queue_id"])[0] if block.get("nos") and block.get("queue_id") else []
    if not mains:
        raise Halt(EXIT_NONE, "다음에 만들 상품의 결합은 이미 정해져 있습니다." if a.kind == "basic" else "새로 볼 메인 상품이 없습니다 — 공급사를 더 담거나 다음 목록을 기다립니다.")
    return f.open(a.kind, mains)


def main(argv=None, finder=None) -> int:
    p = argparse.ArgumentParser(description="짝 찾기 — 기본·정밀 공통")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("dry")
    n = sub.add_parser("next")
    n.add_argument("--kind", choices=("basic", "adv"), default="basic")
    n.add_argument("--ahead", action="store_true")
    n.add_argument("--no", default="")
    n.add_argument("--mains", type=int, default=0)
    for name in ("words", "rank", "look"):
        sub.add_parser(name).add_argument("--file", required=True)
    try:
        print(login_sets.shown(command(finder or Finder(), p.parse_args(argv))))
        return 0
    except Halt as exc:
        print(login_sets.shown(str(exc)))
        return exc.code


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
