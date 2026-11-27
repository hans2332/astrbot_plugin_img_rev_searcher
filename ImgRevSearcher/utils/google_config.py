"""Google Lens 配置容器。

上游仓库缺失此文件，本文件按 google_lens_req.py 的实际调用接口补齐：
- GoogleConfig(config_dict={...}) 构造
- .get(key, default) / .set(key, value)
- .is_cookie_expired()
- GoogleConfig.cookie_string_to_dict(cookie_str)
"""
import time


class GoogleConfig:
    def __init__(self, config_dict=None, **kwargs):
        self._data = dict(config_dict or {})
        self._data.update(kwargs)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def set(self, key, value):
        self._data[key] = value

    def is_cookie_expired(self):
        ts = self._data.get("cookie_update_time")
        if not ts:
            return True
        hours = self._data.get("cookie_expire_hours", 24) or 24
        try:
            return (time.time() - float(ts)) > float(hours) * 3600
        except (TypeError, ValueError):
            return True

    @staticmethod
    def cookie_string_to_dict(cookie_str):
        result = {}
        if not cookie_str:
            return result
        for part in str(cookie_str).split(";"):
            part = part.strip()
            if not part or "=" not in part:
                continue
            k, v = part.split("=", 1)
            result[k.strip()] = v.strip()
        return result
