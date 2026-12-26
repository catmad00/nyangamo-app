#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""정밀 소개 글 — 상세 맨 위 그림(폭 860)과, 그 아래·맨 끝에 들어가는 글.

    python3 scripts/make_set_intro.py --dir <폴더>      intro.json 과 그림들로 intro.jpg 를 만든다

intro.json = {"color":"coral", "title":["첫 줄","둘째 줄"],
  "main":{"pic":"main.jpg","name":"상품 이름","count":1}, "gift":{"pic":"gift.jpg","name":"추가 상품 이름","line":"같이 쓰면 좋은 까닭"}(추가 상품이 없으면 뺀다),
  "points":[{"pic":"1.jpg","title":"짧은 제목","line":"상세에 적힌 근거 한 줄"} × 3],
  "hook":"공감 한 줄", "who":["이런 분" 2~3], "sum":"핵심 요약 한 줄", "faq":[["질문","답"] × 3], "spec":["재질: …" 2~6]}
그림은 폴더 안 파일 이름. 틀과 글자 크기는 여기서 정하고, 글은 상세에 적힌 것만 쓴다(후기·숫자를 지어내지 않는다).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

W, PAD = 860, 40
FAKE = re.compile(r"후기|리뷰|평점|별점|만족도|재구매|누적|판매량|1위|베스트|최저가|100%\s*(환불|만족|효과)")      # 상세에 없는 자랑 — 지어낸 말이 되기 쉬운 것
LIMITS = {"hook": (8, 40), "sum": (10, 90)}
MARKS = ('<div class="nyangamo-set-top">', '<div class="nyangamo-set-end">')
BLOCK_RE = re.compile(r'<div class="nyangamo-set-(?:top|end)">.*?</div>\s*', re.S)


class Stop(Exception):
    pass


def _row(value, keys, size):
    return isinstance(value, dict) and all(isinstance(value.get(k), str) and 0 < len(value[k].strip()) <= n for k, n in zip(keys, size))


def words(data) -> dict:
    """글만 — 앱에 함께 올려 저장할 때 상세에 넣는다. 모자라거나 지어낸 듯한 말이면 멈춘다."""
    bad = []
    for k, (least, most) in LIMITS.items():
        if not isinstance(data.get(k), str) or not least <= len(data[k].strip()) <= most:
            bad.append("%s 는 %d~%d자" % (k, least, most))
    lines = lambda k, least, most, long: isinstance(data.get(k), list) and least <= len(data[k]) <= most and all(isinstance(v, str) and 0 < len(v.strip()) <= long for v in data[k])
    if not lines("who", 2, 3, 40):
        bad.append("who 는 40자까지 2~3줄")
    if not lines("spec", 2, 6, 60):
        bad.append("spec 은 60자까지 2~6줄")
    faq = data.get("faq")
    if not isinstance(faq, list) or len(faq) != 3 or not all(isinstance(r, list) and len(r) == 2 and all(isinstance(v, str) and 0 < len(v.strip()) <= 90 for v in r) for r in faq):
        bad.append("faq 는 [질문, 답] 3개(90자까지)")
    if bad:
        raise Stop("intro.json 을 고치세요: " + " · ".join(bad))
    out = {k: data[k].strip() for k in LIMITS}
    out.update({k: [v.strip() for v in data[k]] for k in ("who", "spec")}, faq=[[v.strip() for v in r] for r in faq])
    return out


def checked(data) -> dict:
    if not isinstance(data, dict):
        raise Stop("intro.json 을 읽지 못했습니다(JSON).")
    text, bad = words(data), []
    title = data.get("title")
    if not isinstance(title, list) or not 1 <= len(title) <= 2 or not all(isinstance(t, str) and 0 < len(t.strip()) <= 20 for t in title):
        bad.append("title 은 20자까지 1~2줄")
    if not _row(data.get("main"), ("pic", "name"), (60, 30)):
        bad.append("main 에 pic·name(30자)")
    if data.get("gift") is not None and not _row(data["gift"], ("pic", "name", "line"), (60, 24, 40)):
        bad.append("gift 에 pic·name(24자)·line(40자)")
    points = data.get("points")
    if not isinstance(points, list) or len(points) != 3 or not all(_row(p, ("pic", "title", "line"), (60, 16, 50)) for p in points):
        bad.append("points 3개에 pic·title(16자)·line(50자)")
    elif len({p["pic"] for p in points}) < 3:
        bad.append("points 의 그림이 서로 달라야 합니다")
    fake = FAKE.search(json.dumps([title, data.get("points"), data.get("gift"), text], ensure_ascii=False))
    if fake:
        bad.append("«%s» — 상세에 없는 자랑은 쓰지 않습니다" % fake[0])
    if bad:
        raise Stop("intro.json 을 고치세요: " + " · ".join(bad))
    return text


def make(folder) -> str:
    from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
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
        if seen and min(seen[2] - seen[0], seen[3] - seen[1]) >= 300:
            im = im.crop(seen)                                   # 정사각을 맞추려고 둔 흰 띠는 뺀다
        im = ImageOps.fit(im, (side, side), Image.Resampling.LANCZOS)
        mask = Image.new("L", (side, side), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, side - 1, side - 1), 22, fill=255)
        return im, mask

    title, gift, top = data["title"], data.get("gift"), 70 + 66 * len(data["title"])
    side = 370 if gift else 520
    cards = 112 + side + (124 if gift else 90)
    each = 340
    im = Image.new("RGB", (W, top + cards + 24 + 3 * (each + 24) + 24), "#FFFFFF")
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, top), fill="#1F2937")
    big = next(f for f in (font("Bold", s) for s in range(50, 29, -2)) if max(pen.textlength(t, font=f) for t in title) <= W - 2 * PAD or f.size == 30)
    for i, line in enumerate(title):
        d.text((W / 2, 68 + i * 66), line.strip(), font=big, fill="#FFFFFF", anchor="mm")
    d.rectangle((0, top, W, top + 6), fill=c["accent"])
    d.rectangle((0, top + 6, W, top + cards), fill=c["tint"])
    chip, name, small = font("Bold", 24), font("Bold", 28), font("Medium", 23)

    def card(x, item, label, line=""):
        y = top + 92                                            # 꼬리표는 사진 위 바깥에 — 물건을 가리지 않게
        pic, mask = photo(item["pic"], side)
        im.paste(pic, (x, y), mask)
        d.rounded_rectangle((x, y, x + side - 1, y + side - 1), 22, outline=c["line"], width=2)
        wide = pen.textlength(label, font=chip) + 36
        d.rounded_rectangle((x + (side - wide) / 2, y - 58, x + (side + wide) / 2, y - 14), 22, fill=c["accent"])
        d.text((x + side / 2, y - 36), label, font=chip, fill=c["on"], anchor="mm")
        f = next(f for f in (name, *(font("Bold", s) for s in range(26, 19, -2))) if pen.textlength(item["name"], font=f) <= side or f.size == 20)
        d.text((x + side / 2, y + side + 32), item["name"].strip(), font=f, fill="#111827", anchor="mm")
        for i, t in enumerate(rows(line, small, side)[:2] if line else []):
            d.text((x + side / 2, y + side + 70 + i * 30), t, font=small, fill="#475569", anchor="mm")

    n = data["main"].get("count") if isinstance(data["main"].get("count"), int) else 1
    if gift:
        card(PAD, data["main"], "본품 %d개" % n)
        card(W - PAD - side, gift, "사은품 1개", gift["line"])
        x, y = W / 2, top + 92 + side / 2
        d.ellipse((x - 36, y - 36, x + 36, y + 36), fill="#FFFFFF")
        d.ellipse((x - 30, y - 30, x + 30, y + 30), fill=c["accent"])
        d.rectangle((x - 15, y - 3, x + 15, y + 3), fill=c["on"])
        d.rectangle((x - 3, y - 15, x + 3, y + 15), fill=c["on"])
    else:
        card((W - side) // 2, data["main"], "구성 %d개" % n)
    head, body, no = font("Bold", 36), font("Medium", 26), font("Bold", 24)
    for i, p in enumerate(data["points"]):
        y = top + cards + 24 + i * (each + 24)
        d.rounded_rectangle((PAD - 16, y, W - PAD + 16, y + each), 26, fill="#F8FAFC", outline="#E2E8F0", width=2)
        pic, mask = photo(p["pic"], each - 40)
        left = i % 2 == 0
        im.paste(pic, (PAD if left else W - PAD - (each - 40) - 4, y + 20), mask)
        x, wide = PAD + each - 8 if left else PAD + 16, W - 2 * PAD - each
        say, why = rows(p["title"], head, wide)[:2], rows(p["line"], body, wide)[:3]
        ty = y + (each - (56 + len(say) * 46 + 14 + len(why) * 36)) / 2
        d.rounded_rectangle((x, ty, x + 52, ty + 38), 10, fill=c["accent"])
        d.text((x + 26, ty + 19), "0%d" % (i + 1), font=no, fill=c["on"], anchor="mm")
        for k, t in enumerate(say):
            d.text((x, ty + 56 + k * 46), t, font=head, fill="#111827")
        for k, t in enumerate(why):
            d.text((x, ty + 56 + len(say) * 46 + 14 + k * 36), t, font=body, fill="#475569")
    out = os.path.join(folder, "intro.jpg")
    im.save(out, quality=93)
    return "소개 그림을 만들었습니다 — %s (%d×%d). 크게 열어 글자가 잘리지 않았는지, 그림이 글과 맞는지 본 뒤 put" % (out, *im.size)


def blocks(text, image, alt) -> tuple[str, str]:
    """저장할 상세 글 (맨 위, 맨 끝) — 기본 모드의 상·하단 블록(지침 §5)과 같은 글꼴·크기."""
    e = html.escape
    p = lambda body, size=16, color="#1e293b", bold=False: '<p style="text-align:center"><span style="font-family:Tahoma;font-size:%dpx;color:%s">%s</span></p>\n' % (size, color, "<strong>%s</strong>" % body if bold else body)
    top = '<p style="text-align:center"><img src="%s" alt="%s"></p>\n' % (e(image, True), alt) if image else ""
    if not text:
        return (MARKS[0] + top + "</div>\n" if top else ""), ""
    top += "<p>&nbsp;</p>\n" + p(e(text["hook"]), 22, "#ea580c", True) + p("이런 분께 추천해요", 18, "#2563eb", True) + "".join(p(e(w)) for w in text["who"]) + "<p>&nbsp;</p>\n"
    end = "<p>&nbsp;</p>\n" + p(e(text["sum"]), 18, "#2563eb", True) + p("자주 묻는 질문", 18, "#2563eb", True) + "".join(p("Q. " + e(q), 16, "#1e293b", True) + p("A. " + e(a)) for q, a in text["faq"])
    end += p("상품 정보", 18, "#2563eb", True) + "".join(p(e(s), 14) for s in text["spec"])
    return MARKS[0] + top + "</div>\n", MARKS[1] + end + "</div>\n"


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
