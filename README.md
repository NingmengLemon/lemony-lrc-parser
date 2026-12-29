# Lemony LRC Parser

[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![PyPI](https://img.shields.io/pypi/v/lemony-lrc-parser)](https://pypi.org/project/lemony-lrc-parser/)

**简体中文** | [English](https://github.com/NingmengLemon/lemony-lrc-parser/blob/main/README.en.md)

柠檬味的 Python LRC 歌词解析器，支持解析、编辑、校验和序列化 LRC 与
Enhanced LRC 歌词（语义参照 SPL 规范）。

## 特性

- 解析标准 LRC 与 Enhanced LRC 逐字歌词，语义参照 SPL 规范
- 保留重复同名 key 的 metadata，支持参考行与折叠时间标签
- 文本搜索、时间范围查询，以及精确和毫秒级容差合并
- 整体时间偏移，与 SRT / WebVTT 字幕互转
- 字典序列化、深拷贝、数据校验、解析与序列化报告
- 简易 CLI 与完整类型注解
- 支持 Python 3.9+（已在 CPython 3.9-3.16、free-threaded 3.14t/3.15t 与
  PyPy 3.11/3.12 上测试）

## 安装

推荐使用 [uv](https://docs.astral.sh/uv/)：

```bash
uv add lemony-lrc-parser
```

用 pip 也行：

```bash
pip install lemony-lrc-parser
```

也可以直接从 git 仓库安装，第一时间体验最新最热的 ~~bug~~ feature：

```bash
uv add https://github.com/NingmengLemon/lemony-lrc-parser.git
```

## 快速开始

顶层 `llp.loads()` / `llp.dumps()` 用法参考 `json`、`pickle`；`Lyrics`
类提供了等价的面向对象接口，完整用法见
[用户指南](https://github.com/NingmengLemon/lemony-lrc-parser/blob/main/docs/guide/README.md)。

```python
import lemony_lrc_parser as llp

lrc_text = """[ti: 凉雨]
[ar: COP,洛天依]

[00:00.000]风透过人潮渐渐停歇的下雨天
[00:02.740]将平凡的故事翻到末页
[00:05.290]并未留下浓重的墨点
[00:08.150]在字里行间流连
"""

# 解析
lyrics = llp.loads(lrc_text)

# 访问 metadata
print(lyrics.metadata["ti"])  # "凉雨"
print(lyrics.metadata["ar"])  # "COP,洛天依"

# 遍历歌词行
for line in lyrics:
    print(f"{line.start}ms: {line.text}")

# 序列化回 LRC 格式
output = llp.dumps(lyrics)
```

## 文档

- [用户指南](https://github.com/NingmengLemon/lemony-lrc-parser/blob/main/docs/guide/README.md)：
  按主题展开的完整用法
- [文档索引](https://github.com/NingmengLemon/lemony-lrc-parser/blob/main/docs/README.md)：
  开发文档、设计取舍、调研语料与路线图
- [CHANGELOG](https://github.com/NingmengLemon/lemony-lrc-parser/blob/main/CHANGELOG.md)：
  版本变更与迁移说明

## 参考

- [LRC Wikipedia](https://en.wikipedia.org/wiki/LRC_%28file_format%29)
- [SPL Specification](https://moriafly.com/standards/spl.html)

## UwU?

UwU!

## License

MIT License
