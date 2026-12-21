"""PlayStation 1 Spike《黄昏症候群 再会篇》三大无扩展名容器与 PACK_TIM 读写器。

经 `SLPS_028.50`（`text_addr=0x80010000`, `EXE_HEADER_SIZE=0x800`）反汇编实证：
- 静态 `<II` = `(byte_offset, byte_size)` 索引表（严格 2048B 扇区对齐）：
  - `SAIKAI`  ：容器 0，表 VA `0x8006351c`，17 项（Overlay 二进制模块），`262,144 B`
  - `TWILIGHT`：容器 1，表 VA `0x80064ea8`，1,235 项（TIM / PACK_TIM / VAB / SEQ 等），`57,186,304 B`
  - `SYNDROME`：容器 2，表 VA `0x80067540`，146 项（14 组 FONT/MSG 等），`45,598,720 B`
- `PACK_TIM`（`0x8001dae0`）：头部为 `count` 个 `<I` 相对字节偏移（`count = ofs_0 // 4`），
  每项为独立 Spike HLZ 压缩的 PS1 `.TIM` 图像。
"""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass
from pathlib import Path

from .spike_hlz import SpikeHLZError, hlz_compress, hlz_decompress, is_spike_hlz
from .tim import scan_tim_headers

SECTOR_SIZE = 2048
SAIKAI_EXE_HEADER_SIZE = 0x800
SAIKAI_EXE_TEXT_ADDR = 0x80010000


class SaikaiContainerError(RuntimeError):
    """Spike 再会篇容器解析、回封或索引同步异常。"""


@dataclass(frozen=True)
class SaikaiContainerSpec:
    name: str
    container_id: int
    table_va: int
    expected_entries: int


SAIKAI_CONTAINER_SPECS: dict[str, SaikaiContainerSpec] = {
    "SAIKAI": SaikaiContainerSpec(
        name="SAIKAI",
        container_id=0,
        table_va=0x8006351C,
        expected_entries=17,
    ),
    "TWILIGHT": SaikaiContainerSpec(
        name="TWILIGHT",
        container_id=1,
        table_va=0x80064EA8,
        expected_entries=1235,
    ),
    "SYNDROME": SaikaiContainerSpec(
        name="SYNDROME",
        container_id=2,
        table_va=0x80067540,
        expected_entries=146,
    ),
}


@dataclass
class SaikaiEntry:
    index: int
    byte_offset: int
    byte_size: int

    @property
    def sector_offset(self) -> int:
        return self.byte_offset // SECTOR_SIZE

    @property
    def sector_count(self) -> int:
        if self.byte_size == 0:
            return 0
        return (self.byte_size + SECTOR_SIZE - 1) // SECTOR_SIZE


def _exe_va_to_file_off(exe_bytes: bytes, va: int) -> int:
    if exe_bytes[:8] != b"PS-X EXE":
        raise SaikaiContainerError("输入文件不是合法 PS-X EXE。")
    _, _, text_addr, _ = struct.unpack_from("<IIII", exe_bytes, 0x10)
    off = va - text_addr + SAIKAI_EXE_HEADER_SIZE
    if off < SAIKAI_EXE_HEADER_SIZE or off >= len(exe_bytes):
        raise SaikaiContainerError(f"EXE 虚拟地址越界：va=0x{va:08x}, off=0x{off:x}")
    return off


def parse_exe_container_table(
    exe_bytes: bytes,
    container_name: str,
    container_size: int | None = None,
    entry_count_override: int | None = None,
    table_va_override: int | None = None,
) -> list[SaikaiEntry]:
    """从 `SLPS_028.50` 读取指定容器的 `<II` `(byte_offset, byte_size)` 索引表。"""
    key = container_name.upper()
    if table_va_override is not None:
        table_va = table_va_override
        count = entry_count_override
    else:
        if key not in SAIKAI_CONTAINER_SPECS:
            raise SaikaiContainerError(f"未知再会篇容器名：{container_name}")
        spec = SAIKAI_CONTAINER_SPECS[key]
        table_va = spec.table_va
        count = entry_count_override if entry_count_override is not None else spec.expected_entries

    if count is None or count <= 0:
        raise SaikaiContainerError(f"容器表项数无效：{count}")

    off = _exe_va_to_file_off(exe_bytes, table_va)
    if off + count * 8 > len(exe_bytes):
        raise SaikaiContainerError(f"索引表超出 EXE 末尾：container={key}, count={count}")

    entries: list[SaikaiEntry] = []
    for i in range(count):
        boff, bsz = struct.unpack_from("<II", exe_bytes, off + i * 8)
        if boff % SECTOR_SIZE != 0:
            raise SaikaiContainerError(
                f"容器 {key}[{i}] 偏移未按 2048B 对齐：0x{boff:x}"
            )
        if container_size is not None and boff + bsz > container_size:
            raise SaikaiContainerError(
                f"容器 {key}[{i}] 越界：{boff}+{bsz} > {container_size}"
            )
        entries.append(SaikaiEntry(index=i, byte_offset=boff, byte_size=bsz))
    return entries


def patch_exe_container_table(
    exe_bytes: bytes,
    container_name: str,
    entries: list[SaikaiEntry],
    table_va_override: int | None = None,
) -> bytes:
    """将更新后的 `(byte_offset, byte_size)` 表安全写回 `SLPS_028.50`（不改变 EXE 长度）。"""
    key = container_name.upper()
    if table_va_override is not None:
        table_va = table_va_override
    else:
        if key not in SAIKAI_CONTAINER_SPECS:
            raise SaikaiContainerError(f"未知再会篇容器名：{container_name}")
        spec = SAIKAI_CONTAINER_SPECS[key]
        table_va = spec.table_va
        if len(entries) != spec.expected_entries:
            raise SaikaiContainerError(
                f"容器 {key} 表项数必须保持 {spec.expected_entries}，实测 {len(entries)}"
            )

    off = _exe_va_to_file_off(exe_bytes, table_va)
    if off + len(entries) * 8 > len(exe_bytes):
        raise SaikaiContainerError(f"索引表写回超出 EXE 末尾：container={key}")

    out = bytearray(exe_bytes)
    for i, entry in enumerate(entries):
        if entry.index != i:
            raise SaikaiContainerError(f"条目序号不连续：期望 {i}，实测 {entry.index}")
        if entry.byte_offset % SECTOR_SIZE != 0:
            raise SaikaiContainerError(
                f"条目 {key}[{i}] 偏移未按 2048B 对齐：0x{entry.byte_offset:x}"
            )
        struct.pack_into("<II", out, off + i * 8, entry.byte_offset, entry.byte_size)

    if len(out) != len(exe_bytes):
        raise SaikaiContainerError("EXE 长度发生意外变化！")
    return bytes(out)


def unpack_saikai_container(
    container_path: Path,
    entries: list[SaikaiEntry],
    out_dir: Path,
    container_name: str,
    table_va: int | None = None,
) -> Path:
    """按 EXE 索引表完整解包容器至 `out_dir`，并生成 `container_manifest.json`。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    key = container_name.upper()
    raw_size = container_path.stat().st_size
    manifest_entries: list[dict[str, object]] = []

    with container_path.open("rb") as f:
        for ent in entries:
            if ent.byte_offset + ent.byte_size > raw_size:
                raise SaikaiContainerError(
                    f"解包 {key}[{ent.index}] 越界：{ent.byte_offset}+{ent.byte_size} > {raw_size}"
                )
            f.seek(ent.byte_offset)
            data = f.read(ent.byte_size)
            fname = f"entry_{ent.index:04d}.bin"
            (out_dir / fname).write_bytes(data)
            rec = asdict(ent)
            rec["filename"] = fname
            rec["orig_sector_count"] = ent.sector_count
            manifest_entries.append(rec)

    resolved_va = (
        table_va
        if table_va is not None
        else (SAIKAI_CONTAINER_SPECS[key].table_va if key in SAIKAI_CONTAINER_SPECS else 0)
    )
    manifest = {
        "container_name": key,
        "source_size": raw_size,
        "sector_size": SECTOR_SIZE,
        "table_va": hex(resolved_va),
        "entry_count": len(entries),
        "entries": manifest_entries,
    }
    manifest_path = out_dir / "container_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest_path


def repack_saikai_container(
    manifest_dir: Path,
    out_container_path: Path,
    exe_bytes: bytes | None = None,
    prefer_inplace: bool = True,
    table_va_override: int | None = None,
) -> tuple[list[SaikaiEntry], bytes | None, dict[str, object]]:
    """自适应安全回封再会篇容器：

    - `prefer_inplace=True` 且全部条目新扇区数 `<=` 原槽位扇区数时，保持原 `byte_offset` 与原文件总扇区数；
    - 否则自动切换顺序 2048B 扇区对齐重排模式，生成新索引表并在传入 `exe_bytes` 时同步返回补丁后 EXE。
    """
    manifest_path = manifest_dir / "container_manifest.json"
    if not manifest_path.is_file():
        raise SaikaiContainerError(f"缺少 container_manifest.json：{manifest_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cname = str(manifest["container_name"]).upper()
    orig_total_size = int(manifest["source_size"])
    items = list(manifest["entries"])
    tva = table_va_override
    if tva is None and cname not in SAIKAI_CONTAINER_SPECS:
        tva_str = str(manifest.get("table_va", "0x0"))
        tva = int(tva_str, 16)

    payloads: list[tuple[int, int, int, bytes]] = []  # (idx, orig_off, orig_sec_cnt, data)
    fits_inplace = True
    for item in items:
        idx = int(item["index"])
        orig_off = int(item["byte_offset"])
        orig_sz = int(item["byte_size"])
        orig_sec = int(item.get("orig_sector_count", (orig_sz + SECTOR_SIZE - 1) // SECTOR_SIZE if orig_sz else 0))
        data = (manifest_dir / str(item["filename"])).read_bytes()
        new_sec = (len(data) + SECTOR_SIZE - 1) // SECTOR_SIZE if data else 0
        if new_sec > orig_sec:
            fits_inplace = False
        payloads.append((idx, orig_off, orig_sec, data))

    mode = "inplace" if (prefer_inplace and fits_inplace) else "sequential_repack"
    out_container_path.parent.mkdir(parents=True, exist_ok=True)
    new_entries: list[SaikaiEntry] = []

    if mode == "inplace":
        max_end = orig_total_size
        buf = bytearray(max_end)
        for idx, orig_off, orig_sec, data in payloads:
            buf[orig_off : orig_off + len(data)] = data
            # 槽位尾部剩余字节保持 0x00（与原盘扇区补零一致）
            new_entries.append(SaikaiEntry(index=idx, byte_offset=orig_off, byte_size=len(data)))
        out_container_path.write_bytes(buf)
        total_out = len(buf)
    else:
        cursor = 0
        with out_container_path.open("wb") as f:
            for idx, _orig_off, _orig_sec, data in payloads:
                new_entries.append(SaikaiEntry(index=idx, byte_offset=cursor, byte_size=len(data)))
                f.write(data)
                pad = (SECTOR_SIZE - (len(data) % SECTOR_SIZE)) % SECTOR_SIZE
                if pad:
                    f.write(b"\x00" * pad)
                cursor += len(data) + pad
        total_out = cursor

    # 检查索引表是否发生任何变化
    table_changed = any(
        (int(items[i]["byte_offset"]) != new_entries[i].byte_offset)
        or (int(items[i]["byte_size"]) != new_entries[i].byte_size)
        for i in range(len(new_entries))
    )

    patched_exe: bytes | None = None
    if exe_bytes is not None:
        if table_changed:
            patched_exe = patch_exe_container_table(
                exe_bytes,
                cname,
                new_entries,
                table_va_override=tva,
            )
        else:
            patched_exe = exe_bytes

    stats: dict[str, object] = {
        "container_name": cname,
        "mode": mode,
        "entry_count": len(new_entries),
        "orig_size": orig_total_size,
        "new_size": total_out,
        "table_changed": table_changed,
    }
    return new_entries, patched_exe, stats


def is_raw_tim(data: bytes) -> bool:
    """判断字节流是否为合法 PS1 未压缩 `.TIM` 图像。"""
    if len(data) < 20:
        return False
    magic, flags = struct.unpack_from("<II", data, 0)
    return magic == 0x10 and flags in (0, 1, 2, 3, 8, 9, 10, 11)


def is_pack_tim(data: bytes) -> bool:
    """判断字节流是否为 Spike `PACK_TIM` 复合 HLZ-TIM 图包。"""
    if len(data) < 16:
        return False
    o0 = struct.unpack_from("<I", data, 0)[0]
    if o0 < 4 or o0 % 4 != 0 or o0 > len(data) or o0 > 4096:
        return False
    cnt = o0 // 4
    offs = list(struct.unpack_from(f"<{cnt}I", data, 0))
    if any(o < o0 or o >= len(data) for o in offs):
        return False
    if any(offs[i] >= offs[i + 1] for i in range(cnt - 1)):
        return False
    # 校验每一项头部符合 HLZ 范围（避免普通二进制表误判）
    for idx, o in enumerate(offs):
        nxt = offs[idx + 1] if idx + 1 < cnt else len(data)
        if nxt - o < 12:
            return False
        ds, cs = struct.unpack_from("<II", data, o)
        if not (16 <= ds <= 4 * 1024 * 1024 and cs > 0 and o + 8 + cs <= nxt + 4 and o + 8 + cs <= len(data)):
            return False
    try:
        dec0 = hlz_decompress(data, offs[0])
        return is_raw_tim(dec0)
    except SpikeHLZError:
        return False


def unpack_pack_tim(data: bytes) -> list[bytes]:
    """解包 `PACK_TIM`，返回解压后的每张 PS1 `.TIM` 字节列表。"""
    if len(data) < 8:
        raise SaikaiContainerError("PACK_TIM 数据过短。")
    o0 = struct.unpack_from("<I", data, 0)[0]
    if o0 < 4 or o0 % 4 != 0 or o0 > len(data):
        raise SaikaiContainerError(f"PACK_TIM 偏移表头非法：o0={o0}")
    cnt = o0 // 4
    offs = list(struct.unpack_from(f"<{cnt}I", data, 0))
    tims: list[bytes] = []
    for idx, o in enumerate(offs):
        dec = hlz_decompress(data, o)
        if not is_raw_tim(dec):
            raise SaikaiContainerError(f"PACK_TIM[{idx}] 解压后不是合法 TIM。")
        tims.append(dec)
    return tims


def repack_pack_tim(tim_blobs: list[bytes], align: int = 4) -> bytes:
    """将若干 `.TIM` 图像逐张 Spike HLZ 压缩并打包为 `PACK_TIM`。"""
    if not tim_blobs:
        raise SaikaiContainerError("repack_pack_tim 至少需要 1 张 TIM。")
    cnt = len(tim_blobs)
    cursor = cnt * 4
    offs: list[int] = []
    body = bytearray()
    for i, raw in enumerate(tim_blobs):
        if not is_raw_tim(raw):
            raise SaikaiContainerError(f"输入 [{i}] 不是合法 TIM。")
        comp = hlz_compress(raw)
        offs.append(cursor)
        body.extend(comp)
        cursor += len(comp)
        if align > 1 and (cursor % align) != 0:
            pad = align - (cursor % align)
            body.extend(b"\x00" * pad)
            cursor += pad
    header = struct.pack(f"<{cnt}I", *offs)
    return header + bytes(body)


def _describe_tim(tim_bytes: bytes) -> dict[str, object]:
    """提取 TIM 元数据并标记是否疑似 UI 图像。"""
    headers = scan_tim_headers(tim_bytes)
    if not headers:
        return {"size": len(tim_bytes), "error": "无法解析 TIM 头", "suspect_ui": False}
    info = headers[0]
    w = info.width_px
    h = info.height_px
    bpp = info.bpp
    has_clut = info.has_clut
    # 小/中尺寸 4bpp/8bpp 倾向为 UI 元件
    suspect_ui = (bpp in (4, 8)) and (w <= 256 and h <= 256)
    return {
        "size": len(tim_bytes),
        "width": w,
        "height": h,
        "bpp": bpp,
        "has_clut": has_clut,
        "clut_w": info.clut_w,
        "clut_h": info.clut_h,
        "suspect_ui": suspect_ui,
    }


def inspect_twilight_assets(
    twilight_bytes: bytes,
    entries: list[SaikaiEntry],
) -> dict[str, object]:
    """全景扫描 `TWILIGHT` 全部条目，输出单文件 TIM、`PACK_TIM`、HLZ、VAB/SEQ 资产清单。"""
    tim_items: list[dict[str, object]] = []
    counts: dict[str, int] = {}
    pack_tim_count = 0
    pack_subtim_count = 0

    for ent in entries:
        b = twilight_bytes[ent.byte_offset : ent.byte_offset + ent.byte_size]
        if is_raw_tim(b):
            cat = "RAW_TIM"
            meta = _describe_tim(b)
            tim_items.append({"container_idx": ent.index, "sub_idx": None, "kind": cat, **meta})
        elif is_pack_tim(b):
            cat = "PACK_TIM"
            sub_tims = unpack_pack_tim(b)
            pack_tim_count += 1
            pack_subtim_count += len(sub_tims)
            for sidx, raw_t in enumerate(sub_tims):
                meta = _describe_tim(raw_t)
                meta["suspect_ui"] = True  # 多图 PACK_TIM 大多为图集/界面/图标包
                tim_items.append({"container_idx": ent.index, "sub_idx": sidx, "kind": cat, **meta})
        elif is_spike_hlz(b):
            dec = hlz_decompress(b)
            if is_raw_tim(dec):
                cat = "HLZ_TIM"
                meta = _describe_tim(dec)
                tim_items.append({"container_idx": ent.index, "sub_idx": None, "kind": cat, **meta})
            else:
                cat = "HLZ_OTHER"
        elif len(b) >= 4 and b[:4] == b"pBAV":
            cat = "VAB_SOUND"
        elif len(b) >= 4 and b[:4] == b"pQES":
            cat = "SEQ_MUSIC"
        else:
            cat = "RAW_OTHER"
        counts[cat] = counts.get(cat, 0) + 1

    return {
        "entry_count": len(entries),
        "category_counts": counts,
        "pack_tim_containers": pack_tim_count,
        "pack_subtim_count": pack_subtim_count,
        "total_tim_count": len(tim_items),
        "suspect_ui_tim_count": sum(1 for t in tim_items if t.get("suspect_ui")),
        "tims": tim_items,
    }
