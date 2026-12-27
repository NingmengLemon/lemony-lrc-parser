# 序列化

## 序列化选项

通过 `SerializationOptions` 控制输出格式：

```python
from lemony_lrc_parser import Lyrics, SerializationOptions

lyrics = Lyrics.loads("[00:01.000]Hello\n[00:02.000]World\n")
output = lyrics.dumps(
    options=SerializationOptions(
        with_metadata=True,  # 是否输出 metadata 段
        with_byword_tags=True,  # 是否输出逐字时间标签 (False 时剥掉主行与参考行逐字标签)
        with_line_end_tags=True,  # 是否在行末输出 [end] 结束标签
        use_bracket_for_byword_tag=False,  # 逐字标签使用 [...] 还是 <...> (默认; True 不保证往返, 见下)
        line_tag_decimal_length=3,  # 行标签毫秒位数 (默认 3)
        word_tag_decimal_length=3,  # 逐字标签毫秒位数 (默认 3)
        line_separator="\n",  # 行间分隔字符串 (默认 "\n", 设为 "" 可省去空行)
        line_ending="lf",  # 行尾: "lf" (默认) 或 "crlf", 与平台无关
    ),
)
```

默认的 `line_separator="\n"` 会在相邻两句歌词之间插入一个空行；想要紧凑输出，设成
`""` 即可。

要给不支持 Enhanced LRC / SPL 的老式播放器导出最基础的纯行级 LRC，把
`with_byword_tags=False` 与 `with_line_end_tags=False` 一起关掉即可（属于调用方
主动降级，不产生逐字相关的告警事件）：

```python
plain = lyrics.dumps(
    options=SerializationOptions(
        with_byword_tags=False,
        with_line_end_tags=False,
        line_tag_decimal_length=2,
        line_separator="",
    )
)
```

## 行尾

`dumps()` 的行尾只由 `line_ending` 决定，同一份歌词在不同操作系统上会得到完全相同
的字符串。`Lyrics` 对象本身不记录原文件的换行风格；需要沿用源文件行尾时，从
`parse_with_report` 的报告里取 `line_ending`，再传给 `SerializationOptions`：

```python
from pathlib import Path

import lemony_lrc_parser as llp
from lemony_lrc_parser import SerializationOptions

path = Path("song.lrc")
with path.open(encoding="utf-8-sig", newline="") as fp:  # newline="": 不转换行尾
    lyrics, report = llp.parse_with_report(fp.read())

ending = report.line_ending  # "lf" / "crlf" / "mixed" / None (没有换行)
options = SerializationOptions(line_ending="crlf" if ending == "crlf" else "lf")
with path.open("w", encoding="utf-8", newline="") as fp:
    fp.write(lyrics.dumps(options=options))
```

如果只做探测而不解析，可以直接调 `llp.detect_line_ending(text)`。读写文件时有两点
容易踩坑：

- Python 默认的文本模式读文件（`open(path)`、`Path.read_text()`）会把 `\r\n` 转成
  `\n`，导致探测结果永远是 `"lf"`，所以读取时要传 `newline=""`。
- 指定 `line_ending="crlf"` 写文件时同样要传 `newline=""`（或用二进制模式），否则
  Windows 上的文本模式会把 `\n` 再转一次，写出 `\r\r\n`。反过来，默认的 `"lf"` 配
  默认文本模式，在 Windows 上落盘就是正常的 CRLF。

## 小数位长

`line_tag_decimal_length` 和 `word_tag_decimal_length` 默认都是 `3`（如
`[00:01.000]`、`<00:01.050>`），完整保留毫秒精度。

如果为了兼容只认百分秒的老播放器而设为 `2`（如 `[00:01.00]`），属于有损截断：
例如 555ms 会被写成 `.55`，再解析回来就成了 550ms。

## 往返保真度

正常情况下，`dumps()` 写出的 LRC 重新解析后可以还原原对象。少数选项代价或格式
限制造成的例外见下表；所有情形都会记日志，并出现在
[序列化报告](#序列化报告)中。

| 情形 | 写出的文本 | 重新解析的结果 | 事件 |
| --- | --- | --- | --- |
| `use_bracket_for_byword_tag=True` 且首词元晚于行首，后面没有其他标签 | `[00:01.000][00:01.500]hello` | 拆成两行，文本重复（warning） | `bracket-first-tag-splits-line` |
| 同上，但后面还有逐字标签或行尾标签 | `[00:01.000][00:01.500]hello[00:03.000]` | 仍是一行，行首多一个空文本词元 `''@1000..1500`（debug） | `bracket-first-tag-adds-token` |
| 逐字标记落在行时间范围之外 | 省略该标记（warning） | 该时间点消失 | `byword-out-of-range-omitted` |
| 无正文的参考行 | 跳过不写（debug） | 该参考行消失 | `textless-reference-skipped` |
| 空正文行 | 标准方括号 `[start]`（省略 `end`/逐字时间，warning） | 默认模式折叠为上一行结束标记；`keep_empty_lines=True` 读回为空行 | `empty-line-as-end-marker` |
| 空正文行带参考行 | `[start]` 加同时间戳歌词行（warning） | 第一条参考行取代空行成为正文 | `empty-line-references` |
| metadata 的 key 或 value 无法往返 | 照常写出（warning） | 见 [元数据语法](metadata.md#元数据语法) | `metadata-*` |

在方括号模式下，`[行首][首字]正文` 与重复行简写长得一模一样。解析器靠“正文里还有
没有其他时间标签、整行是否非递减”来区分两者，所以只有第一种情况真的会拆行；第二种
不会丢字或丢时间，只会在行首多出一个空文本词元。

另外，`dumps()` 满足最多一轮后的不动点性质：`d2 = dumps(loads(d1))` 与
`d3 = dumps(loads(d2))` 一定相等。如果某行的行尾由逐字标签推断而来且 `end <= start`，
解析器会丢弃该推断（`line.end` 保持 `None`）并发 warning，不会产出 `validate()`
判为 error 的行。

## 序列化报告

`dump_with_report` 在返回 LRC 文本（与 `dumps()` 完全一致）的同时，附带一份
`DumpReport`，列出上表中的有损或结构变化事件。事件定位使用 `lyrics` 里的行下标
`line_index`、参考行下标 `reference_index`，metadata 事件则带 `metadata_key`。

```python
import lemony_lrc_parser as llp
from lemony_lrc_parser import SerializationOptions

lyrics = llp.loads(
    "[00:01.000]<00:01.500>Feel <00:02.000>it[00:03.000]\n[00:04.000]<00:04.500>gone\n"
)
text, report = llp.dump_with_report(
    lyrics, options=SerializationOptions(use_bracket_for_byword_tag=True)
)
for event in report:
    print(f"lyrics[{event.line_index}]: [{event.code}]")
# lyrics[0]: [bracket-first-tag-adds-token]
# lyrics[1]: [bracket-first-tag-splits-line]

report.lossy  # 重新解析读不回原数据的那些, 这里只有 lyrics[1]
```

全部事件代码包括：`bracket-first-tag-splits-line`、`bracket-first-tag-adds-token`、
`byword-out-of-range-omitted`、`textless-reference-skipped`、
`empty-line-as-end-marker`、`empty-line-references`、
`metadata-key-unparsable`、`metadata-value-unbalanced`、`metadata-value-newline`。
能无损写出的歌词报告为空；`report.lossy` 包含除 `bracket-first-tag-adds-token`
以外的全部事件。
