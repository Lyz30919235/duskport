"""PlayStation 1 适配器包。"""

from .adapter import PS1Adapter
from .cdb import CDBArchive, CDBChunk, CDBError
from .disc_delta import build_ps1_delta, recompute_mode2_sector, verify_ps1_delta, verify_ps1_delta_stream
from .disc_rebuild import (
    PS1DiscRebuildError,
    find_psxiso_tools,
    normalize_cue_file,
    patch_dumpsxiso_xml,
    rebuild_ps1_disc,
    verify_rebuilt_disc,
)
from .human_lz import HumanLZError, human_compress, human_compress_all, human_decompress, human_decompress_all
from .iso9660 import ISOEntry, ISOError, PS1DiscImage, detect_sector_geometry, patch_file_in_place
from .kfont import (
    KFontBank,
    auto_recognize_kfont,
    export_sheet_png,
    load_kfont_chunk,
    load_tbl_map,
    rebuild_kfont_for_chinese,
    recognize_kfont_with_cache,
    render_cjk_glyph_4bpp,
    save_kfont_chunk,
    save_tbl_json,
)
from .text_probe import analyze_ps1_unpacked, apply_sjis_inplace, extract_sjis_entries
from .tim import TIMInfo, scan_tim_headers
from .twilight_script import (
    TWILIGHT_EXPLORATION_CHAPTERS,
    extract_twilight_ir,
    parse_twilight_chunk,
    rebuild_kfont_chinese_compat,
    rebuild_kfont_chinese_safe,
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
    "PS1DiscRebuildError",
    "TIMInfo",
    "TWILIGHT_EXPLORATION_CHAPTERS",
    "analyze_ps1_unpacked",
    "apply_sjis_inplace",
    "auto_recognize_kfont",
    "build_ps1_delta",
    "detect_sector_geometry",
    "export_sheet_png",
    "extract_sjis_entries",
    "extract_twilight_ir",
    "find_psxiso_tools",
    "human_compress",
    "human_compress_all",
    "human_decompress",
    "human_decompress_all",
    "load_kfont_chunk",
    "load_tbl_map",
    "normalize_cue_file",
    "parse_twilight_chunk",
    "patch_dumpsxiso_xml",
    "patch_file_in_place",
    "rebuild_kfont_chinese_compat",
    "rebuild_kfont_chinese_safe",
    "rebuild_kfont_for_chinese",
    "rebuild_ps1_disc",
    "rebuild_twilight_chunk",
    "recognize_kfont_with_cache",
    "recompute_mode2_sector",
    "render_cjk_glyph_4bpp",
    "save_kfont_chunk",
    "save_tbl_json",
    "scan_tim_headers",
    "script_id_to_char",
    "verify_ps1_delta",
    "verify_ps1_delta_stream",
    "verify_rebuilt_disc",
]
