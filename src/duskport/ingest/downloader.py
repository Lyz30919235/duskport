"""合规多线程与断点续传下载器（面向合法直链）。

优先调用开源 aria2c CLI；若本机未安装 aria2c，则自动降级为内置 Python httpx Range 断点续传下载。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlparse

import httpx


class DownloadError(RuntimeError):
    """下载失败异常。"""


class CompliantDownloader:
    def __init__(self, aria2_bin: str = "aria2c", timeout_sec: float = 60.0) -> None:
        self.aria2_bin = aria2_bin
        self.timeout_sec = timeout_sec

    def is_aria2_available(self) -> bool:
        return shutil.which(self.aria2_bin) is not None

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise DownloadError(f"仅支持标准 http/https 合法直链：{url}")

    def download(
        self,
        url: str,
        dest_dir: Path,
        filename: str | None = None,
        prefer_aria2: bool = True,
    ) -> Path:
        self._validate_url(url)
        dest_dir.mkdir(parents=True, exist_ok=True)
        target_name = filename or (Path(urlparse(url).path).name or "download.bin")
        out_path = dest_dir / target_name

        if prefer_aria2 and self.is_aria2_available():
            return self._download_with_aria2(url, dest_dir, target_name)
        return self._download_with_httpx(url, out_path)

    def _download_with_aria2(self, url: str, dest_dir: Path, target_name: str) -> Path:
        cmd = [
            self.aria2_bin,
            "--continue=true",
            "-x",
            "8",
            "-s",
            "8",
            "--file-allocation=none",
            "--auto-file-renaming=false",
            "--allow-overwrite=true",
            "-d",
            str(dest_dir),
            "-o",
            target_name,
            url,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            raise DownloadError(
                f"aria2c 下载失败（退出码 {result.returncode}）：{result.stderr.strip() or result.stdout.strip()}"
            )
        return dest_dir / target_name

    def _download_with_httpx(self, url: str, out_path: Path) -> Path:
        part_path = out_path.with_suffix(out_path.suffix + ".part")
        downloaded = part_path.stat().st_size if part_path.exists() else 0
        headers = {"Range": f"bytes={downloaded}-"} if downloaded > 0 else {}

        with httpx.Client(follow_redirects=True, timeout=self.timeout_sec) as client:
            with client.stream("GET", url, headers=headers) as resp:
                if resp.status_code == 416 and downloaded > 0:
                    # 本地分片已完整
                    part_path.replace(out_path)
                    return out_path
                if resp.status_code not in {200, 206}:
                    raise DownloadError(f"HTTP 下载失败，状态码 {resp.status_code}：{url}")

                mode = "ab" if (resp.status_code == 206 and downloaded > 0) else "wb"
                with part_path.open(mode) as fh:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 64):
                        fh.write(chunk)

        part_path.replace(out_path)
        return out_path
