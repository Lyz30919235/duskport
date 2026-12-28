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


def test_twilight_script_0x8900_narration_and_0x8200_choices(tmp_path: Path) -> None:
    # 1) 0x8900 旁白 + 纯空格前置 [8900] 0x0000 [8301] + [8900][8D02] 不吞掉对话
    seg0_words = [
        0xD901, 0x8900,
        0x0000, 0x0004, 0x0005, 0x8100, 0x8500, 0x0000, 0x0006, 0x8408, 0x0007,
        0x8600, 0x843C, 0x0000, 0x0008, 0x0009,  # 翻页后无 0x8900 续页旁白
        0x8600, 0x8A00,
        0x8900, 0x0000, 0x8301, 0x0004, 0x0005,  # 纯空格填充不误抽
        0x8300, 0x8600, 0x8A00,
        0x8900, 0x8D02, 0x0006, 0x0007,          # 0x8900 紧跟 0x8D02 不吞对话
        0x8600, 0x8A00, 0xFFFF,
    ]
    # 2) [9800][8200] 选项 + [A800] 结尾，以及正文中穿插 [8302] 强调与 [8202] 变色
    seg1_words = [
        0x9702,
        0x9800, 0x8200, 0x000A, 0x0004, 0x0005, 0xA800,
        0x9801, 0x8200, 0x000A, 0x0006, 0x0007, 0xA800,
        0x8D03, 0x0004, 0x8302, 0x0005, 0x8300, 0x8202, 0x0008, 0x8200, 0x0009,
        0x8600, 0x8A00, 0xFFFF,
    ]
    chunk_path = tmp_path / "r010_test.bin"
    chunk_path.write_bytes(
        human_compress_all(
            [
                struct.pack(f"<{len(seg0_words)}H", *seg0_words),
                struct.pack(f"<{len(seg1_words)}H", *seg1_words),
            ]
        )
    )

    jp_tbl = {0: "　", 4: "あ", 5: "い", 6: "う", 7: "え", 8: "お", 9: "か", 10: "「"}
    ir = extract_twilight_ir(chunk_path, jp_tbl, glyph_count=100, rel_label="cap5")
    assert [(ln.kind, ln.speaker, ln.src, ln.meta["start_op"]) for ln in ir] == [
        ("narration", "", "　あい[nl][ctrl:8500]　う[ctrl:8408]え", "0x8900"),
        ("narration", "", "[ctrl:843C]　おか", "0x8600"),
        ("narration", "", "あい", "0x8301"),
        ("dialogue", "speaker_02", "うえ", "0x8D02"),
        ("choice", "", "「あい", "0x8200"),
        ("choice", "", "「うえ", "0x8200"),
        ("dialogue", "speaker_03", "あ", "0x8D03"),
        ("narration", "", "い", "0x8302"),
        ("narration", "", "お", "0x8202"),
        ("narration", "", "か", "0x8200"),
    ]

    # 回写验证所有控制码与段结构 100% 往返无损
    c2i = {"　": 0, "甲": 20, "乙": 21, "丙": 22, "丁": 23, "戊": 24, "己": 25, "「": 10}
    dsts = [
        "　甲乙[nl][ctrl:8500]　丙[ctrl:8408]丁",
        "[ctrl:843C]　戊己",
        "甲乙",
        "丙丁",
        "「甲乙",
        "「丙丁",
        "甲",
        "乙",
        "戊",
        "己",
    ]
    for ln, d in zip(ir, dsts):
        ln.dst = d

    rebuilt_path = tmp_path / "r010_zh.bin"
    assert rebuild_twilight_chunk(chunk_path, ir, c2i, glyph_count=100, out_path=rebuilt_path) == len(ir)
    re_segs = human_decompress_all(rebuilt_path.read_bytes())
    re0 = list(struct.unpack(f"<{len(re_segs[0]) // 2}H", re_segs[0]))
    re1 = list(struct.unpack(f"<{len(re_segs[1]) // 2}H", re_segs[1]))
    assert re0 == [
        0xD901, 0x8900,
        0, 20, 21, 0x8100, 0x8500, 0, 22, 0x8408, 23,
        0x8600, 0x843C, 0, 24, 25,
        0x8600, 0x8A00,
        0x8900, 0x0000, 0x8301, 20, 21,
        0x8300, 0x8600, 0x8A00,
        0x8900, 0x8D02, 22, 23,
        0x8600, 0x8A00, 0xFFFF,
    ]
    assert re1 == [
        0x9702,
        0x9800, 0x8200, 10, 20, 21, 0xA800,
        0x9801, 0x8200, 10, 22, 23, 0xA800,
        0x8D03, 20, 0x8302, 21, 0x8300, 0x8202, 24, 0x8200, 25,
        0x8600, 0x8A00, 0xFFFF,
    ]


def test_twilight_script_inline_stage_controls_r012(tmp_path: Path) -> None:
    # 覆盖 CAP0 seg015:t16 ([0xD800, 0x0004])、seg021:t09 ([0xD700, 0x0004])
    # 以及 0xD603(0参)/0xD600(1参)/0xCF00(0参)/0xCE01(1参)/0xCE02(0参)/0xC819(1参) 混合流
    seg_words = [
        # seg015:t16 同型：0x8D03 チサト「 [D800 0004] でも、大丈夫 [nl][ctrl:840E] こんな [8302]…[8300][8600]
        0x8D03, 1, 2, 3, 4, 0xD800, 0x0004, 5, 6, 7, 8, 9, 0x8100, 0x840E, 10, 11, 0x8302, 12, 0x8300, 0x8600,
        # seg021:t09 同型：0x8D02 ミカ「 [D700 0004] ハニー♥ [8600]
        0x8D02, 13, 14, 4, 0xD700, 0x0004, 15, 16, 17, 18, 0x8600,
        # 变长参数混合：D603(0参) + D600 0007(1参) + CF00(0参) + CE01 0001(1参) + CE02(0参) + C819 007F(1参) + 正文
        0xD603, 0xD600, 0x0007, 0xCF00, 0xCE01, 0x0001, 0xCE02, 0xC819, 0x007F, 5, 6, 0x8600, 0x8A00, 0xFFFF,
    ]
    chunk_path = tmp_path / "r012_test.bin"
    chunk_path.write_bytes(human_compress_all([struct.pack(f"<{len(seg_words)}H", *seg_words)]))

    # 注意故意把参数值 0x0001/0x0004/0x0007/0x007F 都映射成可识别字符，确认绝不被误抽成正文
    jp_tbl = {
        1: "チ", 2: "サ", 3: "ト", 4: "「",
        5: "で", 6: "も", 7: "、", 8: "大", 9: "丈", 10: "こ", 11: "ん", 12: "…",
        13: "ミ", 14: "カ", 15: "ハ", 16: "ニ", 17: "ー", 18: "♥",
        0x7F: "プ",
    }
    ir = extract_twilight_ir(chunk_path, jp_tbl, glyph_count=200, rel_label="cap0")
    assert [(ln.kind, ln.speaker, ln.src, ln.meta["start_op"]) for ln in ir] == [
        ("dialogue", "speaker_03", "チサト「", "0x8D03"),
        ("narration", "", "でも、大丈[nl][ctrl:840E]こん", "0xD800"),
        ("narration", "", "…", "0x8302"),
        ("dialogue", "speaker_02", "ミカ「", "0x8D02"),
        ("narration", "", "ハニー♥", "0xD700"),
        ("narration", "", "でも", "0xC819"),
    ]

    # 回写简体中文后二次解压：内联控制码及参数必须 100% 原样保留
    c2i = {
        "千": 30, "里": 31, "「": 4, "不": 32, "过": 33, "好": 34, "这": 35, "…": 12,
        "美": 36, "香": 37, "甜": 38, "心": 39, "♥": 18, "对": 40, "了": 41, "　": 0,
    }
    dsts = ["千里「", "不过好[nl][ctrl:840E]这", "…", "美香「", "甜心♥", "对了"]
    for ln, d in zip(ir, dsts):
        ln.dst = d

    rebuilt_path = tmp_path / "r012_zh.bin"
    assert rebuild_twilight_chunk(chunk_path, ir, c2i, glyph_count=200, out_path=rebuilt_path) == len(ir)
    re_segs = human_decompress_all(rebuilt_path.read_bytes())
    re_words = list(struct.unpack(f"<{len(re_segs[0]) // 2}H", re_segs[0]))
    assert re_words == [
        0x8D03, 30, 31, 4, 0xD800, 0x0004, 32, 33, 34, 0x8100, 0x840E, 35, 0x8302, 12, 0x8300, 0x8600,
        0x8D02, 36, 37, 4, 0xD700, 0x0004, 38, 39, 18, 0x8600,
        0xD603, 0xD600, 0x0007, 0xCF00, 0xCE01, 0x0001, 0xCE02, 0xC819, 0x007F, 40, 41, 0x8600, 0x8A00, 0xFFFF,
    ]


def test_kfont_symbol_fallback_avoids_notdef_tofu() -> None:
    """主字体缺失 ♥/♪ 时须自动回退至符号字体，绝不烘出 .notdef 豆腐块。"""
    import pytest
    from duskport.engines.ps1.kfont import (
        DEFAULT_SYMBOL_FALLBACK_FONTS,
        render_cjk_glyph_4bpp,
        render_cjk_glyph_4bpp_drop_shadow,
        render_cjk_glyph_4bpp_mono,
    )

    msyh = Path(r"C:\Windows\Fonts\msyh.ttc")
    if not msyh.is_file() or not any(p.is_file() for p in DEFAULT_SYMBOL_FALLBACK_FONTS):
        pytest.skip("本机未安装测试所需字体")

    for render_fn in (render_cjk_glyph_4bpp, render_cjk_glyph_4bpp_drop_shadow, render_cjk_glyph_4bpp_mono):
        notdef = render_fn("\uFFFF", msyh, 14)
        for sym in ("♥", "♪"):
            glyph = render_fn(sym, msyh, 14)
            assert len(glyph) == 128
            assert glyph != notdef, f"{sym} rendered as .notdef tofu in {render_fn.__name__}"
            assert any(b != 0x44 for b in glyph), f"{sym} rendered blank in {render_fn.__name__}"

