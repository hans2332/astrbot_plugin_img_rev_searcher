# astrbot_plugin_img_rev_searcher 完善计划清单

> 仓库：`hans2332/astrbot_plugin_img_rev_searcher`（fork 自 drdon1234，AstrBot 以图搜图插件）
> 当前版本：3.8。本清单按 **优先级** 排序，每项都有「改哪里 / 怎么改 / 验收标准」。
> 建议每完成一个阶段提交一次 commit，并在最后统一升级版本号到 **3.8**。

## 给执行者（Gemini）的总规则

1. **只改清单里提到的内容**，不要顺手重构无关代码；保留现有注释与 docstring 风格（中文、"参数/返回/异常"格式）。
2. 每项完成后在本清单里把 `[ ]` 改成 `[x]`。
3. 不要改动 `ImgRevSearcher/utils/api_request/*` 与 `response_parser/*` 的搜索逻辑（来自上游 PicImageSearch），除非条目明确要求。
4. 每个阶段结束后执行：`python -m py_compile main.py webui.py ImgRevSearcher/**/*.py` 确保无语法错误。
5. commit message 使用 `fix:` / `feat:` / `refactor:` / `docs:` / `style:` 前缀，中文描述。

---

## 阶段 0：基础设施（先做，后续阶段依赖）

- [x] **0.1 新建 `constants.py`，统一引擎元数据**
  - 新文件 `constants.py`（与 main.py 同级），定义：
    ```python
    ENGINES = {
        "animetrace": {"label": "AnimeTrace", "url": "https://www.animetrace.com/", "anime": True,  "cn_direct": True,  "need_key": False, "desc": "动画/游戏截图认角色"},
        "baidu":      {"label": "百度识图",   "url": "https://graph.baidu.com/",    "anime": False, "cn_direct": True,  "need_key": False, "desc": "通用识图"},
        "bing":       {"label": "必应识图",   "url": "https://www.bing.com/images/search", "anime": False, "cn_direct": False, "need_key": False, "desc": "通用识图"},
        "copyseeker": {"label": "Copyseeker", "url": "https://copyseeker.net/",     "anime": False, "cn_direct": False, "need_key": False, "desc": "查找相同图片"},
        "ehentai":    {"label": "E-Hentai",   "url": "https://e-hentai.org/",       "anime": True,  "cn_direct": False, "need_key": False, "desc": "本子/图库出处（Cookie 可选）"},
        "google":     {"label": "Google Lens","url": "https://lens.google.com/",    "anime": False, "cn_direct": False, "need_key": False, "desc": "通用识图（需 Cookie）"},
        "saucenao":   {"label": "SauceNAO",   "url": "https://saucenao.com/",       "anime": True,  "cn_direct": True,  "need_key": True,  "desc": "插画/Pixiv 出处"},
        "tineye":     {"label": "TinEye",     "url": "https://tineye.com/search/",  "anime": False, "cn_direct": False, "need_key": False, "desc": "查找相同图片/最早出处"},
    }
    ALL_ENGINES = list(ENGINES.keys())
    DEFAULT_TRIGGER_KEYWORDS = ["以图搜图"]
    ```
  - `main.py` 删除本地 `ALL_ENGINES`、`ENGINE_INFO`，改为 `from .constants import ENGINES, ALL_ENGINES`；原 `ENGINE_INFO[engine]["url"/"anime"]` 改读 `ENGINES`。
  - `webui.py` 删除本地 `ENGINES` 列表，改为 `from .constants import ALL_ENGINES, ENGINES`（注意 webui.py 中原名 `ENGINES` 是列表，替换时同步改引用）。
  - **验收**：`grep -n '"animetrace", "baidu"' main.py webui.py` 无结果。

- [x] **0.2 修正 `requirements.txt`**
  - 增加 `aiohttp>=3.8.0`（webui.py 使用）。
  - 删除 `selenium>=4.0.0`（保留 `cookie_manager.py` 按需导入，未安装 selenium 时自动回退到手动 Cookie）；同时将 `_conf_schema.json` 的 `auto_google_cookie.enabled` 默认值改为 `false`，在 hint 中说明需额外安装 selenium 才可用。
  - **验收**：`requirements.txt` 包含 `aiohttp>=3.8.0` 且不含 `selenium`；`model.py` 导入 `cookie_manager` 位于 `try/except` 内，无 selenium 时回退到手动 Cookie。

- [x] **0.3 新增 `.gitignore`**
  - 内容至少包含：`__pycache__/`、`*.pyc`、`.venv/`、`.idea/`、`.vscode/`、`*.json.tmp`、`.DS_Store`。

- [x] **0.4 统一版本号**
  - `main.py` 的 `@register(..., "3.5")` 改为读取同一版本；最终（全部完成后）`metadata.yaml` 与 `@register` 都改为 `3.8`。
  - **验收**：两处版本号一致。

---

## 阶段 1：Bug 修复（高优先级）

- [x] **1.1 会话状态按"会话+用户"隔离**
  - 位置：`main.py` 所有 `user_id = event.get_sender_id()` 及 `self.user_states[...]` 的使用处（`on_message`、`_perform_search`、各 `_handle_*`）。
  - 新增方法：
    ```python
    def _state_key(self, event: AstrMessageEvent) -> str:
        return f"{event.unified_msg_origin}:{event.get_sender_id()}"
    ```
  - 所有原本以 `user_id` 为 key 的地方改用 `self._state_key(event)`。handler 签名中的 `user_id` 参数可保留名字但传入 state_key。
  - **验收**：同一用户在群 A 发起搜图后，在群 B 发图不会被插件响应。

- [x] **1.2 `_handle_waiting_image` 增加异常兜底**
  - 位置：`main.py` `_handle_waiting_image`（约 L813-L841）。
  - 用 `try/except Exception` 包裹 `_perform_search` 的 `async for`，异常时 `yield event.plain_result("搜索失败，请重试")`，并用 `logger.exception` 记录（`from astrbot.api import logger`）。
  - 同时把其他分支里的裸 `except Exception: yield "搜索失败"` 也补上 `logger.exception(...)`，便于排查。

- [x] **1.3 选择引擎后的提示显示真实引擎名**
  - 位置：`_handle_waiting_engine` 中 `f"已选择引擎: {message_text}..."`（约 L713）。
  - 改为 `f"已选择引擎: {ENGINES[actual_engine]['label']}（{actual_engine}）..."`。

- [x] **1.4 放宽 `is_image_url`**
  - 位置：`main.py` L47-L60。
  - 新规则：支持 `http://` 和 `https://`；用 `urllib.parse.urlparse` 取 `path` 判断扩展名（忽略 query/fragment）；另外对已知图床域名（如 `multimedia.nt.qq.com.cn`、`gchat.qpic.cn`）即便无扩展名也返回 True。
  - **验收**（写进测试 4.5）：
    - `https://a.com/x.jpg?w=100` → True
    - `http://a.com/x.PNG` → True
    - `https://a.com/page.html` → False
    - `以图搜图` → False

- [x] **1.5 用组件类型替代正则提取图片 URL**
  - 位置：`get_img_urls`（L92-L128）。
  - 改为遍历 `event.message_obj.message`：
    - `isinstance(comp, Image)` → 返回 `comp.url or comp.file`（取以 http 开头者）；
    - `isinstance(comp, Reply)` 且 `comp.chain` 存在 → 递归在引用消息链里找 Image（支持"引用图片 + 触发词"）；
    - `File` 组件且文件名扩展名为图片 → 返回其 url。
  - 原正则逻辑保留为 **fallback**（新逻辑未找到时再执行），避免不同平台适配器差异导致回退。
  - 需要的导入：`from astrbot.api.message_components import Image, Reply, File`（注意与现有 `Image as AstrImage` 别名一致，不要和 PIL 的 `Image` 冲突，建议统一 `import astrbot.api.message_components as Comp`）。
  - **验收**：直接发图、引用图片、发图片文件三种方式均能搜索。

- [x] **1.6 图片下载加安全限制**
  - 位置：`_download_img`（L267-L286）。
  - 要求：
    - 使用 `self.client.stream("GET", url, timeout=15, follow_redirects=True)`；
    - `Content-Type` 不以 `image/` 开头且不是 `application/octet-stream` 时拒绝；
    - 累计读取超过 `20 * 1024 * 1024` 字节立即中止并返回 None；
    - 失败时 `logger.warning` 记录原因（不要再静默 `pass`）。

- [x] **1.7 LLM 工具单引擎超时**
  - 位置：`multi_engine_image_search` 内的 `run_one`（L540-L544）。
  - 改为 `await asyncio.wait_for(self.search_model.search(...), timeout=25)`，超时返回 `(name, None)` 并在结果中标注"超时"而不是"未找到"。
  - 区分三种结果文案：`未找到相关结果` / `请求超时` / `请求出错：{简短错误}`。

- [x] **1.8 `cleanup_loop` 使用正确的超时**
  - 位置：L237-L252。`waiting_text_confirm` 状态应以 `text_confirm_timeout` 判断，其余用 `search_params_timeout`；清理间隔从 600s 改为 60s。
  - `preloaded_img`（BytesIO）随状态删除即可被回收，无需额外处理。

---

## 阶段 2：WebUI 安全与体验

- [x] **2.1 使用 AstrBot 官方方式保存配置**
  - 位置：`webui.py` `_persist`（L347-L355）与 `config_file_path`。
  - 优先：`if hasattr(self.plugin.config, "save_config"): self.plugin.config.save_config()`；否则回退到现有写文件逻辑（保留，作为兼容）。

- [x] **2.2 保存后热更新运行参数（免重载）**
  - 在 `main.py` 中把 `__init__` 里解析配置的代码（引擎开关、超时、关键词、engine_keywords、auto_send_text_results、enable_llm_tool、search_model）抽成 `def _load_runtime_config(self): ...`，`__init__` 调用它。
  - `webui.py` 的 `handle_post_config` 保存成功后调用 `self.plugin._load_runtime_config()`。
  - 返回文案改为"已保存并立即生效"（代理/Cookie 变更同样生效，因为 search_model 被重建）。
  - 同步删除页面中所有"需要去 AstrBot 面板重载"的提示（L162、L167 及 `_conf_schema.json` 中 web_admin.enabled 的 hint）。

- [x] **2.3 登录防爆破**
  - `PluginWebUI` 增加 `self._fail = {}  # ip -> (count, first_ts)`；同一 IP 10 分钟内失败 ≥5 次返回 429"尝试过多，请稍后再试"。
  - IP 取 `request.remote`。

- [x] **2.4 Cookie 与会话加固**
  - `resp.set_cookie("irs_admin", token, httponly=True, samesite="Strict", max_age=7*24*3600)`。
  - token 存储改为 `dict[token -> expire_ts]`，校验时检查过期。
  - POST `/api/config` 额外校验请求头 `Content-Type: application/json`（简单 CSRF 防护）。

- [x] **2.5 默认监听地址改为 127.0.0.1**
  - `_conf_schema.json` 的 `web_admin.host.default` 改为 `"127.0.0.1"`，hint 改为"仅本机访问；需要局域网/Tailscale 访问时改为 0.0.0.0"。
  - `webui.py` L243 默认值同步改为 `127.0.0.1`。

- [x] **2.6 去掉教程中的写死内容**
  - `webui.py` L158 "本机当前已关闭 Google 引擎，这一栏可以先不填" → 改为根据 `available_apis.google` 动态显示（在 `load()` 中用 JS 设置一个 `<span id="google_tip">`）。
  - 引擎字母对照 chips（L142）改为由后端根据 `keyword.engine_keywords` 实际配置动态生成（在 `_public_config` 增加 `engine_keywords` 字段返回）。

- [x] **2.7 WebUI 可编辑引擎别名**
  - 在"搜索引擎开关"卡片中，每个引擎一行：左侧名称+描述+标签，右侧"别名输入框 + 开关"。
  - `_apply_update` 支持 `keyword.engine_keywords`，校验：别名不能重复、不能与其他引擎名冲突、不能含空格。

---

## 阶段 3：WebUI 视觉美化

> 仅修改 `webui.py` 中的 `LOGIN_HTML` / `ADMIN_HTML` 字符串及其 JS，不引入外部 CDN（内网/无网环境也能用）。

- [x] **3.1 设计令牌 + 深色模式**
  - 用 CSS 变量定义颜色：`--bg --card --text --muted --border --primary --ok --bad`；
  - `@media (prefers-color-scheme: dark)` 下覆盖变量；页面右上角加"🌓"切换按钮，选择存 `localStorage`。

- [x] **3.2 开关样式**
  - 所有 `input[type=checkbox]` 替换为 iOS 风格 switch（纯 CSS：`appearance:none` + 伪元素滑块，带 transition）。

- [x] **3.3 引擎卡片化**
  - 引擎开关区改为网格（桌面 2 列、移动端 1 列）卡片：名称、一句话描述、标签 chip（`二次元` / `大陆直连` / `需 Key` / `需 Cookie`，数据来自 `constants.ENGINES`，后端通过 `__ENGINES_META__` 注入 JSON）、别名输入框、开关。
  - 关闭状态的卡片整体降低不透明度。

- [x] **3.4 底部固定保存栏**
  - 保存按钮放进 `position:sticky; bottom:0` 的半透明毛玻璃栏（`backdrop-filter: blur(8px)`）；
  - 表单有改动时显示"有未保存的更改"并高亮按钮；`beforeunload` 时提示未保存。
  - 保存结果用右上角 toast（3 秒自动消失）替代当前 `.msg` 文本。

- [x] **3.5 教程折叠**
  - "使用教程"卡片改为 `<details>` 折叠分节（每个 h3 一节），默认收起。

- [x] **3.6 登录页美化**
  - 与管理页统一配色，加插件名 + 小图标（内联 SVG 放大镜），密码框支持回车提交与"显示密码"切换，错误时卡片轻微抖动动画。

- [x] **3.7（可选）"测试引擎"功能**
  - 新增路由 `POST /api/test`：接收上传图片（multipart），对所有启用引擎并发搜索（每个 25s 超时），返回 `{engine: {ok: bool, ms: int, summary: str}}`。
  - 页面新增"引擎连通性测试"卡片：上传图片 → 表格显示每个引擎 ✅/❌、耗时、首条结果摘要。

---

## 阶段 4：代码整理

- [x] **4.1 抽取重复的文本结果发送逻辑**
  - `main.py` L476-L493 与 L657-L674 合并为：
    ```python
    async def _send_text_nodes(self, event, result_text: str): ...
    ```
    该方法内部 `await event.send(...)`，失败时 `await event.send(event.plain_result(...))`，不再使用 yield（两处调用点直接 await）。

- [x] **4.2 渲染代码拆分**
  - 把 `_send_engine_intro` 中的 `create_engine_intro_image`（约 100 行）移到新文件 `ImgRevSearcher/render.py` 的 `render_engine_intro(engines: list, engine_keywords: dict) -> bytes`。
  - `COLOR_THEME` 一并移入 render.py。
  - `rounded_rectangle` 改用 Pillow 自带的 `draw.rounded_rectangle`（Pillow ≥ 8.2），requirements 中 Pillow 下限已为 9.0，满足。

- [x] **4.3 合并引擎名解析**
  - 新增 `def _resolve_engine(self, text) -> tuple[str|None, str|None]`，返回 `(engine, error_type)`，`error_type ∈ {None, "disabled", "invalid"}`。
  - `_handle_waiting_engine`、`_handle_waiting_both`、`_parse_initial_command` 三处统一调用它，删除重复的 if/elif 判断。

- [x] **4.4 去掉多余的 `getsize` 兼容分支**
  - Pillow ≥ 9.0 都有 `draw.textlength`，删除 `if hasattr(draw, 'textlength') else ...getsize(...)`（Pillow 10 已移除 getsize，留着反而误导）。

- [x] **4.5 新增单元测试 `tests/test_utils.py`**
  - 将 `is_image_url`、`split_text_by_length` 移到 `utils_text.py`（不依赖 astrbot，便于测试），main.py 从中导入。
  - 用 pytest 覆盖：1.4 中的 URL 用例；`split_text_by_length` 的短文本、超长无分隔符、按 50 连字符切分三种情况；`_resolve_engine` 的别名/禁用/无效（可用简单 stub 对象测试）。
  - **验收**：`pytest -q` 全部通过。

- [x] **4.6 GitHub Actions**
  - 新建 `.github/workflows/ci.yml`：Python 3.10/3.12 矩阵，步骤 `pip install ruff pytest httpx pillow pyquery aiohttp` → `ruff check . --select E9,F63,F7,F82` → `pytest -q`。

---

## 阶段 5：机器人端视觉美化

- [x] **5.1 引擎介绍图重绘**（在 4.2 的 `render.py` 中进行）
  - 尺寸改为宽 900，2x 绘制后缩放（抗锯齿）；
  - 每个引擎一张圆角卡片（2 列网格），内容：引擎名（粗）、一句话描述（`ENGINES[x]["desc"]`）、标签胶囊（二次元/大陆直连/需 Key）、**所有**别名（当前只显示一个）；
  - 顶部标题栏渐变（#4F7CFF → #7B5CFF），底部提示文字"回复 别名 或 引擎名 选择，例如：s"；
  - 输出 PNG（文字更清晰），而不是 JPEG quality 85。
  - 渲染结果做缓存：`(tuple(available_engines), frozenset(engine_keywords.items()))` 作为 key，配置不变时不重复绘制。

- [x] **5.2 字体**
  - 当前 `arialuni.ttf` 体积较大且中文字形一般；换成 **思源黑体 / Noto Sans SC** 的子集（Regular + Bold，约 2-4MB），放在 `ImgRevSearcher/resource/font/`，渲染时优先使用，找不到时回退 arialuni.ttf。
  - 注意 LICENSE：Noto Sans SC 为 OFL，需在 README 致谢中注明。

- [x] **5.3 结果图（`model.py` 的 `draw_results` / `draw_error`）统一配色**
  - 只改颜色/圆角/字体常量，使其与 5.1 风格一致；不改结果解析逻辑。
  - `draw_error` 增加可读性：大号 ⚠ 图标 + 引擎名 + 简短原因 + "可尝试其他引擎：xxx"（列出 2 个其他已启用引擎）。

- [x] **5.4（追加）聊天提示按实际配置展示触发词与引擎别名**
  - 来源：阶段 4 验收发现机器人聊天提示写死了「搜图」和别名示例，部分配置下无法使用。
  - 从运行时配置读取触发词及已启用引擎的别名。介绍图底部使用相同的配置来源。

---

## 阶段 6：文档

- [x] **6.1 重写 README.md**（保留现有截图链接与 API 参数内容，但调整结构）
  - 顶部：标题 + 一句话简介 + 徽章（版本、License、AstrBot 插件）。
  - **删除**首行"本插件已经不再维护…"，替换为：
    > 本仓库 fork 自 [drdon1234/astrbot_plugin_img_rev_searcher](https://github.com/drdon1234/astrbot_plugin_img_rev_searcher)（上游已停止维护），在其基础上新增 WebUI 管理面板、LLM 自然语言搜图工具、引擎别名等功能并持续修复。
  - 安装方式中的仓库地址改为 `https://github.com/hans2332/astrbot_plugin_img_rev_searcher`。
  - 章节顺序：✨ 功能亮点 → 🛠 安装 → 🚀 三种使用方式（关键词流程 / 自然语言 LLM 工具 / 引用图片）→ 🔤 引擎别名对照表（s/a/b1/b2/c/e/g/t）→ 🔍 引擎对比表（加"需 Key/Cookie"列）→ 🖥 WebUI 管理面板（开启方法、端口、密码、安全建议、截图占位）→ ⚙️ 配置说明 → ❓ FAQ → 📜 更新日志 → 🙏 致谢。
  - **修正**：Google Cookie 配置项名称为 `default_cookies.google`（原文误写为 `google_lens`）；去掉"桌面端需安装 Chrome / selenium 镜像"等已不可用的自动获取说明，改为"自动获取暂不可用，请手动填写"。
  - FAQ 至少包含：SauceNAO Key 获取、E-Hentai Cookie 获取（可从 webui.py 教程搬运）、大陆网络需配置代理、搜图无结果怎么办、WebUI 打不开（检查 host/port/防火墙/密码为空）。

- [x] **6.2 拆分 API 文档**
  - README 中"📑 API 参数文档"整节移动到 `docs/engines.md`，README 只保留一行链接。

- [x] **6.3 新增 `CHANGELOG.md`**
  - 根据 `git log` 整理 3.5 / 3.6 / 3.7 的变更，并新增 3.8 条目汇总本清单完成的内容。

- [x] **6.4 更新 `metadata.yaml`**
  - `description` 改为："以图搜图找出处：8 引擎反搜 + LLM 自然语言调用 + WebUI 管理面板"。
  - 视 AstrBot 版本支持情况补充 `display_name: 以图搜图`。

### 发布收尾（已批准）

- [x] 统一 `metadata.yaml` 与 `main.py` 的 `@register` 版本为 3.8（对应 0.4）。
- [x] 在 `requirements.txt` 补充 Google Lens 使用的 `requests>=2.32.4,<3`。
- [x] SauceNAO API Key 的配置默认值清空，提示填入自己的 Key，并保留已有配置值的读取行为。

---

## 完成后自检清单

- [x] `python -m py_compile` 全部通过；`pytest -q` 通过；`ruff check` 无致命错误
- [ ] 在 AstrBot 中重载插件无报错，日志中无 Traceback
- [ ] 手测：`以图搜图` → 选 `s` → 发图 → 收到结果图 → 回复"是"收到文本
- [ ] 手测：`以图搜图 s` + 图片一次发送；引用图片 + `以图搜图 a`
- [ ] 手测：对机器人说"这张图出自哪里"（带图）→ LLM 工具返回多引擎结果
- [ ] 手测：WebUI 登录 → 修改超时与引擎开关 → 保存 → **不重载**即生效
- [ ] 手测：WebUI 输错密码 5 次被限流
- [x] `metadata.yaml` 与 `@register` 版本号均为 3.8
