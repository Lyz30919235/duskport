"""Kirikiri2 XP3 打包/解包闭环、加密标记诊断与 KAG 脚本提取回写测试。"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

import pytest

from duskport.assets.encoding import read_text_auto
from duskport.engines.kirikiri import (
    EncryptedXP3Error,
    KirikiriAdapter,
    XP3Archive,
    is_xp3_file,
)
from duskport.engines.kirikiri.kag_parser import apply_kag_translations, extract_kag_lines
from duskport.engines.kirikiri.xp3 import FLAG_ENCRYPTED, XP3_MAGIC


def test_xp3_pack_unpack_roundtrip(tmp_path: Path) -> None:
    src = tmp_path / "data_src"
    (src / "scenario").mkdir(parents=True)
    ks_text = "; コメント\n*start\n[name text=\"葵\"]\n「おはよう！[r]今日もいい天気ね。」[p]\n"
    (src / "scenario" / "first.ks").write_bytes(ks_text.encode("cp932"))
    (src / "Config.tjs").write_text('userFace = "MS Gothic";\n', encoding="utf-8")

    xp3_path = tmp_path / "data.xp3"
    count = XP3Archive.pack_directory(src, xp3_path, compress=True)
    assert count == 2
    assert is_xp3_file(xp3_path)

    out = tmp_path / "data_out"
    XP3Archive.extract_all(xp3_path, out)
    assert (out / "scenario" / "first.ks").read_bytes() == ks_text.encode("cp932")
    assert (out / "Config.tjs").read_text(encoding="utf-8") == 'userFace = "MS Gothic";\n'


def test_xp3_encrypted_entry_raises(tmp_path: Path) -> None:
    xp3_path = tmp_path / "enc.xp3"
    payload = b"secret"
    name = "secret.ks"
    name_b = name.encode("utf-16-le")
    info_body = struct.pack("<IQQH", FLAG_ENCRYPTED, len(payload), len(payload), len(name)) + name_b
    segm_body = struct.pack("<IQQQ", 0, len(XP3_MAGIC) + 8, len(payload), len(payload))
    adlr_body = struct.pack("<I", zlib.adler32(payload) & 0xFFFFFFFF)
    file_body = (
        b"info" + struct.pack("<Q", len(info_body)) + info_body
        + b"segm" + struct.pack("<Q", len(segm_body)) + segm_body
        + b"adlr" + struct.pack("<Q", len(adlr_body)) + adlr_body
    )
    index_raw = b"File" + struct.pack("<Q", len(file_body)) + file_body
    index_packed = zlib.compress(index_raw)

    with xp3_path.open("wb") as f:
        f.write(XP3_MAGIC)
        f.write(struct.pack("<Q", len(XP3_MAGIC) + 8 + len(payload)))
        f.write(payload)
        f.write(b"\x01")
        f.write(struct.pack("<QQ", len(index_packed), len(index_raw)))
        f.write(index_packed)

    with pytest.raises(EncryptedXP3Error):
        XP3Archive.extract_all(xp3_path, tmp_path / "out")


def test_kag_extract_apply_and_adapter_flow(tmp_path: Path) -> None:
    ks_content = (
        "; 序章\n"
        "*prologue\n"
        "@bg storage=\"school\"\n"
        "[name text=\"葵\"]\n"
        "「待ってたわよ。[r]早く行きましょう！」[p]\n"
        "[link target=*a]一緒に帰る[endlink][r]\n"
        "[link target=*b]図書室へ寄る[endlink]\n"
    )
    lines = extract_kag_lines(ks_content, "data/scenario/first.ks")
    kinds = [ln.kind for ln in lines]
    assert kinds == ["name", "dialogue", "choice", "choice"]

    trans = {
        lines[0].id: "葵",
        lines[1].id: "“我等你很久啦。[r]快点走吧！”[p]",
        lines[2].id: "一起回家",
        lines[3].id: "去图书室顺路看看",
    }
    applied = apply_kag_translations(ks_content, trans, "data/scenario/first.ks")
    assert "@bg storage=\"school\"" in applied
    assert "“我等你很久啦。[r]快点走吧！”[p]" in applied
    assert "[link target=*a]一起回家[endlink]" in applied
    assert "[link target=*b]去图书室顺路看看[endlink]" in applied

    # 完整 Adapter 解包 -> 抽取 -> 注入(UTF-16LE + Config.tjs 字体) -> 回封
    game_dir = tmp_path / "game"
    raw_data = tmp_path / "raw_data"
    (raw_data / "scenario").mkdir(parents=True)
    (raw_data / "scenario" / "first.ks").write_bytes(ks_content.encode("cp932"))
    (raw_data / "Config.tjs").write_text('userFace = "MS Gothic";\n', encoding="utf-8")
    game_dir.mkdir()
    XP3Archive.pack_directory(raw_data, game_dir / "data.xp3")

    fake_font = tmp_path / "NotoSansCJKsc-Regular.otf"
    fake_font.write_bytes(b"OTTO_MOCK_FONT")

    adapter = KirikiriAdapter()
    score, _ev = adapter.detect(game_dir)
    assert score >= 0.8

    work = tmp_path / "work"
    unpacked = adapter.unpack(game_dir, work)
    ir = adapter.extract_ir(unpacked)
    for ln in ir:
        ln.dst = trans.get(ln.id, ln.src)
    modified = adapter.inject_ir(unpacked, ir, font_src=fake_font)
    packed = adapter.repack(modified, work / "packed")
    assert (packed / "data.xp3").is_file()

    # 重新解包校验中文与字体注入
    verify = tmp_path / "verify"
    XP3Archive.extract_all(packed / "data.xp3", verify)
    text_out, enc = read_text_auto(verify / "scenario" / "first.ks")
    assert enc == "utf-16-le"
    assert "一起回家" in text_out
    cfg_out, _ = read_text_auto(verify / "Config.tjs")
    assert "duskport_zh.otf" in cfg_out
