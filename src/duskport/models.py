"""DuskPort 核心数据模型（Pydantic v2）。"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EngineType(str, Enum):
    UNKNOWN = "unknown"
    KIRIKIRI2 = "kirikiri2"
    NSCRIPTER = "nscripter"
    PS1 = "ps1"          # PlayStation 1 光盘镜像（ISO9660 / CDB / TIM）
    BGI = "bgi"          # 预留异构引擎扩展位
    ARTEMIS = "artemis"  # 预留异构引擎扩展位


class GameStatus(str, Enum):
    INGESTED = "ingested"
    SCANNED = "scanned"
    EXTRACTED = "extracted"
    TRANSLATED = "translated"
    REVIEWED = "reviewed"
    PACKED = "packed"
    APK_PREPARED = "apk_prepared"
    APK_BUILT = "apk_built"


class BuildMode(str, Enum):
    AUTO = "auto"
    STANDALONE = "standalone"
    EXTERNAL = "external"


class GameRecord(BaseModel):
    game_id: str
    title: str
    source_path: str
    install_dir: str
    sha256: str
    engine: EngineType = EngineType.UNKNOWN
    status: GameStatus = GameStatus.INGESTED
    size_bytes: int = 0
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class DuskIRLine(BaseModel):
    """统一中间剧本文档单行记录（DuskIR）。"""

    id: str
    file: str
    line_no: int
    kind: Literal["dialogue", "narration", "choice", "name", "ui"] = "dialogue"
    speaker: str = ""
    src: str
    dst: str = ""
    status: Literal["pending", "translated", "flagged", "locked"] = "pending"
    qa_flags: list[str] = Field(default_factory=list)
    meta: dict[str, str | int] = Field(default_factory=dict)


class CharacterPersona(BaseModel):
    src: str
    dst: str
    gender: str = ""
    first_person: str = ""
    speech_style: str = ""
    aliases: list[str] = Field(default_factory=list)


class GlossaryTerm(BaseModel):
    src: str
    dst: str
    note: str = ""


class GlossaryData(BaseModel):
    style_notes: list[str] = Field(default_factory=list)
    characters: list[CharacterPersona] = Field(default_factory=list)
    terms: list[GlossaryTerm] = Field(default_factory=list)


class QAIssue(BaseModel):
    line_id: str
    code: str
    severity: Literal["error", "warning"] = "warning"
    message: str


class AndroidBuildSpec(BaseModel):
    game_id: str
    app_name: str
    application_id: str
    engine: EngineType
    pack_mode: Literal["standalone", "external"]
    version_code: int = 1
    version_name: str = "1.0.0"
    abi: str = "arm64-v8a"
    total_size_bytes: int = 0
    threshold_bytes: int = 1536 * 1024 * 1024
    payload_dir: str
    datapack_manifest: str = ""
    properties_file: str = ""
    ui_theme: str = "twilight_human"
    jp_source_bin: str = ""
