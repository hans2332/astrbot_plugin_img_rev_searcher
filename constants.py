"""插件共享常量与引擎元数据。"""

ENGINES = {
    "animetrace": {
        "label": "AnimeTrace",
        "url": "https://www.animetrace.com/",
        "anime": True,
        "cn_direct": True,
        "need_key": False,
        "desc": "动画/游戏截图认角色",
    },
    "baidu": {
        "label": "百度识图",
        "url": "https://graph.baidu.com/",
        "anime": False,
        "cn_direct": True,
        "need_key": False,
        "desc": "通用识图",
    },
    "bing": {
        "label": "必应识图",
        "url": "https://www.bing.com/images/search",
        "anime": False,
        "cn_direct": False,
        "need_key": False,
        "desc": "通用识图",
    },
    "copyseeker": {
        "label": "Copyseeker",
        "url": "https://copyseeker.net/",
        "anime": False,
        "cn_direct": False,
        "need_key": False,
        "desc": "查找相同图片",
    },
    "ehentai": {
        "label": "E-Hentai",
        "url": "https://e-hentai.org/",
        "anime": True,
        "cn_direct": False,
        "need_key": False,
        "desc": "本子/图库出处（Cookie 可选）",
    },
    "google": {
        "label": "Google Lens",
        "url": "https://lens.google.com/",
        "anime": False,
        "cn_direct": False,
        "need_key": False,
        "need_cookie": True,
        "desc": "通用识图（需 Cookie）",
    },
    "saucenao": {
        "label": "SauceNAO",
        "url": "https://saucenao.com/",
        "anime": True,
        "cn_direct": True,
        "need_key": True,
        "desc": "插画/Pixiv 出处",
    },
    "tineye": {
        "label": "TinEye",
        "url": "https://tineye.com/search/",
        "anime": False,
        "cn_direct": False,
        "need_key": False,
        "desc": "查找相同图片/最早出处",
    },
}

ALL_ENGINES = list(ENGINES.keys())
DEFAULT_TRIGGER_KEYWORDS = ["以图搜图"]

EXTENSIONLESS_IMAGE_HOSTS = frozenset({"multimedia.nt.qq.com.cn", "gchat.qpic.cn"})
