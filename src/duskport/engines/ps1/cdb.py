"""纯 Python 《黄昏症候群》系列 .CDB 容器解包与严格槽位对齐回封器。

实证结构：
- 第 0 扇区（前 2048 字节）为小端 4 字节 `<HH` 索引表 `(sector_offset, sector_count)`；
- 允许中间出现 `sector_count == 0` 的空槽位，遇 `(0, 0)` 终止；
- 每个有效子块位于 `sector_offset * 2048`，长度为 `sector_count * 2048` 字节。
"""

from __future__ import annotations

import json
import struct
from dataclasses import asdict, dataclass
from pathlib import Path

CDB_SECTOR_SIZE = 2048


class CDBError(RuntimeError):
    """CDB 归档解析或回封异常。"""


@dataclass
class CDBChunk:
    index: int
    sector_offset: int
    sector_count: int


class CDBArchive:
    @staticmethod
    def list_chunks(cdb_path: Path) -> list[CDBChunk]:
        if not cdb_path.is_file():
            raise CDBError(f"CDB 文件不存在：{cdb_path}")
        file_size = cdb_path.stat().st_size
        if file_size < CDB_SECTOR_SIZE:
            raise CDBError(f"CDB 文件小于单扇区（{file_size} 字节）：{cdb_path.name}")

        with cdb_path.open("rb") as f:
            header = f.read(CDB_SECTOR_SIZE)

        chunks: list[CDBChunk] = []
        for idx in range(CDB_SECTOR_SIZE // 4):
            sec_off, sec_cnt = struct.unpack_from("<HH", header, idx * 4)
            if sec_off == 0 and sec_cnt == 0:
                break
            if sec_off == 0 and sec_cnt > 0:
                raise CDBError(f"CDB 索引越界（槽位 {idx} 指向第 0 扇区头）：{cdb_path.name}")
            byte_end = (sec_off + sec_cnt) * CDB_SECTOR_SIZE
            if byte_end > file_size:
                raise CDBError(
                    f"CDB 槽位 {idx} 超出文件末尾（{byte_end} > {file_size}）：{cdb_path.name}"
                )
            chunks.append(CDBChunk(index=idx, sector_offset=sec_off, sector_count=sec_cnt))

        if not chunks:
            raise CDBError(f"CDB 第 0 扇区未发现有效 `<HH` 索引项：{cdb_path.name}")
        return chunks

    @staticmethod
    def extract_all(cdb_path: Path, out_dir: Path) -> list[Path]:
        chunks = CDBArchive.list_chunks(cdb_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        extracted: list[Path] = []
        manifest_entries: list[dict[str, object]] = []

        with cdb_path.open("rb") as f:
            for ch in chunks:
                entry: dict[str, object] = asdict(ch)
                if ch.sector_count == 0:
                    entry["filename"] = ""
                    manifest_entries.append(entry)
                    continue
                f.seek(ch.sector_offset * CDB_SECTOR_SIZE)
                data = f.read(ch.sector_count * CDB_SECTOR_SIZE)
                out_name = f"chunk_{ch.index:03d}.bin"
                out_file = out_dir / out_name
                out_file.write_bytes(data)
                extracted.append(out_file)
                entry["filename"] = out_name
                manifest_entries.append(entry)

        manifest = {
            "source_cdb": cdb_path.name,
            "sector_size": CDB_SECTOR_SIZE,
            "slot_count": len(chunks),
            "valid_chunk_count": len(extracted),
            "slots": manifest_entries,
        }
        (out_dir / "cdb_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return extracted

    @staticmethod
    def pack_from_manifest(chunk_dir: Path, out_cdb_path: Path) -> int:
        """按 cdb_manifest.json 严格保留槽位号与 2048 字节扇区对齐回封 .CDB。"""
        manifest_path = chunk_dir / "cdb_manifest.json"
        if not manifest_path.is_file():
            raise CDBError(f"缺少 cdb_manifest.json：{chunk_dir}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        slots = manifest.get("slots", [])
        if len(slots) >= CDB_SECTOR_SIZE // 4:
            raise CDBError(f"CDB 槽位数过多，超出单扇区索引容量：{len(slots)}")

        header = bytearray(CDB_SECTOR_SIZE)
        body = bytearray()
        cur_sector = 1
        written_count = 0

        for slot in slots:
            idx = int(slot["index"])
            filename = str(slot.get("filename") or "")
            if not filename:
                # 保留空槽位偏移（count=0），避免改变后续槽位索引号
                struct.pack_into("<HH", header, idx * 4, cur_sector, 0)
                continue
            chunk_path = chunk_dir / filename
            if not chunk_path.is_file():
                raise CDBError(f"缺失 CDB 子块文件：{chunk_path}")
            raw = chunk_path.read_bytes()
            sec_cnt = max(1, (len(raw) + CDB_SECTOR_SIZE - 1) // CDB_SECTOR_SIZE)
            padded = raw + (b"\x00" * (sec_cnt * CDB_SECTOR_SIZE - len(raw)))
            struct.pack_into("<HH", header, idx * 4, cur_sector, sec_cnt)
            body.extend(padded)
            cur_sector += sec_cnt
            written_count += 1

        out_cdb_path.parent.mkdir(parents=True, exist_ok=True)
        out_cdb_path.write_bytes(bytes(header) + bytes(body))
        return written_count
