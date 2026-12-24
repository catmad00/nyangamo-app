#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""«확실한 짝» 사진 확인 — AI 가 제목으로 «확실한 짝»이라 한 것만 본품·사은품 사진을 나란히 보고 한 번 거른다(`nyangamo_set.py gift-check`).

content.json 의 gift_why 가 «확실한 짝|이름» 인 상품이 대상이다. 맞으면 그대로, 틀리면 같은 상품의 gift_alt 로 바꾼다.
애매하거나 사진을 못 보면 사은품은 두고 «확실한 짝»에서 내린다(gift_why 가 «사진 애매|이름» → 앱이 «사은품 확인»으로 사용자에게 묻는다).
"""
from __future__ import annotations

import io

import nyangamo_set as ns

COLS, PER_SHEET, TILE = 3, 9, 240          # 한 칸 = 본품 | 사은품(480×240)
HOW = ('칸마다 왼쪽 본품 · 오른쪽 사은품. 두 물건을 정말 같이 쓰고, 사진 속 물건이 상품명과 같은 물건일 때만 "ok". 종류·용도가 다르거나 본품에 이미 들어 있으면 '
       '"no"(gift_alt 로 바뀐다). 쓰임은 맞는데 치수·규격을 모르거나 헷갈리면 "?"(사은품은 두고 사용자가 확인한다).')


def photo(src):
    """그림 파일 경로나 도매매 주소 → 흰 바탕 정사각. 못 열면 None."""
    from detail_top import fetch
    from PIL import Image, ImageOps
    try:
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(fetch(src)) if "://" in src else src)).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    im.thumbnail((TILE, TILE), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (TILE, TILE), "white")
    out.alpha_composite(im, ((TILE - im.width) // 2, (TILE - im.height) // 2))
    return out.convert("RGB")


def main_photo(work, no: str, entry: dict):
    """본품 사진 — 그리기에 넣은 사본 › 받아 둔 그림 › 원본 주소."""
    for src in (*ns.photos_of(work, no), work.path("image", no), entry.get("before_image")):
        im = photo(src) if src and ("://" in src or ns.whole_image(src)) else None
        if im:
            return im
    return None


def pending(work) -> dict:
    """아직 사진을 안 본 확실한 짝 → {본품: (사은품 번호, 기록, 사은품 사진 주소)}."""
    state, entries, out = work.load(), ns.entries_of(ns.read_json(work.path("content"))), {}
    for no in state.get("nos") or []:
        gift, picked = ns.picked_gift(work, no)
        if gift and ns.unseen_pair(state, no, gift, picked):
            out[no] = (gift, entries.get(no) if isinstance(entries.get(no), dict) else {}, picked["thumb"])
    return out


def sheets(work) -> str:
    from PIL import Image
    from detail_top import draw_sheet
    tiles, shown, blind = [], {}, []
    for no, (gift, entry, thumb) in pending(work).items():
        left = main_photo(work, no, entry)
        right = photo(thumb) if left and thumb else None
        if not right:
            blind.append(no)
            continue
        im = Image.new("RGB", (TILE * 2, TILE), "white")
        im.paste(left, (0, 0))
        im.paste(right, (TILE, 0))
        tiles.append((len(tiles) + 1, im))
        shown[str(len(tiles))] = [no, gift]
    said = settle(work, {}, [], blind) if blind else []
    if not tiles:
        return "\n".join(said + ["사진으로 볼 확실한 짝이 없습니다 — 끝."])
    files = []
    for k in range(0, len(tiles), PER_SHEET):
        files.append(work.path("pair_sheet", str(k // PER_SHEET + 1)))
        draw_sheet(tiles[k:k + PER_SHEET], files[-1], TILE * 2, COLS)
    work.update(pairs_shown=shown)
    return "\n".join(said + ["확실한 짝 시트 " + " · ".join(files), HOW, f'판정 파일 {{"1":"ok","2":"no","3":"?", …}} → `{ns.ME} gift-check --file <판정.json>` 한 번이면 끝.'])


def save(work, reply: dict) -> str:
    shown, wait = work.load().get("pairs_shown") or {}, pending(work)
    now = {no: gift for no, gift in shown.values() if no in wait and wait[no][0] == gift}       # 시트를 본 뒤 바꾼 것은 다시 본다
    says = {no: str(reply.get(key)).strip().lower() for key, (no, _gift) in shown.items() if no in now}
    good, bad = {no: now[no] for no in now if says[no] == "ok"}, [no for no in now if says[no].startswith("no") and says[no] != "none"]
    said = settle(work, good, bad, [no for no in now if no not in good and no not in bad])
    return "\n".join([f"확실한 짝 {len(good)}개 확인 — 끝."] + said)


def settle(work, good: dict, bad: list[str], unsure: list[str]) -> list[str]:
    """맞은 짝은 기록, 틀린 짝은 gift_alt 로(없으면 사은품 없이), 애매한 짝은 그대로 두고 확실한 짝에서 내린다 → 알릴 줄."""
    cands, said = {str(g.get("item_no")): g for g in (ns.read_json(work.path("gifts")) or {}).get("items") or []}, []
    if good:
        work.update(lambda state: state.setdefault("pairs", {}).update(good))
    if bad or unsure:
        with work.locked():
            whole = ns.read_json(work.path("content"))
            entries = ns.entries_of(whole)
            for no in bad:
                entry = entries.get(no)
                if not isinstance(entry, dict):
                    continue
                parts = [p.strip() for p in str(entry.get("gift_alt") or "").replace("gift:", "").split("|")]
                # 떨어진 그 사은품을 다시 적었거나 또 «확실한 짝»이면 쓰지 않는다 — 사진에서 걸린 것이 되살아난다
                cand = cands.get(parts[0]) if parts[0] != ns._gift_pick(entry) and not any(p.startswith("확실한 짝") for p in parts) else None
                for key in [k for k in entry if k == "gift" or k.startswith("gift_")]:
                    del entry[key]
                entry["gift_item_no"], entry["gift_why"] = (parts[0], "|".join(parts[1:])) if cand else ("", "맞는 것 없음")
                if cand:
                    entry.update({"gift_" + k: cand[k] for k in ("title", "price", "thumb", "opt_code", "opt_name", "opt_count") if cand.get(k) is not None})
                said.append(f"{no} → " + (f"지금 방식 {parts[0]}({entry['gift_why']})" if cand else "사은품 없음"))
            for no in (n for n in unsure if isinstance(entries.get(n), dict)):
                why = str(entries[no].get("gift_why") or entries[no].get("gift") or "")
                entries[no]["gift_why"] = "사진 애매|" + why.split("|")[-1].strip()
                said.append(f"{no} → 사은품은 두고 사용자 확인으로")
            ns.write_json(work.path("content"), whole)
    return said
