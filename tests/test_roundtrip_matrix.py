"""往返保真度 (roundtrip fidelity) 测试矩阵.

本模块断言的是三条**不变量**, 而不是逐条硬编码输出:

1. ``parser-invariants``: 解析器产出的数据必须能通过自己的
   :func:`~lemony_lrc_parser.validate_lyrics` (error 级问题为零).
   解析器不应该产出自己的校验器会判为错误的数据.
2. ``dump-convergence``: :meth:`Lyrics.dumps` 最多一轮收敛, 即
   ``d2 = dumps(loads(d1))`` 与 ``d3 = dumps(loads(d2))`` 必须相等.
3. ``semantic-stability``: 对格式良好的语料, ``loads(dumps(x))`` 的行数、
   start / end、正文与参考行文本必须与首次解析结果一致.

语料是手写用例 (可读、失败时能直接定位); 随机与病态组合由
``tests/test_properties.py`` 的 hypothesis 策略覆盖.

已知有损场景 (不算 bug, 见各用例的 docstring 与 ``docs/design/``):
纯空白行、空正文 + 显式区间、方括号形式的逐字标签, 这三类不纳入不变量 3.
"""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from lemony_lrc_parser import Lyrics, ParseOptions, SerializationOptions
from lemony_lrc_parser.cli import main

#: 逐字/行标签毫秒位数固定, 行间用空行分隔, 便于比对文本.
DUMPS_OPTS = SerializationOptions(with_metadata=True, line_separator="\n")

#: 格式良好的语料: 既要不变量 1 / 2 成立, 也要不变量 3 (行结构稳定) 成立.
WELL_FORMED_CORPUS: list[str] = [
    "",
    "\n",
    "[ti: Title]\n[ar: Artist]\n[00:01.000]Hello\n[00:02.000]World\n",
    "[00:01.000]Hello\n",
    "[00:01.000]Hello[00:02.000]World\n",
    "[00:01.000]Hello\n[00:02.000][00:03.000]Folded\n",
    "[00:01.000]Hello\n\n[00:02.000]World\n",
    "[00:01.000]Hello\n[00:01.000]你好\n",
    "[00:01.000]Hello\n[00:02.000]World\n[00:02.000]世界\n",
    "[00:01.000]Hello   \n[00:02.000]  World  \n",
    # 纯空白正文 (标签之后的空白算内容, 见 parser 的 2c 分支)
    "[00:01.000]   \n",
    "[00:01.000]a\n[00:02.000]  \n",
    "<00:02.000> \n",
    # 逐字 (Enhanced LRC / SPL)
    "[00:01.000]<00:01.000>Hello <00:01.500>world[00:02.000]\n",
    "[00:01.000]<00:01.500>Delayed[00:02.000]\n",
    "[00:01.000]<00:01.000>a<00:01.500>b<00:02.000>c[00:02.500]\n",
    "<00:01.000>No line tag\n",
    "<00:01.000>a<00:01.500>b\n",
    # 折叠标签与占位行
    "[00:01.000][00:02.000]Folded\n",
    "[00:01.000]\n[00:02.000]Later\n",
    "[00:01.000]Hello\n[00:02.000]\n[00:03.000]World\n",
    # 参考行
    "[00:01.000]Hello\n    你好\n[00:02.000]World\n",
    # metadata 往返
    "[ti: A] [ar: B]\n[00:01.000]x\n",
    "[ti:]\n[00:01.000]x\n",
    "[ti: value with : colon]\n[00:01.000]x\n",
    # 同名 key 可重复: 全部条目都要往返, 不能只留最后一个.
    # 这两条同时是不变量 3 之外的额外闸门 —— metadata 比较用的是
    # Metadata.__eq__, 它比的是全部条目, 所以丢掉重复项会当场失败.
    "[ti: A]\n[ti: B]\n[00:01.000]x\n",
    "[ti: A][ti: B]\n[00:01.000]x\n",
    # 宽松时间标签
    "[0:1]x\n",
    "[1234:59.999]x\n[1234:59.999]y\n",
    "[00:59.999]x\n",
]

#: 已知有损 / 病态语料: 只要求不变量 1 / 2 (以及第一次解析不崩).
DEGENERATE_CORPUS: list[str] = [
    # 行首标签晚于首个词元 → 越界的逐字标记被忽略 (SPL)
    "[00:30.000]<00:10.000>hi\n翻译行\n",
    "[00:10.000]<00:05.000>text\n",
    # 行首是纯文本, 词元时间早于行标签 → end 归一化为 None
    "[00:10.000]a<00:05.000>b<00:06.000>\n",
    "[00:10.000] <00:05.000>\n",
    # 行尾标签与行首标签相同 → 零长度行, end 归一化为 None
    "[00:01.000]text[00:01.000]\n",
    # 历史尖括号空行: dumps 按标准方括号 [start] 写出并在默认解析下一轮收敛
    "<00:01.000><00:02.000>\n",
    # 秒数 >= 60 (宽松解析 + warning)
    "[00:99.000]x\n",
    # 乱序标签
    "[00:05.000]a<00:02.000>b<00:06.000>\n",
    # 只有一个行标签的孤儿行
    "no anchor at all\n",
]

ALL_CORPUS = WELL_FORMED_CORPUS + DEGENERATE_CORPUS


def _semantic_view(lyrics: Lyrics) -> list[tuple[object, ...]]:
    """只看"用户可见"的结构: 行时间范围、正文、参考行文本."""
    return [
        (
            line.start,
            line.end,
            line.text,
            tuple(ref.text for ref in line.reference_lines),
        )
        for line in lyrics
    ]


def _ids(corpus: list[str]) -> list[str]:
    return [f"{i:03d}-{doc!r}" for i, doc in enumerate(corpus)]


# ---------------------------------------------------------------------------
# 不变量 1: 解析器输出必须通过自己的校验器
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc", ALL_CORPUS, ids=_ids(ALL_CORPUS))
def test_parser_output_passes_its_own_validator(doc: str) -> None:
    """解析器产出的数据不应出现 error 级问题 (自己的校验器即规格)."""
    lyrics = Lyrics.loads(doc)
    errors = [issue for issue in lyrics.validate() if issue.severity == "error"]
    assert not errors, f"{doc!r} -> {[f'[{e.code}] {e.message}' for e in errors]}"


# ---------------------------------------------------------------------------
# 不变量 2: dumps 最多一轮收敛
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc", ALL_CORPUS, ids=_ids(ALL_CORPUS))
def test_dumps_converges_after_one_round(doc: str) -> None:
    """``dumps`` 必须是 (最多一轮之后的) 不动点, 否则解析↔序列化会持续漂移."""
    d1 = Lyrics.loads(doc).dumps(options=DUMPS_OPTS)
    d2 = Lyrics.loads(d1).dumps(options=DUMPS_OPTS)
    d3 = Lyrics.loads(d2).dumps(options=DUMPS_OPTS)
    assert d2 == d3, f"{doc!r}:\n  d1={d1!r}\n  d2={d2!r}\n  d3={d3!r}"
    # 第一轮就已经是定点时, 也顺带确认没有"用一次才稳定"的隐式漂移
    if d1 == d2:
        assert Lyrics.loads(d1) == Lyrics.loads(d2)


# ---------------------------------------------------------------------------
# 不变量 3: 格式良好的语料 dump→load 后行结构不变
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc", WELL_FORMED_CORPUS, ids=_ids(WELL_FORMED_CORPUS))
def test_well_formed_corpus_is_structurally_stable(doc: str) -> None:
    """格式良好的输入在 dump→load 之后, 行数 / 时间范围 / 文本必须不变."""
    before = Lyrics.loads(doc)
    after = Lyrics.loads(before.dumps(options=DUMPS_OPTS))
    assert _semantic_view(after) == _semantic_view(before)


@pytest.mark.parametrize("doc", WELL_FORMED_CORPUS, ids=_ids(WELL_FORMED_CORPUS))
def test_well_formed_corpus_metadata_roundtrips(doc: str) -> None:
    """格式良好的语料里, metadata 必须原样往返."""
    before = Lyrics.loads(doc)
    after = Lyrics.loads(before.dumps(options=DUMPS_OPTS))
    assert after.metadata == before.metadata


# ---------------------------------------------------------------------------
# 与解析选项的组合: 过滤 / 隐式行尾不应破坏上述不变量
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "options",
    [
        ParseOptions(),
        ParseOptions(fill_implicit_line_end=True),
        ParseOptions(line_filter="Hello"),
        ParseOptions(line_filter=""),
        ParseOptions(fill_implicit_line_end=True, line_filter="World|你好"),
        ParseOptions(keep_empty_lines=True),
        ParseOptions(keep_empty_lines=True, fill_implicit_line_end=True),
    ],
    ids=[
        "default",
        "fill_end",
        "filter-str",
        "filter-empty",
        "fill+filter",
        "keep-empty",
        "keep-empty+fill",
    ],
)
@pytest.mark.parametrize("doc", WELL_FORMED_CORPUS, ids=_ids(WELL_FORMED_CORPUS))
def test_options_do_not_break_invariants(doc: str, options: ParseOptions) -> None:
    """解析选项 (过滤 / 隐式行尾) 不应破坏校验器与收敛性不变量."""
    lyrics = Lyrics.loads(doc, options=options)
    errors = [issue for issue in lyrics.validate() if issue.severity == "error"]
    assert not errors, f"{doc!r} + {options!r} -> {[e.code for e in errors]}"

    d1 = lyrics.dumps(options=DUMPS_OPTS)
    d2 = Lyrics.loads(d1).dumps(options=DUMPS_OPTS)
    d3 = Lyrics.loads(d2).dumps(options=DUMPS_OPTS)
    assert d2 == d3, f"{doc!r} + {options!r}:\n  d2={d2!r}\n  d3={d3!r}"
    # 过滤 + 隐式行尾组合下, 补齐的 end 不应违反 end > start
    for line in lyrics:
        assert line.end is None or line.end > line.start


# ---------------------------------------------------------------------------
# 字幕互转: cue 数量不应凭空变化
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("doc", WELL_FORMED_CORPUS, ids=_ids(WELL_FORMED_CORPUS))
def test_subtitle_export_keeps_cue_count(doc: str) -> None:
    """LRC → SRT / WebVTT → LRC 时 cue 数量必须保持 (逐字标签/metadata 会丢).

    字幕没有"行尾空白"的概念, cue 文本行在导出与重新解析时都会被 rstrip,
    因此这里按 rstrip 之后比较 (这是格式差异, 不是本库的往返缺陷).
    """
    lyrics = Lyrics.loads(doc)
    for exported, back in (
        (lyrics.to_srt(), Lyrics.from_srt),
        (lyrics.to_webvtt(), Lyrics.from_webvtt),
    ):
        reparsed = back(exported)
        assert len(reparsed) == len(lyrics), f"{doc!r}:\n{exported!r}"
        # 不用 zip(..., strict=True): 该参数需要 Python 3.10+, 本库仍支持 3.9
        for line, restored in zip(lyrics, reparsed):
            assert restored.start == line.start
            assert restored.text == line.text.rstrip()


# ---------------------------------------------------------------------------
# 已知有损场景 / 本轮修复的行为规格 (不纳入上面三条不变量)
# ---------------------------------------------------------------------------


class TestKnownLossyBehaviors:
    """把"已知有损"写成显式规格, 避免它们悄悄扩散成默认行为."""

    def test_empty_text_line_is_written_with_bracket_tag(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """空正文行按标准方括号 [start] 写出 (不自造尖括号方言) 并记 warning.

        默认模式下重新解析会折叠为上一行的结束标记并一轮收敛; 开启
        ``ParseOptions(keep_empty_lines=True)`` 时则按空正文行无损往返.
        """
        from lemony_lrc_parser import BasicLyricLine, LyricLine, LyricToken

        lyrics = Lyrics(
            [
                LyricLine(1000, None, BasicLyricLine([LyricToken("hello")])),
                LyricLine(2000, 2500, BasicLyricLine([LyricToken("")])),
                LyricLine(3000, None, BasicLyricLine([LyricToken("world")])),
            ]
        )

        with caplog.at_level(logging.WARNING, logger="lemony_lrc_parser"):
            dumped = lyrics.dumps(options=DUMPS_OPTS)
        assert dumped == "[00:01.000]hello\n\n[00:02.000]\n\n[00:03.000]world\n"
        assert "standard bracket tag" in caplog.text

        # 默认模式: 折叠成上一行 end, 一轮收敛
        reparsed_default = Lyrics.loads(dumped)
        assert [(line.start, line.end, line.text) for line in reparsed_default] == [
            (1000, 2000, "hello"),
            (3000, None, "world"),
        ]
        d2 = reparsed_default.dumps(options=DUMPS_OPTS)
        assert Lyrics.loads(d2).dumps(options=DUMPS_OPTS) == d2

        # keep_empty_lines=True: 完整保留空行且写出完全相同
        reparsed_keep = Lyrics.loads(
            dumped, options=ParseOptions(keep_empty_lines=True)
        )
        assert [(line.start, line.end, line.text) for line in reparsed_keep] == [
            (1000, None, "hello"),
            (2000, None, ""),
            (3000, None, "world"),
        ]
        assert reparsed_keep.dumps(options=DUMPS_OPTS) == dumped

    def test_bracket_empty_line_becomes_an_end_marker(self) -> None:
        """方括号写法的空行是上一行的结束标记, 不产生新行 (SPL)."""
        lyrics = Lyrics.loads("[00:01.000]hello\n[00:02.000]\n")
        assert [(line.start, line.end, line.text) for line in lyrics] == [
            (1000, 2000, "hello")
        ]

    def test_bracket_byword_tag_duplicates_line_on_reparse(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """``use_bracket_for_byword_tag=True`` + 首词元延迟起唱 → 行被拆成两行.

        该写法在 LRC 里与"折叠行标签"无法区分, 属选项自身代价; 这里确保它至少
        有告警、且行为被记录下来.
        """
        lyrics = Lyrics.loads("[00:01.000]<00:01.500>hello")
        with caplog.at_level(logging.WARNING):
            dumped = lyrics.dumps(
                options=SerializationOptions(
                    use_bracket_for_byword_tag=True,
                    with_metadata=False,
                    line_separator="\n",
                )
            )
        assert dumped == "[00:01.000][00:01.500]hello\n"
        assert "duplicate this line's text" in caplog.text

        reparsed = Lyrics.loads(dumped)
        assert [line.text for line in reparsed] == ["hello", "hello"]

        # 默认 (尖括号) 写法没有这个问题
        assert Lyrics.loads(lyrics.dumps(options=DUMPS_OPTS)) == lyrics

    def test_bracket_byword_tag_with_line_end_keeps_one_line(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """有行尾标签时同一写法读回一行, 只多一个零文本词元, 因此不告警.

        这是显式行尾逐字行的常见形态 (每行都带行尾标签): 一首歌里每一行都命中, 若仍按
        "会拆行"告警, 日志会被并未发生的后果刷满.
        """
        lyrics = Lyrics.loads("[00:01.000]<00:01.500>hello[00:03.000]")
        with caplog.at_level(logging.DEBUG, logger="lemony_lrc_parser.serializer"):
            dumped = lyrics.dumps(
                options=SerializationOptions(use_bracket_for_byword_tag=True)
            )
        assert dumped == "[00:01.000][00:01.500]hello[00:03.000]\n"
        assert not [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert "adds an empty leading token" in caplog.text

        reparsed = Lyrics.loads(dumped)
        assert [(line.start, line.end, line.text) for line in reparsed] == [
            (1000, 3000, "hello")
        ]
        assert [(t.content, t.start, t.end) for t in reparsed[0].content] == [
            ("", 1000, 1500),
            ("hello", 1500, 3000),
        ]

    def test_bracket_byword_tag_with_unordered_tokens_still_warns(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """后面的标签出现递减时, 解析器按重复行简写展开, 所以即使有行尾也要告警."""
        from lemony_lrc_parser import BasicLyricLine, LyricLine, LyricToken

        tokens = [
            LyricToken(content="a", start=2000, end=2500),
            LyricToken(content="b", start=1500, end=3000),
        ]
        lyrics = Lyrics(
            [LyricLine(start=1000, end=3000, content=BasicLyricLine(tokens))]
        )
        with caplog.at_level(logging.WARNING, logger="lemony_lrc_parser.serializer"):
            dumped = lyrics.dumps(
                options=SerializationOptions(use_bracket_for_byword_tag=True)
            )
        assert "duplicate this line's text" in caplog.text
        assert len(Lyrics.loads(dumped)) == 2

    def test_early_byword_tag_is_ignored_line_tag_wins(self) -> None:
        """越界逐字标签被忽略, 行标签为准 (SPL); 本行与翻译行都不丢.

        不是"整行丢弃 + 后续翻译行变孤儿", 也不是"把整行挪到首词元时间":
        按 SPL 丢弃越界的标记本身.
        """
        lyrics = Lyrics.loads("[00:30.000]<00:10.000>hi\n翻译行\n")
        assert [(line.start, line.end, line.text) for line in lyrics] == [
            (30000, None, "hi")
        ]
        assert [r.text for r in lyrics[0].reference_lines] == ["翻译行"]

    def test_zero_length_line_loses_its_end_not_its_text(self) -> None:
        """``[00:01.000]text[00:01.000]`` → 零长度区间, end 被丢弃, 文本保留."""
        lyrics = Lyrics.loads("[00:01.000]text[00:01.000]")
        assert [(line.start, line.end, line.text) for line in lyrics] == [
            (1000, None, "text")
        ]


class TestInferredEndIsNeverDegenerate:
    """回归: 解析器不得产出 ``end <= start`` (那是 validate 眼里的 error)."""

    @pytest.mark.parametrize(
        "doc",
        [
            "[00:01.000]text[00:01.000]",
            "[00:10.000]a<00:15.000>b[00:10.000]",
            "[00:05.000]b[00:05.000][00:05.000]",
        ],
    )
    def test_degenerate_inferred_end_is_discarded(self, doc: str) -> None:
        """末词元推断出的 end 与行首矛盾时置回 None."""
        lyrics = Lyrics.loads(doc)
        assert len(lyrics) == 1
        line = lyrics[0]
        assert line.end is None or line.end > line.start
        assert line.end is None

    def test_discarded_end_is_logged(self, caplog: pytest.LogCaptureFixture) -> None:
        """归一化不是静默的: 丢弃推断出的 end 要留 warning."""
        with caplog.at_level(logging.WARNING):
            lyrics = Lyrics.loads("[00:10.000]a<00:15.000>b[00:10.000]")
        assert lyrics[0].end is None
        # 词元自身的时间戳原样保留, 不因归一化而丢数据
        assert lyrics[0].content[-1].end == 10000
        assert "discarding the inferred end" in caplog.text

    def test_out_of_range_byword_tag_is_logged(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        """被忽略的越界逐字标签同样留 warning (宽松解析 + 可诊断)."""
        with caplog.at_level(logging.WARNING):
            lyrics = Lyrics.loads("[00:10.000]a<00:05.000>b<00:06.000>")
        assert [(t.content, t.start, t.end) for t in lyrics[0].content] == [
            ("ab", None, None)
        ]
        assert "before the line start" in caplog.text

    def test_usable_byword_line_keeps_its_end(self) -> None:
        """正常逐字行不受影响: 行尾仍取末词元的 end."""
        lyrics = Lyrics.loads("[00:01.000]<00:01.000>a<00:02.000>b[00:03.000]")
        line = lyrics[0]
        assert (line.start, line.end) == (1000, 3000)

    def test_cli_validate_accepts_what_the_parser_produces(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """解析器写出的文件, CLI ``validate --fail-on-error`` 不应因 error 而失败.

        越界逐字标签按 SPL 忽略之后, 解析器不再产出自相矛盾的词元时间, 因此这里
        既要求没有 ``[ERROR]``, 也要求没有 ``token-before-line-start`` 之类的
        残留 warning.
        """
        path = tmp_path / "self-produced.lrc"
        path.write_text(
            Lyrics.loads("[00:10.000]a<00:05.000>b<00:06.000>").dumps(),
            encoding="utf-8",
        )
        rc = main(["validate", "--fail-on-error", str(path)])
        captured = capsys.readouterr()
        assert rc == 0, captured.err
        assert "[ERROR]" not in captured.err
        assert "token-before-line-start" not in captured.err


class TestWhitespaceContentRoundtrip:
    """回归: 标签之后的纯空白算正文, 不能被解析成空占位行."""

    @pytest.mark.parametrize(
        "doc, expected_text",
        [
            ("[00:01.000]   ", "   "),
            ("[00:01.000]a\n[00:02.000]  ", "  "),
            ("<00:02.000> ", " "),
        ],
    )
    def test_whitespace_only_content_is_preserved(
        self, doc: str, expected_text: str
    ) -> None:
        lyrics = Lyrics.loads(doc)
        assert lyrics[-1].text == expected_text
        reparsed = Lyrics.loads(lyrics.dumps(options=DUMPS_OPTS))
        assert _semantic_view(reparsed) == _semantic_view(lyrics)

    def test_bare_whitespace_line_is_still_a_separator(self) -> None:
        """没有标签的空白行仍是分隔符 (重置参考行锚点), 不产生空歌词行."""
        lyrics = Lyrics.loads("[00:01.000]a\n   \n翻译行\n")
        assert len(lyrics) == 1
        assert lyrics[0].text == "a"
        assert lyrics[0].reference_lines == []
