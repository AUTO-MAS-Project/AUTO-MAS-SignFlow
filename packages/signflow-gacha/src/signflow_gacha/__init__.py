"""SignFlow 抽卡记录附属插件。"""

from .plugin import Plugin

PLUGIN_API_VERSION = "6"
PLUGIN = Plugin

__all__ = ["PLUGIN", "PLUGIN_API_VERSION"]
