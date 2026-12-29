# 时间偏移

`lyrics.apply_delta(ms)` 把 `ms` 加到每个时间戳上并返回新对象：正数让歌词整体
延后，负数让歌词提前。`lyrics >> ms` 与 `lyrics << ms` 是对应的运算符写法
（分别等价于 `apply_delta(ms)` 和 `apply_delta(-ms)`）：

```python
from lemony_lrc_parser import Lyrics

lyrics = Lyrics.loads("[00:01.000]a\n")

shifted = lyrics.apply_delta(500)  # 延后 500ms
shifted = lyrics >> 500  # 同上
shifted = lyrics << 500  # 提前 500ms, 等于 apply_delta(-500)
```

`apply_delta()` 不修改原对象。如果偏移后任意时间戳变成负数，默认
（`on_underflow="raise"`）会抛 `TimestampUnderflowError`；若歌词开头在
`[00:00.000]` 放了作词/作曲等制作人员信息，可以传 `on_underflow="clamp"` 把
下溢时间戳夹到 `0`（原本 `end > start` 但因夹紧退化到 `end <= start` 的行或
词元，其 `end` 会清为 `None`，保持结果通过 `validate()`）。若时间戳超过
`[9999:59.999]`，在 `dumps()` 时会抛 `TimestampOverflowError`。

想提前确认边界时，可以用 `min_timestamp()` 和 `max_timestamp()` 查看时间范围：

```python
from lemony_lrc_parser import Lyrics
from lemony_lrc_parser.offset import max_timestamp, min_timestamp

lyrics = Lyrics.loads("[00:01.000]a\n")
print(min_timestamp(lyrics))  # 1000
print(max_timestamp(lyrics))  # 1000
```

## 与 LRC offset 元数据的符号差异

LRC 的 `[offset:]` 与 `apply_delta()` 的正负方向正好相反：

- 按社区文档与主流播放器实现，`[offset: +N]` 表示歌词整体**提前** N 毫秒，
  即时间戳减 N（详见 [调研](../research/offset.md)）。
- 本库的 `apply_delta(+ms)` 是把时间戳直接加 `ms`，表示歌词**延后**。

因此从 metadata 读取 `offset` 并固化进时间戳时，推荐直接用
`lyrics.apply_metadata_offset()`（顶层也导出了 `llp.apply_metadata_offset()`
和类型别名 `OffsetPositiveMeans`），显式传入 `positive_means` 声明正值方向
（默认会在返回的副本里删掉 `offset`，免得播放器再偏移一次）：

```python
from lemony_lrc_parser import Lyrics

lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")
shifted = lyrics.apply_metadata_offset(positive_means="earlier")
print(shifted[0].start)  # 9500, 提前了 500ms
print("offset" in shifted.metadata)  # False
```

如果源文件使用的是反向约定（正值延后），传入 `positive_means="later"`；
想保留原 `offset` 标签时传 `clear_metadata=False`；遇到 `[00:00.000]` 等开头
时间戳下溢时同样支持 `on_underflow="clamp"`（类型别名 `UnderflowPolicy`）。
如果歌词不含 `offset`，方法直接返回深拷贝；`offset` 不是合法整数时抛
`InvalidLyricsError`。

解析器不会自动应用 `[offset:]`，需要由调用方显式处理。
