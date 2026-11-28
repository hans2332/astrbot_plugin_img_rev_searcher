import io
from itertools import islice
from pathlib import Path
from typing import Any, Optional
from PIL import Image, ImageDraw
from .render import COLOR_THEME, draw_header, drawable_text, load_font, text_width, wrap_text
from .utils import Network
from .utils.types import FileContent
from .utils.api_request import AnimeTrace, BaiDu, Bing, Copyseeker, EHentai, GoogleLens, SauceNAO, Tineye
import time
import asyncio

try:
    from ..constants import ENGINES
except ImportError:  # 兼容作为顶层 ImgRevSearcher 包导入
    from constants import ENGINES


ENGINE_MAP = {
    "animetrace": AnimeTrace,
    "baidu": BaiDu,
    "bing": Bing,
    "copyseeker": Copyseeker,
    "ehentai": EHentai,
    "google": GoogleLens,
    "saucenao": SauceNAO,
    "tineye": Tineye,
}


class BaseSearchModel:
    """
    图像反向搜索基础模型类

    提供多种搜索引擎的统一接口，支持本地文件和URL搜索，
    可以输出文本结果或生成可视化图像结果，支持GIF格式自动转换
    """

    def __init__(self, proxies: Optional[str] = None, cookies: Optional[dict] = None,
                 timeout: int = 60, default_params: Optional[dict] = None, 
                 default_cookies: Optional[dict] = None, auto_google_config: Optional[dict] = None):
        """
        初始化搜索模型

        参数:
            proxies: 代理服务器配置
            cookies: Cookie配置
            timeout: 请求超时时间(秒)
            default_params: 各引擎的默认参数
            default_cookies: 各引擎的默认Cookie
        """
        self.proxies = proxies
        self.cookies = cookies
        self.timeout = timeout
        self.default_params = default_params or {}
        self.default_cookies = default_cookies or {}
        self.auto_google_config = auto_google_config or {}
        self._google_cookie = None
        self._google_cookie_timestamp = 0

    def _prepare_engine_params(self, api: str, search_params: dict) -> dict:
        """
        根据API类型准备引擎参数

        参数:
            api: 搜索引擎API名称
            search_params: 搜索参数字典

        返回:
            dict: 处理后的引擎参数字典
        """
        engine_params = {}

        if api == "animetrace":
            engine_params = {
                "is_multi": search_params.pop("is_multi", None),
                "ai_detect": search_params.pop("ai_detect", None)
            }
        elif api == "ehentai":
            engine_params = {
                "is_ex": search_params.pop("is_ex", False),
                "covers": search_params.pop("covers", False),
                "similar": search_params.pop("similar", True),
                "exp": search_params.pop("exp", False)
            }
        elif api == "saucenao":
            engine_params = {
                "api_key": search_params.pop("api_key"),
                "hide": search_params.pop("hide", 3),
                "numres": search_params.pop("numres", 5),
                "minsim": search_params.pop("minsim", 30),
                "output_type": search_params.pop("output_type", 2),
                "testmode": search_params.pop("testmode", 0),
                "dbmask": search_params.pop("dbmask", None),
                "dbmaski": search_params.pop("dbmaski", None),
                "db": search_params.pop("db", 999),
                "dbs": search_params.pop("dbs", None)
            }
        elif api == "google":
            engine_params = {
                "search_type": search_params.pop("search_type", "exact_matches"),
                "hl": search_params.pop("hl", "en"),
                "country": search_params.pop("country", "HK"),
                "q": search_params.get("q", None),
                "max_results": search_params.pop("max_results", 50)
            }

        return engine_params

    async def _get_google_cookie(self):
        if not self.auto_google_config.get("enabled", False):
            return self.default_cookies.get("google")
        now = time.time()
        if now - self._google_cookie_timestamp < self.auto_google_config.get("update_interval", 43200):
            return self._google_cookie
        try:
            from .utils.cookie_manager import GoogleImagesCookieExtractor
            extractor = GoogleImagesCookieExtractor(
                remote_addr=self.auto_google_config.get("remote_addr") if self.auto_google_config.get("use_remote") else None,
                headless=True,
                timeout=30
            )
            result = await asyncio.to_thread(extractor.quick_run)
            if result:
                self._google_cookie = result["cookie"]
                self._google_cookie_timestamp = now
                return self._google_cookie
        except Exception:
            pass
        return self.default_cookies.get("google")

    def _is_gif(self, file: FileContent) -> bool:
        """
        检查文件是否为GIF格式

        参数:
            file: 待检查的文件内容

        返回:
            bool: 如果是GIF格式返回True，否则返回False
        """
        if isinstance(file, (str, Path)):
            return str(file).lower().endswith('.gif')
        elif isinstance(file, bytes):
            return file.startswith((b'GIF87a', b'GIF89a'))
        return False

    async def _convert_gif_to_jpeg(self, file: FileContent) -> bytes:
        """
        将GIF图像转换为JPEG格式（异步方法，在单独线程中执行）

        参数:
            file: GIF格式的文件内容

        返回:
            bytes: 转换后的JPEG格式图像数据
        """
        def convert_image():
            if isinstance(file, bytes):
                img_data = file
            else:
                with open(file, 'rb') as f:
                    img_data = f.read()
            img = Image.open(io.BytesIO(img_data))
            img.seek(0)
            jpeg_io = io.BytesIO()
            img.convert('RGB').save(jpeg_io, 'JPEG', quality=85)
            return jpeg_io.getvalue()
        return await asyncio.to_thread(convert_image)

    async def search(
        self,
        api: str,
        file: FileContent = None,
        url: Optional[str] = None,
        *,
        raise_on_error: bool = False,
        **kwargs: Any,
    ) -> Optional[str]:
        """
        执行图像反向搜索

        参数:
            api: 搜索引擎API名称
            file: 本地文件内容
            url: 图像URL
            raise_on_error: 是否透传引擎异常，默认返回None
            **kwargs: 其他搜索参数

        返回:
            Optional[str]: 搜索结果文本，搜索失败时返回None

        异常:
            ValueError: 当API不支持或参数错误时抛出
            Exception: 开启异常透传时抛出引擎异常
        """
        if api not in ENGINE_MAP:
            available = ", ".join(ENGINE_MAP.keys())
            raise ValueError(f"不支持的引擎: {api}，支持的引擎: {available}")
        if not file and not url:
            raise ValueError("必须提供 file 或 url 参数")
        if file and url:
            raise ValueError("file 和 url 参数不能同时提供")
        if file and not url and self._is_gif(file):
            file = await self._convert_gif_to_jpeg(file)
        try:
            engine_class = ENGINE_MAP[api]
            default_params = self.default_params.get(api, {})
            search_params = {**default_params, **kwargs}
            network_kwargs = {}
            if self.proxies:
                network_kwargs["proxies"] = self.proxies
            # Google引擎使用独立的requests实现，不使用Network
            if api == "google":
                effective_cookies = await self._get_google_cookie()
                engine_params = self._prepare_engine_params(api, search_params)
                
                # 准备Google Lens特有的配置参数
                google_config = {
                    "cookies": effective_cookies,
                    "proxies": self.proxies,
                    "timeout": self.timeout,
                    "auto_fetch_cookie": self.auto_google_config.get("enabled", False),
                    "cookie_update_time": None,  # 将在引擎内部管理
                    "cookie_expire_hours": self.auto_google_config.get("update_interval", 43200) / 3600.0 if self.auto_google_config.get("update_interval", 43200) > 0 else 24,
                    "use_remote_browser": self.auto_google_config.get("use_remote", False),
                    "remote_browser_url": self.auto_google_config.get("remote_addr")
                }
                
                engine_instance = engine_class(**engine_params, **google_config)
                try:
                    search_params["raise_on_error"] = raise_on_error
                    response = await engine_instance.search(file=file, url=url, **search_params)
                    return response.show_result()
                finally:
                    await engine_instance.close()
            
            # 其他引擎使用httpx Network
            effective_cookies = None
            if api in self.default_cookies:
                effective_cookies = self.default_cookies.get(api)
            elif self.cookies:
                effective_cookies = self.cookies
            if effective_cookies:
                network_kwargs["cookies"] = effective_cookies
            if self.timeout:
                network_kwargs["timeout"] = self.timeout
            
            async with Network(**network_kwargs) as client:
                engine_params = self._prepare_engine_params(api, search_params)
                engine_instance = engine_class(client=client, **engine_params)
                if api == "animetrace" and search_params.get("base64"):
                    response = await engine_instance.search(
                        base64=search_params.pop("base64"),
                        model=search_params.pop("model", None),
                        **search_params
                    )
                else:
                    response = await engine_instance.search(file=file, url=url, **search_params)
                return response.show_result()
        except Exception:
            if raise_on_error:
                raise
            return None

    async def search_and_print(self, api: str, file: FileContent = None,
                               url: Optional[str] = None, **kwargs: Any) -> None:
        """
        执行搜索并打印结果到控制台

        参数:
            api: 搜索引擎API名称
            file: 本地文件内容
            url: 图像URL
            **kwargs: 其他搜索参数

        返回:
            None
        """
        try:
            result = await self.search(api=api, file=file, url=url, **kwargs)
            print(result)
        except Exception:
            print(f"❌ {api} 搜索失败")

    async def search_and_draw(self, api: str, file: FileContent = None,
                              url: Optional[str] = None, **kwargs: Any) -> Image.Image:
        """
        执行搜索并将结果渲染为图像

        参数:
            api: 搜索引擎API名称
            file: 本地文件内容
            url: 图像URL
            **kwargs: 其他搜索参数

        返回:
            Image.Image: 渲染后的结果图像
        """
        try:
            result = await self.search(api=api, file=file, url=url, **kwargs)
            source_image = None
            
            def load_image():
                if file is not None:
                    if isinstance(file, (str, Path)):
                        return Image.open(file)
                    elif isinstance(file, bytes):
                        return Image.open(io.BytesIO(file))
                return None
            
            if file is not None:
                source_image = await asyncio.to_thread(load_image)
            elif url is not None:
                network_kwargs = {}
                if self.proxies:
                    network_kwargs["proxies"] = self.proxies
                if self.timeout:
                    network_kwargs["timeout"] = self.timeout
                async with Network(**network_kwargs) as client:
                    response = await client.get(url)
                    img_data = await response.aread()
                    source_image = await asyncio.to_thread(lambda: Image.open(io.BytesIO(img_data)))
            
            return await asyncio.to_thread(self.draw_results, api, result, source_image)
        except Exception:
            return await asyncio.to_thread(self.draw_error, api, "搜索失败")

    def _format_error(self, api: str, error_msg: str) -> str:
        """
        格式化错误信息

        参数:
            api: 搜索引擎API名称
            error_msg: 原始错误信息

        返回:
            str: 格式化后的错误信息
        """
        friendly_msg = "未搜索到相关信息" if "list index out of range" in error_msg.lower() else error_msg
        return f"""{'=' * 50}
{api.upper()} 搜索失败
{'=' * 50}
错误信息: {friendly_msg}
{'=' * 50}"""

    @classmethod
    def get_supported_engines(cls) -> list[str]:
        """
        获取所有支持的搜索引擎列表

        返回:
            list[str]: 支持的搜索引擎名称列表
        """
        return list(ENGINE_MAP.keys())

    def draw_results(self, api: str, result: str, source_image: Optional[Image.Image] = None) -> Image.Image:
        """
        绘制搜索结果图像

        将文本搜索结果渲染为图像，可选包含源图像

        参数:
            api: 搜索引擎API名称
            result: 搜索结果文本
            source_image: 源图像（可选）

        返回:
            Image.Image: 渲染后的结果图像
        """
        margin = 20
        font = load_font(18, text=result)
        lines = drawable_text(result, font).split('\n')
        title_text = f"{api.upper()} 搜索结果"
        title_font = load_font(24, bold=True, text=title_text)
        title_text = drawable_text(title_text, title_font)
        if hasattr(title_font, "getbbox"):
            title_width = title_font.getbbox(title_text)[2] + margin * 2
        else:
            title_width = title_font.getsize(title_text)[0] + margin * 2
        max_text_width = 0
        for line in lines:
            if hasattr(font, "getbbox"):
                line_width = font.getbbox(line)[2] + margin * 2
            else:
                line_width = font.getsize(line)[0] + margin * 2
            max_text_width = max(max_text_width, line_width)
        source_img_height = 0
        source_img_width = 0
        if source_image:
            max_source_width = 800
            orig_width, orig_height = source_image.size
            if orig_width > max_source_width:
                ratio = max_source_width / orig_width
                source_img_width = max_source_width
                source_img_height = int(orig_height * ratio)
                source_image = source_image.resize((source_img_width, source_img_height), Image.LANCZOS)
            else:
                source_img_width = orig_width
                source_img_height = orig_height
        width = max(800, title_width, max_text_width, source_img_width + margin * 2)
        if hasattr(font, "getbbox"):
            line_height = max(25, font.getbbox("Ay")[3] + 7)
        else:
            line_height = max(25, font.getsize("Ay")[1] + 7)
        header_height = 60
        content_height = margin + line_height * len(lines)
        source_area_height = source_img_height + margin * 2 if source_image else 0
        total_height = header_height + content_height + source_area_height
        img = Image.new('RGB', (width, total_height), COLOR_THEME["bg"])
        draw = ImageDraw.Draw(img)
        draw_header(img, (0, 0, width, header_height), radius=14)
        draw.text((margin, margin), title_text, font=title_font, fill=COLOR_THEME["header_text"])
        draw.rounded_rectangle((7, header_height, width - 8, total_height - 7), radius=12,
                               fill=COLOR_THEME["card"], outline=COLOR_THEME["border"])
        y_offset = header_height
        if source_image:
            x_center = (width - source_img_width) // 2
            img.paste(source_image, (x_center, y_offset + margin))
            y_offset += source_img_height + margin * 2
            draw.line([(margin, y_offset - margin // 2), (width - margin, y_offset - margin // 2)],
                      fill=COLOR_THEME["border"], width=2)
        y_position = y_offset
        for line in lines:
            if line.startswith('='):
                draw.line([(margin, y_position), (width - margin, y_position)], fill=COLOR_THEME["border"], width=1)
            else:
                draw.text((margin, y_position), line, font=font, fill=COLOR_THEME["text"])
            y_position += line_height
        return img

    def draw_error(self, api: str, error_msg: str, available_engines: Optional[list[str]] = None) -> Image.Image:
        """
        绘制错误信息图像

        将错误信息渲染为图像

        参数:
            api: 搜索引擎API名称
            error_msg: 错误消息文本
            available_engines: 当前已启用的引擎 ID

        返回:
            Image.Image: 渲染后的错误图像
        """
        width, margin, inset = 600, 20, 14
        text_x = margin + inset
        text_area_width = width - 2 * text_x
        title = f"{api.upper()} 搜索失败"
        reason = f"错误信息: {error_msg}"
        font = load_font(18, text=reason)
        title_font = load_font(24, bold=True, text=title)
        reasons = list(islice(wrap_text(drawable_text(reason, font), font, text_area_width), 3))
        if len(reasons) > 2:
            ellipsis = "…" if drawable_text("…", font) == "…" else "..."
            last_line = reasons[1]
            while last_line and text_width(last_line + ellipsis, font) > text_area_width:
                last_line = last_line[:-1]
            reasons = [reasons[0], last_line + ellipsis]

        other_engines = [
            f"{ENGINES[engine]['label']}（{engine}）"
            for engine in dict.fromkeys(available_engines or ())
            if engine != api.lower() and engine in ENGINES
        ][:2]
        hint = f"可尝试其他引擎：{'、'.join(other_engines)}" if other_engines else ""
        hint_font = load_font(16, text=hint)
        hints = list(wrap_text(drawable_text(hint, hint_font), hint_font, text_area_width)) if hint else []

        reason_y, line_height = 79, 28
        reason_bottom = reason_y + 2 * inset + len(reasons) * line_height
        hint_y = reason_bottom + 10
        hint_bottom = hint_y + 2 * inset + len(hints) * 24
        height = max(200, (hint_bottom if hints else reason_bottom) + margin)
        img = Image.new('RGB', (width, height), COLOR_THEME["bg"])
        draw_header(img, (margin, 14, width - margin, 67), radius=12)
        draw = ImageDraw.Draw(img)
        draw.polygon([(41, 25), (26, 54), (56, 54)], fill=COLOR_THEME["danger"])
        draw.line((41, 35, 41, 44), fill=COLOR_THEME["card"], width=2)
        draw.ellipse((40, 47, 42, 49), fill=COLOR_THEME["card"])
        draw.text((64, 20), drawable_text(title, title_font), font=title_font, fill=COLOR_THEME["header_text"])
        draw.rounded_rectangle((margin, reason_y, width - margin, reason_bottom), radius=12,
                               fill=COLOR_THEME["danger_bg"])
        for index, line in enumerate(reasons):
            draw.text((text_x, reason_y + inset + index * line_height), line, font=font, fill=COLOR_THEME["text"])
        if hints:
            draw.rounded_rectangle((margin, hint_y, width - margin, hint_bottom), radius=12,
                                   fill=COLOR_THEME["accent_bg"])
            for index, line in enumerate(hints):
                draw.text((text_x, hint_y + inset + index * 24), line, font=hint_font, fill=COLOR_THEME["accent"])
        return img