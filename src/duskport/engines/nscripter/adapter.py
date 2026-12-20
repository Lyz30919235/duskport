"""NScripter / ONScripter-Jh 引擎适配器。"""

from __future__ import annotations

import shutil
from collections import defaultdict
from pathlib import Path

from duskport.assets.encoding import read_text_auto, write_text_utf8
from duskport.assets.fonts import deploy_font
from duskport.engines.base import EngineAdapter
from duskport.models import DuskIRLine, EngineType

from .nsa import NSAArchive, decode_nscript_dat
from .script_parser import apply_nscripter_translations, extract_nscripter_lines


class NScripterAdapter(EngineAdapter):
    engine_type = EngineType.NSCRIPTER

    def detect(self, game_dir: Path) -> tuple[float, list[str]]:
        if not game_dir.is_dir():
            return 0.0, []
        score = 0.0
        evidence: list[str] = []

        if (game_dir / "nscript.dat").is_file():
            score += 0.65
            evidence.append("存在核心 nscript.dat")
        if (game_dir / "0.txt").is_file() or (game_dir / "00.txt").is_file():
            score += 0.55
            evidence.append("存在明文剧本 0.txt / 00.txt")
        nsa_files = sorted(game_dir.glob("arc*.nsa"))
        if nsa_files:
            score += 0.35
            evidence.append(f"存在 NSA 资源包 {len(nsa_files)} 个（示例：{nsa_files[0].name}）")
        if (game_dir / "arc.sar").is_file():
            score += 0.25
            evidence.append("存在 SAR 资源包 arc.sar")

        return min(score, 1.0), evidence

    def unpack(self, game_dir: Path, work_dir: Path) -> Path:
        unpacked_dir = work_dir / "unpacked"
        if unpacked_dir.exists():
            shutil.rmtree(unpacked_dir)
        unpacked_dir.mkdir(parents=True, exist_ok=True)

        # 解码 nscript.dat -> 0.txt
        dat_path = game_dir / "nscript.dat"
        if dat_path.is_file():
            decoded = decode_nscript_dat(dat_path.read_bytes())
            tmp_raw = unpacked_dir / "0.txt.raw"
            tmp_raw.write_bytes(decoded)
            text, _enc = read_text_auto(tmp_raw)
            tmp_raw.unlink()
            write_text_utf8(unpacked_dir / "0.txt", text)

        # 解包 arc*.nsa 资源包
        for nsa_path in sorted(game_dir.glob("arc*.nsa")):
            NSAArchive.extract_all(nsa_path, unpacked_dir / nsa_path.stem)

        # 复制散落脚本与资源
        for src in sorted(game_dir.iterdir()):
            if not src.is_file():
                continue
            if src.name.lower() == "nscript.dat" or src.suffix.lower() in {".nsa", ".exe", ".dll"}:
                continue
            shutil.copy2(src, unpacked_dir / src.name)

        return unpacked_dir

    def extract_ir(self, unpacked_dir: Path) -> list[DuskIRLine]:
        lines: list[DuskIRLine] = []
        script_candidates = sorted(
            p for p in unpacked_dir.glob("*.txt") if p.stem.isdigit() or p.name.lower() == "0.txt"
        )
        for sp in script_candidates:
            rel = sp.relative_to(unpacked_dir).as_posix()
            text, _enc = read_text_auto(sp)
            lines.extend(extract_nscripter_lines(text, rel))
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
            new_text = apply_nscripter_translations(
                orig_text, trans_map, rel_path, max_line_width=max_line_width
            )
            # ONScripter-Jh 原生支持 UTF-8 简体中文剧本
            write_text_utf8(target, new_text)

        deploy_font(font_src, modified_dir / "default.ttf")
        write_text_utf8(
            modified_dir / "ons.cfg",
            "charset=utf8\nfont=default.ttf\nfullscreen=false\n",
        )
        return modified_dir

    def repack(self, modified_dir: Path, out_dir: Path) -> Path:
        if out_dir.exists():
            shutil.rmtree(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        for entry in sorted(modified_dir.iterdir()):
            if entry.is_dir():
                if entry.name.startswith("arc"):
                    NSAArchive.pack_directory(entry, out_dir / f"{entry.name}.nsa")
                else:
                    shutil.copytree(entry, out_dir / entry.name)
            elif entry.is_file():
                shutil.copy2(entry, out_dir / entry.name)

        return out_dir
