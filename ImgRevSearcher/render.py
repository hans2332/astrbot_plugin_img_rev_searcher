"""引擎介绍图渲染。"""

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

try:
    from ..constants import ENGINES
except ImportError:  # 兼容作为顶层 ImgRevSearcher 包导入
    from constants import ENGINES


COLOR_THEME = {
    "bg": (255, 255, 255),
    "header_bg": (67, 99, 216),
    "header_text": (255, 255, 255),
    "table_header": (240, 242, 245),
    "cell_bg_even": (250, 250, 252),
    "cell_bg_odd": (255, 255, 255),
    "border": (180, 185, 195),
    "text": (50, 50, 50),
    "url": (41, 98, 255),
    "success": (76, 175, 80),
    "fail": (244, 67, 54),
    "shadow": (0, 0, 0, 30),
    "hint": (100, 100, 100)
}

def render_engine_intro(engines: list, engine_keywords: dict) -> bytes:
    """
    绘制引擎介绍表格

    参数:
        engines: 按显示顺序排列的引擎 ID
        engine_keywords: 引擎别名到 ID 的映射

    返回:
        bytes: JPEG 图片数据

    异常:
        字体不可用时回退到 Pillow 默认字体
    """
    width = 1000
    cell_height = 50
    header_height = 60
    title_height = 70
    table_height = header_height + cell_height * len(engines)
    height = title_height + table_height + 25
    border_width = 2

    img = Image.new('RGB', (width, height), COLOR_THEME["bg"])
    draw = ImageDraw.Draw(img)
    try:
        font_path = str(Path(__file__).parent / "resource/font/arialuni.ttf")
        title_font = ImageFont.truetype(font_path, 24)
        header_font = ImageFont.truetype(font_path, 18)
        body_font = ImageFont.truetype(font_path, 16)
    except Exception:
        title_font = ImageFont.load_default()
        header_font = ImageFont.load_default()
        body_font = ImageFont.load_default()
    draw.rounded_rectangle([20, 15, width - 20, title_height - 5], radius=10, fill=COLOR_THEME["header_bg"])
    title = "可用搜索引擎"
    title_width = draw.textlength(title, font=title_font)
    title_x = (width - title_width) // 2
    draw.text((title_x, 25), title, font=title_font, fill=COLOR_THEME["header_text"])
    table_x = 20
    table_width = width - 40
    col_widths = [int(table_width * 0.15), int(table_width * 0.40), int(table_width * 0.20), int(table_width * 0.25)]
    table_y = title_height + 10
    table_bottom = table_y + header_height + cell_height * len(engines)
    draw.rectangle([table_x, table_y, table_x + sum(col_widths), table_y + header_height], fill=COLOR_THEME["table_header"])
    y = table_y + header_height
    for idx, engine in enumerate(engines):
        if engine not in ENGINES:
            continue
        row_bg = COLOR_THEME["cell_bg_even"] if idx % 2 == 0 else COLOR_THEME["cell_bg_odd"]
        draw.rectangle([table_x, y, table_x + sum(col_widths), y + cell_height], fill=row_bg)
        y += cell_height
    headers = ["引擎", "网址", "二次元图片专用", "关键词"]
    x = table_x
    for i, header in enumerate(headers):
        text_width = draw.textlength(header, font=header_font)
        text_x = x + (col_widths[i] - text_width) // 2
        draw.text((text_x, table_y + (header_height - 18) // 2), header, font=header_font, fill=COLOR_THEME["text"])
        x += col_widths[i]
    y = table_y + header_height
    for idx, engine in enumerate(engines):
        if engine not in ENGINES:
            continue
        info = ENGINES[engine]
        x = table_x
        draw.text((x + 15, y + (cell_height - 16) // 2), engine, font=body_font, fill=COLOR_THEME["text"])
        x += col_widths[0]
        draw.text((x + 15, y + (cell_height - 16) // 2), info["url"], font=body_font, fill=COLOR_THEME["url"])
        x += col_widths[1]
        mark = "✓" if info["anime"] else "✗"
        mark_color = COLOR_THEME["success"] if info["anime"] else COLOR_THEME["fail"]
        mark_width = draw.textlength(mark, font=header_font)
        draw.text((x + (col_widths[2] - mark_width) // 2, y + (cell_height - 18) // 2), mark, font=header_font, fill=mark_color)
        x += col_widths[2]
        keyword = engine
        for custom_keyword, engine_name in engine_keywords.items():
            if engine_name == engine:
                keyword = custom_keyword
                break
        draw.text((x + 15, y + (cell_height - 16) // 2), keyword, font=body_font, fill=COLOR_THEME["hint"])
        y += cell_height
    draw.rectangle([table_x, table_y, table_x + sum(col_widths), table_bottom], outline=COLOR_THEME["border"], width=border_width)
    for i in range(1, len(engines) + 1):
        line_y = table_y + header_height + cell_height * i
        if i < len(engines):
            draw.line([(table_x, line_y), (table_x + sum(col_widths), line_y)], fill=COLOR_THEME["border"], width=border_width)
    draw.line([(table_x, table_y + header_height), (table_x + sum(col_widths), table_y + header_height)], fill=COLOR_THEME["border"], width=border_width)
    col_x = table_x
    for i in range(len(col_widths) - 1):
        col_x += col_widths[i]
        draw.line([(col_x, table_y), (col_x, table_bottom)], fill=COLOR_THEME["border"], width=border_width)
    output = io.BytesIO()
    img.save(output, format="JPEG", quality=85)
    output.seek(0)
    return output.getvalue()
