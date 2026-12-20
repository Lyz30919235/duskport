"""动态术语锁定表与角色人设卡按需裁剪注入器。"""

from __future__ import annotations

from pathlib import Path

import yaml

from duskport.models import CharacterPersona, DuskIRLine, GlossaryData, GlossaryTerm


class GlossaryStore:
    def __init__(self, data: GlossaryData | None = None) -> None:
        self.data = data or GlossaryData()

    @classmethod
    def from_yaml(cls, path: Path | None) -> "GlossaryStore":
        if path is None or not path.is_file():
            return cls()
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return cls(GlossaryData.model_validate(raw))

    def filter_for_chunk(
        self,
        lines: list[DuskIRLine],
    ) -> tuple[list[CharacterPersona], list[GlossaryTerm]]:
        """仅提取当前批次文本或说话人实际命中的角色人设与术语，节省上下文 Token。"""
        haystack = "\n".join(f"{ln.speaker}\t{ln.src}" for ln in lines)

        matched_chars: list[CharacterPersona] = []
        for ch in self.data.characters:
            keys = [ch.src, *ch.aliases]
            if any(k and k in haystack for k in keys):
                matched_chars.append(ch)

        matched_terms: list[GlossaryTerm] = []
        for term in self.data.terms:
            if term.src and term.src in haystack:
                matched_terms.append(term)

        return matched_chars, matched_terms

    def check_terms(self, src: str, dst: str) -> list[str]:
        """核对原文命中的锁定术语是否在译文中正确出现。"""
        missed: list[str] = []
        for term in self.data.terms:
            if term.src and term.src in src and term.dst not in dst:
                missed.append(f"{term.src}->{term.dst}")
        return missed

    def format_prompt_section(self, lines: list[DuskIRLine]) -> str:
        chars, terms = self.filter_for_chunk(lines)
        blocks: list[str] = []

        if self.data.style_notes:
            notes = "\n".join(f"- {n}" for n in self.data.style_notes)
            blocks.append(f"### 文风约定\n{notes}")

        if chars:
            char_lines = []
            for c in chars:
                desc = f"- {c.src} => **{c.dst}**"
                if c.first_person:
                    desc += f"｜第一人称：{c.first_person}"
                if c.speech_style:
                    desc += f"｜口癖/语气：{c.speech_style}"
                char_lines.append(desc)
            blocks.append("### 本批登场角色人设卡\n" + "\n".join(char_lines))

        if terms:
            term_lines = [
                f"- {t.src} => **{t.dst}**" + (f"（{t.note}）" if t.note else "")
                for t in terms
            ]
            blocks.append("### 本批锁定术语表\n" + "\n".join(term_lines))

        return "\n\n".join(blocks)
