"""PlayStation 1 《黄昏症候群》EXE 静态 FontEntry 指针表解析、尾嵌重建与安全补丁器。

经 MIPS 反汇编实证（《探索篇》CAP0..CAPX.EXE 与《究明篇》CAP5..CAPH.EXE）：
- 每个章节 EXE 的 `.data` 段含有一张活跃的 `FontEntry[N]` 表（8 B/项：`<II` = `(ram_ptr, width)`），
  其中 `ram_ptr = base_ram_addr + KFONT 对应压缩段的精确字节偏移`（`base_ram_addr = 0x8001A200`）。
- 渲染时直接查 `FontEntry[script_id]`：全代码段仅有紧邻 `lui+addiu` 指令引用活跃表
  （《探索篇》3 对：1 ptr + 2 width；《究明篇》4 对：1 ptr + 3 width）。
- 当新字库表项数 `<= orig_entries` 时使用模式 A（原地更新，零指令改动）；
  当新字库表项数 `> orig_entries` 时使用模式 B（将新 `FontEntry` 表 4 字节对齐尾嵌于 `KFONT` 末尾，
  仅精准覆写上述紧邻 `lui+addiu` 指令的立即数，不改变 EXE 文件长度）。
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .human_lz import human_compress, human_decompress
from .kfont import GLYPH_BYTES, render_cjk_glyph_4bpp, render_cjk_glyph_4bpp_drop_shadow

DEFAULT_KFONT_RAM_ADDR = 0x8001A200
EXE_HEADER_SIZE = 0x800


class ExeFontTableError(RuntimeError):
    """EXE FontEntry 指针表解析或补丁异常。"""


@dataclass
class LuiAddiuSite:
    lui_file_off: int
    addiu_file_off: int
    lui_va: int
    addiu_va: int
    target_va: int
    kind: str  # "ptr" or "width"


@dataclass
class ExeFontTableInfo:
    text_addr: int
    active_table_va: int
    active_table_file_off: int
    entry_count: int
    entries: list[tuple[int, int]]  # [(seg_idx, width), ...]
    refs_ptr: list[LuiAddiuSite]
    refs_wid: list[LuiAddiuSite]
    dead_table_file_offs: list[int]


def _split_mips_hi_lo(va: int) -> tuple[int, int]:
    """按 MIPS `lui` + 有符号 `addiu` 规则拆解 32 位地址。"""
    lo = va & 0xFFFF
    hi = ((va >> 16) + (1 if (lo & 0x8000) else 0)) & 0xFFFF
    return hi, lo


def _combine_mips_hi_lo(hi: int, lo: int) -> int:
    simm = lo - 0x10000 if (lo & 0x8000) else lo
    return ((hi << 16) + simm) & 0xFFFFFFFF


def scan_kfont_segments(
    kfont_bytes: bytes,
    max_data_end: int | None = None,
) -> tuple[list[int], list[bytes]]:
    """连续解压 KFONT 压缩流，返回 `(各段起始字节偏移, 各段解压后字节)`。

    当存在尾嵌 `FontEntry` 表时，应传入 `max_data_end`（或自动在遇到非压缩尾表前停止）。
    """
    end = len(kfont_bytes.rstrip(b"\x00")) if max_data_end is None else max_data_end
    offsets: list[int] = []
    segs: list[bytes] = []
    pos = 0
    while pos < end:
        if kfont_bytes[pos] == 0xFF and max_data_end is None:
            # 正常情况下每段结尾已消耗 0xFF；连续 0xFF 视作尾部填充停止
            break
        offsets.append(pos)
        seg, pos = human_decompress(kfont_bytes, pos)
        segs.append(seg)
    return offsets, segs


def _find_lui_addiu_refs(
    exe_bytes: bytes,
    text_addr: int,
    target_va: int,
    kind: str,
    max_gap: int = 16,
) -> list[LuiAddiuSite]:
    hi, lo = _split_mips_hi_lo(target_va)
    refs: list[LuiAddiuSite] = []
    n = len(exe_bytes)
    for off in range(EXE_HEADER_SIZE, n - 4, 4):
        w1 = struct.unpack_from("<I", exe_bytes, off)[0]
        if (w1 >> 26) == 0x0F and (w1 & 0xFFFF) == hi:
            rt = (w1 >> 16) & 0x1F
            for d in range(4, max_gap + 1, 4):
                if off + d + 4 > n:
                    break
                w2 = struct.unpack_from("<I", exe_bytes, off + d)[0]
                if (w2 >> 26) == 0x09 and ((w2 >> 21) & 0x1F) == rt and (w2 & 0xFFFF) == lo:
                    refs.append(
                        LuiAddiuSite(
                            lui_file_off=off,
                            addiu_file_off=off + d,
                            lui_va=text_addr + off - EXE_HEADER_SIZE,
                            addiu_va=text_addr + off + d - EXE_HEADER_SIZE,
                            target_va=target_va,
                            kind=kind,
                        )
                    )
                    break
    return refs


def check_bad_lz_opcodes(blob: bytes, stop_at_table_off: int | None = None) -> int:
    """扫描 Human LZ 压缩流，统计 `0xE0..0xFE`（Delta/NOP）指令出现次数。"""
    limit = len(blob.rstrip(b"\x00")) if stop_at_table_off is None else stop_at_table_off
    pos = 0
    bad = 0
    while pos < limit:
        cmd = blob[pos]
        pos += 1
        if cmd < 0x80:
            pos += cmd + 1
        elif cmd < 0xC0:
            pos += 1
        elif cmd < 0xE0:
            pos += 2
        elif cmd == 0xFF:
            continue
        elif cmd < 0xF0:
            bad += 1
            pos += 2
        else:
            bad += 1
    return bad


def parse_exe_font_table(
    exe_bytes: bytes,
    kfont_bytes: bytes,
    base_ram_addr: int = DEFAULT_KFONT_RAM_ADDR,
) -> ExeFontTableInfo:
    """定位 PS-X EXE 中的活跃 `FontEntry[N]` 表及紧邻 `lui+addiu` 引用指令。"""
    if exe_bytes[:8] != b"PS-X EXE":
        raise ExeFontTableError("输入文件不是合法 PS-X EXE。")
    _, _, text_addr, _ = struct.unpack_from("<IIII", exe_bytes, 0x10)

    seg_offs, _ = scan_kfont_segments(kfont_bytes)
    if len(seg_offs) < 5:
        raise ExeFontTableError(f"KFONT 段数不足：{len(seg_offs)}")

    off_to_seg = {base_ram_addr + o: idx for idx, o in enumerate(seg_offs)}
    needle = struct.pack("<I", base_ram_addr + seg_offs[4])

    candidates: list[tuple[int, int]] = []  # (file_off, count)
    search_pos = EXE_HEADER_SIZE
    while True:
        p = exe_bytes.find(needle, search_pos)
        if p == -1:
            break
        search_pos = p + 4
        cnt = 0
        while p + cnt * 8 + 8 <= len(exe_bytes):
            ptr, wid = struct.unpack_from("<II", exe_bytes, p + cnt * 8)
            if ptr in off_to_seg and 1 <= wid <= 24:
                cnt += 1
            else:
                break
        if cnt >= 10:
            candidates.append((p, cnt))

    if not candidates:
        raise ExeFontTableError("未能在 EXE 中找到与 KFONT 压缩段偏移匹配的 FontEntry 表。")

    active_info: ExeFontTableInfo | None = None
    dead_offs: list[int] = []
    for file_off, cnt in candidates:
        va = text_addr + file_off - EXE_HEADER_SIZE
        rp = _find_lui_addiu_refs(exe_bytes, text_addr, va, "ptr")
        rw = _find_lui_addiu_refs(exe_bytes, text_addr, va + 4, "width")
        if rp and rw:
            if active_info is not None:
                raise ExeFontTableError("检测到多张被引用的 FontEntry 活跃表，需人工核查。")
            entries = []
            for i in range(cnt):
                ptr, wid = struct.unpack_from("<II", exe_bytes, file_off + i * 8)
                entries.append((off_to_seg[ptr], wid))
            active_info = ExeFontTableInfo(
                text_addr=text_addr,
                active_table_va=va,
                active_table_file_off=file_off,
                entry_count=cnt,
                entries=entries,
                refs_ptr=rp,
                refs_wid=rw,
                dead_table_file_offs=[],
            )
        else:
            dead_offs.append(file_off)

    if active_info is None:
        raise ExeFontTableError("找到候选 FontEntry 表，但未找到代码段的 lui+addiu 引用。")
    active_info.dead_table_file_offs = dead_offs
    return active_info


def read_embedded_or_exe_table(
    exe_bytes: bytes,
    kfont_bytes: bytes,
    base_ram_addr: int = DEFAULT_KFONT_RAM_ADDR,
) -> tuple[int, list[tuple[int, int]]]:
    """从最终镜像中提取 EXE 引用指向的 `FontEntry` 表（自动兼容原地与尾嵌模式）。

    返回 `(table_va, [(kfont_byte_offset, width), ...])`。
    """
    _, _, text_addr, _ = struct.unpack_from("<IIII", exe_bytes, 0x10)
    # 先尝试通过已知 EXE 活跃表解析；若已重定向至 KFONT RAM 区间则直接从 kfont_bytes 读取
    if exe_bytes[:8] != b"PS-X EXE":
        raise ExeFontTableError("不是合法 PS-X EXE。")

    # 搜索所有指向 [base_ram_addr, base_ram_addr + len(kfont_bytes)) 的 ptr 引用？
    # 更稳妥：在调用方传入原始/已知引用偏移，或直接解析 kfont 尾部表
    raise NotImplementedError("请使用 read_font_table_at_refs() 进行精确反向核验。")


def read_font_table_at_refs(
    exe_bytes: bytes,
    kfont_bytes: bytes,
    ref_ptr_site: LuiAddiuSite,
    ref_wid_site: LuiAddiuSite,
    entry_count: int,
    base_ram_addr: int = DEFAULT_KFONT_RAM_ADDR,
) -> tuple[int, int, list[tuple[int, int]]]:
    """从指定 `lui+addiu` 指令反汇编读取目标表 VA，并读取全部 `(ram_ptr, width)` 项。"""
    _, _, text_addr, _ = struct.unpack_from("<IIII", exe_bytes, 0x10)

    def _decode_va(site: LuiAddiuSite) -> int:
        w1 = struct.unpack_from("<I", exe_bytes, site.lui_file_off)[0]
        w2 = struct.unpack_from("<I", exe_bytes, site.addiu_file_off)[0]
        if (w1 >> 26) != 0x0F or (w2 >> 26) != 0x09:
            raise ExeFontTableError(f"指令已被破坏：lui=0x{w1:08x}, addiu=0x{w2:08x}")
        return _combine_mips_hi_lo(w1 & 0xFFFF, w2 & 0xFFFF)

    ptr_va = _decode_va(ref_ptr_site)
    wid_va = _decode_va(ref_wid_site)
    if wid_va != ptr_va + 4:
        raise ExeFontTableError(f"ptr/width 引用地址不匹配：0x{ptr_va:08x} vs 0x{wid_va:08x}")

    if base_ram_addr <= ptr_va < base_ram_addr + len(kfont_bytes):
        tbl_off = ptr_va - base_ram_addr
        src = kfont_bytes
    else:
        tbl_off = ptr_va - text_addr + EXE_HEADER_SIZE
        src = exe_bytes

    if tbl_off < 0 or tbl_off + entry_count * 8 > len(src):
        raise ExeFontTableError(f"FontEntry 表越界：va=0x{ptr_va:08x}, count={entry_count}")

    entries = [
        struct.unpack_from("<II", src, tbl_off + i * 8) for i in range(entry_count)
    ]
    return ptr_va, wid_va, entries


def build_kfont_with_embedded_table(
    clut: bytes,
    orig_glyphs_by_sid: dict[int, tuple[bytes, int]],
    used_chars: list[str],
    zh_font_path: Path,
    max_sectors: int = 52,
    prefix_slot_count: int = 0xDC,
    keep_prefix_sids: set[int] | None = None,
    orig_entry_count: int = 798,
    base_ram_addr: int = DEFAULT_KFONT_RAM_ADDR,
    font_size: int = 14,
    pad_sector: int = 2048,
) -> tuple[bytes, bytes, dict[str, int], dict[str, object]]:
    """构建带严格扇区上限的中文 KFONT 压缩块与 `FontEntry[N]` 表。

    - 完整保留 `script_id` `0..prefix_slot_count-1` 区间（避开引擎 `0xBC/0xBD/0xBE` 等硬编码分支）；
    - 中文字符与标点按序分配在 `script_id >= prefix_slot_count`；
    - 四层压缩策略自动尝试至总体积（含尾嵌 `FontEntry` 表，若 `new_count > orig_entry_count`）`<= max_sectors` 扇区：
      1. `aa_full_prefix`：抗锯齿中文点阵 + 保留全部前缀字模；
      2. `crisp_full_prefix`：3 色锐利中文点阵 + 保留全部前缀字模；
      3. `crisp_dedup_kana`：3 色锐利中文点阵 + 未保留假名槽位复指空白字模；
      4. `drop_shadow_dedup_kana`：1-bit 锐利白字 + 右/下 1px 黑投影 + 未保留假名槽位复指空白字模。
    - 返回 `(kfont_blob, table_bytes, char_to_sid, stats)`。
    """
    blank_glyph = b"\x44" * GLYPH_BYTES
    keep_set = keep_prefix_sids if keep_prefix_sids is not None else set(range(prefix_slot_count))

    # 统一将去重字符保持确定顺序
    dedup_chars: list[str] = []
    seen_ch: set[str] = {"　"}
    for ch in used_chars:
        if ch == "\n" or ch in seen_ch:
            continue
        seen_ch.add(ch)
        dedup_chars.append(ch)

    total_entries = prefix_slot_count + len(dedup_chars)
    needs_embed = total_entries > orig_entry_count

    attempts = [
        ("aa_full_prefix", "aa", False),
        ("crisp_full_prefix", "crisp", False),
        ("crisp_dedup_kana", "crisp", True),
        ("drop_shadow_dedup_kana", "drop_shadow", True),
    ]
    best_stats: dict[str, object] = {}

    for mode, render_kind, dedup_kana in attempts:
        # 段 0：CLUT
        stream = bytearray(human_compress(clut))
        # 段 1：专用空白字模（供空白/被去重假名槽位共用）
        blank_off = len(stream)
        stream.extend(human_compress(blank_glyph))

        glyph_cache: dict[bytes, int] = {blank_glyph: blank_off}
        font_entries: list[tuple[int, int]] = []
        trimmed = 0

        for sid in range(prefix_slot_count):
            if dedup_kana and sid not in keep_set:
                font_entries.append((base_ram_addr + blank_off, 14))
                trimmed += 1
                continue
            g, wid = orig_glyphs_by_sid.get(sid, (blank_glyph, 14))
            if g in glyph_cache:
                off = glyph_cache[g]
            else:
                off = len(stream)
                stream.extend(human_compress(g))
                glyph_cache[g] = off
            font_entries.append((base_ram_addr + off, wid))

        # 确定全角空格对应的脚本 ID（优先沿用原空格，否则指向 blank）
        space_sid = 0x00
        for sid in range(prefix_slot_count):
            g, _ = orig_glyphs_by_sid.get(sid, (b"", 0))
            if g == blank_glyph:
                space_sid = sid
                break
        char_to_sid: dict[str, int] = {"　": space_sid}

        for i, ch in enumerate(dedup_chars):
            sid = prefix_slot_count + i
            if render_kind == "drop_shadow":
                g = render_cjk_glyph_4bpp_drop_shadow(ch, zh_font_path, font_size=font_size)
            else:
                g = render_cjk_glyph_4bpp(
                    ch, zh_font_path, font_size=font_size, crisp=(render_kind == "crisp")
                )
            if g in glyph_cache:
                off = glyph_cache[g]
            else:
                off = len(stream)
                stream.extend(human_compress(g))
                glyph_cache[g] = off
            wid = 14
            font_entries.append((base_ram_addr + off, wid))
            char_to_sid[ch] = sid

        # 打包 FontEntry 表
        tbl_buf = bytearray()
        for ram_ptr, wid in font_entries:
            tbl_buf.extend(struct.pack("<II", ram_ptr, wid))
        table_bytes = bytes(tbl_buf)

        # 计算总镜像字节与扇区
        lz_end = len(stream)
        bad_ops = check_bad_lz_opcodes(bytes(stream), stop_at_table_off=lz_end)
        if bad_ops != 0:
            raise ExeFontTableError(f"检测到 {bad_ops} 个 >=0xE0 非法 Human LZ 指令！")

        out = bytearray(stream)
        table_ram_off: int | None = None
        if needs_embed:
            # 补齐至少 1 字节 0xFF 避免解压误扫，并按 4 字节对齐
            out.append(0xFF)
            while len(out) % 4 != 0:
                out.append(0xFF)
            table_ram_off = len(out)
            out.extend(table_bytes)

        if pad_sector > 0 and len(out) % pad_sector != 0:
            out.extend(b"\x00" * (pad_sector - (len(out) % pad_sector)))

        sectors = len(out) // pad_sector if pad_sector > 0 else (len(out) + 2047) // 2048
        stats: dict[str, object] = {
            "mode": mode,
            "crisp": render_kind in ("crisp", "drop_shadow"),
            "render_kind": render_kind,
            "dedup_kana": dedup_kana,
            "trimmed_prefix_slots": trimmed,
            "unique_cjk_chars": len(dedup_chars),
            "unique_glyph_blobs": len(glyph_cache),
            "total_entries": total_entries,
            "orig_entry_count": orig_entry_count,
            "needs_embed": needs_embed,
            "lz_bytes": lz_end,
            "table_bytes": len(table_bytes),
            "table_ram_off": table_ram_off,
            "table_ram_va": (base_ram_addr + table_ram_off) if table_ram_off is not None else None,
            "total_bytes": len(out),
            "sectors": sectors,
            "max_sectors": max_sectors,
            "bad_lz_opcodes": bad_ops,
            "fits": sectors <= max_sectors,
        }
        best_stats = stats
        if sectors <= max_sectors:
            return bytes(out), table_bytes, char_to_sid, stats

    raise ExeFontTableError(
        f"中文字库（含{'尾嵌表' if needs_embed else '无尾嵌表'}）超出 RAM 安全上限："
        f"{best_stats['sectors']} > {max_sectors} 扇区 "
        f"（{best_stats['total_bytes']} B，含 {best_stats['unique_cjk_chars']} 个独立字符，"
        f"表={best_stats['table_bytes']} B），请收敛单次罕见字后重试。"
    )


def _patch_lui_addiu_pair(buf: bytearray, site: LuiAddiuSite, new_va: int) -> None:
    hi, lo = _split_mips_hi_lo(new_va)
    w1 = struct.unpack_from("<I", buf, site.lui_file_off)[0]
    w2 = struct.unpack_from("<I", buf, site.addiu_file_off)[0]
    if (w1 >> 26) != 0x0F or (w2 >> 26) != 0x09:
        raise ExeFontTableError(
            f"目标地址不是 lui/addiu 指令对：@0x{site.lui_va:08x}/0x{site.addiu_va:08x}"
        )
    new_w1 = (w1 & 0xFFFF0000) | hi
    new_w2 = (w2 & 0xFFFF0000) | lo
    struct.pack_into("<I", buf, site.lui_file_off, new_w1)
    struct.pack_into("<I", buf, site.addiu_file_off, new_w2)


def patch_exe_font_table(
    exe_bytes: bytes,
    table_info: ExeFontTableInfo,
    table_bytes: bytes,
    new_table_ram_va: int | None,
) -> bytes:
    """将更新后的 `FontEntry` 表同步至 PS-X EXE（原地覆写或重定向至 KFONT 尾嵌表）。"""
    out = bytearray(exe_bytes)
    new_count = len(table_bytes) // 8
    if new_table_ram_va is None:
        # 模式 A：原地覆写活跃表与死副本（零指令改动）
        if new_count > table_info.entry_count:
            raise ExeFontTableError(
                f"模式 A 越界：new_count={new_count} > orig_entries={table_info.entry_count}"
            )
        off = table_info.active_table_file_off
        out[off : off + len(table_bytes)] = table_bytes
        for dead_off in table_info.dead_table_file_offs:
            if dead_off + len(table_bytes) <= len(out):
                out[dead_off : dead_off + len(table_bytes)] = table_bytes
    else:
        # 模式 B：仅修改紧邻 lui+addiu（探索篇 3 对 / 究明篇 4 对）指向 KFONT 尾部嵌表
        for site in table_info.refs_ptr:
            _patch_lui_addiu_pair(out, site, new_table_ram_va)
        for site in table_info.refs_wid:
            _patch_lui_addiu_pair(out, site, new_table_ram_va + 4)

    if len(out) != len(exe_bytes):
        raise ExeFontTableError("EXE 文件长度发生意外变化！")
    return bytes(out)
