"""SignFlow 游戏社区核心插件入口。

插件协议版本按文档要求写成模块级常量，值必须与宿主 `PLUGIN_API_VERSION`
（当前 "6"）的主版本一致；宿主加载时用 `getattr(module, "PLUGIN_API_VERSION")`
比对，不从 SDK 转发也能读到。
"""

from .plugin import Plugin

PLUGIN_API_VERSION = "6"
PLUGIN = Plugin

__all__ = ["PLUGIN", "PLUGIN_API_VERSION"]
