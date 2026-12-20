"""Kirikiri2 / KAG3 引擎适配器。"""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

from duskport.assets.encoding import read_text_auto, write_text_utf16le_bom
from duskport.assets.fonts import deploy_font
from duskport.engines.base import EngineAdapter
from duskport.models import DuskIRLine, EngineType

from .kag_parser import apply_kag_translations, extract_kag_lines
from .xp3 import XP3Archive, is_xp3_file

_FACE_RE = re.compile(r'(userFace\s*=\s*")([^"]*)(")')


class KirikiriAdapter(EngineAdapter):
    engine_type = EngineType.KIRIKIRI2

    def detect(self, game_dir: Path) -> tuple[float, list[str]]:
        if not game_dir.is_dir():
            return 0.0, []
        score = 0.0
        evidence: list[str] = []

        xp3_files = sorted(game_dir.rglob("*.xp3"))
        valid_xp3 = [p for p in xp3_files if is_xp3_file(p)]
        if valid_xp3:
            score += 0.65
            evidence.append(f"命中合法 XP3 封包 {len(valid_xp3)} 个（示例：{valid_xp3[0].name}）")
        if (game_dir / "data.xp3").is_file():
            score += 0.2
            evidence.append("存在核心 data.xp3")

        ks_files = list(game_dir.rglob("*.ks"))
        if ks_files:
            score += 0.35
            evidence.append(f"存在 KAG 脚本 {len(ks_files)} 个")

        tjs_files = list(game_dir.rglob("*.tjs"))
        if tjs_files:
            score += 0.15
            evidence.append(f"存在 TJS 脚本 {len(tjs_files)} 个")

        return min(score, 1.0), evidence

    def unpack(self, game_dir: Path, work_dir: Path) -> Path:
        unpacked_dir = work_dir / "unpacked"
        if unpacked_dir.exists():
            shutil.rmtree(unpacked_dir)
        unpacked_dir.mkdir(parents=True, exist_ok=True)

        xp3_files = sorted(game_dir.rglob("*.xp3"))
        for xp3_path in xp3_files:
            if not is_xp3_file(xp3_path):
                continue
            target_sub = unpacked_dir / xp3_path.stem
            XP3Archive.extract_all(xp3_path, target_sub)

        # 同时复制散落的 .ks / .tjs / 资源文件
        for src in sorted(game_dir.rglob("*")):
            if not src.is_file() or src.suffix.lower() in {".xp3", ".exe", ".dll"}:
                continue
            rel = src.relative_to(game_dir)
            dst = unpacked_dir / "loose" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

        return unpacked_dir

    def extract_ir(self, unpacked_dir: Path) -> list[DuskIRLine]:
        lines: list[DuskIRLine] = []
        for ks_path in sorted(unpacked_dir.rglob("*.ks")):
            rel = ks_path.relative_to(unpacked_dir).as_posix()
            text, _enc = read_text_auto(ks_path)
            lines.extend(extract_kag_lines(text, rel))
        return lines

    def inject_ir(
        self,
        unpacked_dir: Path,
        lines: list[DuskIRLine],
        font_src: Path | None = None,
        max_line_width: int = 28,
    ) -> Path:
        modified_dir = unpacked_dir.parent / "modified"
        if modified_dir.exists():
            shutil.rmtree(modified_dir)
        shutil.copytree(unpacked_dir, modified_dir)

        by_file: dict[str, dict[str, str]] = defaultdict(dict)
        for line in lines:
            if line.dst.strip():
                by_file[line.file][line.id] = line.dst

        for rel_path, trans_map in by_file.items():
            target = modified_dir / rel_path
            if not target.is_file():
                continue
            orig_text, _enc = read_text_auto(target)
            new_text = apply_kag_translations(orig_text, trans_map, rel_path)
            # KAG3 / krkrsdl2 对 UTF-16LE with BOM 支持最稳定
            write_text_utf16le_bom(target, new_text)

        # 注入开源中文字体与 Config.tjs 字体声明
        font_name = "duskport_zh.ttf"
        if font_src is not None:
            font_name = f"duskport_zh{font_src.suffix.lower()}"
            deploy_font(font_src, modified_dir / "data" / "font" / font_name)

        self._patch_config_tjs(modified_dir, font_name)
        return modified_dir

    @staticmethod
    def _patch_config_tjs(modified_dir: Path, font_name: str) -> None:
        config_files = [p for p in modified_dir.rglob("*") if p.name.lower() == "config.tjs"]
        for cfg in config_files:
            text, _enc = read_text_auto(cfg)
            if _FACE_RE.search(text):
                patched = _FACE_RE.sub(rf'\1{font_name}\3', text)
            else:
                patched = text.rstrip() + f'\n;userFace = "{font_name}"; // DuskPort 中文字体注入\n'
            write_text_utf16le_bom(cfg, patched)

    def repack(self, modified_dir: Path, out_dir: Path) -> Path:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        # 按解包时的一级子目录逐个回封为标准 XP3
        subdirs = sorted(p for p in modified_dir.iterdir() if p.is_dir())
        if subdirs:
            for sub in subdirs:
                if sub.name == "loose":
                    for f in sub.rglob("*"):
                        if f.is_file():
                            dst = out_dir / f.relative_to(sub)
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(f, dst)
                    continue
                xp3_out = out_dir / f"{sub.name}.xp3"
                XP3Archive.pack_directory(sub, xp3_out, compress=True)
        else:
            XP3Archive.pack_directory(modified_dir, out_dir / "data.xp3", compress=True)

        return out_dir
