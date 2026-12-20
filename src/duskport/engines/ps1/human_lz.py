"""Human Entertainment LZSS/RLE 双向无损编解码器（《黄昏症候群》通用压缩算法）。

控制字节规范：
- `c == 0xFF`：当前压缩段结束（EOF）
- `0x00 <= c < 0x80`：字面量拷贝 `c + 1` 字节（1..128）
- `0x80 <= c < 0xC0`：RLE 单字节重复，读 1 字节 `v`，重复 `(c - 0x80) + 3` 次（3..66）
- `0xC0 <= c < 0xFF`：LZSS 回溯拷贝，读大端 16 位距离 `dist`，逐字节从 `out[-dist]` 拷贝 `(c - 0xC0) + 4` 次（4..66）
"""

from __future__ import annotations

_MAX_LIT = 128
_MIN_RLE = 3
_MAX_RLE = 66
_MIN_LZ = 4
_MAX_LZ = 66
_MAX_DIST = 65535


class HumanLZError(RuntimeError):
    """Human LZ/RLE 解压异常。"""


def human_decompress(data: bytes, start: int = 0) -> tuple[bytes, int]:
    """解压单个以 0xFF 结束的 Human LZ/RLE 段，返回 (解压结果, 消耗后的新偏移)。"""
    out = bytearray()
    i = start
    n = len(data)
    while i < n:
        c = data[i]
        i += 1
        if c == 0xFF:
            return bytes(out), i
        if c < 0x80:
            cnt = c + 1
            if i + cnt > n:
                raise HumanLZError(f"字面量拷贝越界：offset={i}, cnt={cnt}, len={n}")
            out.extend(data[i : i + cnt])
            i += cnt
        elif c < 0xC0:
            if i >= n:
                raise HumanLZError(f"RLE 控制字节缺少填充值：offset={i}")
            val = data[i]
            i += 1
            cnt = (c - 0x80) + _MIN_RLE
            out.extend(bytes([val]) * cnt)
        else:
            if i + 1 >= n:
                raise HumanLZError(f"LZ 控制字节缺少 16 位距离：offset={i}")
            dist = (data[i] << 8) | data[i + 1]
            i += 2
            cnt = (c - 0xC0) + _MIN_LZ
            if dist <= 0 or dist > len(out):
                raise HumanLZError(f"LZ 回溯距离无效：dist={dist}, out_len={len(out)}")
            for _ in range(cnt):
                out.append(out[-dist])
    return bytes(out), i


def human_decompress_all(data: bytes) -> list[bytes]:
    """剥离末尾扇区零填充，连续解压全部 0xFF 分隔的段。"""
    nz_len = len(data.rstrip(b"\x00"))
    segments: list[bytes] = []
    pos = 0
    while pos < nz_len:
        seg, pos = human_decompress(data, pos)
        segments.append(seg)
    return segments


def human_compress(raw: bytes) -> bytes:
    """使用贪心 RLE + LZSS + 字面量将原始字节压缩为兼容 Human 解压器的字节流（以 0xFF 结尾）。"""
    n = len(raw)
    out = bytearray()
    lit_buf = bytearray()
    i = 0

    def _flush_literals() -> None:
        nonlocal lit_buf
        pos = 0
        total = len(lit_buf)
        while pos < total:
            take = min(_MAX_LIT, total - pos)
            out.append(take - 1)
            out.extend(lit_buf[pos : pos + take])
            pos += take
        lit_buf.clear()

    # 用 3 字节前缀哈希加速 LZSS 匹配（避免 O(n^2) 慢查询）
    head: dict[bytes, int] = {}

    while i < n:
        # 1. 检测 RLE（至少 3 个相同字节）
        b = raw[i]
        rle_len = 1
        limit_rle = min(_MAX_RLE, n - i)
        while rle_len < limit_rle and raw[i + rle_len] == b:
            rle_len += 1

        # 2. 检测 LZSS（至少 4 字节匹配，支持重叠复制）
        best_lz_len = 0
        best_lz_dist = 0
        if i >= 1 and i + _MIN_LZ <= n:
            key = raw[i : i + 3]
            cand_pos = head.get(key)
            if cand_pos is not None:
                dist = i - cand_pos
                if 1 <= dist <= _MAX_DIST:
                    match_len = 0
                    limit_lz = min(_MAX_LZ, n - i)
                    while match_len < limit_lz and raw[cand_pos + match_len] == raw[i + match_len]:
                        match_len += 1
                    if match_len >= _MIN_LZ:
                        best_lz_len = match_len
                        best_lz_dist = dist

        # 收益比较：RLE 占 2 字节、LZ 占 3 字节
        use_rle = rle_len >= _MIN_RLE and (rle_len - 2) >= (best_lz_len - 3)
        use_lz = (not use_rle) and best_lz_len >= _MIN_LZ

        if use_rle:
            _flush_literals()
            out.append(0x80 + (rle_len - _MIN_RLE))
            out.append(b)
            # 更新哈希窗口
            for k in range(i, min(i + rle_len, n - 2)):
                head[raw[k : k + 3]] = k
            i += rle_len
        elif use_lz:
            _flush_literals()
            out.append(0xC0 + (best_lz_len - _MIN_LZ))
            out.append((best_lz_dist >> 8) & 0xFF)
            out.append(best_lz_dist & 0xFF)
            for k in range(i, min(i + best_lz_len, n - 2)):
                head[raw[k : k + 3]] = k
            i += best_lz_len
        else:
            lit_buf.append(b)
            if len(lit_buf) == _MAX_LIT:
                _flush_literals()
            if i + 3 <= n:
                head[raw[i : i + 3]] = i
            i += 1

    _flush_literals()
    out.append(0xFF)
    return bytes(out)


def human_compress_all(segments: list[bytes], pad_sector: int = 2048) -> bytes:
    """逐段压缩并以 0xFF 衔接，最终按 pad_sector 字节对齐补零。"""
    blob = bytearray()
    for seg in segments:
        blob.extend(human_compress(seg))
    if pad_sector > 0:
        rem = len(blob) % pad_sector
        if rem != 0:
            blob.extend(b"\x00" * (pad_sector - rem))
    return bytes(blob)
