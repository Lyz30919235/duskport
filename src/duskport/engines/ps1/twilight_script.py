"""《黄昏症候群探索篇》剧本字节码（K*LINK.CDB 剧本块）解析、IR 抽取与中文重编器。"""

from __future__ import annotations

import re
import struct
from pathlib import Path

from duskport.models import DuskIRLine

from .human_lz import human_compress_all, human_decompress_all
from .kfont import GLYPH_BYTES, KFontBank, render_cjk_glyph_4bpp

# 控制码分类（基于实证 K0LINK/chunk_013.bin 字节码流）
_CTRL_TEXT_START_HI = {0x83, 0x8D}
_CTRL_TEXT_END_HI = {0x86, 0x8A, 0xFF}
_CTRL_NEWLINE = 0x8100
_CTRL_TOKEN_RE = re.compile(r"(\[nl\]|\[ctrl:([0-9A-Fa-f]{4})\])")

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


def script_id_to_char(word: int, kfont_tbl: dict[int, str] | None = None) -> str:
    """将《黄昏症候群探索篇》序章剧本逻辑字形 ID 精确映射为 Unicode 字符。"""
    if word in TWILIGHT_CAP0_EXTRA_MAP:
        return TWILIGHT_CAP0_EXTRA_MAP[word]
    if 1 <= word <= 46:
        return TWILIGHT_CAP0_HIRA[word - 1]
    if 47 <= word <= 92:
        return TWILIGHT_CAP0_KATA[word - 47]
    if word >= TWILIGHT_CAP0_KANJI_BASE_SCRIPT_ID:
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
        glyphs.append(render_cjk_glyph_4bpp(ch, zh_font_path, font_size=font_size))
        char_to_script_id[ch] = kfont_slot - 2

    return KFontBank(clut=orig_bank.clut, glyphs=glyphs), char_to_script_id


def _decode_words(seg: bytes) -> list[int]:
    usable = (len(seg) // 2) * 2
    return list(struct.unpack(f"<{usable // 2}H", seg[:usable]))


def _encode_words(words: list[int]) -> bytes:
    if not words:
        return b""
    return struct.pack(f"<{len(words)}H", *words)


def parse_twilight_chunk(chunk_path: Path, glyph_count: int) -> list[dict[str, object]]:
    """解析剧本 chunk 内的全部段，精确分离控制指令与文本 Span。"""
    raw_segs = human_decompress_all(chunk_path.read_bytes())
    parsed_segs: list[dict[str, object]] = []

    for seg_idx, seg in enumerate(raw_segs):
        words = _decode_words(seg)
        tokens: list[dict[str, object]] = []
        i = 0
        n = len(words)
        in_text = False
        speaker_id = ""
        text_start_idx = -1
        text_words: list[int] = []

        def _flush_text() -> None:
            nonlocal text_words, text_start_idx
            if text_words and any(w < glyph_count for w in text_words):
                tokens.append(
                    {
                        "type": "text",
                        "speaker": speaker_id,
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
                    if hi == 0x8D:
                        speaker_id = f"speaker_{w & 0xFF:02d}"
                    else:
                        speaker_id = ""
                    tokens.append({"type": "ctrl", "words": [w]})
                else:
                    tokens.append({"type": "ctrl", "words": [w]})
                i += 1
                continue

            # 处于文本区内
            if hi in _CTRL_TEXT_END_HI:
                _flush_text()
                in_text = False
                speaker_id = ""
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

            # 遇到其他未知高字节控制码时先结束当前文本段并原样保留控制码
            _flush_text()
            in_text = False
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
) -> str:
    parts: list[str] = []
    for w in words:
        if w == _CTRL_NEWLINE:
            parts.append("[nl]")
        elif w >= 0x8000:
            parts.append(f"[ctrl:{w:04X}]")
        elif 0 <= w < glyph_count:
            if use_twilight_map:
                parts.append(script_id_to_char(w, tbl))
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
            text = _words_to_text(words, tbl, glyph_count, use_twilight_map=use_twilight_map)
            speaker = str(tok.get("speaker") or "")
            seq += 1
            lines.append(
                DuskIRLine(
                    id=f"{rel_label}:seg{seg_idx:03d}:t{t_idx:02d}",
                    file=rel_label,
                    line_no=seq,
                    kind="dialogue" if speaker else "narration",
                    speaker=speaker,
                    src=text,
                    meta={"seg_idx": seg_idx, "text_idx": t_idx},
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
