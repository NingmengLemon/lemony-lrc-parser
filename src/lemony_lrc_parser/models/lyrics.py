"""顶层歌词容器与聚合入口 (:class:`Lyrics`).

本模块采用**充血模型**: :class:`Lyrics` 除承载数据外, 还聚合了解析、序列化、
字幕互转、查询、合并、校验与时间偏移等操作方法. 这些操作的具体实现分散在
:mod:`~.parser`、:mod:`~.serializer`、:mod:`~.subtitle`、:mod:`~.query`、
:mod:`~.merge`、:mod:`~.validation`、:mod:`~.offset` 中, 由 :class:`Lyrics`
的方法通过函数级延迟导入委托调用.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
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

from ..exceptions import ProgrammingError
from ..metadata import Metadata
from .line import LyricLine, LyricLineDict, _reject_ambiguous_contains
from .options import ParseOptions, SerializationOptions, SubtitleOptions

if TYPE_CHECKING:
    from ..merge import MergeOptions, MergeReport
    from ..offset import OffsetPositiveMeans, UnderflowPolicy
    from ..validation import ValidationIssue, ValidationOptions

__all__ = [
    "Lyrics",
    "LyricsDict",
]


class LyricsDict(TypedDict):
    """:meth:`Lyrics.to_dict` 的返回结构."""

    metadata: dict[str, str]
    lines: list[LyricLineDict]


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
            提示见 :data:`~.metadata.MetadataKey` / :class:`~.metadata.MetadataDict`
            (库不限制 key 集合) .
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
        from ..query import contains_text as query_contains_text

        return query_contains_text(self, needle)

    def find_text(self, needle: str) -> list[LyricLine]:
        """返回所有"主行或参考行文本包含 ``needle``"的行.

        Args:
            needle: 要查找的子串 (区分大小写).

        Returns:
            命中的行 (行对象本身, 不是文本), 按现有顺序; 未命中时为 ``[]``.
            用于替换 ``[line for line in lyrics if "xxx" in line.text]`` 这类写法.
        """
        from ..query import find_text as query_find_text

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
        from ..query import find_regex as query_find_regex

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
        from ..query import lines_in_range as query_lines_in_range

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
        from ..merge import MergeOptions, merge_inplace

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
        from ..merge import MergeOptions
        from ..merge import merge as merge_lyrics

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
        from ..merge import merge as merge_lyrics

        return merge_lyrics(self, other, options=options)

    def merge_with_report(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        options: MergeOptions | None = None,
    ) -> tuple[Lyrics, MergeReport]:
        """同 :meth:`merge`, 同时返回 :class:`MergeReport`."""
        from ..merge import merge_with_report as merge_with_report_fn

        return merge_with_report_fn(self, other, options=options)

    def merge_inplace(
        self,
        other: Lyrics | Iterable[LyricLine],
        *,
        options: MergeOptions | None = None,
    ) -> MergeReport:
        """原地版 :meth:`merge`, 返回合并报告."""
        from ..merge import merge_inplace as merge_inplace_fn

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
        from ..parser import parse_lrc

        return parse_lrc(s, options=options)

    def dumps(self, *, options: SerializationOptions | None = None) -> str:
        """把当前对象序列化为 LRC 字符串.

        Args:
            options: 序列化选项.
        """
        from ..serializer import dump_lrc

        return dump_lrc(self, options=options)

    def to_srt(self, *, options: SubtitleOptions | None = None) -> str:
        """把当前对象转换为 SRT (SubRip) 字幕文本.

        Args:
            options: 字幕转换选项.
        """
        from ..subtitle import dump_srt

        return dump_srt(self, options=options)

    def to_webvtt(self, *, options: SubtitleOptions | None = None) -> str:
        """把当前对象转换为 WebVTT 字幕文本.

        Args:
            options: 字幕转换选项.
        """
        from ..subtitle import dump_webvtt

        return dump_webvtt(self, options=options)

    @classmethod
    def from_srt(cls, s: str) -> Lyrics:
        """从 SRT (SubRip) 字幕文本解析出一份 :class:`Lyrics`.

        Args:
            s: SRT 源文本.
        """
        from ..subtitle import parse_srt

        return parse_srt(s)

    @classmethod
    def from_webvtt(cls, s: str) -> Lyrics:
        """从 WebVTT 字幕文本解析出一份 :class:`Lyrics`.

        Args:
            s: WebVTT 源文本.
        """
        from ..subtitle import parse_webvtt

        return parse_webvtt(s)

    def apply_delta(
        self,
        ms: int,
        *,
        on_underflow: UnderflowPolicy = "raise",
    ) -> Lyrics:
        """深拷贝当前对象并在新副本上应用时间偏移, 返回新对象.

        该方法**不修改**原始对象, 而是返回一个时间戳已被整体偏移的新
        :class:`Lyrics`.

        这里的 ms 直接加在时间戳上, 所以用了 delta 这个词而不是 offset.

        Args:
            ms: 要加到每个时间戳上的毫秒数.
            on_underflow: 偏移后出现负时间戳时的处理策略. ``"raise"`` (默认)
                直接抛出 :class:`~.exceptions.TimestampUnderflowError`;
                ``"clamp"`` 将下溢时间戳夹到 ``0`` (原本 ``end > start`` 但因
                夹紧退化到 ``end <= start`` 的行或词元, 其 ``end`` 清为
                ``None``).

        Returns:
            应用了偏移后的新 :class:`Lyrics` 对象.

        Raises:
            ProgrammingError: ``ms`` 不是整数 (含 ``bool``), 或 ``on_underflow``
                非法.
            TimestampUnderflowError: ``on_underflow="raise"`` 且偏移后存在负时间戳.
        """
        from ..offset import _shift_lyrics

        return _shift_lyrics(self, ms, on_underflow=on_underflow)

    def apply_metadata_offset(
        self,
        *,
        positive_means: OffsetPositiveMeans,
        clear_metadata: bool = True,
        on_underflow: UnderflowPolicy = "raise",
    ) -> Lyrics:
        """读取 ``metadata["offset"]`` 并应用到时间戳, 返回新对象.

        必须通过 ``positive_means`` 显式指定正值方向 (``"earlier"`` 为社区主流
        口径, 正值让歌词提前; ``"later"`` 为正值让歌词延后). 详见
        :func:`~.offset.apply_metadata_offset`.

        Args:
            positive_means: ``[offset: +N]`` 的方向语义, 无默认值.
            clear_metadata: 应用后是否删除返回副本中的 ``offset`` 元数据,
                默认 ``True``, 避免播放器再次偏移.
            on_underflow: 偏移后出现负时间戳时的处理策略 (``"raise"`` 或
                ``"clamp"``), 默认 ``"raise"``.

        Returns:
            应用偏移后的新 :class:`Lyrics`; 原歌词不含 ``offset`` 时返回深拷贝.

        Raises:
            ProgrammingError: 参数非法.
            InvalidLyricsError: ``metadata["offset"]`` 不是合法整数.
            TimestampUnderflowError: ``on_underflow="raise"`` 且偏移后存在负时间戳.
        """
        from ..offset import apply_metadata_offset as apply_metadata_offset_fn

        return apply_metadata_offset_fn(
            self,
            positive_means=positive_means,
            clear_metadata=clear_metadata,
            on_underflow=on_underflow,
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
        from ..validation import validate_lyrics

        issues = validate_lyrics(self)
        if options and options.strict:
            errors = [i for i in issues if i.severity == "error"]
            if errors:
                from ..exceptions import InvalidLyricsError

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
