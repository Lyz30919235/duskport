"""PlayStation 1 Spike《黄昏症候群 再会篇》16×16 4bpp 字库（FONT_DATA / FONT_SJIS）读写与中文构建器。

经 `SLPS_028.50 @ 0x80015d70..0x80015df8` MIPS 反汇编与原盘实证：
- `FONT_DATA` 前 `2048 B`（`0x800`）为 16 个预留系统字模（每字模 128B），重建时必须 100% 原样保留；
- 自偏移 `0x800` 起每个字模固定占 `128 B`（16×16 4bpp 未压缩抗锯齿灰度点阵，低半字节在左、高半字节在右，
  `0` 为透明背景、`1..15` 为亮度灰度）；
- 渲染偏移公式：`FONT_DATA + (word + 32) * 64 = FONT_DATA + 2048 + (word // 2) * 128`；
- `FONT_SJIS` 为 `glyph_count * 2` 字节的大端 CP932 双字节字符表；文件末尾按 2048B 扇区补零对齐。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SAIKAI_FONT_HEADER_BYTES = 2048
SAIKAI_GLYPH_W = 16
SAIKAI_GLYPH_H = 16
SAIKAI_GLYPH_BYTES = 128
SAIKAI_SECTOR_SIZE = 2048


class SaikaiFontError(RuntimeError):
    """再会篇 FONT_DATA / FONT_SJIS 读写或渲染异常。"""


@dataclass
class SaikaiFontBank:
    header_2048: bytes
    glyphs: list[bytes]
    sjis_bytes: bytes
    chars: list[str]


def _decode_sjis_pairs(sjis_bytes: bytes) -> list[str]:
    if len(sjis_bytes) % 2 != 0:
        raise SaikaiFontError(f"FONT_SJIS 字节长度为奇数：{len(sjis_bytes)}")
    chars: list[str] = []
    for k in range(0, len(sjis_bytes), 2):
        pair = sjis_bytes[k : k + 2]
        chars.append(pair.decode("cp932", errors="replace"))
    return chars


def load_saikai_font(font_data_bytes: bytes, font_sjis_bytes: bytes) -> SaikaiFontBank:
    """加载再会篇单组 `FONT_DATA` 与 `FONT_SJIS`。"""
    if len(font_data_bytes) < SAIKAI_FONT_HEADER_BYTES:
        raise SaikaiFontError(f"FONT_DATA 长度不足 2048B：{len(font_data_bytes)}")
    chars = _decode_sjis_pairs(font_sjis_bytes)
    n_glyphs = len(chars)
    needed = SAIKAI_FONT_HEADER_BYTES + n_glyphs * SAIKAI_GLYPH_BYTES
    if len(font_data_bytes) < needed:
        raise SaikaiFontError(
            f"FONT_DATA 长度不足以容纳 {n_glyphs} 个字模：{len(font_data_bytes)} < {needed}"
        )
    header = font_data_bytes[:SAIKAI_FONT_HEADER_BYTES]
    glyphs = [
        font_data_bytes[
            SAIKAI_FONT_HEADER_BYTES + i * SAIKAI_GLYPH_BYTES : SAIKAI_FONT_HEADER_BYTES + (i + 1) * SAIKAI_GLYPH_BYTES
        ]
        for i in range(n_glyphs)
    ]
    return SaikaiFontBank(
        header_2048=header,
        glyphs=glyphs,
        sjis_bytes=font_sjis_bytes,
        chars=chars,
    )


def save_saikai_font(
    bank: SaikaiFontBank,
    pad_sector: int = SAIKAI_SECTOR_SIZE,
) -> tuple[bytes, bytes]:
    """将 `SaikaiFontBank` 序列化回 `(FONT_DATA, FONT_SJIS)`，保证原盘 100% 字节无损往返。"""
    if len(bank.header_2048) != SAIKAI_FONT_HEADER_BYTES:
        raise SaikaiFontError(f"保留头长度必须为 2048B，实测 {len(bank.header_2048)}")
    if len(bank.glyphs) * 2 != len(bank.sjis_bytes):
        raise SaikaiFontError("字模数与 FONT_SJIS 字节长度不匹配。")

    out = bytearray(bank.header_2048)
    for i, g in enumerate(bank.glyphs):
        if len(g) != SAIKAI_GLYPH_BYTES:
            raise SaikaiFontError(f"第 {i} 号字模长度非 128B：{len(g)}")
        out.extend(g)
    if pad_sector > 0 and len(out) % pad_sector != 0:
        out.extend(b"\x00" * (pad_sector - (len(out) % pad_sector)))
    return bytes(out), bytes(bank.sjis_bytes)


def decode_glyph_pixels(glyph_128: bytes) -> list[list[int]]:
    """将 128B 4bpp 字模解码为 16×16 灰度矩阵（值域 `0..15`）。"""
    if len(glyph_128) != SAIKAI_GLYPH_BYTES:
        raise SaikaiFontError(f"字模字节长度非 128B：{len(glyph_128)}")
    grid: list[list[int]] = []
    for row in range(SAIKAI_GLYPH_H):
        line: list[int] = []
        base = row * 8
        for col in range(8):
            b = glyph_128[base + col]
            line.append(b & 0x0F)
            line.append((b >> 4) & 0x0F)
        grid.append(line)
    return grid


def export_saikai_font_sheet(
    bank: SaikaiFontBank,
    out_png: Path,
    cols: int = 16,
    scale: int = 2,
) -> Path:
    """将再会篇字库导出为清晰可读的 4bpp 灰度网格 PNG 预览图。"""
    n = len(bank.glyphs)
    rows = max(1, (n + cols - 1) // cols)
    cell_w = SAIKAI_GLYPH_W * scale
    cell_h = SAIKAI_GLYPH_H * scale
    img = Image.new("RGB", (cols * cell_w, rows * cell_h), (24, 24, 32))
    px = img.load()

    for idx, g in enumerate(bank.glyphs):
        gx = (idx % cols) * cell_w
        gy = (idx // cols) * cell_h
        grid = decode_glyph_pixels(g)
        for y in range(SAIKAI_GLYPH_H):
            for x in range(SAIKAI_GLYPH_W):
                v = grid[y][x]
                if v == 0:
                    continue
                lum = min(255, int(round(v * 255 / 15)))
                color = (lum, lum, lum)
                for sy in range(scale):
                    for sx in range(scale):
                        px[gx + x * scale + sx, gy + y * scale + sy] = color

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def render_saikai_glyph_4bpp(
    ch: str,
    font_path: Path,
    font_size: int = 14,
) -> bytes:
    """将单个字符渲染为 16×16 4bpp 抗锯齿灰度点阵（128B，低半字节在左、背景 0、前景 1..15）。"""
    if ch in (" ", "　"):
        return bytes(SAIKAI_GLYPH_BYTES)

    img = Image.new("L", (SAIKAI_GLYPH_W, SAIKAI_GLYPH_H), 0)
    draw = ImageDraw.Draw(img)
    font = ImageFont.truetype(str(font_path), size=font_size)

    bbox = draw.textbbox((0, 0), ch, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    ox = max(0, (SAIKAI_GLYPH_W - tw) // 2 - bbox[0])
    oy = max(0, (SAIKAI_GLYPH_H - th) // 2 - bbox[1])
    draw.text((ox, oy), ch, fill=255, font=font)

    out = bytearray(SAIKAI_GLYPH_BYTES)
    px = img.load()
    for y in range(SAIKAI_GLYPH_H):
        for x_pair in range(8):
            l_val = px[x_pair * 2, y]
            r_val = px[x_pair * 2 + 1, y]
            l_n = 0 if l_val < 16 else min(15, max(1, (l_val + 8) // 17))
            r_n = 0 if r_val < 16 else min(15, max(1, (r_val + 8) // 17))
            out[y * 8 + x_pair] = l_n | (r_n << 4)
    return bytes(out)


def _encode_sjis_placeholder(ch: str) -> bytes:
    """将字符编为合法 2 字节大端 `FONT_SJIS` 记录（CP932 原样保留，简体专用字写安全占位 `0x8140`）。"""
    try:
        enc = ch.encode("cp932")
        if len(enc) == 2:
            return enc
        if len(enc) == 1:
            return b"\x00" + enc
    except UnicodeEncodeError:
        pass
    # 渲染器实际按 word//2 直接查 FONT_DATA，不依赖 FONT_SJIS 反查
    return b"\x81\x40"


def build_saikai_chinese_font(
    orig_header_2048: bytes,
    used_chars: list[str],
    zh_font_path: Path,
    font_size: int = 14,
    pad_sector: int = SAIKAI_SECTOR_SIZE,
    preserve_orig_bank: SaikaiFontBank | None = None,
) -> tuple[bytes, bytes, dict[str, int], dict[str, object]]:
    """构建再会篇简体中文（或中日混合）字库。

    - 若传入 `preserve_orig_bank`，则原有字符直接复用原盘手工抗锯齿点阵，新增汉字使用 `zh_font_path` 渲染；
    - 返回 `(font_data_bytes, font_sjis_bytes, char_to_word, stats)`，
      其中 `char_to_word[ch] = idx * 2`（严格偶数且 `< 0xF000`）。
    """
    if len(orig_header_2048) != SAIKAI_FONT_HEADER_BYTES:
        raise SaikaiFontError("orig_header_2048 长度必须为 2048B。")

    orig_glyph_map: dict[str, bytes] = {}
    if preserve_orig_bank is not None:
        for ch, g in zip(preserve_orig_bank.chars, preserve_orig_bank.glyphs):
            if ch not in orig_glyph_map:
                orig_glyph_map[ch] = g

    dedup_chars: list[str] = []
    seen: set[str] = set()
    for ch in used_chars:
        if ch in ("\n", "\r") or ch in seen:
            continue
        seen.add(ch)
        dedup_chars.append(ch)

    if len(dedup_chars) * 2 >= 0xF000:
        raise SaikaiFontError(f"独立字符数超出控制码上限：{len(dedup_chars)}")

    glyphs: list[bytes] = []
    sjis_buf = bytearray()
    char_to_word: dict[str, int] = {}
    reused_count = 0
    rendered_count = 0
    blank_nonspace: list[str] = []
    zero_glyph = bytes(SAIKAI_GLYPH_BYTES)

    for idx, ch in enumerate(dedup_chars):
        if ch in orig_glyph_map:
            g = orig_glyph_map[ch]
            reused_count += 1
        else:
            g = render_saikai_glyph_4bpp(ch, zh_font_path, font_size=font_size)
            rendered_count += 1
        if ch not in (" ", "　") and g == zero_glyph:
            blank_nonspace.append(ch)
        glyphs.append(g)
        sjis_buf.extend(_encode_sjis_placeholder(ch))
        char_to_word[ch] = idx * 2

    bank = SaikaiFontBank(
        header_2048=orig_header_2048,
        glyphs=glyphs,
        sjis_bytes=bytes(sjis_buf),
        chars=dedup_chars,
    )
    font_data_bytes, font_sjis_bytes = save_saikai_font(bank, pad_sector=pad_sector)
    stats: dict[str, object] = {
        "unique_chars": len(dedup_chars),
        "reused_orig_glyphs": reused_count,
        "rendered_zh_glyphs": rendered_count,
        "blank_nonspace_chars": blank_nonspace,
        "font_data_bytes": len(font_data_bytes),
        "font_data_sectors": len(font_data_bytes) // SAIKAI_SECTOR_SIZE,
        "font_sjis_bytes": len(font_sjis_bytes),
    }
    return font_data_bytes, font_sjis_bytes, char_to_word, stats
