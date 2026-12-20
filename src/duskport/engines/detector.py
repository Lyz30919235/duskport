"""引擎指纹自动识别器与默认注册表。"""

from __future__ import annotations

from pathlib import Path

from duskport.models import EngineType

from .base import EngineRegistry
from .kirikiri.adapter import KirikiriAdapter
from .nscripter.adapter import NScripterAdapter
from .ps1.adapter import PS1Adapter


def build_default_registry() -> EngineRegistry:
    registry = EngineRegistry()
    registry.register(KirikiriAdapter())
    registry.register(NScripterAdapter())
    registry.register(PS1Adapter())
    return registry


def detect_engine(
    game_dir: Path,
    registry: EngineRegistry | None = None,
) -> tuple[EngineType, float, list[str]]:
    """对游戏目录运行全部已注册适配器指纹评分，返回最佳匹配结果。"""
    reg = registry or build_default_registry()
    best_type = EngineType.UNKNOWN
    best_score = 0.0
    best_evidence: list[str] = []

    for adapter in reg.all():
        score, evidence = adapter.detect(game_dir)
        if score > best_score:
            best_score = score
            best_type = adapter.engine_type
            best_evidence = evidence

    return best_type, best_score, best_evidence
