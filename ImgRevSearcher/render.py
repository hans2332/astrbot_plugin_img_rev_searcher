"""搜图图片的配色、字体与引擎介绍图渲染。"""

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

try:
    from ..constants import ENGINES
    from ..utils_text import first_enabled_alias, format_trigger_examples
except ImportError:  # 兼容作为顶层 ImgRevSearcher 包导入
    from constants import ENGINES
    from utils_text import first_enabled_alias, format_trigger_examples


COLOR_THEME = {
    "bg": "#F1F4FF",
    "card": "#FFFFFF",
    "border": "#DCE3F6",
    "text": "#1C294B",
    "muted": "#526282",
    "accent": "#3B53AC",
    "accent_bg": "#E8EDFF",
    "header_start": "#4F7CFF",
    "header_end": "#7B5CFF",
    "header_text": "#122451",
    "danger": "#9D3E48",
    "danger_bg": "#FAE9EF",
}

FONT_DIR = Path(__file__).parent / "resource" / "font"
ENGINE_BADGES = (
    ("anime", "二次元", "#F0E8FF", "#6549A6"),
    ("cn_direct", "大陆直连", "#E3F3EC", "#296854"),
    ("need_key", "需 Key", "#FFF1DC", "#85581C"),
)


@lru_cache(maxsize=4)
def _font_coverage(font_dir: Path) -> frozenset:
    try:
        return frozenset((font_dir / "NotoSansSC-Subset.chars").read_text(encoding="utf-8"))
    except OSError:
        return frozenset()


def load_font(size: int, *, bold: bool = False, text: str = ""):
    """优先加载思源黑体子集，缺字或字体不可用时回退到 arialuni。"""
    weight = "Bold" if bold else "Regular"
    coverage = _font_coverage(FONT_DIR)
    if coverage and all(char in coverage or char.isspace() for char in text):
        try:
            return ImageFont.truetype(str(FONT_DIR / f"NotoSansSC-Subset-{weight}.ttf"), size)
        except OSError:
            pass
    try:
        return ImageFont.truetype(str(FONT_DIR / "arialuni.ttf"), size)
    except OSError:
        return ImageFont.load_default()


def drawable_text(text: str, font) -> str:
    """兼容旧版 Pillow 缺少所有字体文件时使用的位图字体。"""
    if isinstance(font, ImageFont.FreeTypeFont):
        return text
    return text.encode("latin-1", errors="replace").decode("latin-1")


def text_width(text: str, font) -> float:
    """按当前 Pillow 字体支持的方法测量文本宽度。"""
    if hasattr(font, "getlength"):
        return font.getlength(text)
    return font.getsize(text)[0]


def wrap_text(text: str, font, width: int):
    """保留显式换行，逐字换行以适配中英文和无空格的字符串。"""
    for paragraph in text.split("\n"):
        line = ""
        for char in paragraph:
            candidate = line + char
            if line and text_width(candidate, font) > width:
                yield line
                line = char
            else:
                line = candidate
        yield line


def draw_header(image: Image.Image, box: tuple, radius: int) -> None:
    """在指定区域绘制蓝紫色渐变圆角标题栏。"""
    left, top, right, bottom = box
    width = right - left
    height = bottom - top
    start = ImageColor.getrgb(COLOR_THEME["header_start"])
    end = ImageColor.getrgb(COLOR_THEME["header_end"])
    gradient = Image.new("RGB", (width, 1))
    gradient.putdata([
        tuple(round(a + (b - a) * x / max(1, width - 1)) for a, b in zip(start, end))
        for x in range(width)
    ])
    gradient = gradient.resize((width, height))
    mask = Image.new("L", (width, height))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, height - 1), radius=radius, fill=255)
    image.paste(gradient, (left, top), mask)


def render_engine_intro(engines: list, engine_keywords: dict, trigger_keywords=()) -> bytes:
    """
    绘制并缓存当前配置的引擎介绍图

    参数:
        engines: 按显示顺序排列的启用引擎 ID
        engine_keywords: 引擎别名到 ID 的映射
        trigger_keywords: 当前配置的触发词

    返回:
        bytes: 宽 900 像素的 PNG 图片数据

    异常:
        字体不可用时使用兼容字体
    """
    return _render_engine_intro(tuple(engines), frozenset(engine_keywords.items()), tuple(trigger_keywords))


@lru_cache(maxsize=24)
def _render_engine_intro(engines: tuple, alias_items: frozenset, triggers: tuple) -> bytes:
    engines = tuple(engine for engine in engines if engine in ENGINES)
    aliases = dict(sorted(alias_items))
    trigger_examples = format_trigger_examples(triggers)
    example_alias = first_enabled_alias(engines, aliases)
    footer = [f"触发词  {trigger_examples}"] if trigger_examples else []
    if engines:
        if example_alias:
            footer.append(f"回复别名或引擎 ID 选择，例如「{example_alias}」")
        else:
            footer.append(f"回复引擎 ID 选择，例如「{engines[0]}」")
    else:
        footer.append("当前没有可用的搜索引擎")

    scale = 2
    width = 900 * scale
    margin, gap, padding = 28 * scale, 16 * scale, 18 * scale
    card_width = (width - 2 * margin - gap) // 2
    card_text_width = card_width - 2 * padding
    cards = []
    for engine in engines:
        meta = ENGINES[engine]
        keywords = "、".join(alias for alias, target in aliases.items() if target == engine)
        cards.append({
            "title": f"{meta['label']}（{engine}）",
            "desc": meta["desc"],
            "url": meta["url"],
            "keywords": f"关键词  {keywords or engine}",
            "badges": [(label, bg, ink) for key, label, bg, ink in ENGINE_BADGES if meta[key]],
        })

    title = "可用搜索引擎"
    header_font = load_font(32 * scale, bold=True, text=title)
    title_font = load_font(19 * scale, bold=True, text="".join(card["title"] for card in cards))
    body_font = load_font(15 * scale, text="".join(card["desc"] for card in cards))
    detail_font = load_font(13 * scale, text="".join(
        card["url"] + card["keywords"] for card in cards
    ) + "".join(footer))
    badge_font = load_font(12 * scale, text="".join(label for _, label, _, _ in ENGINE_BADGES))

    blocks = (
        ("title", title_font, COLOR_THEME["text"], 29 * scale),
        ("desc", body_font, COLOR_THEME["muted"], 23 * scale),
        ("url", detail_font, COLOR_THEME["accent"], 21 * scale),
        ("keywords", detail_font, COLOR_THEME["text"], 21 * scale),
    )
    for card in cards:
        card["lines"] = [
            (list(wrap_text(drawable_text(card[key], font), font, card_text_width)), font, fill, height)
            for key, font, fill, height in blocks
        ]
        card["height"] = 2 * padding + sum(len(lines) * height for lines, _, _, height in card["lines"])
        if card["badges"]:
            card["height"] += 32 * scale

    rows = [cards[index:index + 2] for index in range(0, len(cards), 2)]
    row_heights = [max(card["height"] for card in row) for row in rows]
    header_height = 84 * scale
    footer_lines = [
        line for text in footer
        for line in wrap_text(drawable_text(text, detail_font), detail_font, width - 2 * margin - 2 * padding)
    ]
    footer_height = 2 * padding + len(footer_lines) * 21 * scale
    height = 2 * margin + header_height + footer_height + sum(row_heights) + gap * (1 + len(rows))

    image = Image.new("RGB", (width, height), COLOR_THEME["bg"])
    draw = ImageDraw.Draw(image)
    draw_header(image, (margin, margin, width - margin, margin + header_height), radius=20 * scale)
    draw.text((margin + 24 * scale, margin + 17 * scale), drawable_text(title, header_font),
              fill=COLOR_THEME["header_text"], font=header_font)

    y = margin + header_height + gap
    for row, row_height in zip(rows, row_heights):
        for index, card in enumerate(row):
            x = margin + index * (card_width + gap)
            draw.rounded_rectangle((x, y, x + card_width, y + row_height), radius=16 * scale,
                                   fill=COLOR_THEME["card"], outline=COLOR_THEME["border"], width=scale)
            text_y = y + padding
            for lines, font, fill, line_height in card["lines"]:
                for line in lines:
                    draw.text((x + padding, text_y), line, font=font, fill=fill)
                    text_y += line_height
            badge_x = x + padding
            for label, bg, ink in card["badges"]:
                label = drawable_text(label, badge_font)
                badge_width = round(text_width(label, badge_font)) + 18 * scale
                draw.rounded_rectangle((badge_x, text_y + 2 * scale, badge_x + badge_width, text_y + 25 * scale),
                                       radius=11 * scale, fill=bg)
                draw.text((badge_x + 9 * scale, text_y + 3 * scale), label, font=badge_font, fill=ink)
                badge_x += badge_width + 7 * scale
        y += row_height + gap

    draw.rounded_rectangle((margin, y, width - margin, y + footer_height), radius=14 * scale,
                           fill=COLOR_THEME["accent_bg"])
    for index, line in enumerate(footer_lines):
        draw.text((margin + padding, y + padding + index * 21 * scale), line,
                  font=detail_font, fill=COLOR_THEME["accent"])

    output = io.BytesIO()
    image.resize((900, height // scale), Image.LANCZOS).save(output, format="PNG")
    return output.getvalue()
