"""Android 双模式打包路由（<=1.5GB 一游一包独立 APK / >1.5GB 轻壳 + 分离数据包）。"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Literal

from duskport.ingest.catalog import compute_file_sha256, dir_size_bytes
from duskport.models import AndroidBuildSpec, BuildMode, GameRecord


def _sanitize_package_suffix(game_id: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]", "_", game_id.lower())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned or cleaned[0].isdigit():
        cleaned = f"g_{cleaned}"
    return cleaned[:48]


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
    ) -> AndroidBuildSpec:
        """按体积阈值将回封游戏资源分发至对应打包模式目录，并输出 duskport_build.json。"""
        actual_size = dir_size_bytes(packed_dir) if packed_dir.is_dir() else 0
        effective_size = simulated_size_bytes if simulated_size_bytes is not None else actual_size
        mode = self.decide_mode(effective_size, requested_mode)

        game_dist = self.dist_dir / record.game_id
        game_dist.mkdir(parents=True, exist_ok=True)

        app_id = f"{self.package_prefix}.{_sanitize_package_suffix(record.game_id)}"
        manifest_path_str = ""

        if mode == "standalone":
            payload_dir = game_dist / "standalone_assets" / "game"
            if payload_dir.exists():
                shutil.rmtree(payload_dir)
            if packed_dir.is_dir():
                shutil.copytree(packed_dir, payload_dir)
            else:
                payload_dir.mkdir(parents=True, exist_ok=True)
        else:
            payload_dir = game_dist / "datapack"
            if payload_dir.exists():
                shutil.rmtree(payload_dir)
            if packed_dir.is_dir():
                shutil.copytree(packed_dir, payload_dir)
            else:
                payload_dir.mkdir(parents=True, exist_ok=True)
            manifest_path = generate_datapack_manifest(
                datapack_dir=payload_dir,
                game_id=record.game_id,
                title=record.title,
                engine=record.engine.value,
                manifest_path=payload_dir / "manifest.sha256.json",
            )
            manifest_path_str = str(manifest_path)

        spec = AndroidBuildSpec(
            game_id=record.game_id,
            app_name=record.title,
            application_id=app_id,
            engine=record.engine,
            pack_mode=mode,
            abi=self.default_abi,
            total_size_bytes=effective_size,
            threshold_bytes=self.threshold_bytes,
            payload_dir=str(payload_dir),
            datapack_manifest=manifest_path_str,
        )
        build_json = game_dist / "duskport_build.json"
        build_json.write_text(spec.model_dump_json(indent=2), encoding="utf-8")
        return spec
