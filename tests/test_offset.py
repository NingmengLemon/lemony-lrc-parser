"""测试 Lyrics.apply_delta 方法和偏移运算符.

语义统一为: 正数 → 歌词延后出现; 负数 → 歌词提前出现.
负偏移导致下溢时直接报错, 由用户自行处理.
"""

from __future__ import annotations

import pytest

from lemony_lrc_parser import Lyrics
from lemony_lrc_parser.exceptions import TimestampUnderflowError
from lemony_lrc_parser.offset import max_timestamp, min_timestamp
from lemony_lrc_parser.parser import parse_lrc as parse_file
from lemony_lrc_parser.serializer import dump_lrc as construct_lrc

_SAMPLE_LRC = """\
[ti: test]
[ar: someone]
[offset: 500]
[00:05.000]<00:05.000>hello<00:06.000>world<00:07.000>
[00:10.000]<00:10.000>second<00:11.500>line<00:12.000>
"""


class TestTimestampBounds:
    """测试时间戳上下界聚合函数."""

    def test_empty_lyrics_returns_none(self) -> None:
        """空歌词没有时间戳时，上下界均返回 None."""
        lyrics = Lyrics()

        assert min_timestamp(lyrics) is None
        assert max_timestamp(lyrics) is None


class TestApplyOffset:
    """针对 Lyrics.apply_delta 方法的测试."""

    def test_positive_offset_applied(self) -> None:
        """ms=500 时, 所有时间标签应增加 500ms."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly.apply_delta(500)
        out = construct_lrc(shifted)

        # 原 5000ms -> 5500ms (line.start), 默认 3 位小数 = 毫秒 500
        assert "[00:05.500]" in out
        # 原 10000ms -> 10500ms (line.start)
        assert "[00:10.500]" in out
        # 原 11500ms -> 12000ms (中间的 word tag, 保持尖括号)
        assert "<00:12.000>" in out
        # 原 7000ms -> 7500ms (行尾标签, 方括号)
        assert "[00:07.500]" in out
        # 原 12000ms -> 12500ms (line.end)
        assert "[00:12.500]" in out

    def test_negative_offset_applied(self) -> None:
        """负 ms 应让时间标签整体减小."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly.apply_delta(-2000)
        out = construct_lrc(shifted)

        # 5000 + (-2000) = 3000
        assert "[00:03.000]" in out
        # 10000 + (-2000) = 8000
        assert "[00:08.000]" in out

    def test_negative_offset_overflow_raises(self) -> None:
        """负偏移超过最小时间标签时应直接报错."""
        ly = parse_file(_SAMPLE_LRC)
        with pytest.raises(
            TimestampUnderflowError, match="would make minimum timestamp"
        ):
            ly.apply_delta(-6000)

    def test_offset_exactly_equal_to_min_time(self) -> None:
        """偏移恰好等于 -min_time 时, 最小标签应变为 0."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly.apply_delta(-5000)
        out = construct_lrc(shifted)

        # 原 5000 + (-5000) = 0
        assert "[00:00.000]" in out
        # 原 10000 + (-5000) = 5000
        assert "[00:05.000]" in out

    def test_original_not_mutated(self) -> None:
        """apply_delta 不应修改原始对象."""
        ly = parse_file(_SAMPLE_LRC)
        _ = ly.apply_delta(-2000)

        # 原始对象应保持不变
        assert ly[0].start == 5000
        assert ly.metadata.get("offset") == "500"

    def test_zero_offset_returns_copy(self) -> None:
        """ms=0 时应返回深拷贝, 时间戳不变."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly.apply_delta(0)
        out = construct_lrc(shifted)

        # 时间标签原样
        assert "[00:05.000]" in out
        assert "[00:10.000]" in out
        # 是不同对象
        assert shifted is not ly

    def test_multiple_calls_independent(self) -> None:
        """多次调用 apply_delta 应各自返回新对象, 不影响原始对象."""
        ly = parse_file(_SAMPLE_LRC)
        _ = ly.apply_delta(100)
        _ = ly.apply_delta(200)
        _ = ly.apply_delta(300)
        # 原始对象始终不变
        assert ly[0].start == 5000
        assert ly.metadata.get("offset") == "500"


class TestShiftOperators:
    """测试 ``<<`` / ``>>`` 运算符."""

    def test_rshift_positive_delays(self) -> None:
        """``>>`` 正数 → 歌词延后."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly >> 500
        out = construct_lrc(shifted)

        # 5500ms, 10500ms (默认 3 位小数)
        assert "[00:05.500]" in out
        assert "[00:10.500]" in out

    def test_lshift_positive_advances(self) -> None:
        """``<<`` 正数 → 歌词提前."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = ly << 2000
        out = construct_lrc(shifted)

        assert "[00:03.000]" in out
        assert "[00:08.000]" in out

    def test_lshift_overflow_raises(self) -> None:
        """``<<`` 导致下溢时应报错."""
        ly = parse_file(_SAMPLE_LRC)
        with pytest.raises(
            TimestampUnderflowError, match="would make minimum timestamp"
        ):
            _ = ly << 6000

    def test_operator_equivalence(self) -> None:
        """运算符与 apply_delta 语义一致."""
        ly = parse_file(_SAMPLE_LRC)

        assert (ly >> 500).dumps() == ly.apply_delta(500).dumps()
        assert (ly << 500).dumps() == ly.apply_delta(-500).dumps()

    def test_chained_shifts(self) -> None:
        """链式调用."""
        ly = parse_file(_SAMPLE_LRC)
        shifted = (ly >> 100) >> 200
        out = construct_lrc(shifted)

        # 5000 + 100 + 200 = 5300 → 毫秒 300
        assert "[00:05.300]" in out

    def test_original_unaffected_by_operators(self) -> None:
        """运算符不修改原始对象."""
        ly = parse_file(_SAMPLE_LRC)
        _ = ly >> 500
        _ = ly << 500

        assert ly[0].start == 5000


class TestLrcOffsetConvention:
    """LRC 的 ``[offset:...]`` 与 ``apply_delta()`` 的**符号相反**.

    调研见 ``docs/research/offset.md``: 社区文档
    (Wikipedia / MobileRead) 与实现 (Lyricify ``StartTime -= offset``) 都认定
    ``offset: +N`` = "歌词整体提前 N 毫秒", 即时间戳 ``-= N``; 而本库的
    ``apply_delta(+ms)`` 是"时间戳 ``+= ms``"(更晚). 因此从 metadata 应用
    offset 的写法是 ``apply_delta(-offset)`` —— 这几条测试把它固定下来.
    """

    def test_positive_lrc_offset_makes_lyrics_appear_earlier(self) -> None:
        lyrics = Lyrics.loads("[offset: 500]\n[00:05.000]hi\n")

        shifted = lyrics.apply_delta(-int(lyrics.metadata["offset"]))

        assert shifted[0].start == 4500  # 提前 500ms

    def test_negative_lrc_offset_makes_lyrics_appear_later(self) -> None:
        lyrics = Lyrics.loads("[offset: -500]\n[00:05.000]hi\n")

        shifted = lyrics.apply_delta(-int(lyrics.metadata["offset"]))

        assert shifted[0].start == 5500  # 延后 500ms

    def test_delta_sign_is_the_opposite(self) -> None:
        """同一份歌词上两个入口方向相反 —— 这就是必须写进文档的原因."""
        lyrics = Lyrics.loads("[00:05.000]hi\n")

        assert lyrics.apply_delta(500)[0].start == 5500
        assert lyrics.apply_delta(-500)[0].start == 4500


class TestApplyMetadataOffset:
    """``apply_metadata_offset``: 显式指定方向的 ``[offset:]`` 应用 helper."""

    def test_positive_means_earlier_clears_metadata_by_default(self) -> None:
        lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")

        shifted = lyrics.apply_metadata_offset(positive_means="earlier")

        assert shifted[0].start == 9500
        assert "offset" not in shifted.metadata
        # 原对象不受影响
        assert lyrics[0].start == 10_000
        assert lyrics.metadata["offset"] == "500"

    def test_positive_means_later(self) -> None:
        lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")

        shifted = lyrics.apply_metadata_offset(positive_means="later")

        assert shifted[0].start == 10_500
        assert "offset" not in shifted.metadata

    def test_negative_offset_value(self) -> None:
        lyrics = Lyrics.loads("[offset: -500]\n[00:10.000]hello\n")

        assert lyrics.apply_metadata_offset(positive_means="earlier")[0].start == 10_500
        assert lyrics.apply_metadata_offset(positive_means="later")[0].start == 9500

    def test_keep_metadata_when_clear_metadata_is_false(self) -> None:
        lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")

        shifted = lyrics.apply_metadata_offset(
            positive_means="earlier", clear_metadata=False
        )

        assert shifted[0].start == 9500
        assert shifted.metadata["offset"] == "500"

    def test_missing_offset_returns_independent_copy(self) -> None:
        lyrics = Lyrics.loads("[ti: Song]\n[00:10.000]hello\n")

        shifted = lyrics.apply_metadata_offset(positive_means="earlier")

        assert shifted is not lyrics
        assert shifted == lyrics
        shifted[0].start = 1000
        assert lyrics[0].start == 10_000

    def test_duplicate_offset_uses_last_and_clears_all(self) -> None:
        lyrics = Lyrics.loads("[offset: 100]\n[offset: 500]\n[00:10.000]hello\n")

        shifted = lyrics.apply_metadata_offset(positive_means="earlier")

        assert shifted[0].start == 9500
        assert shifted.metadata.getlist("offset") == []

    def test_invalid_offset_raises_invalid_lyrics_error(self) -> None:
        from lemony_lrc_parser.exceptions import InvalidLyricsError

        for bad in ("abc", "", "1_000", "５００"):
            lyrics = Lyrics.loads(f"[offset: {bad}]\n[00:10.000]hello\n")
            with pytest.raises(InvalidLyricsError, match="metadata.offset"):
                lyrics.apply_metadata_offset(positive_means="earlier")
            issues = [i for i in lyrics.validate() if i.code == "offset-not-int"]
            assert len(issues) == 1, bad

    def test_signed_and_zero_offset_values(self) -> None:
        plus = Lyrics.loads("[offset: +500]\n[00:10.000]hello\n")
        assert plus.apply_metadata_offset(positive_means="earlier")[0].start == 9500

        zero = Lyrics.loads("[offset: 0]\n[00:10.000]hello\n")
        shifted = zero.apply_metadata_offset(positive_means="earlier")
        assert shifted[0].start == 10_000
        assert "offset" not in shifted.metadata

    def test_underflow_raises_timestamp_underflow_error(self) -> None:
        lyrics = Lyrics.loads("[offset: 5000]\n[00:01.000]hello\n")

        with pytest.raises(TimestampUnderflowError):
            lyrics.apply_metadata_offset(positive_means="earlier")

    def test_requires_explicit_valid_positive_means(self) -> None:
        from lemony_lrc_parser.exceptions import ProgrammingError

        lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")

        with pytest.raises(TypeError):
            lyrics.apply_metadata_offset()  # ty: ignore[missing-argument]
        with pytest.raises(ProgrammingError, match="positive_means"):
            lyrics.apply_metadata_offset(positive_means="forward")  # ty: ignore[invalid-argument-type]
        with pytest.raises(ProgrammingError, match="clear_metadata"):
            lyrics.apply_metadata_offset(
                positive_means="earlier",
                clear_metadata="yes",  # ty: ignore[invalid-argument-type]
            )
        with pytest.raises(ProgrammingError, match="clear_metadata"):
            lyrics.apply_metadata_offset(
                positive_means="earlier",
                clear_metadata=1,  # ty: ignore[invalid-argument-type]
            )

    def test_top_level_export(self) -> None:
        import lemony_lrc_parser as llp

        assert hasattr(llp, "OffsetPositiveMeans")
        assert hasattr(llp, "UnderflowPolicy")
        lyrics = llp.loads("[offset: 500]\n[00:10.000]hello\n")
        shifted = llp.apply_metadata_offset(lyrics, positive_means="earlier")
        assert shifted[0].start == 9500
        assert "offset" not in shifted.metadata


class TestUnderflowClamp:
    """``on_underflow="clamp"`` 在 ``apply_delta`` 与 ``apply_metadata_offset`` 的行为."""

    def test_clamp_zero_ms_credits_and_shift_later_lines(self) -> None:
        lrc = (
            "[00:00.000]作词 : A\n"
            "[00:00.000]作曲 : B\n"
            "[00:00.200]编曲 : C\n"
            "[00:05.000]第一句\n"
        )
        lyrics = Lyrics.loads(lrc)

        shifted = lyrics.apply_delta(-500, on_underflow="clamp")

        # 同为 0ms 的前两行在解析时折叠为主行 + 参考行, 200ms 一行被夹到 0ms
        assert [line.start for line in shifted] == [0, 0, 4500]
        assert shifted[0].text == "作词 : A"
        assert [ref.text for ref in shifted[0].reference_lines] == ["作曲 : B"]
        assert shifted[1].text == "编曲 : C"
        assert not [i for i in shifted.validate() if i.severity == "error"]
        # 原对象不受影响
        assert [line.start for line in lyrics] == [0, 200, 5000]

    def test_clamp_clears_degenerate_line_end_and_keeps_straddling_end(self) -> None:
        from lemony_lrc_parser import ParseOptions, parse_with_report

        lrc = (
            "[00:00.000]credits[00:00.500]\n"
            "[00:00.200]straddling[00:02.000]\n"
            "[00:03.000]later[00:04.000]\n"
        )
        lyrics = Lyrics.loads(lrc)

        shifted = lyrics.apply_delta(-1000, on_underflow="clamp")

        assert (shifted[0].start, shifted[0].end) == (0, None)
        assert shifted[0].content[0].end is None
        assert (shifted[1].start, shifted[1].end) == (0, 1000)
        assert (shifted[2].start, shifted[2].end) == (2000, 3000)
        assert not [i for i in shifted.validate() if i.severity == "error"]

        # 写出后再按 strict 解析不应出现残留 <00:00.000> 导致的 inferred-end-discarded
        dumped = shifted.dumps()
        assert "[00:00.000]credits\n" in dumped
        reparsed, report = parse_with_report(dumped, options=ParseOptions(strict=True))
        assert not report
        assert reparsed[0].text == "credits"

    def test_clamp_positive_delta_also_clamps_preexisting_negative_timestamp(
        self,
    ) -> None:
        from lemony_lrc_parser import BasicLyricLine, LyricLine, LyricToken

        lyrics = Lyrics(
            [LyricLine(start=-1000, content=BasicLyricLine([LyricToken("x")]))]
        )
        shifted = lyrics.apply_delta(200, on_underflow="clamp")
        assert shifted[0].start == 0

    def test_clamp_byword_and_reference_tokens_remain_valid(self) -> None:
        from lemony_lrc_parser import BasicLyricLine, LyricToken

        lyrics = Lyrics.loads(
            "[00:00.000]<00:00.000>A<00:00.200>B<00:00.500>C[00:01.000]\n"
        )
        lyrics[0].reference_lines.append(
            BasicLyricLine(
                [
                    LyricToken("甲", start=0, end=200),
                    LyricToken("乙", start=200, end=1000),
                ]
            )
        )

        shifted = lyrics.apply_delta(-300, on_underflow="clamp")

        assert (shifted[0].start, shifted[0].end) == (0, 700)
        assert [(t.start, t.end) for t in shifted[0].content] == [
            (0, None),
            (0, 200),
            (200, 700),
        ]
        assert [(t.start, t.end) for t in shifted[0].reference_lines[0]] == [
            (0, None),
            (0, 700),
        ]
        assert not [i for i in shifted.validate() if i.severity == "error"]

    def test_clamp_does_not_mask_preexisting_invalid_end(self) -> None:
        from lemony_lrc_parser import BasicLyricLine, LyricLine, LyricToken

        lyrics = Lyrics(
            [LyricLine(start=5000, end=3000, content=BasicLyricLine([LyricToken("x")]))]
        )
        shifted = lyrics.apply_delta(-500, on_underflow="clamp")
        assert (shifted[0].start, shifted[0].end) == (4500, 2500)

    def test_clamp_positive_and_zero_delta(self) -> None:
        lyrics = Lyrics.loads("[00:01.000]hello\n")
        assert lyrics.apply_delta(0, on_underflow="clamp")[0].start == 1000
        assert lyrics.apply_delta(500, on_underflow="clamp")[0].start == 1500

    def test_apply_metadata_offset_with_clamp(self) -> None:
        lrc = "[offset: 500]\n[00:00.000]作词 : A\n[00:05.000]第一句\n"
        lyrics = Lyrics.loads(lrc)

        shifted = lyrics.apply_metadata_offset(
            positive_means="earlier", on_underflow="clamp"
        )

        assert [line.start for line in shifted] == [0, 4500]
        assert "offset" not in shifted.metadata

    def test_invalid_on_underflow_raises_programming_error(self) -> None:
        from lemony_lrc_parser.exceptions import ProgrammingError

        lyrics = Lyrics.loads("[00:01.000]hello\n")
        with pytest.raises(ProgrammingError, match="on_underflow"):
            lyrics.apply_delta(0, on_underflow="drop")  # ty: ignore[invalid-argument-type]
        with pytest.raises(ProgrammingError, match="on_underflow"):
            lyrics.apply_metadata_offset(
                positive_means="earlier",
                on_underflow="drop",  # ty: ignore[invalid-argument-type]
            )
