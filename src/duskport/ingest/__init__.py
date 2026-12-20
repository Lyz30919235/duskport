"""合规资源接入、防乱码批量解压与资产入库模块。"""

from .archive import batch_ingest_directory, extract_archive, fix_zip_filename
from .catalog import GameCatalog, compute_dir_sha256, compute_file_sha256, dir_size_bytes
from .downloader import CompliantDownloader

__all__ = [
    "CompliantDownloader",
    "GameCatalog",
    "batch_ingest_directory",
    "compute_dir_sha256",
    "compute_file_sha256",
    "dir_size_bytes",
    "extract_archive",
    "fix_zip_filename",
]
