"""NScripter nscript.dat XOR 编解码、NSA 打包解包与 0.txt 抽取回写测试。"""

from __future__ import annotations

from pathlib import Path

from duskport.assets.encoding import read_text_auto
from duskport.engines.nscripter import (
    NSAArchive,
    NScripterAdapter,
    decode_nscript_dat,
    encode_nscript_dat,
)
from duskport.engines.nscripter.script_parser import (
    apply_nscripter_translations,
    extract_nscripter_lines,
)


def test_nscript_dat_xor_roundtrip() -> None:
    raw = "mov %0,1\n「こんにちは！」@\n".encode("cp932")
    enc = encode_nscript_dat(raw)
    assert enc != raw
    assert decode_nscript_dat(enc) == raw


def test_nsa_pack_unpack_roundtrip(tmp_path: Path) -> None:
    src = tmp_path / "arc_src"
    (src / "bg").mkdir(parents=True)
    (src / "bg" / "sky.bmp").write_bytes(b"BM_FAKE_IMAGE_DATA")

    nsa_path = tmp_path / "arc.nsa"
    assert NSAArchive.pack_directory(src, nsa_path) == 1

    out = tmp_path / "arc_out"
    NSAArchive.extract_all(nsa_path, out)
    assert (out / "bg" / "sky.bmp").read_bytes() == b"BM_FAKE_IMAGE_DATA"


def test_nscripter_parser_and_adapter_flow(tmp_path: Path) -> None:
    script = (
        "; 序章\n"
        "*start\n"
        "bg \"bg/sky.bmp\",1\n"
        "「今日も放課後に屋上で会おうね。」@\n"
        "select \"屋上へ行く\",*roof,\"帰る\",*home\n"
    )
    ir = extract_nscripter_lines(script, "0.txt")
    assert [ln.kind for ln in ir] == ["dialogue", "choice", "choice"]

    trans = {
        ir[0].id: "“今天放学后也在天台见面吧，我会带便当的哦，千万别迟到呀。”@",
        ir[1].id: "去天台",
        ir[2].id: "直接回家",
    }
    out_txt = apply_nscripter_translations(script, trans, "0.txt", max_line_width=14)
    assert "bg \"bg/sky.bmp\",1" in out_txt
    assert "select \"去天台\",*roof,\"直接回家\",*home" in out_txt
    assert out_txt.count("\n") > script.count("\n")  # 确认已对超长中文安全折行

    # Adapter 端到端
    game_dir = tmp_path / "ns_game"
    game_dir.mkdir()
    (game_dir / "nscript.dat").write_bytes(encode_nscript_dat(script.encode("cp932")))
    arc_src = tmp_path / "arc_src"
    arc_src.mkdir()
    (arc_src / "dummy.bin").write_bytes(b"123")
    NSAArchive.pack_directory(arc_src, game_dir / "arc.nsa")

    font = tmp_path / "default.ttf"
    font.write_bytes(b"TTF_MOCK")

    adapter = NScripterAdapter()
    score, _ = adapter.detect(game_dir)
    assert score >= 0.8

    work = tmp_path / "work"
    unpacked = adapter.unpack(game_dir, work)
    extracted_ir = adapter.extract_ir(unpacked)
    for ln in extracted_ir:
        ln.dst = trans.get(ln.id, ln.src)
    modified = adapter.inject_ir(unpacked, extracted_ir, font_src=font, max_line_width=16)
    packed = adapter.repack(modified, work / "packed")

    assert (packed / "default.ttf").is_file()
    assert (packed / "ons.cfg").is_file()
    assert (packed / "arc.nsa").is_file()
    text_out, enc = read_text_auto(packed / "0.txt")
    assert enc == "utf-8"
    assert "去天台" in text_out
