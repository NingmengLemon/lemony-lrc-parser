# 数据校验

用 `lyrics.validate()` 检查歌词对象内部的数据一致性：

```python
from lemony_lrc_parser import Lyrics, ValidationOptions

lyrics = Lyrics.loads("[00:01.000]a\n[00:02.000]b\n")

# 返回问题列表
issues = lyrics.validate()
for issue in issues:
    print(f"[{issue.severity}] {issue.code}: {issue.message}")

# strict 模式: 遇到 error 级问题时抛出 InvalidLyricsError
issues = lyrics.validate(options=ValidationOptions(strict=True))
```

顶层函数 `validate_lyrics(lyrics)` 执行相同的检查并返回问题列表；
`ValidationOptions(strict=True)` 由 `lyrics.validate()` 处理，存在 `error`
级问题时抛出 `InvalidLyricsError`。

检查项如下：

| 检查项 | 代码 | 级别 | 位置字段 |
| --- | --- | --- | --- |
| 歌词行按 `start` 升序 | `unsorted` | error | `line_index` |
| 重复的 `start` | `duplicate-start` | warning | `line_index` |
| 行结束时间晚于开始时间 | `end-not-after-start` | error | `line_index` |
| 逐字词元时间单调递增 | `token-nonmonotonic` | error | `line_index` / `token_index` |
| 逐字词元自身 `end > start` | `token-end-not-after-start` | error | `line_index` / `token_index` |
| 逐字词元不早于行首 | `token-before-line-start` | warning | `line_index` / `token_index` |
| 逐字词元不晚于行尾 | `token-after-line-end` | warning | `line_index` / `token_index` |
| metadata key 格式合法 | `invalid-metadata-key` | warning | 无行号，仅见 `message` |
| metadata value 方括号平衡 | `metadata-value-unbalanced` | warning | 无行号，仅见 `message` |
| metadata value 不含换行 | `metadata-value-newline` | warning | 无行号，仅见 `message` |
| `offset` 可解析为整数 | `offset-not-int` | warning | 无行号，仅见 `message` |

`ValidationIssue` 中的 `line_index` 是解析后的行下标，`token_index` 是词元在该行
内的下标；不涉及具体行的问题两者均为 `None`。参考行只检查词元自身的单调性与区间
合法性，不检查相对主行的越界。

解析器产出的数据本身不会带有 `error` 级问题；如果校验报出 `error`，通常是手动构造
或修改对象时引入了自相矛盾的时间戳。
