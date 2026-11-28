# 更新日志

## 3.8

- **引擎与依赖**。集中维护八个引擎的元数据和默认触发词，补齐 WebUI 与 Google Lens 的运行依赖，统一版本号。新安装的 SauceNAO API Key 默认留空。
- **机器人搜索**。按会话和用户隔离状态，支持带查询参数的图片链接、引用图片和图片文件。图片下载校验内容类型和大小，搜索失败有明确提示。LLM 工具区分无匹配、单引擎超时和请求错误。
- **WebUI 配置与安全**。优先使用 AstrBot 的保存接口，保存后热更新运行参数。增加登录限流、会话过期和 JSON 类型校验，默认只监听本机。引擎别名和教程使用实际配置。
- **WebUI 界面**。新增深色模式、移动端布局、保存状态提示、折叠教程和引擎连通性测试。测试结果显示状态、耗时及简短摘要。
- **代码与验收**。抽取文本结果发送、引擎解析和图片渲染逻辑。加入离线 pytest，在 Python 3.12 上运行语法检查和单测。
- **机器人图片与提示**。引擎介绍图改为 PNG 卡片并按配置缓存。结果图和错误图统一配色，使用 Noto Sans SC 字体子集。错误图保留原文的前两行，并建议其他已启用的引擎。聊天和图片中的示例跟随配置。
- **文档**。重写使用说明，将既有 API 参数文档移入 `docs/engines.md`，并记录字体的 OFL 许可。

## 3.7

- 更新 WebUI 样式，并新增搜图流程、引擎别名、SauceNAO Key 和 E-Hentai Cookie 的使用教程。 [提交](https://github.com/hans2332/astrbot_plugin_img_rev_searcher/commit/55af5ac)

## 3.6

- 新增插件内嵌 WebUI，支持密码登录和通过表单保存常用设置。 [提交](https://github.com/hans2332/astrbot_plugin_img_rev_searcher/commit/e41ca0b)
- WebUI 增加 E-Hentai 和 Google Lens 的 Cookie 字段，留空时保留原值，界面仅显示设置状态。 [提交](https://github.com/hans2332/astrbot_plugin_img_rev_searcher/commit/4015569)

## 3.5

- 新增可配置的 `multi_engine_image_search` 工具，允许 AstrBot 通过自然语言发起多引擎搜图。 [提交](https://github.com/hans2332/astrbot_plugin_img_rev_searcher/commit/de28b1c)
- 补齐缺失的 `google_config` 和 `google_cookie_getter` 模块以恢复导入。后者是自动获取 Cookie 接口的占位实现。 [提交](https://github.com/hans2332/astrbot_plugin_img_rev_searcher/commit/8c67247)
