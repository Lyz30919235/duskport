"""PlayStation 1 TIM 图像/字库贴图头扫描、精确解析、PIL 渲染与无损写回。"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from PIL import Image

TIM_MAGIC = 0x00000010
_BPP_MAP = {0: 4, 1: 8, 2: 16, 3: 24}


class TIMError(RuntimeError):
    """PlayStation 1 TIM 解析、渲染或写回异常。"""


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


@dataclass
class TIMImage:
    """完整保留原始头部字段与尾部字节的 PS1 `.TIM` 图像对象。"""

    flags: int
    bpp: int
    has_clut: bool
    clut_bnum: int
    clut_x: int
    clut_y: int
    clut_w: int
    clut_h: int
    clut_raw: bytes
    img_bnum: int
    img_x: int
    img_y: int
    vram_w: int
    height: int
    width_px: int
    img_raw: bytes
    trailing_bytes: bytes = b""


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


def parse_tim(data: bytes) -> TIMImage:
    """精确解析 PS1 `.TIM` 字节流（兼容原盘 `img_bnum` 字段偏小但像素体完整的特殊块）。"""
    if len(data) < 20:
        raise TIMError(f"TIM 数据过短：{len(data)} B")
    magic, flags = struct.unpack_from("<II", data, 0)
    if magic != TIM_MAGIC:
        raise TIMError(f"TIM 魔数非法：0x{magic:08x}")
    if flags & ~0x0B:
        raise TIMError(f"TIM flags 包含未知位：0x{flags:08x}")
    bpp = _BPP_MAP.get(flags & 0x03)
    if bpp not in (4, 8, 16):
        raise TIMError(f"暂不支持的 TIM BPP：{bpp}")
    has_clut = bool(flags & 0x08)

    cursor = 8
    clut_bnum = clut_x = clut_y = clut_w = clut_h = 0
    clut_raw = b""
    if has_clut:
        if cursor + 12 > len(data):
            raise TIMError("TIM CLUT 头部越界。")
        clut_bnum, clut_x, clut_y, clut_w, clut_h = struct.unpack_from("<IHHHH", data, cursor)
        expected_clut_bytes = clut_w * clut_h * 2
        if clut_w < 1 or clut_h < 1:
            raise TIMError(f"TIM CLUT 尺寸非法：{clut_w}x{clut_h}")
        if cursor + 12 + expected_clut_bytes > len(data):
            raise TIMError(
                f"TIM CLUT 数据越界：need={expected_clut_bytes}, rem={len(data) - cursor - 12}"
            )
        clut_data_end = cursor + 12 + expected_clut_bytes
        if clut_bnum > 12 + expected_clut_bytes and cursor + clut_bnum <= len(data):
            # 保留 CLUT 块内部可能存在的对齐填充字节，保证 serialize_tim 逐字节一致
            clut_raw = data[cursor + 12 : cursor + clut_bnum]
            cursor += clut_bnum
        else:
            clut_raw = data[cursor + 12 : clut_data_end]
            cursor = clut_data_end

    if cursor + 12 > len(data):
        raise TIMError("TIM 图像头部越界。")
    img_bnum, img_x, img_y, vram_w, height = struct.unpack_from("<IHHHH", data, cursor)
    if vram_w < 1 or height < 1:
        raise TIMError(f"TIM 图像尺寸非法：vram={vram_w}x{height}")
    expected_img_bytes = vram_w * height * 2
    img_data_start = cursor + 12
    img_data_end = img_data_start + expected_img_bytes
    if img_data_end > len(data):
        raise TIMError(
            f"TIM 图像数据越界：need={expected_img_bytes}, rem={len(data) - img_data_start}"
        )
    img_raw = data[img_data_start:img_data_end]
    trailing_bytes = data[img_data_end:]
    width_px = _vram_w_to_pixels(vram_w, bpp)

    return TIMImage(
        flags=flags,
        bpp=bpp,
        has_clut=has_clut,
        clut_bnum=clut_bnum,
        clut_x=clut_x,
        clut_y=clut_y,
        clut_w=clut_w,
        clut_h=clut_h,
        clut_raw=clut_raw,
        img_bnum=img_bnum,
        img_x=img_x,
        img_y=img_y,
        vram_w=vram_w,
        height=height,
        width_px=width_px,
        img_raw=img_raw,
        trailing_bytes=trailing_bytes,
    )


def serialize_tim(tim: TIMImage) -> bytes:
    """按原始头部字段与尾部字节无损重建 PS1 `.TIM` 字节流。"""
    parts = [struct.pack("<II", TIM_MAGIC, tim.flags)]
    if tim.has_clut:
        parts.append(
            struct.pack("<IHHHH", tim.clut_bnum, tim.clut_x, tim.clut_y, tim.clut_w, tim.clut_h)
        )
        parts.append(tim.clut_raw)
    parts.append(
        struct.pack("<IHHHH", tim.img_bnum, tim.img_x, tim.img_y, tim.vram_w, tim.height)
    )
    parts.append(tim.img_raw)
    if tim.trailing_bytes:
        parts.append(tim.trailing_bytes)
    return b"".join(parts)


def ps1_bgr555_to_rgba(val: int, opaque_zero: bool = False) -> tuple[int, int, int, int]:
    """将 PS1 15-bit ABGR1555 像素值转为 8-bit RGBA。"""
    if val == 0 and not opaque_zero:
        return (0, 0, 0, 0)
    r5 = val & 0x1F
    g5 = (val >> 5) & 0x1F
    b5 = (val >> 10) & 0x1F
    return ((r5 << 3) | (r5 >> 2), (g5 << 3) | (g5 >> 2), (b5 << 3) | (b5 >> 2), 255)


def rgba_to_ps1_bgr555(r: int, g: int, b: int, a: int, stp: int = 0) -> int:
    """将 8-bit RGBA 像素值转为 PS1 15-bit ABGR1555（非透明纯黑强制置 STP=1 即 0x8000）。"""
    if a < 128:
        return 0x0000
    r5 = (r >> 3) & 0x1F
    g5 = (g >> 3) & 0x1F
    b5 = (b >> 3) & 0x1F
    val = r5 | (g5 << 5) | (b5 << 10) | ((stp & 1) << 15)
    if val == 0x0000:
        return 0x8000
    return val


def _get_clut_entries(tim: TIMImage, clut_row: int = 0) -> list[int]:
    """提取指定行 CLUT 的 `<H` 条目列表。"""
    if not tim.has_clut:
        return []
    if clut_row < 0 or clut_row >= tim.clut_h:
        raise TIMError(f"CLUT 行号越界：clut_row={clut_row}, clut_h={tim.clut_h}")
    row_bytes = tim.clut_w * 2
    start = clut_row * row_bytes
    if start + row_bytes > len(tim.clut_raw):
        raise TIMError(f"CLUT 行数据越界：row={clut_row}, len={len(tim.clut_raw)}")
    return list(struct.unpack_from(f"<{tim.clut_w}H", tim.clut_raw, start))


def tim_to_pil(tim: TIMImage, clut_row: int = 0, opaque_zero: bool = False) -> Image.Image:
    """将 `TIMImage` 解码渲染为 RGBA `PIL.Image`（4bpp 低 4 位为左像素）。"""
    w = tim.width_px
    h = tim.height
    rgba_buf = bytearray(w * h * 4)

    if tim.bpp == 16:
        vals = struct.unpack_from(f"<{w * h}H", tim.img_raw, 0)
        for i, val in enumerate(vals):
            r, g, b, a = ps1_bgr555_to_rgba(val, opaque_zero=opaque_zero)
            off = i * 4
            rgba_buf[off] = r
            rgba_buf[off + 1] = g
            rgba_buf[off + 2] = b
            rgba_buf[off + 3] = a
    elif tim.bpp == 8:
        if tim.has_clut:
            clut = _get_clut_entries(tim, clut_row)
            palette = [ps1_bgr555_to_rgba(v, opaque_zero=opaque_zero) for v in clut]
        else:
            palette = [(i, i, i, 255) for i in range(256)]
        plen = len(palette)
        row_stride = tim.vram_w * 2
        for y in range(h):
            src_row = y * row_stride
            dst_row = y * w * 4
            for x in range(w):
                idx = tim.img_raw[src_row + x]
                r, g, b, a = palette[idx] if idx < plen else (0, 0, 0, 0)
                off = dst_row + x * 4
                rgba_buf[off] = r
                rgba_buf[off + 1] = g
                rgba_buf[off + 2] = b
                rgba_buf[off + 3] = a
    elif tim.bpp == 4:
        if tim.has_clut:
            clut = _get_clut_entries(tim, clut_row)
            palette = [ps1_bgr555_to_rgba(v, opaque_zero=opaque_zero) for v in clut]
        else:
            palette = [((i * 17), (i * 17), (i * 17), 255) for i in range(16)]
        plen = len(palette)
        row_stride = tim.vram_w * 2
        for y in range(h):
            src_row = y * row_stride
            dst_row = y * w * 4
            for xb in range(row_stride):
                byte_val = tim.img_raw[src_row + xb]
                lo = byte_val & 0x0F
                hi = (byte_val >> 4) & 0x0F
                r0, g0, b0, a0 = palette[lo] if lo < plen else (0, 0, 0, 0)
                off0 = dst_row + (xb * 2) * 4
                rgba_buf[off0] = r0
                rgba_buf[off0 + 1] = g0
                rgba_buf[off0 + 2] = b0
                rgba_buf[off0 + 3] = a0
                r1, g1, b1, a1 = palette[hi] if hi < plen else (0, 0, 0, 0)
                off1 = off0 + 4
                rgba_buf[off1] = r1
                rgba_buf[off1 + 1] = g1
                rgba_buf[off1 + 2] = b1
                rgba_buf[off1 + 3] = a1
    else:
        raise TIMError(f"暂不支持渲染 BPP：{tim.bpp}")

    return Image.frombytes("RGBA", (w, h), bytes(rgba_buf))


def replace_tim_pixels_from_pil(
    orig_tim: TIMImage,
    img: Image.Image,
    clut_row: int = 0,
    preserve_clut: bool = True,
    transparent_index: int | None = None,
) -> TIMImage:
    """将同尺寸 `PIL.Image` 写回为保持原始元信息/VRAM 坐标/头尾字节不变的 `TIMImage`。"""
    expected_size = (orig_tim.width_px, orig_tim.height)
    if img.size != expected_size:
        raise TIMError(f"替换图像尺寸不匹配：期望 {expected_size}，实测 {img.size}")

    rgba = img.convert("RGBA")
    raw_px = rgba.tobytes()
    w, h = expected_size
    new_clut_raw = orig_tim.clut_raw

    if orig_tim.bpp == 16:
        out_words = bytearray(w * h * 2)
        for i in range(w * h):
            off = i * 4
            val = rgba_to_ps1_bgr555(raw_px[off], raw_px[off + 1], raw_px[off + 2], raw_px[off + 3])
            struct.pack_into("<H", out_words, i * 2, val)
        new_img_raw = bytes(out_words)
    elif orig_tim.bpp in (4, 8):
        max_colors = 16 if orig_tim.bpp == 4 else 256
        if not orig_tim.has_clut:
            # 无 CLUT 灰度图直接按亮度量化
            indices = [0] * (w * h)
            for i in range(w * h):
                off = i * 4
                lum = (raw_px[off] * 299 + raw_px[off + 1] * 587 + raw_px[off + 2] * 114) // 1000
                indices[i] = (lum >> 4) if orig_tim.bpp == 4 else lum
        elif preserve_clut:
            clut = _get_clut_entries(orig_tim, clut_row)
            slot_count = min(len(clut), max_colors)
            clut_slice = clut[:slot_count]
            if transparent_index is not None:
                trans_idx = transparent_index
            else:
                zero_slots = [idx for idx, v in enumerate(clut_slice) if v == 0x0000]
                trans_idx = zero_slots[0] if zero_slots else 0

            opaque_cands: list[tuple[int, int, int, int]] = []
            for idx, v in enumerate(clut_slice):
                if v != 0x0000:
                    cr, cg, cb, _ = ps1_bgr555_to_rgba(v, opaque_zero=True)
                    opaque_cands.append((idx, cr, cg, cb))
            if not opaque_cands:
                for idx, v in enumerate(clut_slice):
                    cr, cg, cb, _ = ps1_bgr555_to_rgba(v, opaque_zero=True)
                    opaque_cands.append((idx, cr, cg, cb))

            cache: dict[tuple[int, int, int, int], int] = {}
            indices = [0] * (w * h)
            for i in range(w * h):
                off = i * 4
                key = (raw_px[off], raw_px[off + 1], raw_px[off + 2], raw_px[off + 3])
                hit = cache.get(key)
                if hit is not None:
                    indices[i] = hit
                    continue
                r, g, b, a = key
                if a < 128:
                    best_idx = trans_idx
                else:
                    best_idx = opaque_cands[0][0]
                    best_dist = 1 << 30
                    for cidx, cr, cg, cb in opaque_cands:
                        dr = r - cr
                        dg = g - cg
                        db = b - cb
                        d = dr * dr + dg * dg + db * db
                        if d < best_dist:
                            best_dist = d
                            best_idx = cidx
                            if d == 0:
                                break
                cache[key] = best_idx
                indices[i] = best_idx
        else:
            # 重新量化 CLUT：槽位 0 固定为 0x0000（透明），其余槽位存放不透明量化色
            clut = _get_clut_entries(orig_tim, clut_row)
            slot_count = min(len(clut), max_colors)
            opaque_cap = max(1, slot_count - 1)
            rgb_img = Image.new("RGB", (w, h), (0, 0, 0))
            opaque_mask = [False] * (w * h)
            rgb_pixels = bytearray(w * h * 3)
            for i in range(w * h):
                off = i * 4
                if raw_px[off + 3] >= 128:
                    opaque_mask[i] = True
                rgb_pixels[i * 3] = raw_px[off]
                rgb_pixels[i * 3 + 1] = raw_px[off + 1]
                rgb_pixels[i * 3 + 2] = raw_px[off + 2]
            rgb_img = Image.frombytes("RGB", (w, h), bytes(rgb_pixels))
            q_img = rgb_img.quantize(colors=opaque_cap, method=Image.Quantize.MEDIANCUT)
            q_pal = q_img.getpalette() or []
            q_data = list(q_img.tobytes())

            new_row = list(clut)
            trans_idx = 0 if transparent_index is None else transparent_index
            new_row[trans_idx] = 0x0000
            slot_map: list[int] = [s for s in range(slot_count) if s != trans_idx]
            for qi in range(opaque_cap):
                if qi >= len(slot_map):
                    break
                pr = q_pal[qi * 3] if qi * 3 + 2 < len(q_pal) else 0
                pg = q_pal[qi * 3 + 1] if qi * 3 + 2 < len(q_pal) else 0
                pb = q_pal[qi * 3 + 2] if qi * 3 + 2 < len(q_pal) else 0
                new_row[slot_map[qi]] = rgba_to_ps1_bgr555(pr, pg, pb, 255)

            clut_buf = bytearray(orig_tim.clut_raw)
            row_start = clut_row * orig_tim.clut_w * 2
            struct.pack_into(f"<{len(new_row)}H", clut_buf, row_start, *new_row)
            new_clut_raw = bytes(clut_buf)

            indices = [0] * (w * h)
            for i in range(w * h):
                if not opaque_mask[i]:
                    indices[i] = trans_idx
                else:
                    qi = q_data[i]
                    indices[i] = slot_map[qi] if qi < len(slot_map) else slot_map[-1]

        if orig_tim.bpp == 8:
            new_img_raw = bytes(indices)
        else:
            packed = bytearray((w // 2) * h)
            for y in range(h):
                row_i = y * w
                dst_i = y * (w // 2)
                for xb in range(w // 2):
                    lo = indices[row_i + xb * 2] & 0x0F
                    hi = indices[row_i + xb * 2 + 1] & 0x0F
                    packed[dst_i + xb] = lo | (hi << 4)
            new_img_raw = bytes(packed)
    else:
        raise TIMError(f"暂不支持写回 BPP：{orig_tim.bpp}")

    if len(new_img_raw) != len(orig_tim.img_raw):
        raise TIMError(
            f"写回像素体长度异常：expected={len(orig_tim.img_raw)}, actual={len(new_img_raw)}"
        )

    return TIMImage(
        flags=orig_tim.flags,
        bpp=orig_tim.bpp,
        has_clut=orig_tim.has_clut,
        clut_bnum=orig_tim.clut_bnum,
        clut_x=orig_tim.clut_x,
        clut_y=orig_tim.clut_y,
        clut_w=orig_tim.clut_w,
        clut_h=orig_tim.clut_h,
        clut_raw=new_clut_raw,
        img_bnum=orig_tim.img_bnum,
        img_x=orig_tim.img_x,
        img_y=orig_tim.img_y,
        vram_w=orig_tim.vram_w,
        height=orig_tim.height,
        width_px=orig_tim.width_px,
        img_raw=new_img_raw,
        trailing_bytes=orig_tim.trailing_bytes,
    )
