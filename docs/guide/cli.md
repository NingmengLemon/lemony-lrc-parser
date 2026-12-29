# CLI

本库不注册独立的命令行脚本，通过 `python -m lemony_lrc_parser` 调用（类似
`python -m json.tool`）：

```bash
# 报告解析时丢弃 / 忽略的内容, 并验证数据一致性
python -m lemony_lrc_parser validate song.lrc
python -m lemony_lrc_parser validate --fail-on-error song.lrc    # 有 error 时退出码为 1

# 整体时间偏移 (毫秒)
python -m lemony_lrc_parser offset --delta 500 song.lrc           # 输出到 stdout
python -m lemony_lrc_parser offset --delta -200 song.lrc -o out.lrc  # 输出到文件
python -m lemony_lrc_parser offset --delta 500 --line-ending crlf song.lrc  # 指定行尾
python -m lemony_lrc_parser offset --delta -500 --on-underflow clamp song.lrc  # 下溢截断到 0ms

# 转换为字幕格式
python -m lemony_lrc_parser to-srt song.lrc
python -m lemony_lrc_parser to-webvtt song.lrc -o song.vtt
```

CLI 读写文件都不做隐式换行转换。`offset` 默认（`--line-ending keep`）沿用输入
文件的行尾，输入混用行尾或没有换行时退回 LF，也可以手动指定 `lf` 或 `crlf`；
时间戳下溢时默认报错（`--on-underflow raise`），加 `--on-underflow clamp` 可
截断到 `00:00.000`。

输入按 UTF-8 读取（允许带 BOM）；用 `-o` 写入的文件同样为 UTF-8，直接输出到
stdout 时跟随终端编码（默认回退 UTF-8）。如果文件是其他编码，请先转码，或改用
Python API 自行解码后再传入。

## 输出与退出码

| 命令 | 输出 | 退出码 |
| --- | --- | --- |
| `validate` | 解析事件和校验问题写 stderr；没有任何问题时 stdout 打印 `file: OK (no issues)` | 正常为 0；带 `--fail-on-error` 且存在 error 为 1；读取或解析失败为 1 |
| `offset` / `to-srt` / `to-webvtt` | 结果写 stdout 或 `-o` 指定的文件；错误写 stderr | 成功 0，失败 1 |

`validate` 会先列出解析报告里的事件，再列出数据一致性校验的问题：解析事件标注
源文件行号（如 `line 3`，无行号的事件显示为 `-`），校验问题标注解析后的行下标
（如 `lyrics[2]`）。属于 `STRICT_ERROR_CODES` 的解析事件和 `error` 级校验问题都算
error。`--fail-on-error` 只控制退出码，不会在解析中途抛异常，仍会把所有问题输出
完整。
