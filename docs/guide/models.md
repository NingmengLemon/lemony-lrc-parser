# 数据模型

库的核心数据结构分为四层，由外到内依次是：

- `Lyrics`：整份歌词，继承 `UserList[LyricLine]`，附带 `metadata`
  属性（`Metadata` 容器）。
- `LyricLine`：单行歌词，包含 `start`（毫秒）、`end`（毫秒或 `None`）、
  `duration`（`end - start` 或 `None`）、主行内容 `content`，以及存放翻译或音译的
  `reference_lines`。
- `BasicLyricLine`：一行内的词元序列（`UserList[LyricToken]`），`.text`
  属性返回拼接后的纯文本。
- `LyricToken`：最小词元，包含 `content` 文本与可选的 `start` / `end`
  逐字时间戳。

## 面向对象接口

大多数操作都直接挂在 `Lyrics` 上，日常使用优先走它：

```python
from lemony_lrc_parser import Lyrics

lrc_text = "[00:01.000]Hello\n[00:02.000]World\n"
lyrics = Lyrics.loads(lrc_text)

# Lyrics 同时是序列容器
print(len(lyrics))  # 行数
print(lyrics[0].text)  # 第一行文本
print(lyrics[-1].text)

# 切片访问
first_three = lyrics[0:3]

# 序列化
lrc_output = lyrics.dumps()

# 行时长 (毫秒); end 未知时为 None
print(lyrics[0].duration)

# __str__ 等价于 dumps()
print(lyrics)
```

两点细节值得留意：

- **相等性**：两份 `Lyrics` 做 `==` 时同时比较行序列和全部 `metadata`
  条目（同名重复项和标签顺序都算数）；与普通 `list` 比较时只比行序列。
  解析后再 `dumps()` 可能会省略冗余词元标签，导致 token 级时间归一化，
  如果要检查往返是否一致，建议比较每行的 `start`、`end`、`text` 和
  `reference_lines`，而不是直接对比两个 `Lyrics` 对象。
- **字符串展示**：`str(lyrics)` 等价于 `lyrics.dumps()`；`repr(lyrics)`
  则收成紧凑的调试形式，如 `Lyrics(lines=2, metadata=Metadata({'ti': 'A'}))`，
  不会把整份歌词铺满终端。

## 文件读写

`Lyrics.load(fp)` / `lyrics.dump(fp)` 以及顶层的 `llp.load(fp)` /
`llp.dump(lyrics, fp)` 可直接读写文件对象：

```python
import io

from lemony_lrc_parser import Lyrics

lyrics = Lyrics.load(io.StringIO("[00:01.000]Hello\n"))

buffer = io.StringIO()
lyrics.dump(buffer)
```

读写本地文件时直接配合 `open()` 或 `Path.open()` 使用。`Lyrics.load`
只接收文本流，不处理编码；读 UTF-8 文件时传 `encoding="utf-8-sig"`
可以顺手去掉 BOM。如果需要探测或保留源文件的换行风格，打开文件时记得加
`newline=""`，详见 [行尾](serialization.md#行尾)。

## 从零构造

手动生成 LRC 时，可以直接拼装 `LyricToken`、`BasicLyricLine`、`LyricLine`
和 `Lyrics`：

```python
from lemony_lrc_parser import BasicLyricLine, LyricLine, Lyrics, LyricToken

line = LyricLine(
    start=1000,
    end=2000,
    content=BasicLyricLine([LyricToken(content="Hello")]),
)
lyrics = Lyrics([line], metadata={"ti": "Hello"})
print(lyrics.dumps(), end="")  # dumps() 末尾已带换行, 不要再补一行
# [ti: Hello]
# [00:01.000]Hello[00:02.000]
```

## 字典序列化（to_dict / from_dict）

`LyricToken`、`LyricLine` 和 `Lyrics` 都提供 `to_dict()` / `from_dict()`；
`BasicLyricLine.to_dict()` 返回词元字典列表，`from_dict()` 接收同样的列表；
`Metadata` 则提供 `to_dict()` 和无损的 `to_pairs()`：

```python
import lemony_lrc_parser as llp
from lemony_lrc_parser import Lyrics

lyrics = llp.loads("[00:01.00]Hello\n[00:02.00]World\n")

# Lyrics -> dict
data = lyrics.to_dict()
# {"metadata": {}, "lines": [{"start": 1000, ...}, ...]}

# dict -> Lyrics
restored = Lyrics.from_dict(data)

# 也可以对单行、单行内容、单个词元分别操作
line = lyrics[0]
line_dict = line.to_dict()
token_dict = line.content[0].to_dict()
```

注意 `to_dict()` 里的 `metadata` 是普通 dict，同名 key 只保留最后一次出现的值。
如果需要无损导出重复标签，请用 `lyrics.metadata.to_pairs()`，详见
[同名 key 的读取与写入](metadata.md#同名-key-的读取与写入)。

## 拷贝

四个数据模型和 `Metadata` 都提供 `.copy()`，返回彼此独立的深拷贝副本：

```python
import lemony_lrc_parser as llp

lyrics = llp.loads("[00:01.00]Hello\n")

# 深拷贝
clone = lyrics.copy()
clone.metadata["ti"] = "New Title"

# 原始对象不受影响
print(lyrics.metadata.get("ti"))  # None
```

## 安全变更

因为 `Lyrics` 继承自 `UserList`，直接 `append`、`insert` 或下标赋值不会自动排序，
也不会做校验；而 `LyricLine` 未定义大小比较，所以 `lyrics.sort()` 会报错。
需要按时间顺序维护行时，用下面这组方法：

```python
from lemony_lrc_parser import Lyrics

lyrics = Lyrics()
line = Lyrics.loads("[00:01.000]a\n")[0]

lyrics.add_line(line)  # 追加并保持按 start 有序 (与 append 一样存引用)
lyrics.add_line(line, sort=False)  # 批量构建时先攒着, 最后统一排一次
lyrics.sort_inplace()  # 原地按 start 稳定排序
ordered = lyrics.sorted()  # 返回排好序的副本, 原对象不动
```

`sort_inplace()` 是稳定排序，同一时间戳的多行（如对唱或重复副歌）会保持原有的
先后顺序。

## 异常

- 解析和数据相关的异常统一继承 `LyricsParserError`，包括带 `line_no` /
  `raw_line` 的 `InvalidLyricsError`，以及时间偏移相关的
  `TimestampUnderflowError` 和 `TimestampOverflowError`。
- 调用方传参错误会抛 `ProgrammingError`。它不继承 `LyricsParserError`，避免被
  `except LyricsParserError` 一起吞掉。
- `validate()` 默认只返回 `ValidationIssue` 列表；传入
  `ValidationOptions(strict=True)` 后，遇到 error 级问题才会抛
  `InvalidLyricsError`。
