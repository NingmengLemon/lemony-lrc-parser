"""时间偏移工具.

提供 :func:`apply_delta` 对 :class:`.models.Lyrics` 内所有时间戳做原地偏移,
:func:`apply_metadata_offset` 显式应用 ``metadata["offset"]``, 以及
:func:`iter_all_timestamps` / :func:`min_timestamp` / :func:`max_timestamp`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Literal

from ._utils import parse_signed_int
from .exceptions import InvalidLyricsError, ProgrammingError, TimestampUnderflowError
from .models import BasicLyricLine, Lyrics

#: ``[offset:]`` 正值的方向语义:
#:
#: * ``"earlier"``: 社区文档与主流实现口径, ``[offset: +500]`` 表示歌词整体提前 500ms
#:   (时间戳 ``-= 500``).
#: * ``"later"``: 反向口径, ``[offset: +500]`` 表示歌词整体延后 500ms
#:   (时间戳 ``+= 500``).
OffsetPositiveMeans = Literal["earlier", "later"]

#: 时间偏移导致负时间戳时的处理策略:
#:
#: * ``"raise"`` (默认): 抛出 :class:`~.exceptions.TimestampUnderflowError`.
#: * ``"clamp"``: 将下溢的时间戳截断到 ``0``; 原本 ``end > start`` 的行或词元
#:   若因截断退化到 ``end <= start`` (两端均被夹到 ``0``), 则清除该退化的
#:   ``end`` (设为 ``None``), 保持结果通过 :func:`~.validation.validate_lyrics`.
UnderflowPolicy = Literal["raise", "clamp"]

__all__ = [
    "OffsetPositiveMeans",
    "UnderflowPolicy",
    "apply_delta",
    "apply_metadata_offset",
    "iter_all_timestamps",
    "max_timestamp",
    "min_timestamp",
]


def _validate_underflow_policy(on_underflow: object) -> None:
    if on_underflow not in ("raise", "clamp"):
        raise ProgrammingError(
            f"on_underflow must be 'raise' or 'clamp', got {on_underflow!r}"
        )


def apply_metadata_offset(
    lyrics: Lyrics,
    *,
    positive_means: OffsetPositiveMeans,
    clear_metadata: bool = True,
    on_underflow: UnderflowPolicy = "raise",
) -> Lyrics:
    """读取 ``lyrics.metadata["offset"]`` 并将其固化到时间戳中, 返回新对象.

    LRC 没有统一的 ``[offset:]`` 符号标准, 因此要求调用方通过 ``positive_means``
    显式声明正值的含义, 不设默认值.

    Args:
        lyrics: 源歌词对象 (不会被修改).
        positive_means: ``"earlier"`` 表示正值让歌词提前 (时间戳减 offset, 社区
            主流口径); ``"later"`` 表示正值让歌词延后 (时间戳加 offset).
        clear_metadata: 为 ``True`` (默认) 时从返回副本的 ``metadata`` 中删除
            ``offset``, 避免写回后被播放器重复应用.
        on_underflow: 偏移后出现负时间戳时的处理策略. ``"raise"`` (默认) 抛出
            :class:`~.exceptions.TimestampUnderflowError`; ``"clamp"`` 将下溢的
            时间戳夹到 ``0`` (常见于把制作人员信息写在 ``[00:00.000]`` 的曲库).

    Returns:
        应用偏移后的新 :class:`Lyrics`; 原歌词不含 ``offset`` 时直接返回深拷贝.

    Raises:
        ProgrammingError: ``positive_means``、``clear_metadata`` 或
            ``on_underflow`` 非法.
        InvalidLyricsError: ``metadata["offset"]`` 无法解析为整数.
        TimestampUnderflowError: ``on_underflow="raise"`` 且偏移后存在负时间戳.
    """
    if positive_means not in ("earlier", "later"):
        raise ProgrammingError(
            f"positive_means must be 'earlier' or 'later', got {positive_means!r}"
        )
    if not isinstance(clear_metadata, bool):
        raise ProgrammingError(
            f"clear_metadata must be a bool, got {type(clear_metadata).__name__}"
        )
    _validate_underflow_policy(on_underflow)

    raw_offset = lyrics.metadata.get("offset")
    if raw_offset is None:
        return lyrics.copy()

    offset_ms = parse_signed_int(raw_offset)
    if offset_ms is None:
        raise InvalidLyricsError(f"Invalid metadata.offset value: {raw_offset!r}")

    delta = -offset_ms if positive_means == "earlier" else offset_ms
    shifted = _shift_lyrics(lyrics, delta, on_underflow=on_underflow)
    if clear_metadata:
        del shifted.metadata["offset"]
    return shifted


def max_timestamp(lyrics: Lyrics) -> int | None:
    """获取所有时间戳中的最大值; 歌词不含时间戳时返回 ``None``."""
    return max(iter_all_timestamps(lyrics), default=None)


def min_timestamp(lyrics: Lyrics) -> int | None:
    """获取所有时间戳中的最小值; 歌词不含时间戳时返回 ``None``."""
    return min(iter_all_timestamps(lyrics), default=None)


def _shift_lyrics(
    lyrics: Lyrics, ms: int, *, on_underflow: UnderflowPolicy = "raise"
) -> Lyrics:
    """深拷贝 ``lyrics`` 并应用时间偏移 ``ms``, 供 :meth:`Lyrics.apply_delta` 调用."""
    if isinstance(ms, bool) or not isinstance(ms, int):
        raise ProgrammingError(f"delta must be an int, got {type(ms).__name__}")
    _validate_underflow_policy(on_underflow)

    if ms == 0:
        return lyrics.copy()

    if on_underflow == "clamp":
        result = lyrics.copy()
        _apply_clamped_delta(result, ms)
        return result

    # 先做下溢检测, 避免异常路径上的拷贝浪费
    min_time = min_timestamp(lyrics)
    if min_time is not None and min_time + ms < 0:
        raise TimestampUnderflowError(
            f"Applying offset={ms}ms would make minimum timestamp {min_time}ms negative"
        )

    result = lyrics.copy()
    apply_delta(result, ms)
    return result


def _clamp_end(
    orig_start: int, orig_end: int, new_start: int, delta: int
) -> int | None:
    """对区间结束时间偏移并截断到 0; 原有效区间被夹成 ``end <= start`` 时清为 ``None``."""
    new_end = max(0, orig_end + delta)
    if orig_end > orig_start and new_end <= new_start:
        return None
    return new_end


def _apply_clamped_delta(lyrics: Lyrics, delta: int) -> None:
    """原地应用偏移并将下溢时间戳夹到 0, 退化的 ``end`` 清为 ``None``."""
    for line in lyrics:
        orig_start = line.start
        orig_end = line.end
        line.start = max(0, orig_start + delta)
        if orig_end is not None:
            line.end = _clamp_end(orig_start, orig_end, line.start, delta)
        _apply_clamped_word_delta(
            line.content,
            delta,
            line_orig_start=orig_start,
            line_new_start=line.start,
        )
        for refline in line.reference_lines:
            _apply_clamped_word_delta(
                refline,
                delta,
                line_orig_start=orig_start,
                line_new_start=line.start,
            )


def _apply_clamped_word_delta(
    words: BasicLyricLine,
    delta: int,
    *,
    line_orig_start: int,
    line_new_start: int,
) -> None:
    for word in words:
        orig_start = word.start
        orig_end = word.end
        if orig_start is not None:
            word.start = max(0, orig_start + delta)
        if orig_end is not None:
            eff_orig_start = orig_start if orig_start is not None else line_orig_start
            eff_new_start = word.start if word.start is not None else line_new_start
            word.end = _clamp_end(eff_orig_start, orig_end, eff_new_start, delta)


def apply_delta(lyrics: Lyrics, delta: int) -> None:
    """将所有时间戳增加 ``delta`` ms

    注意此处为底层函数没有下溢保护, 且为原地修改"""
    for line in lyrics:
        line.start += delta
        if line.end is not None:
            line.end += delta
        _apply_word_delta(line.content, delta)
        for refline in line.reference_lines:
            _apply_word_delta(refline, delta)


def _apply_word_delta(words: BasicLyricLine, delta: int) -> None:
    for word in words:
        if word.start is not None:
            word.start += delta
        if word.end is not None:
            word.end += delta


def iter_all_timestamps(lyrics: Lyrics) -> Iterator[int]:
    """迭代 :class:`Lyrics` 中出现过的所有时间戳 (含参考行)."""
    for line in lyrics:
        yield line.start
        if line.end is not None:
            yield line.end
        yield from _iter_word_timestamps(line.content)
        for refline in line.reference_lines:
            yield from _iter_word_timestamps(refline)


def _iter_word_timestamps(words: BasicLyricLine) -> Iterator[int]:
    """从一个 word 序列中迭代出所有非空时间戳."""
    for word in words:
        if word.start is not None:
            yield word.start
        if word.end is not None:
            yield word.end
