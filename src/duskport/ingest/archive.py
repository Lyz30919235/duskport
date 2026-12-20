"""批量解压、日文 Shift-JIS(CP932) ZIP 文件名乱码修复与路径安全校验。"""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

from .catalog import GameCatalog, compute_dir_sha256, compute_file_sha256, dir_size_bytes

ARCHIVE_SUFFIXES = {".zip", ".7z", ".rar"}


class ArchiveError(RuntimeError):
    """解压或归档处理异常。"""


def _score_decoded_name(text: str) -> int:
    """对候选解码文件名打分：区分真实日文 CP932 与中文 GBK，压制半角片假名乱码。"""
    score = 0
    for ch in text:
        cp = ord(ch)
        if 0x3040 <= cp <= 0x30FF:
            # 平假名 / 片假名（日文文件名强特征）
            score += 4
        elif 0x4E00 <= cp <= 0x9FFF:
            # 常用 CJK 统一表意文字
            score += 2
        elif 0xFF61 <= cp <= 0xFF9F:
            # 半角片假名（GBK 字节误按 CP932 解码时的典型乱码特征）
            score -= 6
        elif ch == "\ufffd" or cp < 0x20:
            score -= 10
        elif 0x20 <= cp <= 0x7E:
            score += 1
        elif 0xFF00 <= cp <= 0xFF60:
            score += 1
        else:
            score -= 1
    return score


def fix_zip_filename(info: zipfile.ZipInfo) -> str:
    """修复未设置 UTF-8 标志位的 ZIP 文件名乱码（支持日文 CP932 与中文 GBK 智能判别）。"""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeEncodeError:
        return info.filename

    # 纯 ASCII 直接返回
    if all(b < 0x80 for b in raw):
        return raw.decode("ascii")

    # 优先严格尝试 UTF-8
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass

    candidates: list[tuple[int, int, str]] = []
    # tie-breaker: 偏置 gbk 与 cp932 同分时选 gbk（无假名时更常见于中文压制包）
    for priority, enc in ((1, "cp932"), (2, "gbk")):
        try:
            decoded = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        candidates.append((_score_decoded_name(decoded), priority, decoded))

    if candidates:
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return candidates[0][2]
    return raw.decode("cp932", errors="replace")


def _safe_target_path(dest_dir: Path, rel_name: str) -> Path:
    """防范 ZIP Slip 路径穿越攻击。"""
    normalized = rel_name.replace("\\", "/").lstrip("/")
    if not normalized or normalized.startswith(".."):
        raise ArchiveError(f"检测到不安全的归档路径：{rel_name}")
    base = dest_dir.resolve()
    target = (base / normalized).resolve()
    if base != target and base not in target.parents:
        raise ArchiveError(f"归档路径超出目标目录：{rel_name}")
    return target


def extract_archive(
    archive_path: Path,
    dest_dir: Path,
    sevenzip_bin: str = "7z",
) -> list[Path]:
    """解压单个归档文件至目标目录，返回解压出的文件路径列表。"""
    if not archive_path.is_file():
        raise ArchiveError(f"归档文件不存在：{archive_path}")

    dest_dir.mkdir(parents=True, exist_ok=True)
    suffix = archive_path.suffix.lower()
    if suffix == ".zip":
        return _extract_zip(archive_path, dest_dir)
    if suffix in {".7z", ".rar"} or _is_split_archive(archive_path):
        return _extract_with_7z(archive_path, dest_dir, sevenzip_bin)
    raise ArchiveError(f"暂不支持的归档格式：{archive_path.name}")


def _is_split_archive(path: Path) -> bool:
    name = path.name.lower()
    return name.endswith(".001") or ".part1." in name


def _extract_zip(archive_path: Path, dest_dir: Path) -> list[Path]:
    extracted: list[Path] = []
    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in zf.infolist():
            fixed_name = fix_zip_filename(info)
            target = _safe_target_path(dest_dir, fixed_name)
            if info.is_dir() or fixed_name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(target)
    return extracted


def _extract_with_7z(archive_path: Path, dest_dir: Path, sevenzip_bin: str) -> list[Path]:
    exe = shutil.which(sevenzip_bin)
    if exe is None:
        raise ArchiveError(
            f"解压 {archive_path.name} 需要 7-Zip ({sevenzip_bin})。请先运行 "
            "android-shell/scripts/setup_windows_env.ps1 或执行 winget install 7zip.7zip。"
        )
    cmd = [exe, "x", "-y", f"-o{dest_dir}", str(archive_path)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ArchiveError(f"7z 解压失败（退出码 {result.returncode}）：{result.stderr.strip()}")
    return [p for p in dest_dir.rglob("*") if p.is_file()]


def _flatten_single_root(folder: Path) -> Path:
    """若解压后仅包含单一子目录且无顶层文件，返回该子目录作为实际游戏根目录。"""
    entries = list(folder.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return folder


def _slugify_title(name: str) -> str:
    cleaned = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in name.strip())
    return cleaned.strip("_") or "game"


def ingest_path(
    source_path: Path,
    storage_dir: Path,
    catalog: GameCatalog,
    title: str | None = None,
    sevenzip_bin: str = "7z",
) -> tuple[object, bool]:
    """将单个本地归档文件或裸游戏文件夹校验并登记入库。

    返回 (GameRecord, is_new)；若 SHA-256 已存在则直接复用已有记录（幂等）。
    """
    source_path = source_path.resolve()
    if not source_path.exists():
        raise ArchiveError(f"待入库路径不存在：{source_path}")

    storage_dir.mkdir(parents=True, exist_ok=True)
    is_archive = source_path.is_file() and (
        source_path.suffix.lower() in ARCHIVE_SUFFIXES or _is_split_archive(source_path)
    )
    if not is_archive and not source_path.is_dir():
        raise ArchiveError(f"仅支持游戏目录或 .zip/.7z/.rar 归档：{source_path}")

    digest = compute_file_sha256(source_path) if is_archive else compute_dir_sha256(source_path)
    existing = catalog.find_by_sha256(digest)
    if existing is not None:
        return existing, False

    game_id = f"{_slugify_title(title or source_path.stem)}_{digest[:8]}"
    game_dir = storage_dir / game_id
    if is_archive:
        extract_root = game_dir / "raw"
        if extract_root.exists():
            shutil.rmtree(extract_root)
        extract_archive(source_path, extract_root, sevenzip_bin=sevenzip_bin)
        install_dir = _flatten_single_root(extract_root)
    else:
        install_dir = game_dir / "raw"
        if install_dir.exists():
            shutil.rmtree(install_dir)
        shutil.copytree(source_path, install_dir)

    size_bytes = dir_size_bytes(install_dir)
    record = catalog.register_game(
        game_id=game_id,
        title=title or source_path.stem,
        source_path=str(source_path),
        install_dir=str(install_dir),
        sha256=digest,
        size_bytes=size_bytes,
    )
    return record, True


def batch_ingest_directory(
    inbox_dir: Path,
    storage_dir: Path,
    catalog: GameCatalog,
    sevenzip_bin: str = "7z",
) -> list[tuple[object, bool]]:
    """批量扫描 inbox 目录下的压缩包与游戏文件夹并全部校验入库。"""
    if not inbox_dir.is_dir():
        raise ArchiveError(f"收件箱目录不存在：{inbox_dir}")

    results: list[tuple[object, bool]] = []
    for entry in sorted(inbox_dir.iterdir()):
        if entry.is_dir():
            results.append(ingest_path(entry, storage_dir, catalog, sevenzip_bin=sevenzip_bin))
        elif entry.is_file() and (
            entry.suffix.lower() in ARCHIVE_SUFFIXES or _is_split_archive(entry)
        ):
            results.append(ingest_path(entry, storage_dir, catalog, sevenzip_bin=sevenzip_bin))
    return results
