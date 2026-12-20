"""动态生成 Android Gradle 配置并驱动 APK 编译签名。"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from duskport.models import AndroidBuildSpec, EngineType

ENGINE_FLAVOR_MAP = {
    EngineType.KIRIKIRI2: "kirikiri",
    EngineType.NSCRIPTER: "nscripter",
    EngineType.PS1: "ps1",
}


class GradleBuildError(RuntimeError):
    """Gradle APK 构建异常。"""


class GradleDriver:
    def __init__(self, android_shell_dir: Path, android_home: str = "") -> None:
        self.android_shell_dir = android_shell_dir
        self.android_home = android_home

    def write_properties(self, spec: AndroidBuildSpec) -> Path:
        flavor = ENGINE_FLAVOR_MAP.get(spec.engine)
        if flavor is None:
            raise GradleBuildError(f"当前 Android 封装工程暂不支持引擎：{spec.engine.value}")

        props_path = self.android_shell_dir / "app" / "duskport.properties"
        props_path.parent.mkdir(parents=True, exist_ok=True)
        lines = [
            f"duskport.applicationId={spec.application_id}",
            f"duskport.appName={spec.app_name}",
            f"duskport.versionCode={spec.version_code}",
            f"duskport.versionName={spec.version_name}",
            f"duskport.engine={flavor}",
            f"duskport.packMode={spec.pack_mode}",
            f"duskport.abi={spec.abi}",
        ]
        props_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        spec.properties_file = str(props_path)

        # 若为 standalone 模式，将暂存资源同步进 app/src/standalone/assets/game
        if spec.pack_mode == "standalone":
            src = Path(spec.payload_dir)
            dst = self.android_shell_dir / "app" / "src" / "standalone" / "assets" / "game"
            if dst.exists():
                shutil.rmtree(dst)
            if src.is_dir():
                shutil.copytree(src, dst)

        return props_path

    def assemble(self, spec: AndroidBuildSpec, build_type: str = "Debug") -> Path:
        self.write_properties(spec)
        if not self.android_home:
            raise GradleBuildError(
                "尚未检测到 ANDROID_HOME。已完成 duskport.properties 与资源预备；"
                "请先运行 android-shell/scripts/setup_windows_env.ps1 安装 Android SDK 后再执行真实编译。"
            )

        gradlew = self.android_shell_dir / "gradlew.bat"
        gradle_cmd = str(gradlew) if gradlew.is_file() else shutil.which("gradle")
        if not gradle_cmd:
            raise GradleBuildError("未找到 gradlew.bat 或系统 gradle 命令。")

        flavor = ENGINE_FLAVOR_MAP[spec.engine].capitalize()
        mode_cap = spec.pack_mode.capitalize()
        task = f"assemble{flavor}{mode_cap}{build_type.capitalize()}"

        result = subprocess.run(
            [gradle_cmd, task],
            cwd=str(self.android_shell_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            raise GradleBuildError(
                f"Gradle 构建失败（{task}，退出码 {result.returncode}）：\n{result.stderr[-1500:]}"
            )
        return self.android_shell_dir / "app" / "build" / "outputs" / "apk"
