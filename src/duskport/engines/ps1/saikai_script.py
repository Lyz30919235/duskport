"""PlayStation 1 Spike《黄昏症候群 再会篇》14 组剧本（MSG_DATA / MSG_OFS_DATA）解析、IR 抽取与无损重编器。

经 `SLPS_028.50 @ 0x80064d44..0x80064de3` 与 `0x80015a90..0x80016240` 反汇编实证：
- 20 章节映射表去重后共 **14 套唯一组**（合计 **8,243 条消息**、全盘去重 **1,170 个字符**）；
- `MSG_OFS_DATA` 为 `<H`（`uint16`）起始 word 偏移数组（部分组存在非单调物理排列，但每条均精确以 `0xFFFF` 结尾）；
- `MSG_DATA` 为 `<H` 数组：
  - `< 0xF000` 且必为偶数 `w`：对应 `chars[w // 2]`（`FONT_DATA + 2048 + (w // 2) * 128`）；
  - `0xF000`：换行 `[nl]`；
  - `0xF100`：说话人起始标记（至下一 `0xF000` 为说话人名称，完整保留为 `[ctrl:F100]` 锚点）；
  - `0xF200..0xF8FF`：单 word 控制码 `[ctrl:XXXX]`；
  - `0xFFFF`：消息结束符。
"""

from __future__ import annotations

import re
import struct

from duskport.models import DuskIRLine

from .saikai_container import (
    SAIKAI_EXE_HEADER_SIZE,
    SaikaiEntry,
    parse_exe_container_table,
)
from .saikai_font import load_saikai_font

SAIKAI_CHAPTER_TABLE_VAS: dict[str, int] = {
    "font_data": 0x80064D44,
    "font_sjis": 0x80064D6C,
    "msg_data": 0x80064D94,
    "msg_ofs": 0x80064DBC,
}
SAIKAI_CHAPTER_COUNT = 20

_CTRL_NEWLINE = 0xF000
_CTRL_SPEAKER = 0xF100
_CTRL_END = 0xFFFF
_TOKEN_RE = re.compile(r"(\[nl\]|\[ctrl:([0-9A-Fa-f]{4})\])")


class SaikaiScriptError(RuntimeError):
    """再会篇剧本解析或重编异常。"""


def parse_saikai_chapter_groups(exe_bytes: bytes) -> list[dict[str, object]]:
    """从 `SLPS_028.50` 读取 4 张 20 项章节表并去重返回 14 套唯一资源组。"""
    if exe_bytes[:8] != b"PS-X EXE":
        raise SaikaiScriptError("输入文件不是合法 PS-X EXE。")
    _, _, text_addr, _ = struct.unpack_from("<IIII", exe_bytes, 0x10)

    def _read_u16_arr(va: int) -> list[int]:
        off = va - text_addr + SAIKAI_EXE_HEADER_SIZE
        if off < SAIKAI_EXE_HEADER_SIZE or off + SAIKAI_CHAPTER_COUNT * 2 > len(exe_bytes):
            raise SaikaiScriptError(f"章节表越界：va=0x{va:08x}")
        return list(struct.unpack_from(f"<{SAIKAI_CHAPTER_COUNT}H", exe_bytes, off))

    f_data = _read_u16_arr(SAIKAI_CHAPTER_TABLE_VAS["font_data"])
    f_sjis = _read_u16_arr(SAIKAI_CHAPTER_TABLE_VAS["font_sjis"])
    m_data = _read_u16_arr(SAIKAI_CHAPTER_TABLE_VAS["msg_data"])
    m_ofs = _read_u16_arr(SAIKAI_CHAPTER_TABLE_VAS["msg_ofs"])

    groups: list[dict[str, object]] = []
    by_tuple: dict[tuple[int, int, int, int], dict[str, object]] = {}
    for chap in range(SAIKAI_CHAPTER_COUNT):
        tup = (f_data[chap], f_sjis[chap], m_data[chap], m_ofs[chap])
        if tup == (0, 0, 0, 0):
            continue
        if tup not in by_tuple:
            meta: dict[str, object] = {
                "group_id": len(groups),
                "chapters": [chap],
                "font_data_id": tup[0],
                "font_sjis_id": tup[1],
                "msg_data_id": tup[2],
                "msg_ofs_id": tup[3],
            }
            by_tuple[tup] = meta
            groups.append(meta)
        else:
            ch_list = by_tuple[tup]["chapters"]
            assert isinstance(ch_list, list)
            ch_list.append(chap)
    return groups


def _words_to_text(words: list[int], chars: list[str]) -> tuple[str, str]:
    """将单条消息 word 序列（不含末尾 `0xFFFF`）转为 `(text, speaker)`。"""
    parts: list[str] = []
    for w in words:
        if w == _CTRL_NEWLINE:
            parts.append("[nl]")
        elif w >= 0xF000:
            parts.append(f"[ctrl:{w:04X}]")
        else:
            if w % 2 != 0:
                raise SaikaiScriptError(f"发现奇数字符索引 word=0x{w:04X}")
            gidx = w // 2
            if gidx >= len(chars):
                raise SaikaiScriptError(
                    f"字符索引越界：word=0x{w:04X} (gidx={gidx} >= {len(chars)})"
                )
            parts.append(chars[gidx])
    text = "".join(parts)

    speaker = ""
    if words and words[0] == _CTRL_SPEAKER:
        try:
            nl_pos = words.index(_CTRL_NEWLINE, 1)
            sp_chars = [chars[w // 2] for w in words[1:nl_pos] if w < 0xF000 and w % 2 == 0]
            speaker = "".join(sp_chars).rstrip("：:").strip()
        except ValueError:
            speaker = ""
    return text, speaker


def _text_to_words(text: str, char_to_word: dict[str, int]) -> list[int]:
    """将含 `[nl]` / `[ctrl:XXXX]` 锚点的文本重编为 word 列表（不含末尾 `0xFFFF`）。"""
    words: list[int] = []
    pos = 0
    for m in _TOKEN_RE.finditer(text):
        plain = text[pos : m.start()]
        for ch in plain:
            if ch not in char_to_word:
                raise SaikaiScriptError(f"字符 {ch!r} (U+{ord(ch):04X}) 未在字库 char_to_word 中！")
            w = char_to_word[ch]
            if w < 0 or w >= 0xF000 or w % 2 != 0:
                raise SaikaiScriptError(f"非法字库 word 映射：{ch!r} -> 0x{w:04X}")
            words.append(w)
        if m.group(1) == "[nl]":
            words.append(_CTRL_NEWLINE)
        else:
            words.append(int(m.group(2), 16))
        pos = m.end()

    for ch in text[pos:]:
        if ch not in char_to_word:
            raise SaikaiScriptError(f"字符 {ch!r} (U+{ord(ch):04X}) 未在字库 char_to_word 中！")
        w = char_to_word[ch]
        if w < 0 or w >= 0xF000 or w % 2 != 0:
            raise SaikaiScriptError(f"非法字库 word 映射：{ch!r} -> 0x{w:04X}")
        words.append(w)
    return words


def decode_saikai_messages(
    msg_data: bytes,
    msg_ofs: bytes,
    chars: list[str],
) -> list[dict[str, object]]:
    """解析单组 `MSG_DATA` + `MSG_OFS_DATA`，兼容非单调偏移排列。"""
    if len(msg_data) % 2 != 0 or len(msg_ofs) % 2 != 0:
        raise SaikaiScriptError("MSG_DATA 或 MSG_OFS_DATA 字节长度为奇数。")
    words = list(struct.unpack_from(f"<{len(msg_data) // 2}H", msg_data, 0))
    offsets = list(struct.unpack_from(f"<{len(msg_ofs) // 2}H", msg_ofs, 0))

    messages: list[dict[str, object]] = []
    n_words = len(words)
    for msg_idx, start in enumerate(offsets):
        if start >= n_words:
            raise SaikaiScriptError(
                f"MSG_OFS_DATA[{msg_idx}] 越界：{start} >= {n_words}"
            )
        p = start
        while p < n_words and words[p] != _CTRL_END:
            p += 1
        if p >= n_words:
            raise SaikaiScriptError(f"消息 [{msg_idx}] 缺少 0xFFFF 结束符（start={start}）。")
        seg_words = words[start:p]
        text, speaker = _words_to_text(seg_words, chars)
        messages.append({
            "msg_idx": msg_idx,
            "orig_word_offset": start,
            "word_count": len(seg_words) + 1,  # 含 0xFFFF
            "words": seg_words,
            "speaker": speaker,
            "text": text,
        })
    return messages


def extract_saikai_group_ir(
    syndrome_bytes: bytes,
    syn_entries: list[SaikaiEntry],
    group_meta: dict[str, object],
) -> list[DuskIRLine]:
    """抽取单组《再会篇》剧本为统一 `DuskIRLine` 列表。"""
    gid = int(group_meta["group_id"])
    fd_id = int(group_meta["font_data_id"])
    fs_id = int(group_meta["font_sjis_id"])
    md_id = int(group_meta["msg_data_id"])
    mo_id = int(group_meta["msg_ofs_id"])
    chapters = list(group_meta["chapters"])

    def _slice(eid: int) -> bytes:
        ent = syn_entries[eid]
        return syndrome_bytes[ent.byte_offset : ent.byte_offset + ent.byte_size]

    bank = load_saikai_font(_slice(fd_id), _slice(fs_id))
    msgs = decode_saikai_messages(_slice(md_id), _slice(mo_id), bank.chars)

    rel_label = f"syndrome:group_{gid:02d}"
    lines: list[DuskIRLine] = []
    for m in msgs:
        midx = int(m["msg_idx"])
        speaker = str(m["speaker"])
        lines.append(
            DuskIRLine(
                id=f"{rel_label}:m{midx:04d}",
                file=rel_label,
                line_no=midx + 1,
                kind="dialogue" if speaker else "narration",
                speaker=speaker,
                src=str(m["text"]),
                meta={
                    "group_id": gid,
                    "chapters": ",".join(str(c) for c in chapters),
                    "msg_idx": midx,
                    "orig_word_offset": int(m["orig_word_offset"]),
                    "font_data_id": fd_id,
                    "font_sjis_id": fs_id,
                    "msg_data_id": md_id,
                    "msg_ofs_id": mo_id,
                },
            )
        )
    return lines


def extract_all_saikai_ir(
    exe_bytes: bytes,
    syndrome_bytes: bytes,
) -> tuple[list[DuskIRLine], dict[str, object]]:
    """一次性抽取《再会篇》全部 14 套剧本组（合计 8,243 条消息）。"""
    syn_entries = parse_exe_container_table(exe_bytes, "SYNDROME", len(syndrome_bytes))
    groups = parse_saikai_chapter_groups(exe_bytes)
    all_lines: list[DuskIRLine] = []
    group_stats: list[dict[str, object]] = []
    all_chars: set[str] = set()

    for gm in groups:
        fd_id = int(gm["font_data_id"])
        fs_id = int(gm["font_sjis_id"])
        md_id = int(gm["msg_data_id"])
        mo_id = int(gm["msg_ofs_id"])
        fd_ent = syn_entries[fd_id]
        fs_ent = syn_entries[fs_id]
        md_ent = syn_entries[md_id]
        mo_ent = syn_entries[mo_id]

        bank = load_saikai_font(
            syndrome_bytes[fd_ent.byte_offset : fd_ent.byte_offset + fd_ent.byte_size],
            syndrome_bytes[fs_ent.byte_offset : fs_ent.byte_offset + fs_ent.byte_size],
        )
        all_chars.update(bank.chars)
        g_lines = extract_saikai_group_ir(syndrome_bytes, syn_entries, gm)
        all_lines.extend(g_lines)

        group_stats.append({
            "group_id": int(gm["group_id"]),
            "chapters": list(gm["chapters"]),
            "font_data_id": fd_id,
            "font_sjis_id": fs_id,
            "msg_data_id": md_id,
            "msg_ofs_id": mo_id,
            "glyph_count": len(bank.chars),
            "msg_count": len(g_lines),
            "font_data_bytes": fd_ent.byte_size,
            "font_sjis_bytes": fs_ent.byte_size,
            "msg_data_bytes": md_ent.byte_size,
            "msg_ofs_bytes": mo_ent.byte_size,
        })

    summary: dict[str, object] = {
        "group_count": len(groups),
        "total_messages": len(all_lines),
        "total_unique_chars": len(all_chars),
        "groups": group_stats,
    }
    return all_lines, summary


def rebuild_saikai_script(
    orig_msg_data: bytes,
    orig_msg_ofs: bytes,
    lines: list[DuskIRLine],
    char_to_word: dict[str, int],
    preserve_physical_order: bool = True,
) -> tuple[bytes, bytes, int]:
    """将译文（或原文）重编回 `(MSG_DATA, MSG_OFS_DATA)`，兼容非单调物理偏移并严守 `<= 0xFFFF`。

    返回 `(new_msg_data, new_msg_ofs, replaced_count)`。
    """
    if len(orig_msg_data) % 2 != 0 or len(orig_msg_ofs) % 2 != 0:
        raise SaikaiScriptError("原 MSG_DATA 或 MSG_OFS_DATA 字节长度为奇数。")

    orig_offsets = list(struct.unpack_from(f"<{len(orig_msg_ofs) // 2}H", orig_msg_ofs, 0))
    n_msgs = len(orig_offsets)
    orig_words = list(struct.unpack_from(f"<{len(orig_msg_data) // 2}H", orig_msg_data, 0))

    # 整理传入行（优先使用非空 dst，否则使用 src）
    by_msg_idx: dict[int, tuple[str, bool]] = {}
    for ln in lines:
        if "msg_idx" not in ln.meta:
            continue
        midx = int(ln.meta["msg_idx"])
        if ln.dst and ln.dst.strip():
            by_msg_idx[midx] = (ln.dst, True)
        else:
            by_msg_idx[midx] = (ln.src, False)

    # 构建每条消息的新 word 序列与原物理顺序键
    records: list[tuple[int, int, list[int]]] = []  # (sort_key, msg_idx, words_no_end)
    replaced = 0
    for msg_idx in range(n_msgs):
        orig_st = orig_offsets[msg_idx]
        if msg_idx in by_msg_idx:
            txt, is_dst = by_msg_idx[msg_idx]
            new_w = _text_to_words(txt, char_to_word)
            if is_dst:
                replaced += 1
        else:
            p = orig_st
            while p < len(orig_words) and orig_words[p] != _CTRL_END:
                p += 1
            new_w = orig_words[orig_st:p]
        sort_key = orig_st if preserve_physical_order else msg_idx
        records.append((sort_key, msg_idx, new_w))

    records.sort(key=lambda t: (t[0], t[1]))

    new_offsets = [0] * n_msgs
    out_words: list[int] = []
    for _sk, msg_idx, seg_words in records:
        cur_ofs = len(out_words)
        if cur_ofs > 0xFFFF:
            raise SaikaiScriptError(
                f"MSG_OFS_DATA[{msg_idx}] 溢出 uint16 上限：{cur_ofs} > 65535"
            )
        new_offsets[msg_idx] = cur_ofs
        out_words.extend(seg_words)
        out_words.append(_CTRL_END)

    new_msg_data = struct.pack(f"<{len(out_words)}H", *out_words)
    new_msg_ofs = struct.pack(f"<{len(new_offsets)}H", *new_offsets)
    return new_msg_data, new_msg_ofs, replaced
