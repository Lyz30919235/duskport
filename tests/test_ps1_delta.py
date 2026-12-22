"""PS1 Mode2 扇区重算与 DPD1 差分补丁生成/还原/非对齐读取测试。"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

from duskport.engines.ps1.disc_delta import (
    SECTOR_SIZE,
    build_ps1_delta,
    calc_edc,
    lba_to_msf_bcd,
    load_dpd_data,
    read_virtual_bytes,
    recompute_mode2_sector,
    verify_ps1_delta,
)


def _make_form1_sector(lba: int, seed: int) -> bytes:
    buf = bytearray(SECTOR_SIZE)
    buf[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    buf[15] = 2
    buf[16:20] = bytes([0, 0, 0x08, 0])  # Form1 subheader
    buf[20:24] = buf[16:20]
    for i in range(2048):
        buf[24 + i] = (seed * 31 + i * 7) & 0xFF
    return recompute_mode2_sector(bytes(buf), lba)


def _make_form2_sector(lba: int, seed: int, has_edc: bool = True) -> bytes:
    buf = bytearray(SECTOR_SIZE)
    buf[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    buf[15] = 2
    buf[16:20] = bytes([1, 2, 0x20, 0])  # Form2 subheader
    buf[20:24] = buf[16:20]
    for i in range(2324):
        buf[24 + i] = (seed * 17 + i * 13) & 0xFF
    if has_edc:
        struct.pack_into("<I", buf, 2348, calc_edc(memoryview(buf)[16:2348]))
    return recompute_mode2_sector(bytes(buf), lba)


def test_recompute_mode2_msf_and_edc() -> None:
    s0 = _make_form1_sector(0, 1)
    assert s0[12:15] == bytes(lba_to_msf_bcd(0))
    s_shifted = recompute_mode2_sector(s0, 321)
    assert s_shifted[12:15] == bytes(lba_to_msf_bcd(321))
    assert s_shifted[24:2072] == s0[24:2072]
    assert s_shifted[2072:2076] == s0[2072:2076]  # Form1 EDC 不含 MSF
    assert s_shifted[2076:2352] == s0[2076:2352]  # Form1 ECC 计算期间 Header 置 0，结果不变

    f2_zero = _make_form2_sector(10, 3, has_edc=False)
    f2_zero_shifted = recompute_mode2_sector(f2_zero, 40)
    assert f2_zero_shifted[2348:2352] == b"\x00\x00\x00\x00"


def test_build_and_verify_ps1_delta_roundtrip(tmp_path: Path) -> None:
    # 构造合成中文镜像 (12 扇区) 与日文镜像 (11 扇区)：覆盖 EXACT / SHIFT F1 / SHIFT F2 / RAW_PATCH
    zh_secs = [
        _make_form1_sector(0, 10),         # EXACT -> jp[0]
        _make_form1_sector(1, 11),         # EXACT -> jp[1]
        _make_form1_sector(2, 99),         # 仅存在于 zh
        _make_form1_sector(3, 20),         # SHIFT F1 -> jp[2]
        _make_form1_sector(4, 21),         # SHIFT F1 -> jp[3]
        _make_form2_sector(5, 30, True),   # SHIFT F2 (EDC) -> jp[4]
        _make_form2_sector(6, 31, False),  # SHIFT F2 (zero EDC) -> jp[5]
        _make_form1_sector(7, 40),         # 修改后 -> jp[6] 为 RAW_PATCH
        _make_form1_sector(8, 50),         # SHIFT F1 -> jp[7]
        _make_form1_sector(9, 51),         # SHIFT F1 -> jp[8]
        _make_form1_sector(10, 60),        # SHIFT F1 -> jp[9]
        _make_form1_sector(11, 61),        # 多出尾部
    ]
    jp_secs = [
        zh_secs[0],                                # EXACT (0)
        zh_secs[1],                                # EXACT (1)
        recompute_mode2_sector(zh_secs[3], 2),     # SHIFT F1
        recompute_mode2_sector(zh_secs[4], 3),     # SHIFT F1
        recompute_mode2_sector(zh_secs[5], 4),     # SHIFT F2
        recompute_mode2_sector(zh_secs[6], 5),     # SHIFT F2 zero
        _make_form1_sector(6, 200),                # RAW_PATCH
        recompute_mode2_sector(zh_secs[8], 7),     # SHIFT F1
        recompute_mode2_sector(zh_secs[9], 8),     # SHIFT F1
        recompute_mode2_sector(zh_secs[10], 9),    # SHIFT F1
        _make_form1_sector(10, 201),               # RAW_PATCH
    ]

    zh_bin = tmp_path / "zh.bin"
    jp_bin = tmp_path / "jp.bin"
    dpd = tmp_path / "jp_delta.dpd"
    zh_bin.write_bytes(b"".join(zh_secs))
    jp_bytes = b"".join(jp_secs)
    jp_bin.write_bytes(jp_bytes)

    info = build_ps1_delta(zh_bin, jp_bin, dpd)
    assert info["counts"] == {
        "copy_exact": 2,
        "copy_shift_recompute": 7,
        "raw_patch": 2,
    }

    verified = verify_ps1_delta(zh_bin, dpd, jp_bin)
    assert verified["ok"] is True
    assert verified["sha256"] == hashlib.sha256(jp_bytes).hexdigest()

    # 测试随机非对齐跨扇区读取
    target_sectors, entries, entry_starts, raw_buf = load_dpd_data(dpd.read_bytes())
    with zh_bin.open("rb") as fz:
        for off, length in [
            (0, 128),
            (2350, 5000),
            (6 * SECTOR_SIZE - 17, SECTOR_SIZE * 2 + 39),
            (len(jp_bytes) - 300, 999),
        ]:
            got = read_virtual_bytes(fz, target_sectors, entries, entry_starts, raw_buf, off, length)
            assert got == jp_bytes[off : off + length]
