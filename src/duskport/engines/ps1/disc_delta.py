"""PS1 Mode2/2352 扇区级差分补丁（DPD1）生成、重算与端到端逐字节校验。

用于在独立 APK 内仅携带中文主镜像 `game.bin` 与数 MB 级 `jp_delta.dpd`，
通过 libretro VFS v3 虚拟光驱层在运行时零额外磁盘占用地还原 100% 比特一致的原版日文盘。
"""

from __future__ import annotations

import bisect
import hashlib
import struct
import zlib
from pathlib import Path

SECTOR_SIZE = 2352
DPD_MAGIC = b"DPD1"
DPD_VERSION = 1
DPD_HEADER_FMT = "<4s7I"
DPD_HEADER_SIZE = struct.calcsize(DPD_HEADER_FMT)  # 32 B
DPD_ENTRY_FMT = "<4I"
DPD_ENTRY_SIZE = struct.calcsize(DPD_ENTRY_FMT)  # 16 B

KIND_COPY_EXACT = 0
KIND_COPY_SHIFT_RECOMPUTE = 1
KIND_RAW_PATCH = 2


def _make_edc_table() -> list[int]:
    table: list[int] = []
    for i in range(256):
        val = i
        for _ in range(8):
            if val & 1:
                val = (val >> 1) ^ 0xD8018001
            else:
                val >>= 1
        table.append(val & 0xFFFFFFFF)
    return table


def _make_ecc_tables() -> tuple[list[int], list[int]]:
    f_lut = [0] * 256
    b_lut = [0] * 256
    for i in range(256):
        j = ((i << 1) ^ (0x11D if (i & 0x80) else 0)) & 0xFF
        f_lut[i] = j
        b_lut[i ^ j] = i
    return f_lut, b_lut


_EDC_TABLE = _make_edc_table()
_ECC_F_LUT, _ECC_B_LUT = _make_ecc_tables()


def _to_bcd(val: int) -> int:
    return ((val // 10) << 4) | (val % 10)


def lba_to_msf_bcd(lba: int) -> tuple[int, int, int]:
    """将 0-based 逻辑扇区号转换为标准 CD-ROM MSF BCD 三元组（含 +150 帧预留）。"""
    total = lba + 150
    m = total // 4500
    s = (total // 75) % 60
    f = total % 75
    return (_to_bcd(m), _to_bcd(s), _to_bcd(f))


def calc_edc(data: bytes | bytearray | memoryview) -> int:
    """计算标准 CD-ROM Mode2 EDC CRC32（反射多项式 0xD8018001）。"""
    edc = 0
    tbl = _EDC_TABLE
    for b in data:
        edc = ((edc >> 8) ^ tbl[(edc ^ b) & 0xFF]) & 0xFFFFFFFF
    return edc


def _ecc_write_pq(
    buf: bytearray,
    major_count: int,
    minor_count: int,
    major_mult: int,
    minor_inc: int,
    dest_offset: int,
) -> None:
    """按 ECMA-130 / Yellow Book 标准计算 Mode2 Form1 P 或 Q Reed-Solomon 校验字节。"""
    f_lut = _ECC_F_LUT
    b_lut = _ECC_B_LUT
    size = major_count * minor_count
    base = 12  # ECC 覆盖区间起始：bytes 12..2076（Header 4 字节须临时清零）
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        ecc_a = 0
        ecc_b = 0
        for _minor in range(minor_count):
            temp = buf[base + index]
            index += minor_inc
            if index >= size:
                index -= size
            ecc_a ^= temp
            ecc_b ^= temp
            ecc_a = f_lut[ecc_a]
        ecc_a = b_lut[f_lut[ecc_a] ^ ecc_b]
        buf[dest_offset + major] = ecc_a
        buf[dest_offset + major + major_count] = ecc_a ^ ecc_b


def recompute_mode2_sector(src_sector: bytes, dst_lba: int) -> bytes:
    """基于目标 LBA 重算 Mode2/2352 扇区的 MSF 头与 EDC/ECC。"""
    if len(src_sector) != SECTOR_SIZE:
        raise ValueError(f"扇区长度必须为 {SECTOR_SIZE} 字节，实际 {len(src_sector)}")
    out = bytearray(src_sector)
    m, s, f = lba_to_msf_bcd(dst_lba)
    out[12] = m
    out[13] = s
    out[14] = f

    if out[15] == 2:
        is_form2 = (out[18] & 0x20) != 0
        if not is_form2:
            # Mode2 Form1: EDC 覆盖 [16..2072)，ECC 覆盖 [12..2076) 且计算期间 [12..16) 须清零
            edc = calc_edc(memoryview(out)[16:2072])
            struct.pack_into("<I", out, 2072, edc)
            saved_hdr = bytes(out[12:16])
            out[12:16] = b"\x00\x00\x00\x00"
            _ecc_write_pq(out, 86, 24, 2, 86, 2076)    # P-Parity (172 B)
            _ecc_write_pq(out, 52, 43, 86, 88, 2248)   # Q-Parity (104 B)
            out[12:16] = saved_hdr
        else:
            # Mode2 Form2: 部分光盘为全 0 保留，非 0 时按 [16..2348) 重算 EDC
            if src_sector[2348:2352] != b"\x00\x00\x00\x00":
                edc = calc_edc(memoryview(out)[16:2348])
                struct.pack_into("<I", out, 2348, edc)
            else:
                out[2348:2352] = b"\x00\x00\x00\x00"

    return bytes(out)


def _sector_fingerprint(sec: bytes) -> tuple[int, int]:
    is_form2 = (sec[18] & 0x20) != 0
    payload = sec[16:2348] if is_form2 else sec[16:2072]
    return (1 if is_form2 else 0, zlib.crc32(payload) & 0xFFFFFFFF)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def build_ps1_delta(zh_bin: Path, jp_bin: Path, out_dpd: Path) -> dict[str, object]:
    """生成从中文主镜像 zh_bin 精确还原日文原盘 jp_bin 的 DPD1 差分补丁。"""
    zh_size = zh_bin.stat().st_size
    jp_size = jp_bin.stat().st_size
    if zh_size % SECTOR_SIZE != 0:
        raise ValueError(f"中文镜像体积不是 {SECTOR_SIZE} 的整数倍：{zh_size}")
    if jp_size % SECTOR_SIZE != 0:
        raise ValueError(f"日文镜像体积不是 {SECTOR_SIZE} 的整数倍：{jp_size}")

    zh_n = zh_size // SECTOR_SIZE
    jp_n = jp_size // SECTOR_SIZE

    # 为中文镜像构建指纹表（同指纹保留首个出现的 LBA）
    zh_index: dict[tuple[int, int], int] = {}
    with zh_bin.open("rb") as fz:
        for i in range(zh_n):
            sec = fz.read(SECTOR_SIZE)
            key = _sector_fingerprint(sec)
            if key not in zh_index:
                zh_index[key] = i

    entries: list[list[int]] = []  # [dst_lba, count, kind, src_arg]
    raw_chunks = bytearray()
    counts = {KIND_COPY_EXACT: 0, KIND_COPY_SHIFT_RECOMPUTE: 0, KIND_RAW_PATCH: 0}
    last_delta: int | None = None

    def append_entry(dst_lba: int, kind: int, src_arg: int) -> None:
        if entries:
            prev = entries[-1]
            if prev[2] == kind and prev[0] + prev[1] == dst_lba:
                if kind in (KIND_COPY_EXACT, KIND_COPY_SHIFT_RECOMPUTE) and prev[3] + prev[1] == src_arg:
                    prev[1] += 1
                    return
                if kind == KIND_RAW_PATCH and prev[3] + prev[1] * SECTOR_SIZE == src_arg:
                    prev[1] += 1
                    return
        entries.append([dst_lba, 1, kind, src_arg])

    with zh_bin.open("rb") as fz, jp_bin.open("rb") as fj:
        for j in range(jp_n):
            jp_sec = fj.read(SECTOR_SIZE)

            # 1) 优先检查同 LBA 逐字节完全相等
            if j < zh_n:
                fz.seek(j * SECTOR_SIZE)
                zh_same = fz.read(SECTOR_SIZE)
                if zh_same == jp_sec:
                    append_entry(j, KIND_COPY_EXACT, j)
                    counts[KIND_COPY_EXACT] += 1
                    last_delta = 0
                    continue

            # 2) 尝试延续上一扇区移位 delta 并重算 MSF/EDC/ECC
            matched_src: int | None = None
            if last_delta is not None:
                cand = j + last_delta
                if 0 <= cand < zh_n:
                    fz.seek(cand * SECTOR_SIZE)
                    zh_cand = fz.read(SECTOR_SIZE)
                    if recompute_mode2_sector(zh_cand, j) == jp_sec:
                        matched_src = cand

            # 3) 回退指纹哈希查找
            if matched_src is None:
                key = _sector_fingerprint(jp_sec)
                cand = zh_index.get(key)
                if cand is not None:
                    fz.seek(cand * SECTOR_SIZE)
                    zh_cand = fz.read(SECTOR_SIZE)
                    if recompute_mode2_sector(zh_cand, j) == jp_sec:
                        matched_src = cand

            if matched_src is not None:
                append_entry(j, KIND_COPY_SHIFT_RECOMPUTE, matched_src)
                counts[KIND_COPY_SHIFT_RECOMPUTE] += 1
                last_delta = matched_src - j
            else:
                raw_off = len(raw_chunks)
                raw_chunks.extend(jp_sec)
                append_entry(j, KIND_RAW_PATCH, raw_off)
                counts[KIND_RAW_PATCH] += 1

    raw_uncompressed = bytes(raw_chunks)
    raw_compressed = zlib.compress(raw_uncompressed, level=9)
    raw_payload_offset = DPD_HEADER_SIZE + len(entries) * DPD_ENTRY_SIZE

    header = struct.pack(
        DPD_HEADER_FMT,
        DPD_MAGIC,
        DPD_VERSION,
        SECTOR_SIZE,
        jp_n,
        len(entries),
        raw_payload_offset,
        len(raw_uncompressed),
        0,
    )

    out_dpd.parent.mkdir(parents=True, exist_ok=True)
    with out_dpd.open("wb") as out:
        out.write(header)
        for dst_lba, cnt, kind, src_arg in entries:
            out.write(struct.pack(DPD_ENTRY_FMT, dst_lba, cnt, kind, src_arg))
        out.write(raw_compressed)

    dpd_size = out_dpd.stat().st_size
    return {
        "dpd_path": str(out_dpd),
        "dpd_size_bytes": dpd_size,
        "target_sectors": jp_n,
        "entry_count": len(entries),
        "raw_uncompressed_bytes": len(raw_uncompressed),
        "raw_compressed_bytes": len(raw_compressed),
        "counts": {
            "copy_exact": counts[KIND_COPY_EXACT],
            "copy_shift_recompute": counts[KIND_COPY_SHIFT_RECOMPUTE],
            "raw_patch": counts[KIND_RAW_PATCH],
        },
    }


def load_dpd_data(dpd_bytes: bytes) -> tuple[int, list[tuple[int, int, int, int]], list[int], bytes]:
    """解析 DPD1 二进制内容，返回 (target_sectors, entries, entry_starts, raw_buf)。"""
    if len(dpd_bytes) < DPD_HEADER_SIZE:
        raise ValueError("DPD1 文件过短")
    magic, version, sec_sz, target_sectors, entry_count, raw_off, raw_uncomp, _reserved = struct.unpack_from(
        DPD_HEADER_FMT, dpd_bytes, 0
    )
    if magic != DPD_MAGIC:
        raise ValueError(f"非法 DPD magic：{magic!r}")
    if version != DPD_VERSION:
        raise ValueError(f"不支持的 DPD 版本：{version}")
    if sec_sz != SECTOR_SIZE:
        raise ValueError(f"不支持的扇区大小：{sec_sz}")
    expected_raw_off = DPD_HEADER_SIZE + entry_count * DPD_ENTRY_SIZE
    if raw_off != expected_raw_off or raw_off > len(dpd_bytes):
        raise ValueError("DPD1 entry table 偏移异常")

    entries: list[tuple[int, int, int, int]] = []
    entry_starts: list[int] = []
    pos = DPD_HEADER_SIZE
    cursor = 0
    for _ in range(entry_count):
        dst_lba, cnt, kind, src_arg = struct.unpack_from(DPD_ENTRY_FMT, dpd_bytes, pos)
        pos += DPD_ENTRY_SIZE
        if dst_lba != cursor or cnt == 0:
            raise ValueError(f"DPD1 entry 覆盖不连续：expect={cursor}, got={dst_lba}, cnt={cnt}")
        entries.append((dst_lba, cnt, kind, src_arg))
        entry_starts.append(dst_lba)
        cursor += cnt

    if cursor != target_sectors:
        raise ValueError(f"DPD1 总扇区数不匹配：entries={cursor}, header={target_sectors}")

    raw_buf = zlib.decompress(dpd_bytes[raw_off:]) if raw_uncomp > 0 else b""
    if len(raw_buf) != raw_uncomp:
        raise ValueError(f"DPD1 解压后长度不匹配：got={len(raw_buf)}, expect={raw_uncomp}")
    return target_sectors, entries, entry_starts, raw_buf


def read_virtual_bytes(
    base_fp,
    target_sectors: int,
    entries: list[tuple[int, int, int, int]],
    entry_starts: list[int],
    raw_buf: bytes,
    offset: int,
    length: int,
) -> bytes:
    """支持任意非对齐偏移与跨扇区读取（与 C++ read_virtual 逻辑完全一致）。"""
    total_bytes = target_sectors * SECTOR_SIZE
    if offset >= total_bytes or length <= 0:
        return b""
    remain = min(length, total_bytes - offset)
    out = bytearray()
    cur = offset
    while remain > 0:
        lba = cur // SECTOR_SIZE
        in_sec = cur % SECTOR_SIZE
        take = min(remain, SECTOR_SIZE - in_sec)

        idx = bisect.bisect_right(entry_starts, lba) - 1
        dst_lba, _cnt, kind, src_arg = entries[idx]
        rel = lba - dst_lba

        if kind == KIND_COPY_EXACT:
            base_fp.seek((src_arg + rel) * SECTOR_SIZE)
            sec = base_fp.read(SECTOR_SIZE)
        elif kind == KIND_COPY_SHIFT_RECOMPUTE:
            base_fp.seek((src_arg + rel) * SECTOR_SIZE)
            sec = recompute_mode2_sector(base_fp.read(SECTOR_SIZE), lba)
        elif kind == KIND_RAW_PATCH:
            raw_pos = src_arg + rel * SECTOR_SIZE
            sec = raw_buf[raw_pos : raw_pos + SECTOR_SIZE]
        else:
            raise ValueError(f"未知 DPD1 entry kind：{kind}")

        out.extend(sec[in_sec : in_sec + take])
        cur += take
        remain -= take
    return bytes(out)


def verify_ps1_delta(zh_bin: Path, dpd_path: Path, jp_bin: Path) -> dict[str, object]:
    """流式还原整个日文虚拟盘并与 jp_bin 逐字节校验 SHA-256。"""
    target_sectors, entries, entry_starts, raw_buf = load_dpd_data(dpd_path.read_bytes())
    expected_size = jp_bin.stat().st_size
    actual_size = target_sectors * SECTOR_SIZE
    if actual_size != expected_size:
        raise ValueError(f"还原体积不匹配：got={actual_size}, expect={expected_size}")

    h = hashlib.sha256()
    with zh_bin.open("rb") as fz:
        for dst_lba, cnt, kind, src_arg in entries:
            if kind == KIND_COPY_EXACT:
                fz.seek(src_arg * SECTOR_SIZE)
                h.update(fz.read(cnt * SECTOR_SIZE))
            elif kind == KIND_COPY_SHIFT_RECOMPUTE:
                fz.seek(src_arg * SECTOR_SIZE)
                chunk = fz.read(cnt * SECTOR_SIZE)
                for off in range(cnt):
                    sec = chunk[off * SECTOR_SIZE : (off + 1) * SECTOR_SIZE]
                    h.update(recompute_mode2_sector(sec, dst_lba + off))
            elif kind == KIND_RAW_PATCH:
                h.update(raw_buf[src_arg : src_arg + cnt * SECTOR_SIZE])
            else:
                raise ValueError(f"未知 DPD1 entry kind：{kind}")

    rebuilt_sha = h.hexdigest()
    expected_sha = _sha256_file(jp_bin)
    if rebuilt_sha != expected_sha:
        raise ValueError(f"DPD1 还原 SHA-256 不一致：rebuilt={rebuilt_sha}, expected={expected_sha}")
    return {
        "ok": True,
        "target_sectors": target_sectors,
        "size_bytes": actual_size,
        "sha256": rebuilt_sha,
        "entry_count": len(entries),
    }


def verify_ps1_delta_stream(zh_stream, dpd_bytes: bytes, jp_bin: Path) -> dict[str, object]:
    """从任意可读流（如 APK ZipFile 内 game.bin）与 DPD1 字节还原并校验日文盘 SHA-256。"""
    target_sectors, entries, entry_starts, raw_buf = load_dpd_data(dpd_bytes)
    expected_size = jp_bin.stat().st_size
    actual_size = target_sectors * SECTOR_SIZE
    if actual_size != expected_size:
        raise ValueError(f"还原体积不匹配：got={actual_size}, expect={expected_size}")

    h = hashlib.sha256()
    for dst_lba, cnt, kind, src_arg in entries:
        if kind == KIND_COPY_EXACT:
            zh_stream.seek(src_arg * SECTOR_SIZE)
            h.update(zh_stream.read(cnt * SECTOR_SIZE))
        elif kind == KIND_COPY_SHIFT_RECOMPUTE:
            zh_stream.seek(src_arg * SECTOR_SIZE)
            chunk = zh_stream.read(cnt * SECTOR_SIZE)
            for off in range(cnt):
                sec = chunk[off * SECTOR_SIZE : (off + 1) * SECTOR_SIZE]
                h.update(recompute_mode2_sector(sec, dst_lba + off))
        elif kind == KIND_RAW_PATCH:
            h.update(raw_buf[src_arg : src_arg + cnt * SECTOR_SIZE])
        else:
            raise ValueError(f"未知 DPD1 entry kind：{kind}")

    rebuilt_sha = h.hexdigest()
    expected_sha = _sha256_file(jp_bin)
    if rebuilt_sha != expected_sha:
        raise ValueError(f"DPD1 还原 SHA-256 不一致：rebuilt={rebuilt_sha}, expected={expected_sha}")
    return {
        "ok": True,
        "target_sectors": target_sectors,
        "size_bytes": actual_size,
        "sha256": rebuilt_sha,
        "entry_count": len(entries),
    }
