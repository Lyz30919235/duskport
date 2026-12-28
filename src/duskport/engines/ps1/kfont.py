"""《黄昏症候群》KFONT.CDB 16×16 4bpp 点阵字库解析、可视化导出、本地日文模板识别与中文字库重建。"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .human_lz import human_compress_all, human_decompress_all

GLYPH_SIZE = 16
GLYPH_BYTES = 128  # 16x16 * 4bpp
CLUT_BYTES = 512   # 16 条 16 色 RGB555 调色板

# 实证默认系统前 4 个符号（光标/翻页/确认图标）
SYSTEM_PREFIX_MAP: dict[int, str] = {
    0: "▶",
    1: "▼",
    2: "◎",
    3: "　",
}

DEFAULT_JP_FONTS = [
    Path(r"C:\Windows\Fonts\msgothic.ttc"),
    Path(r"C:\Windows\Fonts\YuGothM.ttc"),
]


@dataclass
class KFontBank:
    clut: bytes
    glyphs: list[bytes]


def load_kfont_chunk(chunk_path: Path) -> KFontBank:
    """读取并解压单个 KFONT.CDB 子块（第 0 段为 32B 倍数 CLUT，如 352B/512B；其余每段 128B 16×16 4bpp 字形）。"""
    segs = human_decompress_all(chunk_path.read_bytes())
    if not segs or len(segs[0]) < 32 or len(segs[0]) % 32 != 0:
        raise ValueError(f"KFONT 子块缺少合法 CLUT 头（需为 32 字节倍数）：{chunk_path.name}")
    glyphs = [s for s in segs[1:] if len(s) == GLYPH_BYTES]
    return KFontBank(clut=segs[0], glyphs=glyphs)


def save_kfont_chunk(bank: KFontBank, out_path: Path, pad_sector: int = 2048) -> int:
    """将 KFontBank 压缩回写为兼容游戏的 KFONT.CDB 子块，返回写入字形数。"""
    blob = human_compress_all([bank.clut, *bank.glyphs], pad_sector=pad_sector)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(blob)
    return len(bank.glyphs)


def _rgb555_to_rgba(color16: int, index: int) -> tuple[int, int, int, int]:
    if index == 4:
        # 索引 4 为透明背景槽
        return (24, 24, 32, 255)
    r = ((color16 & 0x1F) * 255) // 31
    g = (((color16 >> 5) & 0x1F) * 255) // 31
    b = (((color16 >> 10) & 0x1F) * 255) // 31
    return (r, g, b, 255)


def export_sheet_png(
    bank: KFontBank,
    out_png: Path,
    cols: int = 32,
    scale: int = 2,
) -> Path:
    """按 CLUT 第 0 条调色板渲染整张字库为可视化 PNG 图谱。"""
    palette = [
        _rgb555_to_rgba(struct.unpack_from("<H", bank.clut, i * 2)[0], i)
        for i in range(16)
    ]
    count = len(bank.glyphs)
    rows = max(1, (count + cols - 1) // cols)
    cell = GLYPH_SIZE * scale
    pad = 2
    img_w = cols * (cell + pad) + pad
    img_h = rows * (cell + pad) + pad
    img = Image.new("RGBA", (img_w, img_h), (12, 12, 18, 255))
    px_img = img.load()

    for idx, g in enumerate(bank.glyphs):
        gx = (idx % cols) * (cell + pad) + pad
        gy = (idx // cols) * (cell + pad) + pad
        for y in range(GLYPH_SIZE):
            for x_byte in range(8):
                val = g[y * 8 + x_byte]
                for sub_x, color_idx in ((0, val & 0x0F), (1, (val >> 4) & 0x0F)):
                    rgba = palette[color_idx]
                    base_x = gx + (x_byte * 2 + sub_x) * scale
                    base_y = gy + y * scale
                    for sy in range(scale):
                        for sx in range(scale):
                            px_img[base_x + sx, base_y + sy] = rgba

    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    return out_png


def glyph_to_binary_matrix(glyph_128b: bytes) -> list[list[int]]:
    """提取 16×16 字形的核心亮点前景掩码（CLUT 索引 0 为最亮核心本体，避免灰阶抗锯齿膨胀）。"""
    mat: list[list[int]] = []
    for y in range(GLYPH_SIZE):
        row: list[int] = []
        for x_byte in range(8):
            val = glyph_128b[y * 8 + x_byte]
            row.append(1 if (val & 0x0F) == 0 else 0)
            row.append(1 if ((val >> 4) & 0x0F) == 0 else 0)
        mat.append(row)
    return mat


def _matrix_to_mask(mat: list[list[int]]) -> int:
    mask = 0
    for y in range(GLYPH_SIZE):
        row = mat[y]
        shift_row = y * GLYPH_SIZE
        for x in range(GLYPH_SIZE):
            if row[x]:
                mask |= 1 << (shift_row + x)
    return mask


def _shifted_masks(mat: list[list[int]]) -> list[int]:
    """生成原位与 ±1px 微移共 5 个 256-bit 掩码，提升模板抗偏移匹配率。"""
    masks: list[int] = []
    for dy, dx in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        m = 0
        for y in range(GLYPH_SIZE):
            ny = y + dy
            if not (0 <= ny < GLYPH_SIZE):
                continue
            row = mat[y]
            for x in range(GLYPH_SIZE):
                if row[x]:
                    nx = x + dx
                    if 0 <= nx < GLYPH_SIZE:
                        m |= 1 << (ny * GLYPH_SIZE + nx)
        masks.append(m)
    return masks


def _render_char_mask(char: str, font: ImageFont.FreeTypeFont) -> int:
    canvas = Image.new("L", (GLYPH_SIZE, GLYPH_SIZE), 0)
    draw = ImageDraw.Draw(canvas)
    bbox = draw.textbbox((0, 0), char, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    ox = (GLYPH_SIZE - tw) // 2 - bbox[0]
    oy = (GLYPH_SIZE - th) // 2 - bbox[1]
    draw.text((ox, oy), char, fill=255, font=font)
    pixels = canvas.load()
    mask = 0
    for y in range(GLYPH_SIZE):
        base = y * GLYPH_SIZE
        for x in range(GLYPH_SIZE):
            if pixels[x, y] >= 110:
                mask |= 1 << (base + x)
    return mask


def _candidate_jis_chars() -> list[str]:
    """收集标准日文游戏高频字符集：全角符号、数字、字母、平假名、片假名与 JIS 第一水准汉字。"""
    chars: list[str] = []
    seen: set[str] = set()

    def _add(ch: str) -> None:
        if ch and ch not in seen and ch.isprintable():
            seen.add(ch)
            chars.append(ch)

    # 常用标点符号与全角数字字母
    for ch in "　、。，．・：；？！゛゜´｀¨＾￣＿ヽヾゝゞ〃仝々〆〇ー―‐／＼～‖｜…‥‘’“”（）〔〕［］｛｝〈〉《》「」『』【】＋－±×÷＝≠＜＞≦≧∞∴♂♀°′″℃￥＄￠￡％＃＆＊＠§☆★○●◎◇◆□■△▲▽▼※→←↑↓":
        _add(ch)
    for code in range(0xFF10, 0xFF1A):
        _add(chr(code))
    for code in range(0xFF21, 0xFF3B):
        _add(chr(code))
    for code in range(0xFF41, 0xFF5B):
        _add(chr(code))
    # 平假名与片假名
    for code in range(0x3041, 0x3094):
        _add(chr(code))
    for code in range(0x30A1, 0x30F7):
        _add(chr(code))
    # JIS 第一水准汉字（Shift-JIS 0x889F..0x9872）
    for lead in range(0x88, 0x99):
        for trail in range(0x40, 0xFD):
            if trail == 0x7F:
                continue
            if lead == 0x88 and trail < 0x9F:
                continue
            if lead == 0x98 and trail > 0x72:
                continue
            try:
                _add(bytes([lead, trail]).decode("cp932"))
            except UnicodeDecodeError:
                continue
    return chars


def build_jis_templates(
    font_paths: list[Path] | None = None,
    sizes: tuple[int, ...] = (14, 15),
) -> list[tuple[str, int, int]]:
    """构建 (字符, 256-bit 掩码, 像素点数) 列表。"""
    usable_fonts = [p for p in (font_paths or DEFAULT_JP_FONTS) if p.is_file()]
    if not usable_fonts:
        raise FileNotFoundError("未找到可用的本机日文字体（如 C:\\Windows\\Fonts\\msgothic.ttc）。")

    chars = _candidate_jis_chars()
    templates: list[tuple[str, int, int]] = []
    seen_pairs: set[tuple[str, int]] = set()
    for fp in usable_fonts[:2]:
        for sz in sizes:
            font = ImageFont.truetype(str(fp), sz)
            for ch in chars:
                mask = _render_char_mask(ch, font)
                cnt = mask.bit_count()
                if cnt == 0:
                    continue
                key = (ch, mask)
                if key not in seen_pairs:
                    seen_pairs.add(key)
                    templates.append((ch, mask, cnt))
    return templates


def auto_recognize_kfont(
    bank: KFontBank,
    font_paths: list[Path] | None = None,
) -> list[dict[str, object]]:
    """纯本地极速 256-bit 模板匹配识别 KFONT 字形表。"""
    templates = build_jis_templates(font_paths=font_paths)
    results: list[dict[str, object]] = []

    for idx, glyph in enumerate(bank.glyphs):
        if idx in SYSTEM_PREFIX_MAP:
            results.append(
                {
                    "id": idx,
                    "hex": f"0x{idx:04X}",
                    "char": SYSTEM_PREFIX_MAP[idx],
                    "confidence": 1.0,
                    "top3": [{"char": SYSTEM_PREFIX_MAP[idx], "score": 1.0}],
                }
            )
            continue

        mat = glyph_to_binary_matrix(glyph)
        shift_list = _shifted_masks(mat)
        g_cnt = shift_list[0].bit_count()
        if g_cnt == 0:
            results.append(
                {
                    "id": idx,
                    "hex": f"0x{idx:04X}",
                    "char": "　",
                    "confidence": 1.0,
                    "top3": [{"char": "　", "score": 1.0}],
                }
            )
            continue

        best_per_char: dict[str, float] = {}
        for ch, t_mask, t_cnt in templates:
            denom = g_cnt + t_cnt
            # 快速剪枝：面积差距过大不可能高分
            if abs(g_cnt - t_cnt) > denom * 0.5:
                continue
            inter = max((sm & t_mask).bit_count() for sm in shift_list)
            score = (2.0 * inter) / denom
            if score > best_per_char.get(ch, -1.0):
                best_per_char[ch] = score

        ranked = sorted(best_per_char.items(), key=lambda kv: kv[1], reverse=True)[:3]
        if ranked:
            top_char, top_score = ranked[0]
        else:
            top_char, top_score = f"<{idx:03X}>", 0.0

        results.append(
            {
                "id": idx,
                "hex": f"0x{idx:04X}",
                "char": top_char,
                "confidence": round(top_score, 4),
                "top3": [{"char": c, "score": round(s, 4)} for c, s in ranked],
            }
        )
    return results


def recognize_kfont_with_cache(
    bank: KFontBank,
    known_glyph_hash_map: dict[str, str],
    base_slot: int = 0x10E,
    font_paths: list[Path] | None = None,
) -> list[dict[str, object]]:
    """按 128B 字模 SHA-256 精确复用已知字库映射，仅对未命中槽位执行本地点阵模板识别。"""
    import hashlib

    entries: list[dict[str, object]] = [
        {
            "id": idx,
            "hex": f"0x{idx:04X}",
            "char": SYSTEM_PREFIX_MAP.get(idx, f"<{idx:03X}>"),
            "confidence": 1.0 if idx in SYSTEM_PREFIX_MAP else 0.0,
            "source": "prefix",
            "top3": [],
        }
        for idx in range(min(base_slot, len(bank.glyphs)))
    ]

    miss_indices: list[int] = []
    miss_glyphs: list[bytes] = []

    for idx in range(base_slot, len(bank.glyphs)):
        g = bank.glyphs[idx]
        h = hashlib.sha256(g).hexdigest()
        if h in known_glyph_hash_map:
            ch = known_glyph_hash_map[h]
            entries.append(
                {
                    "id": idx,
                    "hex": f"0x{idx:04X}",
                    "char": ch,
                    "confidence": 1.0,
                    "source": "cap0_exact",
                    "top3": [{"char": ch, "score": 1.0}],
                }
            )
        else:
            miss_indices.append(idx)
            miss_glyphs.append(g)

    if miss_glyphs:
        # auto_recognize_kfont 会强制将 0..3 映射为 SYSTEM_PREFIX_MAP，这里补齐 4 个空白前缀规避
        padded_sub = KFontBank(clut=bank.clut, glyphs=[b"\x44" * GLYPH_BYTES] * 4 + miss_glyphs)
        recognized = auto_recognize_kfont(padded_sub, font_paths=font_paths)[4:]
        for slot_idx, rec in zip(miss_indices, recognized):
            entries.append(
                {
                    "id": slot_idx,
                    "hex": f"0x{slot_idx:04X}",
                    "char": rec["char"],
                    "confidence": rec["confidence"],
                    "source": "template",
                    "top3": rec.get("top3", []),
                }
            )

    entries.sort(key=lambda e: int(e["id"]))
    return entries


def save_tbl_json(entries: list[dict[str, object]], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def load_tbl_map(path: Path) -> dict[int, str]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {int(item["id"]): str(item["char"]) for item in raw}


_FONT_CACHE: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
_NOTDEF_SIG_CACHE: dict[tuple[str, int], bytes] = {}

DEFAULT_SYMBOL_FALLBACK_FONTS: tuple[Path, ...] = (
    Path(r"C:\Windows\Fonts\YuGothR.ttc"),
    Path(r"C:\Windows\Fonts\msgothic.ttc"),
    Path(r"C:\Windows\Fonts\meiryo.ttc"),
    Path(r"C:\Windows\Fonts\seguisym.ttf"),
    Path(r"C:\Windows\Fonts\arial.ttf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansSymbols2-Regular.ttf"),
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
)


def _get_cached_font(font_path: Path, font_size: int) -> ImageFont.FreeTypeFont:
    key = (str(font_path), font_size)
    font = _FONT_CACHE.get(key)
    if font is None:
        font = ImageFont.truetype(str(font_path), font_size)
        _FONT_CACHE[key] = font
    return font


def _glyph_probe_bytes(ch: str, font: ImageFont.FreeTypeFont) -> bytes:
    im = Image.new("L", (24, 24), 0)
    ImageDraw.Draw(im).text((2, 2), ch, fill=255, font=font)
    return im.tobytes()


def _notdef_signature(font_path: Path, font_size: int) -> bytes:
    key = (str(font_path), font_size)
    sig = _NOTDEF_SIG_CACHE.get(key)
    if sig is None:
        sig = _glyph_probe_bytes("\uFFFF", _get_cached_font(font_path, font_size))
        _NOTDEF_SIG_CACHE[key] = sig
    return sig


def _resolve_font_for_char(ch: str, font_path: Path, font_size: int) -> ImageFont.FreeTypeFont:
    """若主字体对 `ch` 缺失（渲染为 `.notdef` 豆腐块或空白），自动回退到包含该符号的字体。"""
    primary = _get_cached_font(font_path, font_size)
    if not ch or ch.isspace() or ch == "\uFFFF":
        return primary
    probe = _glyph_probe_bytes(ch, primary)
    if any(probe) and probe != _notdef_signature(font_path, font_size):
        return primary
    for cand in DEFAULT_SYMBOL_FALLBACK_FONTS:
        if not cand.is_file() or cand == font_path:
            continue
        try:
            fb_font = _get_cached_font(cand, font_size)
            fb_probe = _glyph_probe_bytes(ch, fb_font)
            if any(fb_probe) and fb_probe != _notdef_signature(cand, font_size):
                return fb_font
        except OSError:
            continue
    return primary


def render_cjk_glyph_4bpp(
    char: str,
    font_path: Path,
    font_size: int = 14,
    crisp: bool = False,
) -> bytes:
    """将单个中文字符渲染为兼容《黄昏症候群》CLUT 的 16×16 4bpp 描边点阵（128 字节）。

    像素槽映射：
    - 0/1/2/3：字体前景核心与灰阶抗锯齿（0=最亮白；`crisp=True` 时仅用 0 以显著提升 LZ 压缩率）
    - 4：透明背景
    - 6：1px 暗色外描边
    """
    canvas = Image.new("L", (GLYPH_SIZE, GLYPH_SIZE), 0)
    draw = ImageDraw.Draw(canvas)
    font = _resolve_font_for_char(char, font_path, font_size)
    bbox = draw.textbbox((0, 0), char, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    ox = (GLYPH_SIZE - tw) // 2 - bbox[0]
    oy = (GLYPH_SIZE - th) // 2 - bbox[1]
    draw.text((ox, oy), char, fill=255, font=font)
    src = canvas.load()

    grid = [[4 for _ in range(GLYPH_SIZE)] for _ in range(GLYPH_SIZE)]
    if crisp:
        for y in range(GLYPH_SIZE):
            for x in range(GLYPH_SIZE):
                if src[x, y] >= 120:
                    grid[y][x] = 0
    else:
        for y in range(GLYPH_SIZE):
            for x in range(GLYPH_SIZE):
                v = src[x, y]
                if v >= 200:
                    grid[y][x] = 0
                elif v >= 140:
                    grid[y][x] = 1
                elif v >= 85:
                    grid[y][x] = 2
                elif v >= 45:
                    grid[y][x] = 3

    # 为前景像素添加 1px 4-邻域暗色描边（索引 6）
    out_grid = [row[:] for row in grid]
    for y in range(GLYPH_SIZE):
        for x in range(GLYPH_SIZE):
            if grid[y][x] != 4:
                continue
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = y + dy, x + dx
                if 0 <= ny < GLYPH_SIZE and 0 <= nx < GLYPH_SIZE and grid[ny][nx] in (0, 1, 2):
                    out_grid[y][x] = 6
                    break

    buf = bytearray(GLYPH_BYTES)
    for y in range(GLYPH_SIZE):
        for x_byte in range(8):
            lo = out_grid[y][x_byte * 2] & 0x0F
            hi = out_grid[y][x_byte * 2 + 1] & 0x0F
            buf[y * 8 + x_byte] = lo | (hi << 4)
    return bytes(buf)


def render_cjk_glyph_4bpp_drop_shadow(
    ch: str,
    font_path: Path,
    font_size: int = 14,
) -> bytes:
    """使用 1-bit 单色渲染生成高压缩比 3 色字模（白前景 0 + 右/下 1px 黑投影 6 + 透明背景 4）。

    相较 4-邻域描边与灰阶抗锯齿，显著提升 Human LZ/RLE 压缩率，同时保留清晰 14px 汉字可读性与阴影层次。
    """
    font = _resolve_font_for_char(ch, font_path, font_size)
    img = Image.new("1", (GLYPH_SIZE, GLYPH_SIZE), 0)
    draw = ImageDraw.Draw(img)
    bbox = draw.textbbox((0, 0), ch, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    ox = max(0, (15 - tw) // 2 - bbox[0])
    oy = max(0, (15 - th) // 2 - bbox[1])
    draw.text((ox, oy), ch, font=font, fill=1)
    px = img.load()

    grid = [[4] * GLYPH_SIZE for _ in range(GLYPH_SIZE)]
    for y in range(GLYPH_SIZE):
        for x in range(GLYPH_SIZE):
            if px[x, y]:
                grid[y][x] = 0
                if x + 1 < GLYPH_SIZE and not px[x + 1, y]:
                    grid[y][x + 1] = 6
                if y + 1 < GLYPH_SIZE and not px[x, y + 1]:
                    grid[y + 1][x] = 6

    buf = bytearray(GLYPH_BYTES)
    for y in range(GLYPH_SIZE):
        for x_byte in range(8):
            lo = grid[y][x_byte * 2] & 0x0F
            hi = grid[y][x_byte * 2 + 1] & 0x0F
            buf[y * 8 + x_byte] = lo | (hi << 4)
    return bytes(buf)


def render_cjk_glyph_4bpp_mono(
    ch: str,
    font_path: Path,
    font_size: int = 14,
) -> bytes:
    """使用 1-bit 单色渲染生成超高压缩比 2 色字模（白前景 0 + 透明背景 4，无投影）。

    专为 `KFONT` 极窄硬件 RAM 上限章节（如《究明篇》CAP8 41 扇区 / CAPA 40 扇区）设计。
    """
    font = _resolve_font_for_char(ch, font_path, font_size)
    img = Image.new("1", (GLYPH_SIZE, GLYPH_SIZE), 0)
    draw = ImageDraw.Draw(img)
    bbox = draw.textbbox((0, 0), ch, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    ox = max(0, (15 - tw) // 2 - bbox[0])
    oy = max(0, (15 - th) // 2 - bbox[1])
    draw.text((ox, oy), ch, font=font, fill=1)
    px = img.load()

    grid = [[4] * GLYPH_SIZE for _ in range(GLYPH_SIZE)]
    for y in range(GLYPH_SIZE):
        for x in range(GLYPH_SIZE):
            if px[x, y]:
                grid[y][x] = 0

    buf = bytearray(GLYPH_BYTES)
    for y in range(GLYPH_SIZE):
        for x_byte in range(8):
            lo = grid[y][x_byte * 2] & 0x0F
            hi = grid[y][x_byte * 2 + 1] & 0x0F
            buf[y * 8 + x_byte] = lo | (hi << 4)
    return bytes(buf)


def rebuild_kfont_for_chinese(
    orig_bank: KFontBank,
    used_chars: list[str],
    zh_font_path: Path,
    preserve_prefix: int = 4,
    font_size: int = 14,
) -> tuple[KFontBank, dict[str, int]]:
    """保留系统前缀符号，按去重中文字符表重建 KFontBank 并返回 (新字库, char->id 映射)。"""
    glyphs: list[bytes] = list(orig_bank.glyphs[:preserve_prefix])
    char_to_id: dict[str, int] = {}

    for idx in range(min(preserve_prefix, len(SYSTEM_PREFIX_MAP))):
        if idx in SYSTEM_PREFIX_MAP:
            char_to_id[SYSTEM_PREFIX_MAP[idx]] = idx

    for ch in used_chars:
        if ch in char_to_id:
            continue
        new_id = len(glyphs)
        glyphs.append(render_cjk_glyph_4bpp(ch, zh_font_path, font_size=font_size))
        char_to_id[ch] = new_id

    return KFontBank(clut=orig_bank.clut, glyphs=glyphs), char_to_id
