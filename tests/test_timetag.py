"""测试 timetag 模块的时间标签处理功能."""

from __future__ import annotations

import pytest

from lemony_lrc_parser.exceptions import (
    TimestampOverflowError,
    TimestampUnderflowError,
)
from lemony_lrc_parser.timetag import (
    MAX_TIMESTAMP_MS,
    format_timetag,
    parse_timetag,
)


class TestFormatTimetag:
    """测试 format_timetag 函数."""

    def test_basic_formatting(self) -> None:
        """测试基本的时间标签格式化."""
        # 基本格式
        assert (
            format_timetag(0, tail_digits=3, use_angle_bracket=False) == "[00:00.000]"
        )
        assert (
            format_timetag(5000, tail_digits=3, use_angle_bracket=False)
            == "[00:05.000]"
        )
        assert (
            format_timetag(60000, tail_digits=3, use_angle_bracket=False)
            == "[01:00.000]"
        )
        assert (
            format_timetag(61000, tail_digits=3, use_angle_bracket=False)
            == "[01:01.000]"
        )
        assert (
            format_timetag(123456, tail_digits=3, use_angle_bracket=False)
            == "[02:03.456]"
        )

    def test_angle_bracket(self) -> None:
        """测试使用尖括号的逐字标签格式."""
        assert (
            format_timetag(5000, use_angle_bracket=True, tail_digits=3) == "<00:05.000>"
        )
        assert (
            format_timetag(61000, use_angle_bracket=True, tail_digits=3)
            == "<01:01.000>"
        )

    def test_tail_digits(self) -> None:
        """测试不同的毫秒位数."""
        assert (
            format_timetag(5000, tail_digits=2, use_angle_bracket=False) == "[00:05.00]"
        )
        assert (
            format_timetag(5000, tail_digits=1, use_angle_bracket=False) == "[00:05.0]"
        )
        assert (
            format_timetag(123, tail_digits=3, use_angle_bracket=False) == "[00:00.123]"
        )
        # tail_digits < 3 时: 毫秒需要截断转换为百分秒/十分秒
        # 555ms → 百分秒=55, 十分秒=5
        assert (
            format_timetag(555, tail_digits=2, use_angle_bracket=False) == "[00:00.55]"
        )
        assert (
            format_timetag(555, tail_digits=1, use_angle_bracket=False) == "[00:00.5]"
        )
        # 5ms → 百分秒=0
        assert format_timetag(5, tail_digits=2, use_angle_bracket=False) == "[00:00.00]"

    def test_large_timestamp(self) -> None:
        """测试大时间戳."""
        # 超过1小时
        assert (
            format_timetag(3600000, tail_digits=3, use_angle_bracket=False)
            == "[60:00.000]"
        )
        assert (
            format_timetag(3661000, tail_digits=3, use_angle_bracket=False)
            == "[61:01.000]"
        )

    def test_negative_timestamp_raises(self) -> None:
        """测试负时间戳应该抛出 TimestampUnderflowError."""
        with pytest.raises(
            TimestampUnderflowError, match="Negative timestamp is not allowed"
        ):
            format_timetag(-1, tail_digits=3, use_angle_bracket=False)
        with pytest.raises(
            TimestampUnderflowError, match="Negative timestamp is not allowed"
        ):
            format_timetag(-5000, tail_digits=3, use_angle_bracket=False)

    def test_overflow_raises(self) -> None:
        """超过 ``[9999:59.999]`` 的时间写不出解析器读得回来的标签, 直接报错."""
        assert (
            format_timetag(MAX_TIMESTAMP_MS, tail_digits=3, use_angle_bracket=False)
            == "[9999:59.999]"
        )
        with pytest.raises(TimestampOverflowError, match="exceeds the LRC limit"):
            format_timetag(MAX_TIMESTAMP_MS + 1, tail_digits=3, use_angle_bracket=False)


class TestParseTimetag:
    """测试 parse_timetag 函数."""

    def test_basic_parsing(self) -> None:
        """测试基本的时间标签解析."""
        assert parse_timetag("[00:00.000]") == 0
        assert parse_timetag("[00:05.000]") == 5000
        assert parse_timetag("[01:00.000]") == 60000
        assert parse_timetag("[01:01.000]") == 61000
        assert parse_timetag("[02:03.456]") == 123456

    def test_varied_milliseconds(self) -> None:
        """测试不同位数的毫秒."""
        # 1位毫秒
        assert parse_timetag("[00:00.1]") == 100
        # 2位毫秒
        assert parse_timetag("[00:00.12]") == 120
        # 3位毫秒
        assert parse_timetag("[00:00.123]") == 123

    def test_invalid_formats(self) -> None:
        """测试无效格式应该返回 None."""
        # 尖括号 (parse_timetag 只接受方括号)
        assert parse_timetag("<00:05.000>") is None
        # 缺少方括号
        assert parse_timetag("00:05.000") is None
        # 空字符串
        assert parse_timetag("") is None
        # 随机文本
        assert parse_timetag("not a timestamp") is None

    def test_loose_formats(self) -> None:
        """测试宽松格式 (与解析器行为一致)."""
        # 缺少毫秒
        assert parse_timetag("[00:05]") == 5000
        # 带空格
        assert parse_timetag("[ 00:05 ]") == 5000
        # 1 位毫秒 → 补齐到 3 位
        assert parse_timetag("[00:00.1]") == 100
        # 6 位毫秒 → 截断到 3 位
        assert parse_timetag("[00:00.123456]") == 123

    def test_trailing_newline_rejected(self) -> None:
        r"""尾随换行不应被接受 (行尾 \Z 严格锚定)."""
        assert parse_timetag("[00:05.000]\n") is None
        assert parse_timetag("[00:05.000]\r\n") is None

    def test_edge_cases(self) -> None:
        """测试边界情况."""
        # 最大分钟数
        assert parse_timetag("[9999:59.999]") is not None

    def test_hour_timetag_with_decimal(self) -> None:
        """四段带小时时间标签 ([hh:mm:ss.xxx]) 零歧义解析, 不影响 [mm:ss:cc]."""
        assert parse_timetag("[00:00:12.123]") == 12_123
        assert parse_timetag("[01:02:03.45]") == 3_723_450
        assert parse_timetag("[01:02:03.450]") == 3_723_450
        assert parse_timetag("[01:02:03.5]") == 3_723_500
        assert parse_timetag("[ 1 : 02 : 03 . 456789 ]") == 3_723_456
        assert parse_timetag("[99:59:59.999]") == 99 * 3_600_000 + 59 * 60_000 + 59_999
        # 无小数点的 [01:02:03] 仍按 [mm:ss:cc] 读作 1 分 2.03 秒
        assert parse_timetag("[01:02:03]") == 62_030
        # 三冒号无小数点不合法
        assert parse_timetag("[01:02:03:45]") is None
        # 小时超 2 位不合法
        assert parse_timetag("[100:00:00.000]") is None

    def test_hour_timetag_warns_when_minutes_ge_60(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level("WARNING", logger="lemony_lrc_parser"):
            ms = parse_timetag("[00:75:90.123]")
        assert ms == 75 * 60_000 + 90_123
        msgs = [rec.getMessage() for rec in caplog.records]
        assert any("minutes >= 60" in m for m in msgs)
        assert any("seconds >= 60" in m for m in msgs)

        # 普通 [mm:ss.fff] 允许分钟 >= 60, 不应误报 minutes >= 60
        caplog.clear()
        with caplog.at_level("WARNING", logger="lemony_lrc_parser"):
            assert parse_timetag("[62:03.450]") == 3_723_450
        assert not caplog.records

    def test_hour_timetag_in_full_parse_and_dumps_roundtrip(self) -> None:
        """整份解析 (含逐字标签与最大值) 与 dumps 规范化写出为 [mm:ss.fff] 且满足不动点."""
        from lemony_lrc_parser import Lyrics

        src = (
            "[01:02:03.450]<01:02:03.500>Hello <01:02:04.000>world[01:02:05.000]\n"
            "[01:02:10.50]Next line\n"
            "[99:59:59.999]Max hour line\n"
        )
        lyrics = Lyrics.loads(src)
        assert len(lyrics) == 3
        assert lyrics[0].start == 3_723_450
        assert lyrics[0].end == 3_725_000
        assert lyrics[0].text == "Hello world"
        assert lyrics[0].content[0].start == 3_723_500
        assert lyrics[1].start == 3_730_500
        assert lyrics[2].start == 99 * 3_600_000 + 59 * 60_000 + 59_999
        assert lyrics.validate() == []

        dumped = lyrics.dumps()
        assert "[62:03.450]" in dumped
        assert "<62:03.500>" in dumped
        assert "[62:10.500]" in dumped
        assert "[5999:59.999]" in dumped
        assert Lyrics.loads(dumped).dumps() == dumped
