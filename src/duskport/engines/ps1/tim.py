"""PlayStation 1 TIM 图像/字库贴图头精确扫描器。"""

from __future__ import annotations

import struct
from dataclasses import dataclass

TIM_MAGIC = 0x00000010
_BPP_MAP = {0: 4, 1: 8, 2: 16, 3: 24}


@dataclass
class TIMInfo:
    offset: int
    bpp: int
    has_clut: bool
    width_px: int
    height_px: int
    clut_w: int
    clut_h: int
    total_bytes: int


def _vram_w_to_pixels(vram_w: int, bpp: int) -> int:
    if bpp == 4:
        return vram_w * 4
    if bpp == 8:
        return vram_w * 2
    if bpp == 16:
        return vram_w
    # 24bpp: 2 pixels per 3 bytes -> approximate
    return (vram_w * 2) // 3


def scan_tim_headers(data: bytes) -> list[TIMInfo]:
    """在二进制数据中精确扫描合法 PS1 TIM 图像头并验证块长度与宽高合理性。"""
    results: list[TIMInfo] = []
    n = len(data)
    pos = 0
    magic_bytes = b"\x10\x00\x00\x00"

    while pos + 20 <= n:
        hit = data.find(magic_bytes, pos)
        if hit == -1 or hit + 20 > n:
            break
        pos = hit + 4

        (flags,) = struct.unpack_from("<I", data, hit + 4)
        # flags 仅允许低 3 位 bpp (0..3) 与 bit 3 has_clut (0x08)
        if flags & ~0x0B:
            continue
        bpp_code = flags & 0x03
        bpp = _BPP_MAP.get(bpp_code)
        if bpp is None:
            continue
        has_clut = bool(flags & 0x08)

        cursor = hit + 8
        clut_w = 0
        clut_h = 0
        if has_clut:
            if cursor + 12 > n:
                continue
            clut_bnum, _cx, _cy, clut_w, clut_h = struct.unpack_from("<IHHHH", data, cursor)
            expected_clut = 12 + clut_w * clut_h * 2
            if clut_w < 1 or clut_w > 1024 or clut_h < 1 or clut_h > 256:
                continue
            if clut_bnum != expected_clut or cursor + clut_bnum > n:
                continue
            cursor += clut_bnum

        if cursor + 12 > n:
            continue
        img_bnum, _ix, _iy, vram_w, img_h = struct.unpack_from("<IHHHH", data, cursor)
        expected_img = 12 + vram_w * img_h * 2
        if vram_w < 1 or img_h < 1 or img_h > 1024:
            continue
        if img_bnum != expected_img or cursor + img_bnum > n:
            continue
        width_px = _vram_w_to_pixels(vram_w, bpp)
        if width_px < 1 or width_px > 2048:
            continue

        total_bytes = (cursor + img_bnum) - hit
        results.append(
            TIMInfo(
                offset=hit,
                bpp=bpp,
                has_clut=has_clut,
                width_px=width_px,
                height_px=img_h,
                clut_w=clut_w,
                clut_h=clut_h,
                total_bytes=total_bytes,
            )
        )
        # 跳过已识别的整个 TIM 块防止内部误命中
        pos = hit + total_bytes

    return results
