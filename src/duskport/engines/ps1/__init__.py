"""PlayStation 1 适配器包。"""

from .adapter import PS1Adapter
from .cdb import CDBArchive, CDBChunk, CDBError
from .human_lz import HumanLZError, human_compress, human_compress_all, human_decompress, human_decompress_all
from .iso9660 import ISOEntry, ISOError, PS1DiscImage, detect_sector_geometry, patch_file_in_place
from .kfont import (
    KFontBank,
    auto_recognize_kfont,
    export_sheet_png,
    load_kfont_chunk,
    load_tbl_map,
    rebuild_kfont_for_chinese,
    render_cjk_glyph_4bpp,
    save_kfont_chunk,
    save_tbl_json,
)
from .text_probe import analyze_ps1_unpacked, apply_sjis_inplace, extract_sjis_entries
from .tim import TIMInfo, scan_tim_headers
from .twilight_script import (
    extract_twilight_ir,
    parse_twilight_chunk,
    rebuild_kfont_chinese_compat,
    rebuild_twilight_chunk,
    script_id_to_char,
)

__all__ = [
    "CDBArchive",
    "CDBChunk",
    "CDBError",
    "HumanLZError",
    "ISOEntry",
    "ISOError",
    "KFontBank",
    "PS1Adapter",
    "PS1DiscImage",
    "TIMInfo",
    "analyze_ps1_unpacked",
    "apply_sjis_inplace",
    "auto_recognize_kfont",
    "detect_sector_geometry",
    "export_sheet_png",
    "extract_sjis_entries",
    "extract_twilight_ir",
    "human_compress",
    "human_compress_all",
    "human_decompress",
    "human_decompress_all",
    "load_kfont_chunk",
    "load_tbl_map",
    "parse_twilight_chunk",
    "patch_file_in_place",
    "rebuild_kfont_chinese_compat",
    "rebuild_kfont_for_chinese",
    "rebuild_twilight_chunk",
    "render_cjk_glyph_4bpp",
    "save_kfont_chunk",
    "save_tbl_json",
    "scan_tim_headers",
    "script_id_to_char",
]
