"""PS1 ISO9660/Mode2 镜像解析、CDB 解包回封、TIM 扫描、适配器闭环与 Android 打包测试。"""

from __future__ import annotations

import json
import struct
from pathlib import Path

from duskport.android.gradle_driver import GradleDriver
from duskport.android.packager import AndroidPackager
from duskport.engines.ps1 import (
    CDBArchive,
    ISOEntry,
    PS1Adapter,
    PS1DiscImage,
    patch_file_in_place,
    scan_tim_headers,
)
from duskport.models import EngineType, GameRecord


def _build_synthetic_tim(width_px: int = 16, height_px: int = 16) -> bytes:
    """构造最小合法 4bpp 带 CLUT 的 PS1 TIM 图像。"""
    clut_w, clut_h = 16, 1
    clut_body = b"\x00\x00" * (clut_w * clut_h)
    clut_block = struct.pack("<IHHHH", 12 + len(clut_body), 0, 0, clut_w, clut_h) + clut_body
    vram_w = width_px // 4
    img_body = b"\x11" * (vram_w * height_px * 2)
    img_block = struct.pack("<IHHHH", 12 + len(img_body), 0, 0, vram_w, height_px) + img_body
    return struct.pack("<II", 0x00000010, 0x08) + clut_block + img_block


def _dir_record(name_bytes: bytes, lba: int, size: int, is_dir: bool) -> bytes:
    flags = 0x02 if is_dir else 0x00
    rec_len = 33 + len(name_bytes) + (1 if len(name_bytes) % 2 == 0 else 0)
    rec = bytearray(rec_len)
    rec[0] = rec_len
    struct.pack_into("<II", rec, 2, lba, lba)  # LE/BE 简化（本解析器读 LE）
    struct.pack_into("<II", rec, 10, size, size)
    rec[25] = flags
    rec[32] = len(name_bytes)
    rec[33 : 33 + len(name_bytes)] = name_bytes
    return bytes(rec)


def _wrap_mode2_sector(user_data: bytes) -> bytes:
    assert len(user_data) == 2048
    return (b"\x00" * 24) + user_data + (b"\x00" * 280)


def _build_synthetic_ps1_bin(bin_path: Path) -> bytes:
    """构造最小合法 PS1 Mode 2 Form 1 .bin 光盘镜像（含 SYSTEM.CNF / SLPS / KFONT.CDB）。"""
    syscnf = b"BOOT = cdrom:\\SLPS_999.99;1\r\nTCB = 4\r\nEVENT = 10\r\n"
    exe_payload = b"PS-X EXE" + (b"\x00" * 24) + "テスト用タイトルだよ！".encode("cp932") + (b"\x00" * 16)
    tim_bytes = _build_synthetic_tim(16, 16)

    # 构造带 1 个空槽位的 KFONT.CDB（槽位 0 有效，槽位 1 空，槽位 2 有效）
    header = bytearray(2048)
    chunk0 = tim_bytes + b"\x00" * (2048 - len(tim_bytes))
    chunk2 = b"FONT_DATA" + b"\x00" * (2048 - 9)
    struct.pack_into("<HH", header, 0, 1, 1)
    struct.pack_into("<HH", header, 4, 2, 0)  # 空槽位
    struct.pack_into("<HH", header, 8, 2, 1)
    cdb_bytes = bytes(header) + chunk0 + chunk2

    sectors: dict[int, bytes] = {}
    # 根目录位于 LBA 18
    root_dir = bytearray(2048)
    pos = 0
    for rec in (
        _dir_record(b"\x00", 18, 2048, True),
        _dir_record(b"\x01", 18, 2048, True),
        _dir_record(b"SYSTEM.CNF;1", 19, len(syscnf), False),
        _dir_record(b"SLPS_999.99;1", 20, len(exe_payload), False),
        _dir_record(b"KFONT.CDB;1", 21, len(cdb_bytes), False),
    ):
        root_dir[pos : pos + len(rec)] = rec
        pos += len(rec)

    pvd = bytearray(2048)
    pvd[0] = 1
    pvd[1:6] = b"CD001"
    vol = b"SYNTH_PS1_TEST".ljust(32, b" ")
    pvd[40:72] = vol
    pvd[156:190] = _dir_record(b"\x00", 18, 2048, True)[:34]

    sectors[16] = bytes(pvd)
    sectors[18] = bytes(root_dir)
    sectors[19] = syscnf.ljust(2048, b"\x00")
    sectors[20] = exe_payload.ljust(2048, b"\x00")
    for s_idx in range(len(cdb_bytes) // 2048):
        sectors[21 + s_idx] = cdb_bytes[s_idx * 2048 : (s_idx + 1) * 2048]

    total_sectors = 25
    blob = bytearray()
    for lba in range(total_sectors):
        data = sectors.get(lba, b"\x00" * 2048)
        blob.extend(_wrap_mode2_sector(data))
    bin_path.write_bytes(bytes(blob))
    return cdb_bytes


def test_cdb_roundtrip_preserves_empty_slots(tmp_path: Path) -> None:
    bin_path = tmp_path / "disc.bin"
    orig_cdb = _build_synthetic_ps1_bin(bin_path)
    cdb_path = tmp_path / "KFONT.CDB"
    cdb_path.write_bytes(orig_cdb)

    out_dir = tmp_path / "cdb_out"
    extracted = CDBArchive.extract_all(cdb_path, out_dir)
    assert len(extracted) == 2
    manifest = json.loads((out_dir / "cdb_manifest.json").read_text(encoding="utf-8"))
    assert manifest["slot_count"] == 3
    assert manifest["valid_chunk_count"] == 2

    repacked = tmp_path / "KFONT_repacked.CDB"
    written = CDBArchive.pack_from_manifest(out_dir, repacked)
    assert written == 2
    assert repacked.read_bytes() == orig_cdb


def test_tim_scanner_valid_header() -> None:
    tim_bytes = _build_synthetic_tim(32, 16)
    blob = b"\xFF" * 10 + tim_bytes + b"\xAA" * 8
    hits = scan_tim_headers(blob)
    assert len(hits) == 1
    assert hits[0].offset == 10
    assert hits[0].bpp == 4
    assert hits[0].has_clut is True
    assert hits[0].width_px == 32
    assert hits[0].height_px == 16


def test_ps1_adapter_full_flow_and_inplace_patch(tmp_path: Path) -> None:
    game_dir = tmp_path / "ps1_game"
    game_dir.mkdir()
    bin_path = game_dir / "demo.bin"
    _build_synthetic_ps1_bin(bin_path)

    adapter = PS1Adapter()
    score, ev = adapter.detect(game_dir)
    assert score >= 0.9
    assert any("SLPS_999.99" in e for e in ev)

    work = tmp_path / "work"
    unpacked = adapter.unpack(game_dir, work)
    assert (work / "ps1_analysis_report.md").is_file()
    assert (unpacked / "cdb" / "KFONT.CDB" / "chunk_000.bin").is_file()

    ir = adapter.extract_ir(unpacked)
    assert len(ir) == 1
    assert "テスト用タイトル" in ir[0].src
    # 替换为合法 CP932 且长度不超槽位的文本
    ir[0].dst = "試験タイトル！"

    modified = adapter.inject_ir(unpacked, ir)
    packed = adapter.repack(modified, work / "packed")
    assert (packed / "demo.bin").is_file()
    assert (packed / "demo.cue").is_file()
    assert (packed / "mkpsxiso.xml").is_file()

    # 重新读取回封镜像确认原地补丁生效
    patched_disc = PS1DiscImage(packed / "demo.bin")
    slps_entry = next(e for e in patched_disc.parse_entries() if e.path == "SLPS_999.99")
    assert "試験タイトル！".encode("cp932") in patched_disc.read_file(slps_entry)

    # 独立校验原地补丁辅助函数
    patch_file_in_place(packed / "demo.bin", ISOEntry("SYS", 19, 10, False), b"PATCHED!!!")
    assert patched_disc.read_file(ISOEntry("SYS", 19, 10, False)) == b"PATCHED!!!"


def test_android_packager_supports_ps1(tmp_path: Path) -> None:
    packed = tmp_path / "packed"
    packed.mkdir()
    (packed / "demo.bin").write_bytes(b"PS1_BIN")
    (packed / "demo.cue").write_text("FILE", encoding="utf-8")

    rec = GameRecord(
        game_id="twilight_ps1",
        title="黄昏症候群探索篇",
        source_path="demo.zip",
        install_dir="demo",
        sha256="b" * 64,
        engine=EngineType.PS1,
    )
    spec = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536).stage(rec, packed)
    assert spec.pack_mode == "standalone"

    props = GradleDriver(tmp_path / "shell").write_properties(spec)
    text = props.read_text(encoding="utf-8")
    assert "duskport.engine=ps1" in text
    assert "duskport.packMode=standalone" in text
