"""双层控制符 / KAG 标签 / Ruby 注音 / NScripter 分页符占位保护与还原器。"""

from __future__ import annotations

import re

# 按优先级匹配：KAG 方括号标签 > 格式化占位符 > 字面换行 > NScripter 行尾控制符
_INLINE_PROTECT_RE = re.compile(
    r"(\[[^\]]+\]|%[sdif]|\\n)"
)
_TRAILING_NS_CTRL_RE = re.compile(r"([@\\/]+)$")
_TOKEN_RE = re.compile(r"⟦T(\d+)⟧")


class PlaceholderGuard:
    """将引擎控制符替换为不可变锚点 `⟦Tn⟧`，返回后强制核对完整性。"""

    def protect(self, text: str) -> tuple[str, dict[str, str]]:
        mapping: dict[str, str] = {}
        counter = 0

        def _alloc(raw: str) -> str:
            nonlocal counter
            token = f"⟦T{counter}⟧"
            counter += 1
            mapping[token] = raw
            return token

        # 1. 保护行尾 NScripter 等待/翻页符（先剥离再替换，避免误伤正文）
        trailing_token = ""
        m_tail = _TRAILING_NS_CTRL_RE.search(text)
        body = text
        if m_tail:
            body = text[: m_tail.start()]
            trailing_raw = m_tail.group(1)
            trailing_token = _alloc(trailing_raw)

        # 2. 保护行内 KAG 标签、格式化占位符、\n
        protected_body = _INLINE_PROTECT_RE.sub(lambda m: _alloc(m.group(1)), body)
        return protected_body + trailing_token, mapping

    def restore(self, translated_text: str, mapping: dict[str, str]) -> tuple[str, list[str]]:
        """校验译文中的占位令牌集合与数量是否 100% 匹配，并还原真实控制符。"""
        errors: list[str] = []
        found_tokens = [f"⟦T{num}⟧" for num in _TOKEN_RE.findall(translated_text)]

        expected_keys = list(mapping.keys())
        missing = [k for k in expected_keys if found_tokens.count(k) < 1]
        duplicated = [k for k in expected_keys if found_tokens.count(k) > 1]
        unknown = sorted(set(found_tokens) - set(expected_keys))

        if missing:
            errors.append(f"缺失占位锚点：{', '.join(missing)}")
        if duplicated:
            errors.append(f"重复占位锚点：{', '.join(duplicated)}")
        if unknown:
            errors.append(f"出现伪造/未知锚点：{', '.join(unknown)}")

        restored = translated_text
        for token, raw in mapping.items():
            restored = restored.replace(token, raw)
        return restored, errors
