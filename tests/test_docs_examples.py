"""用户文档里带输出注释的示例必须真的产生那些输出.

按标题定位代码块, 执行它, 把 ``print`` 的输出与代码块里紧跟其后的 ``# ...`` 注释
比对. 要加别的示例, 往 :data:`SECTIONS` (还核对 ``Counter`` 那一行)、
:data:`PRINT_ONLY_SECTIONS` (只核对 ``print`` 输出) 或 :data:`FILE_SECTIONS`
(改写文件, 核对写出的字节) 里追加即可. README 的示例至少保证能编译和执行.
"""

from __future__ import annotations

import contextlib
import io
import logging
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / "docs" / "guide"
README_FILES = [ROOT / "README.md", ROOT / "README.en.md"]
DOC_PATHS = sorted(GUIDE.glob("*.md")) + README_FILES

#: (文档文件, 小节标题).
SECTIONS = [
    ("docs/guide/parsing.md", "### 读取解析报告"),
]

#: 只核对 ``print`` 输出的小节.
PRINT_ONLY_SECTIONS = [
    ("docs/guide/serialization.md", "## 序列化报告"),
    ("docs/guide/parsing.md", "## 逐字歌词"),
    ("docs/guide/parsing.md", "### 严格模式"),
    ("docs/guide/models.md", "## 从零构造"),
]


def _code_block_after(text: str, heading: str) -> str:
    start = text.index(heading)
    match = re.compile(r"```python\n(.*?)```", re.S).search(text, start)
    assert match is not None, heading
    return match.group(1)


def _expected_prints(code: str) -> list[str]:
    """``print(...)`` 之后的连续注释行就是期望输出, 允许注释带缩进."""
    lines = code.splitlines()
    last_print = max(i for i, line in enumerate(lines) if "print(" in line)
    expected = []
    for line in lines[last_print + 1 :]:
        stripped = line.lstrip()
        if not stripped.startswith("# "):
            break
        expected.append(stripped[2:])
    return expected


def _iter_python_blocks(path: Path) -> list[tuple[str, str]]:
    """提取文档中所有 ``python`` 代码块, 返回 ``(标识, 代码)`` 列表."""
    text = path.read_text(encoding="utf-8")
    rel = path.relative_to(ROOT).as_posix()
    return [
        (f"{rel}:{index}", code)
        for index, code in enumerate(re.findall(r"```python\n(.*?)```", text, re.S), 1)
    ]


@pytest.mark.parametrize(
    "path", DOC_PATHS, ids=lambda path: str(path.relative_to(ROOT))
)
def test_docs_python_blocks_compile(path: Path) -> None:
    """所有 Python 示例至少要是合法代码, 防止文档改动引入语法错误."""
    for label, code in _iter_python_blocks(path):
        compile(code, label, "exec")


@pytest.mark.parametrize(
    "path", README_FILES, ids=lambda path: str(path.relative_to(ROOT))
)
def test_readme_python_blocks_execute(path: Path) -> None:
    """README 的 quick start 至少能真的跑完, 而不只是能编译."""
    for label, code in _iter_python_blocks(path):
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(code, label, "exec"), {})


@pytest.mark.parametrize(("document", "heading"), SECTIONS)
def test_report_example_output(document: str, heading: str) -> None:
    code = _code_block_after((ROOT / document).read_text(encoding="utf-8"), heading)
    expected = _expected_prints(code)
    assert expected, "示例里应当写明期望输出"

    out = io.StringIO()
    namespace: dict[str, object] = {}
    # 示例会把库的 logger 调到 ERROR; 不还原的话, 后面靠 caplog 断言 warning 的
    # 用例会全部收不到日志.
    library_logger = logging.getLogger("lemony_lrc_parser")
    level = library_logger.level
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(code, f"{document}:{heading}", "exec"), namespace)
    finally:
        library_logger.setLevel(level)
    assert out.getvalue().splitlines() == expected

    # Counter 那一行的注释同样要对得上
    counter = re.search(r"^Counter\(.*\)\n# (Counter\(.*\))$", code, re.M)
    assert counter is not None
    summary = eval(counter.group(0).splitlines()[0], namespace)
    assert repr(summary) == counter.group(1)


@pytest.mark.parametrize(("document", "heading"), PRINT_ONLY_SECTIONS)
def test_print_examples(document: str, heading: str) -> None:
    code = _code_block_after((ROOT / document).read_text(encoding="utf-8"), heading)
    expected = _expected_prints(code)
    assert expected, "示例里应当写明期望输出"
    out = io.StringIO()
    library_logger = logging.getLogger("lemony_lrc_parser")
    level = library_logger.level
    library_logger.setLevel(logging.CRITICAL)  # 示例本身会触发 warning
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(code, f"{document}:{heading}", "exec"), {})
    finally:
        library_logger.setLevel(level)
    assert out.getvalue().splitlines() == expected


#: 改写文件的示例: 在临时目录里放一份 CRLF 的 ``song.lrc``, 跑完核对字节.
FILE_SECTIONS = [
    ("docs/guide/serialization.md", "## 行尾"),
]


@pytest.mark.parametrize(("document", "heading"), FILE_SECTIONS)
def test_line_ending_example_keeps_crlf(
    document: str, heading: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code = _code_block_after((ROOT / document).read_text(encoding="utf-8"), heading)
    song = tmp_path / "song.lrc"
    song.write_bytes(b"[00:01.000]a\r\n[00:02.000]b\r\n")
    monkeypatch.chdir(tmp_path)
    exec(compile(code, f"{document}:{heading}", "exec"), {})
    data = song.read_bytes()
    assert data.count(b"\r\n") == data.count(b"\n") > 0
    assert b"\r\r" not in data
