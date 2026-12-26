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

`apply_delta()` 不修改原对象。如果偏移后任意时间戳变成负数，会抛
`TimestampUnderflowError`；若时间戳超过 `[9999:59.999]`，在 `dumps()` 时会抛
`TimestampOverflowError`。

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

因此从 metadata 读取 `offset` 并固化进时间戳时，需要取负号，写回前记得删掉或清零
`offset`，免得播放器再偏移一次：

```python
from lemony_lrc_parser import Lyrics

lyrics = Lyrics.loads("[offset: 500]\n[00:10.000]hello\n")
shifted = lyrics.apply_delta(-int(lyrics.metadata["offset"]))
del shifted.metadata["offset"]  # 或 shifted.metadata["offset"] = "0"
print(shifted[0].start)  # 9500, 提前了 500ms
```

解析器不会自动应用 `[offset:]`，需要由调用方显式处理。
