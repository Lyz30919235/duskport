"""自动化译文质检器（对齐/控制符完整/假名残留/术语命中/行宽预警）。"""

from __future__ import annotations

import re

from duskport.assets.encoding import display_width
from duskport.models import DuskIRLine, QAIssue

from .glossary import GlossaryStore

_KANA_RE = re.compile(r"[\u3040-\u309f\u30a0-\u30ff]+")
_TAG_STRIP_RE = re.compile(r"\[[^\]]+\]")
_TOKEN_RE = re.compile(r"⟦T\d+⟧")


class TranslationQA:
    def __init__(
        self,
        glossary: GlossaryStore | None = None,
        max_line_width: int = 28,
    ) -> None:
        self.glossary = glossary or GlossaryStore()
        self.max_line_width = max_line_width

    def check_line(
        self,
        line: DuskIRLine,
        placeholder_errors: list[str] | None = None,
    ) -> list[QAIssue]:
        issues: list[QAIssue] = []
        dst = line.dst or ""

        if not dst.strip():
            issues.append(
                QAIssue(
                    line_id=line.id,
                    code="EMPTY_TRANSLATION",
                    severity="error",
                    message="译文为空",
                )
            )
            return issues

        if placeholder_errors:
            for err in placeholder_errors:
                issues.append(
                    QAIssue(
                        line_id=line.id,
                        code="PLACEHOLDER_MISMATCH",
                        severity="error",
                        message=err,
                    )
                )

        if _TOKEN_RE.search(dst):
            issues.append(
                QAIssue(
                    line_id=line.id,
                    code="UNRESTORED_TOKEN",
                    severity="error",
                    message="译文中仍残留未还原的 ⟦Tn⟧ 占位锚点",
                )
            )

        clean_dst = _TAG_STRIP_RE.sub("", dst)
        kana_hits = _KANA_RE.findall(clean_dst)
        if kana_hits:
            sample = "、".join(kana_hits[:3])
            issues.append(
                QAIssue(
                    line_id=line.id,
                    code="KANA_RESIDUAL",
                    severity="warning",
                    message=f"疑似残留未译假名：{sample}",
                )
            )

        missed_terms = self.glossary.check_terms(line.src, dst)
        if missed_terms:
            issues.append(
                QAIssue(
                    line_id=line.id,
                    code="GLOSSARY_MISS",
                    severity="warning",
                    message=f"未命中锁定术语：{', '.join(missed_terms)}",
                )
            )

        # 行宽检查（先将 [nl] 视作真实换行，再剥离其余控制标签后逐段判断）
        width_dst = _TAG_STRIP_RE.sub("", dst.replace("[nl]", "\n"))
        max_cols = self.max_line_width * 2
        for seg in width_dst.splitlines():
            if display_width(seg) > max_cols:
                issues.append(
                    QAIssue(
                        line_id=line.id,
                        code="LINE_TOO_WIDE",
                        severity="warning",
                        message=f"单行显示宽度偏大（约 {display_width(seg) / 2:.1f} 字，建议 <= {self.max_line_width} 字）",
                    )
                )
                break

        return issues

    def check_all(self, lines: list[DuskIRLine]) -> list[QAIssue]:
        all_issues: list[QAIssue] = []
        for ln in lines:
            issues = self.check_line(ln)
            ln.qa_flags = [i.code for i in issues]
            if any(i.severity == "error" for i in issues) and ln.status != "locked":
                ln.status = "flagged"
            all_issues.extend(issues)
        return all_issues
