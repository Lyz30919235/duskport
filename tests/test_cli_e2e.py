"""DuskPort CLI 端到端冒烟测试（ingest -> scan -> extract -> translate -> qa -> review -> pack -> build-apk）。"""

from __future__ import annotations

import zipfile
from pathlib import Path

from duskport.cli import main as cli_main
from duskport.engines.kirikiri import XP3Archive


def test_cli_full_pipeline_kirikiri(tmp_path: Path, monkeypatch) -> None:
    # 将工作目录切到临时沙盒，防止污染仓库根目录
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[project]\nname='duskport'\n", encoding="utf-8")

    # 构造合成 XP3 游戏压缩包
    raw_game = tmp_path / "src_game"
    raw_data = tmp_path / "raw_data"
    (raw_data / "scenario").mkdir(parents=True)
    (raw_data / "sys").mkdir(parents=True)
    (raw_data / "scenario" / "01.ks").write_bytes(
        "; 序章\n「こんにちは！[r]はじめまして。」[p]\n".encode("cp932")
    )
    (raw_data / "sys" / "title_btn.png").write_bytes(b"PNG_FAKE")
    raw_game.mkdir()
    XP3Archive.pack_directory(raw_data, raw_game / "data.xp3")

    zip_path = tmp_path / "demo_vn.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.write(raw_game / "data.xp3", arcname="demo_vn/data.xp3")

    assert cli_main(["ingest", str(zip_path), "--title", "黄昏测试"]) == 0
    assert cli_main(["list"]) == 0

    from duskport.config import load_config
    from duskport.ingest.catalog import GameCatalog

    cfg = load_config(tmp_path)
    game_id = GameCatalog(cfg.catalog_db_path).list_games()[0].game_id

    assert cli_main(["scan", game_id]) == 0
    assert cli_main(["extract", game_id]) == 0
    assert cli_main(["translate", game_id, "--provider", "mock"]) == 0
    assert cli_main(["qa", game_id]) == 0

    review_csv = tmp_path / "review.csv"
    assert cli_main(["review", "export", game_id, "--file", str(review_csv)]) == 0
    assert review_csv.is_file()
    assert cli_main(["review", "import", game_id, "--file", str(review_csv)]) == 0

    assert cli_main(["pack", game_id]) == 0
    assert cli_main(["build-apk", game_id, "--mode", "auto", "--prepare-only"]) == 0

    rec = GameCatalog(cfg.catalog_db_path).get_game(game_id)
    assert rec is not None
    assert rec.status.value == "apk_prepared"
    assert (tmp_path / "dist" / game_id / "duskport_build.json").is_file()
    assert (tmp_path / "android-shell" / "app" / "duskport.properties").is_file()
