"""Kirikiri2 KAG3 (.ks) 剧本文本提取与标签保留回写器。"""

from __future__ import annotations

import re

from duskport.models import DuskIRLine

_NAME_TAG_RE = re.compile(r'\[name\s+text="([^"]+)"[^\]]*\]')
_SPEAKER_BRACKET_RE = re.compile(r"^【([^】]+)】(.*)$")
_LINK_RE = re.compile(r"(\[link\b[^\]]*\])(.*?)(\[endlink\])")
_PURE_TAGS_RE = re.compile(r"^(?:\[[^\]]+\]\s*)+$")
_INLINE_TAG_STRIP_RE = re.compile(r"\[[^\]]+\]")


def _has_translatable_text(text: str) -> bool:
    stripped = _INLINE_TAG_STRIP_RE.sub("", text).strip()
    return bool(stripped) and any(ch.isalnum() or ord(ch) > 127 for ch in stripped)


def extract_kag_lines(text: str, rel_path: str) -> list[DuskIRLine]:
    """从 KAG3 .ks 脚本提取对话、旁白、角色名与分支选项。"""
    results: list[DuskIRLine] = []
    current_speaker = ""
    raw_lines = text.splitlines()

    for idx, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        # 跳过注释行与标签锚点
        if stripped.startswith(";") or stripped.startswith("*"):
            continue
        # 识别 @ 命令行（检查是否含 name 等文本属性）
        if stripped.startswith("@"):
            continue

        # 提取 [name text="..."] 角色名标签
        name_match = _NAME_TAG_RE.search(stripped)
        if name_match:
            current_speaker = name_match.group(1).strip()
            results.append(
                DuskIRLine(
                    id=f"{rel_path}:{idx}:name",
                    file=rel_path,
                    line_no=idx,
                    kind="name",
                    speaker=current_speaker,
                    src=current_speaker,
                )
            )
            # 若同一行没有其他正文，继续下一行
            rest = _NAME_TAG_RE.sub("", stripped).strip()
            if not rest or _PURE_TAGS_RE.fullmatch(rest):
                continue

        # 提取 [link ...]选项[endlink] 分支
        link_matches = list(_LINK_RE.finditer(raw_line))
        if link_matches:
            for m_idx, match in enumerate(link_matches):
                choice_text = match.group(2).strip()
                if _has_translatable_text(choice_text):
                    results.append(
                        DuskIRLine(
                            id=f"{rel_path}:{idx}:choice:{m_idx}",
                            file=rel_path,
                            line_no=idx,
                            kind="choice",
                            src=choice_text,
                            meta={"choice_index": m_idx},
                        )
                    )
            continue

        # 纯控制标签行跳过
        if _PURE_TAGS_RE.fullmatch(stripped):
            continue

        if not _has_translatable_text(stripped):
            continue

        # 识别行首【角色名】样式
        bracket_match = _SPEAKER_BRACKET_RE.match(stripped)
        if bracket_match:
            current_speaker = bracket_match.group(1).strip()
            body = bracket_match.group(2).strip()
            results.append(
                DuskIRLine(
                    id=f"{rel_path}:{idx}:name",
                    file=rel_path,
                    line_no=idx,
                    kind="name",
                    speaker=current_speaker,
                    src=current_speaker,
                )
            )
            if _has_translatable_text(body):
                results.append(
                    DuskIRLine(
                        id=f"{rel_path}:{idx}:text",
                        file=rel_path,
                        line_no=idx,
                        kind="dialogue",
                        speaker=current_speaker,
                        src=body,
                    )
                )
            continue

        kind = "dialogue" if current_speaker or "「" in stripped or "『" in stripped else "narration"
        results.append(
            DuskIRLine(
                id=f"{rel_path}:{idx}:text",
                file=rel_path,
                line_no=idx,
                kind=kind,
                speaker=current_speaker if kind == "dialogue" else "",
                src=stripped,
            )
        )
        # 翻页标签通常标志着本句说话结束
        if "[p]" in stripped or "[er]" in stripped or "[cm]" in stripped:
            current_speaker = ""

    return results


def apply_kag_translations(text: str, translations: dict[str, str], rel_path: str) -> str:
    """按唯一行 ID 精准回写 KAG 译文，完整保留原始指令、缩进、注释与标签。"""
    raw_lines = text.splitlines()
    out_lines: list[str] = []

    for idx, raw_line in enumerate(raw_lines, start=1):
        updated = raw_line

        # 1. 回写角色名标签
        name_id = f"{rel_path}:{idx}:name"
        if name_id in translations and translations[name_id].strip():
            new_name = translations[name_id].strip()
            if _NAME_TAG_RE.search(updated):
                updated = _NAME_TAG_RE.sub(
                    lambda m: m.group(0).replace(f'text="{m.group(1)}"', f'text="{new_name}"'),
                    updated,
                    count=1,
                )
            elif _SPEAKER_BRACKET_RE.match(updated.strip()):
                leading_ws = updated[: len(updated) - len(updated.lstrip())]
                body_match = _SPEAKER_BRACKET_RE.match(updated.strip())
                assert body_match is not None
                updated = f"{leading_ws}【{new_name}】{body_match.group(2)}"

        # 2. 回写分支选项
        link_matches = list(_LINK_RE.finditer(updated))
        if link_matches:
            parts: list[str] = []
            cursor = 0
            for m_idx, match in enumerate(link_matches):
                cid = f"{rel_path}:{idx}:choice:{m_idx}"
                parts.append(updated[cursor : match.start()])
                new_choice = translations.get(cid, match.group(2))
                parts.append(f"{match.group(1)}{new_choice}{match.group(3)}")
                cursor = match.end()
            parts.append(updated[cursor:])
            out_lines.append("".join(parts))
            continue

        # 3. 回写正文对话或旁白
        text_id = f"{rel_path}:{idx}:text"
        if text_id in translations and translations[text_id].strip():
            new_body = translations[text_id].strip()
            leading_ws = updated[: len(updated) - len(updated.lstrip())]
            if _SPEAKER_BRACKET_RE.match(updated.strip()):
                bm = _SPEAKER_BRACKET_RE.match(updated.strip())
                assert bm is not None
                updated = f"{leading_ws}【{bm.group(1)}】{new_body}"
            else:
                updated = f"{leading_ws}{new_body}"

        out_lines.append(updated)

    trailing_nl = "\n" if text.endswith("\n") else ""
    return "\n".join(out_lines) + trailing_nl
