"""《黄昏症候群探索篇》剧本字节码（K*LINK.CDB 剧本块）解析、IR 抽取与中文重编器。"""

from __future__ import annotations

import re
import struct
from pathlib import Path

from duskport.models import DuskIRLine

from .human_lz import human_compress_all, human_decompress_all
from .kfont import GLYPH_BYTES, KFontBank, render_cjk_glyph_4bpp

# 控制码分类（基于实证《探索篇》10 块与《究明篇》13 块字节码流及 CAP0/CAP5.EXE 分发反汇编）
_CTRL_TEXT_START_HI = {0x82, 0x83, 0x89, 0x8D}
_CTRL_TEXT_PAGE_BREAK_HI = {0x86}
_CTRL_TEXT_END_HI = {0x8A, 0xA8, 0xFF}
# 经 CAP0.EXE (0x80049210..0x80049F70) 与 CAP5.EXE (0x8003A2D0..0x8003B0B0) 反汇编实证：
# 0xC1..0xD9 演出/立绘/表情/音效/帧同步控制码及 0x8B/0x8C/0x8E/0x8F 执行后均不关闭文本框
_CTRL_INLINE_KEEP_TEXT_HI = frozenset(range(0xC1, 0xDA)) | frozenset({0x8B, 0x8C, 0x8E, 0x8F})
_CTRL_NEWLINE = 0x8100
_CTRL_TOKEN_RE = re.compile(r"(\[nl\]|\[ctrl:([0-9A-Fa-f]{4})\])")


def _ctrl_extra_words(word: int) -> int:
    """返回 0xC0..0xFE 控制码紧随的额外 uint16 参数字数。

    依据《探索篇》CAP0.EXE 与《究明篇》CAP5.EXE 完全同源的剧本 VM 分发树实证：
    - `0xC1/0xC8/0xCD/0xD0/0xD1/0xD2` 固定消耗 1 个额外参数 word；
    - `0xD6/0xD7/0xD8` 仅在低字节 `< 2` 时消耗 1 个额外参数 word；
    - `0xCE` 仅在低字节为 `1/3/4` 时消耗 1 个额外参数 word；
    - 其余 `0xC0..0xFE` 控制码不消耗额外参数 word。
    """
    hi = word >> 8
    lo = word & 0xFF
    if hi in (0xC1, 0xC8, 0xCD, 0xD0, 0xD1, 0xD2):
        return 1
    if hi in (0xD6, 0xD7, 0xD8):
        return 1 if lo < 2 else 0
    if hi == 0xCE:
        return 1 if lo in (1, 3, 4) else 0
    return 0

# 经实盘《黄昏症候群探索篇》序章 KFONT.CDB/chunk_000 与 K0LINK.CDB/chunk_013 全锚点精确核定的码表
TWILIGHT_CAP0_HIRA = "あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをん"
TWILIGHT_CAP0_KATA = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲン"
TWILIGHT_CAP0_KANJI = (
    "学校階番北側今使教室生徒入夕方時過前"
    "通女笑声聞旧舎段昼間日落上多金曜転死霊話夜中音楽真暗闇鳴事私友達"
    "雨言白影向見人子花目扉回呼年閉忘開静広感気行出先遠廊下奥実際信高"
    "小夏休後流隠供昨大丈夫緒来何逸島輩男窓外動怒君性格♥誰左帰瞬消故"
    "障普壊浦部結構知体育会系机待貼意様自分幻滅筆箱別持覚他趣味便好面"
    "空少遅情報召喚法返説明身長考込本当簡単度態協調足進悪逃局絶対；地"
    "岸井試訳封鎖電願倒右済残念熱心違淋昔留守遊記憶名不思議嫌憑途口葉"
    "欲無紅指輪頼買用題疑超傷根的最初証拠決確興始次反抗期早起秒門悔手"
    "洗配苦強偽谷川変親息切着鏡冗談振選択祈止追責任降尋引全然場所想終"
    "了眠泊屋答突"
)
TWILIGHT_CAP0_EXTRA_MAP: dict[int, str] = {
    0x00: "　",
    0x5F: "ぁ", 0x60: "ィ", 0x61: "ゥ", 0x62: "ェ", 0x63: "ォ",
    0x64: "ャ", 0x65: "ュ", 0x66: "ョ", 0x67: "ッ",
    0x69: "ガ", 0x6A: "ギ", 0x6B: "グ", 0x6C: "ゲ", 0x6D: "ゴ",
    0x6E: "ザ", 0x6F: "ジ", 0x70: "ズ", 0x71: "ゼ", 0x72: "ゾ",
    0x73: "ダ", 0x74: "ヂ", 0x75: "ヅ", 0x76: "デ", 0x77: "ド",
    0x78: "バ", 0x79: "ビ", 0x7A: "ブ", 0x7B: "ベ", 0x7C: "ボ",
    0x7D: "パ", 0x7E: "ピ", 0x7F: "プ",
    0x84: "０", 0x85: "１", 0x86: "２", 0x87: "３", 0x88: "４", 0x89: "５", 0x8A: "６",
    0x8D: "Ｃ",
    0x8F: "一", 0x90: "二", 0x91: "三",
    0x98: "ぁ", 0x9D: "っ", 0x9E: "ゃ", 0xA0: "ょ",
    0xA2: "が", 0xA3: "ぎ", 0xA4: "ぐ", 0xA5: "げ", 0xA6: "ご",
    0xA7: "ざ", 0xA8: "じ", 0xA9: "ず", 0xAB: "ぞ",
    0xAC: "だ", 0xAE: "づ", 0xAF: "で", 0xB0: "ど",
    0xB1: "ば", 0xB2: "び", 0xB3: "ぶ", 0xB4: "べ", 0xB6: "ぱ",
    0xBB: "ー",
    0xF0: "。", 0xF1: "、", 0xF2: "。", 0xF3: "？",
    0xFB: "「", 0xFC: "」", 0xFD: "…",
    0x102: "・", 0x103: "「", 0x104: "」", 0x107: "～",
}
TWILIGHT_CAP0_KANJI_BASE_SCRIPT_ID = 0x10C
TWILIGHT_CAP0_KANJI_BASE_KFONT_SLOT = 0x10E

# 由 6 个 CAP*.EXE 的 slot_table = (0, 3, 1, 5, 2, 7) 与 SsVabOpenHead(0x80031000) 实证的完整章节与剧本块映射
TWILIGHT_EXPLORATION_CHAPTERS: dict[str, dict[str, object]] = {
    "cap0": {
        "exe": "CAP0.EXE",
        "kfont_slot": 0,
        "max_sectors": 45,
        "cdb": "DAT/CAP0/K0LINK.CDB",
        "scripts": ["DAT/CAP0/K0LINK.CDB/chunk_013.bin"],
    },
    "cap1": {
        "exe": "CAP1.EXE",
        "kfont_slot": 3,
        "max_sectors": 45,
        "cdb": "DAT/CAP1/K1LINK.CDB",
        "scripts": [
            "DAT/CAP1/K1LINK.CDB/chunk_018.bin",
            "DAT/CAP1/K1LINK.CDB/chunk_020.bin",
        ],
    },
    "cap2": {
        "exe": "CAP2.EXE",
        "kfont_slot": 1,
        "max_sectors": 45,
        "cdb": "DAT/CAP2/K2LINK.CDB",
        "scripts": [
            "DAT/CAP2/K2LINK.CDB/chunk_007.bin",
            "DAT/CAP2/K2LINK.CDB/chunk_019.bin",
        ],
    },
    "cap3": {
        "exe": "CAP3.EXE",
        "kfont_slot": 5,
        "max_sectors": 45,
        "cdb": "DAT/CAP3/K3LINK.CDB",
        "scripts": [
            "DAT/CAP3/K3LINK.CDB/chunk_000.bin",
            "DAT/CAP3/K3LINK.CDB/chunk_001.bin",
        ],
    },
    "cap4": {
        "exe": "CAP4.EXE",
        "kfont_slot": 2,
        "max_sectors": 45,
        "cdb": "DAT/CAP4/W4LINK.CDB",
        "scripts": [
            "DAT/CAP4/W4LINK.CDB/chunk_000.bin",
            "DAT/CAP4/W4LINK.CDB/chunk_001.bin",
        ],
    },
    "capx": {
        "exe": "CAPX.EXE",
        "kfont_slot": 7,
        "max_sectors": 45,
        "cdb": "DAT/CAPX/WXLINK.CDB",
        "scripts": ["DAT/CAPX/WXLINK.CDB/chunk_000.bin"],
    },
}

# 《黄昏症候群究明篇》7 章实证映射（slot_table = (2,3,0,5,6,4,7,0) 与各自 SsVabOpenHead .VH 缓冲硬上限）
TWILIGHT_KYUMEI_CHAPTERS: dict[str, dict[str, object]] = {
    "cap5": {
        "exe": "CAP5.EXE",
        "kfont_slot": 2,
        "max_sectors": 45,
        "cdb": "DAT/CAP5/W5LINK.CDB",
        "scripts": [
            "DAT/CAP5/W5LINK.CDB/chunk_000.bin",
            "DAT/CAP5/W5LINK.CDB/chunk_001.bin",
        ],
    },
    "cap6": {
        "exe": "CAP6.EXE",
        "kfont_slot": 3,
        "max_sectors": 43,
        "cdb": "DAT/CAP6/W6LINK.CDB",
        "scripts": [
            "DAT/CAP6/W6LINK.CDB/chunk_000.bin",
            "DAT/CAP6/W6LINK.CDB/chunk_001.bin",
        ],
    },
    "cap7": {
        "exe": "CAP7.EXE",
        "kfont_slot": 0,
        "max_sectors": 45,
        "cdb": "DAT/CAP7/H7LINK.CDB",
        "scripts": [
            "DAT/CAP7/H7LINK.CDB/chunk_001.bin",
            "DAT/CAP7/YHLINK.CDB/chunk_001.bin",
        ],
    },
    "cap8": {
        "exe": "CAP8.EXE",
        "kfont_slot": 5,
        "max_sectors": 41,
        "cdb": "DAT/CAP8/K8LINK.CDB",
        "scripts": [
            "DAT/CAP8/K8LINK.CDB/chunk_008.bin",
            "DAT/CAP8/K8LINK.CDB/chunk_009.bin",
        ],
    },
    "cap9": {
        "exe": "CAP9.EXE",
        "kfont_slot": 6,
        "max_sectors": 45,
        "cdb": "DAT/CAP9/K9LINK.CDB",
        "scripts": [
            "DAT/CAP9/K9LINK.CDB/chunk_008.bin",
            "DAT/CAP9/K9LINK.CDB/chunk_009.bin",
        ],
    },
    "capa": {
        "exe": "CAPA.EXE",
        "kfont_slot": 4,
        "max_sectors": 40,
        "cdb": "DAT/CAPA/KALINK.CDB",
        "scripts": [
            "DAT/CAPA/KALINK.CDB/chunk_008.bin",
            "DAT/CAPA/KALINK.CDB/chunk_009.bin",
        ],
    },
    "caph": {
        "exe": "CAPH.EXE",
        "kfont_slot": 7,
        "max_sectors": 19,
        "cdb": "DAT/CAPH/YHLINK.CDB",
        "scripts": ["DAT/CAPH/YHLINK.CDB/chunk_001.bin"],
    },
}

# 纯中文环境下安全保留的前 0x10E 基础槽位集合（其余纯日文假名槽位可在超限时置空以节省扇区）
_KEEP_PREFIX_SLOTS = (
    set(range(0, 4))          # 光标/翻页/确认图标/空格
    | set(range(0x84, 0x96))  # 全角数字、字母与中文数字
    | set(range(0xF0, 0x10E)) # 常用标点符号与系统末尾占位
)


def script_id_to_char(
    word: int,
    kfont_tbl: dict[int, str] | None = None,
    use_cap0_kanji: bool = True,
) -> str:
    """将《黄昏症候群探索篇》剧本逻辑字形 ID 精确映射为 Unicode 字符。

    - `< 0x10C`：6 个正式 KFONT 槽位前 0x10E 字模 270/270 完全一致，统一复用基础区；
    - `>= 0x10C`：当 `use_cap0_kanji=True` 时优先使用精校序章表，否则直接查 `kfont_tbl[word + 2]`。
    """
    if word in TWILIGHT_CAP0_EXTRA_MAP:
        return TWILIGHT_CAP0_EXTRA_MAP[word]
    if 1 <= word <= 46:
        return TWILIGHT_CAP0_HIRA[word - 1]
    if 47 <= word <= 92:
        return TWILIGHT_CAP0_KATA[word - 47]
    if word >= TWILIGHT_CAP0_KANJI_BASE_SCRIPT_ID:
        if use_cap0_kanji:
            k_idx = word - TWILIGHT_CAP0_KANJI_BASE_SCRIPT_ID
            if 0 <= k_idx < len(TWILIGHT_CAP0_KANJI):
                return TWILIGHT_CAP0_KANJI[k_idx]
        if kfont_tbl is not None:
            return kfont_tbl.get(word + 2, f"<{word:03X}>")
    if kfont_tbl is not None:
        return kfont_tbl.get(word, f"<{word:03X}>")
    return f"<{word:03X}>"


def rebuild_kfont_chinese_compat(
    orig_bank: KFontBank,
    used_chars: list[str],
    zh_font_path: Path,
    base_kfont_slot: int = TWILIGHT_CAP0_KANJI_BASE_KFONT_SLOT,
    font_size: int = 14,
    crisp: bool = False,
) -> tuple[KFontBank, dict[str, int]]:
    """免改 EXE 原生中文 KFONT 重建器。

    - 完整保留原字库前 `base_kfont_slot` (默认 `0x10E` = 270) 个系统与基础字形；
    - 将所有去重简体中文字符与标点按序追加于 `>= 0x10E`；
    - 返回 `(新 KFontBank, char_to_script_id)`，其中 `script_id = kfont_slot - 2`（即 `>= 0x10C`）。
    """
    prefix_glyphs = list(orig_bank.glyphs[:base_kfont_slot])
    while len(prefix_glyphs) < base_kfont_slot:
        prefix_glyphs.append(b"\x44" * GLYPH_BYTES)

    char_to_script_id: dict[str, int] = {"　": 0x00}
    glyphs = prefix_glyphs

    for ch in used_chars:
        if ch in char_to_script_id or ch == "\n":
            continue
        kfont_slot = len(glyphs)
        glyphs.append(render_cjk_glyph_4bpp(ch, zh_font_path, font_size=font_size, crisp=crisp))
        char_to_script_id[ch] = kfont_slot - 2

    return KFontBank(clut=orig_bank.clut, glyphs=glyphs), char_to_script_id


def rebuild_kfont_chinese_safe(
    orig_bank: KFontBank,
    used_chars: list[str],
    zh_font_path: Path,
    max_sectors: int = 52,
    base_kfont_slot: int = TWILIGHT_CAP0_KANJI_BASE_KFONT_SLOT,
    font_size: int = 14,
    pad_sector: int = 2048,
) -> tuple[KFontBank, dict[str, int], dict[str, object]]:
    """严格遵守 PS1 RAM 缓冲上限（默认 52 扇区 / 106,496 B）的中文 KFONT 安全重建器。

    自动按三层策略尝试压缩至 `<= max_sectors` 扇区（不改变 `>= 0x10E` 索引偏移）：
    1. `aa_full_prefix`：完整保留 270 个前缀字模 + 抗锯齿中文点阵；
    2. `crisp_full_prefix`：完整保留 270 个前缀字模 + 3 色锐利点阵（大幅降低碎片灰阶）；
    3. `crisp_trimmed_kana`：3 色锐利点阵 + 清空纯日文假名槽位（保留光标/空格/数字/标点）。
    """
    blank_glyph = b"\x44" * GLYPH_BYTES
    attempts = [
        ("aa_full_prefix", False, False),
        ("crisp_full_prefix", True, False),
        ("crisp_trimmed_kana", True, True),
    ]
    best_info: dict[str, object] = {}

    for mode, crisp, trim_kana in attempts:
        bank, char_to_id = rebuild_kfont_chinese_compat(
            orig_bank,
            used_chars,
            zh_font_path,
            base_kfont_slot=base_kfont_slot,
            font_size=font_size,
            crisp=crisp,
        )
        trimmed_count = 0
        if trim_kana:
            new_glyphs = list(bank.glyphs)
            for idx in range(base_kfont_slot):
                if idx not in _KEEP_PREFIX_SLOTS and new_glyphs[idx] != blank_glyph:
                    new_glyphs[idx] = blank_glyph
                    trimmed_count += 1
            bank = KFontBank(clut=bank.clut, glyphs=new_glyphs)

        blob = human_compress_all([bank.clut, *bank.glyphs], pad_sector=pad_sector)
        sectors = len(blob) // pad_sector if pad_sector > 0 else (len(blob) + 2047) // 2048
        info: dict[str, object] = {
            "mode": mode,
            "crisp": crisp,
            "trim_kana": trim_kana,
            "trimmed_prefix_slots": trimmed_count,
            "glyph_count": len(bank.glyphs),
            "unique_cjk_chars": len(char_to_id) - 1,
            "compressed_bytes": len(blob),
            "sectors": sectors,
            "max_sectors": max_sectors,
            "fits": sectors <= max_sectors,
        }
        best_info = info
        if sectors <= max_sectors:
            return bank, char_to_id, info

    raise RuntimeError(
        f"中文字库超出 PS1 RAM 安全上限：{best_info['sectors']} > {max_sectors} 扇区 "
        f"（{best_info['compressed_bytes']} B，含 {best_info['unique_cjk_chars']} 个独立字符），"
        "请收敛该章低频罕见汉字后重试。"
    )


def _decode_words(seg: bytes) -> list[int]:
    usable = (len(seg) // 2) * 2
    return list(struct.unpack(f"<{usable // 2}H", seg[:usable]))


def _encode_words(words: list[int]) -> bytes:
    if not words:
        return b""
    return struct.pack(f"<{len(words)}H", *words)


def parse_twilight_chunk(chunk_path: Path, glyph_count: int) -> list[dict[str, object]]:
    """解析剧本 chunk 内的全部段，精确分离控制指令与文本 Span。

    状态机支持：
    - `0x8Dxx` 带说话人对话、`0x8900` 无说话人旁白、`0x82xx` 选项/变色、`0x83xx` 速度/强调；
    - `0x86xx` 翻页清屏后保持文本窗开启，覆盖无 `0x8900` 前导的续页旁白；
    - `0x8Axx` / `0xA8xx` / `0xFFxx` 硬关闭文本窗、选项结束或段结束；
    - 在文本区内再次遇到起点控制码时先 flush 再切新跨度，避免吞掉后续正文。
    """
    raw_segs = human_decompress_all(chunk_path.read_bytes())
    parsed_segs: list[dict[str, object]] = []

    for seg_idx, seg in enumerate(raw_segs):
        words = _decode_words(seg)
        tokens: list[dict[str, object]] = []
        i = 0
        n = len(words)
        in_text = False
        start_op = 0
        prev_ctrl = 0
        speaker_id = ""
        text_start_idx = -1
        text_words: list[int] = []

        def _flush_text() -> None:
            nonlocal text_words, text_start_idx
            # 排除仅含全角空格 (0x0000) 与控制码的纯排版填充（如 [8900]　[8301]）
            if text_words and any(0 < w < glyph_count for w in text_words):
                tokens.append(
                    {
                        "type": "text",
                        "speaker": speaker_id,
                        "start_op": start_op,
                        "prev_ctrl": prev_ctrl,
                        "start_word": text_start_idx,
                        "words": text_words,
                    }
                )
            elif text_words:
                tokens.append({"type": "ctrl", "words": text_words})
            text_words = []
            text_start_idx = -1

        while i < n:
            w = words[i]
            hi = w >> 8

            if not in_text:
                if hi in _CTRL_TEXT_START_HI:
                    in_text = True
                    start_op = w
                    speaker_id = f"speaker_{w & 0xFF:02d}" if hi == 0x8D else ""
                    tokens.append({"type": "ctrl", "words": [w]})
                    i += 1
                else:
                    extra = _ctrl_extra_words(w) if w >= 0xC000 and w != 0xFFFF else 0
                    end = min(n, i + 1 + extra)
                    prev_ctrl = w
                    tokens.append({"type": "ctrl", "words": words[i:end]})
                    i = end
                continue

            # 处于文本区内：硬结束码（关窗 / 选项结束 / 段结束）
            if hi in _CTRL_TEXT_END_HI:
                _flush_text()
                in_text = False
                start_op = 0
                speaker_id = ""
                prev_ctrl = w
                tokens.append({"type": "ctrl", "words": [w]})
                i += 1
                continue

            # 翻页清屏但保持文本窗开启（覆盖续页旁白）
            if hi in _CTRL_TEXT_PAGE_BREAK_HI:
                _flush_text()
                in_text = True
                start_op = w
                speaker_id = ""
                prev_ctrl = w
                tokens.append({"type": "ctrl", "words": [w]})
                i += 1
                continue

            # 文本区内遇到新的起点控制码（如 0x8900 -> 0x8D02、0x8302 强调、0x8202 变色）
            if hi in _CTRL_TEXT_START_HI:
                _flush_text()
                in_text = True
                start_op = w
                speaker_id = f"speaker_{w & 0xFF:02d}" if hi == 0x8D else ""
                tokens.append({"type": "ctrl", "words": [w]})
                i += 1
                continue

            if w == _CTRL_NEWLINE or hi in (0x84, 0x85):
                if text_start_idx == -1:
                    text_start_idx = i
                text_words.append(w)
                i += 1
                continue

            if 0 <= w < glyph_count:
                if text_start_idx == -1:
                    text_start_idx = i
                text_words.append(w)
                i += 1
                continue

            # 文本区内穿插的演出/立绘/表情/音效控制码：保留其参数并维持文本框开启
            if hi in _CTRL_INLINE_KEEP_TEXT_HI:
                _flush_text()
                extra = _ctrl_extra_words(w) if w >= 0xC000 else 0
                end = min(n, i + 1 + extra)
                in_text = True
                start_op = w
                speaker_id = ""
                prev_ctrl = w
                tokens.append({"type": "ctrl", "words": words[i:end]})
                i = end
                continue

            # 遇到其他未知高字节控制码时先结束当前文本段并原样保留控制码
            _flush_text()
            in_text = False
            start_op = 0
            speaker_id = ""
            prev_ctrl = w
            tokens.append({"type": "ctrl", "words": [w]})
            i += 1

        _flush_text()
        parsed_segs.append(
            {
                "seg_idx": seg_idx,
                "word_count": n,
                "tokens": tokens,
            }
        )

    return parsed_segs


def _words_to_text(
    words: list[int],
    tbl: dict[int, str],
    glyph_count: int,
    use_twilight_map: bool = False,
    use_cap0_kanji: bool = True,
) -> str:
    parts: list[str] = []
    for w in words:
        if w == _CTRL_NEWLINE:
            parts.append("[nl]")
        elif w >= 0x8000:
            parts.append(f"[ctrl:{w:04X}]")
        elif 0 <= w < glyph_count:
            if use_twilight_map:
                parts.append(script_id_to_char(w, tbl, use_cap0_kanji=use_cap0_kanji))
            else:
                parts.append(tbl.get(w, f"<{w:03X}>"))
        else:
            parts.append(f"[ctrl:{w:04X}]")
    return "".join(parts)


def _text_to_words(text: str, char_to_id: dict[str, int]) -> list[int]:
    words: list[int] = []
    pos = 0
    for m in _CTRL_TOKEN_RE.finditer(text):
        plain = text[pos : m.start()]
        for ch in plain:
            if ch in char_to_id:
                words.append(char_to_id[ch])
            elif ch == "\n":
                words.append(_CTRL_NEWLINE)
            else:
                words.append(char_to_id.get("　", 3))
        if m.group(1) == "[nl]":
            words.append(_CTRL_NEWLINE)
        else:
            words.append(int(m.group(2), 16))
        pos = m.end()

    for ch in text[pos:]:
        if ch in char_to_id:
            words.append(char_to_id[ch])
        elif ch == "\n":
            words.append(_CTRL_NEWLINE)
        else:
            words.append(char_to_id.get("　", 3))
    return words


def extract_twilight_ir(
    chunk_path: Path,
    tbl: dict[int, str],
    glyph_count: int,
    rel_label: str = "cap0",
    use_twilight_map: bool = False,
    use_cap0_kanji: bool = True,
) -> list[DuskIRLine]:
    """将《黄昏症候群》剧本块抽取为统一 DuskIR 列表（保留 [nl] 与 [ctrl:XXXX] 锚点）。"""
    parsed = parse_twilight_chunk(chunk_path, glyph_count=glyph_count)
    lines: list[DuskIRLine] = []
    seq = 0

    for seg in parsed:
        seg_idx = int(seg["seg_idx"])
        t_idx = 0
        for tok in seg["tokens"]:
            if tok["type"] != "text":
                continue
            words = list(tok["words"])
            text = _words_to_text(
                words,
                tbl,
                glyph_count,
                use_twilight_map=use_twilight_map,
                use_cap0_kanji=use_cap0_kanji,
            )
            speaker = str(tok.get("speaker") or "")
            start_op = int(tok.get("start_op", 0))
            prev_ctrl = int(tok.get("prev_ctrl", 0))
            if speaker:
                kind = "dialogue"
            elif start_op == 0x8200 and (prev_ctrl >> 8) == 0x98:
                kind = "choice"
            else:
                kind = "narration"
            seq += 1
            lines.append(
                DuskIRLine(
                    id=f"{rel_label}:seg{seg_idx:03d}:t{t_idx:02d}",
                    file=rel_label,
                    line_no=seq,
                    kind=kind,
                    speaker=speaker,
                    src=text,
                    meta={
                        "seg_idx": seg_idx,
                        "text_idx": t_idx,
                        "start_word": int(tok["start_word"]),
                        "start_op": f"0x{start_op:04X}",
                    },
                )
            )
            t_idx += 1

    return lines


def rebuild_twilight_chunk(
    orig_chunk_path: Path,
    lines: list[DuskIRLine],
    char_to_id: dict[str, int],
    glyph_count: int,
    out_path: Path,
    pad_sector: int = 2048,
) -> int:
    """将中文译文按新字库 char_to_id 重编回兼容 Human LZ/RLE 的剧本 chunk。"""
    parsed = parse_twilight_chunk(orig_chunk_path, glyph_count=glyph_count)
    trans_map: dict[tuple[int, int], str] = {}
    for ln in lines:
        if ln.dst.strip() and "seg_idx" in ln.meta and "text_idx" in ln.meta:
            trans_map[(int(ln.meta["seg_idx"]), int(ln.meta["text_idx"]))] = ln.dst

    rebuilt_segments: list[bytes] = []
    replaced = 0
    for seg in parsed:
        seg_idx = int(seg["seg_idx"])
        out_words: list[int] = []
        t_idx = 0
        for tok in seg["tokens"]:
            if tok["type"] != "text":
                out_words.extend(int(w) for w in tok["words"])
                continue
            key = (seg_idx, t_idx)
            if key in trans_map:
                out_words.extend(_text_to_words(trans_map[key], char_to_id))
                replaced += 1
            else:
                out_words.extend(int(w) for w in tok["words"])
            t_idx += 1
        rebuilt_segments.append(_encode_words(out_words))

    blob = human_compress_all(rebuilt_segments, pad_sector=pad_sector)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(blob)
    return replaced
