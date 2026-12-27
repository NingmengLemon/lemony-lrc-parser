"""测试 serializer 模块的完整功能."""

from __future__ import annotations

import pytest

from lemony_lrc_parser.models import BasicLyricLine, LyricLine, Lyrics, LyricToken
from lemony_lrc_parser.serializer import dump_lrc


class TestDumpLrcReferenceLines:
    """测试 reference_lines 的序列化."""

    def test_reference_lines_output(self) -> None:
        """测试参考行在输出中."""
        line = LyricLine(
            start=1000,
            content=BasicLyricLine([LyricToken(content="Main", start=1000)]),
            reference_lines=[
                BasicLyricLine([LyricToken(content="翻译", start=1000)]),
            ],
        )
        lyrics = Lyrics([line])

        result = dump_lrc(lyrics)
        assert "[00:01.000]Main" in result
        assert "[00:01.000]翻译" in result

    def test_multiple_reference_lines(self) -> None:
        """测试多个参考行."""
        line = LyricLine(
            start=1000,
            content=BasicLyricLine([LyricToken(content="Main")]),
            reference_lines=[
                BasicLyricLine([LyricToken(content="翻译1")]),
                BasicLyricLine([LyricToken(content="翻译2")]),
            ],
        )
        lyrics = Lyrics([line])

        result = dump_lrc(lyrics)
        lines = result.strip().split("\n")
        assert len(lines) == 3
        assert "Main" in lines[0]
        assert "翻译1" in lines[1]
        assert "翻译2" in lines[2]

    def test_empty_reference_line_is_not_written(self) -> None:
        """完全空的参考行不写出, 保证 dumps 稳定.

        写出的孤立行标签 (``[00:01.000]``) 在重新解析时只会被当成"该时间点已
        存在", 被解析器忽略; 因此这个参考行无论如何都无法往返, 跳过它反而让
        ``dumps`` 的输出不再多出一行.
        """
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine([LyricToken(content="Main")]),
                    reference_lines=[BasicLyricLine()],
                )
            ]
        )

        dumped = dump_lrc(lyrics, options=SerializationOptions(line_separator=""))
        assert dumped == "[00:01.000]Main\n"
        assert dump_lrc(Lyrics.loads(dumped)) == dump_lrc(lyrics)

    def test_reference_line_with_only_byword_timings_is_not_written(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """只有逐字标签、没有正文的参考行不写出 (LRC 无法表达它).

        SPL 规定"时间戳后不接任何文本内容的行是纯粹的结束标记", 因此
        ``[00:01.000]<00:01.500><00:02.000>`` 重新解析时是上一行的结束标记,
        而不是一条参考行. 与其写出一个会被读成别的东西的行, 不如跳过并告警.
        """
        import logging

        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine([LyricToken(content="Main")]),
                    reference_lines=[
                        BasicLyricLine([LyricToken(content="", start=1500, end=2000)])
                    ],
                )
            ]
        )

        opts = SerializationOptions(line_separator="")
        with caplog.at_level(logging.DEBUG):
            dumped = dump_lrc(lyrics, options=opts)
        assert dumped == "[00:01.000]Main\n"
        assert "text-less reference line" in caplog.text

        restored = Lyrics.loads(dumped)
        assert len(restored) == 1
        assert restored[0].reference_lines == []

    def test_reference_lines_with_byword_tags(self) -> None:
        """测试带逐字标签的参考行."""
        from lemony_lrc_parser.models import SerializationOptions

        line = LyricLine(
            start=1000,
            content=BasicLyricLine([LyricToken(content="Main")]),
            reference_lines=[
                BasicLyricLine(
                    [
                        LyricToken(content="逐", start=1000, end=1100),
                        LyricToken(content="字", start=1100, end=1200),
                    ]
                ),
            ],
        )
        lyrics = Lyrics([line])

        result = dump_lrc(
            lyrics,
            options=SerializationOptions(use_bracket_for_byword_tag=False),
        )
        # 参考行也应该使用尖括号 (行首是方括号, 逐字标签是尖括号)
        # word_tag_decimal_length=3 (默认): 100ms → 毫秒 100
        assert "[00:01.000]逐<00:01.100>字<00:01.200>" in result
        assert "<00:01.100>" in result


class TestDumpLrcEmptyLyrics:
    """测试空歌词的序列化."""

    def test_empty_lyrics(self) -> None:
        """测试空歌词对象."""
        lyrics = Lyrics()
        result = dump_lrc(lyrics)
        assert result == ""

    def test_empty_lyrics_with_metadata(self) -> None:
        """测试只有 metadata 的空歌词."""
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics()
        lyrics.metadata = {"ti": "Test", "ar": "Artist"}
        result = dump_lrc(lyrics, options=SerializationOptions(with_metadata=True))
        assert "[ti: Test]" in result
        assert "[ar: Artist]" in result


class TestDumpLrcBywordFormatting:
    """测试逐字标签的格式化."""

    def test_byword_with_brackets(self) -> None:
        """测试使用方括号的逐字标签."""
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine(
                        [
                            LyricToken(content="逐", start=1000, end=1100),
                            LyricToken(content="字", start=1100, end=1200),
                        ]
                    ),
                ),
            ]
        )

        result = dump_lrc(
            lyrics,
            options=SerializationOptions(use_bracket_for_byword_tag=True),
        )
        # 应该使用方括号
        # word_tag_decimal_length=3 (默认): 100ms → 毫秒 100
        assert "[00:01.000]逐" in result
        assert "[00:01.100]字" in result

    def test_byword_with_angle_brackets(self) -> None:
        """测试使用尖括号的逐字标签."""
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine(
                        [
                            LyricToken(content="逐", start=1000, end=1100),
                            LyricToken(content="字", start=1100, end=1200),
                        ]
                    ),
                ),
            ]
        )

        result = dump_lrc(
            lyrics,
            options=SerializationOptions(use_bracket_for_byword_tag=False),
        )
        # 行首使用方括号, 逐字标签使用尖括号
        # 第一个词的开始时间等于行开始时间, 所以不输出逐字标签
        # word_tag_decimal_length=3 (默认): 100ms → 毫秒 100
        assert "[00:01.000]逐<00:01.100>字<00:01.200>" in result
        assert "<00:01.100>字" in result

    def test_omit_redundant_start_tag(self) -> None:
        """测试省略与行首重复的开始标签."""
        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine(
                        [
                            LyricToken(content="第", start=1000, end=1100),
                            LyricToken(content="一", start=1100, end=1200),
                        ]
                    ),
                ),
            ]
        )

        result = dump_lrc(lyrics)
        # 第一个词的开始时间等于行开始时间, 不应该重复输出
        assert result.count("[00:01.000]") == 1  # 只有行首标签

    def test_omit_continuous_tags(self) -> None:
        """测试省略与前一词结束时间相接的标签."""
        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    content=BasicLyricLine(
                        [
                            LyricToken(content="第", start=1000, end=1100),
                            LyricToken(content="一", start=1100, end=1200),
                            LyricToken(content="个", start=1200, end=1300),
                        ]
                    ),
                ),
            ]
        )

        result = dump_lrc(lyrics)
        # 相接的时间标签应该被省略
        # 注意: 代码中只省略了与前一词结束时间相等的前缀标签
        # 但后缀标签 (end) 仍然会输出
        # 第一个词: start=1000(省略) end=1100(输出)
        # 第二个词: start=1100(省略, 因为前一个end=1100) end=1200(输出)
        # 第三个词: start=1200(省略, 因为前一个end=1200) end=1300(输出)
        # word_tag_decimal_length=3 (默认): 100ms → 毫秒 100, 200ms → 200, 300ms → 300
        assert "[00:01.000]第<00:01.100>一<00:01.200>个<00:01.300>" in result


class TestDumpLrcNewOptions:
    """测试 v0.3.0 新增的序列化选项."""

    def test_line_tag_decimal_length_2(self) -> None:
        """line_tag_decimal_length=2 时行标签尾数补齐到 2 位.

        tail_digits<3 时尾数含义为百分秒, 需从毫秒截断转换:
        5ms → 0, 50ms → 5, 500ms → 50.
        """
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=5005,  # 5 毫秒 → 百分秒 0
                    end=5050,  # 50 毫秒 → 百分秒 5
                    content=BasicLyricLine([LyricToken(content="Test")]),
                ),
            ]
        )
        result = dump_lrc(
            lyrics, options=SerializationOptions(line_tag_decimal_length=2)
        )
        # 5ms → 百分秒=0, 50ms → 百分秒=5
        assert "[00:05.00]" in result
        assert "[00:05.05]" in result

    def test_word_tag_decimal_length_2(self) -> None:
        """word_tag_decimal_length=2 时逐字标签尾数补齐到 2 位.

        tail_digits<3 时尾数含义为百分秒, 需从毫秒截断转换:
        5ms → 0, 55ms → 5, 500ms → 50.
        """
        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1005,  # 5 毫秒 → 百分秒 0
                    content=BasicLyricLine(
                        [
                            LyricToken(content="逐", start=1005, end=1055),
                            LyricToken(content="字", start=1055, end=1500),
                        ]
                    ),
                ),
            ]
        )
        result = dump_lrc(
            lyrics, options=SerializationOptions(word_tag_decimal_length=2)
        )
        # 行标签: tail_digits=3 (默认)
        # 1005ms → 毫秒 005
        assert "[00:01.005]" in result
        # 逐字标签: tail_digits=2
        # 第一个词 start=1005=5ms → 百分秒 0 (等于行首, 省略)
        # 第一个词 end=1055=55ms → 百分秒 5 → "<00:01.05>"
        # 第二个词 start=1055=55ms → 百分秒 5 (等于前一个end, 省略)
        # 第二个词 end=1500=500ms → 百分秒 50 → "<00:01.50>"
        assert "<00:01.05>" in result
        assert "<00:01.50>" in result


class TestDumpLrcMetadataRoundtripWarnings:
    """无法往返的 metadata 项写出时产生 warning, 但仍照常写出."""

    def test_warns_on_non_roundtrippable_key(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """parser 不支持的 key (如非 ASCII) 在写出时告警, 但仍然写出."""
        import logging

        lyrics = Lyrics(metadata={"作曲": "某人"})
        with caplog.at_level(logging.WARNING):
            result = dump_lrc(lyrics)
        assert "[作曲: 某人]" in result
        assert "does not match the parser-supported pattern" in caplog.text

    def test_warns_on_overlong_key(self, caplog: pytest.LogCaptureFixture) -> None:
        """超过 parser 支持长度 (16) 的 key 在写出时告警."""
        import logging

        lyrics = Lyrics(metadata={"a" * 17: "v"})
        with caplog.at_level(logging.WARNING):
            dump_lrc(lyrics)
        assert "does not match the parser-supported pattern" in caplog.text

    def test_warns_on_value_with_unbalanced_brackets(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """value 方括号不配对时告警 (重新解析无法确定 value 边界)."""
        import logging

        for value in ("foo]bar", "foo [bar"):
            lyrics = Lyrics(metadata={"ti": value})
            with caplog.at_level(logging.WARNING):
                result = dump_lrc(lyrics)
            assert f"[ti: {value}]" in result
            assert "unbalanced brackets" in caplog.text, value
            caplog.clear()

    def test_balanced_bracket_value_does_not_warn_and_roundtrips(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """配对平衡的方括号在本库语法里可以往返, 因此不告警."""
        import logging

        from lemony_lrc_parser.models import SerializationOptions

        lyrics = Lyrics(metadata={"al": "Album [Deluxe]"})
        with caplog.at_level(logging.WARNING):
            result = dump_lrc(lyrics, options=SerializationOptions(line_separator=""))
        assert "[al: Album [Deluxe]]" in result
        assert "unbalanced brackets" not in caplog.text
        assert Lyrics.loads(result).metadata == {"al": "Album [Deluxe]"}

    def test_no_warning_for_roundtrippable_metadata(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """可往返的 metadata 项不产生 warning (含恰好 16 字符的 key)."""
        import logging

        lyrics = Lyrics(metadata={"ti": "ok", "a" * 16: "fine"})
        with caplog.at_level(logging.WARNING):
            dump_lrc(lyrics)
        assert "does not match the parser-supported pattern" not in caplog.text
        assert "unbalanced brackets" not in caplog.text


class TestLineOnlyDowngradeOptions:
    """``with_byword_tags`` 与 ``with_line_end_tags`` 正交开关."""

    def test_four_combinations_on_byword_and_plain_lines(self) -> None:
        """测试主行与参考行在 4 种开关组合下的输出."""
        from lemony_lrc_parser import SerializationOptions

        lrc = (
            "[00:01.000]你<00:01.500>好[00:02.000]\n"
            "[00:01.000]ni <00:01.500>hao[00:02.000]\n"
            "[00:03.000]plain[00:04.000]\n"
            "[00:03.000]plain ref[00:04.000]\n"
        )
        lyrics = Lyrics.loads(lrc)

        # (True, True): 默认完整保留
        assert dump_lrc(lyrics, options=SerializationOptions(line_separator="")) == (
            "[00:01.000]你<00:01.500>好[00:02.000]\n"
            "[00:01.000]ni <00:01.500>hao<00:02.000>\n"
            "[00:03.000]plain[00:04.000]\n"
            "[00:03.000]plain ref<00:04.000>\n"
        )
        # (False, True): 剥掉主行与参考行逐字标签, 保留主行行尾 [end]
        assert dump_lrc(
            lyrics,
            options=SerializationOptions(with_byword_tags=False, line_separator=""),
        ) == (
            "[00:01.000]你好[00:02.000]\n"
            "[00:01.000]ni hao\n"
            "[00:03.000]plain[00:04.000]\n"
            "[00:03.000]plain ref\n"
        )
        # (True, False): 保留逐字标签, 省略主行与参考行的尾部结束标签
        assert dump_lrc(
            lyrics,
            options=SerializationOptions(with_line_end_tags=False, line_separator=""),
        ) == (
            "[00:01.000]你<00:01.500>好\n"
            "[00:01.000]ni <00:01.500>hao\n"
            "[00:03.000]plain\n"
            "[00:03.000]plain ref\n"
        )
        # (False, False): 传统纯行级 LRC
        assert dump_lrc(
            lyrics,
            options=SerializationOptions(
                with_byword_tags=False,
                with_line_end_tags=False,
                line_separator="",
            ),
        ) == (
            "[00:01.000]你好\n"
            "[00:01.000]ni hao\n"
            "[00:03.000]plain\n"
            "[00:03.000]plain ref\n"
        )

    def test_with_line_end_tags_false_drops_trailing_empty_tokens(self) -> None:
        """最后一个非空词元之后的多个尾部空词元标签应一并省略, 保证一轮收敛."""
        from lemony_lrc_parser import SerializationOptions, dump_with_report

        lyrics = Lyrics.loads(
            "[00:01.000]a<00:01.500>b<00:02.000><00:02.500>[00:03.000]\n"
        )
        opts = SerializationOptions(with_line_end_tags=False, line_separator="")
        first = dump_lrc(lyrics, options=opts)
        assert first == "[00:01.000]a<00:01.500>b\n"
        assert dump_lrc(Lyrics.loads(first), options=opts) == first

        # 方括号模式也同步收紧消歧判据
        delayed = Lyrics.loads("[00:01.000]<00:01.500>a<00:02.000>[00:03.000]\n")
        text, report = dump_with_report(
            delayed,
            options=SerializationOptions(
                use_bracket_for_byword_tag=True,
                with_line_end_tags=False,
                line_separator="",
            ),
        )
        assert text == "[00:01.000][00:01.500]a\n"
        assert [e.code for e in report] == ["bracket-first-tag-splits-line"]

    def test_with_byword_tags_false_ignores_bracket_mode_and_out_of_range(
        self,
    ) -> None:
        """关闭逐字标签时不触发逐字越界或方括号首词元告警."""
        from lemony_lrc_parser import SerializationOptions, dump_with_report

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    end=2000,
                    content=BasicLyricLine(
                        [
                            LyricToken("a", start=1500, end=2600),
                            LyricToken("b", start=2600, end=3000),
                        ]
                    ),
                )
            ]
        )
        text, report = dump_with_report(
            lyrics,
            options=SerializationOptions(
                with_byword_tags=False,
                use_bracket_for_byword_tag=True,
                line_separator="",
            ),
        )
        assert text == "[00:01.000]ab[00:02.000]\n"
        assert not report

    def test_with_line_end_tags_false_updates_bracket_first_tag_disambiguation(
        self,
    ) -> None:
        """省略行尾 [end] 后不再有后续标签消歧, 报告应如实升级为 splits-line."""
        from lemony_lrc_parser import SerializationOptions, dump_with_report

        lyrics = Lyrics.loads("[00:01.000]<00:01.500>hello[00:02.000]\n")

        _, report_with_end = dump_with_report(
            lyrics, options=SerializationOptions(use_bracket_for_byword_tag=True)
        )
        assert [e.code for e in report_with_end] == ["bracket-first-tag-adds-token"]

        text_no_end, report_no_end = dump_with_report(
            lyrics,
            options=SerializationOptions(
                use_bracket_for_byword_tag=True, with_line_end_tags=False
            ),
        )
        assert text_no_end == "[00:01.000][00:01.500]hello\n"
        assert [e.code for e in report_no_end] == ["bracket-first-tag-splits-line"]

    def test_empty_line_message_respects_disabled_timing_options(self) -> None:
        """空正文行在主动关闭逐字和行尾标签时, 不再提示省略 end/byword 时间."""
        from lemony_lrc_parser import SerializationOptions, dump_with_report

        lyrics = Lyrics(
            [
                LyricLine(
                    start=1000,
                    end=2000,
                    content=BasicLyricLine([LyricToken("", start=1200, end=2000)]),
                )
            ]
        )
        _, report_default = dump_with_report(lyrics)
        assert "end/byword timing is omitted" in report_default.events[0].message

        _, report_plain = dump_with_report(
            lyrics,
            options=SerializationOptions(
                with_byword_tags=False, with_line_end_tags=False
            ),
        )
        assert "end/byword timing is omitted" not in report_plain.events[0].message

    def test_positional_constructor_backward_compatibility(self) -> None:
        """新字段追加在 dataclass 末尾, 不破坏既有的位置参数构造顺序."""
        from lemony_lrc_parser import SerializationOptions

        opts = SerializationOptions(False, True, 2, 2, "", "crlf")
        assert opts == SerializationOptions(
            with_metadata=False,
            use_bracket_for_byword_tag=True,
            line_tag_decimal_length=2,
            word_tag_decimal_length=2,
            line_separator="",
            line_ending="crlf",
            with_byword_tags=True,
            with_line_end_tags=True,
        )
