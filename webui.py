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
import json
import os
import secrets
import time
from pathlib import Path

from aiohttp import web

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


def config_file_path() -> Path:
    """由本文件位置反推 AstrBot 的插件配置文件路径。

    结构: <data>/plugins/astrbot_plugin_img_rev_searcher/webui.py
          <data>/config/astrbot_plugin_img_rev_searcher_config.json
    """
    data_dir = Path(__file__).resolve().parent.parent.parent
    return data_dir / "config" / CONFIG_FILENAME


LOGIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>搜图插件管理 · 登录</title>
<style>
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:#f4f5f7;color:#1c1e21;display:flex;justify-content:center;padding-top:12vh;margin:0}
.card{background:#fff;border-radius:14px;padding:24px;box-shadow:0 1px 3px rgba(0,0,0,.08);width:300px}
h1{font-size:17px;margin:0 0 14px}
input{width:100%;box-sizing:border-box;padding:9px;border:1px solid #d8dbdf;border-radius:8px;font-size:14px}
button{width:100%;margin-top:12px;padding:9px;border:0;border-radius:8px;background:#2563eb;color:#fff;font-size:14px;cursor:pointer}
.err{color:#e0483e;font-size:13px;margin-top:10px;min-height:16px}
</style></head><body>
<div class="card"><h1>搜图插件管理</h1>
<form method="post" action="/login">
<input type="password" name="password" placeholder="管理密码" autofocus>
<button type="submit">登录</button>
<div class="err">__ERR__</div>
</form></div></body></html>"""

ADMIN_HTML = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>搜图插件管理</title>
<style>
*{box-sizing:border-box}
body{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:linear-gradient(180deg,#e8eeff 0,#f4f5f7 220px) no-repeat,#f4f5f7;color:#1c1e21;margin:0;padding:20px 16px 28px}
.wrap{max-width:640px;margin:0 auto}
h1{font-size:20px;margin:4px 0 2px;letter-spacing:.01em}
.sub{color:#6b7280;font-size:13px;margin-bottom:14px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:16px;padding:18px;margin-bottom:12px;box-shadow:0 1px 2px rgba(16,24,40,.04),0 1px 3px rgba(16,24,40,.05)}
.card h2{font-size:13px;letter-spacing:.05em;color:#374151;margin:0 0 10px;display:flex;align-items:center;gap:8px}
.card h2::before{content:"";width:4px;height:14px;border-radius:2px;background:linear-gradient(180deg,#3b82f6,#2563eb)}
.row{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:8px 0;border-top:1px solid #f0f1f3;font-size:14px}
.row:first-of-type{border-top:none}
.row label{flex:1}
.row .hint{display:block;color:#8a8f98;font-size:12px;margin-top:2px;line-height:1.5}
.engine-controls{display:flex;align-items:center;gap:8px}
.engine-controls input[type=text]{width:min(150px,32vw)}
input[type=text],input[type=password],input[type=number]{width:210px;padding:8px 10px;border:1px solid #d8dbdf;border-radius:10px;font-size:14px;background:#fbfbfc;transition:border-color .15s,box-shadow .15s}
input:focus,textarea:focus{outline:none;border-color:#2563eb;box-shadow:0 0 0 3px rgba(37,99,235,.15);background:#fff}
input[type=checkbox]{width:19px;height:19px;accent-color:#2563eb}
textarea{width:100%;padding:9px;border:1px solid #d8dbdf;border-radius:10px;font-size:14px;min-height:56px;background:#fbfbfc}
button{padding:11px 26px;border:0;border-radius:11px;background:linear-gradient(180deg,#3b82f6,#2563eb);color:#fff;font-size:15px;font-weight:600;cursor:pointer;box-shadow:0 2px 8px rgba(37,99,235,.35);transition:filter .15s}
button:hover{filter:brightness(1.07)}
.msg{margin-top:10px;font-size:13px;min-height:18px}
.ok{color:#1a9e54}.bad{color:#e0483e}
.top{display:flex;justify-content:space-between;align-items:flex-start}
a{color:#2563eb;text-decoration:none;font-size:13px}
.t h3{font-size:13.5px;margin:16px 0 5px;color:#111827}
.t h3:first-child{margin-top:2px}
.t p,.t li{font-size:13.5px;line-height:1.7;color:#4b5563}
.t ol,.t ul{padding-left:20px;margin:4px 0}
.t code{background:#f3f4f6;padding:1px 6px;border-radius:6px;font-size:12.5px;color:#1f2937}
.chip{display:inline-block;background:#eef2ff;color:#1d4ed8;border:1px solid #dbeafe;border-radius:999px;padding:2px 10px;font-size:12.5px;margin:2px 3px 2px 0}
</style></head><body>
<div class="wrap">
<div class="top"><div><h1>搜图插件管理</h1><div class="sub">astrbot_plugin_img_rev_searcher · 图形配置面板</div></div><a href="/logout">退出登录</a></div>

<div class="card"><h2>通用</h2>
<div class="row"><label>代理服务器地址<span class="hint">如 http://mihomo:7890，留空直连</span></label><input type="text" id="proxies"></div>
<div class="row"><label>自动发送文本结果<span class="hint">搜完直接发带链接的文本结果，不再询问</span></label><input type="checkbox" id="auto_send_text_results"></div>
<div class="row"><label>启用 LLM 工具<span class="hint">主模型可自然语言调用搜图（multi_engine_image_search）</span></label><input type="checkbox" id="enable_llm_tool"></div>
<div class="row"><label>等待搜索参数超时（秒）</label><input type="number" id="search_params_timeout" min="5" max="600"></div>
<div class="row"><label>等待文本确认超时（秒）</label><input type="number" id="text_confirm_timeout" min="5" max="600"></div>
</div>

<div class="card"><h2>搜索引擎开关</h2><div id="engines"></div></div>

<div class="card"><h2>触发关键词</h2>
<textarea id="trigger_keywords"></textarea>
<div class="hint" style="color:#8a8f98;font-size:12px;margin-top:4px">一行一个。消息以任一关键词开头即触发搜图流程。</div>
</div>

<div class="card"><h2>SauceNAO 参数</h2>
<div class="row"><label>API Key<span class="hint" id="key_state"></span></label><input type="password" id="saucenao_api_key" placeholder="留空 = 不修改"></div>
<div class="row"><label>隐藏评级（hide）<span class="hint">0 不隐藏 / 1 隐藏已确认 / 2 隐藏疑似 / 3 全部隐藏</span></label><input type="number" id="saucenao_hide" min="0" max="3"></div>
<div class="row"><label>返回结果数（numres）</label><input type="number" id="saucenao_numres" min="1" max="20"></div>
<div class="row"><label>最低相似度（minsim）</label><input type="number" id="saucenao_minsim" min="0" max="100"></div>
</div>

<div class="card"><h2>引擎 Cookie（只写不读）</h2>
<div class="row"><label>E-Hentai Cookie<span class="hint" id="ehentai_cookie_state"></span><span class="hint">格式：ipb_member_id=…; ipb_pass_hash=…; igneous=…，ExHentai 搜索必须提供有效 Cookie</span></label><input type="password" id="ehentai_cookie" placeholder="留空 = 不修改"></div>
<div class="row"><label>Google Cookie<span class="hint" id="google_cookie_state"></span><span class="hint">Google Lens 用；无痕模式 Cookie 有效期约 1 天。引擎当前关闭时填了暂不生效</span></label><input type="password" id="google_cookie" placeholder="留空 = 不修改"></div>
</div>

<div class="card"><h2>Google Lens</h2>
<div class="row"><label>自动获取 Cookie<span class="hint">需要容器外浏览器服务配合，一般关闭；手动填 Cookie 不受影响</span></label><input type="checkbox" id="auto_google_cookie_enabled"></div>
</div>

<div class="card t"><h2>使用教程</h2>
<h3>怎么让机器人搜图</h3>
<ol>
<li><b>关键词流程</b>：在聊天里发一张图片，并带上触发词<span id="trigger_tip"></span>；机器人会问你用哪个引擎，回复引擎 ID 或下面的别名即可。也可以先发引擎别名、再发图片，顺序反过来也行。</li>
<li><b>自然语言流程</b>：直接对机器人说「帮我找一下这张图的出处」并附上图片，它会自己调用搜图工具（需在本页开启「启用 LLM 工具」）。</li>
</ol>
<p>引擎别名对照：</p>
<p id="engine_aliases"></p>
<h3>SauceNAO 的 API Key 怎么拿</h3>
<ol>
<li>打开 <code>saucenao.com</code> 注册并登录账号；</li>
<li>进入账号的 API 页面（Account → API），复制那串 API Key；</li>
<li>填到本页上方「SauceNAO 参数 → API Key」，保存即可。免费账号有每日搜索次数上限，搜动漫图优先用它。</li>
</ol>
<h3>E-Hentai 的 Cookie 怎么拿</h3>
<ol>
<li>电脑浏览器登录 <code>e-hentai.org</code>；</li>
<li>按 <code>F12</code> 打开开发者工具 →「应用（Application）」→「Cookie」→ 选中 e-hentai.org；</li>
<li>找到 <code>ipb_member_id</code>、<code>ipb_pass_hash</code>、<code>igneous</code> 三个值，按这个格式拼好填到本页「E-Hentai Cookie」：</li>
</ol>
<p><code>ipb_member_id=值1; ipb_pass_hash=值2; igneous=值3</code></p>
<p>没有这组 Cookie 时 E-Hentai 只能搜到受限结果，ExHentai 则完全搜不了。Cookie 等于你的登录凭证，不要发给任何人；过期了重新复制一遍即可。</p>
<h3>Google Cookie 说明</h3>
<p>Google Lens 用的 Cookie 建议在浏览器无痕窗口里打开 google.com 后同样用 F12 复制整串，有效期约 1 天。<span id="google_tip"></span></p>
<h3>其他引擎为什么没有要填的</h3>
<p>AnimeTrace、百度、必应、TinEye、Copyseeker 在本插件里都是免凭证调用的，不需要 Key 也不需要 Cookie，开开关就能用——不是漏做了，是它们本来就没有。</p>
<h3>改完记得</h3>
<p>在本页点「保存设置」，新设置会立即生效。</p>
</div>

<button id="save">保存设置</button>
<div class="msg" id="msg"></div>
</div>
<script>
const $ = id => document.getElementById(id);
const ENGINE_META = __ENGINES_META__;
const ENGINE_NAMES = Object.keys(ENGINE_META);
let keySet = false;
function buildEngines(){
  const box = $("engines");
  ENGINE_NAMES.forEach(name => {
    const meta = ENGINE_META[name];
    const row = document.createElement("div"); row.className = "row";
    const lab = document.createElement("label"); lab.htmlFor = "alias_" + name; lab.textContent = meta.label;
    const desc = document.createElement("span"); desc.className = "hint"; desc.textContent = meta.desc;
    lab.appendChild(desc);
    [["anime", "二次元"], ["cn_direct", "大陆直连"], ["need_key", "需 Key"]].forEach(([type, text]) => {
      if(!meta[type]) return;
      const tag = document.createElement("span"); tag.className = "chip"; tag.textContent = text;
      lab.appendChild(tag);
    });
    const controls = document.createElement("div"); controls.className = "engine-controls";
    const alias = document.createElement("input"); alias.type = "text"; alias.id = "alias_" + name;
    alias.placeholder = "留空使用引擎 ID";
    alias.setAttribute("aria-label", meta.label + " 的别名");
    const cb = document.createElement("input"); cb.type = "checkbox"; cb.id = "engine_" + name;
    cb.setAttribute("aria-label", "启用 " + meta.label);
    controls.appendChild(alias); controls.appendChild(cb);
    row.appendChild(lab); row.appendChild(controls); box.appendChild(row);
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
  if(!r.ok){ location.href = "/"; return; }
  const c = await r.json();
  $("proxies").value = c.proxies || "";
  $("auto_send_text_results").checked = !!c.auto_send_text_results;
  $("enable_llm_tool").checked = c.enable_llm_tool !== false;
  $("search_params_timeout").value = c.timeout_settings.search_params_timeout;
  $("text_confirm_timeout").value = c.timeout_settings.text_confirm_timeout;
  ENGINE_NAMES.forEach(n => {
    $("engine_" + n).checked = c.available_apis[n] !== false;
    $("alias_" + n).value = c.keyword.engine_keywords[n] || "";
  });
  $("trigger_keywords").value = (c.keyword.trigger_keywords || []).join("\\n");
  keySet = !!c.saucenao.key_set;
  $("key_state").textContent = keySet ? "当前已设置，留空表示不修改" : "当前未设置";
  $("saucenao_hide").value = c.saucenao.hide;
  $("saucenao_numres").value = c.saucenao.numres;
  $("saucenao_minsim").value = c.saucenao.minsim;
  $("auto_google_cookie_enabled").checked = !!c.auto_google_cookie.enabled;
  $("ehentai_cookie_state").textContent = c.cookies.ehentai_set ? "当前已设置，留空表示不修改" : "当前未设置";
  $("google_cookie_state").textContent = c.cookies.google_set ? "当前已设置，留空表示不修改" : "当前未设置";
  renderTutorial(c);
}
$("save").onclick = async () => {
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
      ehentai: $("ehentai_cookie").value,
      google: $("google_cookie").value
    }
  };
  ENGINE_NAMES.forEach(n => {
    body.available_apis[n] = $("engine_" + n).checked;
    body.keyword.engine_keywords[n] = $("alias_" + n).value;
  });
  const r = await fetch("/api/config", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const d = await r.json().catch(() => ({}));
  const msg = $("msg");
  if(r.ok){ msg.className = "msg ok"; msg.textContent = d.message || "已保存"; $("saucenao_api_key").value = ""; $("ehentai_cookie").value = ""; $("google_cookie").value = ""; load(); }
  else { msg.className = "msg bad"; msg.textContent = d.error || ("保存失败（" + r.status + "）"); }
};
buildEngines();
load();
</script>
</body></html>"""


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
