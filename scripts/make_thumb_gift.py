#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대표이미지 한 귀퉁이에 사은품 사진을 얹는다(테두리 · 옅은 그림자 · «+» · 글자 없음). 크기·자리·테마는 맞춤설정.

    python3 scripts/make_thumb_gift.py --base <사은품 없는 이미지> --gift <파일 또는 도매매 CDN 주소> --out <파일.jpg> [--gift-box x0,y0,x1,y1] [--main-box x0,y0,x1,y1]
        --gift-box = 추가 상품 사진에서 보내는 것 하나가 든 네모(px). 물건이 원에 잘리지 않게 통째로 담고, 얹은 자리를 크게 본 <파일>-look.jpg 와 추가 상품만의 <파일>-gift.jpg 를 같이 남긴다.
        --main-box = 메인 사진에서 메인 상품이 든 네모(px). 추가 상품에 덜 가리게 반대쪽으로 옮긴다.

출력은 1000×1000 JPG. 합성본(과 확대해 자른 그림)에는 표시(MARK)가 남아 그 위에 또 얹지 않는다 — 사은품을 바꾸면 원본에서 다시 만든다.
세트를 돌릴 때는 저장 스크립트(speedgo_mybox_edit.py --image-file)가 스스로 부르니 따로 부를 일이 없다.
종료코드: 0 정상 · 1 합성 실패(이유는 stderr) · 2 사용법
"""
from __future__ import annotations

import argparse
import io
import os
import sys
from types import SimpleNamespace
from urllib.parse import urlsplit

SIZE, UNIT, MARGIN, PLUS, INSET = 1000, 310, 34, 46, 26          # 1000px 기준: 아래 값들이 맞는 사진 크기 · 여백 · «+» 반지름 · «+» 중심이 귀퉁이에서 들어온 거리
SCALE = 4                                                        # 크게 그려 줄인다 — 원 가장자리가 매끈하게
RED, WHITE, BLACK, SHADOW = (239, 68, 68, 255), (255, 255, 255, 255), (17, 24, 39, 255), (15, 23, 42, 70)
# 맞춤설정 값(app/nyangamo_setup.py GIFT_PHOTO_*) · 화면 미리보기(index.html GIFT_PHOTO)와 같은 표 — 시험이 지킨다
SIZES = {"normal": 310, "large": 380, "xlarge": 450}
SPOTS = {"tr": (1, 0), "tl": (0, 0), "br": (1, 1), "bl": (0, 1)}           # (오른쪽인가, 아래인가)
THEMES = {"basic": ("circle", 10, WHITE, RED), "square": ("square", 10, WHITE, RED),      # 모양 · 테두리 두께 · 테두리 색 · «+» 바탕
          "ring": ("circle", 18, RED, RED), "black": ("circle", 10, BLACK, BLACK)}
CORNER = 0.16                                                    # 둥근 네모의 모서리 반지름(사진 크기의 비율)
DEFAULTS = {"size": "large", "pos": "tr", "theme": "basic"}
MARK = b"nyangamo-thumb-gift"
GIFT_LEAST = 200                                                 # 추가 상품이 이보다 작게 찍힌 컷은 키우면 흐리다
# 본품을 사은품 반대쪽으로 옮길 때(1000px 기준) — 본품 크기는 그대로, 사은품 쪽 배경만 늘려 채운다
MOVE_MAX, MOVE_STEP, STRETCH = 160, 10, 1.8                      # 한 방향 최대 · 살펴보는 간격 · 배경을 늘리는 배율 상한
GUARD, EDGE, THIN = 35, 40, 50                                   # 상자 밖에서 안 늘리는 폭(AI 가 안쪽으로 적은 몫) · 옮긴 뒤 가장자리까지 남길 폭 · 늘릴 배경이 이보다 얇으면 그 방향은 그대로
RAMP = 0.25                                                      # 늘리는 띠에서 배율이 1 에서 서서히 커지는 앞부분
FRAME, ZOOM_MAX, ZOOM_LEAST = 0.07, 1.25, 1.03                   # 사은품이 없을 때 본품 긴 변 양쪽에 남기는 폭 · 확대 상한 · 이보다 적게 커지면 그대로
ROOMY, BLUR = 0.87, 14                                           # 그리기에 넣는 사진을 줄이는 비율(둘레가 여백이 된다 — 그리는 쪽이 입력 사진의 구도를 따라간다) · 여백의 흐림
ROOM, CROWDED = 0.9, 0.12                                        # 옮길 자리가 없을 때 메인 사진을 줄이는 비율 · 본품이 이만큼 넘게 가려지면 줄인다
CLEAR, SLACK, LEAST_GAIN = 0.02, 0.01, 0.02                      # 본품이 이만큼만 가리면 충분 · 못 피할 때 최선과의 차이 · 덜 가려지는 양이 이보다 작으면 안 옮긴다
HOSTS = ("domeggook.com", "domemedb.com", "domeme.com")
MAX_BYTES = 15 * 1024 * 1024


class ThumbError(Exception):
    """합성하지 못한 까닭."""


def is_composed(path: str) -> bool:
    """이미 사은품을 얹었거나 확대해 자른 그림인가(이 스크립트가 만든 JPG) — 그 위에 또 하지 않고 원본에서 다시 만든다."""
    try:
        with open(path, "rb") as fh:
            return MARK in fh.read(4096)
    except OSError:
        return False


def read_gift(src: str) -> bytes:
    if "://" not in src:
        try:
            with open(src, "rb") as fh:
                return fh.read()
        except OSError as exc:
            raise ThumbError(f"사은품 사진을 읽지 못했습니다: {exc}") from None
    import requests
    url = urlsplit(src)
    host = (url.hostname or "").lower()
    if url.scheme != "https" or not any(host == h or host.endswith("." + h) for h in HOSTS):
        raise ThumbError(f"사은품 사진은 도매매 CDN 의 https 주소만 받습니다: {src}")
    try:
        with requests.get(src, timeout=(5, 15), headers={"User-Agent": "nyangamo/1.0"}, stream=True, allow_redirects=False) as res:
            if res.status_code != 200:
                raise ThumbError(f"사은품 사진 내려받기 실패(HTTP {res.status_code})")
            raw = b"".join(res.iter_content(65536)) if int(res.headers.get("Content-Length") or 0) <= MAX_BYTES else b""
    except (requests.RequestException, OSError) as exc:
        raise ThumbError(f"사은품 사진 내려받기 실패: {type(exc).__name__}") from None
    if not raw:
        raise ThumbError("사은품 사진이 비었거나 너무 큽니다")
    return raw


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageOps
    except ImportError:
        raise ThumbError("Pillow 가 없어 합성할 수 없습니다(pip install pillow)") from None
    return Image, ImageDraw, ImageFilter, ImageOps


def _open(src, what):
    """바로 세운 그림 · 투명한 곳은 흰색."""
    Image, _, _, ImageOps = _pil()
    try:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ThumbError(f"{what} 그림 파일이 아닙니다") from None
    return Image.alpha_composite(Image.new("RGBA", im.size, WHITE), im)


def square(src, size, what, move=None):
    """찌그러뜨리지 않고 가운데를 정사각으로. move = 가로·세로 [(나온 자리 시작, 끝, 원본 시작, 끝)…](size 기준, _strips)이면 그대로 옮겨 담는다."""
    Image, _, _, ImageOps = _pil()
    im = _open(src, what)
    if move is None:
        return ImageOps.fit(im, (size, size), Image.Resampling.LANCZOS)
    side = min(im.size)
    for axis, strips in enumerate(move):                         # 방향마다 원본에서 한 번씩만 줄인다 — 한 번에 줄인 것과 같다
        start, scale = (im.size[axis] - side) / 2, side / size
        out = Image.new("RGBA", (size, im.height) if axis == 0 else (im.width, size))
        for a, b, v0, v1 in strips:
            lo, hi = max(0, start + v0 * scale), min(im.size[axis], start + v1 * scale)
            if axis == 0:
                out.paste(im.resize((b - a, im.height), Image.Resampling.LANCZOS, box=(lo, 0, hi, im.height)), (a, 0))
            else:
                out.paste(im.resize((im.width, b - a), Image.Resampling.LANCZOS, box=(0, lo, im.width, hi)), (0, a))
        im = out
    return im


def whole(src, box, size, what):
    """box(px) 안의 물건을 원 안에 통째로 담은 정사각 — 모서리가 원에 잘리므로 네모의 대각선만큼 넓게 잡는다.
    사진이 모자란 곳은 네모 가장자리의 배경색으로 잇는다. 가장자리가 한 가지 색이 아니면 이은 자리가 보이므로 사진 안에서만 넓힌다."""
    Image, _, ImageFilter, _ = _pil()
    im = _open(src, what)
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= im.width and 0 <= y0 < y1 <= im.height) or min(x1 - x0, y1 - y0) < 40:
        raise ThumbError(f"{what} --gift-box 가 사진({im.width}×{im.height}) 안의 네모가 아닙니다")
    if max(x1 - x0, y1 - y0) < GIFT_LEAST:
        raise ThumbError(f"{what} 물건이 너무 작습니다(긴 변 {max(x1 - x0, y1 - y0)}px) — {GIFT_LEAST}px 넘는 컷으로 바꾸세요")
    cut = im.crop(box)
    edge = [cut.getpixel(p)[:3] for x in range(cut.width) for p in ((x, 0), (x, cut.height - 1))] + [cut.getpixel(p)[:3] for y in range(cut.height) for p in ((0, y), (cut.width - 1, y))]
    back = tuple(sorted(p[i] for p in edge)[len(edge) // 2] for i in range(3))
    plain_edge = sum(max(abs(a - b) for a, b in zip(p, back)) <= 14 for p in edge) >= len(edge) * 0.97
    side = round((cut.width ** 2 + cut.height ** 2) ** 0.5 * 1.04)
    if plain_edge:
        out = Image.new("RGBA", (side, side), back + (255,))
        soft = Image.new("L", cut.size, 0)
        soft.paste(255, (3, 3, cut.width - 3, cut.height - 3))
        out.paste(cut, ((side - cut.width) // 2, (side - cut.height) // 2), soft.filter(ImageFilter.GaussianBlur(2)))
    else:
        from make_shorts import trim_box
        a0, b0, a1, b1 = trim_box(im.convert("RGB"))             # 옆 그림이나 여백에서 딸려 온 띠는 원에 넣지 않는다 — 물건 네모가 걸치면 물건이 먼저
        a0, b0, a1, b1 = min(a0, x0), min(b0, y0), max(a1, x1), max(b1, y1)
        side = min(side, a1 - a0, b1 - b0)
        if side < max(cut.size):
            raise ThumbError(f"{what} 물건이 사진 끝까지 차서 원에 잘립니다 — 배경이 한 가지 색이거나 둘레가 남는 컷으로 바꾸세요")
        left, top = (min(max(low, (a + b - side) // 2), high - side) for a, b, low, high in ((x0, x1, a0, a1), (y0, y1, b0, b1)))
        out = im.crop((left, top, left + side, top + side))
    return out.resize((size, size), Image.Resampling.LANCZOS)


def _save_jpg(canvas, out: str, comment: bytes = b"") -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = f"{out}.{os.getpid()}.tmp"
    canvas.convert("RGB").save(tmp, format="JPEG", quality=95, **({"comment": comment} if comment else {}))
    os.replace(tmp, out)
    return out


def roomy(src: str, out: str) -> str:
    """그리기(Flow·자체 AI)에 넣을 사본 — 원본을 줄여 1000×1000 가운데에 놓고 둘레는 가장자리 색을 늘려 흐리게 채운다. 원본은 그대로."""
    Image, _, ImageFilter, _ = _pil()
    im = _open(src, f"원본({src})이").convert("RGB")
    k = SIZE * ROOMY / max(im.size)
    im = im.resize(tuple(max(1, round(v * k)) for v in im.size), Image.Resampling.LANCZOS)
    (w, h), x, y = im.size, (SIZE - im.width) // 2, (SIZE - im.height) // 2
    canvas = Image.new("RGB", (SIZE, SIZE))
    canvas.paste(im, (x, y))
    for strip, spot in (((x, y, x + 1, y + h), (0, y, x, y + h)), ((x + w - 1, y, x + w, y + h), (x + w, y, SIZE, y + h)),
                        ((0, y, SIZE, y + 1), (0, 0, SIZE, y)), ((0, y + h - 1, SIZE, y + h), (0, y + h, SIZE, SIZE))):
        canvas.paste(canvas.crop(strip).resize((spot[2] - spot[0], spot[3] - spot[1])), spot)
    canvas = canvas.filter(ImageFilter.GaussianBlur(BLUR))
    canvas.paste(im, (x, y))
    return _save_jpg(canvas, out)


def close_up(goods) -> tuple | None:
    """본품 상자(0~1)를 가운데 두고 살짝 확대하는 조각(square 의 move) — 더 키울 여백이 없으면 None."""
    side = max(1 / ZOOM_MAX, max(goods[2] - goods[0], goods[3] - goods[1]) + 2 * FRAME)
    if side * ZOOM_LEAST > 1:
        return None
    starts = (min(1 - side, max(0.0, (goods[i] + goods[i + 2] - side) / 2)) for i in (0, 1))
    return tuple([(0, SIZE, at * SIZE, (at + side) * SIZE)] for at in starts)


def plain(base: str, out: str, goods=None) -> str:
    """사은품 없이 올릴 그림 — base(Flow PNG 등)를 1000×1000 JPG 로만 바꾼다(원본은 그대로). goods = 본품 상자(0~1)면 둘레 여백을 잘라 살짝 확대하고 표시를 남긴다."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 이미 사은품을 얹었거나 확대해 자른 그림입니다 — 원본을 주세요")
    move = close_up(goods) if goods else None
    return _save_jpg(square(base, SIZE, f"대표이미지({base})가", move), out, MARK if move else b"")


def _calm(strip, reach=130):
    """가장자리 한 줄(1픽셀 폭)에서 물건이 닿은 자리를 지운 배경색 줄 — 앞뒤 넓은 구간의 가운데 값으로 바꾼다."""
    px = list(strip.convert("RGB").getdata())
    out = strip.convert("RGB")
    out.putdata([tuple(sorted(p[c] for p in px[max(0, i - reach):i + reach + 1:4])[len(px[max(0, i - reach):i + reach + 1:4]) // 2] for c in range(3)) for i in range(len(px))])
    return out


def make_room(canvas, look):
    """메인 상품이 화면을 채워 옮길 자리가 없을 때 — 사진을 줄여 추가 상품 반대쪽 구석에 붙이고, 비는 두 쪽은 가장자리 색을 이어 채운다."""
    Image, _, ImageFilter, _ = _pil()
    side = round(SIZE * ROOM)
    im = canvas.convert("RGB").resize((side, side), Image.Resampling.LANCZOS)
    x, y = 0 if look.right else SIZE - side, 0 if look.low else SIZE - side
    out = Image.new("RGB", (SIZE, SIZE))
    out.paste(im, (x, y))
    rim = 6                                                      # 가장자리 몇 줄의 평균으로 잇는다 — 한 줄만 쓰면 줄무늬가 선다
    cols, rows = im.crop((side - rim, 0, side, side) if look.right else (0, 0, rim, side)), im.crop((0, side - rim, side, side) if look.low else (0, 0, side, rim))
    cols, rows = _calm(cols.resize((1, side), Image.Resampling.BOX)), _calm(rows.resize((side, 1), Image.Resampling.BOX))
    out.paste(cols.resize((SIZE - side, side)), (side if look.right else 0, y))
    out.paste(rows.resize((side, SIZE - side)), (x, side if look.low else 0))
    corner = tuple((a + b) // 2 for a, b in zip(cols.getpixel((0, side - 1 if look.low else 0)), rows.getpixel((side - 1 if look.right else 0, 0))))
    out.paste(corner, (side if look.right else 0, side if look.low else 0, SIZE if look.right else SIZE - side, SIZE if look.low else SIZE - side))
    soft = out.filter(ImageFilter.GaussianBlur(30))
    keep = Image.new("L", (SIZE, SIZE), 0)                       # 이어 붙인 쪽 가장자리만 부드럽게 넘긴다
    keep.paste(255, (0 if look.right else x + 12, 0 if look.low else y + 12, side - 12 if look.right else SIZE, side - 12 if look.low else SIZE))
    soft.paste(out, (0, 0), keep.filter(ImageFilter.GaussianBlur(6)))
    return soft.convert("RGBA")


def _look(size, pos, theme) -> SimpleNamespace:
    """사은품 사진이 놓이는 자리와 모양(1000px 기준). 모르는 값은 기본값."""
    def pick(table, value, name):
        return table[value if isinstance(value, str) and value in table else DEFAULTS[name]]
    wide = pick(SIZES, size, "size")
    right, low = pick(SPOTS, pos, "pos")
    shape, border, edge, badge = pick(THEMES, theme, "theme")
    k = wide / UNIT                                              # 여백·테두리·«+»·그림자는 사진 크기에 비례
    margin, border, inset = MARGIN * k, border * k, INSET * k
    left, top = SIZE - margin - wide if right else margin, SIZE - margin - wide if low else margin
    return SimpleNamespace(
        wide=wide, k=k, right=right, low=low, shape=shape, border=border, edge=edge, badge=badge, plus=PLUS * k, left=left, top=top,
        ring=(left - border, top - border, left + wide + border, top + wide + border),
        px=left + inset if right else left + wide - inset,       # «+» 는 늘 그림 한가운데를 향한 귀퉁이
        py=top + inset if low else top + wide - inset)


def _photo_shape(draw, look, xy, grow, fill, scale=SCALE):
    if look.shape == "square":
        draw.rounded_rectangle(xy, round(look.wide * CORNER * scale + grow), fill=fill)
    else:
        draw.ellipse(xy, fill=fill)


def _strips(shift: int, band: int, high: int) -> list[tuple]:
    """한 방향으로 shift 만큼 옮기는 조각 — 사은품 쪽 가장자리에서 band 까지의 배경을 band+shift 로 늘리고(경계에서 1배, 바깥으로 갈수록 크게) 나머지는 그대로 민다.
    high 면 사은품이 큰 쪽(오른쪽·아래)이다."""
    if not shift:
        return [(0, SIZE, 0, SIZE)]
    wide = band + shift
    ramp = wide * RAMP
    less = shift / (wide - ramp / 2)                             # 가장 많이 늘어난 곳은 1/(1-less) 배

    def source(u):
        d = wide - u
        return band - (d - less * d * d / (2 * ramp) if d < ramp else d - less * (d - ramp / 2))
    cuts = [*range(0, wide, 2), wide]
    out = [(a, b, source(a), source(b)) for a, b in zip(cuts, cuts[1:])] + [(wide, SIZE, band, SIZE - shift)]
    return [(SIZE - b, SIZE - a, SIZE - v1, SIZE - v0) for a, b, v0, v1 in reversed(out)] if high else out


def make_way(goods, look, left=False):
    """본품 상자(0~1)를 사은품 반대쪽으로 얼마나 옮길까 → (가로, 세로 조각). 거의 안 가리게 되는 가장 작은 이동, 나아지는 게 적으면 None. left 면 (조각, 그래도 가려지는 몫)."""
    Image, ImageDraw, _, _ = _pil()
    hidden = Image.new("L", (SIZE // 2, SIZE // 2))              # 가림을 세는 지도 — 2px 한 칸이면 충분하다
    draw, r = ImageDraw.Draw(hidden), look.plus + 5 * look.k
    _photo_shape(draw, look, [v / 2 for v in look.ring], look.border / 2, 255, 0.5)
    draw.ellipse([v / 2 for v in (look.px - r, look.py - r, look.px + r, look.py + r)], fill=255)
    spot = [round(v * SIZE) for v in goods]
    bands, most = [], []
    for i, high in enumerate((look.right, look.low)):
        near, far = (SIZE - spot[i + 2], spot[i]) if high else (spot[i], SIZE - spot[i + 2])
        band, part = near - GUARD, (1 - 1 / STRETCH) * (1 - RAMP / 2)
        bands.append(band)
        most.append(0 if band < THIN else max(0, int(min(MOVE_MAX, far - EDGE, band * part / (1 - part)))))

    def cover(move):
        x, y = (-v if high else v for v, high in zip(move, (look.right, look.low)))
        at = [round(v / 2) for v in (spot[0] + x, spot[1] + y, spot[2] + x, spot[3] + y)]
        return hidden.crop(at).histogram()[-1] / ((at[2] - at[0]) * (at[3] - at[1]))
    seen = {(x, y): cover((x, y)) for x in range(0, most[0] + 1, MOVE_STEP) for y in range(0, most[1] + 1, MOVE_STEP)}
    enough = max(CLEAR, min(seen.values()) + SLACK)
    best = min((m for m, v in seen.items() if v <= enough), key=lambda m: (m[0] ** 2 + m[1] ** 2, seen[m]))
    move = None if seen[0, 0] - seen[best] < LEAST_GAIN else tuple(_strips(*v) for v in zip(best, bands, (look.right, look.low)))
    return (move, seen[best] if move else seen[0, 0]) if left else move


def compose(base: str, gift: str, out: str, size=None, pos=None, theme=None, goods=None, gift_box=None) -> str:
    """base 위에 gift 를 얹어 out(JPG)에 쓴다 → out. goods = 본품 상자(왼쪽, 위, 오른쪽, 아래 — 0~1)면 본품을 사은품 반대쪽으로 옮겨 덜 가리게 한다(크기는 그대로)."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 이미 사은품을 얹었거나 확대해 자른 그림입니다 — 원본을 주세요")
    Image, ImageDraw, ImageFilter, _ = _pil()

    look = _look(size, pos, theme)
    wide, k = look.wide, look.k
    photo = whole(io.BytesIO(read_gift(gift)), gift_box, wide * SCALE, f"사은품 사진({gift})") if gift_box else square(io.BytesIO(read_gift(gift)), wide * SCALE, f"사은품 사진({gift})이")
    move, hidden = make_way(goods, look, True) if goods else (None, 0)
    canvas = make_room(square(base, SIZE, f"대표이미지({base})가"), look) if gift_box and hidden > CROWDED else square(base, SIZE, f"대표이미지({base})가", move)

    def box(*xy):
        return [round(v * SCALE) for v in xy]
    layer = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), SHADOW[:3] + (0,))
    x0, y0, x1, y1 = look.ring
    _photo_shape(ImageDraw.Draw(layer), look, box(x0, y0 + 6 * k, x1, y1 + 6 * k), look.border * SCALE, SHADOW)
    layer = layer.filter(ImageFilter.GaussianBlur(7 * k * SCALE))
    draw = ImageDraw.Draw(layer)
    _photo_shape(draw, look, box(*look.ring), look.border * SCALE, look.edge)
    mask = Image.new("L", photo.size, 0)
    _photo_shape(ImageDraw.Draw(mask), look, (0, 0, photo.width - 1, photo.height - 1), 0, 255)
    layer.paste(photo, tuple(box(look.left, look.top)), mask)
    px, py = look.px, look.py
    for r, fill in ((look.plus + 5 * k, WHITE), (look.plus, look.badge)):
        draw.ellipse(box(px - r, py - r, px + r, py + r), fill=fill)
    for dx, dy in ((23 * k, 7 * k), (7 * k, 23 * k)):
        draw.rectangle(box(px - dx, py - dy, px + dx, py + dy), fill=WHITE)
    canvas.alpha_composite(layer.resize((SIZE, SIZE), Image.Resampling.LANCZOS))
    if gift_box:                                                 # 눈으로 볼 확대본과, 소개 그림에 쓸 추가 상품만의 컷
        _save_jpg(photo.resize((800, 800), Image.Resampling.LANCZOS), os.path.splitext(out)[0] + "-gift.jpg")
        _save_jpg(canvas.crop(tuple(round(min(SIZE, max(0, v))) for v in (x0 - 40, y0 - 40, x1 + 40, y1 + 40))).resize((900, 900), Image.Resampling.LANCZOS), os.path.splitext(out)[0] + "-look.jpg")
    return _save_jpg(canvas, out, MARK)


def _part(base, box):
    """메인 사진의 네모(px) → 가운데 정사각 기준 0~1."""
    im = _open(base, f"대표이미지({base})가")
    side = min(im.size)
    x, y = (im.width - side) / 2, (im.height - side) / 2
    if not (box[0] < box[2] and box[1] < box[3]):
        raise ThumbError("--main-box 는 왼쪽,위,오른쪽,아래 차례입니다")
    return tuple(min(1.0, max(0.0, (v - at) / side)) for v, at in zip(box, (x, y, x, y)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ("--base", "--gift", "--out"):
        ap.add_argument(flag, required=True)
    for flag in ("--gift-box", "--main-box"):
        ap.add_argument(flag, type=lambda v: tuple(int(n) for n in v.split(",")))
    args = ap.parse_args(argv)
    if any(b and len(b) != 4 for b in (args.gift_box, args.main_box)):
        ap.error("--gift-box·--main-box 는 x0,y0,x1,y1")
    try:
        print(f"Saved {compose(args.base, args.gift, args.out, goods=args.main_box and _part(args.base, args.main_box), gift_box=args.gift_box)}")
    except ThumbError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
