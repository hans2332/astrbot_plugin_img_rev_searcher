# AstrBot 以图搜图

通过 8 个反向搜索引擎查找图片出处、原图和相关页面，支持关键词、自然语言和引用图片。

[![版本 3.8](https://img.shields.io/badge/version-3.8-4059ad)](CHANGELOG.md#38)
[![AGPL-3.0](https://img.shields.io/badge/license-AGPL--3.0-39745e)](LICENSE)
[![AstrBot 插件](https://img.shields.io/badge/AstrBot-plugin-6957a8)](https://github.com/AstrBotDevs/AstrBot)

本仓库是 `drdon1234/astrbot_plugin_img_rev_searcher` 的 fork。原仓库已停止维护，上游后续开发迁往另一仓库。本 fork 延续维护原项目，新增了 LLM 工具和 WebUI，并支持在面板中编辑引擎别名。 [上游仓库](https://github.com/drdon1234/astrbot_plugin_img_rev_searcher) · [上游后续项目](https://github.com/drdon1234/astrbot_plugin_image_search)

## ✨ 功能亮点

- **8 个搜图引擎**。支持图片、图片文件、图片链接及引用图片。会话按会话来源和用户隔离，图片下载有类型与大小限制。
- **自然语言搜图**。AstrBot 可调用 `multi_engine_image_search`，使用多个已启用的引擎并区分无匹配、超时和请求错误。
- **WebUI 管理面板**。保存常用设置后立即生效。教程随触发词、引擎别名和 Google Lens 开关更新。SauceNAO Key 和 Cookie 字段只写不读，也可上传图片测试已启用的引擎。
- **Google Lens 兼容**。本 fork 补齐了缺失的 `google_config` 和 `google_cookie_getter` 模块。前者处理 Cookie 配置，后者保留自动获取接口的占位实现。请手动配置 Cookie。
- **3.8 改进摘要**。统一了引擎元数据和依赖，修复会话、图片提取、错误提示和超时处理，加固并更新 WebUI，加入离线单测与 CI，同时改进机器人介绍图、结果图和错误图。 [详细更新日志](CHANGELOG.md#38)

## 🛠 安装

1. 在 AstrBot WebUI 打开 **插件管理** → **安装插件**，粘贴本 fork 的地址。

   ```text
   https://github.com/hans2332/astrbot_plugin_img_rev_searcher
   ```

2. 如果使用插件市场，搜索 `astrbot_plugin_img_rev_searcher`，安装前核对来源是否为本仓库。
3. 如果手动安装或 AstrBot 提示缺少依赖，在 AstrBot 使用的 Python 环境中安装依赖。

   ```bash
   python -m pip install -r requirements.txt
   ```

## 🚀 三种使用方式

以下使用默认触发词 `以图搜图`，以及 SauceNAO 别名 `s` 和 AnimeTrace 别名 `a`。修改配置后，请使用实际配置的触发词和别名。

### 关键词流程

- 发送 `以图搜图`，按提示回复引擎 ID 或别名，并发送图片或图片链接。引擎和图片可以分开发送。
- 也可以发送 `以图搜图 s` 并附图，或直接发送 `以图搜图 s <图片链接>`。
- 插件发送结果图后，回复「是」可获取文本结果。开启自动发送文本结果后，这一步会自动完成。
- GIF 用第一帧搜图。图片文件或引用消息能否被识别，取决于平台适配器能否提供图片地址或引用内容。

### 自然语言 LLM 工具

启用插件的 `enable_llm_tool`，并确保 AstrBot 的对话模型能调用工具。附图发送「这张图出自哪里」或「帮我找一下这张图的原图」，模型可调用 `multi_engine_image_search`。

### 引用图片

引用一条带图片的消息，再发送 `以图搜图 a`。若当前平台的引用消息没有附带图片内容，可以直接重发图片。

<details>
<summary>查看搜图流程截图</summary>

**触发搜索流程**

<img src="https://github.com/user-attachments/assets/e06a19ab-cd83-4621-95fe-65916a13b37b" alt="1" width="40%"><br><br>

**收到结果图**

<img src="https://github.com/user-attachments/assets/56404911-d129-4ebe-ae25-6bddc1e4b26d" alt="2" width="40%"><br><br>

**选择是否需要文本结果**

<img src="https://github.com/user-attachments/assets/2677d9d0-7908-4b6c-ba3c-cede100b4192" alt="3" width="40%"><br><br>

**收到文本结果**

<img src="https://github.com/user-attachments/assets/92e3012a-b9c7-4f5b-8e52-80b5791acb66" alt="4" width="40%">

</details>

## 🔤 默认引擎别名

| 别名 | 引擎 ID | 引擎 |
| --- | --- | --- |
| `s` | `saucenao` | SauceNAO |
| `a` | `animetrace` | AnimeTrace |
| `b1` | `baidu` | 百度识图 |
| `b2` | `bing` | 必应识图 |
| `c` | `copyseeker` | Copyseeker |
| `e` | `ehentai` | E-Hentai |
| `g` | `google` | Google Lens |
| `t` | `tineye` | TinEye |

在 `keyword.engine_keywords` 或插件 WebUI 修改别名。别名留空时可使用引擎 ID。Copyseeker 在新配置中默认关闭。

## 🔍 引擎对比

大陆直连为插件的引擎标记，实际可用性取决于 AstrBot 所在网络。

| 引擎 | 用途 | 大陆直连 | 需 Key/Cookie |
| --- | --- | --- | --- |
| [AnimeTrace](https://www.animetrace.com/) | 动画或游戏截图识别角色 | 是 | 无 |
| [百度识图](https://graph.baidu.com/) | 通用识图 | 是 | 无 |
| [必应识图](https://www.bing.com/images/search) | 通用识图 | 视网络而定 | 无 |
| [Copyseeker](https://copyseeker.net/) | 查找相同图片 | 视网络而定 | 无 |
| [E-Hentai](https://e-hentai.org/) | 查找图库出处 | 视网络而定 | E-Hentai 可选 Cookie，ExHentai 需有效 Cookie |
| [Google Lens](https://lens.google.com/) | 通用识图 | 视网络而定 | 手动填写 Cookie |
| [SauceNAO](https://saucenao.com/) | 插画、Pixiv 出处查询 | 是 | 需自备 API Key |
| [TinEye](https://tineye.com/search/) | 查找相同图片、最早出处 | 视网络而定 | 无 |

## 🖥 WebUI 管理面板

1. 在 AstrBot WebUI 的插件配置中开启 `web_admin.enabled`，并为 `web_admin.password` 设置独立的管理密码。
2. 按 AstrBot 的提示载入插件。默认在 AstrBot 所在机器访问 `http://127.0.0.1:4102`，监听地址和端口可通过 `web_admin.host` 与 `web_admin.port` 配置。
3. 登录后可保存代理、超时、引擎开关、别名和凭证，修改立即生效。页面根据已保存配置显示教程，并可上传图片测试已启用的引擎。

SauceNAO Key、E-Hentai Cookie 和 Google Cookie 均为只写字段。留空会保留现有值，页面只显示是否已设置。测试页显示引擎的成功或失败状态、耗时和简短摘要。

建议保留默认的本机监听地址，远程使用端口转发。需要绑定局域网地址时，使用防火墙限制访问范围。

WebUI 截图将在真机验收后补充。

## ⚙️ 配置说明

在 AstrBot WebUI 打开 **插件管理** → **操作** → **插件配置**。插件自带的 WebUI 也可编辑常用设置。

| 配置项 | 用途 |
| --- | --- |
| `keyword.trigger_keywords` | 触发词列表，默认 `以图搜图`。消息以任一触发词开头即可启动搜图。 |
| `keyword.engine_keywords` | 按引擎 ID 配置别名。 |
| `available_apis` | 控制各引擎是否启用。 |
| `default_params.saucenao.api_key` | 填写你自己的 SauceNAO API Key。新安装的默认值为空。 |
| `default_cookies.ehentai` | E-Hentai 或 ExHentai Cookie。 |
| `default_cookies.google` | Google Lens Cookie。自动获取暂不可用，请手动填写。 |
| `proxies` | 引擎请求使用的代理，例如 `http://127.0.0.1:7890`。 |
| `timeout_settings` | 等待搜索参数和等待文本确认的超时，分别默认 30 秒。 |
| `enable_llm_tool` | 控制自然语言搜图工具是否启用。 |
| `auto_send_text_results` | 搜图完成后是否自动附发文本结果。 |

各引擎的完整请求参数见 [API 参数文档](docs/engines.md)。

## ❓ 常见问题

### SauceNAO API Key 怎么获取？

注册并登录 SauceNAO，打开 **Account → API**，复制自己的 Key，填入 `default_params.saucenao.api_key` 或插件 WebUI 的 **SauceNAO 参数 → API Key**。 [SauceNAO](https://saucenao.com/)

### E-Hentai Cookie 怎么获取？

登录 E-Hentai，打开浏览器开发者工具的 **应用 → Cookie**，找到对应站点下的 `ipb_member_id`、`ipb_pass_hash` 和 `igneous`。在插件 WebUI 的 **E-Hentai Cookie** 区域分别粘贴三个值，保存时会自动拼接。更新时前两项必填，使用 ExHentai 时也需填写 `igneous`。 [E-Hentai](https://e-hentai.org/)

直接编辑配置文件时，将完整 Cookie 填入 `default_cookies.ehentai`。

```text
ipb_member_id=你的值; ipb_pass_hash=你的值; igneous=你的值
```

Cookie 等同于登录凭证，请仅保存在自己的插件配置中。ExHentai 还要求账户和网络满足站点的访问条件。

### Google Lens Cookie 怎么填写？

在浏览器无痕窗口打开 Google Lens，完成一次搜图后，从开发者工具的 **网络** 面板复制相关请求的完整 `Cookie` 请求头，填入 `default_cookies.google`。失效后重新获取。 [Google Lens](https://lens.google.com/)

### 在中国大陆使用需要代理吗？

先尝试标记为大陆直连的引擎。其他引擎若连接失败或超时，请在 `proxies` 中配置 AstrBot 容器或宿主机能访问的代理，再用 WebUI 测试。

### 搜图没有结果怎么办？

换一张清晰、少裁切的图片，或试试适合该图类型的其他引擎。使用 SauceNAO 或 Google Lens 时，核对 Key 或 Cookie 是否仍有效。若 WebUI 测试显示请求超时，检查网络和代理。

### WebUI 打不开怎么办？

检查 `web_admin.enabled`、密码是否为空、监听地址和端口是否正确，以及防火墙或端口转发是否放行。使用默认的 `127.0.0.1` 时，请从 AstrBot 所在机器访问，或先建立端口转发。

## 📜 更新日志

当前版本为 **3.8**。 [完整更新日志](CHANGELOG.md)

## 🙏 致谢

- 原插件由 drdon1234 开发，反搜核心基于 kitUIN 的 PicImageSearch。 [原插件](https://github.com/drdon1234/astrbot_plugin_img_rev_searcher) · [PicImageSearch](https://github.com/kitUIN/PicImageSearch)
- 机器人图片使用 Noto Sans SC 的 Regular、Bold 字形子集。字体版权归 Adobe（2014–2021），按 SIL Open Font License 1.1 分发。 [字体来源](https://github.com/google/fonts/tree/5026800714d07231937d92eb4cceabf06e05d74e/ofl/notosanssc) · [随附许可](ImgRevSearcher/resource/font/OFL-NotoSansSC.txt)
