"""Make terminal output safe for Japanese text on every OS."""

import io
import sys


def use_utf8_output() -> None:
    """Switch stdout and stderr to UTF-8.

    On Windows, Python writes to pipes (for example when Claude Code runs a
    command) in the legacy code page such as cp932, which garbles Japanese text
    for the reader. UTF-8 works for the console and for pipes alike.
    """
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper) and stream.encoding.lower() != "utf-8":
            stream.reconfigure(encoding="utf-8", errors="replace")
