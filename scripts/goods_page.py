#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""도매꾹 상품 화면을 한 번 읽어 «자료 묶음»으로 — 글(상품명·옵션·상품정보)과 상세 그림을 조각낸 번호 시트. 로그인 없이, 읽기만.

    python3 scripts/goods_page.py --no N [--no M …]

.nyangamo/goods/<번호>/ 에 pics/<번호>.jpg(정사각 장면감) · raw/<번호>.jpg(자른 그대로) · sheet1.jpg… · goods.json 을 둔다.
짝 확정·상품명·속성·추가 이미지·쇼츠가 모두 이 한 묶음을 쓴다 — 상세를 다시 열거나 따로 자르지 않는다. 글자가 작으면 raw/<번호>.jpg 를 연다.
사흘 지난 묶음은 지운다.
"""
from __future__ import annotations

import argparse
import glob
import html
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nyangamo_set import ROOT, read_json, write_json  # noqa: E402

PAGES = ("https://domeggook.com/%s", "https://domeme.domeggook.com/s/%s")
KEEP, FRESH = 3 * 86400, 86400
SHOWN = 12                                         # 앱의 «크게 보기»에 싣는 상세 사진 수
OPTIONS, TEXT = 40, 600                            # 보일 옵션 수 · 상세에 글로 적힌 것(자)
FEW, SMALL, MANY = 24, (12, 370, 4), (20, 296, 5)  # 조각이 이만큼까지면 크게 — (시트 한 장의 칸, 칸 폭, 한 줄의 칸)
EMPTY = re.compile(r"(?:상품\s*)?(?:상세)?\s*(?:페이지|정보|설명)?\s*(?:별도\s*표기|참조|참고)|해당\s*(?:사항)?\s*없음|내용\s*없음|^[\s/x]*$", re.I)
SKIP = re.compile(r"A/?S|전화|책임자|품질보증|취급|인증·허가|법에 의한")
OTHERS = re.compile(r"(?:추천|관련|인기|다른|신상|연관|베스트)\s*(?:상품|제품)(?!\s*(?:과|와|보다|을|를|은|는|이|의|에|처럼))|(?:상품|제품)\s*더\s*보기|BEST\s*(?:ITEM|상품)", re.I)      # 여기부터는 공급사의 다른 상품 — 이 상품의 글이 아니다
MARKS = 4                                          # 시트 칸 가장자리의 눈금 — 0.25 씩, crop 자리를 눈으로 읽게
PRIVATE = re.compile(r"0\d{1,2}[-\s.]?\d{3,4}[-\s.]?\d{4}|[\w.+-]+@[\w-]+\.[\w.]+")


class NoPage(Exception):
    """상품 화면을 읽지 못한 까닭."""


def _plain(text: str) -> str:
    text = re.sub(r"<(script|style)\b.*?</\1\s*>|<!--.*?-->", " ", text, flags=re.S | re.I)
    return re.sub(r"(?:\s*\|\s*)+", "|", " ".join(html.unescape(re.sub(r"<[^>]+>", "|", text)).split())).strip("| ")


def _notice(page: str) -> dict:
    """상품정보·상품정보제공고시의 칸 — «상세 참조»처럼 뜻이 없는 값과 연락처는 뺀다."""
    out = {}
    for box in (r"\|상품정보\|(원산지\|.{0,400}?)\|(?:상품상세 더보기|공급사)", r"상품정보제공고시\|(?:해당 판매자가[^|]*\|)?(.{0,1200}?)\|거래조건에 관한 정보"):
        cut = re.search(box, page)
        cells = [c.strip() for c in cut[1].split("|") if c.strip()] if cut else []
        for k, v in zip(cells[::2], cells[1::2]):
            if len(k) <= 30 and not SKIP.search(k) and not EMPTY.search(v):
                out.setdefault(k, PRIVATE.sub("…", v)[:80])
    return out


def parse(text: str) -> dict:
    """상품 화면 → {title, options:[이름], left 숨긴 옵션 수, notice:{칸: 값}, text 상세의 글, pics:[상세 그림 주소]}."""
    box = re.search(r'<textarea[^>]*id="contentsBuffer"[^>]*>(.*?)</textarea>', text, re.S)
    if not box:
        raise NoPage("상세를 찾지 못했습니다")
    detail = html.unescape(box[1])
    title = re.search(r'<meta property="og:title" content="(?:\[[^\]]*\]\s*)?([^"]*)"', text)
    names, at = [], text.find('{"type":"combination"')
    if at >= 0:
        try:
            rows = json.JSONDecoder().raw_decode(text[at:])[0].get("data") or {}
            names = [str(r.get("name") or "").strip() for _, r in sorted(rows.items()) if isinstance(r, dict) and str(r.get("hid") or "0") == "0"]
        except (ValueError, AttributeError):
            names = []
    pics = [("https:" + u if u.startswith("//") else re.sub(r"^http:", "https:", u)).strip() for u in re.findall(r"""<img\b[^>]*?\bsrc\s*=\s*["']?([^"'\s>][^"'>]*)""", detail, re.I)]
    names = [n for n in names if n]
    return {"title": html.unescape(title[1]).strip() if title else "", "options": names[:OPTIONS], "left": max(0, len(names) - OPTIONS), "notice": _notice("|" + _plain(text) + "|"),
            "text": PRIVATE.sub("…", OTHERS.split(_plain(detail).replace("|", " "), 1)[0].strip())[:TEXT], "pics": [u for u in dict.fromkeys(pics) if u.startswith("https://")]}


def read(no: str, get=None) -> dict:
    from detail_top import fetch
    why = ""
    for page in PAGES:
        try:
            raw = (get or fetch)(page % no)
            found = re.search(rb"charset=[\"']?([\w-]+)", raw[:4096])
            return parse(raw.decode("utf-8" if found and b"utf" in found[1].lower() else "cp949", "replace"))
        except (OSError, NoPage) as exc:
            why = str(exc)[:80]
    raise NoPage(why or "상품 화면을 열지 못했습니다")


def folder(no: str, root: str | None = None) -> str:
    return os.path.join(root or os.path.join(ROOT, "goods"), str(no))


def _marked(im):
    """칸 가장자리에 0.25 씩 눈금 — 그림을 가리지 않게 짧게."""
    from PIL import ImageDraw
    d, w = ImageDraw.Draw(im), im.width
    for k in range(1, MARKS):
        at = w * k // MARKS
        for line in ((at, 0, at, 9), (at, w - 10, at, w - 1), (0, at, 9, at), (w - 10, at, w - 1, at)):
            d.line(line, fill="#ef4444", width=2)
    return im


def _sheets(path: str, count: int) -> list:
    """장면감을 번호 붙인 시트로 — 글자를 알아볼 만한 폭으로, 적을수록 크게."""
    from PIL import Image
    from detail_top import draw_sheet
    per, wide, cols = SMALL if count <= FEW else MANY
    out = []
    for k in range(0, count, per):
        tiles = [(n, _marked(Image.open(os.path.join(path, "pics", "%d.jpg" % n)).convert("RGB").resize((wide, wide)))) for n in range(k + 1, min(count, k + per) + 1)]
        out.append(os.path.join(path, "sheet%d.jpg" % (k // per + 1)))
        draw_sheet(tiles, out[-1], wide, cols)
    return out


def gather(no: str, root: str | None = None, get=None, clock=time.time) -> dict:
    """자료 묶음 하나 → goods.json 의 내용({…parse, no, dir, sheets, count, lost}). 하루 안에 만든 것은 다시 받지 않는다. 화면을 못 읽으면 NoPage."""
    import make_shorts as ms
    path = folder(no, root)
    have = read_json(os.path.join(path, "goods.json"))
    if have and clock() - have.get("at", 0) < FRESH and all(os.path.isfile(s) for s in have["sheets"]):
        return have
    got = read(no, get)
    part = path + ".part"
    shutil.rmtree(part, ignore_errors=True)
    for name in ("pics", "raw"):
        os.makedirs(os.path.join(part, name))
    pieces, lost = ms.pieces(got["pics"])
    for n, im in enumerate(pieces, 1):
        im.save(os.path.join(part, "raw", "%d.jpg" % n), quality=93)
        ms.square(im).save(os.path.join(part, "pics", "%d.jpg" % n), quality=92)
    shutil.rmtree(path, ignore_errors=True)
    os.replace(part, path)
    got.update(no=str(no), at=int(clock()), dir=path, count=len(pieces), lost=lost, sheets=_sheets(path, len(pieces)))
    write_json(os.path.join(path, "goods.json"), got)
    return got


def sweep(root: str | None = None, clock=time.time) -> None:
    for path in glob.glob(folder("*", root)):
        if os.path.isdir(path) and clock() - os.path.getmtime(path) > KEEP:
            shutil.rmtree(path, ignore_errors=True)


def tell(got: dict, name: str = "상품") -> str:
    """AI 가 읽을 글 — 긴 HTML 대신 이것만."""
    options = " · ".join(got["options"]) + (" 외 %d" % got["left"] if got["left"] else "")
    return "\n".join(filter(None, [
        "%s %s %s" % (name, got["no"], got["title"]), "  옵션: " + options if options else "  옵션 없음", "  상품정보: " + " · ".join("%s=%s" % kv for kv in got["notice"].items()) if got["notice"] else "",
        "  상세의 글: " + got["text"] if got["text"] else "", "  시트(조각 %d개 · 칸 가장자리의 붉은 눈금은 0.25 씩): %s" % (got["count"], " · ".join(got["sheets"])) if got["sheets"] else "  상세 그림을 받지 못했습니다 — 상세를 열어 봅니다",
        "  못 읽은 그림 %d장" % got["lost"] if got["lost"] else ""]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="도매꾹 상품 화면 → 글과 번호 시트")
    ap.add_argument("--no", action="append", required=True)
    a = ap.parse_args(argv)
    if not all(n.isdigit() for n in a.no):
        ap.error("--no 는 상품번호")
    bad = 0
    sweep()
    for no in a.no:
        try:
            print(tell(gather(no)))
        except NoPage as exc:
            bad += 1
            print("%s: %s" % (no, exc))
    return 3 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
