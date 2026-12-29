# 语义取舍

LRC 没有官方规范，下面每一条都是在"保真 / 易用 / 与其它实现兼容"之间挑了
一个。每条写现象、当前选择、理由，以及要改的话先动什么。

> 本文引用的语料数字来自更早的快照，不能从当前语料复现；当前基线见
> [research/corpus.md](../research/corpus.md#2026-11-快照)。

总原则：

- 默认宽松。真实世界的 LRC 很野，过早收严会误伤真实文件；更严的需求走
  `ParseOptions(strict=True)` 或 `validate()`。
- 不确定的地方告警而不是猜。
- 解析器不产出 `validate()` 判为 error 的数据。
- 以 [SPL](https://moriafly.com/standards/spl.html) 为语义参照，偏离处逐条
  记录（[对照表](../research/spl.md)）。

## 时间

- 内部精度是毫秒。输出 2 位尾数时有损截断（555ms 写成 `.55`，读回 550ms）。
- 时间标签接受 1-6 位尾数、1-4 位分钟；秒数越界（`[00:99.000]`）按字面折算
  并告警。尾数 4-6 位按"秒的小数部分"截断到毫秒，而不是 SPL 字面读法的
  "毫秒数"，理由见 [spl.md](../research/spl.md#有意偏离)。
- 尾数前的分隔符可以是 `.` 也可以是 `:`，所以无小数点的 `[01:02:03]` 读作
  1 分 2.03 秒，而不是 1 小时 2 分 3 秒。带小数点的四段写法
  `[hh:mm:ss.fff]`（1-2 位小时、1-6 位小数，行标签与逐字标签均适用）与
  `[mm:ss:cc]` 零歧义，解析为毫秒，写出时规范化为 `[mm:ss.fff]`；小时模式下
  分钟 >= 60 同样按字面折算并告警。调研见
  [research/timetags.md](../research/timetags.md)。
- 能写出的最大时间是 `[9999:59.999]`，更大的时间戳 `dumps()` 抛
  `TimestampOverflowError`，而不是写出读不回来的标签。
- 行尾时间可选，`LyricLine.end is None` 是常态而不是异常。`duration` 此时也是
  `None`。需要"持续到下一行开始"时用 `ParseOptions(fill_implicit_line_end=True)`；
  字幕导出会自己推断（下一行的 `start` 或 `SubtitleOptions.default_duration_ms`）。
  涉及时长的新 API 都要写明 `end is None` 的处理。
- 由逐字标记推断出的行尾若不晚于行首，丢弃该推断并告警，词元自身的时间原样
  保留。

## 时间范围查询

- 现象：播放或编辑时经常要按时间范围取行；行的 `end` 可能未知，输入也不保证
  有序。
- 选择：`lines_in_range(start_ms, end_ms)` 只做交集，闭区间，边界点也算。
  `end is None` 的行按下一个严格更大的 `start` 推断；最后一行没有 `end` 时视为
  延伸到区间终点。参考行不单独返回，返回顺序沿现有行序；`end_ms < start_ms` 抛
  `ProgrammingError`。
- 理由：查询是只读视图，不改变数据。用严格更大的 `start` 推断，重复时间戳的行
  不会被压成零长度，和"行持续到下一句真正开始"的播放语义一致。解析端的
  `fill_implicit_line_end` 按排序后的下一项处理，字幕导出在末行用
  `default_duration_ms` 兜底；三者用途不同，不能简单统一。
- 要改的话先动什么：先定重复时间戳和末行 `end is None` 的归属，再改
  `query.py` 的推断与[用户指南](../guide/query-and-merge.md)的说明。

## 乱序与负时间戳

- 现象：真实文件里可能有 `start` 递减的行（语料 0 例，历史上见过），以及
  应用 offset 后变负的时间戳。
- 选择：解析端照原样保留，`validate()` 报告（`unsorted` 是 error，
  `duplicate-start` 是 warning）。`apply_delta()` 与
  `apply_metadata_offset()` 遇到下溢默认（`on_underflow="raise"`）抛
  `TimestampUnderflowError`；传 `on_underflow="clamp"` 时将下溢时间戳截断到
  `0`，并将原本有效但因截断退化到 `end <= start` 的行/词元 `end` 清为 `None`。

## 逐字标记

- 逐字标记必须落在 `[行首, 行尾]` 之内且递增（SPL）。越界或递减的标记被忽略，
  两侧文本合并，不丢字，并告警。
- 相邻标记相等视为正常写法（逐字行里空格词元与下一个词共享时间戳），静默
  合并，只记 debug。语料里相等 1917 次、递减 0 次。

## 多个行首标签加逐字标记

- 现象：`[t1][t2]文本<...>` 既可以是重复行简写，也可以是"行标签 + 延迟的
  首字标签"。
- 选择：整行标签非递减且正文里还有其它时间标签时，读成一行（首字延迟）；
  出现递减时按重复行展开，第二行里越界的逐字标记按 SPL 忽略。写出时规范化成
  SPL 的形式（中间标记 `<...>`，行尾 `[...]`）。
- 理由：语料里这种写法 199 行，197 行两标签相差 0.1-1.3 秒，按重复行读会得到
  两条几乎相同的行。SPL"局限性"一节的读法与此不同。
- 代价：剩下 2 行（差值 15 秒以上）会被读成"首字延迟 15 秒"。目前不发报告
  事件；如果以后有需求，先定阈值与事件码。

## 空正文行

- 现象：只有时间标签、没有正文的行，如 `[00:20.82]`。可以读成"空行 / 清屏"，
  也可以读成"上一行到此结束"，两者文本同形，时间上也等价（上一行都在这一刻
  结束）。差别在两处，分开决定。

是否保留为一行：

- 选择：默认（`ParseOptions.keep_empty_lines=False`）按 SPL 读作纯结束标记，
  给最近一行有正文的歌词补 `end`，不产生空歌词行；需要保留空行占位的场景可通过
  `ParseOptions(keep_empty_lines=True)` 选择退出，此时方括号空正文行保留为空的
  `LyricLine`，且不再写回上一行的 `end`（要由空行填上一行 `end` 时另开
  `fill_implicit_line_end=True`）。
- 理由：本库的默认消费方以时间为主（字幕导出、对齐、按行遍历），主流转换器
  （Subtitle Edit、FFmpeg 的 SAMI / PGS 解码器）与 AMLL、SPL 都这样读。这是选了
  一派：播放器与通用解析器多数保留空行，用它在滚动列表里占位。生态对照见
  [research/blank-lines.md](../research/blank-lines.md)。
- 补不上的标记分两种：与上一行已有结尾重合的是冗余写法，只计数
  （`end_markers_redundant`）；其余（前面没有歌词行、不晚于上一行开头、上一行已在
  别的时刻结束）记 `end-marker-ignored`。两者都只丢一个时间点，不算 strict 要拒绝
  的情况。

能不能当锚点：

- 选择：无论是否开启 `keep_empty_lines`，任何没有正文的行都不参与翻译识别，
  不当锚点，不当宿主，也不当参考行：后面的无标签行仍挂到上一句真实歌词上；
  同时间戳的真实歌词取代空行；空行落在已有歌词的时间点上时丢弃。
- 理由：SPL 明文规定。反过来做时，下一句真实歌词会被挂成空行的翻译：语料里若把
  空正文行读成空行有 420 处（138 个文件）。生态里出这个问题的实现（LDDC、
  lrc-file-parser 的保留模式）都是"空行算一行"与"同时间戳合并为翻译"同时成立。

空正文行的写出与历史尖括号空 cue：

- `dumps()` 写出空正文行时一律写标准方括号 `[start]`，省略该行自身的 `end` 或
  逐字时间，并记 `empty-line-as-end-marker`（warning / lossy）。不自造裸尖括号
  `<start>` 方言：真实播放器只认 `[start]`；默认解析下它折叠成上一行结束标记并
  在一轮后收敛，配合 `ParseOptions(keep_empty_lines=True)` 则完整往返。
- 解析端仍宽松兼容历史上整行只有尖括号标签（`<00:01.000>`）的输入，读为空正文行，
  同样不当锚点或宿主。
- 带参考行的空正文行写出后，第一条参考行会在重新解析时取代空行成为正文，
  `dump_with_report` 额外记 `empty-line-references`。

默认模式下（`keep_empty_lines=False`），`[t1][t2]`（空正文加两个标签）按第一
个能生效的标签收尾，即 `end = t1`，而不是读成“t1 到 t2 的空区间”；开启
`keep_empty_lines=True` 时，则分别在 `t1` 和 `t2` 各保留一条空正文行。

## 空白

- 标签之后只剩空白时算正文：`[00:01.000]` 后跟两个空格，正文是 `"  "`。
  否则 `dumps` 写出的这种行无法往返。
- 没有标签的空白行是分隔符，重置参考行锚点。

## 参考行

- 没有时间标签、紧跟在歌词行后的行挂成该行的参考行（翻译、音译），与主行
  同时间戳的行也是。识别方式与 SPL 一致。
- 没有锚点的行按孤儿行告警丢弃。
- 没有正文的参考行（只剩逐字标记）不写出：它只能写成方括号开头的无正文行，
  而解析端会把那读成上一行的结束标记，既丢参考行又改上一行的时间。真实语料里
  这种参考行 0 条。要支持它只能造新语法。

## 合并

- 默认按 `start` 精确匹配；命中的 `other` 行挂到同时间点首次出现的主行的
  `reference_lines` 上，同一时间点的多个 `other` 行全部保留。
- `MergeOptions(tolerance_ms=N)` 在精确匹配之后做模糊匹配：只在未匹配的主行里找
  `abs(delta) <= N` 的最近一行；每个主行最多一次，距离相同时取更早的主行。
  默认 0，即只做精确匹配；几毫秒的时间轴偏差通常传 10 左右。
- `other_as_refline_only=False` 时，仍未匹配的 `other` 行保留为新行；默认丢弃。
- `MergeReport` 记录精确/模糊匹配数、未匹配的主行与 `other` 行 `start`，以及
  模糊匹配对。模糊匹配必须可审计。
- metadata 以主歌词为准，`other` 独有的 key 追加。`merge` / `merge_with_report`
  不修改输入；`merge_inplace` / `combine_inplace` 原地修改主歌词。
- `combine` / `combine_inplace` 固定精确匹配；`+` / `+=` 不支持，调用直接抛
  `TypeError`，不返回 `NotImplemented`。

## metadata

- 只有整行都由 `[key: value]` 构成时才算 metadata 行；正文中间的
  `[to: sender]` 不会把整行吞掉。
- key 规则：单个 `#`（`[#: ...]` 注释标签），或字母开头、字母数字、最多 16 位
  （`regex.METATAG_KEY_REGEX`）。无冒号的 `[# ...]` 与裸 `#` 不算 metadata。
- 注释标签 `[#: ...]` 归入 `metadata`（可重复，读全部注释用
  `metadata.getlist("#")`）。已知限制：文件头里与其他 ID 标签穿插的注释会保留
  顺序，但穿插在歌词正文之间的注释写出时会归拢到文件顶部，不保留在正文中的相对
  位置。
- value 的边界由配对方括号决定：`[al: Album [Deluxe]]` 读作 `Album [Deluxe]`。
  不平衡时（`[ti: 50% ]off]`）整行按正文处理，不猜边界；写出这类 value 时告警
  但照常写出。不引入转义语法，理由见 [not-planned.md](not-planned.md)。
- 容器是 `Metadata`：有序，同名可重复。三种读法口径固定：
  - dict 视角（有损）：整个 `Mapping` 协议，即 `meta["ti"]`、`get()`、
    `keys()`、`values()`、`items()`、`len()`、`dict(meta)`、`to_dict()`，
    每个 key 一条，同名取最后一次出现。
  - 无损视角：`to_pairs()`、`getlist()`，按出现顺序给全部条目。
  - 写入：`add()` 追加，`set()` / `meta[k] = v` 替换（位置取首次出现处）。
- `items()` 守 `Mapping` 约定，而不是像 werkzeug `Headers` 那样返回全部条目：
  把 `Metadata` 当普通 `Mapping` 消费的代码（`for k, v in meta.items()`）不该
  因为重复项拿到同一个 key 两次。无损读取只走显式入口，与 httpx 的
  `multi_items()` 同一取向。
- 代价：`len(meta)` 与 `len(meta.to_pairs())` 不等。ty 对
  `Mapping | Iterable[tuple]` 的 isinstance 收窄会算错，所以 `Metadata.extend`
  用重载加 `object` 实现签名。调研见 [research/metadata.md](../research/metadata.md)。
- `[offset:]` 不自动应用，符号见 [research/offset.md](../research/offset.md)。

## 相等性与 `in`

- `Lyrics` 的相等性比较行序列加 metadata，metadata 按全部条目比，重复项与
  顺序都算数。与普通列表比较时只比行。它比较数据对象，不承诺跨写法不变：
  从源文本解析后再写回，token 时间可能因为省略冗余标签而归一化。往返检查
  按行级视图比较，见「往返保真度」。
- `str in <模型>` 在四个模型上会有不同读法（子串 / 词元相等 / 行相等），
  为避免误读，现在统一抛 `TypeError`。文本查找用 `contains_text()` /
  `find_text()` / `find_regex()`。

## 往返保真度

不变量（`tests/test_roundtrip_matrix.py`）：

1. 解析器的输出通过自己的 `validate()`。
2. `dumps` 最多一轮收敛：`dumps(loads(d))` 第二轮起不变。
3. 格式良好的语料 dump → load 后行结构不变。

`loads(dumps(x))` 的相等保证到行级（下面列出的已知有损写法除外）：每行的
`start` / `end` / `text` / `reference_lines` 文本一致，metadata 的全部条目一致。
token 级时间可能变化：写出时会省略与行首相同的冗余逐字标签，并把独立结束标记
改成行内标签，这两处都是写法归一化，不改变行级语义。需要检查往返时按行级视图
比较，不要直接比较 `Lyrics` 对象或 `to_dict()` 里的 token 时间。

已知有损的写法：选项自身的代价照常写出，按真实后果记录
（`use_bracket_for_byword_tag=True` 且首词元晚于行首时，后面没有别的标签会读回
两行，记 warning；后面还有逐字或行尾标签时读回一行、多一个零文本词元，只记
debug。判据与解析器 2b 分支相同，由 `tests/test_properties.py` 用真实重新解析
核对）；空正文行按标准方括号 `[start]` 写出并省略自身 `end`/逐字时间，记
warning（`empty-line-as-end-marker`，需按空行读回请传
`ParseOptions(keep_empty_lines=True)`）；无法用 LRC 表达的跳过并记 debug
（没有正文的参考行）。调用方主动降级（`with_metadata=False`、
`with_byword_tags=False`、`with_line_end_tags=False` 或 2 位小数截断）按要求
省略，不发告警；字幕互转丢弃逐字标记与 metadata，是格式差异，不算有损。

## 行尾

- 解析不关心行尾：LF、CRLF、单独的 CR 都按行切开，结果相同。
- 写出的行尾只由 `SerializationOptions.line_ending` 决定（`"lf"` 默认，或
  `"crlf"`），与平台无关，所以同一份歌词在任何系统上 `dumps()` 都是同一个字符串。
  不提供"跟随操作系统"：Python 的文本模式写文件已经在做这件事，库再做一遍会在
  Windows 上写出 `\r\r\n`。
- 解析只探测、不沿用。源文本的行尾在 `ParseReport.line_ending` 与
  `detect_line_ending()` 上，取值 `"lf"` / `"crlf"` / `"mixed"` / `None`（没有换行）。
  它不挂在 `Lyrics` 上：行尾是源文本的属性，挂在数据对象上就得为 `copy`、`combine`、
  `==`、`to_dict` 各定一套规则，手工构造的对象也没有合理的值。
- 探测只有在读入时没做换行转换才有意义，即 `newline=""` 或二进制读入。CLI 读写都
  这样做，`offset --line-ending keep` 因此能沿用原文件的行尾。

写回的尾数位数与行间空行由 `SerializationOptions` 决定，末尾恒有换行；不随
源文本自动变化。

## 序列化输出

`dumps()` 写出固定的规范形式，同一份数据在任何平台上得到同一个字符串。默认写法：

- 时间标签统一 3 位毫秒。源里的 2 位尾数会被补齐（`550ms` 写成 `.550`），语义
  不变；需要其它位数时显式传 `line_tag_decimal_length` /
  `word_tag_decimal_length`。
- 显式行尾写成行内标签 `[start]text[end]`。源里的独立结束标记行读成
  `line.end`，写出时不再保留独立行。
- 逐字行的行首与首词元相同时，省略冗余的 `<行首>` 标签；该词元从行首开始。
- metadata 写成 `[key: value]`，顺序与同名重复项保留。
- 行尾默认 `"lf"`，末尾一定有换行；行间默认用 `"\n"` 分隔，即每两句之间一个
  空行。这些都由 `SerializationOptions` 决定。
- 库不探测源文本的风格。`detect_line_ending()` 只报告源文本；要不要写回由调用方
  显式传 `line_ending`。

## 字典与 JSON

`to_dict()` / `from_dict()` 用于传输与调试，不是长期稳定的存储格式，没有
schema 版本。`to_dict()` 的 metadata 是有损的 dict 视角，无损导出用
`metadata.to_pairs()`。不提供 `to_json()`，见 [not-planned.md](not-planned.md)。

## Python 下限

`requires-python` 是 `>=3.9`，所以代码与测试不用 `zip(..., strict=True)`
（3.10+）。下限抬到 3.10 后交给 ruff 的 B905 统一处理。
