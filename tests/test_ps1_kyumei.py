"""《究明篇》PS1 适配器新增能力测试（352B CLUT、exe_font_table 原地/尾嵌补丁与往返校验）。"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from duskport.engines.ps1.exe_font_table import (
    DEFAULT_KFONT_RAM_ADDR,
    DEFAULT_SCRIPT_RAM_ADDR,
    EXE_HEADER_SIZE,
    ExeFontTableError,
    build_kfont_with_embedded_table,
    check_bad_lz_opcodes,
    parse_exe_font_table,
    patch_exe_font_table,
    patch_exe_script_pointer_tables,
    read_font_table_at_refs,
    scan_compressed_segment_offsets,
    verify_exe_script_pointer_tables,
)
from duskport.engines.ps1.human_lz import human_compress_all, human_decompress
from duskport.engines.ps1.kfont import (
    GLYPH_BYTES,
    export_sheet_png,
    load_kfont_chunk,
    render_cjk_glyph_4bpp_drop_shadow,
    render_cjk_glyph_4bpp_mono,
    save_kfont_chunk,
)
from duskport.engines.ps1.twilight_script import (
    TWILIGHT_EXPLORATION_CHAPTERS,
    TWILIGHT_KYUMEI_CHAPTERS,
)


def _make_lui(rt: int, hi: int) -> int:
    return (0x0F << 26) | (rt << 16) | (hi & 0xFFFF)


def _make_addiu(rt: int, rs: int, lo: int) -> int:
    return (0x09 << 26) | (rs << 21) | (rt << 16) | (lo & 0xFFFF)


def _make_synthetic_exe_and_kfont(
    entry_count: int = 16,
    text_addr: int = 0x80035000,
    tbl_va: int = 0x80038000,
) -> tuple[bytes, bytes, list[bytes]]:
    clut = b"\x00\x7C" * 176  # 352B CLUT (11 条调色板)
    glyphs = [bytes([(i * 17) & 0xFF]) * GLYPH_BYTES for i in range(entry_count + 4)]
    segs = [clut, *glyphs]

    # 精确计算各段压缩起始偏移
    from duskport.engines.ps1.human_lz import human_compress

    stream = bytearray()
    seg_offs: list[int] = []
    for s in segs:
        seg_offs.append(len(stream))
        stream.extend(human_compress(s))
    kfont_bytes = bytes(stream)

    exe = bytearray(0x4000)
    exe[0:8] = b"PS-X EXE"
    struct.pack_into("<IIII", exe, 0x10, text_addr, 0, text_addr, len(exe) - EXE_HEADER_SIZE)

    # 写入 1 处 ptr 引用 + 3 处 width 引用（紧邻 lui+addiu）
    lo0 = tbl_va & 0xFFFF
    hi0 = ((tbl_va >> 16) + (1 if lo0 & 0x8000 else 0)) & 0xFFFF
    lo4 = (tbl_va + 4) & 0xFFFF
    hi4 = (((tbl_va + 4) >> 16) + (1 if lo4 & 0x8000 else 0)) & 0xFFFF

    code_off = EXE_HEADER_SIZE
    # ptr ref @ 0x80035000
    struct.pack_into("<II", exe, code_off, _make_lui(1, hi0), _make_addiu(1, 1, lo0))
    # 3 width refs @ 0x80035010, 0x80035020, 0x80035030
    for k in range(3):
        struct.pack_into("<II", exe, code_off + 16 * (k + 1), _make_lui(2, hi4), _make_addiu(2, 2, lo4))

    # 写入活跃 FontEntry 表（entry 0 指向 seg 4）
    tbl_file_off = tbl_va - text_addr + EXE_HEADER_SIZE
    for i in range(entry_count):
        seg_idx = 4 + (i % (len(glyphs) - 3))
        struct.pack_into("<II", exe, tbl_file_off + i * 8, DEFAULT_KFONT_RAM_ADDR + seg_offs[seg_idx], 14)

    return bytes(exe), kfont_bytes, glyphs


def test_kfont_352b_clut_roundtrip(tmp_path: Path) -> None:
    clut_352 = b"\xFF\x7F" * 16 + b"\x00\x00" * 160
    assert len(clut_352) == 352
    glyphs = [b"\x44" * GLYPH_BYTES, b"\x00\x11" * (GLYPH_BYTES // 2)]
    chunk_in = tmp_path / "kfont_352.bin"
    chunk_in.write_bytes(human_compress_all([clut_352, *glyphs], pad_sector=2048))

    bank = load_kfont_chunk(chunk_in)
    assert len(bank.clut) == 352
    assert bank.clut == clut_352
    assert len(bank.glyphs) == 2

    out_png = tmp_path / "sheet.png"
    export_sheet_png(bank, out_png, cols=4, scale=2)
    assert out_png.is_file() and out_png.stat().st_size > 0

    chunk_out = tmp_path / "kfont_352_out.bin"
    save_kfont_chunk(bank, chunk_out)
    bank2 = load_kfont_chunk(chunk_out)
    assert bank2.clut == clut_352
    assert bank2.glyphs == glyphs


def test_parse_and_patch_exe_font_table_inplace_and_embed() -> None:
    exe_bytes, kfont_bytes, glyphs = _make_synthetic_exe_and_kfont(
        entry_count=16, tbl_va=0x80038000
    )
    info = parse_exe_font_table(exe_bytes, kfont_bytes)
    assert info.entry_count == 16
    assert info.active_table_va == 0x80038000
    assert len(info.refs_ptr) == 1
    assert len(info.refs_wid) == 3

    # 模式 A：原地覆写（new_count <= orig_entries）
    fake_tbl = struct.pack("<II", DEFAULT_KFONT_RAM_ADDR + 0x123, 12) * 10
    patched_a = patch_exe_font_table(exe_bytes, info, fake_tbl, new_table_ram_va=None)
    assert len(patched_a) == len(exe_bytes)
    pva, wva, ents = read_font_table_at_refs(
        patched_a, kfont_bytes, info.refs_ptr[0], info.refs_wid[0], 10
    )
    assert pva == 0x80038000 and wva == 0x80038004
    assert ents[0] == (DEFAULT_KFONT_RAM_ADDR + 0x123, 12)

    # 模式 B：尾嵌表 + 跨 0x8000 有符号进位地址验证
    embed_va = DEFAULT_KFONT_RAM_ADDR + 0x18104  # lo=0x2304 (test also >= 0x8000 below)
    hi_va = 0x8001A200 + 0xE000  # 0x80028200 -> lo=0x8200 (tests MIPS sign-extension!)
    embed_kfont = bytearray(0xE000)
    big_tbl = struct.pack("<II", DEFAULT_KFONT_RAM_ADDR + 0x55, 14) * 24
    embed_kfont.extend(big_tbl)
    patched_b = patch_exe_font_table(exe_bytes, info, big_tbl, new_table_ram_va=hi_va)
    assert len(patched_b) == len(exe_bytes)
    pva_b, wva_b, ents_b = read_font_table_at_refs(
        patched_b, bytes(embed_kfont), info.refs_ptr[0], info.refs_wid[0], 24
    )
    assert pva_b == hi_va and wva_b == hi_va + 4
    assert len(ents_b) == 24 and ents_b[23] == (DEFAULT_KFONT_RAM_ADDR + 0x55, 14)

    # 模式 A 越界必须抛错
    with pytest.raises(ExeFontTableError):
        patch_exe_font_table(exe_bytes, info, big_tbl, new_table_ram_va=None)


def test_build_kfont_with_embedded_table_roundtrip_and_zero_bad_ops() -> None:
    zh_font = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not zh_font.is_file():
        pytest.skip("本机无 msyh.ttc 字体")

    clut = b"\x00\x00" * 176
    orig = {i: (b"\x44" * GLYPH_BYTES, 14) for i in range(10)}
    chars = list("黄昏症候群究明篇测试文字")
    blob, tbl_bytes, ch2sid, stats = build_kfont_with_embedded_table(
        clut=clut,
        orig_glyphs_by_sid=orig,
        used_chars=chars,
        zh_font_path=zh_font,
        max_sectors=52,
        prefix_slot_count=10,
        keep_prefix_sids={0, 1, 2},
        orig_entry_count=12,  # 触发尾嵌模式 B
    )
    assert stats["needs_embed"] is True
    assert stats["bad_lz_opcodes"] == 0
    assert stats["sectors"] <= 52
    assert check_bad_lz_opcodes(blob, stop_at_table_off=int(stats["lz_bytes"])) == 0

    # 从尾嵌表反向逐字解压校验每个字形为 128B
    tbl_off = int(stats["table_ram_off"])
    for ch in chars:
        sid = ch2sid[ch]
        ptr, wid = struct.unpack_from("<II", blob, tbl_off + sid * 8)
        assert wid == 14
        g, _ = human_decompress(blob, ptr - DEFAULT_KFONT_RAM_ADDR)
        assert len(g) == GLYPH_BYTES


def test_kyumei_chapters_constant_complete() -> None:
    expected_limits = {
        "cap5": 45,
        "cap6": 43,
        "cap7": 45,
        "cap8": 41,
        "cap9": 45,
        "capa": 40,
        "caph": 19,
    }
    assert set(TWILIGHT_KYUMEI_CHAPTERS.keys()) == set(expected_limits.keys())
    for ch, limit in expected_limits.items():
        assert TWILIGHT_KYUMEI_CHAPTERS[ch]["max_sectors"] == limit
    total_scripts = sum(len(v["scripts"]) for v in TWILIGHT_KYUMEI_CHAPTERS.values())
    assert total_scripts == 13


def test_exploration_chapters_constant_complete() -> None:
    assert set(TWILIGHT_EXPLORATION_CHAPTERS.keys()) == {"cap0", "cap1", "cap2", "cap3", "cap4", "capx"}
    for info in TWILIGHT_EXPLORATION_CHAPTERS.values():
        assert {"exe", "kfont_slot", "max_sectors", "cdb", "scripts"}.issubset(info.keys())
        assert info["max_sectors"] == 45
    total_scripts = sum(len(v["scripts"]) for v in TWILIGHT_EXPLORATION_CHAPTERS.values())
    assert total_scripts == 10


def test_parse_and_patch_exe_font_table_exploration_3refs() -> None:
    from duskport.engines.ps1.human_lz import human_compress

    clut_512 = b"\x00\x7C" * 256  # 512B CLUT (探索篇 16 条调色板)
    entry_count = 16
    glyphs = [bytes([(i * 19) & 0xFF]) * GLYPH_BYTES for i in range(entry_count + 4)]
    stream = bytearray()
    seg_offs: list[int] = []
    for s in [clut_512, *glyphs]:
        seg_offs.append(len(stream))
        stream.extend(human_compress(s))
    kfont_bytes = bytes(stream)

    text_addr = 0x80035000
    tbl_va = 0x80038000
    exe = bytearray(0x4000)
    exe[0:8] = b"PS-X EXE"
    struct.pack_into("<IIII", exe, 0x10, text_addr, 0, text_addr, len(exe) - EXE_HEADER_SIZE)

    # 探索篇风格：1 ptr + 2 width = 3 对紧邻 lui+addiu
    lo0 = tbl_va & 0xFFFF
    hi0 = ((tbl_va >> 16) + (1 if lo0 & 0x8000 else 0)) & 0xFFFF
    lo4 = (tbl_va + 4) & 0xFFFF
    hi4 = (((tbl_va + 4) >> 16) + (1 if lo4 & 0x8000 else 0)) & 0xFFFF
    code_off = EXE_HEADER_SIZE
    struct.pack_into("<II", exe, code_off, _make_lui(1, hi0), _make_addiu(1, 1, lo0))
    for k in range(2):
        struct.pack_into("<II", exe, code_off + 16 * (k + 1), _make_lui(2, hi4), _make_addiu(2, 2, lo4))

    tbl_file_off = tbl_va - text_addr + EXE_HEADER_SIZE
    for i in range(entry_count):
        seg_idx = 4 + (i % (len(glyphs) - 3))
        struct.pack_into("<II", exe, tbl_file_off + i * 8, DEFAULT_KFONT_RAM_ADDR + seg_offs[seg_idx], 14)

    info = parse_exe_font_table(bytes(exe), kfont_bytes)
    assert info.entry_count == entry_count
    assert len(info.refs_ptr) == 1
    assert len(info.refs_wid) == 2

    # 模式 B 尾嵌补丁：校验 3 对引用全部能读回尾嵌表
    embed_va = DEFAULT_KFONT_RAM_ADDR + 0xE200  # lo=0x8400 触发有符号进位
    embed_kfont = bytearray(0xE200)
    big_tbl = struct.pack("<II", DEFAULT_KFONT_RAM_ADDR + 0x88, 14) * 28
    embed_kfont.extend(big_tbl)
    patched = patch_exe_font_table(bytes(exe), info, big_tbl, new_table_ram_va=embed_va)
    assert len(patched) == len(exe)
    for wid_site in info.refs_wid:
        pva, wva, ents = read_font_table_at_refs(
            patched, bytes(embed_kfont), info.refs_ptr[0], wid_site, 28
        )
        assert pva == embed_va and wva == embed_va + 4
        assert len(ents) == 28 and ents[27] == (DEFAULT_KFONT_RAM_ADDR + 0x88, 14)


def test_drop_shadow_glyph_renderer_and_tier4_fallback() -> None:
    zh_font = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not zh_font.is_file():
        pytest.skip("本机无 msyh.ttc 字体")

    g = render_cjk_glyph_4bpp_drop_shadow("黄", zh_font, font_size=14)
    assert len(g) == GLYPH_BYTES
    vals = {b & 0x0F for b in g} | {(b >> 4) & 0x0F for b in g}
    # 仅含前景(0)、投影(6)与透明背景(4)
    assert vals.issubset({0, 4, 6})
    assert 0 in vals and 6 in vals


def test_mono_glyph_renderer_and_6tier_fallback() -> None:
    zh_font = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not zh_font.is_file():
        pytest.skip("本机无 msyh.ttc 字体")

    g = render_cjk_glyph_4bpp_mono("黄", zh_font, font_size=12)
    assert len(g) == GLYPH_BYTES
    vals = {b & 0x0F for b in g} | {(b >> 4) & 0x0F for b in g}
    assert vals == {0, 4}

    clut = b"\x00\x00" * 176
    orig = {i: (b"\x44" * GLYPH_BYTES, 14) for i in range(6)}
    blob, _tbl, ch2sid, stats = build_kfont_with_embedded_table(
        clut=clut,
        orig_glyphs_by_sid=orig,
        used_chars=list("黄昏症候群测试"),
        zh_font_path=zh_font,
        max_sectors=45,
        prefix_slot_count=6,
        keep_prefix_sids={0, 1},
        orig_entry_count=20,
    )
    assert stats["fits"] is True
    assert stats["sectors"] <= 45
    assert ch2sid["黄"] == 6
    assert check_bad_lz_opcodes(blob, stop_at_table_off=int(stats["lz_bytes"])) == 0


def test_patch_and_verify_exe_script_pointer_tables_cross_chunk() -> None:
    # 构造两个合成剧本块 A（8 段）与 B（7 段），使用不同字节模式确保压缩偏移互不相同
    segs_a_orig = [bytes((j * 37 + i * 13) & 0xFF for j in range(11 + i * 4)) for i in range(8)]
    segs_b_orig = [bytes((j * 53 + i * 29 + 7) & 0xFF for j in range(15 + i * 6)) for i in range(7)]
    # 重编后各段长度变化导致所有压缩偏移漂移
    segs_a_new = [bytes((j * 41 + i * 17) & 0xFF for j in range(19 + i * 5)) for i in range(8)]
    segs_b_new = [bytes((j * 59 + i * 31 + 3) & 0xFF for j in range(12 + i * 8)) for i in range(7)]

    blob_a_orig = human_compress_all(segs_a_orig, pad_sector=2048)
    blob_b_orig = human_compress_all(segs_b_orig, pad_sector=2048)
    blob_a_new = human_compress_all(segs_a_new, pad_sector=2048)
    blob_b_new = human_compress_all(segs_b_new, pad_sector=2048)

    offs_a_orig = scan_compressed_segment_offsets(blob_a_orig)
    offs_b_orig = scan_compressed_segment_offsets(blob_b_orig)
    offs_a_new = scan_compressed_segment_offsets(blob_a_new)
    offs_b_new = scan_compressed_segment_offsets(blob_b_new)

    exe = bytearray(0x2000)
    exe[0:8] = b"PS-X EXE"
    struct.pack_into("<IIII", exe, 0x10, 0x80035000, 0, 0x80035000, len(exe) - EXE_HEADER_SIZE)

    # 子表 A：A[0..5]；紧随其后的子表 B：B[0..5], A[6], A[7], B[6]（测试跨表与乱序映射）
    table_off = 0x1000
    pos = table_off
    expected_cb_flags: list[tuple[int, int]] = []
    entries_plan: list[tuple[str, int, int, int]] = []
    for i in range(6):
        entries_plan.append(("A", i, 0x80050000 + i * 4, 0x1D1 + i))
    for i in range(6):
        entries_plan.append(("B", i, 0x80060000 + i * 4, 0x2D1 + i))
    # 跨块引用 A 的第 6/7 段（其原偏移与 B 不同）
    entries_plan.append(("A", 6, 0x80051000, 0x3D1))
    entries_plan.append(("A", 7, 0x80051004, 0x3D2))
    entries_plan.append(("B", 6, 0x80061000, 0x3D3))

    for lbl, seg_i, cb, fl in entries_plan:
        orig_o = offs_a_orig[seg_i] if lbl == "A" else offs_b_orig[seg_i]
        struct.pack_into("<III", exe, pos, DEFAULT_SCRIPT_RAM_ADDR + orig_o, cb, fl)
        expected_cb_flags.append((cb, fl))
        pos += 12
    struct.pack_into("<III", exe, pos, 0xFFFFFFFF, 0, 0)

    patched, rep = patch_exe_script_pointer_tables(
        bytes(exe),
        [("A", offs_a_orig, offs_a_new), ("B", offs_b_orig, offs_b_new)],
    )
    assert len(patched) == len(exe)
    assert rep["total_patched_entries"] == len(entries_plan)
    assert rep["hits_by_label"] == {"A": 8, "B": 7}

    # 校验 callback_va 与 flags 逐字节无改动，且所有新指针指向新剧本块合法段起点
    for idx, (cb, fl) in enumerate(expected_cb_flags):
        _p, actual_cb, actual_fl = struct.unpack_from("<III", patched, table_off + idx * 12)
        assert (actual_cb, actual_fl) == (cb, fl)
    verified = verify_exe_script_pointer_tables(
        patched, {"A": blob_a_new, "B": blob_b_new}, rep["sites"]
    )
    assert verified == len(entries_plan)
