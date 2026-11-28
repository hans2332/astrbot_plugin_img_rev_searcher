import importlib
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from utils_text import is_image_url, split_text_by_length


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://a.com/x.jpg?w=100", True),
        ("http://a.com/x.PNG", True),
        ("https://a.com/page.html", False),
        ("以图搜图", False),
        ("HTTPS://a.com/Photo.WEBP?Sig=AbCD#Top", True),
        ("https://a.com/Photo#name.png", False),
        ("https://a.com/Photo?name=pic.png", False),
        ("https://multimedia.nt.qq.com.cn/Download?Sig=AbCD", True),
        ("http://GCHAT.QPIC.CN/Download", True),
        ("https://gchat.qpic.cn.example/Download", False),
        ("https://gchat.qpic.cn@a.com/Download", False),
        ("ftp://gchat.qpic.cn/Download", False),
        ("https:///Photo.png", False),
        ("https://[invalid/Photo.png", False),
    ],
)
def test_is_image_url(url, expected):
    assert is_image_url(url) is expected


def test_split_short_text():
    assert split_text_by_length("一段搜索结果") == ["一段搜索结果"]


def test_split_long_text_without_separator():
    text = "甲" * 4000 + "乙" * 4000 + "丙" * 900
    assert split_text_by_length(text) == ["甲" * 4000, "乙" * 4000, "丙" * 900]


def test_split_prefers_fifty_hyphens():
    first_result = "甲" * 65 + "-" * 50
    second_result = "乙" * 20
    assert split_text_by_length(first_result + second_result, 120) == [first_result, second_result]


@pytest.fixture(scope="module")
def plugin_class():
    package = "_img_rev_searcher_tests"
    repo = Path(__file__).resolve().parents[1]

    def decorator(*args, **kwargs):
        return lambda value: value

    event_filter = SimpleNamespace(
        EventMessageType=SimpleNamespace(ALL=object()),
        event_message_type=decorator,
        llm_tool=decorator,
    )
    modules = {
        package: {"__path__": [str(repo)]},
        "astrbot": {"__path__": []},
        "astrbot.api": {"__path__": [], "logger": None},
        "astrbot.api.event": {"AstrMessageEvent": object, "filter": event_filter},
        "astrbot.api.message_components": dict.fromkeys(("File", "Image", "Nodes", "Node", "Plain", "Reply"), object),
        "astrbot.api.star": {"Context": object, "Star": object, "register": decorator},
        f"{package}.ImgRevSearcher.model": {"BaseSearchModel": object},
    }
    with pytest.MonkeyPatch.context() as patch:
        for name, attributes in modules.items():
            module = ModuleType(name)
            vars(module).update(attributes)
            patch.setitem(sys.modules, name, module)
        try:
            yield importlib.import_module(f"{package}.main").ImgRevSearcherPlugin
        finally:
            for name in tuple(sys.modules):
                if name.startswith(f"{package}.") and name not in modules:
                    del sys.modules[name]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("S", ("saucenao", None)),
        ("SAUCENAO", ("saucenao", None)),
        ("A", ("animetrace", "disabled")),
        ("AnimeTrace", ("animetrace", "disabled")),
        ("unknown", (None, "invalid")),
        (" s ", (None, "invalid")),
    ],
)
def test_resolve_engine(plugin_class, text, expected):
    plugin = plugin_class.__new__(plugin_class)
    plugin.available_engines = ["saucenao"]
    plugin.engine_keywords = {"s": "saucenao", "a": "animetrace"}

    assert plugin._resolve_engine(text) == expected
