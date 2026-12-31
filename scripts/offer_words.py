#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""파는 글에 실제로 보내는 것과 다른 수량·행사 약속이 있나 — 전송 템플릿의 글 칸과 우리가 지은 상품명을 볼 때 함께 쓴다(글만 보고 아무것도 바꾸지 않는다)."""
from __future__ import annotations

import re
import unicodedata

PLUS = re.compile(r"(?<![\d.])[1-9]\s*\+\s*[1-9](?![\d.]|\s*(?:cm|mm|kg|g|ml|l|m)\b|(?:단|칸|구|인용?|층|도어|호)(?![가-힣]))", re.I)
MORE = re.compile(r"(?:(?<![\d.])(?:[2-9]|[1-9]\d+)|두|세|네)\s*(?:개|장|벌|켤레|세트)(?:가|를|씩|이)?\s*(?:더\s*)?(?:(?:출고|발송)(?!\s*시(?!작))|배송(?!\s*(?:비|시|료|지|은|는|불))|증정|(?:보내\s*)?드(?:려|릴(?=게|\s*예정)|림|립니|리(?=[겠고며는])))|(?:한|1)\s*(?:개|장|벌|켤레|세트)\s*더\s*(?:출고|발송|배송|증정|(?:보내\s*)?드(?:려|릴(?=게|\s*예정)|림|립니|리(?=[겠고며는])))")
EVENT = re.compile(r"(?:사은품|쿠폰)(?:을|도|으로)?\s*(?:증정|드려|드립|제공|발급)|증정|덤으로|특가|선착순|한정\s*수량|타임\s*세일|이벤트(?!용)|(?<![가-힣])행사(?!용)")
SPOKEN = {"원": "1", "투": "2", "쓰리": "3"}


def _flat(text) -> str:
    """전각 글자와 «원플러스원»을 «1+1»로 — 적는 법만 다른 것을 다른 약속으로 보지 않게."""
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"(원|투|쓰리)\s*(?:플러스|쁠)\s*원", lambda m: SPOKEN[m[1]] + "+1", text)


def promises(text, source="") -> list:
    """수량 약속(1+1 · 2개 출고). source(공급사 원본 글)에 있는 것은 실제 구성이다."""
    have, text = re.sub(r"\s+", "", _flat(source)), _flat(text)
    return list(dict.fromkeys(" ".join(m[0].split()) for r in (PLUS, MORE) for m in r.finditer(text) if re.sub(r"\s+", "", m[0]) not in have))


def offers(text) -> list:
    """상품을 가리지 않고 붙는 글(템플릿)에 있으면 안 되는 말 — 수량 약속과 행사."""
    return promises(text) + list(dict.fromkeys(m[0] for m in EVENT.finditer(_flat(text))))
