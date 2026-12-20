"""Android 双模式体积路由、分离包 SHA-256 校验清单与 Gradle 属性生成测试。"""

from __future__ import annotations

import json
from pathlib import Path

from duskport.android.gradle_driver import GradleDriver
from duskport.android.packager import AndroidPackager
from duskport.ingest.catalog import compute_file_sha256
from duskport.models import EngineType, GameRecord


def _make_record(game_id: str, engine: EngineType = EngineType.KIRIKIRI2) -> GameRecord:
    return GameRecord(
        game_id=game_id,
        title="月色黄昏",
        source_path="demo.zip",
        install_dir="demo",
        sha256="a" * 64,
        engine=engine,
    )


def test_standalone_routing_and_gradle_props(tmp_path: Path) -> None:
    packed = tmp_path / "packed"
    packed.mkdir()
    (packed / "data.xp3").write_bytes(b"XP3_SMALL")

    packager = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536)
    spec = packager.stage(_make_record("moon_001"), packed)
    assert spec.pack_mode == "standalone"
    assert Path(spec.payload_dir, "data.xp3").is_file()

    shell_dir = tmp_path / "shell"
    driver = GradleDriver(shell_dir)
    props = driver.write_properties(spec)
    text = props.read_text(encoding="utf-8")
    assert "duskport.engine=kirikiri" in text
    assert "duskport.packMode=standalone" in text
    assert "duskport.applicationId=com.duskport.game.moon_001" in text
    assert (shell_dir / "app" / "src" / "standalone" / "assets" / "game" / "data.xp3").is_file()


def test_external_routing_and_manifest_hashes(tmp_path: Path) -> None:
    packed = tmp_path / "packed"
    packed.mkdir()
    sample_file = packed / "voice.xp3"
    sample_file.write_bytes(b"BIG_VOICE_DATA")

    packager = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536)
    two_gb = 2 * 1024 * 1024 * 1024
    spec = packager.stage(
        _make_record("big_002", EngineType.NSCRIPTER),
        packed,
        simulated_size_bytes=two_gb,
    )
    assert spec.pack_mode == "external"
    manifest_path = Path(spec.datapack_manifest)
    assert manifest_path.is_file()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["file_count"] == 1
    assert manifest["files"][0]["path"] == "voice.xp3"
    assert manifest["files"][0]["sha256"] == compute_file_sha256(sample_file)
