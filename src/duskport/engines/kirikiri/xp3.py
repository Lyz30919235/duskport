"""纯 Python Kirikiri2 / XP3 封包解包与标准回封器。"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

XP3_MAGIC = b"XP3\r\n \n\x1a\x8b\x67\x01"
FLAG_ENCRYPTED = 0x80000000
FLAG_COMPRESSED = 0x07


class XP3Error(RuntimeError):
    """XP3 封包解析或打包异常。"""


class EncryptedXP3Error(XP3Error):
    """检测到受专有加密壳保护的 XP3 条目。"""


@dataclass
class XP3Segment:
    is_compressed: bool
    offset: int
    raw_size: int
    packed_size: int


@dataclass
class XP3Entry:
    name: str
    flags: int
    raw_size: int
    packed_size: int
    adler32: int
    segments: list[XP3Segment]


DecryptHook = Callable[[str, bytes, int], bytes]


def is_xp3_file(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return f.read(len(XP3_MAGIC)) == XP3_MAGIC


def _parse_index(index_data: bytes) -> list[XP3Entry]:
    entries: list[XP3Entry] = []
    pos = 0
    total = len(index_data)
    while pos + 12 <= total:
        chunk_id = index_data[pos : pos + 4]
        (chunk_len,) = struct.unpack_from("<Q", index_data, pos + 4)
        pos += 12
        chunk_end = pos + chunk_len
        if chunk_end > total:
            raise XP3Error("XP3 索引块长度越界，文件可能已损坏或使用非标准索引头。")
        if chunk_id != b"File":
            pos = chunk_end
            continue

        sub = pos
        name = ""
        flags = 0
        raw_size = 0
        packed_size = 0
        adler32 = 0
        segments: list[XP3Segment] = []

        while sub + 12 <= chunk_end:
            sub_id = index_data[sub : sub + 4]
            (sub_len,) = struct.unpack_from("<Q", index_data, sub + 4)
            sub += 12
            sub_end = sub + sub_len
            if sub_end > chunk_end:
                raise XP3Error("XP3 子块长度越界。")

            if sub_id == b"info":
                flags, raw_size, packed_size, name_len = struct.unpack_from("<IQQH", index_data, sub)
                name_bytes = index_data[sub + 22 : sub + 22 + name_len * 2]
                name = name_bytes.decode("utf-16-le", errors="replace").replace("\\", "/")
            elif sub_id == b"segm":
                seg_pos = sub
                while seg_pos + 28 <= sub_end:
                    s_flags, s_off, s_raw, s_packed = struct.unpack_from("<IQQQ", index_data, seg_pos)
                    segments.append(
                        XP3Segment(
                            is_compressed=bool(s_flags & FLAG_COMPRESSED),
                            offset=s_off,
                            raw_size=s_raw,
                            packed_size=s_packed,
                        )
                    )
                    seg_pos += 28
            elif sub_id == b"adlr" and sub_len >= 4:
                (adler32,) = struct.unpack_from("<I", index_data, sub)
            sub = sub_end

        if name:
            entries.append(
                XP3Entry(
                    name=name,
                    flags=flags,
                    raw_size=raw_size,
                    packed_size=packed_size,
                    adler32=adler32,
                    segments=segments,
                )
            )
        pos = chunk_end
    return entries


class XP3Archive:
    """标准未加密 XP3 读写器（遇专有加密标志时抛出清晰诊断并预留 decrypt_hook）。"""

    @staticmethod
    def list_entries(xp3_path: Path) -> list[XP3Entry]:
        with xp3_path.open("rb") as f:
            magic = f.read(len(XP3_MAGIC))
            if magic != XP3_MAGIC:
                raise XP3Error(f"不是合法的 XP3 文件：{xp3_path.name}")
            (index_offset,) = struct.unpack("<Q", f.read(8))
            f.seek(index_offset)
            flag_byte = f.read(1)
            if not flag_byte:
                raise XP3Error("XP3 索引偏移超出文件末尾。")
            compressed = flag_byte[0] != 0
            if compressed:
                packed_len, raw_len = struct.unpack("<QQ", f.read(16))
                packed = f.read(packed_len)
                index_data = zlib.decompress(packed)
                if len(index_data) != raw_len:
                    raise XP3Error("XP3 索引解压后长度不匹配。")
            else:
                (raw_len,) = struct.unpack("<Q", f.read(8))
                index_data = f.read(raw_len)
        return _parse_index(index_data)

    @staticmethod
    def extract_all(
        xp3_path: Path,
        out_dir: Path,
        decrypt_hook: DecryptHook | None = None,
    ) -> list[Path]:
        entries = XP3Archive.list_entries(xp3_path)
        out_dir.mkdir(parents=True, exist_ok=True)
        base = out_dir.resolve()
        extracted: list[Path] = []

        with xp3_path.open("rb") as f:
            for entry in entries:
                if (entry.flags & FLAG_ENCRYPTED) and decrypt_hook is None:
                    raise EncryptedXP3Error(
                        f"封包 {xp3_path.name} 中的条目 {entry.name} 带有加密标志。"
                        "请先通过合法方式解密或挂载自定义 decrypt_hook 插件。"
                    )
                rel = entry.name.lstrip("/").replace("\\", "/")
                target = (base / rel).resolve()
                if base != target and base not in target.parents:
                    raise XP3Error(f"检测到不安全的 XP3 内部路径：{entry.name}")

                parts: list[bytes] = []
                for seg in entry.segments:
                    f.seek(seg.offset)
                    chunk = f.read(seg.packed_size)
                    if seg.is_compressed:
                        chunk = zlib.decompress(chunk)
                    parts.append(chunk)
                data = b"".join(parts)

                if (entry.flags & FLAG_ENCRYPTED) and decrypt_hook is not None:
                    data = decrypt_hook(entry.name, data, entry.adler32)

                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                extracted.append(target)

        return extracted

    @staticmethod
    def pack_directory(
        src_dir: Path,
        out_xp3_path: Path,
        compress: bool = True,
    ) -> int:
        """将目录打包为标准 Kirikiri2 兼容 XP3 封包，返回写入条目数。"""
        files = sorted(p for p in src_dir.rglob("*") if p.is_file())
        out_xp3_path.parent.mkdir(parents=True, exist_ok=True)

        index_chunks: list[bytes] = []
        with out_xp3_path.open("wb") as f:
            f.write(XP3_MAGIC)
            f.write(struct.pack("<Q", 0))  # 预留索引偏移占位

            for file_path in files:
                rel_name = file_path.relative_to(src_dir).as_posix()
                raw = file_path.read_bytes()
                raw_size = len(raw)
                adler = zlib.adler32(raw) & 0xFFFFFFFF

                if compress and raw_size > 0:
                    payload = zlib.compress(raw, level=6)
                    use_compress = len(payload) < raw_size
                    if not use_compress:
                        payload = raw
                else:
                    payload = raw
                    use_compress = False

                data_offset = f.tell()
                f.write(payload)
                packed_size = len(payload)

                name_utf16 = rel_name.encode("utf-16-le")
                info_body = struct.pack("<IQQH", 0, raw_size, packed_size, len(rel_name)) + name_utf16
                info_chunk = b"info" + struct.pack("<Q", len(info_body)) + info_body

                segm_body = struct.pack(
                    "<IQQQ",
                    1 if use_compress else 0,
                    data_offset,
                    raw_size,
                    packed_size,
                )
                segm_chunk = b"segm" + struct.pack("<Q", len(segm_body)) + segm_body

                adlr_body = struct.pack("<I", adler)
                adlr_chunk = b"adlr" + struct.pack("<Q", len(adlr_body)) + adlr_body

                file_body = info_chunk + segm_chunk + adlr_chunk
                index_chunks.append(b"File" + struct.pack("<Q", len(file_body)) + file_body)

            index_offset = f.tell()
            index_raw = b"".join(index_chunks)
            index_packed = zlib.compress(index_raw, level=6)
            f.write(b"\x01")
            f.write(struct.pack("<QQ", len(index_packed), len(index_raw)))
            f.write(index_packed)

            f.seek(len(XP3_MAGIC))
            f.write(struct.pack("<Q", index_offset))

        return len(files)
