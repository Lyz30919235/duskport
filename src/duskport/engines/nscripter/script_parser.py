"""NScripter (0.txt / nscript) 剧本文本提取与控制符保留回写器。"""

from __future__ import annotations

import re

from duskport.assets.encoding import wrap_cjk_line
from duskport.models import DuskIRLine

_SELECT_RE = re.compile(r'^(\s*select\s+)(.+)$', re.IGNORECASE)
_CHOICE_STR_RE = re.compile(r'"([^"]*)"')
_COMMAND_LINE_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*(\s|,|$)")
_TRAILING_CTRL_RE = re.compile(r"([@\\/]+)$")


def _is_dialogue_line(stripped: str) -> bool:
    if not stripped or stripped.startswith(";") or stripped.startswith("*"):
        return False
    if stripped.startswith("`"):
        return True
    # 纯 ASCII 命令/定义行（如 *define, mov %0,1, bg "bg.jpg",1）跳过
    if _COMMAND_LINE_RE.match(stripped) and ord(stripped[0]) < 128:
        return False
    # 含日文/中文等非 ASCII 字符视为对话或旁白
    return any(ord(ch) > 127 for ch in stripped)


def extract_nscripter_lines(text: str, rel_path: str) -> list[DuskIRLine]:
    """提取 NScripter 剧本中的对话、旁白与 select 分支选项。"""
    results: list[DuskIRLine] = []
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(";") or stripped.startswith("*"):
            continue

        sel_match = _SELECT_RE.match(raw_line)
        if sel_match:
            tail = sel_match.group(2)
            for c_idx, cm in enumerate(_CHOICE_STR_RE.finditer(tail)):
                option = cm.group(1).strip()
                if option and any(ord(ch) > 127 or ch.isalnum() for ch in option):
                    results.append(
                        DuskIRLine(
                            id=f"{rel_path}:{idx}:choice:{c_idx}",
                            file=rel_path,
                            line_no=idx,
                            kind="choice",
                            src=option,
                            meta={"choice_index": c_idx},
                        )
                    )
            continue

        if _is_dialogue_line(stripped):
            body = stripped[1:] if stripped.startswith("`") else stripped
            # 简单识别「」或【角色名】
            speaker = ""
            kind = "narration"
            if body.startswith("【") and "】" in body:
                end = body.index("】")
                speaker = body[1:end].strip()
                kind = "dialogue"
            elif "「" in body or "『" in body:
                kind = "dialogue"

            results.append(
                DuskIRLine(
                    id=f"{rel_path}:{idx}:text",
                    file=rel_path,
                    line_no=idx,
                    kind=kind,
                    speaker=speaker,
                    src=body,
                )
            )
    return results


def apply_nscripter_translations(
    text: str,
    translations: dict[str, str],
    rel_path: str,
    max_line_width: int = 28,
) -> str:
    """回写 NScripter 译文，保留行尾控制符（@ / \\ / /）并对超长中文行安全折行。"""
    out_lines: list[str] = []
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        sel_match = _SELECT_RE.match(raw_line)
        if sel_match:
            prefix, tail = sel_match.group(1), sel_match.group(2)
            choice_counter = 0

            def _replace_choice(m: re.Match[str]) -> str:
                nonlocal choice_counter
                cid = f"{rel_path}:{idx}:choice:{choice_counter}"
                choice_counter += 1
                new_val = translations.get(cid)
                return f'"{new_val.strip()}"' if (new_val and new_val.strip()) else m.group(0)

            out_lines.append(prefix + _CHOICE_STR_RE.sub(_replace_choice, tail))
            continue

        tid = f"{rel_path}:{idx}:text"
        if tid in translations and translations[tid].strip():
            leading_ws = raw_line[: len(raw_line) - len(raw_line.lstrip())]
            orig_stripped = raw_line.strip()
            has_backtick = orig_stripped.startswith("`")
            orig_body = orig_stripped[1:] if has_backtick else orig_stripped
            new_body = translations[tid].strip()

            # 若原行末尾有分页/等待符而译文遗漏，自动兜底补齐
            ctrl_m = _TRAILING_CTRL_RE.search(orig_body)
            trailing_ctrl = ""
            if ctrl_m:
                expected_ctrl = ctrl_m.group(1)
                if new_body.endswith(expected_ctrl):
                    trailing_ctrl = expected_ctrl
                    new_body = new_body[: -len(expected_ctrl)]
                else:
                    trailing_ctrl = expected_ctrl

            wrapped = wrap_cjk_line(new_body, max_chars=max_line_width)
            prefix = "`" if has_backtick else ""
            out_lines.append(f"{leading_ws}{prefix}{wrapped}{trailing_ctrl}")
        else:
            out_lines.append(raw_line)

    trailing_nl = "\n" if text.endswith("\n") else ""
    return "\n".join(out_lines) + trailing_nl
