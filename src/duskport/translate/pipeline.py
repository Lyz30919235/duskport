"""断点续翻翻译调度管线与 JSONL IR 读写工具。"""

from __future__ import annotations

import json
from pathlib import Path

from duskport.models import DuskIRLine, QAIssue

from .glossary import GlossaryStore
from .guard import PlaceholderGuard
from .prompt_builder import PromptBuilder
from .provider import LLMProvider
from .qa import TranslationQA


def load_ir_jsonl(path: Path) -> list[DuskIRLine]:
    if not path.is_file():
        return []
    lines: list[DuskIRLine] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        lines.append(DuskIRLine.model_validate_json(raw))
    return lines


def save_ir_jsonl(path: Path, lines: list[DuskIRLine]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(ln.model_dump_json() for ln in lines) + ("\n" if lines else "")
    path.write_text(content, encoding="utf-8", newline="\n")


class TranslationPipeline:
    def __init__(
        self,
        provider: LLMProvider,
        prompts_dir: Path,
        glossary: GlossaryStore | None = None,
        chunk_size: int = 20,
        context_window: int = 5,
        max_line_width: int = 28,
        qa_max_retries: int = 2,
    ) -> None:
        self.provider = provider
        self.glossary = glossary or GlossaryStore()
        self.guard = PlaceholderGuard()
        self.prompt_builder = PromptBuilder(prompts_dir, self.glossary)
        self.qa = TranslationQA(self.glossary, max_line_width=max_line_width)
        self.chunk_size = max(1, chunk_size)
        self.context_window = max(0, context_window)
        self.qa_max_retries = max(0, qa_max_retries)

    def run(
        self,
        ir_lines: list[DuskIRLine],
        cache_path: Path,
        limit: int | None = None,
    ) -> tuple[list[DuskIRLine], list[QAIssue]]:
        """执行断点续翻：跳过已完成与人工 locked 条目，实时落盘缓存。"""
        # 1. 加载历史缓存（保护人工锁定条目不被覆盖）
        cached_map: dict[str, DuskIRLine] = {}
        for item in load_ir_jsonl(cache_path):
            cached_map[item.id] = item

        merged: list[DuskIRLine] = []
        for ln in ir_lines:
            if ln.id in cached_map:
                cached = cached_map[ln.id]
                merged.append(cached)
            else:
                merged.append(ln.model_copy())

        # 2. 筛选待翻译条目
        pending_indices = [
            i for i, ln in enumerate(merged)
            if ln.status in {"pending", "flagged"} and not (ln.status == "locked")
        ]
        if limit is not None and limit >= 0:
            pending_indices = pending_indices[:limit]

        context_history: list[tuple[str, str, str]] = []
        # 预填充已有译文作为初始上下文
        if pending_indices and self.context_window > 0:
            first_idx = pending_indices[0]
            for prev in merged[max(0, first_idx - self.context_window) : first_idx]:
                if prev.dst.strip():
                    context_history.append((prev.speaker, prev.src, prev.dst))

        issues: list[QAIssue] = []
        for start in range(0, len(pending_indices), self.chunk_size):
            batch_indices = pending_indices[start : start + self.chunk_size]
            batch_lines = [merged[i] for i in batch_indices]

            protected_list: list[str] = []
            mappings: dict[str, dict[str, str]] = {}
            for ln in batch_lines:
                prot, mp = self.guard.protect(ln.src)
                protected_list.append(prot)
                mappings[ln.id] = mp

            sys_prompt, user_prompt = self.prompt_builder.build_messages(
                batch_lines, protected_list, context_history[-self.context_window :] if self.context_window else []
            )
            expected_ids = [ln.id for ln in batch_lines]
            raw_results = self.provider.translate_batch(sys_prompt, user_prompt, expected_ids)

            for ln, prot_src in zip(batch_lines, protected_list, strict=True):
                raw_dst = raw_results.get(ln.id, "")
                restored, ph_errors = self.guard.restore(raw_dst, mappings[ln.id])

                # 若占位符受损，执行单条重试（最多 qa_max_retries 次）
                retries = 0
                while (not raw_dst.strip() or ph_errors) and retries < self.qa_max_retries:
                    retries += 1
                    retry_sys, retry_user = self.prompt_builder.build_messages(
                        [ln], [prot_src], context_history[-self.context_window :] if self.context_window else []
                    )
                    retry_res = self.provider.translate_batch(retry_sys, retry_user, [ln.id])
                    raw_dst = retry_res.get(ln.id, raw_dst)
                    restored, ph_errors = self.guard.restore(raw_dst, mappings[ln.id])

                ln.dst = restored
                line_issues = self.qa.check_line(ln, placeholder_errors=ph_errors)
                ln.qa_flags = [it.code for it in line_issues]
                if any(it.severity == "error" for it in line_issues):
                    ln.status = "flagged"
                else:
                    ln.status = "translated"
                issues.extend(line_issues)

                if ln.dst.strip():
                    context_history.append((ln.speaker, ln.src, ln.dst))

            # 每批立即落盘，支持任意时刻中断续翻
            save_ir_jsonl(cache_path, merged)

        # 始终刷新一次缓存文件以保证状态最新
        save_ir_jsonl(cache_path, merged)
        return merged, issues
