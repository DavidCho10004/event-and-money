"""
블로그 3편 그림: 사건 뒤 45일 동안 유가와 주가가 함께 갔나, 반대로 갔나 (사건 21건).

값은 /hypothesis 화면과 같은 계산(가설 h3)에서 가져온다 — 손으로 적은 숫자 없음.
실행 (프로젝트 루트에서):  python scripts/make_blog_chart_oil.py
출력: blog/publish/003_유가와_주가.png  (2400×1600 = 1200×800의 2배)
"""
import logging
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.db.database import SessionLocal
from backend.services.cross_view import data_as_of
from backend.services.hypothesis import run_all

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

OUT = ROOT / "blog" / "publish" / "003_유가와_주가.png"
FONTS = ROOT / "backend" / "static" / "fonts"
W, H = 2400, 1600
BG, INK, SUB, GRID = "#ffffff", "#1a1a2e", "#5f6470", "#e3e5ea"
WAR, OTHER = "#d9650b", "#a9afba"  # 전쟁만 강조색. 빨강·파랑은 상승·하락 전용이라 쓰지 않는다
LEFT, RIGHT, TOP, ROW = 760, 2260, 400, 47
SPAN = 0.8                          # 가로축 범위 ±0.8


def font(size, bold=False):
    """앱에 들어 있는 한글 글꼴"""
    return ImageFont.truetype(str(FONTS / f"Pretendard-{'Bold' if bold else 'Regular'}.otf"), size)


def x_of(corr):
    """상관 → 가로 좌표"""
    return LEFT + (corr + SPAN) / (2 * SPAN) * (RIGHT - LEFT)


def main():
    """h3 결과로 그림 한 장을 그린다"""
    with SessionLocal() as db:
        h3 = next(h for h in run_all(db)["items"] if h["id"] == "h3")
    rows = sorted(h3["rows"], key=lambda r: r["corr"])
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((80, 60), "전쟁 뒤에는 반대로, 다른 사건 뒤에는 대체로 함께", font=font(68, True), fill=INK)
    d.text((80, 156), "사건 뒤 45일 동안 유가(WTI)와 S&P 500의 하루 등락이 같은 방향이었는지 잰 값(상관)", font=font(36), fill=SUB)
    d.text((80, 206), "Daily correlation of WTI and S&P 500 in the 45 days after each event", font=font(30), fill=SUB)
    for x, color, label in ((80, WAR, "전쟁 War"), (330, OTHER, "그 밖의 사건 Other events")):
        d.rounded_rectangle((x, 280, x + 34, 314), 6, fill=color)
        d.text((x + 48, 276), label, font=font(34), fill=INK)

    bottom = TOP + ROW * len(rows)
    for tick in (-0.8, -0.4, 0, 0.4, 0.8):
        x = x_of(tick)
        d.line((x, TOP - 10, x, bottom + 8), fill=SUB if tick == 0 else GRID, width=3 if tick == 0 else 2)
        d.text((x, bottom + 34), f"{tick:+.1f}" if tick else "0", font=font(30), fill=SUB, anchor="mm")
    d.text((x_of(0) - 30, TOP - 40), "← 반대로 움직임", font=font(34, True), fill=INK, anchor="rm")
    d.text((x_of(0) + 30, TOP - 40), "함께 움직임 →", font=font(34, True), fill=INK, anchor="lm")

    for i, r in enumerate(rows):
        war = r["group"] == "전쟁"
        y = TOP + ROW * i + ROW / 2
        name = r["name"].split(" (")[0]
        d.text((LEFT - 24, y), f"{name} {r['year']}", font=font(31, war), fill=INK if war else SUB, anchor="rm")
        x0, x1 = sorted((x_of(0), x_of(r["corr"])))
        right = r["corr"] > 0
        d.rounded_rectangle((x0, y - 16, x1, y + 16), 8, fill=WAR if war else OTHER,
                            corners=(not right, right, right, not right))
        if war or i in (len(rows) - 1,):  # 값은 전쟁과 양 끝만 적는다
            d.text((x1 + 14 if right else x0 - 14, y), f"{r['corr']:+.2f}".replace("-", "−"),
                   font=font(31, True), fill=INK, anchor="lm" if right else "rm")

    war_n = sum(r["group"] == "전쟁" for r in rows)
    d.text((80, H - 92), f"전쟁 {war_n}건, 그 밖 {len(rows) - war_n}건. 표본이 작고, 상관은 원인을 뜻하지 않는다.", font=font(30), fill=SUB)
    d.text((80, H - 50), f"Source: Yahoo Finance (CL=F, ^GSPC), {data_as_of()}까지 · Event & Money", font=font(30), fill=SUB)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT, dpi=(300, 300))
    logger.info("저장: %s (사건 %d건)", OUT, len(rows))


if __name__ == "__main__":
    main()
