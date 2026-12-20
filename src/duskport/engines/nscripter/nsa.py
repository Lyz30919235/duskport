"""纯 Python NScripter nscript.dat (XOR 0x84) 编解码与标准 NSA 封包读写器。"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

NSCRIPT_XOR_KEY = 0x84


class NSAError(RuntimeError):
    """NSA / nscript.dat 解析或打包异常。"""


def decode_nscript_dat(raw: bytes) -> bytes:
    """解码 nscript.dat（标准单字节 XOR 0x84）。"""
    return bytes(b ^ NSCRIPT_XOR_KEY for b in raw)


def encode_nscript_dat(raw: bytes) -> bytes:
    """编码 0.txt 为 nscript.dat（XOR 0x84 自反）。"""
    return decode_nscript_dat(raw)


@dataclass
class NSAEntry:
    name: str
    comp_type: int
    offset: int
    packed_size: int
    raw_size: int


class NSAArchive:
    """标准大端序 NSA 封包读写器（首期支持 comp_type=0 未压缩存储；遇 SPB/LZSS 给出明确诊断）。"""

    @staticmethod
    def list_entries(nsa_path: Path) -> tuple[list[NSAEntry], int]:
        entries: list[NSAEntry] = []
        with nsa_path.open("rb") as f:
            header = f.read(6)
            if len(header) < 6:
                raise NSAError(f"NSA 文件头过短：{nsa_path.name}")
            file_count, data_offset = struct.unpack(">HI", header)
            for _ in range(file_count):
                name_bytes = bytearray()
                while True:
                    b = f.read(1)
                    if not b:
                        raise NSAError("NSA 索引文件名未以 \\0 结束。")
                    if b == b"\x00":
                        break
                    name_bytes.extend(b)
                meta = f.read(13)
                if len(meta) < 13:
                    raise NSAError("NSA 索引元数据截断。")
                comp_type, rel_offset, packed_size, raw_size = struct.unpack(">BIII", meta)
                name = name_bytes.decode("cp932", errors="replace").replace("\\", "/")
                entries.append(
                    NSAEntry(
                        name=name,
                        comp_type=comp_type,
                        offset=data_offset + rel_offset,
                        packed_size=packed_size,
                        raw_size=raw_size,
                    )
                )
        return entries, data_offset

    @staticmethod
    def extract_all(nsa_path: Path, out_dir: Path) -> list[Path]:
        entries, _ = NSAArchive.list_entries(nsa_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        base = out_dir.resolve()
        extracted: list[Path] = []

        with nsa_path.open("rb") as f:
            for entry in entries:
                if entry.comp_type != 0:
                    raise NSAError(
                        f"NSA 条目 {entry.name} 使用压缩类型 {entry.comp_type}（SPB/LZSS），"
                        "当前纯 Python 解析器仅内置 raw 模式，请先用 nsadec 解包该归档。"
                    )
                rel = entry.name.lstrip("/").replace("\\", "/")
                target = (base / rel).resolve()
                if base != target and base not in target.parents:
                    raise NSAError(f"检测到不安全的 NSA 内部路径：{entry.name}")
                f.seek(entry.offset)
                payload = f.read(entry.packed_size)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(payload)
                extracted.append(target)

        return extracted

    @staticmethod
    def pack_directory(src_dir: Path, out_nsa_path: Path) -> int:
        """将目录打包为标准 NSA 封包（comp_type=0，ONScripter-Jh 原生兼容），返回条目数。"""
        files = sorted(p for p in src_dir.rglob("*") if p.is_file())
        out_nsa_path.parent.mkdir(parents=True, exist_ok=True)

        records: list[tuple[bytes, bytes]] = []
        index_size = 6
        for fp in files:
            rel = fp.relative_to(src_dir).as_posix().replace("/", "\\")
            name_b = rel.encode("cp932", errors="replace") + b"\x00"
            data = fp.read_bytes()
            records.append((name_b, data))
            index_size += len(name_b) + 13

        with out_nsa_path.open("wb") as f:
            f.write(struct.pack(">HI", len(records), index_size))
            rel_offset = 0
            for name_b, data in records:
                f.write(name_b)
                size = len(data)
                f.write(struct.pack(">BIII", 0, rel_offset, size, size))
                rel_offset += size
            for _name_b, data in records:
                f.write(data)

        return len(records)
