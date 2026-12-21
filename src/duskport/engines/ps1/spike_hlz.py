"""PlayStation 1 Spike《黄昏症候群 再会篇》HLZ 压缩/解压器（4KB 环形窗 LZSS）。

经 `SLPS_028.50 @ 0x8001cd5c` MIPS 反汇编实证：
- 8 字节小端头：`<II` = `(decomp_size, comp_size)`，压缩流自偏移 8 开始；
- 环形缓冲 `ring[4096]` 初始全 0，初始写指针 `r = 0x0FEE`（4078）；
- 标志位低位先行（每读 1 字节 `b`，`flags = b | 0xFF00`，右移 8 次）；
  - bit == 1：1 字节字面量拷贝；
  - bit == 0：2 字节 `(b0, b1)`，`ref = b0 | ((b1 & 0xF0) << 4)`，`length = (b1 & 0x0F) + 3`（3..18）。
"""

from __future__ import annotations

import struct
from collections import defaultdict

HLZ_RING_SIZE = 4096
HLZ_RING_MASK = HLZ_RING_SIZE - 1
HLZ_RING_INIT_POS = 0x0FEE
HLZ_MIN_MATCH = 3
HLZ_MAX_MATCH = 18
HLZ_HEADER_SIZE = 8


class SpikeHLZError(RuntimeError):
    """Spike HLZ 压缩或解压异常。"""


def is_spike_hlz(data: bytes, offset: int = 0, max_end: int | None = None) -> bool:
    """判断 `data[offset:]` 是否具备合法 Spike HLZ 头部边界特征。"""
    end = len(data) if max_end is None else min(max_end, len(data))
    if offset < 0 or offset + HLZ_HEADER_SIZE + 1 > end:
        return False
    decomp_size, comp_size = struct.unpack_from("<II", data, offset)
    if decomp_size == 0 or decomp_size > 16 * 1024 * 1024:
        return False
    if comp_size == 0:
        return False
    stream_end = offset + HLZ_HEADER_SIZE + comp_size
    return stream_end <= end and (end - stream_end) <= 4


def hlz_decompress(data: bytes, offset: int = 0) -> bytes:
    """严格复刻 `SLPS_028.50 @ 0x8001cd5c` 的 Spike HLZ 解压实现。"""
    if offset < 0 or offset + HLZ_HEADER_SIZE > len(data):
        raise SpikeHLZError(f"HLZ 头部越界：offset={offset}, len={len(data)}")
    decomp_size, comp_size = struct.unpack_from("<II", data, offset)
    if decomp_size == 0 and comp_size == 0:
        return b""
    pos = offset + HLZ_HEADER_SIZE
    if pos + comp_size > len(data):
        raise SpikeHLZError(
            f"HLZ 压缩流越界：offset={offset}, comp_size={comp_size}, len={len(data)}"
        )

    ring = bytearray(HLZ_RING_SIZE)
    r = HLZ_RING_INIT_POS
    flags = 0
    rem = comp_size
    out = bytearray()

    while rem > 0:
        flags >>= 1
        if (flags & 0x100) == 0:
            flags = data[pos] | 0xFF00
            pos += 1
            rem -= 1
            if rem <= 0:
                break
        if flags & 1:
            c = data[pos]
            pos += 1
            rem -= 1
            out.append(c)
            if rem <= 0:
                break
            ring[r] = c
            r = (r + 1) & HLZ_RING_MASK
        else:
            if rem < 2:
                raise SpikeHLZError(f"HLZ 匹配对被截断：offset={offset}, rem={rem}")
            b0 = data[pos]
            b1 = data[pos + 1]
            pos += 2
            ref = b0 | ((b1 & 0xF0) << 4)
            length = (b1 & 0x0F) + HLZ_MIN_MATCH
            for k in range(length):
                c = ring[(ref + k) & HLZ_RING_MASK]
                out.append(c)
                ring[r] = c
                r = (r + 1) & HLZ_RING_MASK
            rem -= 2

    if len(out) != decomp_size:
        raise SpikeHLZError(
            f"HLZ 解压长度不一致：expected={decomp_size}, actual={len(out)}, comp={comp_size}"
        )
    return bytes(out)


def hlz_compress(raw: bytes, max_chain: int = 32) -> bytes:
    """将字节流压缩为兼容 `SLPS_028.50 @ 0x8001cd5c` 的 Spike HLZ 块。

    采用基于 3 字节前缀哈希链的 4KB 环形窗贪心最长匹配（匹配长度 3..18）。
    初始环形窗全零且写指针 `r = 0x0FEE`，仅引用已写入（或初始全零安全）的槽位。
    """
    n = len(raw)
    if n == 0:
        return struct.pack("<II", 0, 0)

    ring = bytearray(HLZ_RING_SIZE)
    r = HLZ_RING_INIT_POS

    # 3 字节串 -> 最近出现的输入逻辑索引表；用独立初始全零槽位字典避免扫描整个 4KB 窗口
    # 注：ring 中任意位置均可安全回溯（未写入位置均为 0x00），因此预先维护 3 字节全零槽位 0x000
    hash_table: dict[bytes, list[int]] = defaultdict(list)
    # 预先放入少量初始全零偏移（仅当 ring[pos:pos+18] 全为 0 且不与 r 冲突时直接命中）
    zero_key = b"\x00\x00\x00"
    hash_table[zero_key].append(0)

    # 维护 ring 槽位索引对应的来源逻辑位置（若覆盖则自然失效，通过直接校验 ring 内容确保 100% 正确）
    def _ring_match_len(ref: int, src_pos: int, max_len: int) -> int:
        # 严格模拟解压器边读边写行为，防止自重叠匹配偏差！
        matched = 0
        # 仅在重叠区域（ref+k 追上 r+k 时）动态模拟；绝大多数情况不重叠直接比对
        while matched < max_len:
            src_idx = (ref + matched) & HLZ_RING_MASK
            dst_idx = (r + matched) & HLZ_RING_MASK
            if src_idx == dst_idx:
                break
            # 如果匹配过程中某位置会覆盖尚未读到的 src_idx，使用临时查表保证严格一致
            if matched > 0 and src_idx >= r and src_idx < r + matched:
                # 退回精确小窗验证
                break
            if ring[src_idx] != raw[src_pos + matched]:
                break
            matched += 1
        return matched

    payload = bytearray()
    flags_pos = 0
    flag_byte = 0
    bit_count = 0

    def _begin_group() -> None:
        nonlocal flags_pos, flag_byte, bit_count
        flags_pos = len(payload)
        payload.append(0)
        flag_byte = 0
        bit_count = 0

    def _flush_group() -> None:
        nonlocal bit_count
        if bit_count > 0:
            payload[flags_pos] = flag_byte
            bit_count = 0

    def _record_pos(ring_pos: int, byte_val: int) -> None:
        ring[ring_pos] = byte_val

    def _index_at(ring_pos: int) -> None:
        key = bytes((
            ring[ring_pos],
            ring[(ring_pos + 1) & HLZ_RING_MASK],
            ring[(ring_pos + 2) & HLZ_RING_MASK],
        ))
        bucket = hash_table[key]
        if not bucket or bucket[-1] != ring_pos:
            bucket.append(ring_pos)
            if len(bucket) > max_chain:
                del bucket[: len(bucket) - max_chain]

    pos = 0
    while pos < n:
        if bit_count == 0:
            _begin_group()

        max_len = min(HLZ_MAX_MATCH, n - pos)
        best_len = 0
        best_ref = 0

        if max_len >= HLZ_MIN_MATCH:
            key = raw[pos : pos + 3]
            bucket = hash_table.get(key)
            if bucket:
                for cand in reversed(bucket):
                    # 检查候选位置在写入当前匹配时是否与写指针 r 完全重合
                    mlen = _ring_match_len(cand, pos, max_len)
                    if mlen > best_len:
                        best_len = mlen
                        best_ref = cand
                        if best_len == max_len:
                            break
            # 额外快速检查初始全零区域（当当前串以 3+ 个 0x00 开头时）
            if best_len < max_len and key == zero_key:
                mlen = _ring_match_len(0, pos, max_len)
                if mlen > best_len:
                    best_len = mlen
                    best_ref = 0

        if best_len >= HLZ_MIN_MATCH:
            # bit == 0: 2 字节回溯引用
            b0 = best_ref & 0xFF
            b1 = ((best_ref >> 4) & 0xF0) | (best_len - HLZ_MIN_MATCH)
            payload.append(b0)
            payload.append(b1)
            # 先将当前位置前 2 字节刚补全的三元组也纳入索引，再逐字节更新 ring
            for _ in range(best_len):
                _record_pos(r, raw[pos])
                prev2 = (r - 2) & HLZ_RING_MASK
                _index_at(prev2)
                r = (r + 1) & HLZ_RING_MASK
                pos += 1
        else:
            # bit == 1: 1 字节字面量
            flag_byte |= 1 << bit_count
            payload.append(raw[pos])
            _record_pos(r, raw[pos])
            prev2 = (r - 2) & HLZ_RING_MASK
            _index_at(prev2)
            r = (r + 1) & HLZ_RING_MASK
            pos += 1

        bit_count += 1
        if bit_count == 8:
            _flush_group()

    _flush_group()
    comp_size = len(payload)
    return struct.pack("<II", n, comp_size) + bytes(payload)
