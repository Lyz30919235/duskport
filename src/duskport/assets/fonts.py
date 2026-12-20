"""开源中文字体查找与部署工具（思源黑体 / 霞鹜文楷等）。"""

from __future__ import annotations

import shutil
from pathlib import Path

DEFAULT_CANDIDATES = [
    "NotoSansCJKsc-Regular.otf",
    "NotoSansSC-Regular.ttf",
    "LXGWWenKai-Regular.ttf",
    "SourceHanSansSC-Regular.otf",
    "msyh.ttc",
    "simhei.ttf",
]


def find_font_file(
    preferred_name: str,
    search_dirs: list[str | Path],
) -> Path | None:
    """按优先字体名与常见开源中文字体候选列表查找本地字体文件。"""
    names = [preferred_name, *[n for n in DEFAULT_CANDIDATES if n != preferred_name]]
    for raw_dir in search_dirs:
        directory = Path(raw_dir)
        if not directory.is_dir():
            continue
        for name in names:
            candidate = directory / name
            if candidate.is_file():
                return candidate
    return None


def deploy_font(font_src: Path | None, target_path: Path) -> bool:
    """将字体部署至目标路径；若源字体缺失则返回 False（调用方输出明确提示）。"""
    if font_src is None or not font_src.is_file():
        return False
    target_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(font_src, target_path)
    return True
