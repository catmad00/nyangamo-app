#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정밀의 상세 맨 위 배너 한 장(폭 860) — 제목 + 본품 카드 + 사은품 카드.

    python3 scripts/make_set_intro.py --dir <폴더>      intro.json 과 그림들로 intro.jpg 를 만든다

intro.json = {"color":"coral", "title":["첫 줄","둘째 줄"], "main":{"pic":"main.jpg","name":"상품 이름","count":1}, "gift":{"pic":"gift.jpg","name":"추가 상품 이름","line":"같이 쓰면 좋은 까닭","note":"핑크 발송"}}
note = 색·무늬가 여럿인 추가 상품에서 실제로 보내는 것(precise_run.py start 가 적어 준다, 없으면 뺀다).
그림은 폴더 안 파일 이름. 틀과 글자 크기는 여기서 정하고, 글은 상세에 적힌 것만 쓴다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from offer_words import promises  # noqa: E402

W, PAD = 860, 40
FAKE = re.compile(r"후기|리뷰|평점|별점|만족도|재구매|누적|판매량|1위|베스트|최저가|100%\s*(환불|만족|효과)")      # 상세에 없는 자랑 — 지어낸 말이 되기 쉬운 것


class Stop(Exception):
    pass


def _row(value, keys, size):
    return isinstance(value, dict) and all(isinstance(value.get(k), str) and 0 < len(value[k].strip()) <= n for k, n in zip(keys, size))


def checked(data) -> None:
    if not isinstance(data, dict):
        raise Stop("intro.json 을 읽지 못했습니다(JSON).")
    bad, title = [], data.get("title")
    if not isinstance(title, list) or not 1 <= len(title) <= 2 or not all(isinstance(t, str) and 0 < len(t.strip()) <= 20 for t in title):
        bad.append("title 은 20자까지 1~2줄")
    if not _row(data.get("main"), ("pic", "name"), (60, 30)):
        bad.append("main 에 pic·name(30자)")
    if not _row(data.get("gift"), ("pic", "name", "line"), (60, 24, 40)):
        bad.append("gift 에 pic·name(24자)·line(40자)")
    fake = FAKE.search(json.dumps([title, data.get("gift")], ensure_ascii=False))
    if fake:
        bad.append("«%s» — 상세에 없는 자랑은 쓰지 않습니다" % fake[0])
    false = promises(json.dumps([title, *((data.get(k) or {}).get(n) for k in ("main", "gift") if isinstance(data.get(k), dict) for n in ("name", "line"))], ensure_ascii=False), data.get("source"))
    if false:
        bad.append("«%s» — 개수는 명령이 적습니다. 글에서 뺍니다" % false[0])
    if bad:
        raise Stop("intro.json 을 고치세요: " + " · ".join(bad))


def make(folder) -> str:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
    from make_shorts import trimmed
    from make_top_banner import accent_colors, font_dir
    try:
        with open(os.path.join(folder, "intro.json"), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        raise Stop("intro.json 을 읽지 못했습니다(JSON).") from None
    checked(data)
    try:
        c = accent_colors(str(data.get("color") or ""))
    except ValueError as exc:
        raise Stop(str(exc)) from None
    fonts = font_dir()
    font = lambda weight, size: ImageFont.truetype(os.path.join(fonts, "Pretendard-%s.otf" % weight), size)
    pen = ImageDraw.Draw(Image.new("RGB", (4, 4)))

    def rows(text, f, wide):
        """낱말 사이에서만 줄을 바꾼다."""
        out = [""]
        for word in text.split():
            one = (out[-1] + " " + word).strip()
            if pen.textlength(one, font=f) <= wide or not out[-1]:
                out[-1] = one
            else:
                out.append(word)
        return out

    def alone(im, box):
        """흰 바탕에 상품만 놓였나 — 상품을 꼭 맞게 두른 네모의 둘레에 흰 곳이 많으면 그렇다(띠를 두른 사진은 둘레가 사진으로 차 있다)."""
        part = im.crop(box).resize((64, 64))
        rim = [part.getpixel(p) for k in range(64) for p in ((k, 0), (k, 63), (0, k), (63, k))]
        return sum(min(c) >= 245 for c in rim) >= len(rim) * 0.3

    def photo(name, side):
        path = os.path.join(folder, os.path.basename(name))
        try:
            with Image.open(path) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
        except OSError:
            raise Stop("그림 %s 를 읽지 못했습니다." % name) from None
        if min(im.size) < 300:
            raise Stop("그림 %s 는 %d×%d — 짧은 변이 300px 넘는 것으로 바꾸세요." % (name, *im.size))
        seen = ImageChops.difference(im, Image.new("RGB", im.size, "white")).convert("L").point(lambda v: 255 * (v > 10)).getbbox()
        if seen and min(seen[2] - seen[0], seen[3] - seen[1]) >= 300 and not alone(im, seen):
            im = im.crop(seen)                                   # 정사각을 맞추려고 둔 흰 띠는 뺀다
        elif seen and alone(im, seen):                           # 흰 바탕에 상품만 놓인 사진 — 정사각으로 앉혀 어느 쪽도 잘리지 않게
            box = im.crop(seen)
            room = round(max(box.size) * 1.08)
            im = Image.new("RGB", (max(300, room),) * 2, "white")
            im.paste(box, ((im.width - box.width) // 2, (im.height - box.height) // 2))
        slim = trimmed(im)                                       # 옆 그림이나 여백에서 딸려 온 얇은 띠
        im = slim if min(slim.size) >= 300 else im
        im = ImageOps.fit(im, (side, side), Image.Resampling.LANCZOS)
        mask = Image.new("L", (side, side), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, side - 1, side - 1), 22, fill=255)
        return im, mask

    title, gift, top = data["title"], data["gift"], 70 + 66 * len(data["title"])
    side = 370
    cards = 112 + side + 124
    im = Image.new("RGB", (W, top + cards), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, top), fill="#1F2937")
    big = next(f for f in (font("Bold", s) for s in range(50, 29, -2)) if max(pen.textlength(t, font=f) for t in title) <= W - 2 * PAD or f.size == 30)
    for i, line in enumerate(title):
        d.text((W / 2, 68 + i * 66), line.strip(), font=big, fill="#FFFFFF", anchor="mm")
    d.rectangle((0, top, W, top + cards), fill=c["tint"])
    chip, name, small = font("Bold", 28), font("Bold", 30), font("Medium", 25)

    def card(x, item, label, line="", last=""):
        y = top + 92                                            # 꼬리표는 사진 위 바깥에 — 물건을 가리지 않게
        pic, mask = photo(item["pic"], side)
        im.paste(pic, (x, y), mask)
        d.rounded_rectangle((x, y, x + side - 1, y + side - 1), 22, outline=c["line"], width=2)
        wide = pen.textlength(label, font=chip) + 44
        d.rounded_rectangle((x + (side - wide) / 2, y - 64, x + (side + wide) / 2, y - 14), 25, fill=c["accent"])
        d.text((x + side / 2, y - 39), label, font=chip, fill=c["on"], anchor="mm")
        f = next(f for f in (name, *(font("Bold", s) for s in range(28, 19, -2))) if pen.textlength(item["name"], font=f) <= side or f.size == 20)
        d.text((x + side / 2, y + side + 32), item["name"].strip(), font=f, fill="#111827", anchor="mm")
        for i, t in enumerate((rows(line, small, side) if line else [])[:1 if last else 2] + [last] * bool(last)):
            d.text((x + side / 2, y + side + 72 + i * 32), t, font=small, fill="#334155", anchor="mm")

    n = data["main"].get("count") if isinstance(data["main"].get("count"), int) else 1
    card(PAD, data["main"], "본품 %d개" % n)
    card(W - PAD - side, gift, "사은품 1개", gift["line"], str(gift.get("note") or "").strip()[:20])
    x, y = W / 2, top + 92 + side / 2
    d.ellipse((x - 36, y - 36, x + 36, y + 36), fill="#FFFFFF")
    d.ellipse((x - 30, y - 30, x + 30, y + 30), fill=c["accent"])
    d.rectangle((x - 15, y - 3, x + 15, y + 3), fill=c["on"])
    d.rectangle((x - 3, y - 15, x + 3, y + 15), fill=c["on"])
    out = os.path.join(folder, "intro.jpg")
    im.save(out, quality=93)
    return "배너를 만들었습니다 — %s (%d×%d). 크게 열어 글자와 물건이 잘리지 않았는지 본 뒤 put" % (out, *im.size)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True)
    try:
        print(make(ap.parse_args(argv).dir))
        return 0
    except (Stop, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    sys.exit(main())
