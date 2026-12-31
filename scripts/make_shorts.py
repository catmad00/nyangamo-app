#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""쇼츠 — 상세의 실제 사진과 대본 7줄로 세로 영상(1080×1920)을 만든다. 틀과 값은 docs/shorts-template.md.

    python3 scripts/make_shorts.py cuts --dir <폴더> <상세 그림 파일이나 주소…>     상세를 장면감으로 나눠 pics/<번호>.jpg 와 번호 시트를 낸다(AI 없이)
    python3 scripts/make_shorts.py lines --dir <폴더>                             make 가 목소리를 못 만들 때만 — 줄마다 만들 파일 이름과 읽을 글(글이 바뀌면 이름도 바뀐다)
    python3 scripts/make_shorts.py make --dir <폴더>                              plan.json 으로 목소리 일곱 줄을 만들어 voice/ 에 두고 shorts.mp4 · small.mp4 · cover.jpg · shorts.json · shots.jpg(눈으로 볼 컷 모음)

plan.json = {"title":"제목","sub":"보조 한 줄","name":"영상 제목 20자","scenes":[{"line":"자막 겸 대본","shots":[{"pic":3,"at":[0.5,0.4],"move":"in"}, …]} × 7]}
  shots = 그 줄 동안 넘길 컷 하나나 둘(컷이 하나면 pic·crop·at·move 를 줄에 바로 적어도 된다). 1번 줄 = 공감 연출 컷(pics/hook1.jpg → "pic":"hook1"), 2번 줄 = 해결.
  crop = [왼쪽,위,크기](0~1) 그림 속 글자나 다른 물건을 빼고 쓸 정사각 자리(없으면 전체) · at = 확대가 향하는 곳(0~1) · move = in · out · left · right. 색과 글꼴은 look.json(precise_run.py start 가 적는다).
장면마다 scenes/<번호>.mp4 를 따로 둔다 — 고친 장면만 다시 만들어 이어 붙인다. 새로 그리는 것은 연출 컷(hook…)뿐이고 상품은 상세의 실제 사진만 쓴다.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

W, H, FPS = 1080, 1920, 30
TOP, BOTTOM = 330, 1410                          # 위 배너 끝 · 가운데 그림 끝
SCENES = 7
LINE, TOTAL = (8, 30), 170                       # 대본 한 줄 글자 수 · 전체
SPEED, GAP, PAUSE, LOUD = 1.30, 0.06, 0.18, -15.1
SHORTEST, LONGEST = 1.4, 3.6                     # 장면 하나(초)
FIRST = 2.6                                      # 공감 줄은 여기까지 — 3초 안에 해결이 보이게
SYNC = 0.1                                       # 완성본에서 자막이 바뀐 뒤 그 말이 들리기까지 — 이보다 어긋나면 멈춘다
SHOTS, PICS = 10, 6                              # 서로 다른 컷(그림+자른 자리)·서로 다른 그림이 적어도 이만큼
MOVES = {"in": (1.02, 1.15, 0), "out": (1.15, 1.02, 0), "left": (1.12, 1.12, 1), "right": (1.12, 1.12, -1)}
VOICES = ("ko-kr-podcaster-4", "ko-kr-assistant-3", "ko-kr-storyteller-9", "ko-kr-podcaster-9", "ko-kr-assistant-5", "ko-kr-storyteller-1")      # 여 셋 · 남 셋 — start 가 영상마다 다르게 뽑아 look.json 에 적는다
CROP_LEAST = 0.35                                # crop 의 한 변은 이만큼부터 — 더 작으면 흐리다
SOUNDS = ("mp3", "wav", "m4a", "ogg")
FILE_MAX = 11 * 1024 * 1024
FONT_AT = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {"Black Han Sans": ("BlackHanSans-Regular.ttf", "blackhansans/BlackHanSans-Regular.ttf"), "Do Hyeon": ("DoHyeon-Regular.ttf", "dohyeon/DoHyeon-Regular.ttf"),
         "Jua": ("Jua-Regular.ttf", "jua/Jua-Regular.ttf"), "Hahmlet": ("Hahmlet[wght].ttf", "hahmlet/Hahmlet%5Bwght%5D.ttf")}


class Stop(Exception):
    pass


# ---- 색·글꼴 ----------------------------------------------------------------
def rgb(value):
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def light(c):
    part = [v / 255 / 12.92 if v / 255 <= 0.03928 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * part[0] + 0.7152 * part[1] + 0.0722 * part[2]


def contrast(a, b):
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def paint(color):
    """배너 색 → (배경, 글자, 보조 글자, 강조) — 어떤 색이든 읽히게."""
    back = rgb(color)
    ink = max((rgb("#FFFFFF"), rgb("#111827")), key=lambda c: contrast(c, back))
    soft = ink
    for mix in (0.3, 0.2, 0.1):
        soft = tuple(round(i + (b - i) * mix) for i, b in zip(ink, back))
        if contrast(soft, back) >= 4.5:
            break
    else:
        soft = ink
    return back, ink, soft, next((c for c in (rgb("#FF6B35"), rgb("#C2410C")) if contrast(c, back) >= 3), ink)


def font_file(name, bold=True):
    """기본체는 Pretendard, 나머지는 처음 쓸 때 한 번 받는다. 못 받으면 기본체로."""
    from make_top_banner import font_dir
    base = os.path.join(font_dir(), "Pretendard-Bold.otf")
    if name not in FONTS or not bold:
        return base
    import nyangamo_set as ns
    path = os.path.join(ns.ROOT, "fonts", FONTS[name][0])
    if not os.path.isfile(path):
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with urllib.request.urlopen(FONT_AT + FONTS[name][1], timeout=30) as res, open(path + ".part", "wb") as fh:
                shutil.copyfileobj(res, fh)
            os.replace(path + ".part", path)
        except OSError:
            return base
    return path


def fit(draw, text, path, size, least, wide):
    """폭에 맞게 글자를 줄인다 → (글꼴, 줄들). 가장 작게 해도 넘치면 뜻이 끊기는 가까운 빈칸에서 두 줄."""
    from PIL import ImageFont
    long = lambda t, f: draw.textlength(t, font=f)
    for s in range(size, least - 1, -2):
        font = ImageFont.truetype(path, s)
        if long(text, font) <= wide:
            return font, [text]
    spots = [i for i, c in enumerate(text) if c == " "] or [len(text) // 2]
    cut = min(spots, key=lambda i: abs(i - len(text) / 2))
    rows = [text[:cut].strip(), text[cut:].strip()]
    for s in range(size, 30, -2):
        font = ImageFont.truetype(path, s)
        if max(long(r, font) for r in rows) <= wide:
            break
    return font, rows


# ---- 상세를 장면감으로 -------------------------------------------------------
def load(source):
    import io
    from PIL import Image
    if re.match(r"https?://", source):
        from detail_top import fetch
        return Image.open(io.BytesIO(fetch(source))).convert("RGB")
    return Image.open(source).convert("RGB")


def split(im, least=300):
    """긴 상세 → 여백(한 가지 색으로 된 가로줄)에서 나눈 조각들. 너무 길면 정사각에 가깝게 더 나눈다."""
    from PIL import Image, ImageStat
    small = im.convert("L").resize((64, im.height), Image.BOX)
    data, plain = small.tobytes(), []
    for y in range(im.height):
        row = data[y * 64:y * 64 + 64]
        plain.append(max(row) - min(row) <= 6)
    parts, top, y = [], None, 0
    while y < im.height:
        if plain[y]:
            end = y
            while end < im.height and plain[end]:
                end += 1
            if end - y >= 14 or end == im.height:        # 여백
                if top is not None:
                    parts.append((top, y))
                    top = None
            y = end
        else:
            top = y if top is None else top
            y += 1
    if top is not None:
        parts.append((top, im.height))
    out = []
    for a, b in parts:
        n = max(1, round((b - a) / im.width))
        for k in range(n):
            box = (0, a + (b - a) * k // n, im.width, a + (b - a) * (k + 1) // n)
            if box[3] - box[1] >= least and max(ImageStat.Stat(im.crop(box).convert("L").resize((64, 64))).stddev) >= 12:
                out.append(im.crop(box))
    return out


def square(im):
    """정사각으로 — 조금 넘치면 자르고, 많이 길쭉하면 가장자리 색으로 채운다(물건이 잘리지 않게)."""
    from PIL import Image
    w, h = im.size
    if max(w, h) <= min(w, h) * 1.25:
        s = min(w, h)
        return im.crop(((w - s) // 2, (h - s) // 2, (w + s) // 2, (h + s) // 2))
    s = max(w, h)
    side = Image.new("RGB", (s, s), im.resize((1, 1), Image.BOX).getpixel((0, 0)) if len(set(im.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)))) > 1 else im.getpixel((0, 0)))
    side.paste(im, ((s - w) // 2, (s - h) // 2))
    return side


def trim_box(im):
    """가장자리에 남은 얇은 띠(이웃 그림이나 흰 여백)를 뺀 네모 — 배경이 이어지는 것은 그대로 둔다. 쇼츠 컷·배너·원에 얹는 추가 상품 사진이 같이 쓴다."""
    from PIL import Image
    most, box = round(im.width * 0.16), [0, 0, im.width, im.height]
    for side, turn in enumerate((90, 0, -90, 180)):                 # 왼쪽 · 위 · 오른쪽 · 아래를 차례로 위로 돌려 본다
        up = im.convert("L").rotate(-turn, expand=True)
        up = up.resize((64, up.height), Image.BOX)
        rows = [up.crop((0, y, 64, y + 1)).tobytes() for y in range(most + 9)]
        for y in range(most, 0, -1):
            near = rows[max(0, y - 6):y]                         # 경계에 붙은 줄만 고르면 된다 — 그 바깥에 이웃 글자 끝이 섞여 있어도 띠다
            level = sorted(near[-1])[32]
            edge = next((k for k in range(1, 9) if sum(abs(v - level) > 25 for v in rows[y + k]) >= 45), 0)      # 압축에 번진 몇 줄은 건너본다
            if edge and all(max(r) - min(r) <= 12 and abs(sorted(r)[32] - level) <= 12 for r in near):
                box[side] += (y + edge + 2) * (1 if side < 2 else -1)
                break
    return tuple(box)


def trimmed(im):
    return im.crop(trim_box(im))


def pieces(sources, most=60):
    """상세 그림들 → (장면감 조각들, 못 읽은 그림 수). 한 장이 깨졌다고 나머지를 버리지 않는다."""
    def one(src):
        try:
            im = load(src)
        except Exception:
            return None
        return [p for p in (split(im) if im.height > im.width * 1.25 else [im]) if min(p.size) >= 280]
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(one, sources))
    return [p for g in got for p in g or []][:most], sum(g is None for g in got)


def cuts(folder, sources):
    from detail_top import draw_sheet
    pics = os.path.join(folder, "pics")
    shutil.rmtree(pics, ignore_errors=True)
    os.makedirs(pics)
    parts, lost = pieces(sources)
    tiles = []
    for n, part in enumerate(parts, 1):
        one = square(part)
        one.save(os.path.join(pics, "%d.jpg" % n), quality=92)
        tiles.append((n, one.resize((200, 200))))
    if not tiles:
        raise Stop("장면으로 쓸 그림이 없습니다 — 상세 그림을 확인하세요.")
    sheets = []
    for k in range(0, len(tiles), 30):
        sheets.append(os.path.join(folder, "pics%d.jpg" % (k // 30 + 1)))
        draw_sheet(tiles[k:k + 30], sheets[-1], 200, 6)
    return "장면감 %d개%s — 시트 %s 를 보고 %s 를 적은 뒤 make" % (len(tiles), " · 못 읽은 그림 %d장" % lost if lost else "", " · ".join(sheets), os.path.join(folder, "plan.json"))


# ---- 대본 검사 ----------------------------------------------------------------
def read(folder, name):
    try:
        with open(os.path.join(folder, name), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        raise Stop("%s 를 읽지 못했습니다(JSON)." % name) from None


def shots_of(row):
    """이 줄에서 넘길 컷들 — shots 가 없으면 줄에 바로 적은 컷 하나."""
    return row["shots"] if isinstance(row.get("shots"), list) else [row]


def checked(folder):
    plan = read(folder, "plan.json")
    bad = ["%s 가 없습니다" % k for k in ("title", "sub", "name") if not str(plan.get(k) or "").strip()]
    if len(str(plan.get("name") or "")) > 20:
        bad.append("name 은 20자까지")
    rows = plan.get("scenes") if isinstance(plan.get("scenes"), list) else []
    if len(rows) != SCENES:
        bad.append("scenes 는 %d개(지금 %d)" % (SCENES, len(rows)))
    for n, r in enumerate(rows, 1):
        r = r if isinstance(r, dict) else {}
        if not LINE[0] <= len(str(r.get("line") or "")) <= LINE[1]:
            bad.append("%d번 줄은 %d~%d자(지금 %d)" % (n, *LINE, len(str(r.get("line") or ""))))
        if not 1 <= len(shots_of(r)) <= 2:
            bad.append("%d번 shots 는 하나나 둘" % n)
        for s in shots_of(r):
            s = s if isinstance(s, dict) else {}
            if not re.fullmatch(r"\w+", str(s.get("pic"))) or not os.path.isfile(os.path.join(folder, "pics", "%s.jpg" % s.get("pic"))):
                bad.append("%d번 장면의 그림 %s 이 없습니다" % (n, s.get("pic")))
            c = s.get("crop")
            if c and not (isinstance(c, list) and len(c) == 3 and all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in c) and c[2] >= CROP_LEAST and max(c[0], c[1]) + c[2] <= 1.001):
                bad.append("%d번 crop 은 [왼쪽,위,크기] — 크기 %s 이상, 그림 안" % (n, CROP_LEAST))
            if s.get("move", "in") not in MOVES:
                bad.append("%d번 move 는 %s" % (n, "·".join(MOVES)))
    if not bad and sum(len(r["line"]) for r in rows) > TOTAL:
        bad.append("대본이 모두 %d자를 넘습니다" % TOTAL)
    if not bad:
        used = [s for r in rows for s in shots_of(r)]
        cuts_, pics = {(str(s["pic"]), str(s.get("crop"))) for s in used}, {str(s["pic"]) for s in used}
        have = sum(f.endswith(".jpg") for f in os.listdir(os.path.join(folder, "pics")))
        if len(cuts_) < SHOTS or len(pics) < min(PICS, have):
            bad.append("컷이 적습니다 — 서로 다른 컷 %d개(지금 %d), 그림 %d가지(지금 %d) 넘게. 줄마다 shots 를 둘까지 넣을 수 있습니다. 상품이 보이는 사진이 더 없으면(안내문·추가 상품은 세지 않는다) 다시 고치지 말고 쇼츠를 뺍니다: put --item-no 번호 --part shorts --failed \"사진이 적어 쇼츠를 만들지 않았어요\"" % (SHOTS, len(cuts_), min(PICS, have), len(pics)))
        if not str(shots_of(rows[0])[0]["pic"]).startswith("hook") and not str(plan.get("hook_missed") or "").strip():
            bad.append("1번 줄은 불편한 순간을 보여 주는 연출 컷(pics/hook1.jpg)으로 시작합니다 — 그릴 도구가 없으면 \"hook_missed\" 에 까닭")
    if bad:
        raise Stop("plan.json 을 고치세요: " + " · ".join(bad))
    return plan


# ---- 소리 ----------------------------------------------------------------------
def run(args, **more):
    got = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], capture_output=True, **more)
    if got.returncode:
        raise Stop("ffmpeg 실패: " + got.stderr.decode("utf-8", "replace")[-300:])


def length(path):
    got = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    try:
        return float(got.stdout.strip())
    except ValueError:
        raise Stop("소리 파일을 읽지 못했습니다: " + os.path.basename(path)) from None


def voice_of(folder):
    try:
        return read(folder, "look.json").get("voice") or VOICES[0]
    except Stop:
        return VOICES[0]


def voice_name(n, line, who=VOICES[0]):
    """n번 줄의 목소리 이름 — 읽는 글과 읽는 사람이 이름에 들어 있어, 바꾸면 옛 목소리를 쓰지 못한다."""
    return "%d-%s" % (n, hashlib.sha256((" ".join(line.split()) + ("" if who == VOICES[0] else "|" + who)).encode()).hexdigest()[:6])


def speak(folder, lines):
    """없는 목소리만 한꺼번에 만든다(피클의 speech 명령). 글과 사람이 파일 이름에 들어 있어 다른 줄이나 다른 상품의 목소리와 섞이지 않는다. → 못 만든 까닭 | ''"""
    who = voice_of(folder)
    lack = [(voice_name(n, line, who), line) for n, line in enumerate(lines, 1)]
    lack = [(name, line) for name, line in lack if not any(os.path.isfile(os.path.join(folder, "voice", "%s.%s" % (name, x))) for x in SOUNDS)]
    if not lack or not shutil.which("speech"):
        return ""
    os.makedirs(os.path.join(folder, "voice"), exist_ok=True)

    def one(job):
        out, said = os.path.join(folder, "voice", job[0] + ".mp3"), ""
        for _ in range(2):
            try:
                got = subprocess.run(["speech", " ".join(job[1].split()), "--voice", who, "--out", out], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
                said = (got.stdout + got.stderr).strip()
            except (OSError, subprocess.TimeoutExpired) as exc:
                said = type(exc).__name__
            if os.path.isfile(out) and os.path.getsize(out) > 1000:
                return ""
            if os.path.isfile(out):
                os.remove(out)
        return said[-200:] or "까닭 모름"
    with ThreadPoolExecutor(SCENES) as pool:
        return next(filter(None, pool.map(one, lack)), "")


def onset(path, start=0.0, length=0.0):
    """말이 들리기 시작하는 때(초) — 그 구간에서 가장 큰 소리의 6% 를 처음 넘는 곳. 소리가 없으면 None."""
    import array
    got = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    data = array.array("h", got.stdout[:len(got.stdout) // 2 * 2])
    data = data[round(start * 16000):round((start + length) * 16000) if length else len(data)]
    loud = [max(map(abs, data[i:i + 80])) for i in range(0, len(data) - 79, 80)]
    top = max(loud, default=0)
    return next(i * 0.005 for i, v in enumerate(loud) if v >= top * 0.06) if top > 300 else None


def voices(folder, lines, silent=False, why=""):
    """줄마다 빠르게 하고 긴 쉼을 줄인 소리 → [(파일, 초)]. 소리가 없으면 멈춘다(--silent 는 확인용)."""
    out, lack, who = [], [], voice_of(folder)
    os.makedirs(os.path.join(folder, "voice"), exist_ok=True)
    for n, line in enumerate(lines, 1):
        name = voice_name(n, line, who)
        src = next((p for p in (os.path.join(folder, "voice", "%s.%s" % (name, x)) for x in SOUNDS) if os.path.isfile(p)), "")
        if not src:
            lack.append(name + ".mp3")
            out.append(("", 0.0))
            continue
        to = os.path.join(folder, "voice", name + ".fast.flac")
        if not os.path.isfile(to) or os.path.getmtime(to) < os.path.getmtime(src):
            quiet = "silenceremove=start_periods=1:start_threshold=-45dB:stop_periods=-1:stop_duration=%s:stop_threshold=-45dB" % (PAUSE * SPEED)
            run(["-i", src, "-af", "%s,atempo=%s,aresample=48000" % (quiet, SPEED), "-ac", "1", to])
            late = onset(to) or 0
            if late > 0.03:                          # 숨소리처럼 작은 앞소리도 덜어 자막과 같이 시작하게
                run(["-ss", "%.3f" % (late - 0.02), "-i", to, to + ".cut.flac"])
                os.replace(to + ".cut.flac", to)
        out.append((to, length(to)))
    if lack and not silent:
        raise Stop("목소리가 없습니다: voice/%s%s — `lines` 가 찍는 글 그대로 읽혀 그 이름으로 둔 뒤 같은 명령을 다시. 글이 바뀐 줄은 새로 만듭니다(옛 목소리의 이름만 바꾸면 자막과 다른 말을 합니다)." % (" · ".join(lack), " (speech: %s)" % why if why else ""))
    return out


# ---- 장면 ----------------------------------------------------------------------
def frame(plan, look, n):
    """그림 자리를 비운 바탕 한 장 — 위·아래 배너와 글자."""
    from PIL import Image, ImageDraw, ImageFont
    back, ink, soft, mark = paint(look["hex"])
    im = Image.new("RGB", (W, H), back)
    d = ImageDraw.Draw(im)
    main, plain = font_file(look.get("font")), font_file("", False)

    def write(text, y, path, size, least, wide, fill):
        font, rows = fit(d, text, path, size, least, wide)
        step = font.size * 1.2
        for k, row in enumerate(rows):
            d.text((W / 2, y + (k - (len(rows) - 1) / 2) * step), row, font=font, fill=fill, anchor="mm")

    write(plan["title"], 120, main, 86, 56, 960, ink)
    write(plan["sub"], 228, plain, 46, 34, 960, soft)
    write(plan["scenes"][n]["line"], 1548, main, 72, 56, 960, ink)
    if n == SCENES - 1:
        d.text((W / 2 - 18, 1664), "지금 확인하기", font=ImageFont.truetype(plain, 42), fill=mark, anchor="mm")
        d.polygon([(W / 2 + 118, 1655), (W / 2 + 146, 1655), (W / 2 + 132, 1675)], fill=mark)      # 글꼴에 ▼ 가 없을 수 있다
    d.rectangle((0, TOP - 4, W, TOP - 1), fill=mark)
    d.rectangle((0, BOTTOM, W, BOTTOM + 3), fill=mark)
    rail = tuple(round(b + (i - b) * 0.25) for i, b in zip(ink, back))
    d.rounded_rectangle((90, 1710, 990, 1718), 4, fill=rail)
    return im, mark


def scene(folder, plan, look, n, frames):
    """장면 하나를 파일로 — 그림·글·길이가 그대로면 만들어 둔 것을 쓴다. 컷이 둘이면 가운데서 넘긴다."""
    from PIL import Image, ImageDraw
    row = plan["scenes"][n]
    shots, seen = shots_of(row), hashlib.sha256()
    for s in shots:
        with open(os.path.join(folder, "pics", "%s.jpg" % s["pic"]), "rb") as fh:
            seen.update(fh.read())
    seen.update(json.dumps([plan["title"], plan["sub"], row, look, frames, n, 3], sort_keys=True).encode())
    key = seen.hexdigest()[:16]
    out, note = os.path.join(folder, "scenes", "%d.mp4" % (n + 1)), os.path.join(folder, "scenes", "%d.key" % (n + 1))
    if os.path.isfile(out) and os.path.isfile(note) and open_text(note) == key:
        return False
    base, mark = frame(plan, look, n)
    size, plates = BOTTOM - TOP, []
    for s in shots:
        big = square(Image.open(os.path.join(folder, "pics", "%s.jpg" % s["pic"])).convert("RGB"))
        if s.get("crop"):
            big = big.crop(tuple(round(v * big.width) for v in (s["crop"][0], s["crop"][1], s["crop"][0] + s["crop"][2], s["crop"][1] + s["crop"][2])))
        big = trimmed(big)
        side = min(big.size)
        big = big.crop(((big.width - side) // 2, (big.height - side) // 2, (big.width + side) // 2, (big.height + side) // 2))
        plates.append((big.resize((2160, 2160), Image.LANCZOS), MOVES[s.get("move", "in")], [min(1.0, max(0.0, float(v))) for v in (s.get("at") or (0.5, 0.5))[:2]]))
    enc = subprocess.Popen(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-an",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-maxrate", "6M", "-bufsize", "9M", "-pix_fmt", "yuv420p", "-threads", "2", "-video_track_timescale", "15360", out + ".part.mp4"], stdin=subprocess.PIPE)
    for f in range(frames):
        t = f / max(1, frames - 1)
        big, (z0, z1, way), (ax, ay) = plates[min(len(plates) - 1, f * len(plates) // frames)]
        part = f * len(plates) / frames % 1 if len(plates) > 1 else t      # 컷마다 처음부터 움직인다
        side = 2160 / (z0 + (z1 - z0) * part)            # 보이는 만큼의 한 변
        x, y = (2160 - side) * (ax if not way else 0.5 + way * (part - 0.5) * 0.9), (2160 - side) * ay
        k = side / size
        base.paste(big.transform((size, size), Image.AFFINE, (k, 0, x, 0, k, y), Image.BICUBIC), (0, TOP))
        d = ImageDraw.Draw(base)
        to = 90 + 900 * (n + t) / SCENES                   # 장면 번호로만 차오른다 — 다른 장면의 길이가 바뀌어도 이 파일은 그대로
        d.rounded_rectangle((90, 1710, max(98, to), 1718), 4, fill=mark)
        shot = base.copy()
        ImageDraw.Draw(shot).ellipse((to - 7, 1707, to + 7, 1721), fill=mark)
        enc.stdin.write(shot.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise Stop("%d번 장면을 만들지 못했습니다." % (n + 1))
    os.replace(out + ".part.mp4", out)
    with open(note, "w", encoding="utf-8") as fh:
        fh.write(key)
    return True


def open_text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def make(folder, silent=False):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise Stop("ffmpeg 가 없어 영상을 만들 수 없습니다.")
    plan, look = checked(folder), read(folder, "look.json")
    look = {k: look.get(k) or v for k, v in (("color", "navy"), ("hex", "#14243C"), ("font", "Pretendard"))}
    os.makedirs(os.path.join(folder, "scenes"), exist_ok=True)
    lines = [r["line"] for r in plan["scenes"]]
    said = voices(folder, lines, silent, "" if silent else speak(folder, lines))
    secs = [min(LONGEST, max(SHORTEST, (s or len(r["line"]) / 9.5) + GAP)) for (_, s), r in zip(said, plan["scenes"])]
    slow = [str(n) for n, (_, s) in enumerate(said, 1) if s + GAP > LONGEST]
    if slow:
        raise Stop("너무 긴 줄: %s번 — 한 장면은 %.1f초까지입니다. 줄이거나 목소리를 다시 만드세요." % (",".join(slow), LONGEST))
    if secs[0] > FIRST:
        raise Stop("1번 줄이 %.1f초입니다 — %.1f초까지로 줄여 3초 안에 해결이 보이게 하세요." % (secs[0], FIRST))
    frames = [round(s * FPS) for s in secs]
    font = look.get("font")
    missed = font in FONTS and font_file(font) == font_file("")            # 나란히 만들기 전에 한 번만 받는다. 못 받았으면 기본체로 만들고 알린다
    with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
        fresh = list(pool.map(lambda n: scene(folder, plan, look, n, frames[n]), range(SCENES)))
    with open(os.path.join(folder, "scenes", "list.txt"), "w", encoding="utf-8") as fh:
        fh.write("".join("file '%d.mp4'\n" % (n + 1) for n in range(SCENES)))
    parts, chain = [], []
    for n, (path, _) in enumerate(said):
        parts += ["-i", path] if path else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono"]
        chain.append("[%d:a]apad,atrim=0:%.5f,asetpts=N/SR/TB[a%d]" % (n + 1, frames[n] / FPS, n))
    join = "".join("[a%d]" % n for n in range(SCENES)) + "concat=n=%d:v=0:a=1" % SCENES
    loud = "" if not any(p for p, _ in said) else ",loudnorm=I=%s:TP=-1.5:LRA=7,aresample=48000" % LOUD
    out = os.path.join(folder, "shorts.mp4")
    run(["-f", "concat", "-safe", "0", "-i", os.path.join(folder, "scenes", "list.txt"), *parts, "-filter_complex", ";".join(chain + [join + loud + "[a]"]),
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", "-t", "%.3f" % (sum(frames) / FPS), out])
    late, at = [], 0
    for n, (path, _) in enumerate(said):
        got = onset(out, at, frames[n] / FPS) if path else 0
        late.append(1.0 if got is None else got)
        at += frames[n] / FPS
    if max(late) > SYNC:
        raise Stop("자막과 목소리가 어긋납니다: " + " · ".join("%d번 %.2f초" % (n, v) for n, v in enumerate(late, 1) if v > SYNC) + " — 그 줄의 목소리를 다시 만드세요.")
    run(["-i", out, "-vf", "scale=480:854", "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", os.path.join(folder, "small.mp4")])
    run(["-ss", "0.7", "-i", out, "-frames:v", "1", "-vf", "scale=720:1280", "-q:v", "4", os.path.join(folder, "cover.jpg")])
    middle, start = [], 0
    for r, long in zip(plan["scenes"], frames):
        count = len(shots_of(r))
        middle += [start + long * (2 * k + 1) // (2 * count) for k in range(count)]
        start += long
    run(["-i", out, "-vf", "select='%s',scale=300:-2,tile=5x%d:padding=6:color=gray" % ("+".join("eq(n,%d)" % f for f in middle), -(-len(middle) // 5)), "-frames:v", "1", "-q:v", "3", os.path.join(folder, "shots.jpg")])
    if os.path.getsize(out) > FILE_MAX:
        raise Stop("영상이 너무 큽니다(%.1fMB)." % (os.path.getsize(out) / 1048576))
    with open(os.path.join(folder, "shorts.json"), "w", encoding="utf-8") as fh:
        json.dump({"title": plan["name"], "color": look["color"], **({"font_missed": font} if missed else {})}, fh, ensure_ascii=False)
    return "쇼츠를 만들었습니다 — %.1f초 · %.1fMB(앱에서 보는 것 %.1fMB) · 새로 만든 장면 %d개 · 자막과 말의 어긋남 가장 큰 곳 %.2f초%s%s" % (
        sum(frames) / FPS, os.path.getsize(out) / 1048576, os.path.getsize(os.path.join(folder, "small.mp4")) / 1048576, sum(fresh), max(late), " · 소리 없음(확인용)" if silent else "",
        "\n고른 글꼴 «%s»을 받지 못해 기본체로 만들었습니다 — 회원에게 그대로 알려 주세요." % font if missed else "")


def main(argv=None):
    p = argparse.ArgumentParser(description="쇼츠 만들기")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cuts")
    c.add_argument("--dir", required=True)
    c.add_argument("sources", nargs="+")
    sub.add_parser("lines").add_argument("--dir", required=True)
    m = sub.add_parser("make")
    m.add_argument("--dir", required=True)
    m.add_argument("--silent", action="store_true", help="목소리 없이 확인만 — 올리지 않는다")
    a = p.parse_args(argv)
    try:
        if a.cmd == "lines":
            who = voice_of(a.dir)
            print("목소리 %s — 이 영상은 이 한 사람으로" % who)
            print("\n".join("voice/%s.mp3 | %s" % (voice_name(n, r["line"], who), r["line"]) for n, r in enumerate(checked(a.dir)["scenes"], 1)))
        else:
            print(cuts(a.dir, a.sources) if a.cmd == "cuts" else make(a.dir, a.silent))
        return 0
    except Stop as exc:
        print(str(exc))
        return 2


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
