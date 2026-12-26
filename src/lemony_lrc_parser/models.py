"""数据模型.

定义 LRC 歌词的核心数据结构: :class:`LyricToken`、:class:`LyricLine` 和
作为顶层容器的 :class:`Lyrics`.

本模块采用**充血模型**: :class:`Lyrics` 除承载数据外, 还聚合了解析、序列化、
字幕互转与时间偏移等操作方法. 这些操作的具体实现分散在 :mod:`.parser`、
:mod:`.serializer`、:mod:`.subtitle`、:mod:`.offset` 中, 由 :class:`Lyrics`
的方法通过函数级延迟导入委托调用. 因此 :mod:`.models` 是整个包的**聚合层**,
而非单纯的数据层——这是有意的取舍, 换取更易用的面向对象 API.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import (
    TYPE_CHECKING,
    Any,
    NoReturn,
    SupportsIndex,
    TextIO,
    TypedDict,
    overload,
)

from typing_extensions import override

from ._utils import DC_SLOTS
from .exceptions import ProgrammingError, TimestampUnderflowError
from .metadata import COMMON_METADATA_KEYS, Metadata, MetadataDict, MetadataKey
from .style import LineEnding

if TYPE_CHECKING:
    from .merge import MergeOptions, MergeReport
    from .offset import OffsetPositiveMeans
    from .validation import ValidationIssue, ValidationOptions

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


def _reject_ambiguous_contains(owner: object) -> NoReturn:
    """拒绝 ``str in <owner>`` 这类歧义用法.

    ``in`` 在这些模型上历史语义各不相同 (子串 / 词元相等 / 行相等), 用户很容易
    误读, 所以统一抛 ``TypeError``, 引导到显式的 ``contains_text()`` /
    ``find_text()``.
    """
    name = type(owner).__name__
    raise TypeError(
        f"`str in {name}` is ambiguous; use `{name}.contains_text()` for text lookup"
    )


class LyricTokenDict(TypedDict):
    """:meth:`LyricToken.to_dict` 的返回结构."""

    start: int | None
    end: int | None
    content: str


class LyricLineDict(TypedDict):
    """:meth:`LyricLine.to_dict` 的返回结构."""

    start: int
    end: int | None
    content: list[LyricTokenDict]
    reference_lines: list[list[LyricTokenDict]]


class LyricsDict(TypedDict):
    """:meth:`Lyrics.to_dict` 的返回结构."""

    metadata: dict[str, str]
    lines: list[LyricLineDict]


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
            当场抛 :class:`.exceptions.InvalidLyricsError` (带 ``line_no`` /
            ``raw_line``). 触发的代码见 :data:`.report.STRICT_ERROR_CODES`;
            ``line_filter`` 丢掉的行不算 (那是调用方自己要求的), 补不上的结束标记
            也不算 (只丢一个时间点).
            metadata key 与 ``offset`` 的问题也不走这里 —— 它们不影响解析结果,
            归 :meth:`Lyrics.validate`. 默认 ``False``: 真实世界的 LRC 很野,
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
    """

    with_metadata: bool = True
    use_bracket_for_byword_tag: bool = False
    line_tag_decimal_length: int = 3
    word_tag_decimal_length: int = 3
    line_separator: str = "\n"
    line_ending: LineEnding = "lf"

    def __post_init__(self) -> None:
        """校验参数合法性."""
        from .timetag import MAX_TAIL_DIGITS, MIN_TAIL_DIGITS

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

    仅在 :class:`Lyrics` 与字幕格式互转时使用, 见 :mod:`.subtitle`.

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


@dataclass(**DC_SLOTS)
class LyricToken:
    """一个歌词词元 (可以是一个字、一个词, 或整行纯文本) .

    Attributes:
        content: 词元的文本内容.
        start: 开始时间 (毫秒) , 未知时为 ``None``.
        end: 结束时间 (毫秒) , 未知时为 ``None``.
    """

    content: str = ""
    start: int | None = None
    end: int | None = None

    def __str__(self) -> str:
        return self.content

    def contains_text(self, needle: str) -> bool:
        """词元文本是否包含 ``needle`` (子串判定, 区分大小写)."""
        return needle in self.content

    def __contains__(self, key: object) -> bool:
        """成员判定: ``str`` 抛 ``TypeError``, 其它类型恒为 ``False``.

        Note:
            ``in`` 既可能被理解成"文本包含"也可能被理解成"词元相等"; 文本查找
            请用 :meth:`contains_text`.
        """
        if isinstance(key, str):
            _reject_ambiguous_contains(self)
        return False

    def copy(self) -> LyricToken:
        return LyricToken(content=self.content, start=self.start, end=self.end)

    def __repr__(self) -> str:
        """紧凑 repr: 正文按位置给, 省掉逐字行里重复出现的 ``content=``.

        Note:
            这是给调试看的, 不追求可 ``eval()`` (与 :class:`LyricLine` /
            :class:`Lyrics` 的口径一致).
        """
        return f"LyricToken({self.content!r}, start={self.start!r}, end={self.end!r})"

    def to_dict(self) -> LyricTokenDict:
        return LyricTokenDict(content=self.content, start=self.start, end=self.end)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LyricToken:
        return cls(
            content=data.get("content", ""),
            start=data["start"],
            end=data.get("end"),
        )


class BasicLyricLine(Sequence[LyricToken]):
    """一行歌词主体 (由若干 :class:`LyricToken` 组成的线性序列) .

    对于单段整行歌词, 此序列长度通常为 1; 对于逐字歌词, 长度为各词元数量.

    Note:
        文本查找请用 :meth:`contains_text` (子串判定) 或
        :meth:`LyricLine.contains_text`; ``"xxx" in line`` 会抛
        :class:`TypeError` —— 同一个 ``in`` 在不同模型上语义不一致, 容易误读.

    Note:
        构造函数与切片会**深拷贝**词元; 而 :meth:`append` / :meth:`extend` /
        :meth:`insert` / 下标赋值存**引用**.
    """

    __slots__ = ("_tokens",)

    def __init__(self, tokens: Iterable[LyricToken] | None = None) -> None:
        self._tokens: list[LyricToken] = (
            [t.copy() for t in self._check_tokens(tokens)] if tokens is not None else []
        )

    @staticmethod
    def _check_token(token: object) -> LyricToken:
        if not isinstance(token, LyricToken):
            raise TypeError(f"expected a LyricToken, got {type(token).__name__}")
        return token

    @classmethod
    def _check_tokens(cls, tokens: object) -> list[LyricToken]:
        if isinstance(tokens, (str, bytes, LyricToken)) or not isinstance(
            tokens, Iterable
        ):
            raise TypeError(
                f"expected an iterable of LyricToken, got {type(tokens).__name__}"
            )
        return [cls._check_token(t) for t in tokens]

    @override
    def __len__(self) -> int:
        return len(self._tokens)

    @override
    def __iter__(self) -> Iterator[LyricToken]:
        return iter(self._tokens)

    @override
    def __reversed__(self) -> Iterator[LyricToken]:
        return reversed(self._tokens)

    @overload
    def __getitem__(self, index: SupportsIndex) -> LyricToken: ...

    @overload
    def __getitem__(self, index: slice) -> BasicLyricLine: ...

    @override
    def __getitem__(self, index: SupportsIndex | slice) -> LyricToken | BasicLyricLine:
        if isinstance(index, slice):
            return BasicLyricLine(self._tokens[index])
        return self._tokens[index]

    @overload
    def __setitem__(self, index: SupportsIndex, value: LyricToken) -> None: ...

    @overload
    def __setitem__(self, index: slice, value: Iterable[LyricToken]) -> None: ...

    def __setitem__(
        self, index: SupportsIndex | slice, value: LyricToken | Iterable[LyricToken]
    ) -> None:
        if isinstance(index, slice):
            self._tokens[index] = self._check_tokens(value)
        else:
            self._tokens[index] = self._check_token(value)

    def __delitem__(self, index: SupportsIndex | slice) -> None:
        del self._tokens[index]

    def append(self, token: LyricToken) -> None:
        """在末尾追加一个词元 (存引用)."""
        self._tokens.append(self._check_token(token))

    def extend(self, tokens: Iterable[LyricToken]) -> None:
        """在末尾依次追加多个词元 (存引用)."""
        self._tokens.extend(self._check_tokens(tokens))

    def insert(self, index: SupportsIndex, token: LyricToken) -> None:
        """在指定位置插入一个词元 (存引用)."""
        self._tokens.insert(index, self._check_token(token))

    def pop(self, index: SupportsIndex = -1) -> LyricToken:
        """移除并返回指定位置的词元."""
        return self._tokens.pop(index)

    def remove(self, token: LyricToken) -> None:
        """移除首次出现的相等词元."""
        self._tokens.remove(token)

    def clear(self) -> None:
        """清空所有词元."""
        self._tokens.clear()

    def contains_text(self, needle: str) -> bool:
        """本行文本是否包含 ``needle`` (子串判定, 区分大小写)."""
        return needle in self.text

    @override
    def __contains__(self, item: object) -> bool:
        """成员判定: ``str`` 抛 ``TypeError``, 其它类型按词元相等判定.

        Note:
            ``in`` 在文本和词元之间有歧义; 文本查找请用 :meth:`contains_text`.
        """
        if isinstance(item, str):
            _reject_ambiguous_contains(self)
        return item in self._tokens

    @override
    def __eq__(self, other: object) -> bool:
        if isinstance(other, BasicLyricLine):
            return self._tokens == other._tokens
        if isinstance(other, list):
            return self._tokens == other
        return NotImplemented

    def __repr__(self) -> str:
        return f"BasicLyricLine({self._tokens!r})"

    def __str__(self) -> str:
        return self.text

    @property
    def text(self) -> str:
        return "".join(token.content for token in self._tokens)

    def __copy__(self) -> BasicLyricLine:
        inst = type(self).__new__(type(self))
        inst._tokens = self._tokens.copy()
        return inst

    def copy(self) -> BasicLyricLine:
        return BasicLyricLine(self._tokens)

    def to_dict(self) -> list[LyricTokenDict]:
        return [token.to_dict() for token in self._tokens]

    @classmethod
    def from_dict(cls, data: Sequence[Mapping[str, Any]]) -> BasicLyricLine:
        return BasicLyricLine([LyricToken.from_dict(token_data) for token_data in data])


@dataclass(**DC_SLOTS)
class LyricLine:
    """一行歌词.

    Attributes:
        start: 行开始时间 (毫秒) .
        end: 行结束时间 (毫秒) .
        content: 主语言行内容, 见 :class:`BasicLyricLine`.
        reference_lines: 参考行列表, 常用于存放翻译/音译等辅助行.
    """

    start: int
    end: int | None = None
    content: BasicLyricLine = field(default_factory=BasicLyricLine)
    reference_lines: list[BasicLyricLine] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.start is None:
            # 调用方编程错误, 按 exceptions.py 的约定使用 ProgrammingError
            raise ProgrammingError("LyricLine.start cannot be None")

    def copy(self) -> LyricLine:
        return LyricLine(
            start=self.start,
            end=self.end,
            content=self.content.copy(),
            reference_lines=[rl.copy() for rl in self.reference_lines],
        )

    @property
    def text(self) -> str:
        return self.content.text

    @property
    def duration(self) -> int | None:
        """本行时长 (毫秒); ``end`` 未知时为 ``None``.

        Note:
            LRC 的行尾时间是可选的, 所以 ``None`` 是常态而不是异常. 需要"持续到
            下一行开始"的语义时用 :class:`ParseOptions` 的
            ``fill_implicit_line_end``, 或导出字幕时交给
            :class:`SubtitleOptions` 推断 (见 :mod:`.subtitle`).
        """
        return None if self.end is None else self.end - self.start

    def __len__(self) -> int:
        return len(self.content)

    def __repr__(self) -> str:
        """紧凑 repr: 正文 + 时间范围, 不铺开逐字词元与参考行.

        Note:
            调试用, 不追求可 ``eval()``. 要逐字词元请看 ``line.content``, 要参考行
            请看 ``line.reference_lines`` —— 铺开它们会让逐字行与带翻译的行变得极长
            (这是这个 repr 存在的理由).
        """
        refs = f", refs={len(self.reference_lines)}" if self.reference_lines else ""
        return (
            f"LyricLine(start={self.start}, end={self.end}, text={self.text!r}{refs})"
        )

    def __iter__(self) -> Iterator[LyricToken]:
        return iter(self.content)

    def contains_text(
        self, needle: str, *, include_reference_lines: bool = False
    ) -> bool:
        """本行文本是否包含 ``needle`` (子串判定, 区分大小写).

        Args:
            needle: 要查找的子串.
            include_reference_lines: 为 ``True`` 时一并搜索参考行 (翻译/音译).
                默认只搜主行, 与 :attr:`text` 的口径一致
                (:meth:`Lyrics.contains_text` 默认搜全部).
        """
        if self.content.contains_text(needle):
            return True
        return include_reference_lines and any(
            ref.contains_text(needle) for ref in self.reference_lines
        )

    def __contains__(self, item: object) -> bool:
        """成员判定: 按**词元相等**判定; ``str`` 抛 ``TypeError``.

        ``LyricLine`` 只迭代词元, 所以 ``"hello" in line`` 没有合理语义;
        文本查找请用 :meth:`contains_text`.
        """
        if isinstance(item, str):
            _reject_ambiguous_contains(self)
        return any(token == item for token in self.content)

    @overload
    def __getitem__(self, index: int) -> LyricToken: ...

    @overload
    def __getitem__(self, index: slice) -> BasicLyricLine: ...

    def __getitem__(self, index: int | slice) -> LyricToken | BasicLyricLine:
        return self.content[index]

    def to_dict(self) -> LyricLineDict:
        return LyricLineDict(
            start=self.start,
            end=self.end,
            content=self.content.to_dict(),
            reference_lines=[rl.to_dict() for rl in self.reference_lines],
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> LyricLine:
        return cls(
            start=data["start"],
            end=data.get("end"),
            content=BasicLyricLine.from_dict(data["content"]),
            reference_lines=[
                BasicLyricLine.from_dict(rl) for rl in data.get("reference_lines", [])
            ],
        )


class Lyrics(Sequence[LyricLine]):
    """一份完整的歌词.

    :class:`Lyrics` 实现 :class:`~collections.abc.Sequence` 协议, 其**自身**就是
    歌词行序列: 可直接 ``for line in lyrics`` 迭代、``len(lyrics)`` 取行数、下标
    或切片访问, 并提供 :meth:`append` / :meth:`extend` / :meth:`insert` /
    :meth:`pop` / :meth:`remove` / :meth:`clear` 与 :meth:`add_line` /
    :meth:`sort_inplace` 等变更入口.

    Note:
        相等性比较: 两份 :class:`Lyrics` 比**行序列 + metadata**; 与普通 ``list``
        比较时只比行 (列表没有 metadata). metadata 的相等性沿用
        :class:`~.metadata.Metadata` 的口径: 比全部条目, 因此同名 key 的重复项与
        标签顺序都算数.

    Note:
        拷贝语义: 构造函数 (``Lyrics(lines)``) 与切片会**深拷贝**行
        (``lyrics[:][0] is lyrics[0]`` 为 ``False``), 而 ``append`` /
        ``extend`` / ``insert`` / ``add_line`` / 下标赋值存**引用**
        (改动行对象会直接反映在 ``lyrics`` 中).

    Note:
        按文本查找用 :meth:`contains_text` / :meth:`find_text` (子串, 区分大小写);
        ``"xxx" in lyrics`` 会抛 :class:`TypeError`; 非 ``str`` 的成员判定按行相等.

    Attributes:
        metadata: 元数据键值对 (如 ``ti``、``ar``、``offset`` 等) , 类型是
            :class:`~.metadata.Metadata` —— 有序、**同名可重复**的映射, 而不是
            裸 ``dict`` (``[ti: A]`` 与 ``[ti: B]`` 都会留下) . 常见 key 的类型
            提示见 :data:`MetadataKey` / :class:`MetadataDict` (库不限制 key 集合) .
    """

    __slots__ = ("_lines", "_metadata")

    def __init__(
        self,
        lines: Iterable[LyricLine] | None = None,
        *,
        metadata: Mapping[str, str]
        | Metadata
        | Iterable[tuple[str, str]]
        | None = None,
    ) -> None:
        self._lines: list[LyricLine] = (
            [i.copy() for i in self._check_lines(lines)] if lines is not None else []
        )
        self.metadata = metadata if metadata is not None else Metadata()

    @staticmethod
    def _check_line(line: object) -> LyricLine:
        if not isinstance(line, LyricLine):
            raise TypeError(f"expected a LyricLine, got {type(line).__name__}")
        return line

    @classmethod
    def _check_lines(cls, lines: object) -> list[LyricLine]:
        if isinstance(lines, (str, bytes, LyricLine)) or not isinstance(
            lines, Iterable
        ):
            raise TypeError(
                f"expected an iterable of LyricLine, got {type(lines).__name__}"
            )
        return [cls._check_line(line) for line in lines]

    @property
    def metadata(self) -> Metadata:
        """元数据 (见类文档的 Attributes)."""
        return self._metadata

    @metadata.setter
    def metadata(
        self,
        value: Mapping[str, str] | Metadata | Iterable[tuple[str, str]],
    ) -> None:
        """赋值时统一转成 :class:`Metadata`.

        保留 ``lyrics.metadata = {"ti": "x"}`` 这种写法, 同时在类型不对时立刻报错.

        Raises:
            ProgrammingError: ``value`` 既不是映射, 也不是 ``(key, value)`` 序列.
        """
        if isinstance(value, (str, bytes)) or not isinstance(
            value, (Mapping, Iterable)
        ):
            raise ProgrammingError(
                "Lyrics.metadata must be a Mapping or an iterable of (key, value) "
                f"pairs, got {type(value).__name__}"
            )
        self._metadata: Metadata = Metadata(value)

    @override
    def __len__(self) -> int:
        return len(self._lines)

    @override
    def __iter__(self) -> Iterator[LyricLine]:
        return iter(self._lines)

    @override
    def __reversed__(self) -> Iterator[LyricLine]:
        return reversed(self._lines)

    @overload
    def __getitem__(self, index: SupportsIndex) -> LyricLine: ...

    @overload
    def __getitem__(self, index: slice) -> Lyrics: ...

    @override
    def __getitem__(self, index: SupportsIndex | slice) -> LyricLine | Lyrics:
        if isinstance(index, slice):
            return Lyrics(self._lines[index], metadata=self.metadata)
        return self._lines[index]

    @overload
    def __setitem__(self, index: SupportsIndex, value: LyricLine) -> None: ...

    @overload
    def __setitem__(self, index: slice, value: Iterable[LyricLine]) -> None: ...

    def __setitem__(
        self, index: SupportsIndex | slice, value: LyricLine | Iterable[LyricLine]
    ) -> None:
        if isinstance(index, slice):
            self._lines[index] = self._check_lines(value)
        else:
            self._lines[index] = self._check_line(value)

    def __delitem__(self, index: SupportsIndex | slice) -> None:
        del self._lines[index]

    def append(self, line: LyricLine) -> None:
        """在末尾追加一行 (存引用, 不自动排序)."""
        self._lines.append(self._check_line(line))

    def extend(self, lines: Iterable[LyricLine]) -> None:
        """在末尾依次追加多行 (存引用, 不自动排序)."""
        self._lines.extend(self._check_lines(lines))

    def insert(self, index: SupportsIndex, line: LyricLine) -> None:
        """在指定位置插入一行 (存引用, 不自动排序)."""
        self._lines.insert(index, self._check_line(line))

    def pop(self, index: SupportsIndex = -1) -> LyricLine:
        """移除并返回指定位置的行."""
        return self._lines.pop(index)

    def remove(self, line: LyricLine) -> None:
        """移除首次出现的相等行."""
        self._lines.remove(line)

    def clear(self) -> None:
        """清空所有歌词行 (保留 metadata)."""
        self._lines.clear()

    def contains_text(self, needle: str) -> bool:
        """任一行 (含参考行) 的文本是否包含 ``needle``.

        子串判定, 区分大小写. 这是"按文本找歌词"的唯一明确入口;
        ``"xxx" in lyrics`` 会抛 :class:`TypeError`; 文本查找用
        :meth:`contains_text` / :meth:`find_text`.
        """
        from .query import contains_text as query_contains_text

        return query_contains_text(self, needle)

    def find_text(self, needle: str) -> list[LyricLine]:
        """返回所有"主行或参考行文本包含 ``needle``"的行.

        Args:
            needle: 要查找的子串 (区分大小写).

        Returns:
            命中的行 (行对象本身, 不是文本), 按现有顺序; 未命中时为 ``[]``.
            用于替换 ``[line for line in lyrics if "xxx" in line.text]`` 这类写法.
        """
        from .query import find_text as query_find_text

        return query_find_text(self, needle)

    def find_regex(
        self,
        pattern: str | re.Pattern[str],
        *,
        include_reference_lines: bool = True,
    ) -> list[LyricLine]:
        """返回所有"主行或参考行匹配 ``pattern``"的行.

        需要正则、忽略大小写、或两者都要时用这个; 纯子串查找用
        :meth:`find_text` 更直白.

        Args:
            pattern: 正则表达式. ``str`` 会被 :func:`re.compile` 编译 (与
                :attr:`ParseOptions.line_filter` 同一取向: 统一按正则理解),
                已编译的 ``re.Pattern`` 原样使用. 想要字面子串请用
                :func:`re.escape` 包一层.
            include_reference_lines: 是否连参考行 (翻译/音译) 一起搜. 默认
                ``True``, 与 :meth:`find_text` 的口径一致.

        Returns:
            命中的行 (行对象本身, 不是文本), 按现有顺序; 未命中时为 ``[]``.

        Note:
            匹配是**逐行**做的, 不会跨行: ``pattern`` 里的 ``\\n`` 永远匹配不到
            (LRC 的换行是行边界, 不是行内字符). 需要行号时用
            ``enumerate(lyrics)`` 配合, 返回的列表不额外带位置信息.

        Note:
            忽略大小写不是单独的参数, 传 ``re.compile(..., re.IGNORECASE)`` 即可 ——
            这样也避免了"同一个方法参数越加越多".
        """
        from .query import find_regex as query_find_regex

        return query_find_regex(
            self, pattern, include_reference_lines=include_reference_lines
        )

    def contains_regex(
        self,
        pattern: str | re.Pattern[str],
        *,
        include_reference_lines: bool = True,
    ) -> bool:
        """是否有任意一行匹配 ``pattern``; 参数语义见 :meth:`find_regex`."""
        return bool(
            self.find_regex(pattern, include_reference_lines=include_reference_lines)
        )

    def lines_in_range(self, start_ms: int, end_ms: int) -> list[LyricLine]:
        """返回与 ``[start_ms, end_ms]`` 有交集的行.

        Args:
            start_ms: 区间起点 (毫秒, 闭区间).
            end_ms: 区间终点 (毫秒, 闭区间).

        Returns:
            命中的主行, 按现有顺序; 参考行不单独返回. 行的 ``end`` 未知时按下一个
            ``start`` 更大的行推断, 最后一行没有 ``end`` 时视为延伸到区间终点.

        Raises:
            ProgrammingError: ``end_ms < start_ms``.
        """
        from .query import lines_in_range as query_lines_in_range

        return query_lines_in_range(self, start_ms, end_ms)

    @override
    def __contains__(self, item: object) -> bool:
        """成员判定: 按**行相等**判定; ``str`` 抛 ``TypeError``.

        Note:
            ``str`` 在歌词容器里容易被误读成文本搜索, 因此直接拒绝; 文本查找
            请用 :meth:`contains_text` / :meth:`find_text`.
        """
        if isinstance(item, str):
            _reject_ambiguous_contains(self)
        return item in self._lines

    @override
    def __eq__(self, other: object) -> bool:
        """相等性: 两份 :class:`Lyrics` 比行序列 + metadata, 与普通 ``list`` 只比行.

        Note:
            metadata 按 :class:`~.metadata.Metadata` 的规则比全部条目, 所以同名
            key 的重复项与标签顺序都算数 (``[ti: A]`` + ``[ar: B]`` 与
            ``[ar: B]`` + ``[ti: A]`` 不相等).
        """
        if isinstance(other, Lyrics):
            return self._lines == other._lines and self.metadata == other.metadata
        if isinstance(other, list):
            return self._lines == other
        return NotImplemented

    def __add__(self, other: object) -> NoReturn:
        """``a + b`` 不支持; 用 :meth:`combine` 合并并显式选择是否保留未匹配行."""
        raise TypeError(
            "`Lyrics +` is removed; use `combine(other, other_as_refline_only=False)`"
        )

    def __iadd__(self, value: object) -> NoReturn:
        """``a += b`` 不支持; 用 :meth:`combine_inplace` 原地合并."""
        raise TypeError(
            "`Lyrics +=` is removed; use "
            "`combine_inplace(value, other_as_refline_only=False)`"
        )

    def combine_inplace(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        other_as_refline_only: bool = True,
    ) -> None:
        """:meth:`combine` 的原地版本: 语义一致, 但直接修改 ``self``.

        Raises:
            TypeError: ``other`` 不是 :class:`Lyrics` 或 ``LyricLine``
                可迭代对象, 或其中混有非 :class:`LyricLine` 元素.
        """
        from .merge import MergeOptions, merge_inplace

        merge_inplace(
            self,
            other,
            options=MergeOptions(other_as_refline_only=other_as_refline_only),
        )

    def combine(
        self, other: Lyrics | Iterable[LyricLine], *, other_as_refline_only: bool = True
    ) -> Lyrics:
        """将另一份 :class:`Lyrics` 合并进当前对象, 返回新实例.

        常见用途是把翻译版本合并到主歌词: 翻译的每一行会被挂在 ``self`` 中
        同 ``start`` 行的 :attr:`LyricLine.reference_lines` 列表里.

        Args:
            other: 要合并进来的另一份 :class:`Lyrics` 或
                :class:`LyricLine` 可迭代对象. 单个 ``LyricLine``、``str`` 以及
                含非 :class:`LyricLine` 元素的可迭代对象 (如 ``dict`` /
                ``bytes`` 或混杂列表) 都会被拒绝.
            other_as_refline_only: 若为 ``True`` (默认) , ``other`` 中在
                ``self`` 里找不到对应时间点的行会被丢弃; 若为 ``False``,
                这些行会被保留为新行.

        Returns:
            合并后的新 :class:`Lyrics` 对象; ``self`` 与 ``other`` 均不受影响.
            ``self`` 中同一 ``start`` 的多行 (如对唱) 全部保留, ``other``
            的行挂到该时间点首次出现的主行上.

        Raises:
            TypeError: ``other`` 不是 :class:`Lyrics` 或 ``LyricLine``
                可迭代对象 (如传入单个 ``LyricLine`` / 字符串 / ``dict``) .
        """
        from .merge import MergeOptions
        from .merge import merge as merge_lyrics

        return merge_lyrics(
            self,
            other,
            options=MergeOptions(other_as_refline_only=other_as_refline_only),
        )

    def merge(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        options: MergeOptions | None = None,
    ) -> Lyrics:
        """按时间戳合并两份歌词, 可选毫秒级容差, 返回新实例.

        Args:
            other: 要合并进来的另一份 :class:`Lyrics` 或
                :class:`LyricLine` 可迭代对象.
            options: 合并策略; ``None`` 使用 :class:`MergeOptions` 的默认值
                (精确匹配, 对不上的行丢弃). 需要容差时传
                ``MergeOptions(tolerance_ms=10)``.

        Returns:
            合并后的新 :class:`Lyrics`; ``self`` 与 ``other`` 均不受影响.

        Note:
            需要精确/模糊匹配统计时用 :meth:`merge_with_report`.
        """
        from .merge import merge as merge_lyrics

        return merge_lyrics(self, other, options=options)

    def merge_with_report(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        options: MergeOptions | None = None,
    ) -> tuple[Lyrics, MergeReport]:
        """同 :meth:`merge`, 同时返回 :class:`MergeReport`."""
        from .merge import merge_with_report as merge_with_report_fn

        return merge_with_report_fn(self, other, options=options)

    def merge_inplace(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        options: MergeOptions | None = None,
    ) -> MergeReport:
        """原地版 :meth:`merge`, 返回合并报告."""
        from .merge import merge_inplace as merge_inplace_fn

        return merge_inplace_fn(self, other, options=options)

    def __copy__(self) -> Lyrics:
        inst = type(self).__new__(type(self))
        inst._lines = self._lines.copy()
        inst._metadata = self._metadata.copy()
        return inst

    def copy(self) -> Lyrics:
        return Lyrics(self, metadata=self.metadata)

    def add_line(self, line: LyricLine, *, sort: bool = True) -> None:
        """追加一行歌词, 默认顺手保持按 :attr:`~LyricLine.start` 有序.

        直接 :meth:`append` / :meth:`insert` 不会自动排序 (见类文档),
        这个方法给出"按时间顺序维护"的安全路径.

        Args:
            line: 要追加的行.
            sort: 为 ``True`` (默认) 时追加完立刻 :meth:`sort_inplace`. 批量构建时
                可以传 ``False`` 攒完再一次排序, 免得每加一行都排一遍.

        Raises:
            TypeError: ``line`` 不是 :class:`LyricLine`.

        Note:
            与 ``append`` 一样存**引用**而不是拷贝: 之后再改动 ``line`` 会直接影响
            本对象. 要隔离请先 ``line.copy()``.
        """
        if not isinstance(line, LyricLine):
            raise TypeError(f"add_line expects a LyricLine, got {type(line).__name__}")
        self._lines.append(line)
        if sort:
            self.sort_inplace()

    def sort_inplace(self) -> None:
        """按 :attr:`~LyricLine.start` **原地稳定**排序.

        稳定性有意义: 同一时间戳的多行 (对唱、重复副歌) 保持原有相对顺序, 与解析器
        折叠重复时间戳时的口径一致.
        """
        self._lines.sort(key=lambda line: line.start)

    def sorted(self) -> Lyrics:
        """返回按 :attr:`~LyricLine.start` 排好序的**副本**, 原对象不动."""
        new = self.copy()
        new.sort_inplace()
        return new

    @classmethod
    def load(cls, fp: TextIO, *, options: ParseOptions | None = None) -> Lyrics:
        """从文件加载 LRC 内容.

        Args:
            fp: LRC 文件指针. 行尾是 LF 还是 CRLF 不影响解析结果; 要探测原文件的
                行尾, 打开时传 ``newline=""`` 并改用 :func:`~.parser.parse_with_report`
                (见 ``ParseReport.line_ending``).
            options: 解析选项.
        """
        return cls.loads(fp.read(), options=options)

    def dump(self, fp: TextIO, *, options: SerializationOptions | None = None) -> None:
        """将当前对象写入文件.

        Args:
            fp: LRC 文件指针. ``options.line_ending="crlf"`` 时请以 ``newline=""``
                打开, 否则 Windows 上会写成 ``\\r\\r\\n``.
            options: 序列化选项.
        """
        fp.write(self.dumps(options=options))

    @classmethod
    def loads(cls, s: str, *, options: ParseOptions | None = None) -> Lyrics:
        """从 LRC 字符串解析出一份 :class:`Lyrics`.

        Args:
            s: LRC 源文本.
            options: 解析选项.
        """
        from .parser import parse_lrc

        return parse_lrc(s, options=options)

    def dumps(self, *, options: SerializationOptions | None = None) -> str:
        """把当前对象序列化为 LRC 字符串.

        Args:
            options: 序列化选项.
        """
        from .serializer import dump_lrc

        return dump_lrc(self, options=options)

    def to_srt(self, *, options: SubtitleOptions | None = None) -> str:
        """把当前对象转换为 SRT (SubRip) 字幕文本.

        Args:
            options: 字幕转换选项.
        """
        from .subtitle import dump_srt

        return dump_srt(self, options=options)

    def to_webvtt(self, *, options: SubtitleOptions | None = None) -> str:
        """把当前对象转换为 WebVTT 字幕文本.

        Args:
            options: 字幕转换选项.
        """
        from .subtitle import dump_webvtt

        return dump_webvtt(self, options=options)

    @classmethod
    def from_srt(cls, s: str) -> Lyrics:
        """从 SRT (SubRip) 字幕文本解析出一份 :class:`Lyrics`.

        Args:
            s: SRT 源文本.
        """
        from .subtitle import parse_srt

        return parse_srt(s)

    @classmethod
    def from_webvtt(cls, s: str) -> Lyrics:
        """从 WebVTT 字幕文本解析出一份 :class:`Lyrics`.

        Args:
            s: WebVTT 源文本.
        """
        from .subtitle import parse_webvtt

        return parse_webvtt(s)

    def apply_delta(self, ms: int) -> Lyrics:
        """深拷贝当前对象并在新副本上应用时间偏移, 返回新对象.

        该方法**不修改**原始对象, 而是返回一个时间戳已被整体偏移的新
        :class:`Lyrics`.

        这里的 ms 直接加在时间戳上, 所以用了 delta 这个词而不是 offset.

        若偏移后存在任何时间戳 < 0, 直接抛出 :class:`TimestampUnderflowError`,
        由调用方自行处理 (例如先从 ``metadata.offset`` 读取值再传入).

        Args:
            ms: 要加到每个时间戳上的毫秒数.

        Returns:
            应用了偏移后的新 :class:`Lyrics` 对象.

        Raises:
            ProgrammingError: ``ms`` 不是整数 (含 ``bool``).
            TimestampUnderflowError: 偏移后会导致某个时间戳变为负数.
        """
        from .offset import apply_delta, iter_all_timestamps

        if isinstance(ms, bool) or not isinstance(ms, int):
            raise ProgrammingError(f"delta must be an int, got {type(ms).__name__}")

        if ms == 0:
            return self.copy()

        # 先做下溢检测, 避免异常路径上的 deepcopy 浪费
        all_times = list(iter_all_timestamps(self))
        if all_times:
            min_time = min(all_times)
            if min_time + ms < 0:
                raise TimestampUnderflowError(
                    f"Applying offset={ms}ms would make minimum "
                    f"timestamp {min_time}ms negative"
                )

        result = self.copy()
        apply_delta(result, ms)
        return result

    def apply_metadata_offset(
        self,
        *,
        positive_means: OffsetPositiveMeans,
        clear_metadata: bool = True,
    ) -> Lyrics:
        """读取 ``metadata["offset"]`` 并应用到时间戳, 返回新对象.

        必须通过 ``positive_means`` 显式指定正值方向 (``"earlier"`` 为社区主流
        口径, 正值让歌词提前; ``"later"`` 为正值让歌词延后). 详见
        :func:`~.offset.apply_metadata_offset`.

        Args:
            positive_means: ``[offset: +N]`` 的方向语义, 无默认值.
            clear_metadata: 应用后是否删除返回副本中的 ``offset`` 元数据,
                默认 ``True``, 避免播放器再次偏移.

        Returns:
            应用偏移后的新 :class:`Lyrics`; 原歌词不含 ``offset`` 时返回深拷贝.

        Raises:
            ProgrammingError: 参数非法.
            InvalidLyricsError: ``metadata["offset"]`` 不是合法整数.
            TimestampUnderflowError: 偏移后会导致某个时间戳变为负数.
        """
        from .offset import apply_metadata_offset as apply_metadata_offset_fn

        return apply_metadata_offset_fn(
            self,
            positive_means=positive_means,
            clear_metadata=clear_metadata,
        )

    def __lshift__(self, ms: int) -> Lyrics:
        """左移运算符: ``lyrics << ms`` 等价于 ``lyrics.apply_delta(-ms)``.

        语义: 正数 → 歌词提前出现.
        """
        if isinstance(ms, bool) or not isinstance(ms, int):
            return NotImplemented
        return self.apply_delta(-ms)

    def __rshift__(self, ms: int) -> Lyrics:
        """右移运算符: ``lyrics >> ms`` 等价于 ``lyrics.apply_delta(ms)``.

        语义: 正数 → 歌词延后出现.
        """
        if isinstance(ms, bool) or not isinstance(ms, int):
            return NotImplemented
        return self.apply_delta(ms)

    def __str__(self) -> str:
        return self.dumps()

    def __repr__(self) -> str:
        """紧凑 repr: 行数 + metadata, 不铺开全部行.

        Note:
            调试用, 不追求可 ``eval()``. 铺开行会让一份几百行的歌词把终端刷满, 所以
            这里只给规模与 metadata (后者用 :class:`~.metadata.Metadata` 自己的
            repr, 同名重复项不会被折叠掉).
        """
        return f"Lyrics(lines={len(self)}, metadata={self.metadata!r})"

    def validate(
        self,
        *,
        options: ValidationOptions | None = None,
    ) -> list[ValidationIssue]:
        """验证歌词数据一致性, 返回问题列表.

        委托给 :func:`~.validation.validate_lyrics` 做纯数据校验,
        本方法额外处理 ``strict`` 行为.

        Args:
            options: 验证选项. ``strict=True`` 时遇到 error 级别问题
                会抛出 :class:`~.exceptions.InvalidLyricsError`.
        """
        from .validation import validate_lyrics

        issues = validate_lyrics(self)
        if options and options.strict:
            errors = [i for i in issues if i.severity == "error"]
            if errors:
                from .exceptions import InvalidLyricsError

                raise InvalidLyricsError(
                    f"Validation failed with {len(errors)} error(s): "
                    + "; ".join(f"[{e.code}] {e.message}" for e in errors)
                )
        return issues

    def to_dict(self) -> LyricsDict:
        """导出为普通 dict (metadata 走**有损**的 dict 视角).

        Note:
            ``metadata`` 里的同名重复项在 ``LyricsDict`` 里表达不了, 只保留最后
            一次出现的值 (与 0.4.x 的裸 ``dict`` 行为一致). 要无损导出请用
            ``lyrics.metadata.to_pairs()``.
        """
        return LyricsDict(
            metadata=self.metadata.to_dict(),
            lines=[line.to_dict() for line in self],
        )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Lyrics:
        metadata = data.get("metadata")
        metadata = Metadata(metadata) if isinstance(metadata, Mapping) else Metadata()
        return cls(
            lines=[
                LyricLine.from_dict(line_data) for line_data in data.get("lines", [])
            ],
            metadata=metadata,
        )
