"""lemony-lrc-parser —— 简洁的 Python LRC 歌词解析器.

公共 API 分成三层:

1. **面向对象入口** (推荐) : :class:`Lyrics` 及其 :meth:`~Lyrics.loads` /
   :meth:`~Lyrics.dumps` 方法.

   .. code-block:: python

       from lemony_lrc_parser import Lyrics

       lyrics = Lyrics.loads(lrc_text)
       for line in lyrics:
           print(line.start, line.text)
       lrc_out = lyrics.dumps()

2. **顶层便捷函数** (等价于 :class:`Lyrics` 的方法) : :func:`loads` /
   :func:`dumps`, 风格对齐 ``json`` / ``pickle``.

   .. code-block:: python

       import lemony_lrc_parser as llp

       lyrics = llp.loads(lrc_text)
       out = llp.dumps(lyrics)

3. **底层函数与工具**: :func:`parse_lrc` / :func:`parse_line`
    以及时间标签工具 :func:`format_timetag` / :func:`parse_timetag`.
"""

from __future__ import annotations

import logging
from typing import TextIO

from .exceptions import (
    InvalidLyricsError,
    LyricsParserError,
    ProgrammingError,
    TimestampOverflowError,
    TimestampUnderflowError,
)
from .merge import (
    MergeOptions,
    MergeReport,
    merge_inplace,
    merge_with_report,
)
from .merge import (
    merge as merge_lyrics,
)
from .metadata import COMMON_METADATA_KEYS, Metadata, MetadataDict, MetadataKey
from .models import (
    BasicLyricLine,
    LyricLine,
    LyricLineDict,
    Lyrics,
    LyricsDict,
    LyricToken,
    LyricTokenDict,
    ParseOptions,
    SerializationOptions,
    SubtitleOptions,
)
from .offset import OffsetPositiveMeans, UnderflowPolicy, apply_metadata_offset
from .parser import parse_line, parse_lrc, parse_with_report
from .report import (
    DumpEvent,
    DumpEventCode,
    DumpReport,
    ParseEvent,
    ParseEventCode,
    ParseReport,
)
from .serializer import dump_with_report
from .style import DetectedLineEnding, LineEnding, detect_line_ending
from .subtitle import dump_srt, dump_webvtt, parse_srt, parse_webvtt
from .timetag import format_timetag, parse_timetag
from .validation import (
    ValidationIssue,
    ValidationOptions,
    ValidationSeverity,
    validate_lyrics,
)

__all__ = [
    "BasicLyricLine",
    "LyricLine",
    "LyricToken",
    "Lyrics",
    "LyricTokenDict",
    "LyricLineDict",
    "LyricsDict",
    "MergeOptions",
    "MergeReport",
    "Metadata",
    "MetadataDict",
    "MetadataKey",
    "COMMON_METADATA_KEYS",
    "InvalidLyricsError",
    "LyricsParserError",
    "ProgrammingError",
    "TimestampOverflowError",
    "TimestampUnderflowError",
    "ParseOptions",
    "SerializationOptions",
    "SubtitleOptions",
    "DumpEvent",
    "DumpEventCode",
    "DumpReport",
    "ParseEvent",
    "ParseEventCode",
    "ParseReport",
    "ValidationIssue",
    "ValidationOptions",
    "ValidationSeverity",
    "validate_lyrics",
    "dumps",
    "loads",
    "dump",
    "load",
    "parse_line",
    "parse_lrc",
    "parse_with_report",
    "dump_with_report",
    "merge_lyrics",
    "merge_with_report",
    "merge_inplace",
    "OffsetPositiveMeans",
    "UnderflowPolicy",
    "apply_metadata_offset",
    "detect_line_ending",
    "LineEnding",
    "DetectedLineEnding",
    "format_timetag",
    "parse_timetag",
    "dump_srt",
    "dump_webvtt",
    "parse_srt",
    "parse_webvtt",
]


def loads(s: str, *, options: ParseOptions | None = None) -> Lyrics:
    """从 LRC 字符串解析出一份 :class:`Lyrics`.

    等价于 :meth:`Lyrics.loads`.
    """
    return Lyrics.loads(s, options=options)


def dumps(lyrics: Lyrics, *, options: SerializationOptions | None = None) -> str:
    """把 :class:`Lyrics` 序列化为 LRC 字符串.

    等价于 ``lyrics.dumps(options=options)``
    """
    return lyrics.dumps(options=options)


def load(fp: TextIO, *, options: ParseOptions | None = None) -> Lyrics:
    """从文件加载 LRC 内容.

    等价于 :meth:`Lyrics.load`.
    """
    return Lyrics.load(fp, options=options)


def dump(
    lyrics: Lyrics, fp: TextIO, *, options: SerializationOptions | None = None
) -> None:
    """把 :class:`Lyrics` 保存到文件.

    等价于 :meth:`Lyrics.dump`
    """
    lyrics.dump(fp, options=options)


# 遵循 Python logging 库规范: 挂上 NullHandler, 避免消费方未配置 logging 时
# 库的 warning 经 logging.lastResort 直接打印到 stderr; 应用侧自行配置的
# handler (及测试的 caplog) 不受影响.
logging.getLogger(__name__).addHandler(logging.NullHandler())
