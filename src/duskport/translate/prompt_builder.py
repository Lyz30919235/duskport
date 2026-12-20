"""自研提示词组装器（滑动上下文窗口 + JSONLines 锚点 + 术语/人设按需注入）。"""

from __future__ import annotations

import json
from pathlib import Path

from duskport.models import DuskIRLine

from .glossary import GlossaryStore


class PromptBuilder:
    def __init__(self, prompts_dir: Path, glossary: GlossaryStore | None = None) -> None:
        self.prompts_dir = prompts_dir
        self.glossary = glossary or GlossaryStore()
        self.vn_system_prompt = self._load_prompt("system_vn_zh.md", fallback="请将日文视觉小说台词翻译为简体中文 JSONLines。")
        self.menu_system_prompt = self._load_prompt("system_menu_zh.md", fallback="请将日文菜单选项翻译为简体中文 JSONLines。")

    def _load_prompt(self, filename: str, fallback: str) -> str:
        path = self.prompts_dir / filename
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
        return fallback

    def build_messages(
        self,
        chunk: list[DuskIRLine],
        protected_texts: list[str],
        context_history: list[tuple[str, str, str]],
    ) -> tuple[str, str]:
        """返回 (system_prompt, user_prompt)。

        context_history 元素为 (speaker, src, dst)。
        """
        is_menu_only = all(ln.kind in {"choice", "ui"} for ln in chunk)
        system_prompt = self.menu_system_prompt if is_menu_only else self.vn_system_prompt

        sections: list[str] = []
        glossary_block = self.glossary.format_prompt_section(chunk)
        if glossary_block:
            sections.append(glossary_block)

        if context_history:
            ctx_lines = [
                f"- {f'{spk}: ' if spk else ''}{src}  ==>  {dst}"
                for spk, src, dst in context_history
            ]
            sections.append("### 前文参考（仅供衔接语境与称呼，勿重复输出）\n" + "\n".join(ctx_lines))

        payload_lines = [
            json.dumps(
                {
                    "id": ln.id,
                    "speaker": ln.speaker,
                    "kind": ln.kind,
                    "src": prot_src,
                },
                ensure_ascii=False,
            )
            for ln, prot_src in zip(chunk, protected_texts, strict=True)
        ]
        sections.append(
            "### 待翻译 JSONLines（严格按相同 id 逐行输出 {\"id\": ..., \"dst\": ...}）\n"
            + "\n".join(payload_lines)
        )
        return system_prompt, "\n\n".join(sections)
