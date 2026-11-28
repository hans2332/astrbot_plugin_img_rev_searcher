"""插件图形管理界面（WebUI）。

fork 新增模块。仿照 astrbot_plugin_proactive_chat 的 web_admin 模式：
插件进程内嵌一个 aiohttp 服务，提供带密码登录的参数表单页，
可修改常用配置，保存后立即生效。

配置（_conf_schema.json 的 web_admin 分组）：
    enabled: 是否启用（默认关）
    host:    监听地址（默认 127.0.0.1）
    port:    监听端口（默认 4102）
    password: 登录密码（为空时拒绝启动，避免裸奔）
"""
import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import time
from pathlib import Path

from aiohttp import BodyPartReader, web
from PIL import Image

try:
    from astrbot.api import logger
except Exception:  # pragma: no cover - 独立测试时无 AstrBot 环境
    import logging

    logger = logging.getLogger("img_rev_searcher_webui")

try:
    from .constants import ALL_ENGINES, DEFAULT_TRIGGER_KEYWORDS, ENGINES
except ImportError:  # pragma: no cover - 独立测试时作为顶层模块导入
    from constants import ALL_ENGINES, DEFAULT_TRIGGER_KEYWORDS, ENGINES

CONFIG_FILENAME = "astrbot_plugin_img_rev_searcher_config.json"
LOGIN_FAILURE_WINDOW = 10 * 60
LOGIN_FAILURE_LIMIT = 5
SESSION_MAX_AGE = 7 * 24 * 3600
TEST_UPLOAD_LIMIT = 20 * 1024 * 1024
TEST_ENGINE_TIMEOUT = 25
TEST_TITLE_LIMIT = 80
TEST_TITLE_PATTERN = re.compile(r"^(?:标题|作品名)\s*[:：]\s*(.+)$")
TEST_TITLE_LINK = re.compile(
    r"[a-z][a-z0-9+.-]*://|//\S|\b(?:data|javascript|mailto):|\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b",
    re.IGNORECASE,
)


def config_file_path() -> Path:
    """由本文件位置反推 AstrBot 的插件配置文件路径。

    结构: <data>/plugins/astrbot_plugin_img_rev_searcher/webui.py
          <data>/config/astrbot_plugin_img_rev_searcher_config.json
    """
    data_dir = Path(__file__).resolve().parent.parent.parent
    return data_dir / "config" / CONFIG_FILENAME


def summarize_test_result(result: str, private_values: set[str]) -> str:
    """取首条结果的标题，排除链接和凭证。"""
    first_result = False
    for line in result.splitlines():
        line = line.strip()
        if line.startswith("结果 #"):
            if first_result:
                break
            first_result = True
        elif first_result and line == "-" * 50:
            break
        match = TEST_TITLE_PATTERN.match(line)
        if match:
            title = " ".join(match.group(1).split())
            if title and title.lower() != "none" and not TEST_TITLE_LINK.search(title) and not any(
                value in title for value in private_values
            ):
                return title if len(title) <= TEST_TITLE_LIMIT else f"{title[:TEST_TITLE_LIMIT - 1]}…"
            break
    return "已返回匹配结果"


DARK_TOKENS = """
  color-scheme: dark;
  --bg: #141321;
  --card: #201e2e;
  --text: #f4f1fc;
  --muted: #b9b3cb;
  --border: #3a354e;
  --primary: #b9a1ff;
  --primary-solid: #7654d4;
  --primary-soft: #302545;
  --ok: #77d6aa;
  --bad: #ff9ba7;
  --input: #1a1828;
  --glow: #29213e;
  --switch-off: #6b637d;
  --shadow: 0 16px 44px #0003;
"""

THEME_CSS = """
:root {
  color-scheme: light;
  --bg: #f6f4fa;
  --card: #fff;
  --text: #231b35;
  --muted: #625a74;
  --border: #e5dfef;
  --primary: #6140ba;
  --primary-solid: #6442bf;
  --primary-soft: #eee8fb;
  --ok: #13734b;
  --bad: #b02742;
  --input: #fbfafd;
  --glow: #eae2fc;
  --switch-off: #867c98;
  --shadow: 0 16px 44px #3823640d;
}
:root[data-theme="dark"] { __DARK_TOKENS__ }
@media (prefers-color-scheme: dark) {
  :root:not([data-theme]) { __DARK_TOKENS__ }
}
* { box-sizing: border-box }
[hidden] { display: none !important }
body {
  margin: 0;
  background: radial-gradient(ellipse at top left, var(--glow), transparent 38rem), var(--bg);
  color: var(--text);
  font-family: system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
  font-size: 14px;
  line-height: 1.55;
}
h1, h2 { line-height: 1.2; letter-spacing: -.02em }
a { color: var(--primary); text-decoration: none }
a:hover { text-decoration: underline }
button, input, textarea { font: inherit }
button {
  border: 1px solid transparent;
  border-radius: 10px;
  padding: 9px 15px;
  background: var(--primary-solid);
  color: #fff;
  font-weight: 650;
  cursor: pointer;
}
button:hover:not(:disabled) { filter: brightness(1.1) }
button:disabled { cursor: default; opacity: .55 }
button.secondary { background: var(--card); color: var(--primary); border-color: var(--border) }
.icon-button {
  display: grid;
  place-items: center;
  min-width: 40px;
  min-height: 40px;
  padding: 6px;
  font-size: 18px;
}
:focus-visible { outline: 2px solid var(--primary); outline-offset: 3px }
input:not([type=checkbox]), textarea {
  min-width: 0;
  max-width: 100%;
  border: 1px solid var(--border);
  border-radius: 9px;
  padding: 8px 10px;
  background: var(--input);
  color: var(--text);
}
input::placeholder, textarea::placeholder { color: var(--muted); opacity: 1 }
.brand-mark {
  display: grid;
  place-items: center;
  width: 44px;
  height: 44px;
  flex: none;
  border-radius: 13px;
  background: var(--primary-soft);
  color: var(--primary);
}
.brand-mark svg { width: 24px; height: 24px }
.card {
  border: 1px solid var(--border);
  border-radius: 16px;
  padding: 22px;
  background: var(--card);
  box-shadow: var(--shadow);
}
.hint, .sub { color: var(--muted); font-size: 13px }
.ok { color: var(--ok) }
.bad { color: var(--bad) }
""".replace("__DARK_TOKENS__", DARK_TOKENS)

THEME_SCRIPT = """
(() => {
  const root = document.documentElement;
  const system = window.matchMedia("(prefers-color-scheme: dark)");
  const key = "irs-theme";
  try {
    const stored = localStorage.getItem(key);
    if(stored === "light" || stored === "dark") root.dataset.theme = stored;
  } catch {}
  document.addEventListener("DOMContentLoaded", () => {
    const toggle = document.getElementById("theme_toggle");
    const isDark = () => (root.dataset.theme || (system.matches ? "dark" : "light")) === "dark";
    const updateToggle = () => {
      const label = isDark() ? "切换为浅色模式" : "切换为深色模式";
      toggle.setAttribute("aria-label", label);
      toggle.title = label;
    };
    toggle.addEventListener("click", () => {
      const theme = isDark() ? "light" : "dark";
      root.dataset.theme = theme;
      try { localStorage.setItem(key, theme); } catch {}
      updateToggle();
    });
    system.addEventListener("change", updateToggle);
    updateToggle();
  });
})();
"""

BRAND_ICON = """<span class="brand-mark" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="10.5" cy="10.5" r="5.75"/><path d="m15 15 4.5 4.5M8.2 10.5h4.6m-2.3-2.3v4.6"/></svg></span>"""
THEME_BUTTON = """<button type="button" class="secondary icon-button" id="theme_toggle" aria-label="切换配色">🌓</button>"""


LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>搜图插件管理 · 登录</title>
<script>__THEME_SCRIPT__</script>
<style>
__THEME_CSS__
body { display: grid; place-items: center; min-height: 100vh; padding: 76px 16px 35px }
.login-theme { position: absolute; top: 18px; right: 18px }
.login-card { width: min(100%, 410px); padding: clamp(22px, 6vw, 34px) }
.login-card .brand-mark { width: 50px; height: 50px; margin-bottom: 14px }
.login-card h1 { margin: 0 0 6px; font-size: 25px }
.login-card .sub { margin: 0 0 22px; overflow-wrap: anywhere }
.login-card label { display: block; margin-bottom: 6px; font-weight: 650 }
.password-field { display: flex; gap: 7px; margin-bottom: 15px }
.password-field input { flex: 1 }
.password-field button { flex: none }
.login-submit { width: 100% }
.login-card .err { color: var(--bad); margin: 12px 0 0 }
.login-card .err:empty { display: none }
.login-card:has(.err:not(:empty)) { animation: login-shake .26s ease-out }
@keyframes login-shake {
  25% { transform: translateX(-4px) }
  50% { transform: translateX(4px) }
  75% { transform: translateX(-2px) }
}
@media (prefers-reduced-motion: reduce) { .login-card:has(.err:not(:empty)) { animation: none } }
</style></head><body>
<div class="login-theme">__THEME_BUTTON__</div>
<main class="card login-card">
  __BRAND_ICON__
  <h1>搜图插件管理</h1>
  <p class="sub">astrbot_plugin_img_rev_searcher</p>
  <form method="post" action="/login">
    <label for="login_password">管理密码</label>
    <div class="password-field">
      <input type="password" id="login_password" name="password" autocomplete="current-password" autofocus>
      <button class="secondary" id="show_password" type="button" aria-controls="login_password">显示密码</button>
    </div>
    <button class="login-submit" type="submit">登录</button>
    <p class="err" role="alert">__ERR__</p>
  </form>
</main>
<script>
const password = document.getElementById("login_password");
const showPassword = document.getElementById("show_password");
showPassword.addEventListener("click", () => {
  const show = password.type === "password";
  password.type = show ? "text" : "password";
  showPassword.textContent = show ? "隐藏密码" : "显示密码";
});
</script>
</body></html>""".replace(
    "__THEME_CSS__", THEME_CSS
).replace("__THEME_SCRIPT__", THEME_SCRIPT).replace(
    "__BRAND_ICON__", BRAND_ICON
).replace("__THEME_BUTTON__", THEME_BUTTON)


ADMIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>搜图插件管理</title>
<script>__THEME_SCRIPT__</script>
<style>
__THEME_CSS__
.wrap { width: min(1080px, 100% - 44px); margin: 0 auto; padding: 32px 0 14px }
.top { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 23px }
.brand { display: flex; align-items: center; gap: 12px; min-width: 0 }
.brand h1 { margin: 0; font-size: clamp(22px, 4vw, 30px) }
.brand .sub { margin-top: 5px; font-size: 12px; overflow-wrap: anywhere }
.top-actions { display: flex; align-items: center; gap: 12px; flex: none }
.top-actions a { padding: 7px 0; border-radius: 4px }
.card { margin-bottom: 14px }
.card h2 { margin: 0 0 13px; font-size: 17px }
.row { display: flex; align-items: center; justify-content: space-between; gap: 13px; padding: 10px 0; border-top: 1px solid var(--border) }
.row:first-of-type { border-top: 0 }
.row:last-child { padding-bottom: 0 }
.row label { flex: 1; min-width: 0 }
.row .hint { display: block; margin-top: 2px }
.row input:not([type=checkbox]) { width: min(190px, 42%) }
.cookie-fields { min-width: 0; margin: 0 0 12px; padding: 0; border: 0 }
.cookie-fields legend { padding: 0 }
.cookie-fields .hint { margin: 2px 0 6px }
.cookie-part { display: grid; grid-template-columns: minmax(0, 1fr) min(190px, 56%); align-items: center; gap: 10px; margin-top: 8px }
.cookie-part label { overflow-wrap: anywhere }
.cookie-fields + .row { border-top: 1px solid var(--border) }
input[type=checkbox] {
  appearance: none;
  display: inline-block;
  position: relative;
  flex: none;
  width: 40px;
  height: 23px;
  margin: 0;
  border: 1px solid transparent;
  border-radius: 999px;
  background: var(--switch-off);
  cursor: pointer;
  transition: background .18s ease;
}
input[type=checkbox]::before {
  content: "";
  position: absolute;
  top: 3px;
  left: 3px;
  width: 15px;
  height: 15px;
  border-radius: 50%;
  background: #fff;
  box-shadow: 0 1px 3px #0004;
  transition: transform .18s ease;
}
input[type=checkbox]:checked { background: var(--primary-solid) }
input[type=checkbox]:checked::before { transform: translateX(17px) }
@media (prefers-reduced-motion: reduce) {
  input[type=checkbox], input[type=checkbox]::before { transition: none }
}
.engine-grid, .settings-columns { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px }
.engine-card {
  display: flex;
  flex-direction: column;
  padding: 14px 16px;
  border: 1px solid var(--border);
  border-radius: 12px;
  background: var(--input);
}
.engine-card.is-off { opacity: .68 }
.engine-card:focus-within { opacity: 1 }
.engine-heading { display: flex; justify-content: space-between; align-items: center; gap: 12px }
.engine-heading h3 { margin: 0; font-size: 15px }
.engine-desc { margin: 4px 0 8px }
.engine-tags { margin-bottom: 8px }
.engine-alias { display: flex; margin-top: auto; align-items: center; gap: 10px; color: var(--muted); font-size: 13px }
.engine-alias input { width: min(165px, 80%); padding: 5px 8px }
textarea { width: 100%; min-height: 72px; resize: vertical }
.field-hint { margin: 4px 0 0 }
#settings { min-width: 0; margin: 0; padding: 0; border: 0 }
.save-bar {
  position: sticky;
  bottom: 0;
  z-index: 1;
  display: flex;
  justify-content: flex-end;
  align-items: center;
  gap: 12px;
  min-height: 63px;
  padding: 8px 12px max(8px, env(safe-area-inset-bottom));
  border: 1px solid var(--border);
  border-radius: 13px;
  background: var(--card);
  background: color-mix(in srgb, var(--card) 82%, transparent);
  backdrop-filter: blur(8px);
  box-shadow: var(--shadow);
}
#save[data-dirty] { box-shadow: 0 0 0 3px var(--primary-soft) }
.toast {
  position: fixed;
  z-index: 2;
  top: 16px;
  right: 16px;
  max-width: min(380px, 100% - 32px);
  padding: 12px 16px;
  border: 1px solid var(--border);
  border-left: 3px solid currentColor;
  border-radius: 10px;
  background: var(--card);
  box-shadow: var(--shadow);
}
.test-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: center }
.test-form input[type=file] { flex: 1; min-width: min(100%, 230px) }
.test-form input::file-selector-button {
  margin-right: 10px;
  padding: 4px 8px;
  border: 0;
  border-radius: 5px;
  background: var(--primary-soft);
  color: var(--primary);
  font: inherit;
  cursor: pointer;
}
.test-message { margin: 8px 0 0 }
.result-scroll { overflow-x: auto }
.test-results { width: 100%; margin-top: 10px; border-collapse: collapse; text-align: left }
.test-results th, .test-results td { padding: 9px 8px; border-bottom: 1px solid var(--border) }
.test-results th { color: var(--muted); font-size: 12px; white-space: nowrap }
.test-results td { overflow-wrap: anywhere }
.test-results td:nth-child(2), .test-results td:nth-child(3) { white-space: nowrap }
.test-results tr:last-child td { border-bottom: 0 }
.t details { border-top: 1px solid var(--border); padding: 9px 0 }
.t details:last-child { padding-bottom: 0 }
.t summary { display: flex; align-items: center; justify-content: space-between; font-weight: 650; cursor: pointer; list-style: none }
.t summary::-webkit-details-marker { display: none }
.t summary::after { content: ""; width: 7px; height: 7px; margin-right: 4px; border: solid var(--muted); border-width: 0 1.5px 1.5px 0; transform: rotate(45deg) }
.t details[open] summary { margin-bottom: 7px }
.t details[open] summary::after { transform: rotate(225deg) }
.t p, .t li { color: var(--muted); line-height: 1.7 }
.t ol, .t ul { padding-left: 22px; margin: 4px 0 }
.t code { background: var(--primary-soft); padding: 2px 5px; border-radius: 4px; color: var(--text); overflow-wrap: anywhere }
.chip {
  display: inline-block;
  padding: 2px 8px;
  margin: 2px 4px 2px 0;
  border-radius: 6px;
  background: var(--primary-soft);
  color: var(--primary);
  font-size: 11px;
  font-weight: 650;
}
@media (max-width: 580px) {
  .wrap { width: calc(100% - 24px); padding-top: 18px }
  .card { padding: 16px }
  .top { gap: 10px; margin-bottom: 16px }
  .top-actions { gap: 8px; font-size: 12px }
  .brand .sub { font-size: 11px }
}
@media (max-width: 680px) {
  .engine-grid, .settings-columns { grid-template-columns: minmax(0, 1fr) }
  .settings-columns { gap: 0 }
}
</style></head><body>
<div class="wrap">
<header class="top">
  <div class="brand">__BRAND_ICON__<div><h1>搜图插件管理</h1><div class="sub">astrbot_plugin_img_rev_searcher</div></div></div>
  <div class="top-actions">__THEME_BUTTON__<a href="/logout">退出登录</a></div>
</header>

<fieldset id="settings" disabled aria-label="搜图插件设置">
<section class="card"><h2>搜索引擎</h2><div class="engine-grid" id="engines"></div></section>

<div class="settings-columns">
<div>
<div class="card"><h2>通用</h2>
<div class="row"><label for="proxies">代理服务器地址<span class="hint">如 http://mihomo:7890，留空直连</span></label><input type="text" id="proxies"></div>
<div class="row"><label for="auto_send_text_results">自动发送文本结果<span class="hint">搜完直接发带链接的文本结果，不再询问</span></label><input type="checkbox" id="auto_send_text_results"></div>
<div class="row"><label for="enable_llm_tool">启用 LLM 工具<span class="hint">主模型可自然语言调用搜图（multi_engine_image_search）</span></label><input type="checkbox" id="enable_llm_tool"></div>
<div class="row"><label for="search_params_timeout">等待搜索参数超时（秒）</label><input type="number" id="search_params_timeout" min="5" max="600"></div>
<div class="row"><label for="text_confirm_timeout">等待文本确认超时（秒）</label><input type="number" id="text_confirm_timeout" min="5" max="600"></div>
</div>

<div class="card"><h2 id="trigger_heading">触发关键词</h2>
<textarea id="trigger_keywords" aria-labelledby="trigger_heading"></textarea>
<div class="hint field-hint">一行一个。消息以任一关键词开头即触发搜图流程。</div>
</div>
</div>

<div>
<div class="card"><h2>SauceNAO 参数</h2>
<div class="row"><label for="saucenao_api_key">API Key<span class="hint" id="key_state"></span></label><input type="password" id="saucenao_api_key" placeholder="留空 = 不修改"></div>
<div class="row"><label for="saucenao_hide">隐藏评级（hide）<span class="hint">0 不隐藏 / 1 隐藏已确认 / 2 隐藏疑似 / 3 全部隐藏</span></label><input type="number" id="saucenao_hide" min="0" max="3"></div>
<div class="row"><label for="saucenao_numres">返回结果数（numres）</label><input type="number" id="saucenao_numres" min="1" max="20"></div>
<div class="row"><label for="saucenao_minsim">最低相似度（minsim）</label><input type="number" id="saucenao_minsim" min="0" max="100"></div>
</div>

<div class="card"><h2>引擎 Cookie（只写不读）</h2>
<fieldset class="cookie-fields" id="ehentai_cookie_fields" aria-describedby="ehentai_cookie_state ehentai_cookie_hint">
  <legend>E-Hentai Cookie</legend>
  <p class="hint" id="ehentai_cookie_state"></p>
  <p class="hint" id="ehentai_cookie_hint">只粘贴字段的值，保存时会自动拼接并替换整组 Cookie。三个字段都留空时保留原值。</p>
  <div class="cookie-part"><label for="ehentai_member_id">ipb_member_id</label><input type="password" id="ehentai_member_id" data-cookie-part="ipb_member_id" placeholder="更新时必填" autocomplete="off"></div>
  <div class="cookie-part"><label for="ehentai_pass_hash">ipb_pass_hash</label><input type="password" id="ehentai_pass_hash" data-cookie-part="ipb_pass_hash" placeholder="更新时必填" autocomplete="off"></div>
  <div class="cookie-part"><label for="ehentai_igneous">igneous</label><input type="password" id="ehentai_igneous" data-cookie-part="igneous" placeholder="ExHentai 需填写" autocomplete="off"></div>
</fieldset>
<div class="row"><label for="google_cookie">Google Cookie<span class="hint" id="google_cookie_state"></span><span class="hint">Google Lens 用；无痕模式 Cookie 有效期约 1 天。引擎当前关闭时填了暂不生效</span></label><input type="password" id="google_cookie" placeholder="留空 = 不修改"></div>
</div>

<div class="card"><h2>Google Lens</h2>
<div class="row"><label for="auto_google_cookie_enabled">自动获取 Cookie<span class="hint">需要容器外浏览器服务配合，一般关闭；手动填 Cookie 不受影响</span></label><input type="checkbox" id="auto_google_cookie_enabled"></div>
</div>
</div>
</div>
</fieldset>

<section class="card" aria-labelledby="test_heading">
  <h2 id="test_heading">引擎连通性测试</h2>
  <p class="hint">使用已保存的设置测试当前启用的引擎。</p>
  <form class="test-form" id="test_form">
    <input type="file" id="test_image" name="image" accept="image/*" aria-label="选择测试图片" required>
    <button type="submit" id="test_submit" class="secondary">开始测试</button>
  </form>
  <p class="hint test-message" id="test_message" role="status" hidden></p>
  <div class="result-scroll" id="test_results" hidden>
    <table class="test-results">
      <thead><tr><th scope="col">引擎</th><th scope="col">结果</th><th scope="col">耗时</th><th scope="col">摘要</th></tr></thead>
      <tbody id="test_rows"></tbody>
    </table>
  </div>
</section>

<div class="card t"><h2>使用教程</h2>
<details>
<summary>怎么让机器人搜图</summary>
<ol>
<li><b>关键词流程</b>：在聊天里发一张图片，并带上触发词<span id="trigger_tip"></span>；机器人会问你用哪个引擎，回复引擎 ID 或下面的别名即可。也可以先发引擎别名、再发图片，顺序反过来也行。</li>
<li><b>自然语言流程</b>：直接对机器人说「帮我找一下这张图的出处」并附上图片，它会自己调用搜图工具（需在本页开启「启用 LLM 工具」）。</li>
</ol>
<p>引擎别名对照：</p>
<p id="engine_aliases"></p>
</details>
<details>
<summary>SauceNAO 的 API Key 怎么拿</summary>
<ol>
<li>打开 <code>saucenao.com</code> 注册并登录账号；</li>
<li>进入账号的 API 页面（Account → API），复制那串 API Key；</li>
<li>填到本页上方「SauceNAO 参数 → API Key」，保存即可。免费账号有每日搜索次数上限，搜动漫图优先用它。</li>
</ol>
</details>
<details>
<summary>E-Hentai 的 Cookie 怎么拿</summary>
<ol>
<li>电脑浏览器登录 <code>e-hentai.org</code>；</li>
<li>按 <code>F12</code> 打开开发者工具 →「应用（Application）」→「Cookie」→ 选中 e-hentai.org；</li>
<li>把 <code>ipb_member_id</code>、<code>ipb_pass_hash</code> 和 <code>igneous</code> 的值分别粘贴到上方同名输入框，点「保存设置」即可。使用 ExHentai 时，三个值都要填。</li>
</ol>
<p>没有这组 Cookie 时 E-Hentai 只能搜到受限结果，ExHentai 则完全搜不了。Cookie 等于你的登录凭证，不要发给任何人；过期了重新复制一遍即可。</p>
</details>
<details>
<summary>Google Cookie 说明</summary>
<p>Google Lens 用的 Cookie 建议在浏览器无痕窗口里打开 google.com 后同样用 F12 复制整串，有效期约 1 天。<span id="google_tip"></span></p>
</details>
<details>
<summary>其他引擎为什么没有要填的</summary>
<p>AnimeTrace、百度、必应、TinEye、Copyseeker 在本插件里都是免凭证调用的，不需要 Key 也不需要 Cookie，开开关就能用——不是漏做了，是它们本来就没有。</p>
</details>
<details>
<summary>改完记得</summary>
<p>在本页点「保存设置」，新设置会立即生效。</p>
</details>
</div>

<footer class="save-bar">
  <span class="hint" id="save_status" aria-live="polite" hidden>有未保存的更改</span>
  <button id="save" type="button" class="secondary" disabled>保存设置</button>
</footer>
<div class="toast" id="save_toast" role="status" hidden></div>
</div>
<script>
const $ = id => document.getElementById(id);
const ENGINE_META = __ENGINES_META__;
const ENGINE_NAMES = Object.keys(ENGINE_META);
const ehentaiCookieInputs = Array.from($("ehentai_cookie_fields").querySelectorAll("input[data-cookie-part]"));
let savedBody = null;
let saving = false;
let toastTimer;
function buildEngines(){
  const box = $("engines");
  ENGINE_NAMES.forEach(name => {
    const meta = ENGINE_META[name];
    const card = document.createElement("article"); card.className = "engine-card";
    const heading = document.createElement("div"); heading.className = "engine-heading";
    const title = document.createElement("h3"); title.textContent = meta.label;
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.id = "engine_" + name;
    cb.setAttribute("aria-label", "启用 " + meta.label);
    const showState = () => card.classList.toggle("is-off", !cb.checked);
    cb.addEventListener("change", showState);
    heading.append(title, cb);
    const desc = document.createElement("p"); desc.className = "hint engine-desc"; desc.textContent = meta.desc;
    const tags = document.createElement("div"); tags.className = "engine-tags";
    [["anime", "二次元"], ["cn_direct", "大陆直连"], ["need_key", "需 Key"], ["need_cookie", "需 Cookie"]].forEach(([type, text]) => {
      if(!meta[type]) return;
      const tag = document.createElement("span"); tag.className = "chip"; tag.textContent = text;
      tags.appendChild(tag);
    });
    const lab = document.createElement("label"); lab.className = "engine-alias"; lab.textContent = "别名";
    const alias = document.createElement("input"); alias.type = "text"; alias.id = "alias_" + name;
    alias.placeholder = "留空使用引擎 ID";
    alias.setAttribute("aria-label", meta.label + " 的别名");
    lab.appendChild(alias);
    card.append(heading, desc);
    if(tags.childElementCount) card.appendChild(tags);
    card.appendChild(lab);
    box.appendChild(card);
  });
}
function renderTutorial(config){
  const triggers = config.keyword.trigger_keywords;
  $("trigger_tip").textContent = triggers.length ? "（如" + triggers.map(word => "「" + word + "」").join("、") + "）" : "（当前未配置）";
  const aliases = $("engine_aliases");
  aliases.replaceChildren();
  ENGINE_NAMES.forEach(name => {
    const alias = (config.keyword.engine_keywords[name] || "").trim();
    if(!alias || !config.available_apis[name]) return;
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.textContent = alias + " = " + ENGINE_META[name].label;
    aliases.appendChild(chip);
  });
  if(!aliases.childElementCount) aliases.textContent = "当前没有可用的引擎别名。";
  $("google_tip").textContent = config.available_apis.google ? "" : "当前已关闭 Google 引擎，这一栏可以先不填。";
}
async function load(){
  const r = await fetch("/api/config");
  if(r.status === 401){ location.href = "/"; return; }
  if(!r.ok) throw new Error("配置读取失败");
  const c = await r.json();
  $("proxies").value = c.proxies || "";
  $("auto_send_text_results").checked = !!c.auto_send_text_results;
  $("enable_llm_tool").checked = c.enable_llm_tool !== false;
  $("search_params_timeout").value = c.timeout_settings.search_params_timeout;
  $("text_confirm_timeout").value = c.timeout_settings.text_confirm_timeout;
  ENGINE_NAMES.forEach(n => {
    const checkbox = $("engine_" + n);
    checkbox.checked = c.available_apis[n] !== false;
    checkbox.closest(".engine-card").classList.toggle("is-off", !checkbox.checked);
    $("alias_" + n).value = c.keyword.engine_keywords[n] || "";
  });
  $("trigger_keywords").value = (c.keyword.trigger_keywords || []).join("\\n");
  $("key_state").textContent = c.saucenao.key_set ? "当前已设置，留空表示不修改" : "当前未设置";
  $("saucenao_hide").value = c.saucenao.hide;
  $("saucenao_numres").value = c.saucenao.numres;
  $("saucenao_minsim").value = c.saucenao.minsim;
  $("auto_google_cookie_enabled").checked = !!c.auto_google_cookie.enabled;
  $("ehentai_cookie_state").textContent = c.cookies.ehentai_set ? "当前已设置" : "当前未设置";
  $("google_cookie_state").textContent = c.cookies.google_set ? "当前已设置，留空表示不修改" : "当前未设置";
  renderTutorial(c);
  savedBody = JSON.stringify(configBody());
  $("settings").disabled = saving;
  updateSaveState();
}
function ehentaiCookieValues(){
  return ehentaiCookieInputs.map(input => input.value.trim());
}
function configBody(ehentaiValues = ehentaiCookieValues()){
  const ehentaiCookie = ehentaiCookieInputs
    .map((input, i) => ehentaiValues[i] ? input.dataset.cookiePart + "=" + ehentaiValues[i] : "")
    .filter(Boolean).join("; ");
  const body = {
    proxies: $("proxies").value.trim(),
    auto_send_text_results: $("auto_send_text_results").checked,
    enable_llm_tool: $("enable_llm_tool").checked,
    timeout_settings: {
      search_params_timeout: parseInt($("search_params_timeout").value, 10),
      text_confirm_timeout: parseInt($("text_confirm_timeout").value, 10)
    },
    available_apis: {},
    keyword: {
      trigger_keywords: $("trigger_keywords").value.split("\\n").map(s => s.trim()).filter(Boolean),
      engine_keywords: {}
    },
    saucenao: {
      api_key: $("saucenao_api_key").value,
      hide: parseInt($("saucenao_hide").value, 10),
      numres: parseInt($("saucenao_numres").value, 10),
      minsim: parseInt($("saucenao_minsim").value, 10)
    },
    auto_google_cookie: { enabled: $("auto_google_cookie_enabled").checked },
    cookies: {
      ehentai: ehentaiCookie,
      google: $("google_cookie").value
    }
  };
  ENGINE_NAMES.forEach(n => {
    body.available_apis[n] = $("engine_" + n).checked;
    body.keyword.engine_keywords[n] = $("alias_" + n).value;
  });
  return body;
}
function confirmUnsaved(event){
  event.preventDefault();
  event.returnValue = true;
}
function updateSaveState(){
  const dirty = savedBody !== null && JSON.stringify(configBody()) !== savedBody;
  const button = $("save");
  button.toggleAttribute("data-dirty", dirty);
  button.classList.toggle("secondary", !dirty);
  button.disabled = saving || savedBody === null;
  button.textContent = saving ? "保存中…" : "保存设置";
  $("save_status").hidden = !dirty;
  if(dirty) window.addEventListener("beforeunload", confirmUnsaved);
  else window.removeEventListener("beforeunload", confirmUnsaved);
}
function showSaveToast(message, ok){
  clearTimeout(toastTimer);
  const toast = $("save_toast");
  toast.className = "toast " + (ok ? "ok" : "bad");
  toast.textContent = message;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 3000);
}
$("save").onclick = async () => {
  const values = ehentaiCookieValues();
  if(values.some(Boolean) && (!values[0] || !values[1])){
    showSaveToast("更新 E-Hentai Cookie 时，请同时填写 ipb_member_id 和 ipb_pass_hash。", false);
    return;
  }
  if(values.some(value => /[;\\s]/.test(value))){
    showSaveToast("请在 E-Hentai Cookie 的输入框里分别粘贴字段的值。", false);
    return;
  }
  const body = JSON.stringify(configBody(values));
  saving = true;
  $("settings").disabled = true;
  updateSaveState();
  try {
    const r = await fetch("/api/config", {method: "POST", headers: {"Content-Type": "application/json"}, body});
    const d = await r.json().catch(() => ({}));
    if(!r.ok){ showSaveToast(d.error || ("保存失败（" + r.status + "）"), false); return; }
    $("saucenao_api_key").value = "";
    ehentaiCookieInputs.forEach(input => { input.value = ""; });
    $("google_cookie").value = "";
    savedBody = JSON.stringify(configBody());
    try {
      await load();
      showSaveToast(d.message || "已保存", true);
    } catch {
      showSaveToast("已保存，配置读取失败", false);
    }
  } catch {
    showSaveToast("保存失败，请重试", false);
  } finally {
    saving = false;
    $("settings").disabled = false;
    updateSaveState();
  }
};
$("test_form").onsubmit = async event => {
  event.preventDefault();
  const file = $("test_image").files[0];
  if(!file) return;
  const button = $("test_submit");
  const message = $("test_message");
  const table = $("test_results");
  const rows = $("test_rows");
  const body = new FormData();
  body.append("image", file);
  rows.replaceChildren();
  table.hidden = true;
  message.className = "hint test-message";
  message.textContent = "正在测试已启用的引擎…";
  message.hidden = false;
  button.disabled = true;
  try {
    const response = await fetch("/api/test", {method: "POST", body});
    const results = await response.json();
    if(!response.ok){
      message.classList.add("bad");
      message.textContent = results.error || "测试失败，请重试";
      return;
    }
    for(const [engine, result] of Object.entries(results)){
      const row = rows.insertRow();
      row.insertCell().textContent = ENGINE_META[engine]?.label || engine;
      const status = row.insertCell();
      status.className = result.ok ? "ok" : "bad";
      status.textContent = result.ok ? "✓ 成功" : "✗ 失败";
      row.insertCell().textContent = result.ms + " ms";
      row.insertCell().textContent = result.summary;
    }
    table.hidden = !rows.childElementCount;
    message.hidden = !table.hidden;
    if(!message.hidden) message.textContent = "当前没有可用的搜索引擎";
  } catch {
    message.classList.add("bad");
    message.textContent = "测试失败，请重试";
  } finally {
    button.disabled = false;
  }
};
buildEngines();
$("settings").addEventListener("input", updateSaveState);
$("settings").addEventListener("change", updateSaveState);
load().catch(() => showSaveToast("配置读取失败，请刷新页面", false));
</script>
</body></html>""".replace(
    "__THEME_CSS__", THEME_CSS
).replace("__THEME_SCRIPT__", THEME_SCRIPT).replace(
    "__BRAND_ICON__", BRAND_ICON
).replace("__THEME_BUTTON__", THEME_BUTTON)


class PluginWebUI:
    """插件内嵌管理页。持有插件实例引用，读写其 config 字典与配置文件。"""

    def __init__(self, plugin, web_admin_cfg: dict):
        self.plugin = plugin
        # 显式配置的空值仍沿用旧版行为，仅缺少 host 时使用新默认值。
        self.host = str(web_admin_cfg.get("host", "127.0.0.1") or "0.0.0.0")
        self.port = int(web_admin_cfg.get("port") or 4102)
        self.password = str(web_admin_cfg.get("password") or "")
        self._tokens = {}  # token -> 过期时间
        self._fail = {}  # IP -> (失败次数, 首次失败时间)
        self._runner = None
        self._site = None

    # ---------- 基础 ----------
    @property
    def config(self) -> dict:
        config = getattr(self.plugin, "config", None)
        return config if config is not None else {}

    def _authed(self, request) -> bool:
        token = request.cookies.get("irs_admin", "")
        expires_at = self._tokens.get(token)
        if expires_at is None:
            return False
        if expires_at <= time.monotonic():
            self._tokens.pop(token, None)
            return False
        return True

    def _public_config(self) -> dict:
        cfg = self.config
        sn = ((cfg.get("default_params") or {}).get("saucenao") or {})
        key = str(sn.get("api_key") or "")
        keyword = cfg.get("keyword") or {}
        aliases = keyword.get("engine_keywords") or {}
        triggers = getattr(self.plugin, "trigger_keywords", keyword.get("trigger_keywords") or DEFAULT_TRIGGER_KEYWORDS)
        return {
            "proxies": cfg.get("proxies") or "",
            "auto_send_text_results": bool(cfg.get("auto_send_text_results", False)),
            "enable_llm_tool": bool(cfg.get("enable_llm_tool", True)),
            "timeout_settings": {
                "search_params_timeout": (cfg.get("timeout_settings") or {}).get("search_params_timeout", 30),
                "text_confirm_timeout": (cfg.get("timeout_settings") or {}).get("text_confirm_timeout", 30),
            },
            "available_apis": {e: bool((cfg.get("available_apis") or {}).get(e, True)) for e in ALL_ENGINES},
            "keyword": {
                "trigger_keywords": list(triggers),
                "engine_keywords": {engine: aliases.get(engine) or "" for engine in ALL_ENGINES},
            },
            "saucenao": {
                "key_set": bool(key),
                "hide": sn.get("hide", 3),
                "numres": sn.get("numres", 5),
                "minsim": sn.get("minsim", 30),
            },
            "auto_google_cookie": {"enabled": bool((cfg.get("auto_google_cookie") or {}).get("enabled", False))},
            "cookies": {
                "ehentai_set": bool(((cfg.get("default_cookies") or {}).get("ehentai") or "")),
                "google_set": bool(((cfg.get("default_cookies") or {}).get("google") or "")),
            },
        }

    def _apply_update(self, data: dict) -> None:
        cfg = dict(self.config)

        for field in ("timeout_settings", "available_apis", "keyword", "saucenao", "auto_google_cookie", "cookies"):
            if data.get(field) is not None and not isinstance(data[field], dict):
                raise ValueError(f"{field} 必须是对象")

        def as_int(value, lo, hi, field):
            try:
                ivalue = int(value)
            except (TypeError, ValueError):
                raise ValueError(f"{field} 必须是整数")
            if not lo <= ivalue <= hi:
                raise ValueError(f"{field} 超出范围 {lo}-{hi}")
            return ivalue

        cfg["proxies"] = str(data.get("proxies") or "")
        cfg["auto_send_text_results"] = bool(data.get("auto_send_text_results"))
        cfg["enable_llm_tool"] = bool(data.get("enable_llm_tool"))

        timeouts = dict(cfg.get("timeout_settings") or {})
        incoming_timeouts = data.get("timeout_settings") or {}
        timeouts["search_params_timeout"] = as_int(incoming_timeouts.get("search_params_timeout"), 5, 600, "等待搜索参数超时")
        timeouts["text_confirm_timeout"] = as_int(incoming_timeouts.get("text_confirm_timeout"), 5, 600, "等待文本确认超时")
        cfg["timeout_settings"] = timeouts

        apis = dict(cfg.get("available_apis") or {})
        incoming_apis = data.get("available_apis") or {}
        for engine in ALL_ENGINES:
            if engine in incoming_apis:
                apis[engine] = bool(incoming_apis[engine])
        cfg["available_apis"] = apis

        keyword = dict(cfg.get("keyword") or {})
        incoming_keyword = data.get("keyword") or {}
        incoming_kw = incoming_keyword.get("trigger_keywords") or []
        if not isinstance(incoming_kw, list):
            raise ValueError("触发关键词必须是列表")
        words = [str(w).strip() for w in incoming_kw if str(w).strip()]
        if not words:
            raise ValueError("触发关键词至少保留一个")
        keyword["trigger_keywords"] = words
        if "engine_keywords" in incoming_keyword:
            incoming_aliases = incoming_keyword["engine_keywords"]
            if not isinstance(incoming_aliases, dict):
                raise ValueError("引擎别名必须按引擎 ID 配置")
            if any(engine not in ALL_ENGINES for engine in incoming_aliases):
                raise ValueError("引擎别名包含未知的引擎 ID")
            aliases = dict(keyword.get("engine_keywords") or {})
            aliases.update(incoming_aliases)
            engine_labels = {meta["label"].lower(): engine for engine, meta in ENGINES.items()}
            used_aliases = set()
            for engine in ALL_ENGINES:
                alias = aliases.get(engine)
                if alias is None or alias == "":
                    continue
                if not isinstance(alias, str):
                    raise ValueError(f"{engine} 的别名必须是文本")
                if any(character.isspace() for character in alias):
                    raise ValueError(f"{engine} 的别名不能含空格")
                normalized = alias.lower()
                if (
                    (normalized in ALL_ENGINES and normalized != engine)
                    or engine_labels.get(normalized, engine) != engine
                ):
                    raise ValueError(f"{engine} 的别名不能与其他引擎名称或 ID 冲突")
                if normalized in used_aliases:
                    raise ValueError("引擎别名不能重复")
                used_aliases.add(normalized)
            keyword["engine_keywords"] = aliases
        cfg["keyword"] = keyword

        default_params = dict(cfg.get("default_params") or {})
        saucenao = dict(default_params.get("saucenao") or {})
        incoming_sn = data.get("saucenao") or {}
        new_key = str(incoming_sn.get("api_key") or "")
        if new_key:
            saucenao["api_key"] = new_key
        saucenao["hide"] = as_int(incoming_sn.get("hide"), 0, 3, "hide")
        saucenao["numres"] = as_int(incoming_sn.get("numres"), 1, 20, "numres")
        saucenao["minsim"] = as_int(incoming_sn.get("minsim"), 0, 100, "minsim")
        default_params["saucenao"] = saucenao
        cfg["default_params"] = default_params

        auto_cookie = dict(cfg.get("auto_google_cookie") or {})
        auto_cookie["enabled"] = bool((data.get("auto_google_cookie") or {}).get("enabled"))
        cfg["auto_google_cookie"] = auto_cookie

        cookies = dict(cfg.get("default_cookies") or {})
        incoming_cookies = data.get("cookies") or {}
        for engine in ("ehentai", "google"):
            new_cookie = str(incoming_cookies.get(engine) or "").strip()
            if new_cookie:
                cookies[engine] = new_cookie
        cfg["default_cookies"] = cookies
        self.config.update(cfg)

    def _persist(self) -> None:
        save_config = getattr(self.config, "save_config", None)
        if callable(save_config):
            save_config()
            return
        path = config_file_path()
        if not path.parent.exists():
            raise FileNotFoundError(f"配置目录不存在：{path.parent}")
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.config, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    # ---------- 路由 ----------
    async def handle_index(self, request):
        if not self._authed(request):
            return web.Response(text=LOGIN_HTML.replace("__ERR__", ""), content_type="text/html")
        html = ADMIN_HTML.replace("__ENGINES_META__", json.dumps(ENGINES, ensure_ascii=False))
        return web.Response(text=html, content_type="text/html")

    async def handle_login(self, request):
        form = await request.post()
        now = time.monotonic()
        ip = request.remote
        self._fail = {
            address: failure for address, failure in self._fail.items()
            if now - failure[1] < LOGIN_FAILURE_WINDOW
        }
        count, first_ts = self._fail.get(ip, (0, now))
        if count >= LOGIN_FAILURE_LIMIT:
            return web.Response(text=LOGIN_HTML.replace("__ERR__", "尝试过多，请稍后再试"), content_type="text/html", status=429)

        given = str(form.get("password") or "")
        digest = hashlib.sha256(given.encode("utf-8")).hexdigest()
        expected = hashlib.sha256(self.password.encode("utf-8")).hexdigest()
        if not hmac.compare_digest(digest, expected):
            count += 1
            self._fail[ip] = (count, first_ts)
            blocked = count >= LOGIN_FAILURE_LIMIT
            error = "尝试过多，请稍后再试" if blocked else "密码不正确"
            return web.Response(text=LOGIN_HTML.replace("__ERR__", error), content_type="text/html", status=429 if blocked else 401)
        token = secrets.token_hex(24)
        self._tokens = {key: expires for key, expires in self._tokens.items() if expires > now}
        self._tokens[token] = now + SESSION_MAX_AGE
        resp = web.HTTPFound("/")
        resp.set_cookie("irs_admin", token, httponly=True, samesite="Strict", max_age=SESSION_MAX_AGE)
        return resp

    async def handle_logout(self, request):
        token = request.cookies.get("irs_admin", "")
        self._tokens.pop(token, None)
        resp = web.HTTPFound("/")
        resp.del_cookie("irs_admin")
        return resp

    async def handle_get_config(self, request):
        if not self._authed(request):
            return web.json_response({"error": "未登录"}, status=401)
        return web.json_response(self._public_config())

    async def handle_post_config(self, request):
        if not self._authed(request):
            return web.json_response({"error": "未登录"}, status=401)
        if request.content_type != "application/json":
            return web.json_response({"error": "Content-Type 必须为 application/json"}, status=415)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "请求体不是合法 JSON"}, status=400)
        if not isinstance(data, dict):
            return web.json_response({"error": "请求体必须是 JSON 对象"}, status=400)
        cfg = self.config
        previous = dict(cfg)
        try:
            self._apply_update(data)
        except ValueError as e:
            return web.json_response({"error": str(e)}, status=400)
        try:
            self._persist()
        except Exception as e:
            cfg.clear()
            cfg.update(previous)
            logger.error(f"[img_rev_searcher webui] 保存配置失败: {e}")
            return web.json_response({"error": "写入配置文件失败"}, status=500)
        try:
            self.plugin._load_runtime_config()
        except Exception:
            logger.exception("[img_rev_searcher webui] 更新运行参数失败")
            return web.json_response({"error": "配置已保存，更新运行参数失败"}, status=500)
        return web.json_response({"message": "已保存并立即生效"})

    async def handle_test(self, request):
        """
        用上传的图片并发测试当前启用的搜索引擎。

        参数:
            request: 已登录用户发出的 multipart 上传请求

        返回:
            各引擎的测试状态、耗时和摘要
        """
        if not self._authed(request):
            return web.json_response({"error": "未登录"}, status=401)
        if request.content_type != "multipart/form-data":
            return web.json_response({"error": "请上传一张图片"}, status=415)
        image_data = bytearray()
        try:
            parts = await request.multipart()
            image = await parts.next()
            if not isinstance(image, BodyPartReader) or image.name != "image" or not image.filename:
                return web.json_response({"error": "请上传一张图片"}, status=400)
            while chunk := await image.read_chunk(64 * 1024):
                if len(image_data) + len(chunk) > TEST_UPLOAD_LIMIT:
                    return web.json_response({"error": "图片不能超过 20 MiB"}, status=413)
                image_data.extend(chunk)
        except (AssertionError, ValueError):
            return web.json_response({"error": "无法读取上传的图片"}, status=400)
        file_bytes = bytes(image_data)
        del image_data

        def verify_image():
            with Image.open(io.BytesIO(file_bytes)) as uploaded:
                uploaded.verify()

        try:
            await asyncio.to_thread(verify_image)
        except (Image.DecompressionBombError, OSError, SyntaxError, ValueError):
            return web.json_response({"error": "无法识别图片文件"}, status=400)

        enabled = tuple(self.plugin.available_engines)
        search_model = self.plugin.search_model
        saucenao = ((self.config.get("default_params") or {}).get("saucenao") or {})
        private_values = {self.password, str(saucenao.get("api_key") or "")}
        for cookie in (self.config.get("default_cookies") or {}).values():
            if isinstance(cookie, str):
                private_values.add(cookie)
                private_values.update(part.partition("=")[2].strip() for part in cookie.split(";"))
        private_values.discard("")

        async def test_engine(engine):
            start = time.monotonic()
            ok = False
            try:
                result = await asyncio.wait_for(
                    search_model.search(api=engine, file=file_bytes, raise_on_error=True),
                    timeout=TEST_ENGINE_TIMEOUT,
                )
                if result and result.strip():
                    summary = summarize_test_result(result, private_values)
                    ok = True
                else:
                    summary = "未找到匹配结果"
            except asyncio.TimeoutError:
                summary = "请求超时"
            except Exception:
                summary = "请求失败"
            return engine, {"ok": ok, "ms": round((time.monotonic() - start) * 1000), "summary": summary}

        results = await asyncio.gather(*(test_engine(engine) for engine in enabled))
        return web.json_response(dict(results))

    # ---------- 生命周期 ----------
    async def start(self):
        if not self.password:
            logger.warning("[img_rev_searcher webui] web_admin.password 未设置，WebUI 不启动")
            return
        app = web.Application()
        app.router.add_get("/", self.handle_index)
        app.router.add_post("/login", self.handle_login)
        app.router.add_get("/logout", self.handle_logout)
        app.router.add_get("/api/config", self.handle_get_config)
        app.router.add_post("/api/config", self.handle_post_config)
        app.router.add_post("/api/test", self.handle_test)
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self.host, self.port)
        await self._site.start()
        logger.info(f"[img_rev_searcher webui] 管理界面已启动: http://{self.host}:{self.port}")

    async def stop(self):
        try:
            if self._runner is not None:
                await self._runner.cleanup()
        except Exception:
            pass
        self._runner = None
        self._site = None


async def start_webui(plugin, web_admin_cfg: dict):
    """供 main.py 调用：构建并启动 WebUI，失败只记日志、不影响插件本体。"""
    webui = PluginWebUI(plugin, web_admin_cfg)
    try:
        await webui.start()
    except Exception as e:
        logger.error(f"[img_rev_searcher webui] 启动失败: {e}")
        return None
    return webui
