# 解析

## 解析选项

通过 `ParseOptions` 可以控制行尾填充、正则过滤、严格模式与空正文行处理：

```python
import re
from lemony_lrc_parser import Lyrics, ParseOptions

lrc_text = "[00:01.000]Hello\n[00:05.000]World\n"

lyrics = Lyrics.loads(
    lrc_text,
    options=ParseOptions(
        fill_implicit_line_end=True,  # 是否填充隐式行尾时间
        line_filter=r"纯音乐.*?请欣赏",  # 黑名单过滤 (统一按正则理解, str 会被自动 compile)
        # line_filter=re.compile(r"纯音乐.*?请欣赏"),  # 也可直接传入已编译的正则
        keep_empty_lines=False,  # 是否将 [00:20.82] 这类空正文行保留为空歌词行
    ),
)

# lyrics[0].end == lyrics[1].start == 5000
```

默认 `keep_empty_lines=False`，方括号空正文行按 SPL 折叠为上一句歌词的 `end`。
如果希望像滚动歌词播放器那样把空行保留为独立一行（不写上一行的 `end`），传
`keep_empty_lines=True`；即使开启，空行也永远不当参考行锚点，遇到同时间戳的真实
歌词时仍以真实歌词为准。

`line_filter` 按正则表达式处理：传入字符串会自动 `re.compile`，随后用
`pattern.search` 逐行匹配，命中的行会被丢弃。想按字面子串过滤时，先用
`re.escape(...)` 转义，比如 `line_filter=re.escape("a.c")`。

过滤只看主行文本。一旦主行命中，挂在它下面的参考行（翻译或音译）也会一并丢弃，
哪怕参考行本身并不匹配规则。

### 严格模式

将 `strict=True` 传入 `ParseOptions` 后，只要解析器不得不丢弃正文或逐字时间，
就会当场抛出 `InvalidLyricsError`（附带 `line_no` 和 `raw_line`）：

```python
from lemony_lrc_parser import InvalidLyricsError, Lyrics, ParseOptions

lrc_text = "[00:01.000]a<00:00.500>b\n"

try:
    Lyrics.loads(lrc_text, options=ParseOptions(strict=True))
except InvalidLyricsError as exc:
    print(exc.line_no, exc.raw_line)
    # 1 [00:01.000]a<00:00.500>b
```

`strict` 默认为 `False`，因为野生 LRC 文件格式杂乱，默认宽松解析兼容性更好。
有三类情况即使开了严格模式也不会抛异常：

- 被 `line_filter` 丢弃的行（属于调用方主动过滤）。
- 找不到收尾目标的纯结束标记（只有时间戳、没有正文的行，丢掉的只是一个时间点，
  在真实曲库中很常见）。
- metadata key 格式或 `offset` 值的问题（不影响正文解析，交给 `validate()`
  报告）。

会触发异常的具体事件代码见 [解析报告](#解析报告) 中的 `STRICT_ERROR_CODES`。

## 逐字歌词

Enhanced LRC 的逐字歌词标签（含 SPL 规范中的 `<...>` 与 `[...]` 写法）会被
拆成带 `start` / `end` 的词元序列：

```python
import lemony_lrc_parser as llp

lrc_text = "[00:00.000]<00:00.249>风<00:00.467>透<00:00.617>过<00:00.689>人<00:01.078>潮<00:01.217>渐<00:01.408>渐<00:01.556>停<00:01.716>歇<00:01.867>的<00:02.016>下<00:02.339>雨<00:02.459>天[00:02.740]"

lyrics = llp.loads(lrc_text)
line = lyrics[0]

for word in line.content:
    print(f"[{word.start} -> {word.end}] {word.content!r}")
    # [249 -> 467] '风'
    # [467 -> 617] '透'
    # [617 -> 689] '过'
    # [689 -> 1078] '人'
    # [1078 -> 1217] '潮'
    # [1217 -> 1408] '渐'
    # [1408 -> 1556] '渐'
    # [1556 -> 1716] '停'
    # [1716 -> 1867] '歇'
    # [1867 -> 2016] '的'
    # [2016 -> 2339] '下'
    # [2339 -> 2459] '雨'
    # [2459 -> 2740] '天'

# 行级时间: line.start=0, line.end=2740
# (行尾的 [00:02.740] 会被当作该行的结束时间, 并反写到最后一个词元的 end)
```

## 参考行（Translation / Transliteration）

紧跟在带时间标签行后面的无标签行，或者与主行时间戳相同的后续行，都会挂到主行的
`reference_lines` 中，常用于存放翻译或音译：

```python
import lemony_lrc_parser as llp

lrc_text = """
[00:01.910]歌に形はないけれど
[00:01.910]虽然歌声无形
"""

lyrics = llp.loads(lrc_text)

line = lyrics[0]
print(line.text)  # "歌に形はないけれど"
print(line.reference_lines[0][0].content)  # "虽然歌声无形"
```

## 关于 SPL

[SPL（Salt Player Lyrics）](https://moriafly.com/standards/spl.html)
是面向 LRC 与 Enhanced LRC 的成文规范，把多年来积累的边界和兼容性问题整理成了
条文，本库以它作为解析语义的主要参照。逐条对照的测试见
[`tests/test_spl_conformance.py`](../../tests/test_spl_conformance.py)，
调研和语料统计见 [`docs/research/spl.md`](../research/spl.md)。

与 SPL 一致的行为：

- 时间戳数字规范：分钟 1~3 位、秒 1~2 位、毫秒 1~6 位；不足 3 位按末尾补 0 理解
  （`[00:01.5]` 为 1.5 秒，`[00:01.02]` 为 1.02 秒）。
- 显式行尾：支持行内 `[start]text[end]`，也支持独立的空标记行 `[end]`。
- 空正文行视为纯结束标记：不生成空歌词行，也不参与翻译匹配，只给上一句有正文的
  歌词补 `end`。因此 `[00:20.82]` 后紧跟 `[00:20.82]lyrics` 会被读成“上一行在
  20.82s 结束”加一句正常歌词，不会误把后者当成空行的翻译。
- 重复行简写 `[t1][t2]text`；翻译支持同时间戳匹配（不必相邻）和省略时间戳写法
  （支持多行）。
- 逐字标记同时支持 `[...]` 和 `<...>`，也支持首字延迟写法
  `[行标签]<首字标签>文本`。
- 独立成行的兼容性字段（如 `[awlrc:...]`）按 metadata 存入
  `lyrics.metadata`，不当作歌词，也不打断无时间戳翻译的相邻关系，字段内部
  不做解析；带时间标签的 `[05:20.22][awlrc:...]` 则仍按歌词行处理。
- 逐字标记必须递增且落在 `[行首, 行尾]` 之内；越界或乱序的标记会被忽略（合并两侧
  文本，不丢字）并记录告警。

有意偏离或标准未覆盖的地方：

- 分钟放宽到 4 位（`[1234:00.000]`）；支持带小数点的四段带小时写法
  （`[01:02:03.450]` / `<01:02:03.450>`，写出时规范化为 `[62:03.450]`），
  而无小数点的 `[01:02:03]` 仍按 `[mm:ss:cc]` 读作 1 分 2.03 秒；秒数（以及
  小时写法中的分钟数）大于等于 60 时按字面折算并告警。
- 尾数为 4~6 位时按“秒的小数部分”截断到毫秒（`[00:01.450000]` 读作 1450ms），
  而不是按字面毫秒读成 450000ms。标准原文在这点上存在内部歧义，真实语料里也几乎
  未出现 4~6 位写法。
- 标签之后只剩空白时仍算正文（见 [往返保真度](serialization.md#往返保真度)），
  而标准只写了“不接任何文本内容”。
- 对于 `[行标签][首字标签]文本`，只要整行时间标签非递减且正文里还有其他时间标签
  （如 `[00:05.650][00:05.730]徘[00:06.130]徊[00:06.450]`），就按“首字延迟”读成
  一行；如果正文里没有其他时间标签，仍按重复行简写展开成多行。实测语料里 199 行
  此类写法有 197 行的两个标签只差 0.1~1.3 秒。
- 空正文行默认折叠为纯结束标记；如果需要保留为空歌词行，启用
  `ParseOptions(keep_empty_lines=True)`（仍不参与翻译匹配）。`dumps()`
  写出空正文行时一律使用标准方括号 `[start]`，不自造尖括号方言。
- 默认不填充隐式行尾（`end=None` 表示未知）。需要“持续到下一行开始”时请启用
  `ParseOptions(fill_implicit_line_end=True)`；字幕导出默认自带这一语义。

## 解析报告

如果想知道一次解析到底丢弃或忽略了什么，用 `parse_with_report` 替代
`parse_lrc`。它返回 `(lyrics, report)`，侧重记录解析过程中发生的事；
`validate()` 则负责检查解析后的歌词对象本身是否自洽。

```python
import lemony_lrc_parser as llp

lyrics, report = llp.parse_with_report("[00:01.000]a\n\norphan\n[00:02.000]\n")

if report:  # 干净文件的报告是空的
    for event in report:
        print(f"[{event.code}] line {event.line_no}: {event.message}")

report.dropped_lines  # 整行没进结果的 (孤儿行 / 被 line_filter 丢掉的行)
report.of_code("byword-unordered")  # 按事件代码筛选
report.reference_lines_attached, report.end_markers_applied  # 正常操作只计数
report.end_markers_redundant  # 与上一行结尾重合的结束标记, 也只计数
```

事件代码一览：

| 事件 | 含义 | strict | `line_no` / `raw_line` |
| --- | --- | --- | --- |
| `orphaned-line` | 无锚点，整行丢弃 | 抛异常 | 有 |
| `line-filtered` | 被 `line_filter` 丢弃 | 不抛 | 无，只有 `message` |
| `byword-before-line-start` | 逐字标记早于行首，忽略该标记 | 抛异常 | 有 |
| `byword-after-line-end` | 逐字标记晚于行尾，忽略该标记 | 抛异常 | 有 |
| `byword-unordered` | 逐字标记乱序，忽略该标记 | 抛异常 | 有 |
| `end-marker-ignored` | 结束标记没有可收尾的上一行 | 不抛 | 有 |
| `inferred-end-discarded` | 由逐字标签推断的行尾与行首矛盾，丢弃推断 | 抛异常 | 无，只有 `message` |

挂参考行、结束标记正常收尾，以及与上一行结尾重合的冗余结束标记都属于正常情况，
只计入上面的三个数字字段，不写入 `events`。因此干净文件的 `report` 是空的
（`bool(report)` 为 `False`）。

`end-marker-ignored` 会在英文 `message` 里标明具体原因（前面没有歌词行、不晚于
上一行开头，或上一行已在别的时刻结束）。表中 strict 列为“抛异常”的集合即
`STRICT_ERROR_CODES`，见 [严格模式](#严格模式)。

### 读取解析报告

批量处理大量文件时，逐行日志往往太吵。可以调高库的日志级别，直接从报告里汇总
需要关注的事件：

```python
import logging
from collections import Counter

import lemony_lrc_parser as llp
from lemony_lrc_parser.report import STRICT_ERROR_CODES

# 日志保持静音, 问题按需从报告里取
logging.getLogger("lemony_lrc_parser").setLevel(logging.ERROR)

lyrics, report = llp.parse_with_report(
    "[00:01.000]a<00:00.500>b\n\norphan\n[00:02.000]c\n"
)

Counter(event.code for event in report)
# Counter({'byword-before-line-start': 1, 'orphaned-line': 1})

for event in report:
    if event.code in STRICT_ERROR_CODES:  # 文件里的正文或逐字时间被丢掉
        print(f"line {event.line_no}: [{event.code}] {event.raw_line!r}")
# line 1: [byword-before-line-start] '[00:01.000]a<00:00.500>b'
# line 3: [orphaned-line] 'orphan'
```

逐行解析阶段产生的事件会附带源文件行号 `line_no` 和原文 `raw_line`，适合直接写入
审计日志。`line-filtered` 和 `inferred-end-discarded` 发生在收尾阶段，没有源文件
行号（CLI 中位置显示为 `-`），只能按 `message` 中的时间戳和文本定位。
