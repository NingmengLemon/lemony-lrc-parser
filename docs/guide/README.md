# 用户指南

本指南对应 0.7.x，适用于 Python 3.9 及以上。安装和快速开始见顶层
[README](../../README.md)。

## 常见任务

| 想做的事 | 看这里 |
| --- | --- |
| 从文件读写，并保留原文件的行尾 | [文件读写](models.md#文件读写)、[行尾](serialization.md#行尾) |
| 整体偏移时间，或应用 `[offset:]` | [时间偏移](offset.md) |
| 把原文和翻译按时间合并 | [合并歌词](query-and-merge.md#合并歌词) |
| 与 SRT / WebVTT 字幕互转 | [字幕转换](subtitles.md) |
| 批量检查歌词，拿到解析报告 | [解析报告](parsing.md#解析报告)、[CLI](cli.md) |
| 手动构造或修改歌词对象 | [从零构造](models.md#从零构造)、[安全变更](models.md#安全变更) |
| 捕获解析、偏移、校验的异常 | [异常](models.md#异常) |

## 目录

| 文档 | 内容 |
| --- | --- |
| [models.md](models.md) | 数据模型、文件读写、从零构造、字典序列化、拷贝、安全变更、异常 |
| [parsing.md](parsing.md) | 解析选项、严格模式、逐字歌词、参考行、SPL、解析报告 |
| [metadata.md](metadata.md) | metadata 语法、同名 key 的读取与写入 |
| [serialization.md](serialization.md) | 序列化选项、行尾、小数位、往返保真度、序列化报告 |
| [query-and-merge.md](query-and-merge.md) | 文本搜索、时间范围、歌词合并与容差 |
| [offset.md](offset.md) | 时间偏移与 LRC `[offset:]` 符号差异 |
| [validation.md](validation.md) | 数据一致性校验 |
| [cli.md](cli.md) | 命令行用法、输出与退出码 |
| [subtitles.md](subtitles.md) | SRT / WebVTT 互转 |

开发文档、设计取舍、调研语料和路线图见 [文档索引](../README.md)，版本变更见
[CHANGELOG](../../CHANGELOG.md)。
