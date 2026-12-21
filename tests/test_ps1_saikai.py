"""《黄昏症候群 再会篇》（Spike SLPS_028.50）核心模块单元测试。"""

from __future__ import annotations

import random
import struct
from pathlib import Path

import pytest

from duskport.engines.ps1.adapter import PS1Adapter
from duskport.engines.ps1.saikai_container import (
    SAIKAI_EXE_HEADER_SIZE,
    SAIKAI_EXE_TEXT_ADDR,
    SaikaiEntry,
    is_pack_tim,
    parse_exe_container_table,
    patch_exe_container_table,
    repack_pack_tim,
    repack_saikai_container,
    unpack_pack_tim,
    unpack_saikai_container,
)
from duskport.engines.ps1.saikai_font import (
    SAIKAI_FONT_HEADER_BYTES,
    SAIKAI_GLYPH_BYTES,
    SaikaiFontBank,
    build_saikai_chinese_font,
    export_saikai_font_sheet,
    load_saikai_font,
    save_saikai_font,
)
from duskport.engines.ps1.saikai_script import (
    SAIKAI_CHAPTER_TABLE_VAS,
    SaikaiScriptError,
    decode_saikai_messages,
    extract_all_saikai_ir,
    parse_saikai_chapter_groups,
    rebuild_saikai_script,
)
from duskport.engines.ps1.spike_hlz import (
    hlz_compress,
    hlz_decompress,
    is_spike_hlz,
)
from duskport.engines.ps1.tim import (
    parse_tim,
    ps1_bgr555_to_rgba,
    replace_tim_pixels_from_pil,
    rgba_to_ps1_bgr555,
    serialize_tim,
    tim_to_pil,
)
from duskport.models import DuskIRLine


def _make_tim(width_words: int = 8, height: int = 8, bpp_flag: int = 8) -> bytes:
    """构造最小合法 PS1 `.TIM` 图像（默认 4bpp + CLUT）。"""
    header = struct.pack("<II", 0x10, bpp_flag)
    clut = b""
    if bpp_flag & 0x08:
        clut_entries = 16 if (bpp_flag & 0x07) == 0 else 256
        clut_data = struct.pack(f"<{clut_entries}H", *[(i * 1025) & 0x7FFF for i in range(clut_entries)])
        clut_bnum = 12 + len(clut_data)
        clut = struct.pack("<IHHHH", clut_bnum, 0, 480, clut_entries, 1) + clut_data
    img_data = bytes(((i * 37) ^ (i >> 3)) & 0xFF for i in range(width_words * 2 * height))
    img_bnum = 12 + len(img_data)
    img = struct.pack("<IHHHH", img_bnum, 320, 0, width_words, height) + img_data
    return header + clut + img


def _make_synthetic_saikai_exe(
    table_va: int = 0x80067540,
    syn_entries: list[tuple[int, int]] | None = None,
    group0_ids: tuple[int, int, int, int] = (0, 1, 2, 3),
) -> bytes:
    exe = bytearray(0x70000)
    exe[0:8] = b"PS-X EXE"
    struct.pack_into("<IIII", exe, 0x10, 0x80063380, 0, SAIKAI_EXE_TEXT_ADDR, len(exe) - SAIKAI_EXE_HEADER_SIZE)

    # 写入第 0 章的 4 张 uint16 映射表（其余章保持 0）
    for key, val in zip(("font_data", "font_sjis", "msg_data", "msg_ofs"), group0_ids):
        off = SAIKAI_CHAPTER_TABLE_VAS[key] - SAIKAI_EXE_TEXT_ADDR + SAIKAI_EXE_HEADER_SIZE
        struct.pack_into("<H", exe, off, val)

    if syn_entries is not None:
        toff = table_va - SAIKAI_EXE_TEXT_ADDR + SAIKAI_EXE_HEADER_SIZE
        for i, (boff, bsz) in enumerate(syn_entries):
            struct.pack_into("<II", exe, toff + i * 8, boff, bsz)
    return bytes(exe)


def test_spike_hlz_compress_decompress_roundtrip() -> None:
    rng = random.Random(20261221)
    samples = [
        b"",
        b"A",
        b"AB",
        b"ABC",
        b"\x00" * 100,
        b"TWILIGHT" * 80,
        bytes(rng.getrandbits(8) for _ in range(512)),
        (bytes(range(256)) * 24) + b"\x00" * 200 + bytes(rng.getrandbits(8) for _ in range(400)),
        # 边界：触发 3..18 匹配与跨 4KB 环形窗回绕
        bytes((i * 7) % 13 for i in range(6000)),
    ]
    for raw in samples:
        comp = hlz_compress(raw)
        if raw:
            assert is_spike_hlz(comp)
        dec = hlz_decompress(comp)
        assert dec == raw
    # 高度重复数据应有明显压缩效果
    rep = b"SPIKE_SAIKAI_HLZ_" * 200
    assert len(hlz_compress(rep)) < len(rep) // 4


def test_saikai_container_parse_inplace_and_repack_sync(tmp_path: Path) -> None:
    e0 = b"HEAD" * 50  # 200B -> 1 sector
    e1 = b"DATA" * 300  # 1200B -> 1 sector
    e2 = b"TAIL" * 600  # 2400B -> 2 sectors
    container_bytes = (
        e0.ljust(2048, b"\x00")
        + e1.ljust(2048, b"\x00")
        + e2.ljust(4096, b"\x00")
    )
    table_va = 0x80067540
    exe = _make_synthetic_saikai_exe(
        table_va=table_va,
        syn_entries=[(0, len(e0)), (2048, len(e1)), (4096, len(e2))],
    )

    cpath = tmp_path / "SYN.BIN"
    cpath.write_bytes(container_bytes)
    entries = parse_exe_container_table(
        exe, "SYN", container_size=len(container_bytes), entry_count_override=3, table_va_override=table_va
    )
    assert len(entries) == 3 and entries[2].sector_count == 2

    unpacked = tmp_path / "unpacked"
    unpack_saikai_container(cpath, entries, unpacked, "SYN", table_va=table_va)

    # 1. 原盘无损原地回封（零 EXE 改动）
    out_inplace = tmp_path / "syn_inplace.bin"
    new_ents, patched_exe, stats = repack_saikai_container(unpacked, out_inplace, exe_bytes=exe, prefer_inplace=True)
    assert stats["mode"] == "inplace"
    assert stats["table_changed"] is False
    assert out_inplace.read_bytes() == container_bytes
    assert patched_exe == exe

    # 2. 扩容 e1 至 2 扇区 -> 自动切换顺序重排 + 同步更新 EXE 索引表
    big_e1 = b"BIG!" * 800  # 3200B -> 2 sectors
    (unpacked / "entry_0001.bin").write_bytes(big_e1)
    out_seq = tmp_path / "syn_seq.bin"
    seq_ents, patched_exe2, stats2 = repack_saikai_container(unpacked, out_seq, exe_bytes=exe, prefer_inplace=True)
    assert stats2["mode"] == "sequential_repack"
    assert stats2["table_changed"] is True
    assert patched_exe2 is not None and len(patched_exe2) == len(exe)
    assert seq_ents[2].byte_offset == 6144  # 1 + 2 = 3 sectors

    # 从同步后的 EXE 重新读取校验
    re_ents = parse_exe_container_table(
        patched_exe2,
        "SYN",
        container_size=out_seq.stat().st_size,
        entry_count_override=3,
        table_va_override=table_va,
    )
    re_raw = out_seq.read_bytes()
    assert re_raw[re_ents[1].byte_offset : re_ents[1].byte_offset + re_ents[1].byte_size] == big_e1
    assert re_raw[re_ents[2].byte_offset : re_ents[2].byte_offset + re_ents[2].byte_size] == e2


def test_pack_tim_unpack_and_repack_roundtrip() -> None:
    tims = [_make_tim(8, 8, 8), _make_tim(16, 12, 9), _make_tim(4, 4, 0)]
    packed = repack_pack_tim(tims)
    assert is_pack_tim(packed)
    unpacked = unpack_pack_tim(packed)
    assert unpacked == tims
    # 再次打包应完全一致（确定性 HLZ 压缩）
    assert repack_pack_tim(unpacked) == packed


def test_saikai_font_roundtrip_and_chinese_build(tmp_path: Path) -> None:
    hdr = bytes((i * 13) & 0xFF for i in range(SAIKAI_FONT_HEADER_BYTES))
    chars = ["ア", "ヤ", "：", "ね", "～", "、"]
    sjis = b"".join(c.encode("cp932") for c in chars)
    glyphs = [bytes([(idx * 17 + j) & 0xFF for j in range(SAIKAI_GLYPH_BYTES)]) for idx in range(len(chars))]
    bank = SaikaiFontBank(header_2048=hdr, glyphs=glyphs, sjis_bytes=sjis, chars=chars)
    fd_bytes, fs_bytes = save_saikai_font(bank, pad_sector=2048)
    assert len(fd_bytes) % 2048 == 0

    bank2 = load_saikai_font(fd_bytes, fs_bytes)
    assert bank2.header_2048 == hdr
    assert bank2.glyphs == glyphs
    assert bank2.chars == chars

    sheet = tmp_path / "font_sheet.png"
    export_saikai_font_sheet(bank2, sheet, cols=4, scale=2)
    assert sheet.is_file() and sheet.stat().st_size > 0

    zh_font = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not zh_font.is_file():
        pytest.skip("本机无 msyh.ttc 字体")
    zh_chars = list("绫波优里黄昏症候群再会篇：　")
    zh_fd, zh_fs, ch2w, stats = build_saikai_chinese_font(
        orig_header_2048=hdr,
        used_chars=zh_chars,
        zh_font_path=zh_font,
        font_size=14,
        preserve_orig_bank=bank2,
    )
    assert zh_fd[:SAIKAI_FONT_HEADER_BYTES] == hdr
    assert len(zh_fs) == int(stats["unique_chars"]) * 2
    assert stats["blank_nonspace_chars"] == []
    assert all((w % 2 == 0 and 0 <= w < 0xF000) for w in ch2w.values())


def test_saikai_script_non_monotonic_roundtrip_and_chinese_rebuild() -> None:
    chars = ["ア", "ヤ", "：", "ね", "～", "、", "ユ", "ウ", "リ"]
    # 物理布局：msg1 在 offset 0，msg0 在 offset 7（制造非单调 MSG_OFS_DATA）
    # msg1: [F100]ユウリ：[F000]ね[FFFF]
    msg1_words = [0xF100, 12, 14, 16, 4, 0xF000, 6, 0xFFFF]
    # msg0: [F100]アヤ：[F000][F203]ね～、[F30E][FFFF]
    msg0_words = [0xF100, 0, 2, 4, 0xF000, 0xF203, 6, 8, 10, 0xF30E, 0xFFFF]
    orig_md = struct.pack(f"<{len(msg1_words) + len(msg0_words)}H", *(msg1_words + msg0_words))
    orig_mo = struct.pack("<2H", len(msg1_words), 0)

    decoded = decode_saikai_messages(orig_md, orig_mo, chars)
    assert decoded[0]["speaker"] == "アヤ"
    assert decoded[0]["text"] == "[ctrl:F100]アヤ：[nl][ctrl:F203]ね～、[ctrl:F30E]"
    assert decoded[1]["speaker"] == "ユウリ"

    # 1. 原版物理顺序无损往返
    ch2w_jp = {c: i * 2 for i, c in enumerate(chars)}
    rt_md, rt_mo, replaced0 = rebuild_saikai_script(orig_md, orig_mo, [], ch2w_jp, preserve_physical_order=True)
    assert replaced0 == 0
    assert rt_md == orig_md
    assert rt_mo == orig_mo

    # 2. 中文重编往返
    zh_chars = list("绫：呐～、优里你好")
    ch2w_zh = {c: i * 2 for i, c in enumerate(zh_chars)}
    lines = [
        DuskIRLine(
            id="g0:m0000",
            file="syndrome:group_00",
            line_no=1,
            src=str(decoded[0]["text"]),
            dst="[ctrl:F100]绫：[nl][ctrl:F203]呐～、[ctrl:F30E]",
            meta={"msg_idx": 0},
        ),
        DuskIRLine(
            id="g0:m0001",
            file="syndrome:group_00",
            line_no=2,
            src=str(decoded[1]["text"]),
            dst="[ctrl:F100]优里：[nl]你好",
            meta={"msg_idx": 1},
        ),
    ]
    new_md, new_mo, replaced = rebuild_saikai_script(orig_md, orig_mo, lines, ch2w_zh, preserve_physical_order=True)
    assert replaced == 2
    dec2 = decode_saikai_messages(new_md, new_mo, zh_chars)
    assert dec2[0]["text"] == lines[0].dst
    assert dec2[1]["text"] == lines[1].dst

    # 3. 超过 uint16 偏移上限必须显式抛错
    huge_text = "你" * 70000
    huge_line = DuskIRLine(id="g0:m0000", file="syndrome:group_00", line_no=1, src="x", dst=huge_text, meta={"msg_idx": 0})
    with pytest.raises(SaikaiScriptError):
        rebuild_saikai_script(orig_md, orig_mo, [huge_line, lines[1]], ch2w_zh, preserve_physical_order=False)


def test_ps1_adapter_spike_extract_ir_route(tmp_path: Path) -> None:
    chars = ["ア", "："]
    sjis = b"".join(c.encode("cp932") for c in chars)
    fd = (b"\x00" * SAIKAI_FONT_HEADER_BYTES + b"\x11" * (SAIKAI_GLYPH_BYTES * len(chars))).ljust(4096, b"\x00")
    md = struct.pack("<5H", 0xF100, 0, 2, 0xF000, 0xFFFF)
    mo = struct.pack("<1H", 0)
    syn_buf = fd.ljust(4096, b"\x00") + sjis.ljust(2048, b"\x00") + md.ljust(2048, b"\x00") + mo.ljust(2048, b"\x00")
    exe = _make_synthetic_saikai_exe(
        table_va=0x80067540,
        syn_entries=[(0, len(fd)), (4096, len(sjis)), (6144, len(md)), (8192, len(mo))],
        group0_ids=(0, 1, 2, 3),
    )

    iso_dir = tmp_path / "unpacked" / "iso"
    iso_dir.mkdir(parents=True)
    (iso_dir / "SLPS_028.50").write_bytes(exe)
    (iso_dir / "SYNDROME").write_bytes(syn_buf)

    groups = parse_saikai_chapter_groups(exe)
    assert len(groups) == 1
    adapter = PS1Adapter()
    ir = adapter.extract_ir(tmp_path / "unpacked")
    assert len(ir) == 1
    assert ir[0].speaker == "ア"
    assert ir[0].src == "[ctrl:F100]ア：[nl]"


def test_tim_parse_serialize_and_pil_roundtrip() -> None:
    from PIL import Image

    # 1. 4bpp + CLUT：验证低 4 位左像素、高 4 位右像素与透明/纯黑区分
    clut_vals = [0x0000, 0x8000, 0x001F, 0x03E0] + [0x7FFF] * 12
    clut_data = struct.pack("<16H", *clut_vals)
    clut = struct.pack("<IHHHH", 12 + len(clut_data), 0, 480, 16, 1) + clut_data
    # 4x2 像素：vram_w=1 (2 bytes/row)
    # row0: [0(trans), 1(opaque black)], [2(red), 3(green)]
    # row1: [3(green), 2(red)], [1(opaque black), 0(trans)]
    img_data = bytes([0x10, 0x32, 0x23, 0x01])
    img_blk = struct.pack("<IHHHH", 12 + len(img_data), 320, 0, 1, 2) + img_data
    raw_4bpp = struct.pack("<II", 0x10, 0x08) + clut + img_blk

    parsed4 = parse_tim(raw_4bpp)
    assert (parsed4.width_px, parsed4.height, parsed4.bpp) == (4, 2, 4)
    assert serialize_tim(parsed4) == raw_4bpp
    pil4 = tim_to_pil(parsed4)
    assert pil4.getpixel((0, 0)) == (0, 0, 0, 0)
    assert pil4.getpixel((1, 0)) == (0, 0, 0, 255)
    assert pil4.getpixel((2, 0)) == (255, 0, 0, 255)
    assert pil4.getpixel((3, 0)) == (0, 255, 0, 255)
    rebuilt4 = replace_tim_pixels_from_pil(parsed4, pil4, preserve_clut=True)
    assert serialize_tim(rebuilt4) == raw_4bpp

    # 2. 8bpp + CLUT 无损往返
    clut8_vals = [0x0000, 0x8000, 0x7C00, 0x03FF] + [((i * 123) & 0x7FFF) | 0x8000 for i in range(4, 256)]
    clut8_data = struct.pack("<256H", *clut8_vals)
    clut8 = struct.pack("<IHHHH", 12 + len(clut8_data), 0, 481, 256, 1) + clut8_data
    img8_data = bytes([0, 1, 2, 3, 3, 2, 1, 0])
    img8_blk = struct.pack("<IHHHH", 12 + len(img8_data), 320, 0, 2, 2) + img8_data
    raw_8bpp = struct.pack("<II", 0x10, 0x09) + clut8 + img8_blk
    parsed8 = parse_tim(raw_8bpp)
    assert (parsed8.width_px, parsed8.height, parsed8.bpp) == (4, 2, 8)
    assert serialize_tim(parsed8) == raw_8bpp
    rebuilt8 = replace_tim_pixels_from_pil(parsed8, tim_to_pil(parsed8), preserve_clut=True)
    assert serialize_tim(rebuilt8) == raw_8bpp

    # 3. 16bpp 无 CLUT：纯黑 (0,0,0,255) -> 0x8000，透明 (0,0,0,0) -> 0x0000
    assert rgba_to_ps1_bgr555(0, 0, 0, 255) == 0x8000
    assert rgba_to_ps1_bgr555(0, 0, 0, 0) == 0x0000
    assert ps1_bgr555_to_rgba(0x8000) == (0, 0, 0, 255)
    assert ps1_bgr555_to_rgba(0x0000) == (0, 0, 0, 0)

    img16_data = struct.pack("<4H", 0x0000, 0x8000, 0x001F, 0x7C00)
    raw_16bpp = struct.pack("<II", 0x10, 0x02) + struct.pack("<IHHHH", 12 + len(img16_data), 320, 0, 2, 2) + img16_data
    parsed16 = parse_tim(raw_16bpp)
    assert serialize_tim(parsed16) == raw_16bpp
    pil16 = tim_to_pil(parsed16)
    rebuilt16 = replace_tim_pixels_from_pil(parsed16, pil16)
    assert serialize_tim(rebuilt16) == raw_16bpp

    # 4. preserve_clut=False 重新量化不破坏尺寸与透明槽位
    custom = Image.new("RGBA", (4, 2), (0, 0, 0, 0))
    custom.putpixel((1, 0), (20, 100, 220, 255))
    custom.putpixel((2, 1), (240, 200, 40, 255))
    q_tim = replace_tim_pixels_from_pil(parsed4, custom, preserve_clut=False)
    assert struct.unpack_from("<H", q_tim.clut_raw, 0)[0] == 0x0000
    q_pil = tim_to_pil(q_tim)
    assert q_pil.getpixel((0, 0))[3] == 0
    assert q_pil.getpixel((1, 0))[3] == 255


def test_tim_parse_bnum_mismatch_tolerance() -> None:
    """兼容如 TWILIGHT 1077[18]/[19] 般 img_bnum 字段偏小但像素体完整的 TIM。"""
    clut_data = struct.pack("<16H", *([0x0000] + [0x7FFF] * 15))
    clut = struct.pack("<IHHHH", 12 + len(clut_data), 0, 481, 16, 1) + clut_data
    vram_w, height = 4, 8
    img_data = bytes((i * 17) & 0xFF for i in range(vram_w * height * 2))
    expected_bnum = 12 + len(img_data)
    # 故意将 img_bnum 写入偏小值（模拟原盘 14167 < 14316）
    bad_bnum = expected_bnum - 15
    img_blk = struct.pack("<IHHHH", bad_bnum, 640, 0, vram_w, height) + img_data
    raw = struct.pack("<II", 0x10, 0x08) + clut + img_blk

    parsed = parse_tim(raw)
    assert parsed.img_bnum == bad_bnum
    assert parsed.width_px == vram_w * 4
    assert parsed.height == height
    assert serialize_tim(parsed) == raw
    pil = tim_to_pil(parsed)
    assert pil.size == (vram_w * 4, height)
