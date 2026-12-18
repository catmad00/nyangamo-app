#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""대표이미지 우측 상단에 사은품 사진을 원형으로 얹는다(흰 테두리 · 옅은 그림자 · 빨간 «+» · 글자 없음).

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

SIZE, CIRCLE, MARGIN, BORDER, PLUS = 1000, 310, 34, 10, 46       # 1000px 기준: 원 지름 · 여백 · 흰 테두리 · «+» 반지름
SCALE = 4                                                        # 크게 그려 줄인다 — 원 가장자리가 매끈하게
RED, WHITE, SHADOW = (239, 68, 68, 255), (255, 255, 255, 255), (15, 23, 42, 70)
MARK = b"nyangamo-thumb-gift"
HOSTS = ("domeggook.com", "domemedb.com", "domeme.com")
MAX_BYTES = 15 * 1024 * 1024


class ThumbError(Exception):
    """합성하지 못한 까닭."""


def is_composed(path: str) -> bool:
    """이미 사은품을 얹은 그림인가(이 스크립트가 만든 JPG)."""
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


def square(src, size, what):
    """찌그러뜨리지 않고 가운데를 정사각으로 · 투명한 곳은 흰색."""
    Image, _, _, ImageOps = _pil()
    try:
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ThumbError(f"{what} 그림 파일이 아닙니다") from None
    return ImageOps.fit(Image.alpha_composite(Image.new("RGBA", im.size, WHITE), im), (size, size), Image.Resampling.LANCZOS)


def _save_jpg(canvas, out: str, comment: bytes = b"") -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = f"{out}.{os.getpid()}.tmp"
    canvas.convert("RGB").save(tmp, format="JPEG", quality=95, **({"comment": comment} if comment else {}))
    os.replace(tmp, out)
    return out


def plain(base: str, out: str) -> str:
    """사은품 없이 올릴 그림 — base(Flow PNG 등)를 1000×1000 JPG 로만 바꾼다(표시 없음 · 원본은 그대로)."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 사은품을 얹은 그림입니다 — 원본을 주세요")
    return _save_jpg(square(base, SIZE, f"대표이미지({base})가"), out)


def compose(base: str, gift: str, out: str) -> str:
    """base 위에 gift 를 얹어 out(JPG)에 쓴다 → out."""
    if is_composed(base):
        raise ThumbError(f"{base} 는 이미 사은품을 얹은 그림입니다 — 원본을 주세요")
    Image, ImageDraw, ImageFilter, _ = _pil()

    photo = square(io.BytesIO(read_gift(gift)), CIRCLE * SCALE, f"사은품 사진({gift})이")
    canvas = square(base, SIZE, f"대표이미지({base})가")
    left, top = SIZE - MARGIN - CIRCLE, MARGIN
    px, py = left + 26, top + CIRCLE - 26                        # «+» 는 원의 왼쪽 아래
    ring = (left - BORDER, top - BORDER, left + CIRCLE + BORDER, top + CIRCLE + BORDER)

    def box(*xy):
        return [v * SCALE for v in xy]
    layer = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), SHADOW[:3] + (0,))
    ImageDraw.Draw(layer).ellipse(box(ring[0], ring[1] + 6, ring[2], ring[3] + 6), fill=SHADOW)
    layer = layer.filter(ImageFilter.GaussianBlur(7 * SCALE))
    draw = ImageDraw.Draw(layer)
    draw.ellipse(box(*ring), fill=WHITE)
    mask = Image.new("L", photo.size, 0)
    ImageDraw.Draw(mask).ellipse((0, 0, photo.width - 1, photo.height - 1), fill=255)
    layer.paste(photo, (left * SCALE, top * SCALE), mask)
    draw.ellipse(box(px - PLUS - 5, py - PLUS - 5, px + PLUS + 5, py + PLUS + 5), fill=WHITE)
    draw.ellipse(box(px - PLUS, py - PLUS, px + PLUS, py + PLUS), fill=RED)
    draw.rectangle(box(px - 23, py - 7, px + 23, py + 7), fill=WHITE)
    draw.rectangle(box(px - 7, py - 23, px + 7, py + 23), fill=WHITE)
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
