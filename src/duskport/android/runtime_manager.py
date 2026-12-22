"""Android 原生运行时底座（krkrsdl2 / ONScripter-Jh / PCSX-ReARMed + JNI 桥接 `.so`）就绪检测与管理。"""

from __future__ import annotations

from pathlib import Path

from duskport.models import EngineType

RUNTIME_SO_MAP: dict[EngineType, str] = {
    EngineType.KIRIKIRI2: "libkrkrsdl2.so",
    EngineType.NSCRIPTER: "libonscripter.so",
    EngineType.PS1: "libpcsx_rearmed_libretro_android.so",
}

RUNTIME_REQUIRED_SOS: dict[EngineType, tuple[str, ...]] = {
    EngineType.KIRIKIRI2: ("libkrkrsdl2.so",),
    EngineType.NSCRIPTER: ("libonscripter.so",),
    EngineType.PS1: (
        "libpcsx_rearmed_libretro_android.so",
        "libduskport_libretro_bridge.so",
    ),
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

    def expected_so_paths(self, engine: EngineType, abi: str = "arm64-v8a") -> list[Path]:
        names = RUNTIME_REQUIRED_SOS.get(engine, ())
        return [self.prebuilt_dir / engine.value / abi / name for name in names]

    def missing_sos(self, engine: EngineType, abi: str = "arm64-v8a") -> list[str]:
        return [p.name for p in self.expected_so_paths(engine, abi) if not p.is_file()]

    def is_runtime_ready(self, engine: EngineType, abi: str = "arm64-v8a") -> bool:
        paths = self.expected_so_paths(engine, abi)
        return bool(paths) and all(p.is_file() for p in paths)

    def status_report(self, abi: str = "arm64-v8a") -> dict[str, dict[str, object]]:
        report: dict[str, dict[str, object]] = {}
        for eng, names in RUNTIME_REQUIRED_SOS.items():
            paths = self.expected_so_paths(eng, abi)
            missing = [p.name for p in paths if not p.is_file()]
            primary = paths[0]
            report[eng.value] = {
                "so_name": names[0],
                "required_sos": list(names),
                "missing_sos": missing,
                "abi": abi,
                "path": str(primary),
                "ready": not missing,
            }
        return report
