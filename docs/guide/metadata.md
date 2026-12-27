# 元数据（Metadata）

## 元数据语法

只有整行都由 `[key: value]` 构成时，才会被识别为 metadata。出现在歌词正文中间的
`[key: value]`（例如 `Return [to: sender] now`）不会把整行吞掉。

value 内允许出现方括号，但必须成对匹配：

```python
import lemony_lrc_parser as llp

llp.loads("[al: Album [Deluxe]]\n[00:01.000]x\n").metadata
# Metadata({'al': 'Album [Deluxe]'})   <- 原样保留 (取配对的第一个 "]" 作为边界)
```

方括号不配对的写法（如 `[ti: 50% ]off]`、`[ti: a [b]`）无法确定 value 的边界，
因此不按 metadata 处理：带时间标签时按普通歌词行解析，不带时间标签时按参考行处理，
前面没有歌词行则作为孤儿行丢弃。写出这类 value 时会发出 warning，使用
`dump_with_report` 时还会记录 `metadata-value-unbalanced` 事件。

常见的 key 类型提示定义在 `MetadataKey`、`MetadataDict` 和
`COMMON_METADATA_KEYS` 中。它们只作类型提示，库不把 key 限制在这几个标准名字里
（真实文件里常见 `ly`、`mu`、`total`、`tool` 等）；解析器和 `validate()`
共同按 `(?:#|[A-Za-z][A-Za-z0-9]{0,15})` 检查 key 格式，不合法的 key 在解析时
不会被识别为 metadata，手工写入后会在 `validate()` 中报 `invalid-metadata-key`
（value 含换行或不平衡方括号也会分别报 `metadata-value-newline` 和
`metadata-value-unbalanced`）。

注释标签 `[#: ...]` 会以 `"#"` 为 key 存入 `metadata`（多条注释用
`metadata.getlist("#")` 读取，无冒号的 `[# ...]` 与裸 `#` 不视为注释）。
已知限制：穿插在歌词正文之间的 `[#: ...]` 在 `dumps()` 写出时会统一归拢到文件
顶部，不保留它在歌词正文中的相对位置。

### 同名 key 的读取与写入

LRC 允许同名 key 重复出现（例如同时写 `[ti: A]` 和 `[ti: B]`），所以
`lyrics.metadata` 使用的是有序且支持重复键的 `Metadata` 容器，而不是普通 `dict`：

```python
import lemony_lrc_parser as llp

lyrics = llp.loads("[ti: A]\n[ti: B]\n[00:01.000]x\n")
meta = lyrics.metadata

# dict 视角 (有损): Mapping 协议, 同名取最后一次出现的值
meta["ti"]  # 'B'
dict(meta)  # {'ti': 'B'}
list(meta.items())  # [('ti', 'B')]
lyrics.to_dict()["metadata"]  # {'ti': 'B'}

# 无损视角: 全部条目, 含重复
meta.getlist("ti")  # ['A', 'B']
meta.to_pairs()  # [('ti', 'A'), ('ti', 'B')]

# 写入: add 追加, set / meta[k] = v 替换 (位置取首次出现处)
meta.add("ti", "C")  # 变成 A, B, C
meta.set("ti", "D")  # 合并成一条 D
```

`Mapping` 协议的所有方法（`keys()`、`values()`、`items()`、`len()`）都按去重后的
key 计数；要拿到全部条目或统计总条目数，用 `to_pairs()` 和 `getlist()`（总数为
`len(meta.to_pairs())`）。`dumps()` 走的是无损视角，因此重复标签能够完整往返。

需要注意 `Metadata` 不是 `dict` 子类，`isinstance(meta, dict)` 为 `False`。
传给 `json.dumps()` 时请写 `json.dumps(meta.to_dict())`，或者直接序列化
`lyrics.to_dict()`。
