"""Android 双模式体积路由、分离包 SHA-256 校验清单、PS1 大镜像过滤与 Gradle 配置测试。"""

from __future__ import annotations

import json
from pathlib import Path

from duskport.android.gradle_driver import GradleDriver
from duskport.android.packager import AndroidPackager, collect_payload_files
from duskport.android.runtime_manager import RuntimeManager
from duskport.ingest.catalog import compute_file_sha256
from duskport.models import EngineType, GameRecord


def _make_record(game_id: str, engine: EngineType = EngineType.KIRIKIRI2, title: str = "月色黄昏") -> GameRecord:
    return GameRecord(
        game_id=game_id,
        title=title,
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


def test_ps1_standalone_filters_reports_and_custom_metadata(tmp_path: Path) -> None:
    disc_dir = tmp_path / "twilight_full_zh"
    disc_dir.mkdir()
    (disc_dir / "game.bin").write_bytes(b"BIN_IMAGE_BYTES")
    (disc_dir / "game.cue").write_text('FILE "game.bin" BINARY\n', encoding="utf-8")
    (disc_dir / "PATCH_INFO.json").write_text("{}", encoding="utf-8")
    (disc_dir / "rebuild_report.json").write_text("{}", encoding="utf-8")

    selected = [rel.name for _src, rel in collect_payload_files(disc_dir, EngineType.PS1)]
    assert selected == ["game.bin", "game.cue"]

    packager = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536)
    spec = packager.stage(
        _make_record("twilight_001", EngineType.PS1, title="旧标题"),
        disc_dir,
        app_name="黄昏症候群 探索篇",
        application_id="com.duskport.twilight_tansaku",
        version_code=2,
        version_name="1.2.0",
    )
    assert spec.pack_mode == "standalone"
    assert spec.application_id == "com.duskport.twilight_tansaku"
    assert spec.app_name == "黄昏症候群 探索篇"
    assert Path(spec.payload_dir, "game.bin").is_file()
    assert Path(spec.payload_dir, "game.cue").is_file()
    assert not Path(spec.payload_dir, "PATCH_INFO.json").exists()
    assert not Path(spec.payload_dir, "rebuild_report.json").exists()

    shell_dir = tmp_path / "shell"
    driver = GradleDriver(shell_dir)
    props = driver.write_properties(spec)
    text = props.read_text(encoding="utf-8")
    assert "duskport.engine=ps1" in text
    assert "duskport.appName=黄昏症候群 探索篇" in text
    assert "duskport.applicationId=com.duskport.twilight_tansaku" in text
    assert "duskport.versionCode=2" in text
    assert "duskport.versionName=1.2.0" in text
    assert driver.gradle_task_name(spec, "Debug") == "assemblePs1StandaloneDebug"
    assert driver.gradle_task_name(spec, "Release") == "assemblePs1StandaloneRelease"

    staged_dir = shell_dir / "app" / "src" / "standalone" / "assets" / "game"
    assert (staged_dir / "game.bin").is_file()
    assert not (staged_dir / "rebuild_report.json").exists()
    driver.clean_staging_assets()
    assert not staged_dir.exists()


def test_runtime_manager_requires_both_ps1_sos(tmp_path: Path) -> None:
    rt = RuntimeManager(tmp_path)
    ps1_dir = tmp_path / "prebuilt_jniLibs" / "ps1" / "arm64-v8a"
    ps1_dir.mkdir(parents=True)

    assert not rt.is_runtime_ready(EngineType.PS1, "arm64-v8a")
    assert rt.missing_sos(EngineType.PS1, "arm64-v8a") == [
        "libpcsx_rearmed_libretro_android.so",
        "libduskport_libretro_bridge.so",
    ]

    (ps1_dir / "libpcsx_rearmed_libretro_android.so").write_bytes(b"core")
    assert not rt.is_runtime_ready(EngineType.PS1, "arm64-v8a")
    assert rt.missing_sos(EngineType.PS1, "arm64-v8a") == ["libduskport_libretro_bridge.so"]

    (ps1_dir / "libduskport_libretro_bridge.so").write_bytes(b"bridge")
    assert rt.is_runtime_ready(EngineType.PS1, "arm64-v8a")
    report = rt.status_report("arm64-v8a")
    assert report["ps1"]["ready"] is True
    assert report["ps1"]["missing_sos"] == []


def test_ps1_non_ascii_bin_cue_normalized_to_ascii(tmp_path: Path) -> None:
    src_dir = tmp_path / "src_zh"
    src_dir.mkdir()
    orig_bin = src_dir / "黄昏症候群 探索篇 (ZH-FULL).bin"
    orig_cue = src_dir / "黄昏症候群 探索篇 (ZH-FULL).cue"
    orig_bin_bytes = b"PS1_RAW_SECTOR_BYTES_123456"
    orig_cue_text = (
        'FILE "黄昏症候群 探索篇 (ZH-FULL).bin" BINARY\n'
        "  TRACK 01 MODE2/2352\n"
        "    INDEX 01 00:00:00\n"
    )
    orig_bin.write_bytes(orig_bin_bytes)
    orig_cue.write_text(orig_cue_text, encoding="utf-8", newline="\n")

    packager = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536)
    spec = packager.stage(
        _make_record("twilight_cn", EngineType.PS1, title="黄昏症候群 探索篇"),
        src_dir,
        skip_staging_copy=True,
    )
    shell_dir = tmp_path / "shell"
    driver = GradleDriver(shell_dir)
    driver.write_properties(spec, sync_assets=True)

    staged_dir = shell_dir / "app" / "src" / "standalone" / "assets" / "game"
    assert sorted(p.name for p in staged_dir.iterdir()) == ["game.bin", "game.cue"]
    assert (staged_dir / "game.bin").read_bytes() == orig_bin_bytes
    norm_cue = (staged_dir / "game.cue").read_text(encoding="utf-8")
    assert 'FILE "game.bin" BINARY' in norm_cue
    assert "TRACK 01 MODE2/2352" in norm_cue
    assert "INDEX 01 00:00:00" in norm_cue
    # 确认源目录原文件未被修改
    assert orig_bin.is_file()
    assert orig_cue.read_text(encoding="utf-8") == orig_cue_text


def test_ps1_bilingual_ui_theme_and_dpd_generation(tmp_path: Path) -> None:
    from duskport.engines.ps1.disc_delta import SECTOR_SIZE, recompute_mode2_sector, verify_ps1_delta

    def make_sec(lba: int, seed: int) -> bytes:
        b = bytearray(SECTOR_SIZE)
        b[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
        b[15] = 2
        b[16:20] = bytes([0, 0, 0x08, 0])
        b[20:24] = b[16:20]
        for i in range(2048):
            b[24 + i] = (seed * 19 + i) & 0xFF
        return recompute_mode2_sector(bytes(b), lba)

    zh_dir = tmp_path / "zh"
    jp_dir = tmp_path / "jp"
    zh_dir.mkdir()
    jp_dir.mkdir()
    (zh_dir / "中文版.bin").write_bytes(make_sec(0, 1) + make_sec(1, 2))
    (zh_dir / "中文版.cue").write_text('FILE "中文版.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding="utf-8")
    jp_bin = jp_dir / "orig_jp.bin"
    jp_bin.write_bytes(make_sec(0, 1) + make_sec(1, 99))

    packager = AndroidPackager(dist_dir=tmp_path / "dist", standalone_max_mb=1536)
    spec = packager.stage(
        _make_record("saikai_bi", EngineType.PS1, title="黄昏症候群 再会篇"),
        zh_dir,
        ui_theme="twilight_spike",
        jp_source_bin=str(jp_bin),
        skip_staging_copy=True,
    )
    shell_dir = tmp_path / "shell"
    driver = GradleDriver(shell_dir)
    props = driver.write_properties(spec, sync_assets=True)
    text = props.read_text(encoding="utf-8")
    assert "duskport.uiTheme=twilight_spike" in text

    staged_dir = shell_dir / "app" / "src" / "standalone" / "assets" / "game"
    assert (staged_dir / "game.bin").is_file()
    assert (staged_dir / "game.cue").is_file()
    assert (staged_dir / "jp_delta.dpd").is_file()
    assert verify_ps1_delta(staged_dir / "game.bin", staged_dir / "jp_delta.dpd", jp_bin)["ok"] is True
