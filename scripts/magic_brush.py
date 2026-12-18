#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""매직브러시(텍스트·배지 지우기) — LaMa ONNX + onnxruntime, CPU 전용.

무엇을 하는가
- 상세페이지 이미지에서 글자·배지·치수선이 덮은 부분을 «마스크» 로 지정하면, 그 자리만 지우고
  주변 픽셀로 자연스럽게 메운다(오픈소스 인페인팅 모델 LaMa). 지운 결과를 상품 컷으로 잘라
  JPG 로 저장한다.
- 상품 규칙(태환님 지침): 대표이미지·상세 컷은 **1,000×1,000 JPG**, 상품에 인쇄된 것 말고
  «디자인된 로고·텍스트·오버레이» 는 넣지 않는다. 이 스크립트가 그 «지우는» 쪽을 맡는다.

구성 (설치·검증 상태)
- `onnxruntime` 1.31.1 + `opencv-python` 5.0 + `Pillow` 13 — 이미 환경에 있었고 추가 설치 없음.
- 모델: LaMa fp32 ONNX (`Carve/LaMa-ONNX` HuggingFace, 208MB) — `.cache/lama/lama_fp32.onnx`.
  입력은 **고정 512×512** (image 1×3×512×512 float32 [0,1], mask 1×1×512×512 float32 {0,1}, 1=지울 곳).
  그래서 큰 이미지는 «지울 곳 주변만 512 창으로 잘라» 여러 번 돌리고, 마스크 자리만 도로 붙인다
  (patch inpainting). 전체를 512로 줄였다 늘리면 상품 결이 뭉개지기 때문이다.
- torch 불필요, GPU 불필요. 이 환경은 CPU 4스레드로 창 1개당 대략 0.5~2초.

쓰는 법
    # 1) 마스크를 «박스» 로 주고, 그 자리만 지운다
    python3 scripts/magic_brush.py --input detail.jpg --out clean.jpg \\
        --box 380,440,510,520 --box 590,1010,690,1090

    # 2) 마스크 PNG(흰색=지울 곳) 사용
    python3 scripts/magic_brush.py --input detail.jpg --mask mask.png --out clean.jpg

    # 3) 지운 결과에서 상품 컷만 잘라 1,000×1,000 JPG 로 (정사각 중앙 크롭)
    python3 scripts/magic_brush.py --input detail.jpg --mask mask.png \\
        --crop 75,445,785,1155 --size 1000 --out cut_1000.jpg

    # 4) 마스크 상자를 눈으로 확인만 (이미지에 빨간 박스 그려 저장)
    python3 scripts/magic_brush.py --input detail.jpg --box 380,440,510,520 --preview mask_preview.png

지키는 선
- 원본 파일은 절대 덮어쓰지 않는다(같은 경로면 거부). 결과는 새 파일로만 쓴다.
- 마스크가 비어 있으면 아무것도 하지 않고 종료코드 2.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Sequence

import cv2
import numpy as np
from PIL import Image

from nyangamo_set import synced

DEFAULT_MODEL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             ".cache", "lama", "lama_fp32.onnx")
MODEL_SIDE = 512
EXIT_OK, EXIT_USAGE, EXIT_MODEL = 0, 2, 3


class BrushError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---- 마스크 ----------------------------------------------------------------
def mask_from_boxes(shape: tuple[int, int], boxes: Sequence[str], pad: int = 0) -> np.ndarray:
    h, w = shape
    m = np.zeros((h, w), np.uint8)
    for spec in boxes:
        try:
            x0, y0, x1, y1 = (int(float(v)) for v in spec.replace(":", ",").split(","))
        except ValueError as exc:
            raise BrushError(EXIT_USAGE, f"--box 형식은 x0,y0,x1,y1 입니다: {spec}") from exc
        x0, x1 = sorted((max(0, x0 - pad), min(w, x1 + pad)))
        y0, y1 = sorted((max(0, y0 - pad), min(h, y1 + pad)))
        if x1 <= x0 or y1 <= y0:
            raise BrushError(EXIT_USAGE, f"빈 박스입니다: {spec}")
        m[y0:y1, x0:x1] = 255
    return m


def mask_from_file(path: str, shape: tuple[int, int]) -> np.ndarray:
    if not os.path.isfile(path):
        raise BrushError(EXIT_USAGE, f"마스크 파일이 없습니다: {path}")
    mk = Image.open(path).convert("L")
    if mk.size != (shape[1], shape[0]):
        raise BrushError(EXIT_USAGE,
                         f"마스크 크기 {mk.size} 가 이미지 크기 {(shape[1], shape[0])} 와 다릅니다.")
    arr = np.array(mk)
    return ((arr > 32) * 255).astype(np.uint8)


def mask_add_lines(mask: np.ndarray, lines: Sequence[str]) -> np.ndarray:
    """가는 선(치수선·화살표)용 마스크. `x0,y0,x1,y1[,두께]` — 브러시처럼 선을 긋는다."""
    h, w = mask.shape
    for spec in lines:
        parts = [v for v in spec.replace(":", ",").split(",") if v.strip()]
        if len(parts) < 4:
            raise BrushError(EXIT_USAGE, f"--line 형식은 x0,y0,x1,y1[,두께] 입니다: {spec}")
        try:
            x0, y0, x1, y1 = (int(float(v)) for v in parts[:4])
            thick = int(float(parts[4])) if len(parts) > 4 else 10
        except ValueError as exc:
            raise BrushError(EXIT_USAGE, f"--line 값이 숫자가 아닙니다: {spec}") from exc
        cv2.line(mask, (x0, y0), (x1, y1), 255, max(1, thick))
    return mask


def preview(image: np.ndarray, mask: np.ndarray, path: str) -> None:
    vis = image.copy()
    vis[mask > 0] = (vis[mask > 0] * 0.35 + np.array([0, 0, 255]) * 0.65).astype(np.uint8)
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(vis, cnts, -1, (0, 0, 255), 2)
    cv2.imwrite(path, cv2.cvtColor(vis, cv2.COLOR_RGB2BGR))
    print(f"마스크 미리보기 저장: {path} (영역 {len(cnts)}개, 픽셀 {int((mask > 0).sum()):,})")


# ---- LaMa ----------------------------------------------------------------
class Lama:
    def __init__(self, model_path: str = DEFAULT_MODEL, threads: int = 1):
        if not os.path.isfile(model_path):
            raise BrushError(EXIT_MODEL, f"모델 파일이 없습니다: {model_path}")
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        so.inter_op_num_threads = 1
        # 이 환경은 프로세스 data 세그먼트가 2GB 로 제한돼 있다(ulimit -d). 기본 설정(arena·mem pattern)으로는
        # 512 추론 중 ConvTranspose 에서 std::bad_alloc 이 났다. 둘 다 끄면 피크 0.8GB 로 통과한다(실측).
        so.enable_cpu_mem_arena = False
        so.enable_mem_pattern = False
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.sess = ort.InferenceSession(model_path, so, providers=["CPUExecutionProvider"])
        self.image_name = self.sess.get_inputs()[0].name
        self.mask_name = self.sess.get_inputs()[1].name

    def run(self, image: np.ndarray, mask: np.ndarray) -> np.ndarray:
        """image: RGB uint8 (H,W,3), mask: uint8 0/255. 512×512 로 맞춰 한 번 추론."""
        h, w = image.shape[:2]
        img = cv2.resize(image, (MODEL_SIDE, MODEL_SIDE), interpolation=cv2.INTER_AREA)
        mk = cv2.resize(mask, (MODEL_SIDE, MODEL_SIDE), interpolation=cv2.INTER_NEAREST)
        x = img.astype(np.float32).transpose(2, 0, 1)[None] / 255.0
        m = (mk > 0).astype(np.float32)[None, None]
        out = self.sess.run(None, {self.image_name: x, self.mask_name: m})[0][0]
        # 이 모델은 입력을 [0,1] 로 받고 «출력은 0~255 스케일» 로 준다(실측: min 0, max 255).
        # 처음에 출력도 [0,1] 로 보고 *255 를 했더니 지운 자리가 전부 흰색이 됐다.
        out = np.clip(out.transpose(1, 2, 0), 0, 255)
        return cv2.resize(out.astype(np.uint8), (w, h), interpolation=cv2.INTER_LANCZOS4)


def inpaint(image: np.ndarray, mask: np.ndarray, lama: Lama, *, blur: int = 7,
            dilate: int = 6, margin: float = 1.7, verbose: bool = True) -> np.ndarray:
    """마스크 덩어리마다 «주변만» 512 창으로 잘라 지우고, 마스크 자리만 되붙인다.

    - dilate: 지운 자리 경계의 원본 글자 잔상을 남기지 않도록 마스크를 조금 부풀린다.
    - margin: 창의 크기 = 덩어리 크기 × margin (512로 스케일). 크면 문맥이 넓고 해상도가 낮다.
    """
    h, w = image.shape[:2]
    work_mask = cv2.dilate(mask, np.ones((dilate, dilate), np.uint8)) if dilate > 0 else mask
    n, labels, stats, _ = cv2.connectedComponentsWithStats(work_mask, connectivity=8)
    out = image.copy()
    if n <= 1:
        return out
    t0 = time.time()
    for i in range(1, n):
        x, y, bw, bh, area = stats[i]
        if area <= 0:
            continue
        side = int(max(bw, bh) * margin)
        side = max(MODEL_SIDE, min(side, 1536))
        cx, cy = x + bw // 2, y + bh // 2
        x0 = max(0, min(w - side, cx - side // 2)) if side < w else 0
        y0 = max(0, min(h - side, cy - side // 2)) if side < h else 0
        x1, y1 = min(w, x0 + side), min(h, y0 + side)
        patch = image[y0:y1, x0:x1]
        pmask = work_mask[y0:y1, x0:x1]
        filled = lama.run(patch, pmask)
        # 마스크 자리만 부드럽게 합성(경계 이음새 방지)
        sel = (pmask > 0).astype(np.float32)
        alpha = cv2.GaussianBlur(sel, (blur * 2 + 1, blur * 2 + 1), 0)[..., None]
        alpha = np.clip(alpha * 1.4, 0, 1)
        region = patch.astype(np.float32) * (1 - alpha) + filled.astype(np.float32) * alpha
        out[y0:y1, x0:x1] = np.clip(region, 0, 255).astype(np.uint8)
        if verbose:
            print(f"  · 영역 {i}/{n - 1}: ({x},{y}) {bw}×{bh} → 창 {x1 - x0}×{y1 - y0}", file=sys.stderr)
    if verbose:
        print(f"  · 인페인팅 {n - 1}개 영역, {time.time() - t0:.1f}초", file=sys.stderr)
    return out


# ---- 저장 ----------------------------------------------------------------
def export_cut(image: np.ndarray, crop: Sequence[str] | None, size: int, out_path: str,
               quality: int = 92) -> tuple[int, int]:
    """지운 이미지에서 상품 컷을 잘라 size×size JPG 로 저장한다."""
    if crop:
        try:
            x0, y0, x1, y1 = (int(float(v)) for v in crop.replace(":", ",").split(","))
        except ValueError as exc:
            raise BrushError(EXIT_USAGE, f"--crop 형식은 x0,y0,x1,y1 입니다: {','.join(crop) if isinstance(crop, list) else crop}") from exc
        h, w = image.shape[:2]
        x0, x1 = max(0, x0), min(w, x1)
        y0, y1 = max(0, y0), min(h, y1)
        if x1 <= x0 or y1 <= y0:
            raise BrushError(EXIT_USAGE, "빈 --crop 입니다.")
        part = image[y0:y1, x0:x1]
    else:
        part = image
    ph, pw = part.shape[:2]
    side = min(ph, pw)                       # 정사각 중앙 크롭
    cx, cy = pw // 2, ph // 2
    part = part[max(0, cy - side // 2):cy - side // 2 + side,
                max(0, cx - side // 2):cx - side // 2 + side]
    pil = Image.fromarray(part).resize((size, size), Image.LANCZOS)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    pil.save(out_path, "JPEG", quality=quality, subsampling=1)
    return part.shape[1], part.shape[0]


def load_rgb(path: str) -> np.ndarray:
    if not os.path.isfile(path):
        raise BrushError(EXIT_USAGE, f"이미지가 없습니다: {path}")
    return np.array(Image.open(path).convert("RGB"))


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="LaMa 매직브러시 — 텍스트·배지 지우고 상품 컷 저장",
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--input", required=True, help="원본 이미지")
    p.add_argument("--out", help="결과 JPG 경로(원본과 같은 경로는 거부)")
    p.add_argument("--mask", help="마스크 PNG(흰색=지울 곳)")
    p.add_argument("--box", action="append", default=[], metavar="x0,y0,x1,y1",
                   help="지울 사각형(반복 가능)")
    p.add_argument("--line", action="append", default=[], metavar="x0,y0,x1,y1[,두께]",
                   help="지울 선(치수선·화살표). 반복 가능")
    p.add_argument("--pad", type=int, default=0, help="박스를 위아래좌우로 늘릴 픽셀")
    p.add_argument("--crop", help="결과에서 잘라낼 상품 컷 x0,y0,x1,y1 (정사각 중앙 크롭)")
    p.add_argument("--size", type=int, default=1000, help="출력 정사각 크기(기본 1000)")
    p.add_argument("--quality", type=int, default=92, help="JPG 품질(기본 92)")
    p.add_argument("--preview", help="마스크 미리보기 PNG 경로(이미지만 저장하고 끝)")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--no-inpaint", action="store_true", help="지우지 않고 크롭만")
    args = p.parse_args(argv)

    try:
        image = load_rgb(args.input)
        h, w = image.shape[:2]
        if args.mask:
            mask = mask_from_file(args.mask, (h, w))
        elif args.box or args.line:
            mask = mask_from_boxes((h, w), args.box, args.pad)
            mask = mask_add_lines(mask, args.line)
        else:
            mask = np.zeros((h, w), np.uint8)
        if args.preview:
            preview(image, mask, args.preview)
            return EXIT_OK
        if not args.out:
            raise BrushError(EXIT_USAGE, "--out 을 지정해 주세요.")
        if os.path.abspath(args.out) == os.path.abspath(args.input):
            raise BrushError(EXIT_USAGE, "원본과 같은 경로에는 쓰지 않습니다.")

        cleaned = image
        if not args.no_inpaint:
            if not (mask > 0).any():
                raise BrushError(EXIT_USAGE, "지울 곳이 없습니다(--box 또는 --mask).")
            print(f"· {args.input} {w}×{h} — 지울 픽셀 {int((mask > 0).sum()):,}", file=sys.stderr)
            cleaned = inpaint(image, mask, Lama(args.model, args.threads))

        used = export_cut(cleaned, args.crop, args.size, args.out, args.quality)
        print(f"저장: {args.out} ({args.size}×{args.size}, 원본 컷 {used[0]}×{used[1]} → 확대/축소)")
        return EXIT_OK
    except BrushError as exc:
        print(exc.message, file=sys.stderr)
        return exc.code


if __name__ == "__main__":
    sys.exit(synced(main))
