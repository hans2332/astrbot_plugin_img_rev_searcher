"""Google Cookie 自动获取器（占位）。

上游仓库缺失此文件，本文件仅为补齐导入而存在。
自动获取 Cookie 功能不可用：调用 get_cookie 会明确抛出错误，
不会静默失败。手动在插件配置里填 Cookie 不受影响。
"""


class GoogleCookieGetter:
    def __init__(self, use_remote_browser=False, remote_browser_url=None, **kwargs):
        self.use_remote_browser = use_remote_browser
        self.remote_browser_url = remote_browser_url

    def get_cookie(self):
        raise RuntimeError(
            "google_cookie_getter 在上游发布中缺失，自动获取 Google Cookie 不可用（本地补齐的占位模块）"
        )

    def close(self):
        pass
