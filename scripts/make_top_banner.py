#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""상단 배너 — 사은품 있으면 860×520(사은품 카드), 없으면 860×405 슬림(이유 3줄).

    python3 scripts/make_top_banner.py --title "첫 줄" --title "둘째 줄" --color mustard --out banners/<번호>.jpg
        사은품형: --gift <사진 파일 또는 도매매 CDN 주소> --gift-name "이름" [--desc "설명"]…(2줄까지)
        슬림형:   --point "이유" --point "이유" --point "이유"
    python3 scripts/make_top_banner.py --colors mustard     이 강조색으로 쓸 색들만 출력(배너를 따로 그릴 때도 이 값으로)
    세트 안에서는 `nyangamo_set.py banner` 를 쓴다 — 사은품 이름·사진을 고른 기록에서 넣는다(손으로 넘기면 본품 이름이 찍힐 수 있다).

강조색 하나가 라벨·번호 네모·안내 칩에 모두 쓰인다. 칠 위 글자는 흰색이고, 흰 글자가 흐린 색은 같은 색조로 칠을 진하게 한다(중간 밝기 색에 검은 글자는 숫자로는 되어도 눈에 답답하다). 노랑처럼 아주 밝은 색만 칠을 그대로 두고 검은 글자.
종료코드: 0 정상 · 1 만들지 못함 · 2 사용법
"""
from __future__ import annotations

import argparse
import colorsys
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_thumb_gift import ThumbError, read_gift  # noqa: E402
from nyangamo_set import quiet_sync  # noqa: E402

# 미니앱 BANNER_PALETTE 와 같은 값(지침 §5) — 시험이 지킨다
PALETTE = {"teal": "#00A8C6", "navy": "#1F4E8C", "coral": "#E4572E", "mustard": "#E0A100",
           "forest": "#2E7D4F", "plum": "#7B3F8C", "rose": "#DB5272", "charcoal": "#37474F"}
W = 860
READS = 5.0                 # 글자와 바탕의 대비 — 폰에서 배너가 절반 아래로 줄어 본문 기준(4.5)보다 조금 높게


def font_dir() -> str:
    """Pretendard 가 있는 폴더 — 실행한 곳과 이 저장소에서 위로 올라가며 찾는다(피클은 저장소 밖 /workspace/assets/fonts)."""
    if os.environ.get("NYANGAMO_FONT_DIR"):
        return os.environ["NYANGAMO_FONT_DIR"]
    for folder in (os.getcwd(), os.path.dirname(os.path.abspath(__file__))):
        while True:
            fonts = os.path.join(folder, "assets", "fonts")
            if os.path.isfile(os.path.join(fonts, "Pretendard-Bold.otf")):
                return fonts
            folder, below = os.path.dirname(folder), folder
            if folder == below:
                break
    raise OSError("Pretendard 글꼴(assets/fonts/Pretendard-Bold.otf)을 찾지 못했습니다 — NYANGAMO_FONT_DIR 로 폴더를 알려 주세요.")


def _rgb(color: str) -> tuple[int, ...]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#%02X%02X%02X" % tuple(round(c) for c in rgb)


def contrast(a: str, b: str) -> float:
    """WCAG 2.x 대비."""
    def lum(color):
        r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in (c / 255 for c in _rgb(color)))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    lo, hi = sorted((lum(a), lum(b)))
    return (hi + 0.05) / (lo + 0.05)


def accent_colors(color: str) -> dict[str, str]:
    """강조색 이름이나 #RRGGBB → {accent 칠, on 칠 위 글자, ink 흰·옅은 바탕 위 글자, tint 옅은 바탕, line 옅은 테두리} — 색조는 모두 고른 색."""
    accent = PALETTE.get(color.strip().lower(), color.strip()).upper()
    if not re.fullmatch(r"#[0-9A-F]{6}", accent):
        raise ValueError(f"강조색은 {' · '.join(PALETTE)} 또는 #RRGGBB 입니다: {color}")

    def mix(part):
        return _hex(255 - (255 - c) * part for c in _rgb(accent))
    tint = mix(0.14)
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in _rgb(accent)))

    def deeper(ground):
        """ground 와 함께 놓아 읽힐 때까지 같은 색조로 진하게."""
        color, light = accent, l
        while contrast(color, ground) < READS and light > 0:
            light = max(0.0, light - 0.01)
            color = _hex(c * 255 for c in colorsys.hls_to_rgb(h, light, s))
        return color
    pale = contrast("#111827", accent) >= 9             # 노랑·분홍·하늘처럼 밝은 색 — 진하게 하면 다른 색이 된다
    return {"accent": accent if pale else deeper("#FFFFFF"), "on": "#111827" if pale else "#FFFFFF", "ink": deeper(tint), "tint": tint, "line": mix(0.35)}


_ORDER = re.compile(r"\s*(0?[1-9])(?:[.)](?!\d)\s*|\s+)(?=\S)")


def plain_points(points) -> list[str]:
    """앞에 붙여 온 순번을 뗀다 — 번호는 배너 배지가 그린다. «3 단 접이식» 같은 진짜 숫자는 두려고
    01~09 이거나, 둘 이상이 빠짐없이 자기 차례(1, 2, 3…)일 때만 순번으로 본다."""
    heads = [_ORDER.match(p) for p in points]
    in_turn = len(heads) > 1 and all(m and int(m[1]) == i for i, m in enumerate(heads, 1))
    return [p[m.end():] if m and (in_turn or m[1][0] == "0") else p for p, m in zip(points, heads)]


def make_banner(title_lines, out_path, color, gift=None, gift_name="", gift_desc_lines=(), points=(),
                badge_text="구매 시 실용 사은품 증정", note_text="본품과 함께 동봉 발송해 드립니다"):
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    c, fonts = accent_colors(color), font_dir()

    def font(weight, size):
        return ImageFont.truetype(os.path.join(fonts, f"Pretendard-{weight}.otf"), size)
    f_bold_36, f_bold_30, f_bold_26, f_bold_20 = (font("Bold", n) for n in (36, 30, 26, 20))
    f_med_21, f_med_18 = font("Medium", 21), font("Medium", 18)
    height = 520 if gift else 405
    bg = Image.new("RGB", (W, height), "#ffffff")
    draw = ImageDraw.Draw(bg)

    draw.rounded_rectangle([(20, 16), (W - 20, 172)], radius=18, fill="#27272a")
    y_start = 42 if len(title_lines) == 2 else 74
    for idx, line in enumerate(title_lines[:2]):
        draw.text(((W - draw.textlength(line, font=f_bold_36)) / 2, y_start + idx * 52), line, font=f_bold_36, fill="#ffffff")
    draw.rounded_rectangle([(20, 192), (W - 20, height - 16)], radius=18, fill="#f8fafc", outline="#e2e8f0", width=2)

    if gift:
        size, rx = 268, 340
        try:
            photo = ImageOps.exif_transpose(Image.open(io.BytesIO(read_gift(gift)))).convert("RGB")
        except (OSError, SyntaxError):
            raise ThumbError(f"사은품 사진이 그림 파일이 아닙니다: {gift}") from None
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).rounded_rectangle([(0, 0), (size, size)], radius=14, fill=255)
        bg.paste(ImageOps.fit(photo, (size, size), Image.Resampling.LANCZOS), (42, 214), mask)
        draw.rounded_rectangle([(42, 214), (42 + size, 214 + size)], radius=14, outline="#cbd5e1", width=2)
        draw.rounded_rectangle([(rx, 232), (rx + draw.textlength(badge_text, font=f_bold_20) + 32, 272)], radius=20, fill=c["accent"])
        draw.text((rx + 16, 240), badge_text, font=f_bold_20, fill=c["on"])
        name_font = next((f for f in (f_bold_30, f_bold_26, f_bold_20) if draw.textlength(gift_name, font=f) <= W - 40 - rx), f_bold_20)
        draw.text((rx, 294), gift_name, font=name_font, fill="#0f172a")
        for i, line in enumerate(gift_desc_lines[:2]):
            draw.text((rx, 344 + i * 32), line, font=f_med_21, fill="#475569")
        draw.rounded_rectangle([(rx, 426), (rx + 360, 464)], radius=10, fill=c["tint"], outline=c["line"], width=1)
        draw.text((rx + 16, 434), note_text, font=f_med_18, fill=c["ink"])
    else:
        for i, line in enumerate(plain_points(points)[:3]):
            y, no = 208 + i * 60, f"0{i + 1}"
            draw.rounded_rectangle([(44, y), (92, y + 48)], radius=10, fill=c["accent"])
            draw.text((68 - draw.textlength(no, font=f_bold_20) / 2, y + 12), no, font=f_bold_20, fill=c["on"])
            draw.text((112, y + 8), line, font=f_bold_26, fill="#0f172a")

    bg.save(out_path, quality=95)
    print(f"Saved {out_path} (강조 {c['accent']} · 글자 {c['ink']})")
    quiet_sync()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--colors", metavar="강조색")
    ap.add_argument("--color", help="강조색 이름 또는 #RRGGBB — 가공 기록의 banner_color 와 같은 값")
    for flag in ("--title", "--desc", "--point"):
        ap.add_argument(flag, action="append", default=[])
    for flag in ("--gift", "--gift-name", "--out"):
        ap.add_argument(flag)
    args = ap.parse_args(argv)
    try:
        if args.colors:
            print(json.dumps(accent_colors(args.colors)))
            return 0
        if not (args.title and args.color and args.out) or not (args.gift and args.gift_name or len(args.point) == 3):
            ap.error("--title · --color · --out 과 (--gift · --gift-name) 또는 --point 3개가 필요합니다")
        make_banner(args.title, args.out, args.color, args.gift, args.gift_name, args.desc, args.point)
    except (ThumbError, ValueError, OSError) as exc:
        print(f"배너를 만들지 못했습니다: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
