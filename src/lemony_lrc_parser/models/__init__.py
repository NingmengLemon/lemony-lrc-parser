"""数据模型子包.

定义 LRC 歌词的核心数据结构 (:class:`LyricToken`、:class:`BasicLyricLine`、
:class:`LyricLine`、:class:`Lyrics`) 以及解析/序列化/字幕选项 dataclass.

子模块分工:

* :mod:`.options` —— :class:`ParseOptions` / :class:`SerializationOptions` /
  :class:`SubtitleOptions`.
* :mod:`.line` —— :class:`LyricToken` / :class:`BasicLyricLine` /
  :class:`LyricLine` 及对应的 ``TypedDict``.
* :mod:`.lyrics` —— 顶层容器与聚合入口 :class:`Lyrics` 及 :class:`LyricsDict`.

本 ``__init__.py`` 重导出上述全部公开符号 (以及 :mod:`..metadata` 的容器与类型
提示), 提供统一的 ``from lemony_lrc_parser.models import ...`` 导入入口.
"""

from __future__ import annotations

from ..metadata import COMMON_METADATA_KEYS, Metadata, MetadataDict, MetadataKey
from .line import (
    BasicLyricLine,
    LyricLine,
    LyricLineDict,
    LyricToken,
    LyricTokenDict,
)
from .lyrics import Lyrics, LyricsDict
from .options import ParseOptions, SerializationOptions, SubtitleOptions

__all__ = [
    "BasicLyricLine",
    "LyricLine",
    "LyricToken",
    "Lyrics",
    "ParseOptions",
    "SerializationOptions",
    "SubtitleOptions",
    "LyricTokenDict",
    "LyricLineDict",
    "LyricsDict",
    "Metadata",
    "MetadataDict",
    "MetadataKey",
    "COMMON_METADATA_KEYS",
]
