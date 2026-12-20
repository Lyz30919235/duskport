"""插件化引擎适配器抽象基类与注册表。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

from duskport.models import DuskIRLine, EngineType


class EngineAdapter(ABC):
    """早期日本视觉小说引擎统一适配器协议。"""

    engine_type: EngineType

    @abstractmethod
    def detect(self, game_dir: Path) -> tuple[float, list[str]]:
        """返回 (置信度 0.0~1.0, 命中证据列表)。"""

    @abstractmethod
    def unpack(self, game_dir: Path, work_dir: Path) -> Path:
        """解包游戏资源至 work_dir/unpacked 并返回该目录路径。"""

    @abstractmethod
    def extract_ir(self, unpacked_dir: Path) -> list[DuskIRLine]:
        """抽取所有可翻译文本为统一 DuskIR 列表。"""

    @abstractmethod
    def inject_ir(
        self,
        unpacked_dir: Path,
        lines: list[DuskIRLine],
        font_src: Path | None = None,
        max_line_width: int = 28,
    ) -> Path:
        """将译文回写至工作副本并完成编码转换与中文字体注入。"""

    @abstractmethod
    def repack(self, modified_dir: Path, out_dir: Path) -> Path:
        """将汉化后的资源回封至 out_dir 并返回最终游戏数据目录。"""


class TranspileAdapter(EngineAdapter, ABC):
    """异构引擎转译适配器预留接口（如后续扩展 BGI/Ethornell、Artemis、CatSystem2）。"""

    @abstractmethod
    def transpile_to_target(self, unpacked_dir: Path, target_engine: EngineType) -> Path:
        """将异构引擎脚本转译编译为具备 Android 运行时的目标引擎剧本格式。"""


class EngineRegistry:
    def __init__(self) -> None:
        self._adapters: dict[EngineType, EngineAdapter] = {}

    def register(self, adapter: EngineAdapter) -> None:
        self._adapters[adapter.engine_type] = adapter

    def get(self, engine_type: EngineType) -> EngineAdapter:
        if engine_type not in self._adapters:
            raise KeyError(f"当前尚未注册引擎适配器：{engine_type.value}")
        return self._adapters[engine_type]

    def all(self) -> list[EngineAdapter]:
        return list(self._adapters.values())
