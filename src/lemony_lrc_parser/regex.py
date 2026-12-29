"""正则表达式常量与编译缓存.

本模块集中存放 LRC 语法所需的正则模式, 并提供带缓存的 :func:`compile_regex`.
这些常量会被 :mod:`.parser`、:mod:`.timetag` 等模块消费, 不建议外部直接依赖.
"""

from __future__ import annotations

import re

__all__ = [
    "GENERIC_TIMETAG_REGEX",
    "LINE_TIMETAG_REGEX",
    "METATAG_KEY_REGEX",
    "WORD_TIMETAG_REGEX",
    "compile_regex",
]

_REGEX_PATTERN_CACHE: dict[str, re.Pattern[str]] = {}


def compile_regex(pattern: str) -> re.Pattern[str]:
    """使用 ``re.VERBOSE`` 编译正则, 并以模式字符串为 key 做进程级缓存."""
    compiled = _REGEX_PATTERN_CACHE.get(pattern)
    if compiled is None:
        compiled = re.compile(pattern, flags=re.VERBOSE)
        _REGEX_PATTERN_CACHE[pattern] = compiled
    return compiled


def _make_timetag_regex(open_char: str, close_char: str, prefix: str = "") -> str:
    """按括号符号和命名组前缀生成一段时间标签子模式.

    行标签 (``[mm:ss.xxx]`` / ``[hh:mm:ss.xxx]``) 与逐字标签
    (``<mm:ss.xxx>`` / ``<hh:mm:ss.xxx>``) 的结构完全一致, 只有括号符号与命名组
    前缀不同, 因此统一由本函数生成, 避免复制粘贴漂移.

    带小时的四段写法要求小数部分前使用 ``.`` 分隔, 与 ``[mm:ss:cc]`` (两个冒号、
    无小数点) 零歧义.

    Args:
        open_char: 起始括号 (已转义), 如 ``r"\\["`` 或 ``r"\\<"``.
        close_char: 结束括号 (已转义), 如 ``r"\\]"`` 或 ``r"\\>"``.
        prefix: 命名组前缀, 用于在 :data:`GENERIC_TIMETAG_REGEX` 中避免
            同名组冲突 (如 ``"line_"`` / ``"word_"``); 空串表示无前缀.
    """
    return rf"""
    (?:
        {open_char}
            \s*
            (?:
                (?P<{prefix}hour>\d{{1,2}})
                \s* : \s*
                (?P<{prefix}h_min>\d{{1,2}})
                \s* : \s*
                (?P<{prefix}h_sec>\d{{1,2}})
                \s* \. \s*
                (?P<{prefix}h_tail>\d{{1,6}})
            |
                (?P<{prefix}min>\d{{1,4}})
                \s* : \s*
                (?P<{prefix}sec>\d{{1,2}})
                (?:
                    \s* [:\.] \s*
                    (?P<{prefix}tail>\d{{1,6}})
                )?
            )
            \s*
        {close_char}
    )
    """


#: 行时间标签 ``[mm:ss.xxx]`` / ``[hh:mm:ss.xxx]``; 命名组为
#: ``min`` / ``sec`` / ``tail``, 四段带小时分支为 ``hour`` / ``h_min`` /
#: ``h_sec`` / ``h_tail`` (Python ``re`` 不允许同一模式内重名组).
LINE_TIMETAG_REGEX: str = _make_timetag_regex(r"\[", r"\]")

#: 逐字时间标签 ``<mm:ss.xxx>`` / ``<hh:mm:ss.xxx>``, 命名组同上.
WORD_TIMETAG_REGEX: str = _make_timetag_regex(r"\<", r"\>")


#: metadata key: 单个 ``#`` (注释标签 ``[#: ...]``), 或以字母开头、后接字母/数字
#: 且总长 1-16.
#:
#: 独立成常量供 :mod:`.parser` (解析) 与 :mod:`.validation` (校验)、
#: :mod:`.serializer` (往返告警) 复用, 保证"解析接受的 key"、"校验认可的 key"、
#: "写出时告警的 key" 三处规则永远同源, 不发生漂移. 外层用非捕获分组包裹,
#: 以便调用方直接拼进 ``^...$`` 而不受 ``|`` 优先级影响; ``#`` 需转义, 因为
#: :func:`compile_regex` 使用 ``re.VERBOSE`` (裸 ``#`` 会被当成正则注释).
#:
#: Note:
#:     整行 metadata 的判定**不是**正则, 而是一个按"配对方括号"扫描的小函数
#:     (见 :func:`.parser._parse_metatag_line`): 只有扫描器才能正确处理
#:     ``[al: Album [Deluxe]]`` 这种 value 内含配对括号的写法, 而正则表达式
#:     无法表达"配对"(Python ``re`` 没有递归/平衡组). 曾经存在过的
#:     ``METATAG_REGEX`` 常量已随之移除, 以免出现两套并存的规则.
METATAG_KEY_REGEX: str = r"(?:\#|[a-zA-Z][a-zA-Z0-9]{0,15})"

#: 通用时间标签 (同时匹配方括号行标签与尖括号逐字标签) .
#:
#: 为避免同名命名组冲突, 方括号分支使用 ``line_*`` 前缀,
#: 尖括号分支使用 ``word_*`` 前缀. 消费方应使用 :func:`._utils.match_to_ms` 抹平差异.
GENERIC_TIMETAG_REGEX: str = (
    "(?:"
    + _make_timetag_regex(r"\[", r"\]", prefix="line_")
    + "|"
    + _make_timetag_regex(r"\<", r"\>", prefix="word_")
    + ")"
)
