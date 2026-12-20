"""纯 Python PlayStation 1 (ISO9660 / Mode 2 Form 1) 光盘镜像解析、提取与扇区原地补丁器。"""

from __future__ import annotations

import json
import struct
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path

USER_SECTOR_SIZE = 2048
RAW_SECTOR_SIZE = 2352
MODE2_USER_OFFSET = 24
PVD_LBA = 16


class ISOError(RuntimeError):
    """PS1 ISO9660 镜像解析或补丁异常。"""


@dataclass
class ISOEntry:
    path: str
    lba: int
    size: int
    is_dir: bool


def detect_sector_geometry(disc_path: Path) -> tuple[int, int] | None:
    """探测光盘镜像扇区步长与用户数据偏移。

    返回 (sector_size, user_offset)；未命中 CD001 卷描述符时返回 None。
    """
    if not disc_path.is_file():
        return None
    file_size = disc_path.stat().st_size
    with disc_path.open("rb") as f:
        # 优先检查 2352 字节/扇区 Mode 2 Form 1（常见 .bin）
        if file_size >= (PVD_LBA + 1) * RAW_SECTOR_SIZE:
            f.seek(PVD_LBA * RAW_SECTOR_SIZE + MODE2_USER_OFFSET + 1)
            if f.read(5) == b"CD001":
                return RAW_SECTOR_SIZE, MODE2_USER_OFFSET
            # 兼容 Mode 1 2352 字节/扇区（偏移 16）
            f.seek(PVD_LBA * RAW_SECTOR_SIZE + 16 + 1)
            if f.read(5) == b"CD001":
                return RAW_SECTOR_SIZE, 16
        # 再检查标准 2048 字节/扇区 .iso
        if file_size >= (PVD_LBA + 1) * USER_SECTOR_SIZE:
            f.seek(PVD_LBA * USER_SECTOR_SIZE + 1)
            if f.read(5) == b"CD001":
                return USER_SECTOR_SIZE, 0
    return None


def _normalize_iso_name(raw_name: str) -> str:
    """去除 ISO9660 版本号后缀 `;1` 与多余点号。"""
    name = raw_name.split(";", 1)[0]
    if name.endswith("."):
        name = name[:-1]
    return name


class PS1DiscImage:
    """PlayStation 1 光盘镜像读写器。"""

    def __init__(self, disc_path: Path) -> None:
        self.disc_path = disc_path
        geom = detect_sector_geometry(disc_path)
        if geom is None:
            raise ISOError(f"无法识别为合法 ISO9660 光盘镜像：{disc_path.name}")
        self.sector_size, self.user_offset = geom
        self.volume_id = ""
        self.root_lba = 0
        self.root_size = 0
        self._load_pvd()

    def _read_sectors(self, lba: int, num_sectors: int) -> bytes:
        out = bytearray()
        with self.disc_path.open("rb") as f:
            for s in range(num_sectors):
                f.seek((lba + s) * self.sector_size + self.user_offset)
                chunk = f.read(USER_SECTOR_SIZE)
                if len(chunk) < USER_SECTOR_SIZE:
                    break
                out.extend(chunk)
        return bytes(out)

    def _load_pvd(self) -> None:
        pvd = self._read_sectors(PVD_LBA, 1)
        if len(pvd) < 190 or pvd[1:6] != b"CD001":
            raise ISOError("PVD 主卷描述符校验失败。")
        self.volume_id = pvd[40:72].decode("ascii", errors="replace").strip()
        root_rec = pvd[156:190]
        self.root_lba = struct.unpack_from("<I", root_rec, 2)[0]
        self.root_size = struct.unpack_from("<I", root_rec, 10)[0]

    def _parse_dir_records(self, dir_lba: int, dir_size: int, prefix: str) -> list[ISOEntry]:
        n_sectors = max(1, (dir_size + USER_SECTOR_SIZE - 1) // USER_SECTOR_SIZE)
        raw = self._read_sectors(dir_lba, n_sectors)
        entries: list[ISOEntry] = []
        pos = 0
        while pos < len(raw):
            rlen = raw[pos]
            if rlen == 0:
                next_sec = ((pos // USER_SECTOR_SIZE) + 1) * USER_SECTOR_SIZE
                if next_sec >= len(raw):
                    break
                pos = next_sec
                continue
            if pos + 33 > len(raw):
                break
            lba = struct.unpack_from("<I", raw, pos + 2)[0]
            size = struct.unpack_from("<I", raw, pos + 10)[0]
            flags = raw[pos + 25]
            nlen = raw[pos + 32]
            name_bytes = raw[pos + 33 : pos + 33 + nlen]
            pos += rlen

            # 跳过 `.` (\x00) 与 `..` (\x01)
            if name_bytes in (b"\x00", b"\x01"):
                continue

            clean_name = _normalize_iso_name(name_bytes.decode("ascii", errors="replace"))
            rel_path = f"{prefix}/{clean_name}" if prefix else clean_name
            is_dir = bool(flags & 0x02)
            entry = ISOEntry(path=rel_path, lba=lba, size=size, is_dir=is_dir)
            entries.append(entry)
            if is_dir:
                entries.extend(self._parse_dir_records(lba, size, rel_path))
        return entries

    def parse_entries(self) -> list[ISOEntry]:
        return self._parse_dir_records(self.root_lba, self.root_size, "")

    def read_file(self, entry: ISOEntry) -> bytes:
        if entry.is_dir:
            raise ISOError(f"不能作为文件读取目录条目：{entry.path}")
        if entry.size == 0:
            return b""
        n_sectors = (entry.size + USER_SECTOR_SIZE - 1) // USER_SECTOR_SIZE
        raw = self._read_sectors(entry.lba, n_sectors)
        return raw[: entry.size]

    def read_system_cnf(self) -> tuple[str, str]:
        """读取 SYSTEM.CNF 内容并解析 BOOT 编号（如 SLPS_001.02）。"""
        for entry in self.parse_entries():
            if not entry.is_dir and entry.path.upper() == "SYSTEM.CNF":
                text = self.read_file(entry).decode("ascii", errors="replace")
                boot_id = ""
                for line in text.splitlines():
                    if line.strip().upper().startswith("BOOT"):
                        _, _, rhs = line.partition("=")
                        boot_part = rhs.strip().replace("\\", "/").split("/")[-1]
                        boot_id = _normalize_iso_name(boot_part)
                        break
                return text, boot_id
        return "", ""

    def extract_all(
        self,
        out_dir: Path,
        skip_large_dummy: bool = False,
        dummy_threshold_bytes: int = 20 * 1024 * 1024,
    ) -> tuple[list[ISOEntry], dict[str, object]]:
        """提取光盘所有文件至 out_dir，并在 out_dir/disc_layout.json 记录完整布局。"""
        out_dir.mkdir(parents=True, exist_ok=True)
        entries = self.parse_entries()
        _cnf_text, boot_id = self.read_system_cnf()

        # 按 LBA 升序提取以提升大镜像顺序读取效率
        file_entries = sorted((e for e in entries if not e.is_dir), key=lambda e: e.lba)
        with self.disc_path.open("rb") as f:
            for entry in file_entries:
                target = out_dir / entry.path
                target.parent.mkdir(parents=True, exist_ok=True)
                if skip_large_dummy and "DUM" in entry.path.upper() and entry.size >= dummy_threshold_bytes:
                    continue
                remaining = entry.size
                cur_lba = entry.lba
                with target.open("wb") as out_f:
                    while remaining > 0:
                        f.seek(cur_lba * self.sector_size + self.user_offset)
                        chunk = f.read(USER_SECTOR_SIZE)
                        if not chunk:
                            break
                        take = min(USER_SECTOR_SIZE, remaining)
                        out_f.write(chunk[:take])
                        remaining -= take
                        cur_lba += 1

        layout: dict[str, object] = {
            "source_disc": self.disc_path.name,
            "sector_size": self.sector_size,
            "user_offset": self.user_offset,
            "volume_id": self.volume_id,
            "boot_id": boot_id,
            "file_count": len(file_entries),
            "files": [asdict(e) for e in entries],
        }
        layout_path = out_dir / "disc_layout.json"
        layout_path.write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
        return entries, layout


def patch_file_in_place(
    bin_path: Path,
    entry: ISOEntry,
    new_data: bytes,
    sector_size: int = RAW_SECTOR_SIZE,
    user_offset: int = MODE2_USER_OFFSET,
) -> None:
    """在已分配扇区空间内原地回写 PS1 镜像文件（保留扇区头/尾结构）。"""
    max_sectors = max(1, (entry.size + USER_SECTOR_SIZE - 1) // USER_SECTOR_SIZE)
    max_bytes = max_sectors * USER_SECTOR_SIZE
    if len(new_data) > max_bytes:
        raise ISOError(
            f"回写文件 {entry.path} 超出原分配扇区容量（{len(new_data)} > {max_bytes} 字节），"
            "请使用 mkpsxiso.xml 重新封装镜像。"
        )

    padded = new_data + (b"\x00" * (max_bytes - len(new_data)))
    with bin_path.open("r+b") as f:
        for s in range(max_sectors):
            f.seek((entry.lba + s) * sector_size + user_offset)
            start = s * USER_SECTOR_SIZE
            f.write(padded[start : start + USER_SECTOR_SIZE])


def generate_mkpsxiso_xml(
    layout: dict[str, object],
    files_root: Path,
    xml_path: Path,
    out_bin_name: str = "patched.bin",
    out_cue_name: str = "patched.cue",
) -> Path:
    """根据 disc_layout.json 生成标准 mkpsxiso 重建清单 XML。"""
    iso_project = ET.Element("iso_project", image_name=out_bin_name, cue_sheet=out_cue_name)
    track = ET.SubElement(iso_project, "track", type="data")
    identifiers = ET.SubElement(track, "identifiers")
    vol_id = str(layout.get("volume_id") or "DUSKPORT_PS1")
    ET.SubElement(identifiers, "system").text = "PLAYSTATION"
    ET.SubElement(identifiers, "volume").text = vol_id[:32]
    dir_tree = ET.SubElement(track, "directory_tree")

    raw_files = layout.get("files", [])
    assert isinstance(raw_files, list)
    dir_nodes: dict[tuple[str, ...], ET.Element] = {(): dir_tree}

    def _get_or_create_dir(parts: tuple[str, ...]) -> ET.Element:
        if parts in dir_nodes:
            return dir_nodes[parts]
        parent = _get_or_create_dir(parts[:-1])
        node = ET.SubElement(parent, "dir", name=parts[-1])
        dir_nodes[parts] = node
        return node

    for item in raw_files:
        if not isinstance(item, dict) or item.get("is_dir"):
            continue
        rel_path = str(item["path"]).replace("\\", "/").strip("/")
        if not rel_path:
            continue
        src_path = files_root / rel_path
        if not src_path.is_file():
            continue
        parts = tuple(p for p in rel_path.split("/") if p)
        parent_node = _get_or_create_dir(parts[:-1])
        ET.SubElement(
            parent_node,
            "file",
            name=parts[-1],
            type="data",
            source=src_path.as_posix(),
        )

    tree = ET.ElementTree(iso_project)
    ET.indent(tree, space="  ")
    xml_path.parent.mkdir(parents=True, exist_ok=True)
    tree.write(xml_path, encoding="utf-8", xml_declaration=True)
    return xml_path
