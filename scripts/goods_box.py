#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대표이미지에서 본품이 있는 자리 — AI 가 시트를 보고 적은 상자를 그림에 묶어 둔다(`nyangamo_set.py goods`).

make_thumb_gift.py 가 이 상자로 사은품이 있으면 본품을 사은품 반대쪽으로 조금 옮기고(크기는 그대로), 없으면 둘레 여백을 잘라 살짝 확대한다. 상자가 없으면 그대로 쓴다.
상자는 그림 내용(해시)에 묶인다 — 다시 만든 그림에는 쓰지 않고, 같은 그림이면 다른 폴더에 있어도 쓴다.
"""
from __future__ import annotations

import hashlib
import os

import nyangamo_set as ns

COLS, PER_SHEET, TILE = 5, 10, 300         # 한 장 1572×704 — AI 가 줄여 보지 않는 크기에서 눈금 숫자가 읽힌다
LEAST = 5                                  # 이보다 좁은 상자(%)는 잘못 적은 것으로 본다
HOW = ('칸마다 본품 전체를 감싸는 상자를 [왼쪽, 위, 오른쪽, 아래] 로 적는다 — 눈금 0~100 정수(왼쪽 위가 0, 0). 구성품은 모두 넣고 배경 소품·그림자는 뺀다. '
       '경계가 흐리면 넉넉하게, 모르겠으면 그 번호를 뺀다(그 상품은 그대로 쓴다).')


def digest(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        return ""


def valid(box) -> bool:
    return (isinstance(box, list) and len(box) == 4 and all(type(v) in (int, float) and 0 <= v <= 100 for v in box)
            and box[2] - box[0] >= LEAST and box[3] - box[1] >= LEAST)


def box_of(no: str, path: str, work) -> list | None:
    """이 그림에 적어 둔 상자 — 그림이 있는 세트, 없으면 지금 세트의 기록에서. 그림이 바뀌었으면 없다."""
    home = ns.Work(os.path.dirname(os.path.dirname(os.path.abspath(path))))
    for rec in ((w.load().get("goods") or {}).get(no) for w in (home, work) if w):
        if isinstance(rec, dict) and valid(rec.get("box")) and rec.get("sha") == digest(path):
            return rec["box"]
    return None


def tile(path: str):
    """시트에 붙일 그림 — 합성과 같은 가운데 정사각에 10% 눈금(20% 마다 숫자)."""
    from PIL import Image, ImageDraw, ImageFont
    from make_thumb_gift import square
    im = square(path, TILE, f"대표이미지({path})가")
    grid = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw, font = ImageDraw.Draw(grid), ImageFont.load_default(12)
    for i in range(1, 10):
        at, strong = TILE * i // 10, 150 if i % 2 == 0 else 70
        for shift, ink in ((0, (255, 255, 255, strong)), (1, (0, 0, 0, strong))):       # 흰 줄 + 검은 줄 — 밝은 곳에서도 어두운 곳에서도 보인다
            draw.line((at + shift, 0, at + shift, TILE), fill=ink)
            draw.line((0, at + shift, TILE, at + shift), fill=ink)
        if i % 2 == 0:
            for xy, anchor in (((at, 2), "mt"), ((2, at), "lm")):
                draw.text(xy, str(i * 10), font=font, anchor=anchor, fill="white", stroke_width=2, stroke_fill="black")
    return Image.alpha_composite(im, grid).convert("RGB")


def sheets(work) -> str:
    """아직 상자가 없는 그림을 번호 붙인 시트로 → 출력할 글."""
    from detail_top import draw_sheet
    from make_thumb_gift import ThumbError
    tiles, shown, skipped = [], {}, []
    for i, no in enumerate(work.load().get("nos") or [], 1):
        path = work.path("image", no)
        if not ns.whole_image(path) or box_of(no, path, work):
            continue
        try:
            tiles.append((i, tile(path)))
        except ThumbError:
            skipped.append(f"! {no} 그림을 열지 못해 건너뜁니다.")
            continue
        shown[str(i)] = [no, digest(path)]
    if not tiles:
        return "\n".join(skipped + ["본품 자리를 적을 그림이 없습니다 — 끝."])
    files = []
    for k in range(0, len(tiles), PER_SHEET):
        files.append(work.path("goods_sheet", str(k // PER_SHEET + 1)))
        draw_sheet(tiles[k:k + PER_SHEET], files[-1], TILE, COLS)
    work.update(goods_shown=shown)
    return "\n".join(skipped + ["본품 자리 시트 " + " · ".join(files), HOW,
                                f'판정 파일 {{"{tiles[0][0]}":[12,30,81,74], …}} → `{ns.ME} goods --file <판정.json>` 한 번이면 끝. '
                                "뭉개지거나 잘못 나온 그림도 이때 같이 고른다(그 상품만 다시 만든다)."])


def save(work, reply: dict) -> str:
    shown, good, bad = work.load().get("goods_shown") or {}, {}, []
    for key, (no, sha) in shown.items():
        if valid(reply.get(key)):
            good[no] = {"sha": sha, "box": reply[key]}
        elif key in reply:
            bad.append(key)
    work.update(lambda state: state.setdefault("goods", {}).update(good))
    return (f"본품 자리 {len(good)}장 적음 — 끝." + (f" 이상한 상자라 뺀 칸: {', '.join(bad)}." if bad else "")
            + (f" 상자가 없는 {len(shown) - len(good)}장은 그대로 쓴다." if len(shown) > len(good) else ""))
