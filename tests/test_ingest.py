"""合规接入、Shift-JIS 乱码 ZIP 修复、路径穿越防护与 SQLite 幂等入库测试。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from duskport.ingest.archive import ArchiveError, extract_archive, fix_zip_filename, ingest_path
from duskport.ingest.catalog import GameCatalog


def _create_encoded_zip(zip_path: Path, entries: dict[str, bytes], encoding: str = "cp932") -> None:
    """构造未置 UTF-8 标志位、以指定编码字节写入文件名的最小合法 ZIP。"""
    import struct
    import zlib

    local_parts: list[bytes] = []
    cd_parts: list[bytes] = []
    offset = 0

    for name, data in entries.items():
        name_b = name.encode(encoding)
        crc = zlib.crc32(data) & 0xFFFFFFFF
        size = len(data)
        local_hdr = struct.pack(
            "<IHHHHHIIIHH",
            0x04034B50, 20, 0, 0, 0, 0, crc, size, size, len(name_b), 0,
        ) + name_b + data
        cd_hdr = struct.pack(
            "<IHHHHHHIIIHHHHHII",
            0x02014B50, 20, 20, 0, 0, 0, 0, crc, size, size, len(name_b), 0, 0, 0, 0, 0, offset,
        ) + name_b
        local_parts.append(local_hdr)
        cd_parts.append(cd_hdr)
        offset += len(local_hdr)

    cd_bytes = b"".join(cd_parts)
    eocd = struct.pack(
        "<IHHHHIIH",
        0x06054B50, 0, 0, len(entries), len(entries), len(cd_bytes), offset, 0,
    )
    zip_path.write_bytes(b"".join(local_parts) + cd_bytes + eocd)


def _create_cp932_zip(zip_path: Path, entries: dict[str, bytes]) -> None:
    _create_encoded_zip(zip_path, entries, encoding="cp932")


def test_fix_zip_filename_gbk(tmp_path: Path) -> None:
    zip_path = tmp_path / "cn_game.zip"
    cn_name = "黄昏症候群 探索篇 (Japan).bin"
    _create_encoded_zip(zip_path, {cn_name: b"disc"}, encoding="gbk")

    with zipfile.ZipFile(zip_path, "r") as zf:
        info = zf.infolist()[0]
        assert fix_zip_filename(info) == cn_name

    out_dir = tmp_path / "out_cn"
    extract_archive(zip_path, out_dir)
    assert (out_dir / cn_name).read_bytes() == b"disc"


def test_fix_zip_filename_shift_jis(tmp_path: Path) -> None:
    zip_path = tmp_path / "jp_game.zip"
    jp_rel = "サンプル/シナリオ/prologue.ks"
    _create_cp932_zip(zip_path, {jp_rel: b"hello"})

    with zipfile.ZipFile(zip_path, "r") as zf:
        info = zf.infolist()[0]
        assert fix_zip_filename(info) == jp_rel

    out_dir = tmp_path / "out"
    extracted = extract_archive(zip_path, out_dir)
    assert len(extracted) == 1
    assert (out_dir / "サンプル" / "シナリオ" / "prologue.ks").read_bytes() == b"hello"


def test_zip_slip_blocked(tmp_path: Path) -> None:
    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("../escape.txt", b"bad")

    with pytest.raises(ArchiveError):
        extract_archive(zip_path, tmp_path / "safe")


def test_ingest_idempotent_sha256(tmp_path: Path) -> None:
    zip_path = tmp_path / "demo.zip"
    _create_cp932_zip(zip_path, {"demo/test.txt": b"abc123"})

    catalog = GameCatalog(tmp_path / "catalog.db")
    storage = tmp_path / "games"

    rec1, is_new1 = ingest_path(zip_path, storage, catalog, title="测试作品")
    rec2, is_new2 = ingest_path(zip_path, storage, catalog, title="测试作品")

    assert is_new1 is True
    assert is_new2 is False
    assert rec1.game_id == rec2.game_id
    assert rec1.sha256 == rec2.sha256
    assert len(catalog.list_games()) == 1
