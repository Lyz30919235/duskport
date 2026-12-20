"""CP932(Shift-JIS) / UTF-16LE / UTF-8 自动探测解码与 CJK 显示宽度折行工具。"""

from __future__ import annotations

import unicodedata
from pathlib import Path

from charset_normalizer import from_bytes


def read_text_auto(path: Path) -> tuple[str, str]:
    """自动探测文本编码并返回 (文本内容, 命中的编码名)。"""
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if raw.startswith(b"\xff\xfe"):
        return raw.decode("utf-16-le").lstrip("\ufeff"), "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16-be").lstrip("\ufeff"), "utf-16-be"

    # 优先严格尝试 UTF-8
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass

    # 早期日本视觉小说最常见编码 CP932 (Shift-JIS 扩展)
    try:
        return raw.decode("cp932"), "cp932"
    except UnicodeDecodeError:
        pass

    best = from_bytes(raw).best()
    if best is not None:
        return str(best), best.encoding
    return raw.decode("cp932", errors="replace"), "cp932"


def write_text_utf8(path: Path, text: str, bom: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoding = "utf-8-sig" if bom else "utf-8"
    path.write_text(text, encoding=encoding, newline="\n")


def write_text_utf16le_bom(path: Path, text: str) -> None:
    """写出带 BOM 的 UTF-16LE（Kirikiri2 / krkrsdl2 对中文支持最稳妥的编码）。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = b"\xff\xfe" + text.encode("utf-16-le")
    path.write_bytes(payload)


def display_width(text: str) -> int:
    """估算字符串在等宽 CJK 字体下的显示列宽（全角=2，半角=1）。"""
    width = 0
    for ch in text:
        if unicodedata.east_asian_width(ch) in {"W", "F"}:
            width += 2
        else:
            width += 1
    return width


def wrap_cjk_line(text: str, max_chars: int = 28) -> str:
    """按全角字数近似上限安全折行，尽量避免切断标点与 `⟦Tn⟧` 类令牌。"""
    max_cols = max(max_chars * 2, 10)
    if display_width(text) <= max_cols:
        return text

    break_punct = set("，。！？；：、…”》）』」")
    lines: list[str] = []
    cur: list[str] = []
    cur_cols = 0

    for ch in text:
        ch_w = 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1
        if cur_cols + ch_w > max_cols and cur:
            # 避头标点：当前字符是结束标点时允许附着在上一行末尾
            if ch in break_punct:
                cur.append(ch)
                lines.append("".join(cur))
                cur = []
                cur_cols = 0
                continue
            lines.append("".join(cur))
            cur = [ch]
            cur_cols = ch_w
        else:
            cur.append(ch)
            cur_cols += ch_w

    if cur:
        lines.append("".join(cur))
    return "\n".join(lines)
