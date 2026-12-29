# Changelog

本文件记录 `lemony-lrc-parser` 的版本变更. 格式参考
[Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/), 版本号遵循
[语义化版本](https://semver.org/lang/zh-CN/).

> 历史版本条目按 `Added` / `Changed` / `Fixed` / `Removed` / `Docs` / `Tooling`
> 分类. 版本号与 git tag 一一对应 (`v0.4.0`), 由 CI 在版本号滚动时自动打 tag 并
> 创建 GitHub Release (预发布版本 `-aN` / `-bN` / `-rcN` 会标记为 prerelease).
> 功能规划见 [`docs/roadmap.md`](docs/roadmap.md), 其余开发文档的索引见
> [`docs/README.md`](docs/README.md).

## [Unreleased]

## [0.7.0] — 2026-12-29

破坏性版本: 核心容器迁移至 `Sequence`、移除空正文行尖括号方言并补齐
`keep_empty_lines` 闭环, 新增带小时时间标签、`[#: ...]` 注释标签、显式
`apply_metadata_offset()` 与下溢 `clamp` 策略、纯行级序列化降级开关以及
`validate()` metadata value 检查, 并将 `models.py` 拆分为 `models/` 子包.
代码与 `0.7.0b2` 相同 (仅补充文档与支持范围说明). 从 `0.6.x` 升级前请看
下面的「从 0.6.x 迁移」; 各条目的完整细节见后面的 `b2` 与 `b1` 段落.

### 从 0.6.x 迁移

- `Lyrics` 与 `BasicLyricLine` 不再继承 `collections.UserList`, 改为实现
  `collections.abc.Sequence` 并提供显式变更方法 (`append` / `extend` /
  `insert` / `pop` / `remove` / `clear` 及下标赋值与删除, 均校验元素类型):
  `isinstance(x, UserList)` 与 `isinstance(x, MutableSequence)` 为 `False`,
  不再提供 `.data`、`.sort()` 与 `*` / `<` 运算符. 排序请用
  `lyrics.sort_inplace()` / `lyrics.sorted()`.
- `dumps()` 不再把空正文行写成尖括号方言 (`<00:01.000>` /
  `<00:01.000><00:02.000>`), 改为标准方括号 `[00:01.000]` (省略空行自身的
  `end` 或逐字时间) 并记录 `empty-line-as-end-marker` (进
  `LOSSY_DUMP_CODES`). 默认解析会将其折叠为上一行结束标记; 需要读回为空行
  请传 `ParseOptions(keep_empty_lines=True)`.
- `metadata["offset"]` 的整数校验与解析收紧为严格 ASCII 带符号整数, 不再接受
  Python 下划线写法 (`1_000`) 或全角数字 (`５００`).

### 新功能一览

- `ParseOptions(keep_empty_lines=True)`: 可选把方括号空正文行保留为空的
  `LyricLine` (不修改上一行的 `end`, 仍不当参考行锚点或同时间戳歌词宿主).
- 解析与 `parse_timetag()` 支持带小数点的四段带小时时间标签
  (`[hh:mm:ss.fff]` / `<hh:mm:ss.fff>`), 写出时规范化为 `[mm:ss.fff]`; 无小数点
  的 `[01:02:03]` 继续按 `[mm:ss:cc]` 解析.
- 解析、校验与序列化支持 `[#: ...]` 注释标签, 多条按出现顺序存入 `metadata`
  (`metadata.getlist("#")`); 无冒号 `[# ...]` 与裸 `#` 不视为注释.
- `Lyrics.apply_metadata_offset(*, positive_means, clear_metadata=True,
  on_underflow="raise")` 与顶层 `apply_metadata_offset()` (以及
  `OffsetPositiveMeans` / `UnderflowPolicy`), `Lyrics.apply_delta()` 与 CLI
  `offset --on-underflow {raise,clamp}` 同步支持 `"clamp"` 下溢截断策略.
- `SerializationOptions` 末尾追加正交开关 `with_byword_tags: bool = True` 与
  `with_line_end_tags: bool = True`, 可将 Enhanced LRC / SPL 降级为传统纯行级
  `[mm:ss.xxx]正文` 格式.
- `validate_lyrics()` / `Lyrics.validate()` 对齐序列化端检查, 按
  `metadata.to_pairs()` 遍历全部条目 (含重复项), 新增
  `metadata-value-unbalanced` / `metadata-value-newline` 并逐条检查
  `offset-not-int`.
- `models.py` 拆分为 `models/` 子包 (`options.py` / `line.py` / `lyrics.py`),
  公开导入路径不变.

### Tooling & Docs

- CI 测试矩阵与 classifier 新增 PyPy (`pypy3.11` / `pypy3.12`) 与
  free-threaded CPython (`3.14t` / `3.15t`).
- 更新 `docs/guide/README.md` (`0.7.x`)、`docs/design/semantics.md` (补充空行
  `[start]` 与主动降级说明) 以及顶层 `README.md` / `README.en.md` 运行时范围.

## [0.7.0b2] — 2026-12-27

0.7.0 的第二个 beta 预发布版本: 补齐序列化端的纯行级降级开关、偏移下溢的
`clamp` 策略以及 `validate()` 对 metadata value 的一致性检查, 并从单值类型提示
中移回 `"#"` 键.

### Added

- `SerializationOptions` 新增正交开关 `with_byword_tags: bool = True` 与
  `with_line_end_tags: bool = True`: 关闭 `with_byword_tags` 会剥掉主行与参考
  行中的所有逐字时间标签 (不触发逐字相关告警), 关闭 `with_line_end_tags` 省略
  行尾 `[end]` 标签; 两者同时关闭可将 Enhanced LRC / SPL 有损降级为传统纯行级
  `[mm:ss.xxx]正文` 格式, 适配不兼容逐字或行尾标签的播放器.
- `Lyrics.apply_delta()`、`Lyrics.apply_metadata_offset()` 与顶层
  `apply_metadata_offset()` 新增关键字参数 `on_underflow: UnderflowPolicy`
  (`"raise"` | `"clamp"`, 默认 `"raise"`), CLI `offset` 同步新增
  `--on-underflow {raise,clamp}`: 传入 `"clamp"` 时将下溢时间戳截断到 `0`
  (适配把作词/作曲等信息写在 `[00:00.000]` 的曲库), 并把因截断退化到
  `end <= start` 的原有效 `end` 清为 `None`.
- `validate_lyrics()` / `Lyrics.validate()` 对齐序列化端的 metadata value 检查:
  按 `metadata.to_pairs()` 遍历全部条目 (含重复项), 新增
  `metadata-value-unbalanced` 与 `metadata-value-newline` (warning 级), 并对
  所有重复 `offset` 条目检查 `offset-not-int`.

### Changed

- **相对 0.7.0b1 调整**: 从 `MetadataKey`、`COMMON_METADATA_KEYS` 与
  `MetadataDict` 移除 `"#"`, `MetadataDict` 恢复常规 class 定义; 解析、校验与
  序列化对 `[#: ...]` 注释标签的兼容保持不变.

## [0.7.0b1] — 2026-12-26

0.7.0 的首个 beta 预发布版本 (公开 API 尚未冻结, 稳定前仍可能调整): 将核心容器
从 `UserList` 迁移至 `Sequence`、移除空正文行尖括号方言并补齐
`keep_empty_lines` 闭环, 同时支持带小时时间标签、`[#: ...]` 注释标签与显式
`apply_metadata_offset()`, 并将 `models.py` 拆分为 `models/` 子包.

### 从 0.6.x 迁移

- `Lyrics` 与 `BasicLyricLine` 不再继承 `UserList`: `isinstance(x, UserList)` /
  `isinstance(x, MutableSequence)` 为 `False`, 不再提供 `.data`、`.sort()` 与
  `*` / `<` 运算符; 排序请用 `lyrics.sort_inplace()` / `lyrics.sorted()`.
- `dumps()` 不再把空正文行写成尖括号方言 (`<00:01.000>`), 改为标准方括号
  `[00:01.000]` 并记录 `empty-line-as-end-marker`; 默认解析会将其折叠为上一行
  结束标记, 如需按空行读回请传 `ParseOptions(keep_empty_lines=True)`.

### Added

- 解析、校验与序列化支持 `[#: ...]` 注释标签: `METATAG_KEY_REGEX` 允许单个 `#`
  作为 metadata key, `MetadataKey`、`COMMON_METADATA_KEYS` 与 `MetadataDict`
  同步加入 `"#"`. 多条注释按出现顺序保留在 `metadata` 中 (可用
  `metadata.getlist("#")` 读取), 不再被当作孤儿行丢弃或挂成上一行的参考行;
  无冒号的 `[# ...]` 与裸 `#` 仍不视为注释. 已知限制: 穿插在歌词正文之间的
  `[#: ...]` 写出时会归拢到文件顶部, 不保留正文中的相对位置.
- `ParseOptions(keep_empty_lines=True)`: 可选把方括号空正文行 (`[00:20.82]`)
  保留为空的 `LyricLine` (不修改上一行的 `end`, 仍不当参考行锚点或同时间戳歌词的
  宿主), 与标准 `[start]` 写出形成无方言闭环.
- 序列化事件 `empty-line-as-end-marker` (进 `LOSSY_DUMP_CODES`): 空正文行按标准
  方括号 `[start]` 写出时记录该事件 (含省略 `end`/逐字时间的提示).
- `Lyrics.apply_metadata_offset(*, positive_means, clear_metadata=True)` 与顶层
  `apply_metadata_offset()` (以及类型别名 `OffsetPositiveMeans`): 显式把
  `metadata["offset"]` 固化进时间戳; 强制通过 `positive_means="earlier" | "later"`
  指明正值方向 (无默认值), 默认应用后删除 `offset` 标签, 避免播放器重复偏移.
- 解析端与 `parse_timetag()` 支持带小数点的四段带小时时间标签 (`[hh:mm:ss.fff]` /
  `<hh:mm:ss.fff>`, 小时 1-2 位、小数 1-6 位), 写出时规范化为 `[mm:ss.fff]`;
  无小数点的 `[01:02:03]` 继续按 `[mm:ss:cc]` 解析, 避免与既有曲库冲突.

### Changed

- **破坏性**: `dumps()` 写出空正文行时不再自造尖括号方言 (`<start>` /
  `<start><end>`), 改为写出标准方括号 `[start]` (省略空行自身的 `end` 或逐字
  时间) 并发出 `empty-line-as-end-marker` 告警. 默认解析下它折叠成上一行结束标记,
  需要读回空行请传 `ParseOptions(keep_empty_lines=True)`.
- **破坏性**: `Lyrics` 与 `BasicLyricLine` 不再继承 `collections.UserList`,
  改为实现 `collections.abc.Sequence` 并提供显式变更方法 (`append` / `extend` /
  `insert` / `pop` / `remove` / `clear` 及下标赋值与删除, 均校验元素类型):
  - `isinstance(x, UserList)` 与 `isinstance(x, MutableSequence)` 变为 `False`,
    不再暴露 `.data` 属性或不可用的 `.sort()` 方法.
  - `*` / `<` 等无意义运算符自然抛 `TypeError`, 无需再在 `pyproject.toml` 里
    全局忽略 `ty` 的 `invalid-method-override` 规则.
- `models.py` 拆分为 `models/` 子包 (`options.py` / `line.py` / `lyrics.py`),
  `Lyrics.apply_delta()` 的校验与下溢检测下沉到 `offset.py`;
  `lemony_lrc_parser` 与 `lemony_lrc_parser.models` 的公开导入路径保持不变.

### Fixed

- `metadata["offset"]` 的整数校验与解析 (`validate_lyrics` /
  `apply_metadata_offset`) 收紧为严格 ASCII 带符号整数, 不再接受 Python 下划线
  写法 (`1_000`) 或全角数字 (`５００`).
- `dump_with_report()` 仅在空正文行存在非空文本的参考行时才发出
  `empty-line-references`, 避免与全空参考行跳过提示重复.

### Tooling

- CI 测试矩阵新增 PyPy (`pypy3.11` / `pypy3.12`) 与 free-threaded CPython
  (`3.14t` / `3.15t`), 并在 `pyproject.toml` 补上 `Implementation :: CPython`
  与 `Implementation :: PyPy` classifier.

## [0.6.1] — 2026-12-26

补丁版本: 修复库日志默认行为、字幕 BOM 解析与若干参数校验细节, 并完成 0.6.x
用户指南拆分与文档整修.

### Fixed

- 包入口 `__init__.py` 为 `lemony_lrc_parser` 根 logger 挂载 `logging.NullHandler()`,
  消费方未配置 logging 时不再经 `logging.lastResort` 向 stderr 输出裸 warning;
  `cli.py` 随之移除临时的 `_quiet_library_logs()`.
- `parse_srt()` / `parse_webvtt()` 去除前导 UTF-8 BOM (`\ufeff`), 避免带 BOM 且首行
  即时间轴的字幕漏掉首条 cue.
- `merge()` / `combine()` 传入混杂非 `LyricLine` 元素的可迭代对象时立即抛 `TypeError`,
  不再静默丢弃非法元素.
- `Lyrics.apply_delta()` 与 `<<` / `>>` 拒绝 `bool` 与非整数入参 (`apply_delta` 抛
  `ProgrammingError`, 运算符返回 `NotImplemented` 触发 `TypeError`).

### Docs

- 顶层 README 收拢为概览、安装、快速开始和文档索引, 详细用法拆到
  [`docs/guide/`](docs/guide/README.md), 文档示例测试同步改为
  `tests/test_docs_examples.py` 并增加 README 示例执行与输出校验.
- 整理用户指南与文档索引的表达并统一中文全角标点: 补全数据模型层级、文件读写、
  从零构造、异常、CLI 输出与编码说明, 修正 `strict` 示例与 `[offset:]` 清理步骤,
  并在 `pyproject.toml` 补上 `Documentation` 链接.
- 复核 Python 3.15 正式版下的 `typing-extensions` 下限, 并更新版本支持文档的
  PyPI 快照.
- 同步 SPL 2026-11-02 修订, 记录独立兼容性字段并补 awlrc 用例;
  `docs/research/timetags.md` 补充 `[hh:mm:ss]` 与无歧义 `[hh:mm:ss.fff]` 的区分.

## [0.6.0] — 2026-12-05

破坏性版本: 移除 0.5.x 的弃用项, 这些接口不再产生 `DeprecationWarning`. 从
0.5.x 升级前请看下面的迁移说明; 没有使用这些旧接口的代码不需要改动.

### 从 0.5.x 迁移

- `"text" in <模型>` 不再返回布尔值, 统一抛 `TypeError`. 文本查找改用
  `contains_text()` / `find_text()`; 逐行正则仍用 `find_regex()`.
- `Lyrics` 的 `+` / `+=` 已移除, 调用直接抛 `TypeError`. 合并改用
  `combine(other, other_as_refline_only=False)` 或
  `combine_inplace(other, other_as_refline_only=False)`; 想丢掉对不上的行时,
  用 `combine` 的默认值 `other_as_refline_only=True`.
- CLI `validate --strict` 已移除; 改用 `--fail-on-error`. 它只影响退出码, 与
  API 的 `ParseOptions(strict=True)` 不是一回事.

### Removed

- `str in <模型>` 统一抛 `TypeError`; 文本查找用 `contains_text()` /
  `find_text()`.
- `Lyrics` 的 `+` / `+=` 移除, 直接抛 `TypeError`; 不返回 `NotImplemented`, 避免
  右操作数的 `UserList.__radd__` 把拼接恢复回来. 合并用 `combine` /
  `combine_inplace`.
- CLI `validate --strict` 移除; 用 `--fail-on-error`.

### Tooling

- sdist 排除 `docs/discussions/`; 本地构建不再把被 gitignore 的讨论记录打包,
  `tools/check_sdist.py` 增加对应检查.

## [0.5.1] — 2026-11-03

非破坏性功能版本: 新增时间范围查询、毫秒级容差合并与 Python 3.16 支持;
`+` / `+=` 进入弃用期, 0.6.0 移除.

### Added

- 支持 Python 3.16 (目前是 3.16.0a1): classifier、CI 矩阵与 tox 的 `env_list`
  同步加上. 锁定的开发依赖在 3.16 上都有现成 wheel, 不需要为 alpha 降级任何
  东西; 全量测试在 `-W error` 下通过. `typing-extensions` 沿用
  `python_version >= '3.15'` 那一档, 因为 3.16 与 3.15 的下限表现完全一致 (见
  [`docs/research/typing-extensions.md`](docs/research/typing-extensions.md)).

- `Lyrics.lines_in_range(start_ms, end_ms)`: 按闭区间取有交集的主行. `end` 未知的
  行按下一个严格更大的 `start` 推断, 最后一行延伸到区间终点; 参考行不单独返回.

- `Lyrics.merge` / `merge_with_report` / `merge_inplace`、顶层 `merge_lyrics` /
  `merge_with_report` / `merge_inplace` 与 `MergeOptions` / `MergeReport`: 先按
  `start` 精确匹配, 再按毫秒级容差找最近的未匹配主行; 默认 `tolerance_ms=0`,
  报告区分精确/模糊/未匹配.

### Changed

- `requires-python` 去掉版本上界, 现在是 `>=3.9`. 本库是纯 Python, 上界换不到
  什么: 在超出上界的新解释器上, pip 会回退到更老的发行版, 而历史版本都带着当时
  的上界, 实际结果是直接装不上. "测过哪些版本"改由 classifier 表达, 依据与兜底见
  [`docs/research/python-version-support.md`](docs/research/python-version-support.md).

- `Lyrics.__add__` / `__iadd__` (`+` / `+=`) 弃用: 仍按原来的合并不丢行, 但发
  `DeprecationWarning`, 0.6.0 移除. 改用
  `combine(other, other_as_refline_only=False)` /
  `combine_inplace(other, other_as_refline_only=False)`.

- `Lyrics` 的搜索方法实现迁到 `query.py`, 公开 API 不变.

- `combine` / `combine_inplace` 的实现迁到 `merge.py`, 行为不变.

### Tooling

- `ty check` 在 3.16 上仍按 3.15 语义执行: ty 0.0.80 的 `--python-version` 最高
  只到 3.15, 这一点等上游跟进, 不影响本库的运行时支持.

- `test_roundtrip_matrix.py` 的固定种子随机语料移除; 解析器输出合法性与 dumps
  收敛不变量由 `tests/test_properties.py` 的 hypothesis 策略覆盖.

- 新增 [`tools/corpus_stats.py`](tools/corpus_stats.py), 用于复跑语料统计.

- tox 的 `deps` 补上 `hypothesis`; `python -m` 入口测试把子进程输出固定为
  UTF-8, 本地 tox 环境可以直接跑完整测试.

### Docs

- 用 2026-11 的原始快照重做 [`docs/research/corpus.md`](docs/research/corpus.md);
  旧统计在 `spl.md` / `blank-lines.md` / `semantics.md` 标为历史快照.

- 补充序列化输出规范与往返契约: `dumps()` 写出固定的规范形式; `loads(dumps(x))`
  在默认写法下的相等保证到行级 (已知有损写法除外), token 时间可能因省略冗余
  标签而归一化. 见
  [`docs/design/semantics.md`](docs/design/semantics.md#序列化输出).

## [0.5.0] — 2026-10-11

结构化的读写报告、可重复的 metadata、严格模式与行尾控制. 与 0.5.0rc1 的代码相同.
从 0.4.x 升级先看下面的「从 0.4.x 迁移」; 各项的来龙去脉在后面 rc1 到 b1 的条目里.

### 从 0.4.x 迁移

会当场报错的改动:

- `lyrics.metadata` 不再是 `dict`, 而是 `Metadata` (有序、同名可重复).
  `isinstance(meta, dict)` 为 `False`, `json.dumps(lyrics.metadata)` 抛
  `TypeError`; 改用 `json.dumps(lyrics.metadata.to_dict())`, 或者直接
  `json.dumps(lyrics.to_dict())`. 读写的常用写法不变: `meta["ti"]`、`.get()`、
  `.items()`、`dict(meta)`、`== dict`、`lyrics.metadata = {...}`, 同名取最后一次
  出现的值, 与 0.4.x 一致. 要拿全部条目 (含重复) 用 `to_pairs()` / `getlist()`.
- `lemonyrics` 命令移除, 改用 `python -m lemony_lrc_parser`.
- 超过 `[9999:59.999]` 的时间戳, `dumps()` 抛 `TimestampOverflowError`. 0.4.x 会
  写出解析器读不回来的 5 位分钟标签.

不报错但结果会变的改动:

- `Lyrics == Lyrics` 也比较 metadata. 只有 metadata 不同的两份歌词不再相等.
- `python -m lemony_lrc_parser validate` 先输出解析报告 (孤儿行、被忽略的逐字标记
  等, 位置写成源文件行号 `line N`), 再输出校验问题 (位置写成 `lyrics[N]`, 0.4.x
  里同样写成 `line N`). 解析报告里会丢正文的事件算 error, 所以带孤儿行的文件在
  `--fail-on-error` 下会以退出码 1 返回, 0.4.x 返回 0.
- `validate --strict` 改名 `--fail-on-error`. 旧名仍可用并提示改名, 0.6.0 移除.
- CLI 读写都不做换行转换. 在 Windows 上 `to-srt` / `to-webvtt` 写 LF (0.4.x 经
  文本模式写成 CRLF), `offset` 默认沿用输入文件的行尾.
- 尖括号写的空 cue (`<00:02.000>`) 不再把后面的行挂成自己的翻译. 0.4.x 用户很少
  遇到: 真实文件里几乎没有这种写法, 它来自本库自己的输出.

即将移除:

- `"xxx" in <模型>` (`LyricToken` / `BasicLyricLine` / `LyricLine` / `Lyrics`) 的
  `DeprecationWarning` 写明 0.6.0 起抛 `TypeError`. 按文本查找用
  `contains_text()` / `find_text()` / `find_regex()`.

### 新功能一览

- 解析报告 `parse_with_report()` 与序列化报告 `dump_with_report()`: 把"读入或写出
  时丢了什么"从日志变成数据. 前者的位置是源文件行号, 后者是行下标. README「解析
  报告」「序列化报告」两节有示例.
- 严格模式 `ParseOptions(strict=True)`: 解析时会丢掉正文或逐字时间就当场抛
  `InvalidLyricsError`. 补不上的结束标记不算.
- 行尾 `SerializationOptions(line_ending="lf" | "crlf")`, 默认 `"lf"`, 输出与平台
  无关; 源文件的行尾用 `detect_line_ending()` 或 `ParseReport.line_ending` 探测,
  不自动沿用.
- 安全变更 `add_line()` / `sort_inplace()` / `sorted()`, 正则搜索 `find_regex()` /
  `contains_regex()`, `LyricLine.duration`, 紧凑的调试 repr.
- CLI `offset --line-ending {keep,lf,crlf}`.

## [0.5.0rc1] — 2026-10-11

0.5.0 的候选版本. 公开接口从这一版起冻结, 到 0.5.0 之间只修 bug. 相对 0.5.0b3 有
一处不兼容: `strict=True` 接受的文件变多了 (见下).

### Changed

- **相对 b3 不兼容**: `ParseOptions(strict=True)` 不再因结束标记报错,
  `end-marker-ignored` 移出 `STRICT_ERROR_CODES`. 结束标记 (只有时间戳的行) 不带
  正文, 补不上时丢的只是一个时间点, 不符合 strict "丢掉文件里的正文或逐字时间"的
  判据. 依据: 本地曲库 6646 份里 strict 拒绝 672 份 (10%), 原因全部是这一个代码;
  改后 0 份.
- 与上一行已有结尾重合的结束标记 (行尾已经是这个时刻, 或同一个标记连写几遍) 不再记
  `end-marker-ignored`, 改计入新的 `ParseReport.end_markers_redundant`. 这是最多的
  一类 (190 个文件、1285 个), 于是这些文件的报告变空. 剩下的 `end-marker-ignored`
  在消息里写明原因: 前面没有歌词行、不晚于上一行的开头, 或上一行已在别的时刻结束.

### Fixed

- **尖括号空 cue 会把后面的歌词挂成自己的翻译**. 整行只有尖括号标签的行
  (`<00:02.000>`) 保留为空正文行, 但它仍会成为参考行锚点与同时间戳行的宿主: 紧跟
  其后的无标签行, 或与它同时间戳的歌词, 被挂成空行的参考行, `line.text` 里看不到.
  现在空 cue 不移动锚点; 同时间戳的歌词取代它; 落在已有歌词时间点上的空 cue 被
  丢弃. 方括号的空正文行是结束标记, 不受影响. 真实曲库里没有这种 cue, 它们来自
  本库自己的输出 (`dumps()` 写空正文行、`from_srt()` 读空 cue).

### Added

- 序列化事件 `empty-line-references` (有损): 带参考行的空正文行写出后, 读回时第一条
  参考行会成为这一行的正文. 这正是 0.4.0 及更早把"空行 + 同时间戳歌词"读出来的
  形状, 用旧版本解析出的对象再写出时会遇到.

### Docs

- `docs/research/blank-lines.md`: 空正文行在各家实现 (FFmpeg、mpv、AMLL、
  Subtitle Edit、LDDC 等) 与其它字幕格式里的读法, 以及连续空行的语料统计.
  `semantics.md` 把空正文行拆成"是否保留为一行"与"能不能当锚点"两个决定.
- roadmap 新增 PARSE-5: 可选把空正文行保留为空行.

## [0.5.0b3] — 2026-10-11

写出一侧补齐: 序列化报告、行尾风格, 以及按真实后果分级的方括号首词元告警. 相对
0.5.0b2 没有不兼容的接口改动; 默认输出不变.

### Added

- `dump_with_report(lyrics, *, options=None) -> (str, DumpReport)`: 写出那一侧的
  结构化报告, 与 `parse_with_report` 对称. 文本与 `dumps()` 一字不差; 报告列出无法
  无损写出或会改变结构的处理 (`DumpEvent`, 位置是 `line_index` / `reference_index`
  / `metadata_key`). 事件代码见 `report.py` 的 `DumpEventCode`:
  `bracket-first-tag-splits-line` / `bracket-first-tag-adds-token` /
  `byword-out-of-range-omitted` / `textless-reference-skipped` /
  `metadata-key-unparsable` / `metadata-value-unbalanced` / `metadata-value-newline`.
  `DumpReport.lossy` 取 `LOSSY_DUMP_CODES` 里的那些, 即除
  `bracket-first-tag-adds-token` 外的全部. 每个事件同时照旧打日志, 所以把库的日志
  静音的消费方也能拿到同样的信息.

- **行尾风格** (WRITE-1 的一部分): `SerializationOptions(line_ending="lf" | "crlf")`,
  默认 `"lf"`, 默认输出不变. 写出的行尾只由它决定, 与平台无关. 另有
  `detect_line_ending(text)` 与 `ParseReport.line_ending`, 取值 `"lf"` / `"crlf"` /
  `"mixed"` / `None` (没有换行). 解析只探测、不沿用, 要保留源文件的行尾得显式传回
  `line_ending`. 两点注意 (README「行尾」一节有完整示例):
  - 用默认文本模式读文件时 `\r\n` 已经被 Python 转成 `\n`, 探测只会得到 `"lf"`;
    读的时候传 `newline=""`.
  - `"crlf"` 配默认文本模式写文件, 在 Windows 上会写成 `\r\r\n`; 写的时候也传
    `newline=""`.

  不提供"跟随操作系统": 文本模式写文件本来就在做这件事, 库再做一遍就是上面的
  `\r\r\n`. 依据: 本地曲库 6633 份 `.lrc` 全部是 CRLF, 此前写回一律变成 LF.

- **CLI**: `offset` 新增 `--line-ending {keep,lf,crlf}`, 默认 `keep` 沿用输入文件的
  行尾 (混用或没有换行时用 LF). 为此 CLI 读写文件与 stdout 都不再做换行转换.
  在 Windows 上这改变了两处输出: `offset` 处理 LF 文件时此前会经文本模式写成
  CRLF, 现在保持 LF; `to-srt` / `to-webvtt` 此前写 CRLF, 现在写 LF.

### Fixed

- **落在行时间范围之外的逐字标记在写出时被静默省略**. 省略本身是对的 (解析端按 SPL
  会忽略它, 写出来也读不回来), 但此前没有任何日志, 只有事先跑过 `validate()` 的人
  才知道 (`token-before-line-start` / `token-after-line-end`). 现在每行记一条
  warning, 并进序列化报告 (`byword-out-of-range-omitted`).

### Changed

- **`use_bracket_for_byword_tag=True` 的首词元告警按真实后果分级**. 首词元晚于行首时
  写出的 `[行首][首字]正文` 与重复行简写同形, 但解析端只在"后面没有别的时间标签,
  或整行出现递减"时才真的拆成两行. 此前两种情形都发同一条 warning, 说"会拆成两
  行"; 而行尾显式的逐字行 (最常见的产物形态) 读回来仍是一行, 只是行首多一个零文本
  词元. 现在:
  - 真会拆行: warning, 措辞改为"会被读成第二个行标签, 正文重复";
  - 不会拆行: debug, 说明"读回一行, 行首多一个空词元, 正文与时间不丢".

  判据与解析器 2b 分支相同 (`serializer._bracket_first_tag_splits`), 并由
  `tests/test_properties.py` 用真实的重新解析结果核对. 参考行同样适用. 依据: 下游
  消费方一首歌 55 行的产物刷出 35 条这条 warning, 全部属于不会拆行的那一种.

### Docs

- README「往返保真度」表把这条写法拆成两行, 分别给出读回结果.
- README「解析报告」一节新增"从看日志改成读报告"的前后对照. 示例由
  `tests/test_readme_examples.py` 执行并核对输出, 中英两份都查.
- 0.4.1 段补一条升级提示: 空正文行改读作结束标记会让按行遍历的消费方看到行下标前移,
  影响面远大于标题里的 420 处.

## [0.5.0b2] — 2026-10-10

正式版之前把 0.5.0 新加的公开接口定型. 下面三处相对 0.5.0b1 不兼容, 从 0.4.x
直接升级不受影响 (0.4.x 里没有这些接口, 或者这里恢复的正是 0.4.x 的行为).

### Changed

- **相对 b1 不兼容**: `Metadata.items()` 改回 `Mapping` 协议的 dict 视角,
  每个 key 一条, 取最后一次出现的值. b1 里它返回全部条目, 于是把 `Metadata` 当
  普通 `Mapping` 消费的代码 (`for k, v in meta.items()`) 会拿到同一个 key 两次.
  无损读取只走 `to_pairs()` / `getlist()`. 与 0.4.x 的 `dict.items()` 一致.
- **相对 b1 不兼容**: `parse_line(on_event=...)` 的回调改为收一个 `ParseEvent`
  (`line_no` / `raw_line` 为 `None`), 不再收 `(code, message)` 两个参数. 以后给
  事件加字段不会再破坏回调签名.
- **CLI**: `validate` 现在先输出解析报告里的事件 (孤儿行、被忽略的逐字标记等,
  位置是源文件行号 `line N`), 再输出校验问题 (位置是解析后的行下标
  `lyrics[N]`, 之前同样写成 `line N`, 容易与源文件行号混淆). 严格模式会拒绝的
  解析事件算 error. 同一批 warning 不再经 Python 的 last-resort handler 重复打印.
- **CLI**: `validate --strict` 改名 `--fail-on-error`. 它只决定退出码, 与 API 的
  `ParseOptions(strict=True)` (解析时当场抛异常) 同名不同义. `--strict` 在 0.5.x
  里仍可用并提示改名, 0.6.0 移除.
- `str in <模型>` 的 `DeprecationWarning` 写明 0.6.0 起抛 `TypeError`.
- `LyricToken` / `BasicLyricLine` / `LyricLine` / `Lyrics` 的 `from_dict()` 参数
  类型放宽为 `Mapping` / `Sequence`, 于是 `Lyrics.from_dict(lyrics.to_dict())`
  能通过类型检查 (此前 `TypedDict` 不能赋给 `dict[str, Any]`).

### Fixed

- 超过 `[9999:59.999]` 的时间戳在 `dumps()` 时抛新的 `TimestampOverflowError`
  (`LyricsParserError` 子类). 此前会写出 5 位分钟的标签, 解析器读不回来, 那一行
  下次解析时被当成孤儿行丢掉.

### Docs

- `docs/research/timetags.md` 更正: `[hh:mm:ss.fff]` 不被支持, `[01:02:03]` 读作
  1 分 2.03 秒. 支持带小时的标签记为 roadmap PARSE-4.

### Tooling

- 新增 hypothesis 性质测试 `tests/test_properties.py`: 时间标签往返、结构化歌词的
  `dumps` / `loads` 往返与不动点、`to_dict` 往返、任意拼接输入下的校验与收敛、
  `apply_delta` 可加性、`combine` 不改输入且不丢主行、`Metadata` 两种视角的一致性.
  上面的时间戳上溢就是它找到的. hypothesis 只进 dev 依赖 (3.9 上解析到 6.141.1,
  3.10+ 用最新版).

## [0.5.0b1] — 2026-10-09

0.5.0 的第一个预发布. 有三处破坏性改动, 升级前请看下面的「从 0.4.x 迁移」.

### 从 0.4.x 迁移

- `lyrics.metadata` 不再是 `dict`: `isinstance(meta, dict)` 为 `False`,
  `json.dumps(lyrics.metadata)` 会抛 `TypeError`, 改用
  `json.dumps(lyrics.metadata.to_dict())` 或 `json.dumps(lyrics.to_dict())`.
  `meta["ti"]` / `.get()` / `dict(meta)` / `== dict` / 赋值 `dict` 照旧可用.
- `Lyrics == Lyrics` 现在也比较 metadata, 只有 metadata 不同的两份歌词不再相等.
- `lemonyrics` 命令没有了, 改用 `python -m lemony_lrc_parser`.

### Added

- `parse_with_report(lrc, *, options=None) -> (Lyrics, ParseReport)`: 在
  `parse_lrc` 的结果之外给出结构化解析报告 (`report.py` 的 `ParseReport` /
  `ParseEvent`), 把"哪些行被丢弃 / 哪些逐字标记被忽略 / 哪条行尾推断被丢弃"从日志
  变成可编程检查的数据. 与 `validate()` 互补: 报告审计解析过程, 校验检查结果数据.

  报告只收值得调用方知道的事件, 正常操作 (挂参考行、结束标记正常收尾) 只进
  `reference_lines_attached` / `end_markers_applied` 两个计数, 因此干净文件的报告
  是空的 (`bool(report)` 为 `False`). 事件代码 (`orphaned-line` / `line-filtered` /
  `byword-before-line-start` / `byword-after-line-end` / `byword-unordered` /
  `end-marker-ignored` / `inferred-end-discarded`) 与 `ValidationIssue` 同属一套
  kebab-case 命名, 后续 strict 模式直接复用.

- `parse_line(..., on_event=...)`: 新增关键字参数, 让调用方拿到发生在 `parse_line`
  内部的"逐字标记被忽略"事件 (回调收 `(code, message)`, 行号由调用方自己补).
  不传时行为与之前完全一致 (仍然只打日志), 因此这是纯增量.

- `ParseOptions(strict=True)`: 严格模式. 解析器不再"丢掉 / 忽略掉"文件里
  的任何声明, 而是当场抛 `InvalidLyricsError` (带 `line_no` / `raw_line`), 便于
  "宁可失败也不要悄悄改数据"的场景. 触发集合是 `report.py` 的
  `STRICT_ERROR_CODES`, 即 `orphaned-line` / `byword-before-line-start` /
  `byword-after-line-end` / `byword-unordered` / `end-marker-ignored` /
  `inferred-end-discarded`; 事件先入报告再抛, 所以接住异常后仍能从
  `LrcParser.report` 读到"到这里为止发生了什么".

  两类刻意不触发: `line-filtered` (那是调用方自己要求丢的), 以及 metadata key 与
  `offset` 的问题 (它们不影响解析结果, 归 `validate()` 报告). 默认 `False` ——
  真实世界的 LRC 很野, 默认宽松才兼容.

- `LyricLine.duration` 属性: 行时长, `None if end is None else
  end - start`. LRC 的行尾时间本来就可选, 所以 `None` 是常态而非异常; 需要
  "持续到下一行开始"的语义请用 `ParseOptions(fill_implicit_line_end=True)` 或
  字幕导出.

- 紧凑调试 repr: `LyricToken` / `LyricLine` / `Lyrics` 的 repr 收成一行,
  不再铺开逐字词元、参考行与整份行列表 —— 逐字行与带翻译的行此前一条 repr 就能刷满
  终端.

  ```text
  LyricToken('hello', start=1000, end=1500)
  LyricLine(start=1000, end=3000, text='hello', refs=1)     # refs 只在有参考行时出现
  Lyrics(lines=42, metadata=Metadata({'ti': 'A'}))          # 重复项不被折叠
  ```

  与 "`str()` 等价于 `dumps()`" 的分工不变: repr 只服务调试, 不追求可 `eval()`.

- 安全变更方法: `Lyrics.add_line(line, *, sort=True)` 追加并保持按
  `start` 有序, `sort_inplace()` 原地**稳定**排序 (同一时间戳的多行保持相对顺序),
  `sorted()` 返回排好序的副本. 填的是这个空: `Lyrics` 是 `UserList`, 直接 `append`
  不排序; 而 `lyrics.sort()` 因为 `LyricLine` 不可比较而抛 `TypeError`.
  `add_line` 与 `append` 一样存引用, 并顺手校验类型.

- 逐行正则搜索: `Lyrics.find_regex(pattern, *,
  include_reference_lines=True)` 与 `contains_regex(...)`, `str` 会被 `re.compile`
  (与 `ParseOptions.line_filter` 同一取向), 默认也搜参考行. 忽略大小写交给
  `re.compile(..., re.IGNORECASE)`.

  Note: 没有再加 `search(text, *, case_sensitive=...)` —— `find_text()` 已经覆盖
  子串查找, 再包一层只是近乎重复的入口. 匹配是**逐行**的, `pattern` 里的 `\n`
  永远匹配不到 (跨行搜索与结果定位见 `docs/roadmap.md` 的 QUERY-2 / QUERY-3).

### Changed

- **破坏性**: `Lyrics.metadata` 由 `dict[str, str]` 换成新的 `Metadata`
  (有序、同名可重复的映射), 于是 `[ti: A]` 与 `[ti: B]` 这类重复 tag 不再被静默
  丢掉 —— 改前只有最后一个能活下来, 而 LRC 里同名 key 重复出现是合法的 (真实
  文件里少见但存在, 例如同一份文件既写 `[ti: 标题]` 又写 `[ti: 标题 (Live)]`).
  容器形态取自 werkzeug `Headers` / `httpx.Headers` 那类"同名可重复"容器的
  第三条路 (有序 + dict 式读取 + 全量枚举), 调研见 `docs/research/metadata.md`.

  三套读法各有明确口径, 不靠参数开关切换:

  - **有损的 dict 视角**: `meta["ti"]` / `meta.get()` / `dict(meta)` /
    `to_dict()` / `keys()` / `len()` —— 同名 key 取**最后**一次出现的值, 与
    0.4.x 的裸 `dict` 一致, 所以既有代码读到的值不变.
  - **无损视角**: `items()` / `to_pairs()` / `getlist()` —— 按出现顺序给出全部
    条目, 含重复. `dumps()` 走的就是这条, 于是重复 tag 也能往返.
  - **写入**: `add()` 追加 (保真), `set()` / `meta[k] = v` 替换 (去重, 位置取
    首次出现处).

  兼容性: `== dict`、`dict(meta)`、`meta["ti"]`、`meta.get()`、`.update()`、
  `meta["ti"] = v` 以及 `lyrics.metadata = {...}` 都继续可用 (赋 `dict` 会被
  自动转成 `Metadata`, 类型不对则当场 `ProgrammingError`, 而不是等到 `dumps()`
  才炸). 两处需要留意: `len(meta)` 与 `keys()` 按 `Mapping` 协议只算**不同**
  key, 要数全部条目用 `len(meta.to_pairs())`; `items()` 有意覆盖成"全部条目"
  语义 (先例同上), 需要 dict 语义时用 `dict(meta)`.

  破坏性的一面: `Metadata` **不是** `dict` 子类, 因此 `isinstance(meta, dict)`
  变成 `False`, `json.dumps(lyrics.metadata)` 会抛 `TypeError` —— 两者都是当场
  报错而不是静默出错, 但确实要改: 用 `json.dumps(lyrics.metadata.to_dict())`,
  或者直接 `json.dumps(lyrics.to_dict())` (后者本来就更完整).

- `Metadata` / `MetadataKey` / `MetadataDict` / `COMMON_METADATA_KEYS` 迁到新的
  `metadata.py`; 顶层 `lemony_lrc_parser` 与 `lemony_lrc_parser.models` 都照旧
  导出, 既有 import 路径不受影响. 无损导出用 `lyrics.metadata.to_pairs()`
  (`Lyrics.to_dict()` 保持"有损但方便"的定位不变).

- **破坏性**: `Lyrics` 的相等性改为比较**行序列 + metadata**. 改前继承
  `UserList` 的语义只比行, 于是"仅 metadata 不同"的两份歌词被判为相等 ——
  `Lyrics.loads(lyrics.dumps()) == lyrics` 在 metadata 丢掉的情况下照样为真,
  拿 `==` 检查往返是假阳性 (roundtrip 测试此前只能把 metadata 单独断言一遍).
  与普通列表 / 其它 `UserList` 比较时仍只比行 (它们没有 metadata 可比);
  metadata 沿用 `Metadata` 的口径比全部条目, 所以同名 key 的重复项与标签顺序
  都算数 (`[ti: A]` + `[ar: B]` 不等于 `[ar: B]` + `[ti: A]`).

- 内部重构: `parse_lrc` 的解析状态收进新的 `LrcParser` 实例 —— metadata /
  行池 / 参考行锚点 / 结束标记的收尾目标不再摊在局部变量里, 三个会改行池的 helper
  (注册行、写显式行尾、结束标记收尾) 变成方法, 不再靠参数传递. `parse_lrc` 退化成
  薄包装, 对外行为不变 (把新旧逐行处理体去掉 `self.` / 参数前缀 / 折行后逐字符比对,
  两者完全相同). `LrcParser` 是内部对象, 不在顶层导出; `parse_raw_line` 支持逐步
  喂行, 后续的解析报告 / source map 有了挂载点.

### Removed

- **破坏性**: 移除 `lemonyrics` console script, CLI 改为只用
  `python -m lemony_lrc_parser` 调用 (与 `python -m json.tool` 同样的形态).
  `pyproject.toml` 的 `[project.scripts]` 整块删掉; argparse 的 `prog` 随之显式
  写成 `python -m lemony_lrc_parser`, 否则走 `-m` 时 usage 里会出现
  `__main__.py`. 已经装过旧版本的环境升级后 `lemonyrics` 会 command not found,
  脚本 / 文档里引用它的地方需要改写成 `python -m lemony_lrc_parser`.

### Docs

- **README 拆成中英双份**: `README.md` 为简体中文, 新增 `README.en.md` 为英文, 两份
  顶部互链; 示例歌词按语种各自取材 (中文版用中文 / 日文曲目, 英文版用英文曲目),
  其余结构与结论一一对应. `pyproject.toml` 的 sdist `include` 与
  `tools/check_sdist.py` 的必检项同步补上 `README.en.md`.
- README 的 SPL 小节改名「关于 SPL」, `CHANGELOG` / `docs/roadmap.md` /
  `docs/risks.md` 里对它的引用一并更新 (原来的 `README.md#与-spl-的一致性` 锚点
  在改名后已失效).
- 修正 README 里两处与实现不符的表述: `[行标签][首字标签]文本` 只在"整行标签
  非递减且正文里还有其它时间标签"时才按"首字延迟"读成一行, 否则仍是重复行简写;
  往返保真度的有损写法有两类 (选项自身的代价照常写出 + warning, 无法用 LRC 表达的
  跳过 + debug 日志), 而不是"唯一的一类".
- 新增 `.markdownlint-cli2.jsonc`, 把仓库内 Markdown 纳入 markdownlint 检查
  (`MD013` 只约束正文段落, `MD024` 只查同级重名, 以适应中文排版与 Keep a
  Changelog 的重复小节标题); 顺带修掉它报出的排版问题 (标题 / 列表前后空行、
  代码块语言、过长的正文行).

- **开发文档重组**: `docs/` 改成按问题分层的结构 —— `docs/README.md` 是索引,
  `roadmap.md` 只列未完成条目, `design/` 放架构 / 语义取舍 / 不计划项,
  `research/` 按主题拆开调研与语料数据. 原来的 `design.md` / `risks.md` /
  `research.md` / `feature-ideas.md` 删除, 内容并入新结构. 条目代号统一改成
  `主题-序号` (如 `WRITE-1`), 只给未完成项编号; 已落地功能在代码与测试里的
  旧代号引用改成描述性文字.

### Tooling

- **dev 依赖瘦身: 去掉 mypy 与 ipykernel**. 类型检查统一交给 ty (它已经能覆盖本库
  需要的检查), 而 ipykernel 只服务于"开发时开个 notebook 玩一玩", 仓库里既没有
  `.ipynb` 也没有任何文档引用它.
  - mypy 侧: 删掉 `[tool.mypy]` 与 dev 依赖里的 `mypy`. 两套检查器并存只会带来
    两套忽略注释 (`# type: ignore[...]` 与 `# ty: ignore[...]`) 与两份配置;
    实测 ty 不认带错误码的 `# type: ignore`, 所以那些"双写"注释里的 mypy 部分
    已经成了纯噪音.
  - CI 的 lint 作业改为 `ruff check` / `ruff format --check` / `ty check`.
  - 代码里删掉只为 mypy 存在的忽略注释 (`__add__` / `__iadd__` 的
    `# type: ignore[override]` 由 `[tool.ty.rules] invalid-method-override`
    统一忽略; 两处 `comparison-overlap` 误报 ty 不报).
  - `.gitignore` 与 `tools/check_sdist.py` 里的 `.mypy_cache/` 保留: 前者是上游
    Python 模板, 后者是"任何缓存目录都不该进 sdist"的通用防护.
  - 去掉 ipykernel 后 `uv.lock` 少掉 20 余个包 (ipython / jupyter-client /
    pyzmq / tornado 等).
- **发布流程加闸门**: 版本号滚动了却在 CHANGELOG 里找不到对应段落 (或段落为空)
  时, 提取正文那一步直接失败, 而不是发出一个正文空白的 Release.
- CI 里 `lowest` 作业的注释补上实测数据: tox 4.30.3 在 py<3.11 上要求
  `typing-extensions>=4.14.1`, 所以 3.9 那一档的"最低依赖"解析到的是 4.14.1 而不是
  本库声明的 4.4.0 —— 精确下限由 `lowest-typing-extensions` 作业钉版本验证.
- **CI 加入 Python 3.15** (目前是 rc 版), 包括 `typing-extensions==4.14.0`
  下限那一档.
- **发布流程接上 PyPI**: 版本号滚动时, Release 作业在打 tag 之后用 Trusted
  Publishing (OIDC) 上传 sdist / wheel, 仓库里不存 token.

## [0.4.1] — 2026-09-23

按 [SPL 标准](https://moriafly.com/standards/spl.html)（Salt Player Lyrics，
最近修订 2026-09-19）逐条对照之后的一轮语义修正。SPL 是目前唯一把 LRC 家族多年
踩到的兼容性问题写成条文的文档；对照结果与 6 处有意偏离见
[解析页的「关于 SPL」](docs/guide/parsing.md#关于-spl) 与
[`docs/research/spl.md`](docs/research/spl.md)，逐条用例在
`tests/test_spl_conformance.py`。

> 语料回归：**全量 6622 份 .lrc**（58.6 万非空行）。空正文行 28836 条，其中 420 处
> （138 个文件）会把紧随其后、时间戳相同的真实歌词挤成"翻译" —— 本轮全部修掉，
> 28436 行拿到真实 `end`；改后解析异常 0、`validate()` 问题 0、`dumps` 不收敛 0。
> 另有 2 万份随机语料：三条往返不变量全过，且 `dumps` 首轮即为不动点
> （改前有 135/20000 需要第二轮）。

**升级提示（按行遍历的消费方）**：下面"空正文行读作结束标记"这一条会改变大量真实
文件的解析结构，不只是那 420 处。只有时间戳、没有正文的行不再产生一条空歌词行，
而是给上一行补 `end`，于是行数减少、该行之后的所有行下标整体前移、上一行的
`end` 从 `None` 变成具体时间。一个下游消费方在 6639 份真实文件上实测，0.4.0b3 到
0.4.1 有 3549 份（53.5%）解析结构变化，其中 3512 份是这一条造成的；0.4.1 到
0.5.0b2 是 0 份。依赖行下标或"空行即清屏"的代码升级前请对照检查。

### Fixed

- **空正文行按 SPL 读作"纯结束标记", 不再产生空歌词行** (真 bug, 语料里 420 处).
  SPL 明文规定"时间戳后不接任何文本内容的行是纯粹的结束标记: 它不会产生一句新
  歌词, 也不参与翻译识别", 而且这种标记**常与下一句歌词使用相同的时间戳**.
  0.4.0 为它造了一条空正文行, 于是:

  ```text
  [00:20.82]
  [00:20.82]フィクション
  [00:20.82]
  [00:20.82]喜欢虚构的
  ```

  第二行被挂成空行的 `reference_lines`(翻译), `line.text` 是空串 ——
  按行遍历的消费者整行丢失. 现在空标记只给"最近一行有正文的歌词"补 `end`
  (已有显式行尾则忽略), 找不到收尾目标 (文件首行、目标行开始时间不晚于标记)
  就丢弃; 解析器不再产出空正文行.

- **越界逐字标记按 SPL 忽略, 行标签/行尾标签为准** (取代 0.4.0 的"按首个词元
  归位"). SPL 规定逐字标记必须递增且落在行开始与结束时间之间, 否则该标记被忽略.
  于是:
  - `[00:30.000]<00:10.000>hi` 现在落在 `30000ms` (文件声明的时间), 标记被丢弃;
  - `[00:20.000]a<00:23.000>b<00:25.000>c[00:24.000]` 保住行尾 `24000ms`,
    不再反过来把行尾标签当成乱序丢掉;
  - 丢弃标记时两侧文本合并, 不丢字, 并记 warning.
  真实语料里越界 0 例, 但这让解析器不再产出自相矛盾的词元时间
  (`validate()` 的 `token-before-line-start` / `token-after-line-end` 不再由解析器
  自己触发).

- **同行内的行尾标签不再被"重复标签合并"吃掉**. 当行尾时间与末词元时间相同
  (`[00:02.000]<00:10.000>hello[00:10.000]`) 时, 它此前会被当成重复标签合并,
  整行的结束时间丢失; 现在由 `parser._apply_explicit_line_end()` 按已知的行尾
  时间补上.

- **没有正文的参考行不再写出** (0.4.0 只跳过了"完全为空"的参考行). 只有逐字标签、
  没有正文的参考行写成孤立行后, 解析端按 SPL 会把它读成上一行的结束标记 ——
  既丢参考行又改上一行的时间范围, 因此改为跳过并记 `debug`.

### Changed

- **"多个行首标签 + 正文还有标签"的歧义改用 SPL 的递增规则判定**.
  SPL 要求逐字标记递增, 于是:
  - 整行标签**非递减** → 按"行标签 + 首字标签"的逐字行读成一行 (首字延迟);
  - 出现**递减** → 按重复行简写展开, 第二行里越界的逐字标记按 SPL 忽略.
  依据: 真实语料里 199 行这种写法有 197 行是非递减的 (两个标签相差 0.1-1.3 秒),
  按重复行读会得到两条几乎相同的行. 0.4.0 一律按单行读, 会丢掉真实重复行的第二次
  出现 (SPL"局限性"一节的例子), 现在两种都能正确处理.
  写出时这种写法会被规范化成 SPL 的规范形式 (中间标记 `<...>`、行尾 `[...]`).

- **空正文行改用尖括号写出**. `dumps()` 遇到没有正文的行时写
  `<00:01.000>` / `<00:01.000><00:02.000>`, 而不是 `[00:01.000][00:02.000]` ——
  后者在 SPL 下是"上一行的结束标记", 重新解析会静默改掉上一行的时间范围.
  尖括号写法是 Enhanced LRC 的扩展, 也是空 SRT cue 的形状, `dumps` → `loads`
  因此成为严格不动点.

- **序列化器不再写出解析端必然会忽略的越界逐字标记** (标记落在
  `[line_start, line_end]` 之外), 这样自己写出的文件重新解析时不会再触发
  "越界标记被忽略"的 warning.

### Added

- **SPL 一致性测试** `tests/test_spl_conformance.py`: 把
  [SPL 标准](https://moriafly.com/standards/spl.html) 的每条可判定规则钉成用例
  (时间戳数字规范、显式/隐式行尾、空正文结束标记、重复行简写、翻译的三种识别、
  两种逐字括号写法、延迟首字、越界标记忽略), 外加"有意偏离"的显式规格.

### Docs

- `README.md` 新增"与 SPL 的一致性" (完全一致的部分 / 6 处有意偏离), 并更新
  "往返保真度"表 (空正文行不再是有损场景).
- `docs/research.md` 新增"SPL 对照 (2026-09-19 修订版)": 修订内容、空正文行的语料
  统计、逐条差异对照表, 以及"毫秒 4-6 位"这条标准自身歧义的两种读法.
- `docs/design.md` 的"待决策"第 1、2 条 (空正文行语义、没有正文的参考行) 按 SPL
  收敛; `docs/risks.md` 第 4 条更新为现有的递增判据, 新增第 11 条 (与 SPL 的差异
  可能被当成 bug 报告).

## [0.4.0] — 2026-09-21

`0.4.0b0` / `0.4.0b2` / `0.4.0b3` 是这一轮开发中的预发布快照, 下面是它们之后的
两轮代码审查修复. `0.4.0` 本身按**正式版**发布: 项目还在 `0.x`, 语义化版本里
`0.x` 已经自带"接口可能变"的含义, 再叠一层 beta 只会让版本号失去信息量.

> 本轮的改动在一份真实语料上做过只读回归: **6536 份**与音频同名的 `.lrc`
> (33 万行, 全部 UTF-8, 其中 410 份带 metadata、1666 行逐字、27023 行空占位),
> 解析异常 **0**、`validate()` 问题 **0**、往返不变量违例 **0**;
> 相邻时间标签"相等" 1917 次 (改为 `debug`, 不再刷 warning)、"递减" 0 次、
> 行首重复标签 0 次. 另外, 因行首标签与词元矛盾需要归位的行 **0** 行、
> 完全为空的参考行 **0** 条、value 含方括号的 metadata **0** 条 ——
> 这三处修复对这份语料是纯防御性/纯新增能力, 不改变任何真实文件的解析结果.
> 明细见 [`docs/research/corpus.md`](docs/research/corpus.md).

### Fixed

- **行首标签与首个词元矛盾时按首个词元归位, 不再丢弃整行**.
  `[00:30.000]<00:10.000>hi` 这样的行此前整行被丢弃, 紧随其后的翻译/音译行也
  因失去锚点一起消失; 现在行落在 `10000ms` (首个词元时间), 只丢标签本身.
  多个标签归位到同一时间点时只注册一次, 不会自我复制成参考行.
  (0.4.1 起改为按 SPL 忽略越界标记, 见上.)

- **解析器不再产出 `end <= start` 的行**.
  行尾时间由最后一个词元"推断"而来; 若推断结果不晚于行首 (行尾标签与行首标签
  相同, 如 `[00:01.000]text[00:01.000]`), 现在丢弃该推断 (置回 `None`) 并记
  warning. 此前这类行会被 `validate()` 判为 error, 于是
  `lemonyrics validate --strict` 会拒绝解析器自己写出的文件.
  词元自身的 `start` / `end` 原样保留, 不丢数据.

- **metadata 的整行判定不再被正则回溯绕过**.
  `[ti: song]extra[ar: x]` 曾被整体当成 metadata (守卫里的 `.*?` 把 `extra` 吸进
  value), 而提取阶段 (`finditer`) 又给出另一组结果, 于是中间的正文被静默吞掉.
  判定与提取现在共用同一个扫描器, 不可能再给出不同答案.

- **`combine()` 对"可迭代但没有一条 `LyricLine`"的入参报错** (此前静默 no-op):
  `dict` / `bytes` / 生成器都会抛 `TypeError`, 真正的空容器仍是合法 no-op;
  校验移到改动 `self` 之前, 避免"改了一半再报错".

- **`ParseOptions.line_filter` 在构造之后再被赋字符串也能工作**
  (此前会在解析时炸 `AttributeError: 'str' object has no attribute 'search'`).

- **CLI 退出码统一由 `main()` 决定**: `_read_lrc()` 改为返回 `Lyrics | None`,
  不再混用"返回码"与 `SystemExit` 两套控制流.

- **序列化器不再为"完全空的参考行"写出孤立行标签** (解析端会把它当成已存在的
  时间点而忽略, 只会让 `dumps` 的输出不稳定); 只有逐字标签、没有正文的参考行
  照常写出.

### Changed

- **metadata value 支持配对平衡的方括号** (还原原始意图).
  `[al: Album [Deluxe]]` 现在解析为 `value = "Album [Deluxe]"`, 而不是截断成
  `Album [Deluxe` (社区真实写法, 参见 rmpc#519). value 边界由"配对方括号"确定:
  遇到 `[` 深度 +1、`]` 深度 -1, 深度回到 0 的那个 `]` 才收尾.
  - 方括号**不平衡**时 (如 `[ti: 50% ]off]`、`[ti: a [b]`) 整行不算 metadata,
    按普通正文处理 —— 边界无法确定, 与其猜不如不猜.
  - 由此 `METATAG_REGEX` 常量被移除: Python `re` 无法表达"配对", 保留一个
    名不副实的模式只会制造第二套规则. 整行判定改由
    `parser._parse_metatag_line()` 扫描完成; key 规则仍统一来自
    `regex.METATAG_KEY_REGEX`.
  - 往返告警同步改为"方括号不配对"判据 (`_utils.is_bracket_balanced`).

- **`str in <模型>` 的歧义用法改为发 `DeprecationWarning`** (行为不变).
  同一个 `in` 在不同模型上历史语义各不相同 (子串 / 词元相等 / 行相等), 极易误读,
  现在引导到显式的文本查找 API:
  - 新增 `LyricToken.contains_text()` / `BasicLyricLine.contains_text()` /
    `LyricLine.contains_text(include_reference_lines=False)` /
    `Lyrics.contains_text()` / `Lyrics.find_text()`.
  - `in` 的行为保持原样: `BasicLyricLine` 仍是子串, `LyricLine` 仍是词元相等
    (对 `str` 恒为 `False`), `Lyrics` 仍是行相等 (对 `str` 恒为 `False`).

- **相邻时间标签"相等"不再按 warning 打扰用户**: 相等 (逐字行里空格词元与下一个
  词共享时间戳) 视为正常写法, 合并后只记 `debug`; 只有真正递减的乱序标签才
  warning. 依据: 6536 份真实 .lrc 语料里"相邻相等"出现 1917 次, "递减" 0 次.

- **`Lyrics.load()` 去掉多余临时变量**; `Lyrics` / `BasicLyricLine` docstring
  写明拷贝语义 (构造与切片深拷贝, `append` / `extend` 存引用).

### Added

- **常见 metadata key 的类型提示** (不强制): `MetadataKey` (`Literal`)、
  `MetadataDict` (`TypedDict`, `total=False`)、`COMMON_METADATA_KEYS`.
  `Lyrics.metadata` 运行时仍是普通 `dict[str, str]`, 非标准 key (真实语料里的
  `ly` / `mu` / `total` / `tool` 等) 照常可用.
- **往返保真度测试矩阵** `tests/test_roundtrip_matrix.py`: 三条不变量 ——
  解析器输出必须通过自己的 `validate()`、`dumps` 最多一轮收敛、格式良好语料的
  dump→load 行结构稳定; 语料 = 手写用例 + 固定种子随机语料.
- **CI**: `.github/workflows/ci.yml`, Python 3.9–3.14 矩阵跑 pytest, 另跑
  `ruff check` / `ruff format --check` / `mypy` / `ty check`, 校验 sdist 内容,
  并新增"最低依赖"两个作业 (`--resolution lowest-direct` + 把
  `typing-extensions` 钉到声明下限重跑测试).
- **发布流程**: `.github/workflows/release.yml` —— 版本号一旦滚动, 就在该 commit
  上打 `v<version>` tag 并发 GitHub Release, Release 正文自动取自本文件对应段落,
  sdist/wheel 作为附件; `-aN` / `-bN` / `-rcN` 自动标记 prerelease, 同日重复推送
  不会重复发布.
- **sdist 内容守卫** `tools/check_sdist.py`.

### Docs

- `README.md`: 修正逐字示例里错误的 `[3000 -> None] 'up'` (实为 `3500`)、补齐
  示例缺少的 import、校验项清单补上 `token-end-not-after-start`; 新增"往返保真度"
  与"与 LRC `[offset:...]` 的符号差异"两节 (后者说明 `apply_delta(-offset)` 的
  原因, 并指向调研).
- 文档按"问题类型"重组: `docs/feature-ideas.md` 变成索引,
  正文拆成 `roadmap.md` / `design.md` / `risks.md` / `research.md`;
  历史版本迁到本文件; 去掉手写目录 (交给编辑器导航).
- 新增调研: metadata 的 `]` 处理与转义可行性、同名 key 与 HTTP 头容器设计的对照、
  `offset` 正负语义 (含一次真实实现的符号修正案)、时间标签的宽松形式.
- `docs/design.md` 的"待决策 / 已知取舍"改成"现象 → 为什么绕 → 当前选择 →
  若要改需要动什么"四段式, 便于下次决策时不用重新推一遍.

### Tooling

- `pyproject.toml` 补齐 `[tool.ruff]` (`target-version = "py39"`, 规则集
  `E/F/W/I/UP/B/SIM/C4/RET/PIE`)、`[tool.pytest.ini_options]`、
  `[tool.mypy]` (`strict = true`, 覆盖 `src` / `tests` / `tools`)、
  `[tool.coverage.*]` (branch 覆盖), 并显式声明
  `[tool.hatch.build.targets.sdist] include`.
- **`typing-extensions` 依赖按 Python 版本分档**: `<3.15` 上的下限从 4.14.0 降到
  本库真正用到的版本 (实测各版本的下限见下), 3.15 起仍需 `>=4.14.0`.
- 显式声明 sdist 内容的原因: hatchling 默认会收录工作区里"未被 VCS 忽略"的目录,
  曾把构建缓存 `.uv-cache/` (427 项, 含 `Scripts/python.exe`) 打进 sdist
  (本地 870 KB → 175 KB). `.gitignore` 补上 `.uv-cache/`.
- `parser.py` 两处"防御性但不可达"的分支加 `# pragma: no cover`; 补齐
  `ruff format` 漏网文件; 负例测试补上 `# type: ignore[...]` / `# ty: ignore[...]`.

## [0.4.0b3] — 2026-07-25

### Added

- 数据一致性验证子系统 `validation.py`: `ValidationIssue` / `ValidationOptions` /
  `ValidationSeverity` / `validate_lyrics()`, 以及 `Lyrics.validate()`
  (`strict=True` 时遇 error 抛 `InvalidLyricsError`). 检查排序、重复 `start`、
  `end <= start`、词元单调性与越界、metadata key 合法性、`offset` 可解析性.
- CLI 入口 `lemonyrics` / `python -m lemony_lrc_parser`: `validate [--strict]` /
  `offset --delta` / `to-srt` / `to-webvtt`.
- `InvalidLyricsError.line_no` / `.raw_line`: 解析错误与 warning 日志都带行号.

### Fixed

- 歧义行首标签 (`[00:05.000][00:30.000]<00:10.000>hi`) 不再把锚点指向未注册的
  时间点.

## [0.4.0b2] — 2026-07-21

### Added

- SRT / WebVTT 互转: `Lyrics.to_srt()` / `from_srt()` / `to_webvtt()` /
  `from_webvtt()`, 顶层 `dump_srt` / `parse_srt` / `dump_webvtt` / `parse_webvtt`,
  以及 `SubtitleOptions`.
- 字典序列化与深拷贝: `to_dict()` / `from_dict()` 覆盖 `Lyrics` / `LyricLine` /
  `BasicLyricLine` / `LyricToken`; `copy()` 系列方法.

### Changed

- **破坏性**: `Lyrics` 改为纯 `UserList[LyricLine]` 容器 (移除 `lyrics.lines`
  兼容层), 运算符语义随之调整.

## [0.4.0b0] — 2026-07-01

### Added

- `ParseOptions.line_filter`: 按正则丢弃匹配的行 (str 形式自动 `re.compile`).

### Changed

- **破坏性**: `LyricLine.start` 收敛为必需的 `int`, 无时间戳行不再进入正常行模型.
- **破坏性**: `Lyrics` / `LyricLine` / `BasicLyricLine` / `LyricToken` 的序列化
  与容器语义重设计 (基于 `UserList`).
- 支持只有逐字标签 (尖括号) 的行; 时间标签解析放宽 (允许省略尾数、秒数越界按字面
  折算并 warning).

### Fixed

- 序列化时保留词元结束时间戳, 不再写出重复的时间标签.
- `combine()` 对非法入参 (单个 `LyricLine` / `str`) 显式抛 `TypeError`.

## [0.3.1] — 2026-05-13

### Added

- `SerializationOptions.line_separator` / `line_tag_decimal_length` /
  `word_tag_decimal_length` / `use_bracket_for_byword_tag`.

### Fixed

- 序列化时不再产生重复时间标签; metadata 处理细化.

## [0.3.0] — 2026-05-09

### Changed

- **破坏性**: `LyricWord` 更名为 `LyricToken`; 时间偏移 API 重设计
  (`apply_delta()` / `<<` / `>>`).

## [0.3.0a1] — 2026-05-08

### Changed

- 公共 API 分层入口 (`Lyrics` 方法 + 顶层 `loads` / `dumps` / `load` / `dump`),
  新增时间标签工具 `parse_timetag` / `format_timetag`.

## [0.3.0a0] — 2026-05-08

### Added

- 首次发布到 PyPI 的预发布版本 (解析 / 序列化 / 参考行 / 逐字标签的基础实现).

## [0.2.1] — 2026-04-11

### Fixed

- 修正 `pyproject.toml` 元数据与类型标注.

## [0.2.0] — 2026-04-10

### Added

- 项目初始版本: LRC 解析与序列化, 时间标签工具, tox 配置.

[Unreleased]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.7.0...HEAD
[0.7.0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.6.1...v0.7.0
[0.7.0b2]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.7.0b1...v0.7.0b2
[0.7.0b1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.6.1...v0.7.0b1
[0.6.1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.4.1...v0.5.0
[0.5.0rc1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.5.0b3...v0.5.0rc1
[0.5.0b3]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.5.0b2...v0.5.0b3
[0.5.0b2]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.5.0b1...v0.5.0b2
[0.5.0b1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.4.1...v0.5.0b1
[0.4.1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/0.4.0b3...v0.4.0
[0.4.0b3]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/0.4.0b2...0.4.0b3
[0.4.0b2]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/0.4.0b0...0.4.0b2
[0.4.0b0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.3.1...0.4.0b0
[0.3.1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.3.0a1...v0.3.0
[0.3.0a1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.3.0a0...v0.3.0a1
[0.3.0a0]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.2.0...v0.3.0a0
[0.2.1]: https://github.com/NingmengLemon/lemony-lrc-parser/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/NingmengLemon/lemony-lrc-parser/releases/tag/v0.2.0
