#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""네이버 쇼핑 검색 결과 파싱(태그 풀·카테고리 집계)·태그 검사. 판정 기준은 guides/script-rules.md.

네트워크는 쓰지 않는다. 검색 화면을 저장한 파일(HTML 이면 `__NEXT_DATA__` 를 꺼내 쓰고, JSON 이면 그대로)을 `--input` 으로 받는다.

쓰는 법
    python scripts/naver_shop_parse.py parse --input saved.html [--keyword 검색어] [--merge broad.json] > pool.json
    python scripts/naver_shop_parse.py check-tags --pool pool.json --tags '["태그1","태그2"]'
    (--input - · --tags - 는 stdin, --tags @file 은 파일)

parse 출력: {keyword, count, categories:[{path, ids, n, ratio}], top_category, needs_ai, needs_ai_reason,
             tags:[{tag,n,src}], pool_short, merged, products:[{rank,title,category_path,manuTag[]}]}

종료코드
  parse:      0 확정 · 2 사용법/입력 오류 · 3 needs_ai(출력은 그대로 나온다)
  check-tags: 0 전부 허용·중복 없음 · 1 거절 또는 중복 있음 · 2 사용법/입력 오류
"""
from __future__ import annotations

import argparse
import json
import re
import sys

from live_signal import Live, add_args as add_live_args
from nyangamo_set import synced  # noqa: E402

EXIT_OK, EXIT_REJECT, EXIT_USAGE, EXIT_NEEDS_AI = 0, 1, 2, 3
TOP_N = 40
MIN_PRODUCTS = 10
MIN_TOP_RATIO = 0.4
MAX_TAGS = 300
MIN_POOL = 10
MAX_OUTPUT_BYTES = 140_000      # 피클 프록시 192KB 상한의 안전선

TAG_MIN_LEN, TAG_MAX_LEN = 2, 12
TAG_NOISE = {"오늘출발", "오늘발송", "당일발송", "당일출발", "무료배송", "빠른배송",
             "무료교환", "무료반품", "무료교환반품", "무료반품교환",
             "당일배송", "익일배송", "로켓배송", "무료반품가능", "교환반품무료"}
_JS_SPACE = "\t\n\x0b\x0c\r                  　﻿"
_NEXT_DATA_RE = re.compile(r'<script[^>]*id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', re.S | re.I)


class UsageError(Exception):
    pass


def load_payload(text: str):
    """HTML 이면 __NEXT_DATA__ JSON, 아니면 JSON 그대로."""
    stripped = text.lstrip("﻿ \t\r\n")
    if stripped.startswith("<"):
        m = _NEXT_DATA_RE.search(stripped)
        if not m:
            raise UsageError("HTML 안에 __NEXT_DATA__ 가 없습니다 — 검색 응답 JSON 을 저장해 주세요")
        stripped = m.group(1)
    try:
        return json.loads(stripped)
    except ValueError as e:
        raise UsageError(f"JSON 이 아닙니다: {e}") from None


def _is_ad(p: dict) -> bool:
    return bool(p.get("adId") or p.get("adcrUrl"))


def _rank(p: dict) -> float:
    try:
        return float(p.get("rank"))
    except (TypeError, ValueError):
        return 0.0


def products_of(data) -> list[dict]:
    """응답 속 상품 → 집계 표본(비광고, rank 순 상위 TOP_N)."""
    found, seen = [], set()

    def walk(obj):
        if isinstance(obj, dict):
            if obj.get("category1Name"):
                ident = obj.get("nvMid") or obj.get("productId") or obj.get("id") or obj.get("mallProductId")
                key = (str(ident), str(obj.get("adId") or "")) if ident else None
                if key is None or key not in seen:
                    if key is not None:
                        seen.add(key)
                    found.append(obj)
            for value in obj.values():
                walk(value)
        elif isinstance(obj, list):
            for value in obj:
                walk(value)

    walk(data)
    non_ad = [p for p in found if not _is_ad(p)]
    listed = [p for p in non_ad if 0 < _rank(p) <= 80]
    sample = listed or non_ad or found
    if listed:
        sample = sorted(listed, key=_rank)   # 안정 정렬 — 동순위는 응답 순서
    return sample[:TOP_N]


def split_tags(raw) -> list[str]:
    out = []
    for piece in re.split(r"[,\n]", str(raw or "")):
        tag = piece.strip(_JS_SPACE)
        if tag and tag not in out:
            out.append(tag)
    return out


def _js_len(s: str) -> int:
    return len(s.encode("utf-16-le")) // 2


def _find_str(obj, name: str, depth: int):
    if not isinstance(obj, dict) or depth < 0:
        return None
    if isinstance(obj.get(name), str) and obj[name].strip():
        return obj[name].strip()
    for value in obj.values():
        found = _find_str(value, name, depth - 1)
        if found:
            return found
    return None


def _tag_counts(sample: list[dict]) -> dict[str, int]:
    """상품당 1번씩 센 manuTag 빈도(배송 문구·길이 밖 제외)."""
    tag_n: dict[str, int] = {}
    for p in sample:
        for t in split_tags(p.get("manuTag")):
            if t not in TAG_NOISE and TAG_MIN_LEN <= _js_len(t) <= TAG_MAX_LEN:
                tag_n[t] = tag_n.get(t, 0) + 1
    return tag_n


def parse(data, keyword: str | None = None, merge=None) -> dict:
    """merge = 두 번째(anchor_broad) 검색 응답. 첫 입력의 태그 풀이 MIN_POOL 미만일 때만 합친다(카테고리는 첫 입력 기준)."""
    sample = products_of(data)
    cats: dict[str, dict] = {}
    products = []
    for i, p in enumerate(sample, 1):
        names = [str(p.get(f"category{k}Name")) for k in range(1, 5) if p.get(f"category{k}Name")]
        path = ">".join(names)
        ids = [str(p.get(f"category{k}Id")) for k in range(1, 5) if p.get(f"category{k}Id")]
        if path:
            entry = cats.setdefault(path, {"path": path, "ids": ids or None, "n": 0})
            entry["n"] += 1
            if not entry["ids"] and ids:
                entry["ids"] = ids
        tags = split_tags(p.get("manuTag"))
        title = re.sub(r"<[^>]*>", "", str(p.get("productName") or p.get("productTitle") or "")).strip()
        products.append({"rank": int(_rank(p)) or i, "title": title[:100], "category_path": path, "manuTag": tags})

    counted = sum(c["n"] for c in cats.values())
    categories = sorted(cats.values(), key=lambda c: -c["n"])   # 동률은 먼저 나온 순
    for c in categories:
        c["ratio"] = round(c["n"] / counted, 4)
    top = categories[0] if categories else None

    reason = ""
    if counted < MIN_PRODUCTS:
        reason = f"카테고리가 있는 상품이 {counted}개(<{MIN_PRODUCTS})"
    elif top["ratio"] < MIN_TOP_RATIO:
        reason = f"최다 카테고리 비율 {top['ratio']}(<{MIN_TOP_RATIO})"
    elif len(categories) > 1 and categories[1]["n"] == top["n"]:
        reason = "1·2위 카테고리 빈도 동률"

    tag_src = {t: ("narrow", n) for t, n in _tag_counts(sample).items()}
    merged = merge is not None and len(tag_src) < MIN_POOL
    if merged:
        for t, n in _tag_counts(products_of(merge)).items():
            src, had = tag_src.get(t, ("broad", 0))
            tag_src[t] = (src, had + n)      # 빈도는 합산, 출처는 처음 나온 쪽
    ranked = sorted(tag_src.items(), key=lambda kv: -kv[1][1])[:MAX_TAGS]
    tags = [{"tag": t, "n": n, "src": src} for t, (src, n) in ranked]

    out = {"keyword": keyword or _find_str(data, "query", 6) or "", "count": len(sample),
           "categories": categories, "top_category": top,
           "needs_ai": bool(reason), "needs_ai_reason": reason,
           "tags": tags, "pool_short": len(tags) < MIN_POOL, "merged": merged, "products": products}
    # 192KB 상한 — 상품 목록부터 줄인다(집계 결과는 지키고)
    while len(json.dumps(out, ensure_ascii=False).encode("utf-8")) > MAX_OUTPUT_BYTES and out["products"]:
        out["products"] = out["products"][: len(out["products"]) // 2]
    return out


def _norm(tag: str) -> str:
    return tag.strip(_JS_SPACE).casefold()


def check_tags(pool: dict, tags: list) -> dict:
    allowed_set = {_norm(t["tag"]): t["tag"] for t in pool.get("tags") or [] if isinstance(t, dict) and t.get("tag")}
    allowed, rejected, duplicates, seen = [], [], [], set()
    for raw in tags:
        tag = str(raw).strip(_JS_SPACE)
        key = _norm(tag)
        if key in seen:
            duplicates.append(tag)
            continue
        seen.add(key)
        (allowed if key in allowed_set else rejected).append(allowed_set.get(key, tag))
    return {"allowed": allowed, "rejected": rejected, "duplicates": duplicates,
            "count": len(allowed), "ok": not rejected and not duplicates}


def _read(src: str) -> str:
    if src == "-":
        return sys.stdin.read()
    try:
        with open(src, encoding="utf-8-sig") as f:
            return f.read()
    except OSError as e:
        raise UsageError(f"파일을 못 읽었습니다: {src} ({e.strerror})") from None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="네이버 쇼핑 검색 결과 파싱(태그 풀·최다 카테고리)·태그 검사")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="저장한 검색 결과 → 태그 풀·카테고리 집계 JSON")
    p.add_argument("--input", required=True, help="HTML(__NEXT_DATA__) 또는 JSON 파일, - 는 stdin")
    p.add_argument("--keyword", help="검색어(없으면 응답의 query)")
    p.add_argument("--merge", help="두 번째(anchor_broad) 검색 결과 — 첫 입력의 태그 풀이 10개 미만일 때만 합친다")
    add_live_args(p)
    c = sub.add_parser("check-tags", help="AI 가 고른 태그가 허용 풀 안에 있는지")
    c.add_argument("--pool", required=True, help="parse 출력 JSON 파일")
    c.add_argument("--tags", required=True, help='JSON 배열 문자열, @파일, - 는 stdin')
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return EXIT_USAGE if e.code else EXIT_OK
    try:
        if args.cmd == "parse":
            out = parse(load_payload(_read(args.input)), args.keyword,
                        load_payload(_read(args.merge)) if args.merge else None)
            print(json.dumps(out, ensure_ascii=False))
            if args.live_total:            # 몇 번째인지 받았을 때만 — 작업 화면 «네이버 태그 파싱 3/20»
                Live().detail("네이버 태그 파싱", args.live_n, args.live_total, stage="name")
            if out["needs_ai"]:
                print(f"needs_ai: {out['needs_ai_reason']}", file=sys.stderr)
                return EXIT_NEEDS_AI
            return EXIT_OK
        pool = load_payload(_read(args.pool))
        raw = args.tags
        raw = _read(raw[1:]) if raw.startswith("@") else _read("-") if raw == "-" else raw
        try:
            tags = json.loads(raw)
        except ValueError:
            raise UsageError("--tags 는 JSON 배열이어야 합니다") from None
        if not isinstance(pool, dict) or not isinstance(tags, list):
            raise UsageError("--pool 은 parse 출력, --tags 는 JSON 배열이어야 합니다")
        out = check_tags(pool, tags)
        print(json.dumps(out, ensure_ascii=False))
        return EXIT_OK if out["ok"] else EXIT_REJECT
    except UsageError as e:
        print(str(e), file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(synced(main))
