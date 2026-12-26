# 搜索与合并

## 内容搜索（contains_text / find_text / find_regex）

按文本查找请使用 `contains_text()`、`find_text()` 或 `find_regex()`。
因为 `in` 在四个模型上容易被理解成不同含义，`"xxx" in <模型>` 会直接抛
`TypeError`。

```python
from lemony_lrc_parser import Lyrics

lrc_text = "[00:01.000]Hello World\n[00:02.000]积雨云\n[00:02.000]翻译雨\n"
lyrics = Lyrics.loads(lrc_text)

lyrics.contains_text("翻译雨")  # True, 参考行也算
matching = lyrics.find_text("翻译雨")  # 命中行对象列表
line = lyrics[1]
line.contains_text("雨")  # True, 只搜主行 (主行是 "积雨云")
line.contains_text("翻译雨")  # False, 默认不搜参考行
line.contains_text("翻译雨", include_reference_lines=True)  # True
```

子串查找区分大小写。需要正则或忽略大小写时，用 `find_regex()` /
`contains_regex()`（默认同样搜索参考行）：

```python
import re

from lemony_lrc_parser import Lyrics

lyrics = Lyrics.loads("[00:01.000]Hello Love\n[00:02.000]Another line\n")
lyrics.find_regex(re.compile("love", re.IGNORECASE))  # 命中 "Hello Love"
lyrics.find_regex(r"^Hello")  # 匹配正文开头; str 会被 re.compile
lyrics.contains_regex("Love")  # 布尔版
```

正则匹配按行执行，pattern 中的 `\n` 不会跨行匹配。返回值是命中的 `LyricLine`
对象列表；如果需要行号，配合 `enumerate(lyrics)` 即可。

## 按时间范围取行

`lines_in_range(start_ms, end_ms)` 返回与闭区间 `[start_ms, end_ms]` 有交集的
主行。`end` 未知的行按下一个更大的 `start` 推断；最后一行若没有 `end`，视为延伸到
区间终点。参考行随主行携带，不单独返回。

```python
from lemony_lrc_parser import Lyrics

lyrics = Lyrics.loads("[00:35.000]a\n[00:45.000]b\n")
for line in lyrics.lines_in_range(30_000, 60_000):
    print(line.start, line.text)
```

## 合并歌词

常见场景是把翻译版按时间标签合并到主歌词里：

```python
import lemony_lrc_parser as llp

main = llp.loads("[00:33.810]帰り道は夕日を背に\n[00:39.580]君の少し後ろを歩く\n")
translation = llp.loads(
    "[00:33.810]背着夕阳走在返家的路上\n[00:39.580]跟在你的后面一起走着\n"
)

# combine 方法: 翻译行挂到同时间点的 reference_lines 中
combined = main.combine(translation)

for line in combined:
    print(line.text)  # 主歌词
    for ref in line.reference_lines:
        ref_text = "".join(w.content for w in ref)
        print(f"  -> {ref_text}")  # 参考行

# other_as_refline_only=False 时, 翻译中找不到对应时间点的行会作为新行保留
combined = main.combine(translation, other_as_refline_only=False)

# 时间轴有几毫秒偏差时, 用 MergeOptions 开启容差
shifted = llp.loads(
    "[00:33.815]背着夕阳走在返家的路上\n[00:39.585]跟在你的后面一起走着\n"
)
merged, report = main.merge_with_report(
    shifted, options=llp.MergeOptions(tolerance_ms=10)
)
print(report.exact_matches, report.fuzzy_matches, report.unmatched_other)
```

合并入口分为两组：

- **快捷入口**：`combine()` 与原地版本 `combine_inplace()`，固定按时间戳精确匹配，
  只收 `other_as_refline_only` 一个参数（默认 `True`，丢弃对不上的行；设为 `False`
  可把未匹配行保留为新行）。
- **完整入口**：`merge()`、`merge_with_report()` 与原地版本 `merge_inplace()`，
  通过 `MergeOptions` 同时配置 `tolerance_ms` 和 `other_as_refline_only`。
  `tolerance_ms` 默认为 `0`（精确匹配），时间轴有几毫秒误差时可以设为 `10` 左右。

`merge_with_report()` 和 `merge_inplace()` 返回的 `MergeReport` 记录了精确匹配数
`exact_matches`、模糊匹配数 `fuzzy_matches`、未匹配的行首时间 `unmatched_main` /
`unmatched_other`，以及模糊匹配对 `fuzzy_pairs`。

`Lyrics` 不支持 `+` / `+=` 运算符（调用会抛 `TypeError`），合并时请直接调用上面的
方法。
