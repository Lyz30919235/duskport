"""Android 原生运行时底座（krkrsdl2 / ONScripter-Jh `.so`）就绪检测与管理。"""

from __future__ import annotations

from pathlib import Path

from duskport.models import EngineType

RUNTIME_SO_MAP: dict[EngineType, str] = {
    EngineType.KIRIKIRI2: "libkrkrsdl2.so",
    EngineType.NSCRIPTER: "libonscripter.so",
    EngineType.PS1: "libpcsx_rearmed_libretro_android.so",
}


class RuntimeManager:
    def __init__(self, android_shell_dir: Path) -> None:
        self.android_shell_dir = android_shell_dir
        self.prebuilt_dir = android_shell_dir / "prebuilt_jniLibs"

    def expected_so_path(self, engine: EngineType, abi: str = "arm64-v8a") -> Path | None:
        so_name = RUNTIME_SO_MAP.get(engine)
        if not so_name:
            return None
        return self.prebuilt_dir / engine.value / abi / so_name

    def is_runtime_ready(self, engine: EngineType, abi: str = "arm64-v8a") -> bool:
        path = self.expected_so_path(engine, abi)
        return path is not None and path.is_file()

    def status_report(self, abi: str = "arm64-v8a") -> dict[str, dict[str, object]]:
        report: dict[str, dict[str, object]] = {}
        for eng, so_name in RUNTIME_SO_MAP.items():
            path = self.expected_so_path(eng, abi)
            assert path is not None
            report[eng.value] = {
                "so_name": so_name,
                "abi": abi,
                "path": str(path),
                "ready": path.is_file(),
            }
        return report
