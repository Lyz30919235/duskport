"""PlayStation 1 光盘镜像适配器（ISO9660 + CDB + TIM + 安全原地回写）。"""

from __future__ import annotations

import json
import shutil
from collections import defaultdict
from pathlib import Path

from duskport.engines.base import EngineAdapter
from duskport.models import DuskIRLine, EngineType

from .cdb import CDBArchive, CDBError
from .iso9660 import (
    ISOEntry,
    PS1DiscImage,
    detect_sector_geometry,
    generate_mkpsxiso_xml,
    patch_file_in_place,
)
from .saikai_script import extract_all_saikai_ir
from .text_probe import analyze_ps1_unpacked, apply_sjis_inplace, extract_sjis_entries

DISC_SUFFIXES = (".bin", ".iso", ".img")


def _find_disc_file(game_dir: Path) -> Path | None:
    if not game_dir.is_dir():
        return None
    candidates = sorted(
        p for p in game_dir.rglob("*") if p.is_file() and p.suffix.lower() in DISC_SUFFIXES
    )
    for cand in candidates:
        if detect_sector_geometry(cand) is not None:
            return cand
    return None


class PS1Adapter(EngineAdapter):
    engine_type = EngineType.PS1

    def detect(self, game_dir: Path) -> tuple[float, list[str]]:
        disc_path = _find_disc_file(game_dir)
        if disc_path is None:
            return 0.0, []
        evidence: list[str] = [f"命中 ISO9660 光盘镜像：{disc_path.name}"]
        score = 0.65
        try:
            disc = PS1DiscImage(disc_path)
            if disc.volume_id:
                evidence.append(f"光盘卷标：{disc.volume_id}")
            cnf_text, boot_id = disc.read_system_cnf()
            if cnf_text:
                score += 0.30
                evidence.append(f"存在 PS1 SYSTEM.CNF（启动编号：{boot_id or '未知'}）")
            file_names = {e.path.upper() for e in disc.parse_entries() if not e.is_dir}
            cdb_count = sum(1 for n in file_names if n.endswith(".CDB"))
            if cdb_count:
                evidence.append(f"检测到 .CDB 归档 {cdb_count} 个")
            if {"TWILIGHT", "SYNDROME", "SAIKAI"}.issubset(file_names):
                evidence.append("检测到 Spike 变体容器（TWILIGHT/SYNDROME/SAIKAI）")
        except Exception as exc:
            evidence.append(f"读取光盘元数据告警：{exc}")
        return min(score, 0.98), evidence

    def unpack(self, game_dir: Path, work_dir: Path) -> Path:
        disc_path = _find_disc_file(game_dir)
        if disc_path is None:
            raise FileNotFoundError(f"未在 {game_dir} 中找到合法的 PS1 光盘镜像。")

        unpacked_dir = work_dir / "unpacked"
        if unpacked_dir.exists():
            shutil.rmtree(unpacked_dir)
        iso_out = unpacked_dir / "iso"
        cdb_out_root = unpacked_dir / "cdb"

        disc = PS1DiscImage(disc_path)
        disc.extract_all(iso_out)

        # 记录原始镜像路径供 repack 使用
        meta_path = unpacked_dir / "ps1_source.json"
        meta_path.write_text(
            json.dumps(
                {
                    "disc_path": str(disc_path.resolve()),
                    "sector_size": disc.sector_size,
                    "user_offset": disc.user_offset,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        # 自动尝试解包全部 .CDB 归档
        skipped_cdbs: list[dict[str, str]] = []
        for cdb_file in sorted(p for p in iso_out.rglob("*") if p.is_file() and p.suffix.upper() == ".CDB"):
            rel_cdb = cdb_file.relative_to(iso_out).as_posix()
            try:
                CDBArchive.extract_all(cdb_file, cdb_out_root / rel_cdb)
            except CDBError as exc:
                skipped_cdbs.append({"path": rel_cdb, "reason": str(exc)})

        if skipped_cdbs:
            (unpacked_dir / "skipped_cdbs.json").write_text(
                json.dumps(skipped_cdbs, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        # 生成全景逆向分析报告至 work_dir
        analyze_ps1_unpacked(unpacked_dir, work_dir)
        return unpacked_dir

    def extract_ir(self, unpacked_dir: Path) -> list[DuskIRLine]:
        iso_dir = unpacked_dir / "iso"
        slps_saikai = iso_dir / "SLPS_028.50"
        syndrome_file = iso_dir / "SYNDROME"
        if slps_saikai.is_file() and syndrome_file.is_file():
            # 自动路由 Spike《黄昏症候群 再会篇》14 组 / 8,243 条剧本（跳过 BIOS 记忆卡受限串）
            lines, _summary = extract_all_saikai_ir(
                slps_saikai.read_bytes(),
                syndrome_file.read_bytes(),
            )
            return lines
        lines: list[DuskIRLine] = []
        for fp in sorted(p for p in iso_dir.rglob("*") if p.is_file() and p.name != "disc_layout.json"):
            data = fp.read_bytes()
            if data.startswith(b"PS-X EXE"):
                rel = f"iso/{fp.relative_to(iso_dir).as_posix()}"
                lines.extend(extract_sjis_entries(data, rel, min_chars=4))
        return lines

    def inject_ir(
        self,
        unpacked_dir: Path,
        lines: list[DuskIRLine],
        font_src: Path | None = None,
        max_line_width: int = 28,
    ) -> Path:
        modified_dir = unpacked_dir.parent / "modified"
        if modified_dir.exists():
            shutil.rmtree(modified_dir)
        shutil.copytree(unpacked_dir, modified_dir)

        by_file: dict[str, list[DuskIRLine]] = defaultdict(list)
        for ln in lines:
            if ln.dst.strip():
                by_file[ln.file].append(ln)

        overflow_warnings: list[str] = []
        total_applied = 0
        for rel_path, file_lines in by_file.items():
            target = modified_dir / rel_path
            if not target.is_file():
                continue
            new_bytes, applied, warns = apply_sjis_inplace(target.read_bytes(), file_lines)
            target.write_bytes(new_bytes)
            total_applied += applied
            overflow_warnings.extend(warns)

        report = {
            "applied_entries": total_applied,
            "warnings": overflow_warnings,
        }
        (modified_dir / "overflow_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return modified_dir

    def repack(self, modified_dir: Path, out_dir: Path) -> Path:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        src_meta_path = modified_dir / "ps1_source.json"
        iso_dir = modified_dir / "iso"
        layout_path = iso_dir / "disc_layout.json"
        if not src_meta_path.is_file() or not layout_path.is_file():
            raise FileNotFoundError("缺少 ps1_source.json 或 disc_layout.json，无法回封 PS1 镜像。")

        src_meta = json.loads(src_meta_path.read_text(encoding="utf-8"))
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
        orig_disc = Path(src_meta["disc_path"])
        sector_size = int(src_meta["sector_size"])
        user_offset = int(src_meta["user_offset"])

        # 若有修改过的 CDB 目录，先按 manifest 回封回 iso_dir
        cdb_root = modified_dir / "cdb"
        if cdb_root.is_dir():
            for manifest_path in sorted(cdb_root.rglob("cdb_manifest.json")):
                rel_cdb = manifest_path.parent.relative_to(cdb_root)
                CDBArchive.pack_from_manifest(manifest_path.parent, iso_dir / rel_cdb)

        # 生成目标镜像副本并按扇区原地补丁变更文件
        out_bin = out_dir / orig_disc.name
        shutil.copy2(orig_disc, out_bin)

        out_cue = out_dir / f"{orig_disc.stem}.cue"
        out_cue.write_text(
            f'FILE "{out_bin.name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n',
            encoding="utf-8",
        )

        # 导出 mkpsxiso.xml 供需要扩容扇区时重建
        generate_mkpsxiso_xml(
            layout,
            iso_dir,
            out_dir / "mkpsxiso.xml",
            out_bin_name=out_bin.name,
            out_cue_name=out_cue.name,
        )

        # 对存在且容量匹配的 PS-X EXE 执行原地扇区补丁
        for item in layout.get("files", []):
            if not isinstance(item, dict) or item.get("is_dir"):
                continue
            rel_path = str(item["path"])
            local_file = iso_dir / rel_path
            if not local_file.is_file():
                continue
            if rel_path.upper().endswith(".EXE") or rel_path.upper().startswith("SLPS"):
                entry = ISOEntry(
                    path=rel_path,
                    lba=int(item["lba"]),
                    size=int(item["size"]),
                    is_dir=False,
                )
                patch_file_in_place(
                    out_bin,
                    entry,
                    local_file.read_bytes(),
                    sector_size=sector_size,
                    user_offset=user_offset,
                )

        return out_dir
