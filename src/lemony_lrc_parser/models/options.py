"""解析、序列化与字幕转换的选项 dataclass."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..exceptions import ProgrammingError
from ..style import LineEnding

__all__ = [
    "ParseOptions",
    "SerializationOptions",
    "SubtitleOptions",
]


@dataclass
class ParseOptions:
    """解析选项.

    Attributes:
        fill_implicit_line_end: 若为 ``True``, 则当某行没有显式结束时间时,
            自动用下一行的开始时间作为其结束时间.
        line_filter: 黑名单过滤. 正则表达式: 传入字符串会在
            :meth:`__post_init__` 中被 :func:`re.compile` 编译, 之后用
            ``pattern.search`` 匹配行文本. 匹配到的行在解析时会被丢弃.
            ``None`` 表示不过滤. 若需精确子串匹配, 请使用 :func:`re.escape`.
        strict: 严格模式. 若为 ``True``, 解析器不得不丢掉文件里的正文或逐字时间时,
            当场抛 :class:`~.exceptions.InvalidLyricsError` (带 ``line_no`` /
            ``raw_line``). 触发的代码见 :data:`~.report.STRICT_ERROR_CODES`;
            ``line_filter`` 丢掉的行不算 (那是调用方自己要求的), 补不上的结束标记
            也不算 (只丢一个时间点).
            metadata key 与 ``offset`` 的问题也不走这里 —— 它们不影响解析结果,
            归 :meth:`~.models.Lyrics.validate`. 默认 ``False``: 真实世界的 LRC 很野,
            默认宽松才兼容.
        keep_empty_lines: 是否将方括号空正文行 (如 ``[00:20.82]``) 保留为空歌词行.
            默认 ``False``, 按 SPL 读作上一行的纯结束标记; 设为 ``True`` 时保留为
            空正文 ``LyricLine`` (不写上一行的 ``end``, 也不当参考行锚点或同时间戳
            歌词的宿主).
    """

    fill_implicit_line_end: bool = False
    line_filter: str | re.Pattern[str] | None = None
    strict: bool = False
    keep_empty_lines: bool = False

    def __post_init__(self) -> None:
        """把字符串形式的 ``line_filter`` 统一编译为正则."""
        if isinstance(self.line_filter, str):
            self.line_filter = re.compile(self.line_filter)


@dataclass
class SerializationOptions:
    """序列化选项.

    Attributes:
        with_metadata: 是否输出 metadata 段.
        use_bracket_for_byword_tag: 逐字标签使用 ``[...]`` 而非 ``<...>``. 在 foobar2000 等老式播放器上可能会有用.
            **该选项不保证往返**: 若某行首个词元的开始时间与行首时间不同, 写出的
            ``[start][word]正文`` 与重复行简写同形. 后面还有逐字或行尾标签时读回
            一行, 行首多一个零文本词元 (记 debug); 否则读回两行、正文重复 (记
            warning). 选了这个模式就是接受了这个上限, 写法不会替你改成尖括号.
            当 ``with_byword_tags=False`` 时不生效.
        line_tag_decimal_length: 行标签毫秒位数 (默认 3), 使用更小的值会损失精度.
        word_tag_decimal_length: 逐字标签毫秒位数 (默认 3), 使用更小的值会损失精度.
        line_separator: 行间分隔字符串 (默认 ``"\\n"`` 表示行间插入空行).
            设为 ``""`` 可省去空行. 其中的换行同样按 ``line_ending`` 写出.
        line_ending: 行尾, ``"lf"`` (默认) 或 ``"crlf"``. 与平台无关: 同一份歌词在
            任何系统上 ``dumps()`` 都得到同一个字符串. 要沿用源文件的风格, 用
            :func:`~.style.detect_line_ending` 或 ``ParseReport.line_ending`` 探测后
            显式传进来.

            Note:
                选 ``"crlf"`` 时, 写文件要用 ``newline=""`` 或二进制模式. Python 的
                文本模式在 Windows 上会把每个 ``\\n`` 再转成 ``\\r\\n``, 结果是
                ``\\r\\r\\n``. 反过来说, 默认的 ``"lf"`` 配文本模式写文件, 在
                Windows 上得到的就是 CRLF.
        with_byword_tags: 是否输出词级 (逐字) 时间标签, 默认 ``True``. 设为
            ``False`` 时跳过主行与参考行中的所有逐字时间标签, 仅输出行正文
            (有损, 不触发逐字相关的序列化告警).
        with_line_end_tags: 是否输出行尾结束时间标签, 默认 ``True``. 设为
            ``False`` 时省略主行末尾的 ``[end]``, 同时省略主行与参考行在最后
            一个非空词元之后的所有尾部结束标签. 将 ``with_byword_tags=False``
            与 ``with_line_end_tags=False`` 组合使用, 可导出最基础的纯行级
            ``[mm:ss.xxx]正文`` LRC, 适配不支持 Enhanced LRC / SPL 的老式播放器.
    """

    with_metadata: bool = True
    use_bracket_for_byword_tag: bool = False
    line_tag_decimal_length: int = 3
    word_tag_decimal_length: int = 3
    line_separator: str = "\n"
    line_ending: LineEnding = "lf"
    with_byword_tags: bool = True
    with_line_end_tags: bool = True

    def __post_init__(self) -> None:
        """校验参数合法性."""
        from ..timetag import MAX_TAIL_DIGITS, MIN_TAIL_DIGITS

        if self.line_ending not in ("lf", "crlf"):
            raise ProgrammingError(
                f"line_ending must be 'lf' or 'crlf', got {self.line_ending!r}"
            )

        for f in ("line_tag_decimal_length", "word_tag_decimal_length"):
            val = getattr(self, f)
            if not MIN_TAIL_DIGITS <= val <= MAX_TAIL_DIGITS:
                raise ProgrammingError(
                    f"{f} must be between {MIN_TAIL_DIGITS} and {MAX_TAIL_DIGITS}, got {val}"
                )


@dataclass
class SubtitleOptions:
    """字幕 (SRT / WebVTT) 转换选项.

    仅在 :class:`~.models.Lyrics` 与字幕格式互转时使用, 见 :mod:`~.subtitle`.

    Attributes:
        fill_end_from_next: 当某行缺少结束时间时, 是否用下一行的开始时间
            作为其结束时间. 为 ``False`` 或已是最后一行时, 改用
            ``start + default_duration_ms``.
        default_duration_ms: 无法推断结束时间时使用的默认时长 (毫秒).
            也用于修正 ``end <= start`` 的非法区间.
        include_reference_lines: 导出字幕时是否把参考行 (翻译/音译) 作为
            cue 内的附加文本行一并输出.
    """

    fill_end_from_next: bool = True
    default_duration_ms: int = 5000
    include_reference_lines: bool = True

    def __post_init__(self) -> None:
        """校验参数合法性."""
        if self.default_duration_ms <= 0:
            raise ProgrammingError(
                f"default_duration_ms must be positive, got {self.default_duration_ms}"
            )
