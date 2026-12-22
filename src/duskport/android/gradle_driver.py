"""动态生成 Android Gradle 配置并驱动 APK 编译签名。"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from duskport.android.packager import copy_payload_tree
from duskport.engines.ps1.disc_delta import build_ps1_delta, verify_ps1_delta
from duskport.models import AndroidBuildSpec, EngineType

ENGINE_FLAVOR_MAP = {
    EngineType.KIRIKIRI2: "kirikiri",
    EngineType.NSCRIPTER: "nscripter",
    EngineType.PS1: "ps1",
}


class GradleBuildError(RuntimeError):
    """Gradle APK 构建异常。"""


def _detect_java_home() -> str:
    env_jh = os.environ.get("JAVA_HOME", "").strip()
    if env_jh and Path(env_jh).is_dir():
        return env_jh
    java_bin = shutil.which("java")
    if java_bin:
        return str(Path(java_bin).resolve().parent.parent)
    return ""


class GradleDriver:
    def __init__(self, android_shell_dir: Path, android_home: str = "") -> None:
        self.android_shell_dir = android_shell_dir
        self.android_home = android_home

    def _standalone_assets_dir(self) -> Path:
        return self.android_shell_dir / "app" / "src" / "standalone" / "assets" / "game"

    def write_properties(
        self,
        spec: AndroidBuildSpec,
        keystore_path: str = "",
        store_pass: str = "",
        key_alias: str = "",
        key_pass: str = "",
        sync_assets: bool = True,
    ) -> Path:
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
            f"duskport.uiTheme={spec.ui_theme}",
        ]
        if keystore_path:
            # Java Properties 路径统一使用正斜杠，避免反斜杠转义问题
            norm_ks = Path(keystore_path).resolve().as_posix()
            lines.extend(
                [
                    f"duskport.keystorePath={norm_ks}",
                    f"duskport.keystorePass={store_pass}",
                    f"duskport.keyAlias={key_alias}",
                    f"duskport.keyPass={key_pass}",
                ]
            )
        props_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        spec.properties_file = str(props_path)

        if sync_assets and spec.pack_mode == "standalone":
            src = Path(spec.payload_dir)
            dst = self._standalone_assets_dir()
            copy_payload_tree(src, dst, spec.engine)
            if spec.engine == EngineType.PS1 and spec.jp_source_bin:
                jp_bin = Path(spec.jp_source_bin)
                if not jp_bin.is_file():
                    raise GradleBuildError(f"未找到原版日文镜像用于生成差分补丁：{jp_bin}")
                zh_bin = dst / "game.bin"
                if not zh_bin.is_file():
                    bins = sorted(dst.glob("*.bin"))
                    if len(bins) != 1:
                        raise GradleBuildError("无法唯一确定 PS1 主中文镜像以生成 jp_delta.dpd")
                    zh_bin = bins[0]
                dpd_dst = dst / "jp_delta.dpd"
                # 支持复用同目录已生成的缓存差分，但每次必须严格校验 100% SHA-256 还原一致
                cached_dpd = self.android_shell_dir.parent / "dist" / "jp_deltas" / f"{spec.game_id}_jp_delta.dpd"
                if not cached_dpd.is_file():
                    alt_slug = ""
                    if "tansaku" in spec.application_id:
                        alt_slug = "tansaku"
                    elif "kyumei" in spec.application_id:
                        alt_slug = "kyumei"
                    elif "saikai" in spec.application_id:
                        alt_slug = "saikai"
                    if alt_slug:
                        cached_dpd = self.android_shell_dir.parent / "dist" / "jp_deltas" / f"{alt_slug}_jp_delta.dpd"

                reused = False
                if cached_dpd.is_file():
                    try:
                        verify_ps1_delta(zh_bin, cached_dpd, jp_bin)
                        shutil.copy2(cached_dpd, dpd_dst)
                        reused = True
                    except ValueError:
                        reused = False

                if not reused:
                    build_ps1_delta(zh_bin, jp_bin, dpd_dst)
                    verify_ps1_delta(zh_bin, dpd_dst, jp_bin)

        return props_path

    def gradle_task_name(self, spec: AndroidBuildSpec, build_type: str = "Debug") -> str:
        flavor = ENGINE_FLAVOR_MAP[spec.engine].capitalize()
        mode_cap = spec.pack_mode.capitalize()
        return f"assemble{flavor}{mode_cap}{build_type.capitalize()}"

    def clean_staging_assets(self) -> None:
        dst = self._standalone_assets_dir()
        if dst.exists():
            shutil.rmtree(dst)

    def _find_built_apk(self, spec: AndroidBuildSpec, build_type: str) -> Path | None:
        flavor = ENGINE_FLAVOR_MAP[spec.engine]
        mode = spec.pack_mode
        bt = build_type.lower()
        apk_dir = self.android_shell_dir / "app" / "build" / "outputs" / "apk" / f"{flavor}{mode.capitalize()}" / bt
        if not apk_dir.is_dir():
            apk_dir = self.android_shell_dir / "app" / "build" / "outputs" / "apk"
        if not apk_dir.is_dir():
            return None
        apks = sorted(apk_dir.rglob("*.apk"), key=lambda p: p.stat().st_mtime, reverse=True)
        return apks[0] if apks else None

    def assemble(
        self,
        spec: AndroidBuildSpec,
        build_type: str = "Debug",
        out_apk: Path | None = None,
        clean_staging: bool = False,
        keystore_path: str = "",
        store_pass: str = "",
        key_alias: str = "",
        key_pass: str = "",
    ) -> Path:
        self.write_properties(
            spec,
            keystore_path=keystore_path,
            store_pass=store_pass,
            key_alias=key_alias,
            key_pass=key_pass,
            sync_assets=True,
        )
        if not self.android_home:
            raise GradleBuildError(
                "尚未检测到 ANDROID_HOME。已完成 duskport.properties 与资源预备；"
                "请先运行 android-shell/scripts/setup_windows_env.ps1 安装 Android SDK 后再执行真实编译。"
            )

        gradlew = self.android_shell_dir / ("gradlew.bat" if os.name == "nt" else "gradlew")
        gradle_cmd = str(gradlew) if gradlew.is_file() else shutil.which("gradle")
        if not gradle_cmd:
            raise GradleBuildError("未找到 gradlew.bat 或系统 gradle 命令。")

        task = self.gradle_task_name(spec, build_type)
        env = os.environ.copy()
        env["ANDROID_HOME"] = self.android_home
        env["ANDROID_SDK_ROOT"] = self.android_home
        java_home = _detect_java_home()
        if java_home:
            env["JAVA_HOME"] = java_home

        try:
            result = subprocess.run(
                [gradle_cmd, task, "--no-daemon"],
                cwd=str(self.android_shell_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                check=False,
            )
            if result.returncode != 0:
                tail_err = (result.stderr or "")[-2000:]
                tail_out = (result.stdout or "")[-1200:]
                raise GradleBuildError(
                    f"Gradle 构建失败（{task}，退出码 {result.returncode}）：\n{tail_err}\n{tail_out}"
                )

            built_apk = self._find_built_apk(spec, build_type)
            if out_apk is not None and built_apk is not None and built_apk.is_file():
                out_apk.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(built_apk, out_apk)
                return out_apk
            return built_apk or (self.android_shell_dir / "app" / "build" / "outputs" / "apk")
        finally:
            if clean_staging:
                self.clean_staging_assets()
