# 字幕转换

`Lyrics` 支持与 SRT、WebVTT 字幕双向转换，方便把歌词直接用于视频字幕，或者把已有
字幕导入为歌词对象：

```python
from lemony_lrc_parser import Lyrics, SubtitleOptions

lyrics = Lyrics.loads("[00:01.000]Hello\n[00:03.000]World\n")

# LRC -> SRT / WebVTT
srt_text = lyrics.to_srt()
vtt_text = lyrics.to_webvtt()

# SRT / WebVTT -> LRC
lyrics2 = Lyrics.from_srt(srt_text)
lyrics3 = Lyrics.from_webvtt(vtt_text)

# 顶层便捷函数也可用
import lemony_lrc_parser as llp

srt_text = llp.dump_srt(lyrics)
vtt_text = llp.dump_webvtt(lyrics)
lyrics2 = llp.parse_srt(srt_text)
lyrics3 = llp.parse_webvtt(vtt_text)
```

字幕以 `[start, end]` 时间区间为单位，导出时可以通过 `SubtitleOptions` 控制缺省
结束时间和参考行的处理方式：

```python
from lemony_lrc_parser import Lyrics, SubtitleOptions

lyrics = Lyrics.loads("[00:01.000]Hello\n[00:03.000]World\n")
options = SubtitleOptions(
    fill_end_from_next=True,  # 缺少行尾时间时, 用下一行的 start 补齐
    default_duration_ms=5000,  # 无法推断时长时使用的默认时长 (也用于修正非法区间)
    include_reference_lines=True,  # 是否把参考行 (翻译/音译) 作为 cue 附加文本输出
)

srt_text = lyrics.to_srt(options=options)
```

几点注意事项：

- LRC 的逐字标签和 metadata 在字幕格式里没有对应位置，导出时会被拍平或丢弃。
- 导出时某行缺少 `end`，会依次尝试用下一行的 `start` 或 `default_duration_ms`
  补齐；`end <= start` 的非法区间也会按默认时长修正。
- 单条字幕 cue 可以包含多行文本：导出时主行在前、参考行在后；导入时首行作为主行，
  其余行作为参考行。
- 解析 WebVTT 时会自动跳过 `WEBVTT` 头部以及 `NOTE`、`STYLE`、`REGION` 块。
