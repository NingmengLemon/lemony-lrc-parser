"""词元与行级数据模型 (:class:`LyricToken` / :class:`BasicLyricLine` / :class:`LyricLine`)."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, NoReturn, SupportsIndex, TypedDict, overload

from typing_extensions import override

from .._utils import DC_SLOTS
from ..exceptions import ProgrammingError

__all__ = [
    "BasicLyricLine",
    "LyricLine",
    "LyricLineDict",
    "LyricToken",
    "LyricTokenDict",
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
            :class:`~.models.Lyrics` 的口径一致).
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
            下一行开始"的语义时用 :class:`~.models.ParseOptions` 的
            ``fill_implicit_line_end``, 或导出字幕时交给
            :class:`~.models.SubtitleOptions` 推断 (见 :mod:`~.subtitle`).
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
                (:meth:`~.models.Lyrics.contains_text` 默认搜全部).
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
