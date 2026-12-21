"""基于 dumpsxiso + mkpsxiso 的 PS1 光盘无损重建与校验工具链。

流程：
1. 使用 `dumpsxiso` 对原版 `.bin` 镜像无损导出文件树、Sony License 与保留原始扇区类型
   （`mixed`/`str`/`xa`）的 XML 布局脚本；
2. 仅将补丁目录（overlay）中的文件精确覆写进 XML 对应的 `<file source="...">`，完整保留
   目录嵌套结构、`<license>`、`<identifiers>` 及所有未改文件属性；
3. 使用 `mkpsxiso` 重建 `.bin/.cue`（自动经纯 ASCII 暂存路径中转以规避 Windows 下
   第三方 CLI 的中文路径代码页兼容问题），并规范化 `.cue` 首行 `FILE` 引用；
4. 使用纯 Python `PS1DiscImage` 与 `CDBArchive` 对重建镜像进行字节级 SHA-256 与结构校验。
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .cdb import CDBArchive, CDBError
from .iso9660 import ISOError, PS1DiscImage

DEFAULT_IGNORED_TOP_FILES = frozenset(
    {
        "mkpsxiso.xml",
        "patch_info.json",
        "disc_layout.xml",
        "rebuild.xml",
        "rebuild_report.json",
    }
)
DEFAULT_IGNORED_TOP_SUFFIXES = frozenset({".bin", ".cue", ".iso", ".img"})


class PS1DiscRebuildError(RuntimeError):
    """PS1 光盘镜像无损重建或校验异常。"""


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _is_ascii_path(path: Path) -> bool:
    try:
        str(path).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def find_psxiso_tools() -> tuple[Path | None, Path | None]:
    """查找本机 `dumpsxiso` 与 `mkpsxiso` 可执行文件路径。"""

    def _find_one(name: str) -> Path | None:
        found = shutil.which(name)
        if found:
            return Path(found).resolve()
        local_app_data = os.environ.get("LOCALAPPDATA", "")
        candidates: list[Path] = []
        if local_app_data:
            base = Path(local_app_data) / "Programs" / "mkpsxiso"
            candidates.extend(
                [
                    base / f"{name}.exe",
                    base / "bin" / f"{name}.exe",
                    base / name,
                    base / "bin" / name,
                ]
            )
        for cand in candidates:
            if cand.is_file():
                return cand.resolve()
        return None

    return _find_one("dumpsxiso"), _find_one("mkpsxiso")


def normalize_cue_file(cue_path: Path, bin_filename: str) -> None:
    """将 `.cue` 中的 `FILE "..." BINARY` 规范化为同目录裸文件名。"""
    if not cue_path.is_file():
        raise PS1DiscRebuildError(f"CUE 文件不存在：{cue_path}")
    text = cue_path.read_text(encoding="utf-8", errors="replace")
    replacement = f'FILE "{bin_filename}" BINARY'
    new_text, count = re.subn(
        r'^\s*FILE\s+"[^"]*"\s+BINARY\s*$',
        replacement,
        text,
        count=1,
        flags=re.IGNORECASE | re.MULTILINE,
    )
    if count == 0:
        new_text, count = re.subn(
            r"^\s*FILE\s+\S+\s+BINARY\s*$",
            replacement,
            text,
            count=1,
            flags=re.IGNORECASE | re.MULTILINE,
        )
    if count == 0:
        raise PS1DiscRebuildError(f"未在 CUE 文件中找到可规范化的 FILE ... BINARY 行：{cue_path}")
    cue_path.write_text(new_text, encoding="utf-8", newline="\n")


def _extract_cue_bin_name(cue_path: Path) -> str:
    text = cue_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'^\s*FILE\s+"([^"]+)"\s+BINARY\s*$', text, flags=re.IGNORECASE | re.MULTILINE)
    if m:
        return m.group(1)
    m2 = re.search(r"^\s*FILE\s+(\S+)\s+BINARY\s*$", text, flags=re.IGNORECASE | re.MULTILINE)
    if m2:
        return m2.group(1)
    return ""


def _normalize_iso_rel_key(rel_path: str) -> str:
    """归一化 ISO9660 相对路径用于匹配（忽略 dumpsxiso 给无扩展名文件附加的末尾 `.`）。"""
    parts = [p.rstrip(".") for p in rel_path.replace("\\", "/").strip("/").split("/") if p]
    return "/".join(parts).lower()


def _collect_xml_file_nodes(dir_tree: ET.Element) -> tuple[dict[str, tuple[str, ET.Element]], dict[str, int]]:
    """递归遍历 `<directory_tree>`，建立归一化小写光盘路径到 `<file>` 元素的映射。"""
    mapping: dict[str, tuple[str, ET.Element]] = {}
    type_counts: dict[str, int] = {}

    def _walk(node: ET.Element, prefix: str) -> None:
        for child in node:
            tag = child.tag.lower()
            if tag == "dir":
                dname = str(child.attrib.get("name", "")).strip("/\\")
                sub_prefix = f"{prefix}/{dname}" if prefix else dname
                _walk(child, sub_prefix)
            elif tag == "file":
                fname = str(child.attrib.get("name", "")).strip("/\\")
                rel = f"{prefix}/{fname}" if prefix else fname
                key = _normalize_iso_rel_key(rel)
                ftype = str(child.attrib.get("type", "data")).lower()
                type_counts[ftype] = type_counts.get(ftype, 0) + 1
                mapping[key] = (rel, child)

    _walk(dir_tree, "")
    return mapping, type_counts


def _collect_overlay_files(
    overlay_dir: Path,
    ignore_top_files: set[str] | None = None,
) -> list[tuple[str, Path]]:
    """收集补丁目录下所有待覆盖文件，跳过顶层元数据与输出镜像文件。"""
    ignored_names = {n.lower() for n in DEFAULT_IGNORED_TOP_FILES}
    if ignore_top_files:
        ignored_names.update(n.lower() for n in ignore_top_files)

    result: list[tuple[str, Path]] = []
    for path in sorted(overlay_dir.rglob("*")):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(overlay_dir).parts
        if len(rel_parts) == 1:
            low_name = path.name.lower()
            if low_name in ignored_names or path.suffix.lower() in DEFAULT_IGNORED_TOP_SUFFIXES:
                continue
        rel_posix = "/".join(rel_parts)
        result.append((rel_posix, path))
    return result


def patch_dumpsxiso_xml(
    base_xml: Path,
    out_xml: Path,
    overlay_dir: Path,
    *,
    ignore_top_files: set[str] | None = None,
    out_bin_name: str | None = None,
    out_cue_name: str | None = None,
    source_mapper: dict[str, Path] | None = None,
) -> list[dict[str, Any]]:
    """在 `dumpsxiso` 生成的 XML 上精确覆写补丁文件 `source`，保留原盘全部属性。"""
    if not base_xml.is_file():
        raise PS1DiscRebuildError(f"基准 XML 不存在：{base_xml}")
    if not overlay_dir.is_dir():
        raise PS1DiscRebuildError(f"补丁目录不存在：{overlay_dir}")

    tree = ET.parse(base_xml)
    root = tree.getroot()
    if out_bin_name is not None:
        root.attrib["image_name"] = out_bin_name
    if out_cue_name is not None:
        root.attrib["cue_sheet"] = out_cue_name

    dir_tree = root.find(".//directory_tree")
    if dir_tree is None:
        raise PS1DiscRebuildError(f"XML 缺少 <directory_tree> 节点：{base_xml}")

    xml_map, _type_counts = _collect_xml_file_nodes(dir_tree)
    overlay_files = _collect_overlay_files(overlay_dir, ignore_top_files=ignore_top_files)
    if not overlay_files:
        raise PS1DiscRebuildError(f"补丁目录中未找到任何可覆写的光盘文件：{overlay_dir}")

    missing: list[str] = []
    patched_records: list[dict[str, Any]] = []
    for rel_posix, patch_path in overlay_files:
        key = _normalize_iso_rel_key(rel_posix)
        if key not in xml_map:
            missing.append(rel_posix)
            continue
        disc_rel, elem = xml_map[key]
        mapped_src = source_mapper[key] if source_mapper and key in source_mapper else patch_path
        elem.attrib["source"] = str(mapped_src)
        patched_records.append(
            {
                "disc_path": disc_rel,
                "patch_file": str(patch_path),
                "xml_type": str(elem.attrib.get("type", "data")),
                "size_bytes": patch_path.stat().st_size,
                "sha256": _sha256_file(patch_path),
            }
        )

    if missing:
        raise PS1DiscRebuildError(
            "补丁目录中存在无法匹配原盘 XML 的文件：" + ", ".join(missing)
        )

    ET.indent(tree, space="  ")
    out_xml.parent.mkdir(parents=True, exist_ok=True)
    tree.write(out_xml, encoding="utf-8", xml_declaration=True)
    return patched_records


def _validate_cdb_bytes(data: bytes, disc_path: str) -> dict[str, Any]:
    with tempfile.NamedTemporaryFile(suffix=".CDB", delete=False) as tf:
        tmp_path = Path(tf.name)
        tf.write(data)
    try:
        chunks = CDBArchive.list_chunks(tmp_path)
        return {
            "cdb_valid": True,
            "slot_count": len(chunks),
            "valid_slots": sum(1 for c in chunks if c.sector_count > 0),
        }
    except CDBError as exc:
        raise PS1DiscRebuildError(f"重建镜像中的 CDB 容器校验失败（{disc_path}）：{exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)


def verify_rebuilt_disc(
    out_bin: Path,
    out_cue: Path,
    patched_records: list[dict[str, Any]],
    expected_file_count: int | None = None,
) -> dict[str, Any]:
    """使用纯 Python `PS1DiscImage` 核验重建后的 PS1 镜像完整性与覆盖字节一致性。"""
    if not out_bin.is_file() or out_bin.stat().st_size == 0:
        raise PS1DiscRebuildError(f"重建后的 BIN 镜像不存在或为空：{out_bin}")
    if not out_cue.is_file() or out_cue.stat().st_size == 0:
        raise PS1DiscRebuildError(f"重建后的 CUE 文件不存在或为空：{out_cue}")

    cue_target = _extract_cue_bin_name(out_cue)
    if cue_target != out_bin.name:
        raise PS1DiscRebuildError(
            f"CUE 引用文件名不一致：CUE={cue_target!r}，期望={out_bin.name!r}"
        )

    try:
        disc = PS1DiscImage(out_bin)
        entries = disc.parse_entries()
        _cnf_text, boot_id = disc.read_system_cnf()
    except ISOError as exc:
        raise PS1DiscRebuildError(f"重建镜像 ISO9660 解析失败：{exc}") from exc

    file_entries = [e for e in entries if not e.is_dir]
    if expected_file_count is not None and len(file_entries) != expected_file_count:
        raise PS1DiscRebuildError(
            f"重建镜像文件数量不一致：实际 {len(file_entries)}，预期 {expected_file_count}"
        )

    entry_map = {_normalize_iso_rel_key(e.path): e for e in file_entries}
    verified_patches: list[dict[str, Any]] = []
    for rec in patched_records:
        disc_path = str(rec["disc_path"])
        key = _normalize_iso_rel_key(disc_path)
        if key not in entry_map:
            raise PS1DiscRebuildError(f"重建镜像中缺少已覆写文件：{disc_path}")
        entry = entry_map[key]
        data = disc.read_file(entry)
        actual_sha = _sha256_bytes(data)
        expected_size = int(rec["size_bytes"])
        expected_sha = str(rec["sha256"])
        if len(data) != expected_size or actual_sha != expected_sha:
            raise PS1DiscRebuildError(
                f"覆写文件校验失败：{disc_path} "
                f"(size {len(data)} != {expected_size}, sha256 {actual_sha[:12]} != {expected_sha[:12]})"
            )
        detail: dict[str, Any] = {
            "disc_path": entry.path,
            "lba": entry.lba,
            "size_bytes": len(data),
            "sha256": actual_sha,
            "xml_type": rec.get("xml_type", "data"),
            "match": True,
        }
        if entry.path.upper().endswith(".CDB"):
            detail.update(_validate_cdb_bytes(data, entry.path))
        verified_patches.append(detail)

    return {
        "out_bin": str(out_bin),
        "out_cue": str(out_cue),
        "bin_size_bytes": out_bin.stat().st_size,
        "sector_size": disc.sector_size,
        "user_offset": disc.user_offset,
        "volume_id": disc.volume_id,
        "boot_id": boot_id,
        "file_count": len(file_entries),
        "cue_file_ref": cue_target,
        "patched_files": verified_patches,
    }


def _run_tool(cmd: list[str], cwd: Path, tool_name: str) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        tail_out = "\n".join((proc.stdout or "").splitlines()[-20:])
        tail_err = "\n".join((proc.stderr or "").splitlines()[-20:])
        raise PS1DiscRebuildError(
            f"{tool_name} 执行失败（退出码 {proc.returncode}）。\n"
            f"命令：{' '.join(cmd)}\nstdout:\n{tail_out}\nstderr:\n{tail_err}"
        )
    return proc


def _resolve_ascii_stage_root(preferred: Path) -> Path:
    """选择纯 ASCII 的暂存目录根，规避 Windows 下 mkpsxiso/dumpsxiso 的非 ASCII 路径兼容问题。"""
    if _is_ascii_path(preferred):
        return preferred
    # 尝试使用项目根目录下的 workspace/_psxiso_stage（通常为 ASCII）
    for parent in preferred.parents:
        if parent.name.lower() == "workspace" and _is_ascii_path(parent):
            return parent / "_psxiso_stage"
    # 兜底使用系统 TEMP（若仍含非 ASCII，则直接退回 preferred 并尝试运行）
    temp_root = Path(tempfile.gettempdir()) / "duskport_psxiso_stage"
    if _is_ascii_path(temp_root):
        return temp_root
    return preferred


def rebuild_ps1_disc(
    source_disc: Path,
    overlay_dir: Path,
    out_bin: Path,
    out_cue: Path,
    work_dir: Path,
    *,
    dumpsxiso_bin: Path | None = None,
    mkpsxiso_bin: Path | None = None,
    reuse_dump: bool = False,
) -> dict[str, Any]:
    """执行完整的 PS1 光盘无损解包、XML 精确覆写、重打包与完整性校验流程。"""
    if not source_disc.is_file():
        raise PS1DiscRebuildError(f"原版 PS1 光盘镜像不存在：{source_disc}")
    if not overlay_dir.is_dir():
        raise PS1DiscRebuildError(f"补丁目录不存在：{overlay_dir}")

    auto_dump, auto_mk = find_psxiso_tools()
    dumpsxiso_exe = dumpsxiso_bin or auto_dump
    mkpsxiso_exe = mkpsxiso_bin or auto_mk
    if dumpsxiso_exe is None or not Path(dumpsxiso_exe).is_file():
        raise PS1DiscRebuildError("未找到 dumpsxiso，请先安装 mkpsxiso v2.30 并加入 PATH。")
    if mkpsxiso_exe is None or not Path(mkpsxiso_exe).is_file():
        raise PS1DiscRebuildError("未找到 mkpsxiso，请先安装 mkpsxiso v2.30 并加入 PATH。")

    work_dir.mkdir(parents=True, exist_ok=True)
    out_bin.parent.mkdir(parents=True, exist_ok=True)
    out_cue.parent.mkdir(parents=True, exist_ok=True)

    # 判断是否需要纯 ASCII 中转目录
    need_ascii_stage = any(
        not _is_ascii_path(p) for p in (source_disc, overlay_dir, out_bin, out_cue, work_dir)
    )
    if need_ascii_stage:
        stage_root = _resolve_ascii_stage_root(work_dir)
        stage_id = _sha256_bytes(str(work_dir.resolve()).encode("utf-8"))[:10]
        run_dir = stage_root / stage_id
    else:
        run_dir = work_dir

    dump_files_dir = run_dir / "dump_files"
    base_xml = run_dir / "disc_layout.xml"
    rebuild_xml = run_dir / "rebuild.xml"
    overlay_stage_dir = run_dir / "overlay_stage"
    run_dir.mkdir(parents=True, exist_ok=True)

    # 1. dumpsxiso 无损导出原盘
    if not (reuse_dump and base_xml.is_file() and dump_files_dir.is_dir()):
        if dump_files_dir.exists():
            shutil.rmtree(dump_files_dir)
        dump_files_dir.mkdir(parents=True, exist_ok=True)
        if need_ascii_stage and not _is_ascii_path(source_disc):
            src_stage = run_dir / f"source_disc{source_disc.suffix.lower() or '.bin'}"
            _link_or_copy(source_disc, src_stage)
            dump_input = src_stage
        else:
            dump_input = source_disc
        _run_tool(
            [str(dumpsxiso_exe), "-q", "-x", str(dump_files_dir), "-s", str(base_xml), str(dump_input)],
            cwd=run_dir,
            tool_name="dumpsxiso",
        )

    # 读取基准 XML 统计信息
    base_tree = ET.parse(base_xml)
    base_root = base_tree.getroot()
    has_license = base_root.find(".//license") is not None
    base_dir_tree = base_root.find(".//directory_tree")
    if base_dir_tree is None:
        raise PS1DiscRebuildError(f"dumpsxiso 生成的 XML 缺少 <directory_tree>：{base_xml}")
    _xml_map, type_counts = _collect_xml_file_nodes(base_dir_tree)
    expected_file_count = sum(type_counts.values())

    # 2. 准备补丁文件 ASCII 暂存映射（如需要）并覆写 XML
    source_mapper: dict[str, Path] = {}
    if need_ascii_stage:
        if overlay_stage_dir.exists():
            shutil.rmtree(overlay_stage_dir)
        for rel_posix, patch_path in _collect_overlay_files(overlay_dir):
            dst = overlay_stage_dir / Path(rel_posix)
            _link_or_copy(patch_path, dst)
            source_mapper[_normalize_iso_rel_key(rel_posix)] = dst

    tmp_bin_name = "rebuilt.bin" if need_ascii_stage else out_bin.name
    tmp_cue_name = "rebuilt.cue" if need_ascii_stage else out_cue.name
    patched_records = patch_dumpsxiso_xml(
        base_xml,
        rebuild_xml,
        overlay_dir,
        out_bin_name=tmp_bin_name,
        out_cue_name=tmp_cue_name,
        source_mapper=source_mapper if need_ascii_stage else None,
    )

    # 3. mkpsxiso 重打包
    tmp_bin = out_bin if not need_ascii_stage else (run_dir / tmp_bin_name)
    tmp_cue = out_cue if not need_ascii_stage else (run_dir / tmp_cue_name)
    _run_tool(
        [
            str(mkpsxiso_exe),
            "-y",
            "-q",
            "-o",
            str(tmp_bin),
            "-c",
            str(tmp_cue),
            str(rebuild_xml),
        ],
        cwd=run_dir,
        tool_name="mkpsxiso",
    )

    if need_ascii_stage:
        if tmp_bin.resolve() != out_bin.resolve():
            shutil.move(str(tmp_bin), str(out_bin))
        if tmp_cue.resolve() != out_cue.resolve():
            shutil.move(str(tmp_cue), str(out_cue))
        # 保留权威 XML 到 work_dir 供检查
        if work_dir.resolve() != run_dir.resolve():
            shutil.copy2(base_xml, work_dir / "disc_layout.xml")
            shutil.copy2(rebuild_xml, work_dir / "rebuild.xml")
            src_stage = run_dir / f"source_disc{source_disc.suffix.lower() or '.bin'}"
            if src_stage.exists():
                src_stage.unlink()

    # 4. 规范化 .cue 引用为最终 .bin 裸文件名
    normalize_cue_file(out_cue, out_bin.name)

    # 5. 使用纯 Python PS1DiscImage 与 CDBArchive 全面校验
    report = verify_rebuilt_disc(
        out_bin,
        out_cue,
        patched_records,
        expected_file_count=expected_file_count,
    )
    report.update(
        {
            "source_disc": str(source_disc),
            "source_disc_size_bytes": source_disc.stat().st_size,
            "has_license": has_license,
            "xml_type_counts": type_counts,
            "base_xml": str(work_dir / "disc_layout.xml"),
            "rebuild_xml": str(work_dir / "rebuild.xml"),
            "out_bin_sha256": _sha256_file(out_bin),
            "used_ascii_stage": need_ascii_stage,
            "ascii_stage_dir": str(run_dir) if need_ascii_stage else "",
        }
    )
    return report
