"""《黄昏症候群》Human LZ/RLE 双向无损编解码、KFONT 4bpp 字库重建与剧本重编测试。"""

from __future__ import annotations

import os
import struct
from pathlib import Path

from duskport.engines.ps1 import (
    KFontBank,
    extract_twilight_ir,
    human_compress,
    human_compress_all,
    human_decompress,
    human_decompress_all,
    load_kfont_chunk,
    rebuild_kfont_chinese_safe,
    rebuild_kfont_for_chinese,
    rebuild_twilight_chunk,
    render_cjk_glyph_4bpp,
    save_kfont_chunk,
    script_id_to_char,
)


def _iter_human_opcodes(comp: bytes) -> list[int]:
    ops: list[int] = []
    i = 0
    n = len(comp)
    while i < n:
        c = comp[i]
        ops.append(c)
        i += 1
        if c == 0xFF:
            break
        if c < 0x80:
            i += c + 1
        elif c < 0xC0:
            i += 1
        elif c < 0xE0:
            i += 2
        elif c < 0xF0:
            i += 2
    return ops


def test_human_lz_delta_opcode_and_no_invalid_lz() -> None:
    # 构造 0xE0..0xEF Delta 步进填充：cnt=(0xE3-0xE0)+4=7, step=2, val=10
    stream = bytes([0xE3, 2, 10, 0xFF])
    dec, consumed = human_decompress(stream)
    assert consumed == 4
    assert dec == bytes([10, 12, 14, 16, 18, 20, 22])

    # 压缩 100 字节重复周期数据，断言绝不生成 >= 0xE0（除 0xFF 结尾）指令
    raw = (b"\x01\x02\x03\x04\x05" * 20)
    comp = human_compress(raw)
    ops = _iter_human_opcodes(comp)
    assert ops[-1] == 0xFF
    assert all(op < 0xE0 for op in ops[:-1])
    assert human_decompress(comp)[0] == raw


def test_cross_chapter_script_id_and_safe_kfont_rebuild() -> None:
    tbl = {0x10E: "奥", 0x10F: "野"}
    # use_cap0_kanji=False 时不得误用序章汉字表
    assert script_id_to_char(0x10C, kfont_tbl=tbl, use_cap0_kanji=False) == "奥"
    assert script_id_to_char(0x10D, kfont_tbl=tbl, use_cap0_kanji=False) == "野"
    assert script_id_to_char(0x01, kfont_tbl=tbl, use_cap0_kanji=False) == "あ"

    zh_font = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not zh_font.is_file():
        zh_font = Path(r"C:\Windows\Fonts\simsun.ttc")
    orig_clut = b"\xFF\x7F" + (b"\x00\x00" * 255)
    orig_bank = KFontBank(clut=orig_clut, glyphs=[b"\x44" * 128 for _ in range(0x10E)])
    bank, c2i, info = rebuild_kfont_chinese_safe(
        orig_bank,
        ["黄", "昏", "症", "候", "群", "探", "索", "篇"],
        zh_font,
        max_sectors=52,
    )
    assert info["fits"] is True
    assert info["sectors"] <= 52
    assert c2i["黄"] == 0x10C
    assert len(bank.glyphs) == 0x10E + 8


def test_human_lz_roundtrip_mixed_and_multiseg() -> None:
    samples = [
        b"",
        b"A",
        b"X" * 200,
        b"ABCD" * 50 + b"\x00\x01\x02" * 30,
        bytes(range(256)) + os.urandom(512),
    ]
    for raw in samples:
        comp = human_compress(raw)
        dec, end = human_decompress(comp)
        assert end == len(comp)
        assert dec == raw

    packed = human_compress_all(samples[1:], pad_sector=2048)
    assert len(packed) % 2048 == 0
    unpacked = human_decompress_all(packed)
    assert unpacked == samples[1:]


def test_kfont_chinese_render_and_roundtrip(tmp_path: Path) -> None:
    zh_font = Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf")
    if not zh_font.is_file():
        zh_font = Path(r"C:\Windows\Fonts\simsun.ttc")
    assert zh_font.is_file()

    g = render_cjk_glyph_4bpp("黄", zh_font, font_size=14)
    assert len(g) == 128
    nibbles = {b & 0x0F for b in g} | {(b >> 4) & 0x0F for b in g}
    assert 0 in nibbles  # 存在最亮前景本体像素
    assert 4 in nibbles  # 存在透明背景像素
    assert 6 in nibbles  # 存在暗色 1px 外描边像素

    orig_clut = b"\xFF\x7F" + (b"\x00\x00" * 255)
    orig_bank = KFontBank(clut=orig_clut, glyphs=[b"\x44" * 128 for _ in range(4)])
    new_bank, c2i = rebuild_kfont_for_chinese(orig_bank, ["黄", "昏", "症", "候", "群"], zh_font)
    assert len(new_bank.glyphs) == 9  # 4 系统前缀 + 5 中文
    assert c2i["黄"] == 4

    out_chunk = tmp_path / "kfont_zh.bin"
    assert save_kfont_chunk(new_bank, out_chunk) == 9
    reloaded = load_kfont_chunk(out_chunk)
    assert reloaded.clut == orig_clut
    assert reloaded.glyphs == new_bank.glyphs


def test_twilight_script_extract_and_chinese_rebuild(tmp_path: Path) -> None:
    # 构造含演出头、0x8D02 说话人、换行 0x8100 与延迟 0x8408 的合成剧本段
    seg0_words = [
        0x0002, 0x7FC8, 0x0000,
        0x8D02,                  # speaker_02 文本开始
        0x0004, 0x0005, 0x8100,  # 两字 + 换行
        0x0006, 0x8408, 0x0007,  # 一字 + 延迟 + 一字
        0x8600, 0x8A00, 0xFFFF,  # 翻页 + 关窗 + 结束
    ]
    seg0 = struct.pack(f"<{len(seg0_words)}H", *seg0_words)
    chunk_path = tmp_path / "cap_test.bin"
    chunk_path.write_bytes(human_compress_all([seg0]))

    jp_tbl = {4: "お", 5: "は", 6: "よ", 7: "う"}
    ir = extract_twilight_ir(chunk_path, jp_tbl, glyph_count=100, rel_label="cap0")
    assert len(ir) == 1
    assert ir[0].speaker == "speaker_02"
    assert ir[0].src == "おは[nl]よ[ctrl:8408]う"

    # 回写简体中文并保留 [nl] 与 [ctrl:8408]
    ir[0].dst = "早安[nl]你[ctrl:8408]好"
    zh_c2i = {"早": 10, "安": 11, "你": 12, "好": 13, "　": 3}
    rebuilt_path = tmp_path / "cap_zh.bin"
    count = rebuild_twilight_chunk(chunk_path, ir, zh_c2i, glyph_count=100, out_path=rebuilt_path)
    assert count == 1

    # 二次解压校验控制码零丢失且字形已全部替换为中文 ID
    re_segs = human_decompress_all(rebuilt_path.read_bytes())
    re_words = list(struct.unpack(f"<{len(re_segs[0]) // 2}H", re_segs[0]))
    assert re_words == [
        0x0002, 0x7FC8, 0x0000,
        0x8D02,
        10, 11, 0x8100,
        12, 0x8408, 13,
        0x8600, 0x8A00, 0xFFFF,
    ]
