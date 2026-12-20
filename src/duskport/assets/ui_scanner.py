"""疑似含日文文字的 UI 按钮/菜单图片扫描与人工修图替换工具。"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

IMAGE_SUFFIXES = {".png", ".bmp", ".jpg", ".jpeg", ".tlg", ".webp"}
UI_KEYWORDS = ("sys", "ui", "btn", "button", "menu", "title", "config", "save", "load", "opt", "frame")


def scan_ui_assets(unpacked_dir: Path, manifest_path: Path) -> list[dict[str, object]]:
    """根据目录名与文件名特征扫描可能包含日文文字的 UI 图片并写出清单。"""
    items: list[dict[str, object]] = []
    for path in sorted(unpacked_dir.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        rel = path.relative_to(unpacked_dir).as_posix()
        rel_lower = rel.lower()
        hits = [kw for kw in UI_KEYWORDS if kw in rel_lower]
        if hits:
            items.append(
                {
                    "path": rel,
                    "size_bytes": path.stat().st_size,
                    "matched_keywords": hits,
                    "override_status": "pending",
                }
            )

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return items


def apply_ui_overrides(target_dir: Path, override_dir: Path) -> list[str]:
    """将 ui_override/ 目录中的人工修图按同名相对路径覆盖至待回封资源目录。"""
    if not override_dir.is_dir():
        return []
    replaced: list[str] = []
    for src in sorted(override_dir.rglob("*")):
        if not src.is_file():
            continue
        rel = src.relative_to(override_dir)
        dst = target_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        replaced.append(rel.as_posix())
    return replaced
