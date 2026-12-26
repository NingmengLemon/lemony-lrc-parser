# 架构

## 模块分工

| 模块 | 职责 |
| --- | --- |
| `models/` | 数据模型子包：`options.py`（选项 dataclass）、`line.py`（`LyricToken` / `BasicLyricLine` / `LyricLine`）、`lyrics.py`（`Lyrics` 聚合入口）；`__init__.py` 重导出全部公开符号，搜索与范围查询委托给 `query.py`，合并委托给 `merge.py`，偏移委托给 `offset.py` |
| `query.py` | 文本与时间范围查询：`contains_text` / `find_text` / `find_regex` / `contains_regex` / `lines_in_range` |
| `merge.py` | 歌词合并：精确/模糊匹配、`MergeOptions` / `MergeReport` |
| `metadata.py` | `Metadata`：有序、同名可重复的 ID 标签容器 |
| `parser.py` | LRC 文本 → `Lyrics`。公共入口 `parse_line` / `parse_lrc` / `parse_with_report`，内部是 `LrcParser` |
| `report.py` | 解析报告 `ParseReport` / `ParseEvent` 与 strict 的触发集合 `STRICT_ERROR_CODES`；序列化报告 `DumpReport` / `DumpEvent` 与 `LOSSY_DUMP_CODES` |
| `serializer.py` | `Lyrics` → LRC 文本。公共入口 `dump_lrc` / `dump_with_report`，内部是 `_Writer` |
| `style.py` | 源文本书写风格的探测（目前是行尾 `detect_line_ending`），只探测不应用 |
| `validation.py` | 对结果数据做一致性检查，产出 `ValidationIssue` |
| `subtitle.py` | SRT / WebVTT 双向转换 |
| `offset.py` | 整体时间偏移 |
| `timetag.py` / `regex.py` | 时间标签的解析与格式化、正则常量，纯函数 |
| `cli.py` / `__main__.py` | `python -m lemony_lrc_parser`，只做参数、文件读写、输出和退出码 |
| `_utils.py` | 跨模块的内部小工具，不对外 |

依赖方向：`cli` 依赖核心库，核心库不感知 CLI；`validation` 只消费 `models`，
不依赖 parser 与 serializer。

## `Lyrics` 是聚合入口

`Lyrics` 实现 `collections.abc.Sequence[LyricLine]`（私有 `_lines` 列表，
`BasicLyricLine` 同理实现 `Sequence[LyricToken]`），同时承担面向对象的 API
入口：`loads` / `dumps`、`validate`、`combine`、`apply_delta`、`to_srt` 等都在
它身上。这些方法通过函数级延迟导入委托给各自模块，`models/lyrics.py` 只放入口，
不放实现。

这是有意的取舍：用一个对象拿到全部高频操作，代价是 `Lyrics` 的方法面会变宽。
控制办法是只把高频、直觉上属于歌词对象的能力挂成方法，低频的工具型能力做成
独立模块的函数，顶层 `__all__` 保持克制。

不继承 `UserList`（也不继承带 `__iadd__` 的 `MutableSequence`），避免拖入
`*`、`<`、`sort()`、公开 `.data` 与静默列表拼接等无关行为；变更通过显式方法
（`append` / `extend` / `insert` / `pop` / `remove` / `clear` 与下标赋值/删除）
提供并校验元素类型。基础变更方法不自动排序也不校验时间不变量，按时间维护统一走
`add_line` / `sort_inplace` / `sorted` 与 `validate()`。

## 解析器

`parse_lrc` 是 `LrcParser` 的薄包装。解析状态（metadata、行池、参考行锚点、
结束标记的收尾目标、报告）挂在实例上，`parse()` 先 `reset()`，所以实例可复用；
`parse_raw_line()` 支持逐行喂入，此时重置由调用方负责。`LrcParser` 不在
`__all__` 里，属于内部对象。

`parse_line()` 内部发生的事件以 `ParseEvent` 的形式通过 `on_event` 回调交给
`LrcParser`。`parse_line()` 不知道源文件行号，所以事件的 `line_no` /
`raw_line` 为空，由 `LrcParser` 用 `dataclasses.replace` 补上再写进报告。
回调收对象而不是拆开的字段，以后给事件加字段不会破坏回调签名。

## 报告、校验与 strict 的关系

三者覆盖不同阶段，共用一套 kebab-case 代码命名：

- `ParseReport` 是事后审计：解析过程中丢了什么、忽略了什么、改了什么。干净
  文件的报告为空，正常操作只进计数。
- `ParseOptions(strict=True)` 是当场拒绝：报告里属于 `STRICT_ERROR_CODES`
  的事件直接抛 `InvalidLyricsError`。事件先入报告再抛，接住异常后仍能读到
  已累积的报告。
- `validate()` 检查结果数据本身，不关心它是解析来的还是手工构造的。

strict 的判据只有一句：解析器不得不丢掉文件里的正文或逐字时间。
`line-filtered` 不触发（那是调用方要求丢的）；补不上的结束标记不触发（只丢
一个时间点，真实曲库里约一成的文件有）；metadata key 不合法、`offset`
不可解析也不触发（不影响解析结果，归 `validate()`）。

CLI 的 `validate` 把前后两者都输出：先是解析报告（位置是源文件行号），再是
校验问题（位置是解析后的行下标）。`STRICT_ERROR_CODES` 里的事件和 error 级
校验问题都算 error，`--fail-on-error` 据此决定退出码。它只管退出码，不改解析
行为，所以没有沿用 "strict" 这个词。包入口在 `lemony_lrc_parser` 根 logger
上挂载了 `NullHandler`，消费方未配置 logging 时库的 warning 不会经 Python 的
last-resort handler 刷到 stderr；调用方自己配置的 handler 不受影响。

## 序列化报告

写出一侧的对应物是 `DumpReport`，由 `serializer._Writer` 在写的同时收集，结构与
`ParseReport` 平行，但位置字段不同：写出时没有源文件，所以用 `line_index` /
`reference_index` 指向 `Lyrics` 里的对象，metadata 事件带 `metadata_key`。

判据是"重新解析能不能读回原数据"。读不回的进 `LOSSY_DUMP_CODES`；
`bracket-first-tag-adds-token` 只改词元结构、不丢正文与时间，所以单列。每个事件
同时打日志，级别与事件严重度一致（会丢数据的 warning，不丢的 debug），报告与日志
不会说两套话。

写出时不检查数据本身是否自洽（乱序、重复 `start` 等），那是 `validate()` 的事；
报告只描述"写出这一步做了什么"。

## 演进方向

- 有状态、策略、报告需求的功能做成独立模块：合并（`merge.py`）、统计与特征
  （`analysis.py`）、规范化、差异比较。
- 纯转换不硬拆：`timetag.py` / `regex.py` 保持纯函数；`subtitle.py` 在出现
  第三种字幕格式之前不拆成包。
- 版本还在 0.x，内部边界整理趁现在做，避免稳定版之后再破坏兼容。
