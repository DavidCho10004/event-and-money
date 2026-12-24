"""
사건별 OG 이미지(1200x630 PNG) 동적 생성

용도: 카카오톡·트위터·페이스북 공유 시 미리보기 카드.
디자인: 카테고리 색 그라데이션 배경 + 사건 이름/날짜 + 숫자 타일 3개(첫날·30일 최저·1년 뒤).
        마이크로 사건은 저자 정성 판단 가중치 바를 덧붙인다. 이모지는 폰트에 없어 쓰지 않는다.

폰트: Pretendard (backend/static/fonts/) — 한글·영문 동시 지원, 1.6MB × 2.
시스템 폰트 미보장이므로 임베드 폰트만 사용.
"""
from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from backend.services.event_insight import CATEGORY_NAMES

FONTS_DIR = Path(__file__).resolve().parent.parent / "static" / "fonts"
FONT_BOLD = FONTS_DIR / "Pretendard-Bold.otf"
FONT_REG = FONTS_DIR / "Pretendard-Regular.otf"

# OG 표준 크기
W, H = 1200, 630

# 카테고리별 배경 색상 (그라데이션 시작/끝)
CATEGORY_COLORS = {
    "war":               ("#c0392b", "#641e16"),
    "financial":         ("#2980b9", "#1b4f72"),
    "pandemic":          ("#8e44ad", "#4a235a"),
    "policy":            ("#d68910", "#7d6608"),
    "industry":          ("#16a085", "#0b5345"),
    "corporate_scandal": ("#e67e22", "#784212"),
    "owner_risk":        ("#8e44ad", "#4a235a"),
    "product_safety":    ("#d35400", "#6e2c00"),
    "labor":             ("#34495e", "#1c2833"),
    "succession":        ("#16a085", "#0b5345"),
    "listing_event":     ("#2980b9", "#1b4f72"),
    "capital_event":     ("#7f8c8d", "#34495e"),
}
# 타일 숫자 색 — 상승=빨강, 하락=파랑, 값 없음=회색
UP, DOWN, NEUTRAL = (192, 57, 43), (36, 113, 163), (130, 130, 130)
TILE_KEYS = ("day0", "low30", "year")


def _gradient(color1: str, color2: str) -> Image.Image:
    """좌상→우하 대각선 그라데이션 1200x630 생성."""
    img = Image.new("RGB", (W, H), color1)
    draw = ImageDraw.Draw(img)
    c1 = tuple(int(color1[i:i+2], 16) for i in (1, 3, 5))
    c2 = tuple(int(color2[i:i+2], 16) for i in (1, 3, 5))
    for y in range(H):
        t = y / H
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (W, y)], fill=(r, g, b))
    return img


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(str(path), size)


def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int = 2) -> list[str]:
    """띄어쓰기 단위로 줄바꿈. 한 단어가 한 줄보다 길면 글자 단위로 자르고, 줄 수를 넘으면 …로 끝낸다."""
    lines, current = [], ""
    for word in text.split(" "):
        joined = f"{current} {word}" if current else word
        if _text_width(joined, font) <= max_width:
            current = joined
            continue
        if current:
            lines.append(current)
        while _text_width(word, font) > max_width:
            cut = next(n for n in range(len(word), 0, -1) if _text_width(word[:n], font) <= max_width)
            lines.append(word[:cut])
            word = word[cut:]
        current = word
    lines.append(current)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and _text_width(last + "…", font) > max_width:
            last = last[:-1]
        lines = lines[:max_lines - 1] + [last.rstrip() + "…"]
    return lines


def _text_width(text: str, font: ImageFont.FreeTypeFont) -> int:
    """글자 폭(px)"""
    box = font.getbbox(text)
    return box[2] - box[0]


def _draw_badge(draw, right: int, y: int, text: str) -> int:
    """오른쪽 끝(right)에 맞춘 둥근 텍스트 배지. 왼쪽 x좌표를 돌려준다."""
    font = _font(24, bold=True)
    width = _text_width(text, font) + 32
    draw.rounded_rectangle((right - width, y, right, y + 42), radius=21, fill=(255, 255, 255, 55))
    draw.text((right - width + 16, y + 6), text, font=font, fill=(255, 255, 255, 240))
    return right - width


def _draw_tile(draw, x: int, y: int, w: int, h: int, label: str, fact: dict) -> None:
    """흰 바탕 숫자 타일: 이름 / 큰 숫자 / 날짜·보충. 값이 없으면 fact의 '미확보'·'아직'이 그대로 나온다."""
    draw.rounded_rectangle((x, y, x + w, y + h), radius=14, fill=(255, 255, 255, 240))
    draw.text((x + 22, y + 16), label, font=_font(23, bold=True), fill=(70, 70, 70, 255))
    value = fact["value"]
    color = NEUTRAL if value is None else UP if value > 0 else DOWN if value < 0 else NEUTRAL
    draw.text((x + 22, y + 48), fact["text"], font=_font(54, bold=True), fill=color + (255,))
    note = fact["note"]
    if _text_width(note, _font(19)) > w - 40:  # 길면 '·' 앞부분(날짜)만 남긴다
        note = note.split(" · ")[0]
    draw.text((x + 22, y + h - 38), note, font=_font(19), fill=(120, 120, 120, 255))


def _draw_attribution(draw, event) -> None:
    """하단 오른쪽 가중치 바 (마이크로만). 측정값이 아니므로 '저자 판단'이라고 적는다."""
    x, y, width, height = 700, H - 62, W - 760, 30
    draw.text((x, y - 24), "사건 성격 · 저자 판단(측정값 아님)", font=_font(17), fill=(255, 255, 255, 200))
    segments = [
        ("정치", event.attr_political or 0, (192, 57, 43, 235)),
        ("기업", event.attr_corporate or 0, (142, 68, 173, 235)),
        ("시장", event.attr_macro or 0, (41, 128, 185, 235)),
    ]
    font = _font(15, bold=True)
    for label, share, color in segments:
        if share <= 0:
            continue
        seg_w = int(width * share / 100)
        draw.rectangle((x, y, x + seg_w, y + height), fill=color, outline=(255, 255, 255, 120))
        text = f"{label} {share}"
        if seg_w > _text_width(text, font) + 10:
            draw.text((x + (seg_w - _text_width(text, font)) // 2, y + 6), text, font=font, fill=(255, 255, 255, 255))
        x += seg_w


def render_event_og(event, insight) -> bytes:
    """단일 사건 → PNG 바이트.

    event   backend.models.Event 인스턴스
    insight event_insight.build_insight 결과 (타일 숫자는 여기 facts의 대표 자산 줄을 그대로 쓴다)
    """
    c1, c2 = CATEGORY_COLORS.get(event.category, ("#1a1a2e", "#0d0d17"))
    img = _gradient(c1, c2)
    draw = ImageDraw.Draw(img, "RGBA")

    # 상단: 브랜드 / 사건 ID·규모·유형 배지
    draw.text((60, 44), "Event & Money", font=_font(30, bold=True), fill=(255, 255, 255, 235))
    x = _draw_badge(draw, W - 60, 42, CATEGORY_NAMES.get(event.category, event.category))
    x = _draw_badge(draw, x - 10, 42, "매크로" if event.scale != "micro" else "기업 사건")
    _draw_badge(draw, x - 10, 42, event.id)

    # 제목 (최대 2줄)과 날짜
    title_font = _font(62, bold=True)
    lines = _wrap_text(event.name_ko, title_font, W - 120)
    y = 122 if len(lines) > 1 else 158
    for line in lines:
        draw.text((60, y), line, font=title_font, fill=(255, 255, 255, 255))
        y += 76
    date_text = str(event.event_date)
    if event.anchor != event.event_date:
        date_text += f" (수익률 기준일 {event.anchor})"
    draw.text((60, y + 8), date_text, font=_font(28, bold=True), fill=(255, 255, 255, 215))

    # 숫자 타일 3개 — 대표 자산 기준
    cards = {c["key"]: c for c in insight["facts"]["cards"]}
    tile_w, gap = (W - 120 - 40) // 3, 20
    for i, key in enumerate(TILE_KEYS):
        _draw_tile(draw, 60 + i * (tile_w + gap), 348, tile_w, 162, cards[key]["label"], cards[key]["rows"][0])

    draw.text((60, H - 86), f"{insight['lead_name']} 기준", font=_font(26, bold=True), fill=(255, 255, 255, 235))
    base = insight["facts"]["base"]
    draw.text((60, H - 50), base, font=_font(19), fill=(255, 255, 255, 190))
    if event.scale == "micro" and event.attr_political is not None:
        _draw_attribution(draw, event)

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
