# Lemony LRC Parser

[![Python](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![PyPI](https://img.shields.io/pypi/v/lemony-lrc-parser)](https://pypi.org/project/lemony-lrc-parser/)

[简体中文](README.md) | **English**

Lemon-flavored LRC parser for Python. Parse, edit, validate, and serialize
LRC and Enhanced LRC lyrics, following the SPL specification.

## Features

- Standard LRC and Enhanced LRC word-level tags, following the SPL specification
- Metadata with duplicate keys, reference lines, and folded time tags
- Text search, time-range queries, and exact or tolerance-based merging
- Time shifting and SRT / WebVTT conversion
- Dict serialization, deep copy, validation, and parse / dump reports
- Built-in CLI and full type annotations
- Tested on CPython 3.9–3.16, free-threaded 3.14t/3.15t, and PyPy 3.11/3.12

## Installation

[uv](https://docs.astral.sh/uv/) is recommended:

```bash
uv add lemony-lrc-parser
```

pip works too:

```bash
pip install lemony-lrc-parser
```

Or install straight from git to catch the newest ~~bugs~~ features:

```bash
uv add https://github.com/NingmengLemon/lemony-lrc-parser.git
```

## Quick Start

Top-level `llp.loads()` and `llp.dumps()` follow the same shape as `json` and
`pickle`. `Lyrics` exposes the same operations as methods; see the
[user guide](docs/guide/README.md) for details.

```python
import lemony_lrc_parser as llp

lrc_text = """[ti: Never Gonna Give You Up]
[ar: Rick Astley]

[00:18.68]We're no strangers to love
[00:22.65]You know the rules and so do I
[00:27.07]A full commitment's what I'm thinking of
[00:31.45]You wouldn't get this from any other guy
"""

# Parse
lyrics = llp.loads(lrc_text)

# Access metadata
print(lyrics.metadata["ti"])  # "Never Gonna Give You Up"
print(lyrics.metadata["ar"])  # "Rick Astley"

# Iterate over lyric lines
for line in lyrics:
    print(f"{line.start}ms: {line.text}")

# Serialize back to LRC format
output = llp.dumps(lyrics)
```

## Documentation

- [User guide](docs/guide/README.md) (Chinese): topic-by-topic usage
- [Documentation index](docs/README.md) (Chinese): design decisions, research,
  corpus data, and roadmap
- [CHANGELOG](CHANGELOG.md): release history and migration notes

The detailed user guide is currently maintained in Chinese.

## References

- [LRC Wikipedia](https://en.wikipedia.org/wiki/LRC_%28file_format%29)
- [SPL Specification](https://moriafly.com/standards/spl.html)

## UwU?

UwU!

## License

MIT License
