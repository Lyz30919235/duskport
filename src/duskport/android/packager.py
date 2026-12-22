"""Android 双模式打包路由（<=1.5GB 一游一包独立 APK / >1.5GB 轻壳 + 分离数据包）。"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path
from typing import Literal

from duskport.ingest.catalog import compute_file_sha256, dir_size_bytes
from duskport.models import AndroidBuildSpec, BuildMode, EngineType, GameRecord

PS1_DISC_EXTENSIONS = {".bin", ".cue", ".chd", ".iso", ".img", ".pbp"}
HARDLINK_MIN_BYTES = 16 * 1024 * 1024


def _sanitize_package_suffix(game_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]", "_", game_id.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"g_{cleaned}"
    return cleaned[:48]


def link_or_copy_file(src: Path, dst: Path, hardlink_min_bytes: int = HARDLINK_MIN_BYTES) -> None:
    """大文件优先同盘硬链接以节省空间与拷贝耗时，跨盘或失败时自动回退为 copy2。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    if src.stat().st_size >= hardlink_min_bytes:
        try:
            os.link(src, dst)
            return
        except OSError:
            pass
    shutil.copy2(src, dst)


def collect_payload_files(source_dir: Path, engine: EngineType) -> list[tuple[Path, Path]]:
    """收集待打包文件列表 (绝对源路径, 目标相对路径)。

    对于 PS1 引擎，若目录中存在光盘镜像文件（.bin/.cue/.chd/.iso/.img/.pbp），
    自动仅选取镜像核心文件，过滤 PATCH_INFO.json / rebuild_report.json 等研发报告。
    """
    if not source_dir.is_dir():
        return []
    all_files = sorted(p for p in source_dir.rglob("*") if p.is_file())
    if engine == EngineType.PS1:
        disc_files = [p for p in all_files if p.suffix.lower() in PS1_DISC_EXTENSIONS]
        if disc_files:
            return [(p, p.relative_to(source_dir)) for p in disc_files]
    return [(p, p.relative_to(source_dir)) for p in all_files]


def copy_payload_tree(source_dir: Path, target_dir: Path, engine: EngineType) -> int:
    """清理目标目录并同步负载文件，返回总字节数。"""
    if target_dir.exists():
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    total = 0
    for src, rel in collect_payload_files(source_dir, engine):
        link_or_copy_file(src, target_dir / rel)
        total += src.stat().st_size
    return total


def generate_datapack_manifest(
    datapack_dir: Path,
    game_id: str,
    title: str,
    engine: str,
    manifest_path: Path,
) -> Path:
    """为分离数据包模式生成完整 SHA-256 校验清单。"""
    files_info: list[dict[str, object]] = []
    total_size = 0
    for fp in sorted(p for p in datapack_dir.rglob("*") if p.is_file()):
        if fp.resolve() == manifest_path.resolve():
            continue
        size = fp.stat().st_size
        total_size += size
        files_info.append(
            {
                "path": fp.relative_to(datapack_dir).as_posix(),
                "size_bytes": size,
                "sha256": compute_file_sha256(fp),
            }
        )

    manifest = {
        "schema_version": 1,
        "game_id": game_id,
        "title": title,
        "engine": engine,
        "total_size_bytes": total_size,
        "file_count": len(files_info),
        "files": files_info,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path


class AndroidPackager:
    def __init__(
        self,
        dist_dir: Path,
        standalone_max_mb: int = 1536,
        package_prefix: str = "com.duskport.game",
        default_abi: str = "arm64-v8a",
    ) -> None:
        self.dist_dir = dist_dir
        self.threshold_bytes = standalone_max_mb * 1024 * 1024
        self.package_prefix = package_prefix.rstrip(".")
        self.default_abi = default_abi

    def decide_mode(
        self,
        total_size_bytes: int,
        requested_mode: BuildMode = BuildMode.AUTO,
    ) -> Literal["standalone", "external"]:
        if requested_mode == BuildMode.STANDALONE:
            return "standalone"
        if requested_mode == BuildMode.EXTERNAL:
            return "external"
        return "standalone" if total_size_bytes <= self.threshold_bytes else "external"

    def stage(
        self,
        record: GameRecord,
        packed_dir: Path,
        requested_mode: BuildMode = BuildMode.AUTO,
        simulated_size_bytes: int | None = None,
        app_name: str | None = None,
        application_id: str | None = None,
        version_code: int = 1,
        version_name: str = "1.0.0",
        skip_staging_copy: bool = False,
    ) -> AndroidBuildSpec:
        """按体积阈值将回封游戏资源分发至对应打包模式目录，并输出 duskport_build.json。"""
        items = collect_payload_files(packed_dir, record.engine)
        if items:
            actual_size = sum(src.stat().st_size for src, _rel in items)
        else:
            actual_size = dir_size_bytes(packed_dir) if packed_dir.is_dir() else 0
        effective_size = simulated_size_bytes if simulated_size_bytes is not None else actual_size
        mode = self.decide_mode(effective_size, requested_mode)

        game_dist = self.dist_dir / record.game_id
        game_dist.mkdir(parents=True, exist_ok=True)

        app_id = (application_id or "").strip() or f"{self.package_prefix}.{_sanitize_package_suffix(record.game_id)}"
        final_app_name = (app_name or "").strip() or record.title
        manifest_path_str = ""

        if mode == "standalone":
            if skip_staging_copy and packed_dir.is_dir():
                payload_dir = packed_dir
            else:
                payload_dir = game_dist / "standalone_assets" / "game"
                copy_payload_tree(packed_dir, payload_dir, record.engine)
        else:
            payload_dir = game_dist / "datapack"
            copy_payload_tree(packed_dir, payload_dir, record.engine)
            manifest_path = generate_datapack_manifest(
                datapack_dir=payload_dir,
                game_id=record.game_id,
                title=final_app_name,
                engine=record.engine.value,
                manifest_path=payload_dir / "manifest.sha256.json",
            )
            manifest_path_str = str(manifest_path)

        spec = AndroidBuildSpec(
            game_id=record.game_id,
            app_name=final_app_name,
            application_id=app_id,
            engine=record.engine,
            pack_mode=mode,
            version_code=version_code,
            version_name=version_name,
            abi=self.default_abi,
            total_size_bytes=effective_size,
            threshold_bytes=self.threshold_bytes,
            payload_dir=str(payload_dir),
            datapack_manifest=manifest_path_str,
        )
        build_json = game_dist / "duskport_build.json"
        build_json.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
        return spec
