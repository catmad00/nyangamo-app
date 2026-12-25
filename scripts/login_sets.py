#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""사업자별 로그인 세트 — 도매매 아이디 하나가 세트 하나. 고른 세트의 로그인만 쓰게 한다.

    python3 scripts/login_sets.py                       지금 세트와 적어 둔 세트
    python3 scripts/login_sets.py new                   사업자를 하나 더 — 금고에 쓸 이름과 할 일(--skip S2 = 그 이름은 다른 데 쓰는 중)
    python3 scripts/login_sets.py fill <세트> --vault "<금고 이름들>"   그 세트에 든 것은 넘어가고 없는 것만 한 번에 받기(안 쓰는 마켓은 --skip 마켓 · 브라우저에 저장된 처음 한 벌은 --site 마켓)
    python3 scripts/login_sets.py add <세트>            금고에 넣은 로그인을 세트로 적기(--changed = 이 세트의 도매매 아이디를 바꾼 것이 맞다고 회원이 확인함)
    python3 scripts/login_sets.py use <세트>            이 세트로 바꾸기 · use --biz "<사업자 별칭>" 은 그 사업자의 세트 찾기
    python3 scripts/login_sets.py market <마켓>         지금 세트의 마켓 로그인을 어디서 꺼내고 어디에 넣는지
      … market <마켓> --check                           넣은 마켓 아이디가 다른 세트와 겹치거나 전과 다른지(--same-ok · --changed = 회원이 맞다고 확인함)
    python3 scripts/login_sets.py hub <마켓>            주문허브의 빈 마켓 칸을 지금 세트의 금고 값으로 채우는 순서(저장은 회원이 누른다)
    python3 scripts/login_sets.py single                세트 기록을 지우고 예전처럼 한 벌로(금고는 그대로)

세트 이름은 base(이름 뒤에 아무것도 없는 처음 한 벌) · S2 · S3 … 이고 금고 이름은 `DOMEGGOOK_ID__S2` 처럼 뒤에 붙인다.
비밀번호 값은 쓰거나 찍지 않는다. 파일에는 도매매·마켓 아이디의 해시와 도매매 아이디 앞 몇 글자만 남긴다.
아이디는 앞뒤 빈칸을 떼고 대소문자를 맞춰 견준다.
종료코드: 0 정상 · 2 멈춤(출력대로) · 3 연결 실패 · 10 하는 일이 끝난 뒤 다시
"""
from __future__ import annotations

import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import install_config as cfg  # noqa: E402
from nyangamo_biz import domeme_mask  # noqa: E402

ME = "python3 scripts/login_sets.py"
READY = "guides/playbooks/start-ready.md"
BASE = "base"
SLOT_RE = re.compile(r"base|S[2-9]|S[1-9][0-9]")
MARKETS = {"smartstore": "스마트스토어", "coupang": "쿠팡", "elevenst": "11번가", "esm": "G마켓·옥션", "lotteon": "롯데ON"}
# 주문허브에 아이디·비밀번호로 넣는 마켓 → 금고 이름의 앞말. 쿠팡·11번가·롯데ON 은 API 키라 speedgo_market_import.py 가 한다
HUB_FILL = {"smartstore": ("스마트스토어", "SMARTSTORE"), "esm": ("G마켓·옥션", "ESM"), "toss": ("토스쇼핑", "TOSS"), "kakao": ("카카오", "KAKAO"), "ably": ("에이블리", "ABLY"),
            "zigzag": ("지그재그", "ZIGZAG"), "ownerclan": ("오너클랜", "OWNERCLAN"), "domeggook": ("도매꾹", "DOMEGGOOK"), "domeme_buy": ("도매매 자동화(발주·송장)", "DOMEGGOOK")}
HUB_PAGE = "https://catmad.kr/pages/tools/order-hub.php"
EXIT_OK, EXIT_USAGE, EXIT_NETWORK, EXIT_AGAIN = 0, 2, 3, 10


def _path() -> str:
    return os.environ.get("NYANGAMO_LOGIN_SETS") or cfg.state_path("login_sets.json")       # {now: 세트, sets: {세트: {key: 아이디 해시, mask: 앞 몇 글자, markets: {마켓: 아이디 해시}, vault: {마켓: yes·no·skip}}}}


def load() -> dict:
    data = cfg.read_json(_path())
    sets = {k: v for k, v in (data.get("sets") or {}).items() if SLOT_RE.fullmatch(k) and isinstance(v, dict) and v.get("key")} if isinstance(data.get("sets"), dict) else {}
    return {"now": data["now"], "sets": sets} if data.get("now") in sets else {"now": "", "sets": sets}


def name(what: str, slot: str) -> str:
    """금고 «이름 있는 비밀»의 이름."""
    return what if slot == BASE else f"{what}__{slot}"


def prefix(slot: str = "") -> str:
    """명령 앞에 붙일 말 — 어느 세트든 스크립트가 읽는 이름은 같다."""
    slot = slot or load()["now"] or BASE
    return " ".join(f'{k}="${name(k, slot)}"' for k in ("DOMEGGOOK_ID", "DOMEGGOOK_PW"))


def remember(key: str, login: str) -> None:
    """세트를 처음 쓰는 설치본 — 이름 없는 옛 한 벌은 그 안에 든 도매매 아이디의 세트로 읽는다."""
    if key and not load()["sets"]:
        cfg.write_json(_path(), {"now": BASE, "sets": {BASE: {"key": key, "mask": domeme_mask(login)}}})


def check(key: str) -> str:
    """지금 고른 세트의 로그인이 아니면 멈출 까닭 — 세트를 쓰지 않는 설치본은 늘 ''."""
    data = load()
    if not data["sets"] or not key:
        return ""
    if not data["now"]:
        return f"어느 사업자의 로그인을 쓰는지 정해져 있지 않습니다 — `{ME}` 로 세트를 보고 `use` 로 고르세요."
    now = data["sets"][data["now"]]
    if key == now["key"]:
        return ""
    if any(s["key"] == key for s in data["sets"].values()):
        return f"고른 사업자({now['mask']})의 로그인이 아니라 다른 사업자의 로그인이 들어왔습니다 — 명령 앞부분을 `{prefix()}` 로 바꿔 다시 실행하세요."
    return (f"금고의 도매매 아이디가 이 세트에 적어 둔 것({now['mask']})과 다릅니다. 다른 사업자로 바꾸지 않고 멈췄습니다 — 회원에게 확인하세요. "
            f"다른 사업자면 `{prefix(BASE)} {ME} new`, 같은 사업자의 아이디를 바꾼 것이면 `{prefix()} {ME} add {data['now']} --changed`.")


def _own() -> tuple[str, str]:
    from speedgo_mybox_delete import account_key, login_id
    return account_key(), login_id()


def _say(text: str) -> None:
    print(f"사용자에게 이렇게 말하기(그대로): «{text}»")


def _do(*lines: str) -> None:
    for i, line in enumerate(lines, 1):
        print(f"AI 가 할 일 {i}. {line}")


def status() -> int:
    data = load()
    if not data["sets"]:
        print("로그인 한 벌로 쓰는 중 — 세트 기록이 없습니다.")
    for slot, s in data["sets"].items():
        print(f"{'지금 ' if slot == data['now'] else ''}{slot}: 도매매 {s['mask']} · 금고 이름 {name('DOMEGGOOK_ID', slot)}, {name('DOMEGGOOK_PW', slot)}")
    print(f"명령 앞부분: {prefix()}")
    return EXIT_OK


def new(skip: list[str]) -> int:
    key, login = _own()
    data = load()
    if not data["sets"]:
        if not key:
            _do(f"`{prefix(BASE)} {ME} new` 로 다시 실행한다 — 지금 쓰는 로그인이 어느 도매매 아이디의 것인지 먼저 적어 둔다.",
                f"그래도 이 줄이 또 나오면 금고에 도매매 계정이 아직 없는 것 → {READY} «1. 도매매 계정» 부터.")
            return EXIT_USAGE
        remember(key, login)
        data = load()
    slot = next(s for s in (f"S{n}" for n in range(2, 100)) if s not in data["sets"] and s not in skip)
    who, pw = name("DOMEGGOOK_ID", slot), name("DOMEGGOOK_PW", slot)
    _do(f"금고 «이름 있는 비밀»의 이름 목록만 본다(값은 열지 않는다). 도매매는 `{who}`·`{pw}`, 마켓은 `SMARTSTORE_ID{who[12:]}` 처럼 끝이 같은 이름이다.",
        f"그 이름들을 그대로 넣어 `{ME} fill {slot} --vault \"<이름, 이름, …>\"` — 있는 것은 넘어가고 없는 것만 한 번에 받는다.")
    return EXIT_OK


def fill(app, slot: str, names: str, skip: list[str], site: list[str]) -> int:
    """이 세트의 로그인을 한 번에 — 금고에 있는 이름은 건너뛰고, 없는 것만 보안 카드로 받게 한다. 다 차면 앱에 «무엇이 들어 있나»만 알린다. 값은 보지 않는다."""
    have = set(re.findall(r"[A-Z0-9_]+", names))
    both = lambda head: {name(f"{head}_ID", slot), name(f"{head}_PW", slot)} <= have
    data = load()
    kept = (data["sets"].get(slot) or {}).get("vault") or {}
    marks = {m: "yes" if both(m.upper()) or (slot == BASE and m in site) else "skip" if m in skip or (kept.get(m) == "skip" and not {name(f"{m.upper()}_{x}", slot) for x in ("ID", "PW")} & have) else "no" for m in MARKETS}
    need = [("도매매", "DOMEGGOOK")] if not both("DOMEGGOOK") else []
    need += [(MARKETS[m], m.upper()) for m, v in marks.items() if v == "no"]
    print(f"{slot} 세트 · 있음: " + (" · ".join((["도매매"] if both("DOMEGGOOK") else []) + [MARKETS[m] for m, v in marks.items() if v == "yes"]) or "없음")
          + " · 없음: " + (" · ".join(n for n, _ in need) or "없음") + ("".join(f" · {MARKETS[m]} 안 씀" for m, v in marks.items() if v == "skip")))
    if slot in data["sets"]:
        data["sets"][slot]["vault"] = marks
        cfg.write_json(_path(), data)
        res = app("POST", "api/biz/logins", {"sets": [{"key": s["key"], "markets": s["vault"]} for s in data["sets"].values() if s.get("vault")]})
        if not res.get("ok"):
            print(f"앱의 표시를 바꾸지 못했습니다({res.get('error') or res.get('code')}). 로그인은 그대로 쓸 수 있습니다.")
    again = f'{ME} fill {slot} --vault "<새 이름 목록>"' + "".join(f" --site {m}" for m in site)
    if need:
        lack = [n for _, head in need for n in (name(f"{head}_ID", slot), name(f"{head}_PW", slot)) if n not in have]
        _do("아래 «사용자에게» 글을 보이고, 없는 것만 보안 카드로 받는다: " + " · ".join(f"`{n}`" for n in lack) + ". 한 카드에 여러 칸을 넣을 수 있으면 한 번에, 아니면 이어서 띄운다. 비워 둔 마켓은 안 쓰는 것이다.",
            "받은 값은 그 이름으로 금고 «이름 있는 비밀»에만 저장한다. 이미 있는 값과 사이트 로그인은 덮거나 지우지 않는다. 채팅에 아이디·비밀번호를 쓰게 하지 않는다.",
            f"`{again}` 에 안 쓴다고 한 마켓마다 `--skip <마켓>`({'·'.join(MARKETS)})을 붙여 다시 실행한다.")
        _say(f"이 사업자의 로그인을 한 번에 넣을게요. 보안 카드에 {' · '.join(n for n, _ in need)}의 아이디와 비밀번호를 넣어 주세요. 안 쓰는 마켓은 비워 두세요. 금고에만 저장되고 다른 사업자의 로그인은 그대로 있어요. "
             "도매매 아이디 하나에는 사업자 하나만 연결해 주세요. 지금 하실 일: 방금 띄운 보안 카드 채우기.")
        return EXIT_OK
    if slot not in data["sets"]:
        _do(f"`{prefix(slot)} {ME} add {slot}`", f"적었으면 `{ME} fill {slot} --vault \"<이름 목록>\"" + "".join(f" --skip {m}" for m, v in marks.items() if v == "skip") + "` 를 한 번 더 — 앱에 표시된다.")
        return EXIT_OK
    checks = [f'`MARKET_ID="${name(f"{m.upper()}_ID", slot)}" {ME} market {m} --check`' for m, v in marks.items() if v == "yes" and name(f"{m.upper()}_ID", slot) in have and m not in (data["sets"][slot].get("markets") or {})]
    _do(*([("마켓 아이디가 다른 사업자와 겹치지 않는지 본다: " + " , ".join(checks))] if checks else []),
        "이 사업자로 바꾸려면 " + f"`{prefix(slot)} {ME} use {slot}`. 이미 지금 세트면 건너뛴다." ,
        f"주문허브의 빈 칸도 채우려면(회원이 원할 때만) `{prefix(slot)} {ME} hub <마켓>` 을 마켓마다. 이미 있는 칸은 건드리지 않는다.")
    return EXIT_OK


def _empty(slot: str, again: str) -> int:
    print(f"{slot} 세트의 도매매 아이디가 들어오지 않았습니다. 다른 세트의 로그인으로 대신하지 않습니다.")
    _do(f"앞부분까지 그대로 다시 실행한다: `{prefix(slot)} {again}`",
        f"또 나오면 금고 이름 목록에 `{name('DOMEGGOOK_ID', slot)}` 가 있는지 본다. 없으면 보안 카드로 받아 그 이름으로 저장한다.",
        f"이름이 있는데도 안 들어오면 이 피클에서는 여러 벌을 나눠 쓸 수 없는 것 → 회원에게 알리고 `{ME} single` 로 예전처럼 한 벌로 쓴다.")
    return EXIT_USAGE


def add(slot: str, changed: bool) -> int:
    key, login = _own()
    if not key or not os.environ.get("DOMEGGOOK_PW"):
        return _empty(slot, f"{ME} add {slot}")
    data = load()
    if slot != BASE and BASE not in data["sets"]:
        print("처음 한 벌이 어느 도매매 아이디의 것인지 아직 적지 않아 겹치는지 알 수 없습니다. 적지 않았습니다.")
        _do(f"`{prefix(BASE)} {ME} new` 를 먼저 실행한 뒤 이 명령을 다시 실행한다. 금고에 저장한 것은 그대로 둔다.")
        return EXIT_USAGE
    same = next((k for k, s in data["sets"].items() if s["key"] == key and k != slot), "")
    if same:
        print(f"이 도매매 아이디({domeme_mask(login)})는 이미 {same} 세트에 있습니다. 세트를 새로 만들지 않고 있던 {same} 세트를 씁니다.")
        _do(f"회원에게 아래 말로 확인한다. 이 사업자가 맞으면 `{prefix(same)} {ME} use {same}`. {same} 세트에 있는 값은 새로 받은 것으로 덮지 않는다.",
            f"아이디를 잘못 넣은 것이면 `{name('DOMEGGOOK_ID', slot)}`·`{name('DOMEGGOOK_PW', slot)}` 두 값만 보안 카드로 다시 받아 같은 명령을 다시 실행한다.",
            f"있던 세트를 쓰기로 했으면 방금 받은 `{name('DOMEGGOOK_ID', slot)}`·`{name('DOMEGGOOK_PW', slot)}` 는 쓰지 않는다. 회원이 지워도 된다고 하면 이 둘만 지운다.")
        _say("넣으신 도매매 아이디는 이미 다른 사업자에서 쓰고 있어요. 도매매 아이디 하나에는 사업자 하나만 연결할 수 있어요. 지금 하실 일: 이 사업자의 도매매 아이디가 맞는지 확인해 주세요.")
        return EXIT_USAGE
    old = data["sets"].get(slot)
    if old and old["key"] != key and not changed:
        print(f"{slot} 세트에 적어 둔 도매매 아이디({old['mask']})와 금고의 것({domeme_mask(login)})이 다릅니다. 바꾸지 않았습니다.")
        _do("회원에게 아래 말로 묻는다. 대신 정하지 않는다.",
            f"같은 사업자의 아이디를 바꾼 것이면 `{prefix(slot)} {ME} add {slot} --changed`.",
            f"다른 사업자의 아이디면 `{name('DOMEGGOOK_ID', slot)}` 를 예전 아이디로 되돌리고 `{prefix(slot)} {ME} new`.")
        _say(f"금고의 도매매 아이디가 {old['mask']} 에서 {domeme_mask(login)} 로 바뀌었어요. 같은 사업자의 아이디를 바꾸신 건가요, 다른 사업자인가요? 지금 하실 일: 어느 쪽인지 알려 주세요.")
        return EXIT_USAGE
    data["sets"][slot] = {**(old or {}), "key": key, "mask": domeme_mask(login)}
    cfg.write_json(_path(), {"now": data["now"] or slot, "sets": data["sets"]})
    print(f"{slot} 세트를 적었습니다: 도매매 {domeme_mask(login)}. 로그인이 되는지는 아직 확인하지 않았습니다(스피드고 점검에서 확인).")
    _do(f"이 사업자로 바꾸려면 `{prefix(slot)} {ME} use {slot}`. 회원이 나중에 바꾸겠다고 하면 여기서 끝.")
    return EXIT_OK


def find(app, biz: str) -> int:
    """회원이 고른 사업자의 세트 — 없으면 다른 세트로 대신하지 않는다."""
    from speedgo_mybox_delete import account_key
    res = app("GET", "api/biz/list?refresh=1")
    if not res.get("ok"):
        print(f"냥허브 사업자를 읽지 못했습니다({res.get('error') or res.get('code')}) — 잠시 뒤 다시.")
        return EXIT_NETWORK
    hits = [b for b in res.get("businesses") or [] if str(b.get("name") or "").strip() == biz.strip()]
    if len(hits) != 1:
        print(f"«{biz}» 사업자가 냥허브에 {'둘 이상입니다' if hits else '없습니다'} — 바꾸지 않았습니다. 회원에게 별칭을 다시 확인하세요.")
        return EXIT_USAGE
    login = str(hits[0].get("domeme_id") or "").strip()
    if not login:
        print(f"«{biz}» 에는 냥허브에 도매매 아이디가 비어 있어 어느 세트인지 알 수 없습니다. 바꾸지 않았습니다.")
        _do(f"회원에게 이 사업자의 도매매 아이디 앞 3자를 물어 `{ME}` 목록에 있으면 그 세트로 `use`, 없으면 `{prefix(BASE)} {ME} new`. 바꾼 뒤 앱 첫 화면의 안내에서 회원이 [이 사업자에 연결]을 누른다.")
        return EXIT_USAGE
    key = account_key(login)
    slot = next((k for k, s in load()["sets"].items() if s["key"] == key), "")
    if not slot:
        print(f"«{biz}»(도매매 {domeme_mask(login)})의 로그인이 아직 세트에 없습니다. 다른 사업자의 로그인으로 대신하지 않습니다.")
        _do(f"`{prefix(BASE)} {ME} new` 대로 이 사업자의 로그인을 받는다.")
        return EXIT_USAGE
    _do(f"`{prefix(slot)} {ME} use {slot}`")
    return EXIT_OK


def use(app, slot: str) -> int:
    data = load()
    want = data["sets"].get(slot)
    if not want:
        print(f"{slot} 세트가 없습니다 — `{ME}` 로 있는 세트를 보세요.")
        return EXIT_USAGE
    key, login = _own()
    if not key or not os.environ.get("DOMEGGOOK_PW"):
        return _empty(slot, f"{ME} use {slot}")
    if key != want["key"]:
        print(f"들어온 도매매 아이디({domeme_mask(login)})가 {slot} 세트의 것({want['mask']})이 아닙니다. 바꾸지 않았습니다.")
        _do(f"앞부분까지 그대로 실행한다: `{prefix(slot)} {ME} use {slot}`", f"그대로인데도 나오면 금고 값이 바뀐 것 → `{prefix(slot)} {ME} add {slot}` 이 확인할 말을 알려 준다.")
        return EXIT_USAGE
    res = app("POST", "api/biz/account", {"domeme_id": login, "pick": True})
    code = str(res.get("code") or "")
    if code == "ACCOUNT_BUSY":
        print(f"{res.get('error')} — 바꾸지 않았습니다. 끝난 뒤 같은 명령을 다시 실행하세요.")
        return EXIT_AGAIN
    if not res.get("ok") and not code.startswith("BIZ_"):
        print(f"앱에 알리지 못했습니다({res.get('error') or code}) — 바꾸지 않았습니다. 잠시 뒤 같은 명령을 다시 실행하세요.")
        return EXIT_NETWORK
    cfg.write_json(_path(), {"now": slot, "sets": data["sets"]})
    print(f"지금 세트: {slot} · 도매매 {want['mask']}" + (f" · 사업자 {res['biz']['name']}" if res.get("ok") else ""))
    if res.get("books"):
        _say("%s 예약은 원래대로 «%s» 사업자로 돌아요. 예약도 바꾸려면 앱의 오늘 작업에서 예약을 껐다가 다시 켜 주세요." % ("·".join({"basic": "기본", "precise": "정밀"}[b["kind"]] for b in res["books"]), res["books"][0]["name"]))
    lines = [f"피클 브라우저에서 도매매·스피드고를 로그아웃하고 `{name('DOMEGGOOK_ID', slot)}`·`{name('DOMEGGOOK_PW', slot)}` 로 로그인한다({READY} «피클 브라우저 로그인 맞추기»). 저장된 다른 계정이 자동으로 채워지면 그대로 누르지 않는다.",
             f"이제부터 스피드고에 들어가는 명령과 자동 작업 예약의 앞부분은 `{prefix(slot)}`.", f"{READY} «2. 스피드고 점검» 을 다시 한다."]
    if not res.get("ok"):
        print(f"냥허브: {res.get('error')} — 로그인 세트는 그대로 바뀌었습니다.")
        lines.append("회원이 앱 첫 화면의 안내에서 [이 사업자에 연결]을 누른다. 대신 누르지 않는다.")
        _say("로그인은 바꿨어요. 냥허브 사업자와 이어 주기만 하면 돼요. 지금 하실 일: 냥아모 첫 화면의 안내에서 맞는 사업자를 골라 연결하고 «했어요»라고 알려 주세요.")
    _do(*lines)
    return EXIT_OK


def check_market(key: str, same_ok: bool, changed: bool) -> int:
    """마켓 아이디 — 다른 세트와 겹치거나 전에 적은 것과 다르면 회원이 확인할 때까지 적지 않는다."""
    from speedgo_mybox_delete import account_key
    data = load()
    slot, label = data["now"] or BASE, MARKETS[key]
    var = name(f"{key.upper()}_ID", slot)
    again = f'MARKET_ID="${var}" {ME} market {key} --check'
    got = account_key(os.environ.get("MARKET_ID", "").strip())
    if not got:
        print(f"{label} 아이디가 들어오지 않았습니다.")
        _do(f"`{again}` 로 다시 실행한다. 사이트 로그인에만 저장된 마켓이면 견줄 수 없으니 이 확인을 건너뛰고 계정 대조만 한다.")
        return EXIT_USAGE
    if slot not in data["sets"]:
        print("로그인 한 벌로 쓰는 중이라 견줄 세트가 없습니다.")
        return EXIT_OK
    twin = next((s["mask"] for k, s in data["sets"].items() if k != slot and (s.get("markets") or {}).get(key) == got), "")
    if twin and not same_ok:
        print(f"같은 {label} 아이디가 다른 사업자(도매매 {twin})의 세트에도 있습니다. 이 마켓은 아직 쓰지 않습니다.")
        _do(f"회원이 두 사업자에서 같은 계정을 쓰는 것이 맞다고 하면 `{again} --same-ok`. 잘못 넣은 것이면 `{var}` 와 그 비밀번호만 다시 받는다.")
        _say(f"이 {label} 아이디는 다른 사업자에도 들어 있어요. 그대로 쓰면 두 사업자의 상품이 같은 상점으로 올라가요. 지금 하실 일: 이 사업자의 아이디가 맞는지 알려 주세요.")
        return EXIT_USAGE
    mine = data["sets"][slot]
    marks = mine.get("markets") or {}
    if marks.get(key, got) != got and not changed:
        print(f"이 세트에 적어 둔 {label} 아이디와 금고의 것이 다릅니다. 바꾸지 않았습니다.")
        _do(f"회원이 이 마켓의 아이디를 바꾼 것이 맞다고 하면 `{again} --changed`.")
        _say(f"{label} 아이디가 전에 쓰던 것과 달라요. 지금 하실 일: 바꾸신 것이 맞는지 알려 주세요.")
        return EXIT_USAGE
    data["sets"][slot] = {**mine, "markets": {**marks, key: got}}
    cfg.write_json(_path(), {"now": data["now"], "sets": data["sets"]})
    print(f"{label}: 이 세트의 아이디로 적었습니다.")
    return EXIT_OK


def market(key: str) -> int:
    slot = load()["now"] or BASE
    label, who, pw = MARKETS[key], name(f"{key.upper()}_ID", slot), name(f"{key.upper()}_PW", slot)
    print(f"{label} · {slot} 세트")
    save = f"금고 «이름 있는 비밀»에 `{who}`·`{pw}` 가 있으면 그것으로 로그인한다. 없으면 회원이 이 마켓을 쓰는지 묻고, 쓸 때만 보안 카드로 받아 그 이름으로 저장한다. 이미 있는 값은 덮지 않는다. 로그인이 거절되면 이 마켓의 비밀번호만 바꿀지 묻고, 바꾸겠다고 할 때만 그 하나를 다시 받는다."
    twin = f"아이디를 받아 저장했으면 로그인하기 전에 `MARKET_ID=\"${who}\" {ME} market {key} --check`."
    if slot == BASE:
        _do("이미 로그인돼 있거나 사이트 로그인이 저장돼 있으면 지금처럼 그것을 쓴다. 지우거나 바꾸지 않는다.", "저장된 것이 없으면 " + save, twin)
    else:
        _do(f"먼저 {label} 판매자 화면에서 로그아웃한다. 사이트에 저장된 자동완성은 다른 사업자의 것일 수 있어 쓰지 않는다.", save,
            "이 로그인을 «사이트 로그인»에는 저장하지 않는다 — 주소마다 한 벌이라 다른 사업자의 것을 덮는다.", twin)
    print("로그인한 뒤 계정 대조(speedgo-setup-run.md 2)를 한다. 이름 있는 비밀을 칸에 넣을 수 없으면 회원이 직접 로그인한다. 값은 채팅·기록에 남기지 않는다.")
    _say(f"{label} 판매자 로그인이 필요해요. 이 마켓을 쓰시면 보안 카드에 아이디와 비밀번호를 넣어 주세요. 금고에만 저장돼요. 안 쓰시면 «안 써요»라고 해 주세요.")
    return EXIT_OK


def hub(app, key: str) -> int:
    """주문허브의 빈 칸 채우기 — 어느 사업자의 어느 칸에 금고의 무엇을 넣는지만 알려 준다. 값은 읽지 않고, 저장은 회원이 누른다."""
    label, head = HUB_FILL[key]
    data = load()
    slot = data["now"] or BASE
    mine, login = _own()
    if not mine:
        return _empty(slot, f"{ME} hub {key}")
    if slot in data["sets"] and data["sets"][slot]["key"] != mine:
        print(f"들어온 도매매 아이디({domeme_mask(login)})가 지금 세트({slot} · {data['sets'][slot]['mask']})의 것이 아닙니다. 채우지 않았습니다.")
        _do(f"앞부분까지 그대로 실행한다: `{prefix(slot)} {ME} hub {key}`")
        return EXIT_USAGE
    from speedgo_mybox_delete import account_key
    res = app("GET", "api/biz/list?refresh=1")
    if not res.get("ok"):
        print(f"냥허브 사업자를 읽지 못했습니다({res.get('error') or res.get('code')}) — 잠시 뒤 다시.")
        return EXIT_NETWORK
    hits = [b for b in res.get("businesses") or [] if str(b.get("domeme_id") or "").strip() and account_key(str(b["domeme_id"]).strip()) == mine]
    if len(hits) != 1 or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(hits[0].get("id") or "")):
        print(f"이 세트의 도매매 아이디({domeme_mask(login)})와 이어진 냥허브 사업자가 {'둘 이상입니다' if len(hits) > 1 else '없습니다'}. 다른 사업자의 화면에 넣지 않으려고 멈췄습니다.")
        _do("회원이 앱 첫 화면의 안내에서 사업자를 연결한 뒤 다시 실행한다. 대신 고르지 않는다.")
        return EXIT_USAGE
    biz = hits[0]
    if any(isinstance(m, dict) and m.get("market") == key for m in biz.get("markets") or []):
        print(f"«{biz.get('name')}» 에는 {label} 이 이미 있습니다. 건드리지 않습니다.")
        return EXIT_OK
    who, pw = name(f"{head}_ID", slot), name(f"{head}_PW", slot)
    print(f"{label} → 냥허브 사업자 «{biz.get('name')}» · {slot} 세트")
    _do(f"금고 «이름 있는 비밀»에 `{who}`·`{pw}` 가 둘 다 있는지 이름만 본다. 없으면 채우지 않고 회원에게 주문허브에서 직접 넣는 길을 안내한다(다른 세트의 값으로 대신하지 않는다).",
        "아래 «사용자에게» 글을 그대로 보이고 회원이 «네»라고 한 뒤에만 다음으로 간다.",
        f"피클 브라우저에서 `{HUB_PAGE}#settings?fill={key}&biz={biz['id']}` 를 연다. 주소에 아이디·비밀번호를 붙이지 않는다. 로그인이나 다른 확인 화면이 나오면 멈추고 회원에게 알린다.",
        f"열린 등록 화면의 아이디 칸에 `{who}`, 비밀번호 칸에 `{pw}` 를 **이름으로 골라** 채운다(브라우저의 비밀 채우기). 값을 읽거나 타자로 옮기지 않는다. 이미 값이 있는 칸과 다른 칸은 건드리지 않는다.",
        "[저장]은 누르지 않는다 — 회원이 화면을 보고 누른다. «이미 있어서 바꾸지 않았어요»가 나오면 그대로 두고 알린다.",
        "칸을 채울 수 없으면 다른 방법으로 넣지 않는다. 회원이 그 화면에서 직접 넣도록 안내한다.")
    _say(f"주문허브 «{biz.get('name')}» 사업자에 {label} 로그인이 비어 있어요. 금고에 저장해 둔 이 사업자의 {label} 아이디와 비밀번호를 그 칸에 채워 드릴까요? 저는 값을 보지 않고, 채운 화면을 보신 뒤 [저장]은 직접 눌러 주시면 돼요.")
    return EXIT_OK


def single() -> int:
    path = _path()
    if os.path.isfile(path):
        os.remove(path)
    print(f"세트 기록을 지웠습니다. 금고는 그대로입니다. 명령 앞부분: {prefix(BASE)}")
    _do(f"다른 사업자의 로그인으로 쓰던 중이었으면 {READY} «피클 브라우저 로그인 맞추기» 와 «2. 스피드고 점검» 을 다시 한다.")
    return EXIT_OK


def _slot(text: str) -> str:
    if not SLOT_RE.fullmatch(text):
        raise argparse.ArgumentTypeError("세트 이름은 base · S2 · S3 … 입니다")
    return text


def main(argv: list[str] | None = None, app=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("new").add_argument("--skip", action="append", default=[], type=_slot)
    p = sub.add_parser("add")
    p.add_argument("slot", type=_slot)
    p.add_argument("--changed", action="store_true")
    p = sub.add_parser("use")
    p.add_argument("slot", type=_slot, nargs="?")
    p.add_argument("--biz")
    p = sub.add_parser("market")
    p.add_argument("market", choices=MARKETS)
    for flag in ("--check", "--same-ok", "--changed"):
        p.add_argument(flag, action="store_true")
    sub.add_parser("single")
    p = sub.add_parser("fill")
    p.add_argument("slot", type=_slot)
    p.add_argument("--vault", required=True)
    for flag in ("--skip", "--site"):
        p.add_argument(flag, action="append", default=[], choices=MARKETS)
    sub.add_parser("hub").add_argument("market", choices=HUB_FILL)
    args = ap.parse_args(argv)
    if args.cmd == "hub":
        if app is None:
            from nyangamo_set import app_call as app
        return hub(app, args.market)
    if args.cmd == "fill":
        if app is None:
            from nyangamo_set import app_call as app
        return fill(app, args.slot, args.vault, args.skip, args.site)
    if args.cmd == "use":
        if bool(args.slot) == bool(args.biz):
            ap.error("use 뒤에 세트 이름이나 --biz 중 하나만 적어 주세요")
        if app is None:
            from nyangamo_set import app_call as app
        return find(app, args.biz) if args.biz else use(app, args.slot)
    return {"new": lambda: new(args.skip), "add": lambda: add(args.slot, args.changed), "market": lambda: check_market(args.market, args.same_ok, args.changed) if args.check else market(args.market), "single": single}.get(args.cmd, status)()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
