#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공급사 상세 맨 위의 홍보 그림 정리 — `nyangamo_set.py detail-check` 와 저장(speedgo_mybox_edit)이 함께 쓴다.

무엇이 홍보인지는 AI 가 그림을 보고만 정한다(파일명·태그·키워드로 지우지 않는다). 여기는 «몇 번째 그림까지 볼지»와
«판정된 그림만 빼기»를 맡는다. 첫 본품 그림(keep)부터 아래는 같은 주소가 홍보로 판정됐어도 건드리지 않는다.
기록은 세트 작업 폴더 detail_meta.json 의 KEY 칸 하나 · 원본 상세는 detail/<번호>.html.
공급사는 홍보를 늘 넣거나 늘 안 넣는다 — 한 세트를 확인하면 공급사별로 기억(MEMORY)해 다음 세트부터 새 공통 그림만 AI 에 보인다.
"""
from __future__ import annotations

import glob
import io
import ipaddress
import json
import os
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.request import getproxies

import install_config
import nyangamo_set as ns

KEY = "supplier_top_banner"
SETTING = "strip_supplier_top_banner"
OUR_BLOCK = "이런 분께 추천해요"           # 우리 상단 블록의 고정 소제목 — 있으면 이미 우리가 저장한 상세다
TALL = 3.0                                 # 세로/가로가 이 이상이면 긴 통이미지(본품 설명)로 보고 AI 없이 남긴다
MAX_ROUNDS, LOOK_FIRST, LOOK_NEXT = 4, 1, 3    # 왕복 상한 · 상품마다 한 번에 보일 장수(처음은 대개 본품이라 1장)
COLS, PER_SHEET, TILE, CAPTION, GAP = 4, 12, 380, 34, 12
MAX_BYTES, MAX_PIXELS, FETCH_SEC, HOPS, WORKERS = 15_000_000, 80_000_000, 15, 3, 8
READ_SEC = 150                             # 상세 원본을 읽는 시간 상한(셸 300초 안) — 남으면 같은 명령을 다시
WRAPPERS = ("a", "p", "center")
MEMORY = "supplier_top.json"               # 상태 폴더(.nyangamo) — 업데이트·세트 정리에도 남는다
LEARN_ITEMS, RECHECK_DAYS = 5, 30          # 끝까지 확인된 상품이 이만큼이어야 배운다 · 지나면 한 세트를 다시 다 본다
NEW_AT_CLEAN, NEW_SHARED = 3, 2            # 기억한 공급사에서 새 그림을 AI 에 보일 최소 상품 수(홍보 없던 곳의 맨 위 · 그 밖)
MEMORY_SUPPLIERS, MEMORY_URLS = 500, 100
UNSURE = ("사유 없는 remove", "모르는 판정", "판정 없음")      # AI 가 확인한 keep 이 아니다 — 배우지 않는다


# ---- HTML -------------------------------------------------------------------
class _Tags(HTMLParser):
    """태그의 위치만 모은다 — [(kind, tag, 시작, 끝, 그림 주소)]. 주석 안의 태그는 세지 않는다."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=False)
        self.html, self.tags, self.lines = html, [], [0]
        for line in html.split("\n"):
            self.lines.append(self.lines[-1] + len(line) + 1)
        self.feed(html)
        self.close()

    def _at(self) -> int:
        line, col = self.getpos()
        return self.lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        start, text = self._at(), self.get_starttag_text()
        if self.html[start:start + len(text)] != text:
            raise ValueError("상세 HTML 의 태그 위치를 읽지 못함")
        src = next((v for k, v in attrs if k == "src"), None) if tag == "img" else None
        self.tags.append(("open", tag, start, start + len(text), _url(src or "")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        start = self._at()
        end = self.html.find(">", start) + 1
        if not end:
            raise ValueError("상세 HTML 의 태그 위치를 읽지 못함")
        self.tags.append(("close", tag, start, end, ""))


def _url(src: str) -> str:
    src = src.strip()
    return "https:" + src if src.startswith("//") else src


def image_urls(html: str) -> list[str]:
    return [t[4] for t in _Tags(html).tags if t[0] == "open" and t[1] == "img"]


def strip(content: str, original: str, removed: list[dict]) -> tuple[str, int, str]:
    """content 안의 공급사 원본 부분에서 removed(원본에서 몇 번째 그림인지)만 뺀다 → (content, 뺀 수, 못 뺀 까닭).

    원본 부분은 «그림 주소가 원본과 같은 순서로 이어진 곳»이 딱 한 군데일 때만 인정한다. 나머지는 글자 그대로 둔다.
    """
    source = image_urls(original)
    tags = _Tags(content).tags
    images = [i for i, t in enumerate(tags) if t[0] == "open" and t[1] == "img"]
    urls = [tags[i][4] for i in images]
    drop = {r["at"] - 1 for r in removed if 0 < r["at"] <= len(source) and source[r["at"] - 1] == r["url"]}
    if len(drop) != len(removed):
        return content, 0, "기록과 원본이 맞지 않음"
    spots = _find(urls, source)
    if len(spots) != 1:
        left = [u for i, u in enumerate(source) if i not in drop]
        if not spots and _find(urls, left) and not any(source[i] in urls for i in drop):
            return content, 0, ""                        # 이미 빠진 상세다
        return content, 0, "공급사 원본 부분을 확실히 찾지 못함"
    gone = {images[spots[0] + i] for i in drop}
    cuts = [(tags[i][2], tags[i][3]) for i in gone]
    cuts += _empty_wrappers(content, tags, gone)
    out, at = [], 0
    for start, end in sorted(cuts, key=lambda c: (c[0], -c[1])):
        if start >= at:                                  # 감싼 태그째 빠진 그림은 다시 자르지 않는다
            out.append(content[at:start])
            at = end
    return "".join(out) + content[at:], len(drop), ""


def _find(urls: list[str], part: list[str]) -> list[int]:
    return [i for i in range(len(urls) - len(part) + 1) if urls[i:i + len(part)] == part]


def _empty_wrappers(html: str, tags: list, gone: set) -> list[tuple[int, int]]:
    """뺀 그림만 담고 있던 <a>·<p>·<center> — 글자·주석·다른 태그가 하나라도 있으면 남긴다."""
    out = []
    while True:
        found = False
        for i in sorted(gone):
            first, last = i, i
            while first - 1 in gone:
                first -= 1
            while last + 1 in gone:
                last += 1
            if first == 0 or last + 1 >= len(tags):
                continue
            opened, closed = tags[first - 1], tags[last + 1]
            inside = [html[tags[n][3]:tags[n + 1][2]] for n in range(first - 1, last + 1)]
            if opened[0] == "open" and closed[0] == "close" and opened[1] == closed[1] in WRAPPERS and not "".join(inside).strip():
                out.append((opened[2], closed[3]))
                gone = gone | {first - 1, last + 1}
                found = True
                break
        if not found:
            return out


# ---- 판정 -------------------------------------------------------------------
def verdict_of(value) -> tuple[str, str]:
    """AI 가 적은 값 → (판정, 사유). 모르는 값과 사유 없는 remove 는 keep."""
    if isinstance(value, dict):
        word, reason = value.get("verdict"), value.get("reason")
    else:
        word, _, reason = str(value).partition("|")
    word, reason = str(word or "").strip().lower(), str(reason or "").strip()[:80]
    if word == "remove" and not reason:
        return "keep", UNSURE[0]
    return (word, reason) if word in ("remove", "notice", "keep") else ("keep", UNSURE[1])


def walk(urls: list[str], verdicts: dict) -> tuple[list[dict], str]:
    """위에서부터 → (뺄 그림, 멈춘 까닭). 본품에 닿지 못하면(전부 홍보·고시) 이상 신호라 하나도 빼지 않는다."""
    removed = []
    for at, url in enumerate(urls, 1):
        seen = verdicts.get(url)
        word = seen["verdict"] if seen else ""
        if word == "remove":
            removed.append({"at": at, "url": url, "reason": seen["reason"], "judged_at": seen["at"]})
        elif word == "error":
            return [], f"{at}번째 그림을 확인하지 못해 원본 그대로"
        elif word != "notice":
            return removed, f"{at}번째부터 본품" if word else f"{at}번째부터 판정 없음 — 남김"
    return [], "본품 그림이 하나도 없다고 나와 원본 그대로(판정 이상)"


def _ahead(urls: list[str], verdicts: dict, look: int) -> list[str]:
    """다음에 볼 그림 — 본품(keep)이 나오기 전까지, 아직 판정 없는 것 look 장."""
    out = []
    for url in urls:
        if url in verdicts:
            if verdicts[url]["verdict"] in ("keep", "error"):
                break
        elif url not in out:
            out.append(url)
            if len(out) == look:
                break
    return out


# ---- 그림 -------------------------------------------------------------------
def _public(url: str) -> bool:
    """밖에 있는 http/https 주소만 — 상세 HTML 은 남이 쓴 글이라 안쪽 주소를 부르게 두지 않는다."""
    part = urlsplit(url)
    if part.scheme not in ("http", "https") or not part.hostname:
        return False
    try:
        found = {row[4][0].split("%")[0] for row in socket.getaddrinfo(part.hostname, part.port or 443, type=socket.SOCK_STREAM)}
    except socket.gaierror:
        return bool(getproxies())                        # 이름 풀이를 프록시가 하는 셸 — 안쪽 주소 차단도 그쪽 몫
    # shortcut: 확인과 접속 사이에 주소가 바뀌는 것까지는 막지 않는다 — 받은 것을 그림으로만 읽어서 새는 값이 없다
    ips = [ipaddress.ip_address(ip) for ip in found]
    ips = [getattr(ip, "ipv4_mapped", None) or ip for ip in ips]
    return bool(ips) and all(ip.is_global and not ip.is_multicast for ip in ips)


def fetch(url: str) -> bytes:
    """그림 바이트 — 못 받으면 OSError."""
    import requests
    until = time.monotonic() + FETCH_SEC
    for _ in range(HOPS + 1):
        if not _public(url):
            raise OSError("받을 수 없는 주소")
        with requests.get(url, timeout=(5, 10), headers={"User-Agent": "Mozilla/5.0"}, stream=True, allow_redirects=False) as res:
            if res.is_redirect:
                url = urljoin(url, res.headers["Location"])
                continue
            if res.status_code != 200:
                raise OSError(f"HTTP {res.status_code}")
            raw = bytearray()
            for chunk in res.iter_content(65536):
                raw += chunk
                if len(raw) > MAX_BYTES or time.monotonic() > until:
                    raise OSError("너무 크거나 느림")
            return bytes(raw)
    raise OSError("리다이렉트가 너무 많음")


def thumbnail(url: str):
    """시트에 붙일 축소본 · 긴 통이미지는 "tall" · 받지 못했거나 깨졌으면 None."""
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(fetch(url)))
        w, h = im.size
        if h >= w * TALL:
            return "tall"
        if w * h > MAX_PIXELS:
            return None
        im = im.convert("RGBA")
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError):
        return None
    im.thumbnail((TILE, TILE * 3 // 2), Image.Resampling.LANCZOS)
    return Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB")


def draw_sheet(tiles: list[tuple[int, object]], path: str, wide: int = TILE, cols: int = COLS) -> None:
    """번호 붙인 축소본을 한 장으로."""
    from PIL import Image, ImageDraw, ImageFont
    from make_top_banner import font_dir
    try:
        font = ImageFont.truetype(os.path.join(font_dir(), "Pretendard-Bold.otf"), 24)
    except OSError:
        font = ImageFont.load_default(24)                # 번호만 쓰므로 한글 글꼴이 없어도 된다
    rows = [tiles[i:i + cols] for i in range(0, len(tiles), cols)]
    heights = [CAPTION + max(im.height for _, im in row) + GAP for row in rows]
    sheet = Image.new("RGB", (GAP + min(cols, len(tiles)) * (wide + GAP), GAP + sum(heights)), "#cbd5e1")
    draw, y = ImageDraw.Draw(sheet), GAP
    for row, height in zip(rows, heights):
        for i, (no, im) in enumerate(row):
            x = GAP + i * (wide + GAP)
            draw.rectangle([x, y, x + wide - 1, y + CAPTION - 1], fill="#111827")
            draw.text((x + 10, y + 3), str(no), font=font, fill="#ffffff")
            sheet.paste(im, (x, y + CAPTION))
        y += height
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sheet.save(path, quality=88)


# ---- 명령 -------------------------------------------------------------------
def enabled(app) -> bool:
    """맞춤설정 «공급사 홍보 배너 빼기» — 값을 모르는 옛 앱이면 켜짐."""
    return (app("GET", "api/settings").get("settings") or {}).get(SETTING) is not False


def check(work, reply: dict | None = None) -> str:
    """세트 상품의 상세 맨 위를 훑어 AI 가 볼 시트를 만들거나(판정 파일이 있으면 먼저 넣고) 결과를 낸다 → 출력할 글."""
    if not enabled(work.app):
        return "공급사 홍보 배너 빼기 꺼짐 — 상세를 그대로 둡니다."
    path = work.path("detail_meta")
    if os.path.exists(path) and not isinstance(ns.read_json(path), dict):
        return f"{path} 를 읽지 못해 건너뜁니다 — 상세를 그대로 둡니다."
    meta = (ns.read_json(path) or {}).get(KEY)
    meta = meta if isinstance(meta, dict) else {}
    meta = {"round": 0, "shown": [], "sheets": [], "urls": {}, "items": {}, "asked": 0, **meta}
    known = _remembered(work)
    if "mode" not in meta:                                # 이 세트가 배운 것으로 제 방식을 바꾸지 않게 처음에 정해 둔다
        meta["mode"] = "first" if meta["items"] or not known else known["kind"] if known["kind"] == "clean" or known["shared"] else "each"
    verdicts, items = meta["urls"], meta["items"]
    note = _apply(meta, reply, _now(work)) if reply is not None else ""
    left = _read_originals(work, items)
    urls = {}
    for no, row in items.items():
        if row.get("original"):
            try:
                urls[no] = image_urls(_load(os.path.join(work.dir, row["original"])))
            except (OSError, ValueError):
                row["why"] = "원본 사본을 읽지 못해 그대로"
    if meta["mode"] != "first":
        _from_memory(meta, urls, (known or {}).get("urls", {}), _now(work))
    if not _waiting(meta) and meta["round"] < MAX_ROUNDS:
        _next_round(work, meta, urls)
    if not _waiting(meta):
        meta.setdefault("done_at", work.clock())
        left += _learn(work, meta, urls)
    for no, part in urls.items():
        items[no]["removed"], items[no]["why"] = walk(part, verdicts)
    with work.locked():
        data = ns.read_json(path)
        ns.write_json(path, dict(data if isinstance(data, dict) else {}, **{KEY: meta}))
    return "\n".join(filter(None, [note, _memory_line(work, meta), _report(work, meta, urls)] + left))


def _now(work) -> str:
    return datetime.fromtimestamp(work.clock()).isoformat(timespec="seconds")


def _load(path: str) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def _waiting(meta: dict) -> dict[str, str]:
    """보였지만 아직 판정 없는 그림 {번호: 주소} — 번호는 세트 안에서 겹치지 않아 지난 판정 파일을 또 넣어도 안전하다."""
    return {str(i): url for i, url in enumerate(meta["shown"], 1) if url not in meta["urls"]}


def _apply(meta: dict, reply: dict, at: str) -> str:
    waiting = _waiting(meta)
    for no, value in reply.items():
        if no.isdigit() and 0 < int(no) <= len(meta["shown"]):
            word, reason = verdict_of(value)
            meta["urls"][meta["shown"][int(no) - 1]] = {"verdict": word, "reason": reason, "at": at}
    if waiting and not set(waiting) & set(reply):
        return f"! 판정 파일에 지금 번호({', '.join(waiting)})가 없습니다."
    for url in _waiting(meta).values():                   # 빠뜨린 번호는 남긴다
        meta["urls"][url] = {"verdict": "keep", "reason": UNSURE[2], "at": at}
    return ""


def _read_originals(work, items: dict) -> list[str]:
    """아직 안 읽은 상품의 공급사 원본 상세 → 못 읽은 것 안내. 원본은 저장 전 수정 화면에서만 읽는다."""
    from speedgo_mybox_edit import EXIT_AUTH, EXIT_NETWORK, Editor, SpeedgoError, parse_form_fields, recall_before, values_of
    todo = [no for no in work.load().get("nos") or [] if no not in items]
    if not todo:
        return []
    editor, until, failed = Editor(), time.monotonic() + READ_SEC, []
    for i, no in enumerate(todo):
        if time.monotonic() > until:
            return failed + [f"! 상품 {len(todo) - i}개는 시간이 모자라 아직 안 봤습니다 — 같은 명령을 다시 실행하세요."]
        try:
            form = values_of(parse_form_fields(editor.open_with_login(no)))
            html = form.get("content", "")
            if recall_before(no).get("detail_saved") or OUR_BLOCK in html:
                items[no] = {"why": "이미 저장한 상세라 원본을 모름 — 그대로", "removed": []}
                continue
            count = len(image_urls(html))
            items[no] = {"title": form.get("itemName", ""), "images": count, "removed": [], "why": f"그림 {count}장 — 그대로"}
            if count > 1:
                path = work.path("detail", no)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8", newline="") as fh:
                    fh.write(html)
                items[no]["original"] = os.path.relpath(path, work.dir).replace(os.sep, "/")
        except (SpeedgoError, OSError, ValueError) as exc:
            items.pop(no, None)
            failed.append(f"! {no} 상세를 읽지 못함({str(exc)[:80]}) — 원본 그대로 둡니다.")
            if getattr(exc, "code", None) in (EXIT_AUTH, EXIT_NETWORK):      # 상품마다 로그인·연결을 되풀이해 실패하지 않는다
                return failed + [f"! 나머지 {len(todo) - i - 1}개도 보지 않았습니다(저장은 그대로 진행)."] * (i + 1 < len(todo))
    return failed


# ---- 공급사 기억 ----------------------------------------------------------------
def _memory():
    """{공급사: 기억} — 없거나 깨졌으면 빈 것, 잠겨서 못 읽으면 None(그때 쓰면 다른 공급사 기억을 지운다)."""
    try:
        data = json.loads(ns._read(install_config.state_path(MEMORY)))
    except (FileNotFoundError, ValueError):
        return {}
    except (OSError, SystemExit):
        return None
    return data if isinstance(data, dict) else {}


def _remembered(work) -> dict | None:
    """이 세트 공급사의 기억 — 처음 보는 곳이거나 오래됐거나 모양이 틀리면 None(처음처럼 다 확인한다)."""
    row = (_memory() or {}).get(work.load().get("supplier_id") or "")
    try:
        ok = row["kind"] in ("clean", "promo") and isinstance(row["shared"], bool) and work.clock() - row["checked"] <= RECHECK_DAYS * 86400 \
            and all(v["verdict"] in ("remove", "notice", "keep") and isinstance(v["reason"], str) for v in row["urls"].values())
    except (TypeError, KeyError, AttributeError):
        return None
    return row if ok else None


def _holders(urls: dict, url: str) -> int:
    return sum(url in part for part in urls.values())


def _from_memory(meta: dict, urls: dict, known: dict, at: str) -> None:
    """기억한 주소는 같은 판정 · 새 그림은 여러 상품에 걸린 것만 AI 몫으로 남기고 나머지는 본품으로 본다."""
    verdicts = meta["urls"]
    for url in dict.fromkeys(u for part in urls.values() for u in part):
        if url in known and url not in verdicts and url not in meta["shown"]:
            verdicts[url] = {"verdict": known[url]["verdict"], "reason": known[url]["reason"], "at": at, "by": "memory"}
            if known[url]["verdict"] == "remove":
                meta["shown"].append(url)                # 시트에는 안 나와도 번호가 있어야 되살릴 수 있다
    if meta["mode"] == "each":
        return
    tops = [part[0] for part in urls.values()]
    for part in urls.values():
        for i, url in enumerate(part):
            if url not in verdicts:
                first = meta["mode"] == "clean" and i == 0
                if (tops.count(url) if first else _holders(urls, url)) < (NEW_AT_CLEAN if first else NEW_SHARED) and url not in meta["shown"]:
                    verdicts[url] = {"verdict": "keep", "reason": "여러 상품에 걸리지 않아 본품으로 봄", "at": at, "by": "count"}
            if url in verdicts and verdicts[url]["verdict"] in ("keep", "error"):
                break


def _checked(part: list[str], verdicts: dict) -> bool:
    """AI 가 본품까지 확인한 상품인가 — 실패·빠진 판정·전부 홍보인 상품으로는 배우지 않는다."""
    for url in part:
        seen = verdicts.get(url)
        if not seen or seen["verdict"] == "error" or seen["reason"] in UNSURE:
            return False
        if seen["verdict"] == "keep":
            return True
    return False


def _learn(work, meta: dict, urls: dict) -> list[str]:
    """확인이 끝난 세트 → 공급사 기억에 남긴다. 못 남겨도 세트는 계속(다음 세트가 다시 확인할 뿐)."""
    state, verdicts = work.load(), meta["urls"]
    supplier, full = state.get("supplier_id") or "", meta["mode"] == "first"
    memory = _memory()
    old = (memory or {}).get(supplier)
    sure = sum(_checked(part, verdicts) for part in urls.values()) + sum(row.get("images") == 1 for row in meta["items"].values())
    if not supplier or memory is None or (sure < LEARN_ITEMS if full else _remembered(work) is None):
        return []
    row = {"checked": meta["done_at"], "items": sure, "shared": True, "urls": {}} if full else old
    for url, seen in verdicts.items():
        if seen["verdict"] == "error" or seen["reason"] in UNSURE or seen.get("by") == "count":
            continue
        if seen["verdict"] != "keep" or url in row["urls"] or _holders(urls, url) >= NEW_SHARED:
            row["urls"].pop(url, None)                   # 최근에 본 주소를 뒤로 — 넘치면 앞에서부터 버린다
            row["urls"][url] = {"verdict": seen["verdict"], "reason": seen["reason"]}
        if seen["verdict"] == "remove" and seen.get("by") != "memory" and _holders(urls, url) < NEW_SHARED:
            row["shared"] = False
    row["kind"] = "promo" if any(v["verdict"] == "remove" for v in row["urls"].values()) else "clean"
    row["urls"] = dict(list(row["urls"].items())[-MEMORY_URLS:])
    memory.pop(supplier, None)
    memory[supplier] = dict(row, name=state.get("supplier_name") or "")
    try:
        path = install_config.state_path(MEMORY)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        ns.write_json(path, dict(list(memory.items())[-MEMORY_SUPPLIERS:]))
    except (OSError, SystemExit) as exc:
        return [f"! 공급사 기억을 남기지 못함({type(exc).__name__}) — 다음 세트에서 다시 확인합니다."]
    return []


def _memory_line(work, meta: dict) -> str:
    """기억 덕에 무엇을 건너뛰었는지 한 줄."""
    if meta["mode"] == "first":
        return ""
    state = work.load()
    name = state.get("supplier_name") or state.get("supplier_id")
    known = [v for v in meta["urls"].values() if v.get("by") == "memory" and v["verdict"] == "remove"]
    asked = meta["asked"]
    if meta["mode"] == "clean":
        return f"{name} 공급사는 홍보 배너가 없는 곳 — " + (f"처음 보는 공통 그림만 AI 확인 {asked}장" if asked else "확인 없이 그대로(AI 확인 0장)")
    return f"{name} 공급사 — 기억한 홍보 {len(known)}종으로 자동 판정 · AI 확인 {asked}장"


def _next_round(work, meta: dict, urls: dict) -> None:
    look = LOOK_NEXT if meta["round"] else LOOK_FIRST
    ask = list(dict.fromkeys(u for part in urls.values() for u in _ahead(part, meta["urls"], look)))
    if not ask:
        return
    with ThreadPoolExecutor(WORKERS) as pool:
        thumbs = dict(zip(ask, pool.map(thumbnail, ask)))
    for url, im in thumbs.items():
        if im is None or im == "tall":
            meta["urls"][url] = {"verdict": "error" if im is None else "keep",
                                 "reason": "그림을 받지 못함" if im is None else "긴 통이미지", "at": _now(work)}
    ask = list(dict.fromkeys(u for part in urls.values() for u in _ahead(part, meta["urls"], look)))
    ask = [u for u in ask if u in thumbs]
    if not ask:
        return
    ask.sort(key=lambda u: thumbs[u].height)             # 높이가 비슷한 것끼리 한 줄 — 빈 곳이 줄어 그림이 작아진다
    meta["round"] += 1
    meta["sheets"], first = [], len(meta["shown"]) + 1
    meta["shown"] += ask
    meta["asked"] += len(ask)
    for i in range(0, len(ask), PER_SHEET):
        path = work.path("detail_sheet", str(first + i))
        draw_sheet([(first + i + n, thumbs[u]) for n, u in enumerate(ask[i:i + PER_SHEET])], path)
        meta["sheets"].append(path)


def _report(work, meta: dict, urls: dict) -> str:
    waiting = _waiting(meta)
    if not waiting:
        cut = {no: row["removed"] for no, row in meta["items"].items() if row.get("removed")}
        by_url = {}
        for no, rows in cut.items():
            for r in rows:
                by_url.setdefault(r["url"], (r["reason"], []))[1].append(no)
        lines = [f"상단 홍보 확인 끝 — {len(cut)}개 상품에서 {sum(map(len, cut.values()))}장을 뺍니다(저장할 때 명령이 스스로) · "
                 f"나머지 {len(meta['items']) - len(cut)}개는 그대로"]
        lines += [f"  번호 {meta['shown'].index(url) + 1} = {reason} · {', '.join(nos[:4])}" + (f" 외 {len(nos) - 4}개 상품" if len(nos) > 4 else "")
                  for url, (reason, nos) in by_url.items()]
        lines += ["  잘못 뺀 것은 그 번호를 keep 으로 넣으면 되살아난다(다음 세트에도)"] if cut else []
        lines += [f"  ! {no}: {row['why']}" for no, row in meta["items"].items() if "원본 그대로" in row.get("why", "")]
        return "\n".join(lines)
    lines = [f"상단 홍보 확인 {meta['round']}/{MAX_ROUNDS} — 이 그림만 본다: " + " · ".join(meta["sheets"])]
    for no, url in waiting.items():
        owners = [n for n, part in urls.items() if url in part]
        names = " / ".join(f"{n} {meta['items'][n].get('title', '')[:24]}" for n in owners[:4])
        lines.append(f"  {no} = {names}" + (f" 외 {len(owners) - 4}개 상품" if len(owners) > 4 else ""))
    lines.append('번호마다 판정 파일 {"1":"keep","2":"remove|스토어 찜 홍보","3":"notice"} → '
                 f"`{ns.ME} detail-check --file <판정.json>`")
    lines.append("remove = 이 상품과 무관한 홍보(다른 상품·스토어·SNS·단순 배송)가 확실할 때만, 사유 필수 · "
                 "notice = KC·교환/반품·AS·필수 고시 · keep = 본품·스펙·조금이라도 애매한 것(여러 상품에 걸린 그림은 한 상품에라도 본품이면 keep)")
    return "\n".join(lines)


# ---- 저장할 때 ----------------------------------------------------------------
def strip_saved(no: str, content: str, app=ns.app_call) -> tuple[str, int, str]:
    """저장하려는 상세에서 기록된 홍보만 뺀다 → (상세, 뺀 수, 알릴 글). 무엇이 잘못돼도 저장을 막지 않고 그대로 돌려준다."""
    try:
        work = ns.current(app)
        found = glob.glob(os.path.join(glob.escape(ns.ROOT), "*", ns.LAYOUT["detail_meta"]))
        found.sort(key=os.path.getmtime, reverse=True)
        for path in ([work.path("detail_meta")] if work else []) + found:
            data = ns.read_json(path)
            meta = data.get(KEY) if isinstance(data, dict) else None
            row = (meta or {}).get("items", {}).get(no)
            if row is None:
                continue
            if not row.get("removed") or not enabled(app):
                return content, 0, ""
            out, count, why = strip(content, _load(os.path.join(os.path.dirname(path), row["original"])), row["removed"])
            if count:
                return out, count, f"상단 홍보 {count}장 뺌 — " + " · ".join(r["reason"] for r in row["removed"])
            return content, 0, f"상단 홍보를 빼지 않음 — {why}" if why else ""
    except (Exception, SystemExit) as exc:          # 곁 정리가 저장을 막지 않는다(앱 ID 를 모르는 설치본은 SystemExit 을 낸다)
        return content, 0, f"상단 홍보를 빼지 않음 — {type(exc).__name__}"
    return content, 0, ""
