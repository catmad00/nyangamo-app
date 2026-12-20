#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대표이미지 한 귀퉁이에 사은품 사진을 얹는다(테두리 · 옅은 그림자 · «+» · 글자 없음). 크기·자리·테마는 맞춤설정.

    python3 scripts/make_thumb_gift.py --base <사은품 없는 이미지> --gift <파일 또는 도매매 CDN 주소> --out <파일.jpg>

출력은 1000×1000 JPG. 합성본에는 표시(MARK)가 남아 그 위에 또 얹지 않는다 — 사은품을 바꾸면 원본에서 다시 만든다.
세트를 돌릴 때는 저장 스크립트(speedgo_mybox_edit.py --image-file)가 스스로 부르니 따로 부를 일이 없다.
종료코드: 0 정상 · 1 합성 실패(이유는 stderr) · 2 사용법
"""
from __future__ import annotations

import argparse
import io
import os
import sys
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
MARK = b"nyangamo-thumb-gift"                                     # 완성본 표시 — 사은품을 얹었거나 여백을 잘랐다
ZOOM = 1.15                                                      # 여백을 두고 만든 그림을 이만큼 키운다(폭의 13% 를 자른다 · 15% 를 넘기지 않는다)
HOSTS = ("domeggook.com", "domemedb.com", "domeme.com")
MAX_BYTES = 15 * 1024 * 1024


class ThumbError(Exception):
    """합성하지 못한 까닭."""


def is_composed(path: str) -> bool:
    """이미 사은품을 얹었거나 여백을 자른 그림인가(이 스크립트가 만든 JPG) — 그 위에 또 하지 않고 원본에서 다시 만든다."""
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


def square(src, size, what, at=None):
    """찌그러뜨리지 않고 가운데를 정사각으로 · 투명한 곳은 흰색. at=(가로, 세로 0~1) 이면 그 정사각 안에서 1/ZOOM 창을 at 쪽에 두고 자른다."""
    Image, _, _, ImageOps = _pil()
    try:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ThumbError(f"{what} 그림 파일이 아닙니다") from None
    im = Image.alpha_composite(Image.new("RGBA", im.size, WHITE), im)
    if at is None:
        return ImageOps.fit(im, (size, size), Image.Resampling.LANCZOS)
    side = min(im.size)
    cut = side / ZOOM
    left, top = ((full - side) / 2 + (side - cut) * a for full, a in zip(im.size, at))
    return im.resize((size, size), Image.Resampling.LANCZOS, box=(left, top, left + cut, top + cut))


def _save_jpg(canvas, out: str, comment: bytes = b"") -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = f"{out}.{os.getpid()}.tmp"
    canvas.convert("RGB").save(tmp, format="JPEG", quality=95, **({"comment": comment} if comment else {}))
    os.replace(tmp, out)
    return out


def plain(base: str, out: str, room: bool = False) -> str:
    """사은품 없이 올릴 그림 — base(Flow PNG 등)를 1000×1000 JPG 로만 바꾼다(표시 없음 · 원본은 그대로). room 이면 둘레 여백을 잘라 꽉 채우고 표시를 남긴다."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 이미 사은품을 얹었거나 여백을 자른 그림입니다 — 원본을 주세요")
    return _save_jpg(square(base, SIZE, f"대표이미지({base})가", (0.5, 0.5) if room else None), out, MARK if room else b"")


def _look(table: dict, value, default: str):
    return table[value if isinstance(value, str) and value in table else default]


def compose(base: str, gift: str, out: str, size=None, pos=None, theme=None, room: bool = False) -> str:
    """base 위에 gift 를 얹어 out(JPG)에 쓴다 → out. 모르는 크기·자리·테마는 기본값.

    room(여백을 두고 만든 그림)이면 사은품이 놓일 귀퉁이 쪽을 남기고 잘라 본품을 반대쪽으로 옮긴다."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 이미 사은품을 얹었거나 여백을 자른 그림입니다 — 원본을 주세요")
    Image, ImageDraw, ImageFilter, _ = _pil()

    wide = _look(SIZES, size, DEFAULTS["size"])
    right, low = _look(SPOTS, pos, DEFAULTS["pos"])
    shape, border, edge, badge = _look(THEMES, theme, DEFAULTS["theme"])
    k = wide / UNIT                                              # 여백·테두리·«+»·그림자는 사진 크기에 비례
    photo = square(io.BytesIO(read_gift(gift)), wide * SCALE, f"사은품 사진({gift})이")
    canvas = square(base, SIZE, f"대표이미지({base})가", (right, low) if room else None)
    margin, border, inset, plus = MARGIN * k, border * k, INSET * k, PLUS * k
    left, top = SIZE - margin - wide if right else margin, SIZE - margin - wide if low else margin
    px = left + inset if right else left + wide - inset          # «+» 는 늘 그림 한가운데를 향한 귀퉁이
    py = top + inset if low else top + wide - inset

    def box(*xy):
        return [round(v * SCALE) for v in xy]

    def photo_shape(draw, xy, grow, fill):
        if shape == "square":
            draw.rounded_rectangle(xy, round((wide * CORNER + grow) * SCALE), fill=fill)
        else:
            draw.ellipse(xy, fill=fill)
    layer = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), SHADOW[:3] + (0,))
    ring = (left - border, top - border, left + wide + border, top + wide + border)
    photo_shape(ImageDraw.Draw(layer), box(ring[0], ring[1] + 6 * k, ring[2], ring[3] + 6 * k), border, SHADOW)
    layer = layer.filter(ImageFilter.GaussianBlur(7 * k * SCALE))
    draw = ImageDraw.Draw(layer)
    photo_shape(draw, box(*ring), border, edge)
    mask = Image.new("L", photo.size, 0)
    photo_shape(ImageDraw.Draw(mask), (0, 0, photo.width - 1, photo.height - 1), 0, 255)
    layer.paste(photo, tuple(box(left, top)), mask)
    for r, fill in ((plus + 5 * k, WHITE), (plus, badge)):
        draw.ellipse(box(px - r, py - r, px + r, py + r), fill=fill)
    for dx, dy in ((23 * k, 7 * k), (7 * k, 23 * k)):
        draw.rectangle(box(px - dx, py - dy, px + dx, py + dy), fill=WHITE)
    canvas.alpha_composite(layer.resize((SIZE, SIZE), Image.Resampling.LANCZOS))

    return _save_jpg(canvas, out, MARK)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for flag in ("--base", "--gift", "--out"):
        ap.add_argument(flag, required=True)
    args = ap.parse_args(argv)
    try:
        print(f"Saved {compose(args.base, args.gift, args.out)}")
    except ThumbError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
