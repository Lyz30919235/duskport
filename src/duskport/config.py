"""全局配置加载与 .env 环境变量解析。"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


def _load_dotenv(env_path: Path) -> None:
    """轻量读取 .env 文件，不覆盖当前进程已设置的环境变量。"""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def find_project_root(start: Path | None = None) -> Path:
    """向上查找包含 pyproject.toml 的项目根目录。"""
    current = (start or Path.cwd()).resolve()
    for candidate in (current, *current.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate
    return current


class PathsConfig(BaseModel):
    workspace_dir: str = "workspace"
    dist_dir: str = "dist"
    prompts_dir: str = "configs/prompts"
    android_shell_dir: str = "android-shell"


class AssetsConfig(BaseModel):
    default_font: str = "NotoSansCJKsc-Regular.otf"
    font_search_dirs: list[str] = Field(default_factory=lambda: ["assets/fonts", "C:/Windows/Fonts"])


class TranslateConfig(BaseModel):
    chunk_size: int = 20
    context_window: int = 5
    max_line_width: int = 28
    qa_max_retries: int = 2
    request_timeout_sec: float = 90.0
    max_rpm: int = 60


class AndroidConfig(BaseModel):
    standalone_max_mb: int = 1536
    default_abi: str = "arm64-v8a"
    min_sdk: int = 24
    target_sdk: int = 34
    package_prefix: str = "com.duskport.game"


class AppConfig(BaseModel):
    project_root: Path
    paths: PathsConfig = Field(default_factory=PathsConfig)
    assets: AssetsConfig = Field(default_factory=AssetsConfig)
    translate: TranslateConfig = Field(default_factory=TranslateConfig)
    android: AndroidConfig = Field(default_factory=AndroidConfig)

    # 环境变量驱动的 LLM 与外部工具参数
    llm_protocol: str = "gemini"
    llm_base_url: str = "https://generativelanguage.googleapis.com"
    llm_api_key: str = ""
    llm_model: str = "gemini-helium"
    aria2_bin: str = "aria2c"
    sevenzip_bin: str = "7z"
    android_home: str = ""

    def resolve_path(self, rel_or_abs: str | Path) -> Path:
        p = Path(rel_or_abs)
        return p if p.is_absolute() else (self.project_root / p).resolve()

    @property
    def workspace_path(self) -> Path:
        return self.resolve_path(self.paths.workspace_dir)

    @property
    def dist_path(self) -> Path:
        return self.resolve_path(self.paths.dist_dir)

    @property
    def prompts_path(self) -> Path:
        return self.resolve_path(self.paths.prompts_dir)

    @property
    def android_shell_path(self) -> Path:
        return self.resolve_path(self.paths.android_shell_dir)

    @property
    def catalog_db_path(self) -> Path:
        return self.workspace_path / "catalog.db"

    def game_work_dir(self, game_id: str) -> Path:
        return self.workspace_path / "games" / game_id


def load_config(project_root: Path | None = None, config_file: Path | None = None) -> AppConfig:
    """加载 default.toml 与 .env 生成全局配置对象。"""
    root = find_project_root(project_root)
    _load_dotenv(root / ".env")

    toml_path = config_file or (root / "configs" / "default.toml")
    raw: dict[str, Any] = {}
    if toml_path.is_file():
        with toml_path.open("rb") as f:
            raw = tomllib.load(f)

    return AppConfig(
        project_root=root,
        paths=PathsConfig.model_validate(raw.get("paths", {})),
        assets=AssetsConfig.model_validate(raw.get("assets", {})),
        translate=TranslateConfig.model_validate(raw.get("translate", {})),
        android=AndroidConfig.model_validate(raw.get("android", {})),
        llm_protocol=os.getenv("DUSKPORT_LLM_PROTOCOL", "gemini").strip().lower(),
        llm_base_url=os.getenv("DUSKPORT_LLM_BASE_URL", "https://generativelanguage.googleapis.com").strip(),
        llm_api_key=os.getenv("DUSKPORT_LLM_API_KEY", "").strip(),
        llm_model=os.getenv("DUSKPORT_LLM_MODEL", "gemini-helium").strip(),
        aria2_bin=os.getenv("DUSKPORT_ARIA2_BIN", "aria2c").strip() or "aria2c",
        sevenzip_bin=os.getenv("DUSKPORT_SEVENZIP_BIN", "7z").strip() or "7z",
        android_home=os.getenv("ANDROID_HOME", "") or os.getenv("ANDROID_SDK_ROOT", ""),
    )
