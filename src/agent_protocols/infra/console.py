"""Terminal transcript printer: banners, wire logs, metrics, proof footers."""

from __future__ import annotations

import os
import sys
import textwrap

_COLORS = {
    "cyan": "\033[96m",
    "green": "\033[92m",
    "yellow": "\033[93m",
    "magenta": "\033[95m",
    "red": "\033[91m",
    "blue": "\033[94m",
    "dim": "\033[2m",
    "bold": "\033[1m",
    "reset": "\033[0m",
}
_ENABLED = sys.stdout.isatty() and os.environ.get("TERM") != "dumb"


def _c(text: str, color: str) -> str:
    if not _ENABLED:
        return text
    return f"{_COLORS.get(color, '')}{text}{_COLORS['reset']}"


def rule(char: str = "─", width: int = 78) -> None:
    print(_c(char * width, "dim"))


def banner(title: str, meta: dict[str, str] | None = None) -> None:
    print()
    rule("═")
    print(_c(f"  {title}", "bold") + _c(f"   [{_fmt_meta(meta)}]", "dim") if meta else _c(f"  {title}", "bold"))
    rule("═")


def _fmt_meta(meta: dict[str, str] | None) -> str:
    return " · ".join(f"{k}={v}" for k, v in (meta or {}).items())


def section(title: str) -> None:
    print(f"\n{_c('▶ ' + title, 'cyan')}")


def say(who: str, text: str, color: str = "green", indent: int = 0) -> None:
    pad = " " * indent
    wrapped = textwrap.fill(
        text, width=94, initial_indent=f"{pad}{_c(who + ':', color)} ", subsequent_indent=pad + " " * (len(who) + 2)
    )
    print(wrapped)


def wire(direction: str, label: str, payload: str = "", indent: int = 0) -> None:
    """direction is '->' (outgoing) or '<-' (incoming); label names the wire call."""
    arrow = _c("→" if direction == "->" else "←", "magenta" if direction == "->" else "blue")
    line = f'{" " * indent}{arrow} {_c(label, "yellow")}'
    if payload:
        snippet = " ".join(payload.split())[:110]
        line += _c(f"  {snippet}", "dim")
    print(line)


def metric(key: str, value: str) -> None:
    print(f"  {_c('⋅', 'dim')} {_c(key, 'dim')}: {_c(value, 'bold')}")


def note(text: str) -> None:
    print(_c(f"  ⚑ {text}", "yellow"))


def proof(text: str) -> None:
    print()
    rule()
    for line in textwrap.fill(f"PROOF — {text}", width=94).splitlines():
        print(_c(line, "green"))
    rule()
