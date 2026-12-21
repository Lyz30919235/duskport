"""PS1 光盘无损重建工具链（iso9660 XML 嵌套与 disc_rebuild）单元测试。"""

from __future__ import annotations

import hashlib
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest

from duskport.cli import build_parser
from duskport.engines.ps1.disc_rebuild import (
    PS1DiscRebuildError,
    normalize_cue_file,
    patch_dumpsxiso_xml,
    rebuild_ps1_disc,
)
from duskport.engines.ps1.iso9660 import generate_mkpsxiso_xml


def _write_sample_dumpsxiso_xml(path: Path) -> None:
    content = """<?xml version="1.0" encoding="utf-8"?>
<iso_project image_name="orig.bin" cue_sheet="orig.cue">
  <track type="data">
    <identifiers system="PLAYSTATION" volume="TWILIGHTSYNDROME" />
    <license file="license_data.dat" />
    <directory_tree>
      <file name="SYSTEM.CNF" type="data" source="dump_files/SYSTEM.CNF" />
      <dir name="DAT">
        <dir name="FONT">
          <file name="KFONT.CDB" type="data" source="dump_files/DAT/FONT/KFONT.CDB" />
        </dir>
        <dir name="CAP0">
          <file name="K0LINK.CDB" type="data" source="dump_files/DAT/CAP0/K0LINK.CDB" />
        </dir>
        <dir name="MOVIE">
          <file name="OP.STR" type="mixed" source="dump_files/DAT/MOVIE/OP.STR" />
        </dir>
        <dir name="XA1">
          <file name="XAPACK00.BIN" type="mixed" source="dump_files/DAT/XA1/XAPACK00.BIN" />
        </dir>
      </dir>
    </directory_tree>
  </track>
</iso_project>
"""
    path.write_text(content, encoding="utf-8")


def test_generate_mkpsxiso_xml_nested_dirs(tmp_path: Path) -> None:
    files_root = tmp_path / "files"
    (files_root / "DAT" / "ALLCAP").mkdir(parents=True)
    (files_root / "DAT" / "ALLCAP" / "CTLINK.CDB").write_bytes(b"1234")
    (files_root / "SYSTEM.CNF").write_bytes(b"BOOT=cdrom:\\SLPS_001.02;1\r\n")

    layout = {
        "volume_id": "TESTVOL",
        "files": [
            {"path": "SYSTEM.CNF", "is_dir": False},
            {"path": "DAT/ALLCAP/CTLINK.CDB", "is_dir": False},
        ],
    }
    xml_out = tmp_path / "mkpsxiso.xml"
    generate_mkpsxiso_xml(layout, files_root, xml_out)

    root = ET.parse(xml_out).getroot()
    dir_tree = root.find(".//directory_tree")
    assert dir_tree is not None

    # 顶层文件不含斜杠
    top_files = [e.attrib["name"] for e in dir_tree.findall("file")]
    assert top_files == ["SYSTEM.CNF"]

    # 嵌套目录存在且最终 <file name="CTLINK.CDB">
    nested = dir_tree.find("./dir[@name='DAT']/dir[@name='ALLCAP']/file[@name='CTLINK.CDB']")
    assert nested is not None
    assert nested.attrib["type"] == "data"


def test_patch_dumpsxiso_xml_preserves_mixed_and_ignores_meta(tmp_path: Path) -> None:
    base_xml = tmp_path / "disc_layout.xml"
    out_xml = tmp_path / "rebuild.xml"
    _write_sample_dumpsxiso_xml(base_xml)

    overlay = tmp_path / "overlay"
    (overlay / "DAT" / "FONT").mkdir(parents=True)
    kfont_patch = overlay / "DAT" / "FONT" / "KFONT.CDB"
    kfont_patch.write_bytes(b"PATCHED_KFONT")
    # 这些顶层元数据/输出文件应被忽略
    (overlay / "PATCH_INFO.json").write_text("{}", encoding="utf-8")
    (overlay / "mkpsxiso.xml").write_text("<iso_project />", encoding="utf-8")
    (overlay / "old.bin").write_bytes(b"BIN")
    (overlay / "old.cue").write_text('FILE "old.bin" BINARY\n', encoding="utf-8")

    records = patch_dumpsxiso_xml(
        base_xml,
        out_xml,
        overlay,
        out_bin_name="zh.bin",
        out_cue_name="zh.cue",
    )
    assert len(records) == 1
    assert records[0]["disc_path"] == "DAT/FONT/KFONT.CDB"
    assert records[0]["sha256"] == hashlib.sha256(b"PATCHED_KFONT").hexdigest()

    root = ET.parse(out_xml).getroot()
    assert root.attrib["image_name"] == "zh.bin"
    assert root.attrib["cue_sheet"] == "zh.cue"
    assert root.find(".//license") is not None

    kfont_node = root.find(".//dir[@name='DAT']/dir[@name='FONT']/file[@name='KFONT.CDB']")
    assert kfont_node is not None
    assert kfont_node.attrib["source"] == str(kfont_patch)

    op_node = root.find(".//dir[@name='DAT']/dir[@name='MOVIE']/file[@name='OP.STR']")
    xa_node = root.find(".//dir[@name='DAT']/dir[@name='XA1']/file[@name='XAPACK00.BIN']")
    assert op_node is not None and op_node.attrib["type"] == "mixed"
    assert xa_node is not None and xa_node.attrib["type"] == "mixed"


def test_patch_dumpsxiso_xml_rejects_unmatched_overlay_file(tmp_path: Path) -> None:
    base_xml = tmp_path / "disc_layout.xml"
    out_xml = tmp_path / "rebuild.xml"
    _write_sample_dumpsxiso_xml(base_xml)

    overlay = tmp_path / "overlay"
    (overlay / "DAT" / "MISSING").mkdir(parents=True)
    (overlay / "DAT" / "MISSING" / "NOPE.CDB").write_bytes(b"X")

    with pytest.raises(PS1DiscRebuildError, match="无法匹配原盘 XML"):
        patch_dumpsxiso_xml(base_xml, out_xml, overlay)


def test_patch_dumpsxiso_xml_matches_trailing_dot_no_ext_files(tmp_path: Path) -> None:
    base_xml = tmp_path / "disc_layout.xml"
    out_xml = tmp_path / "rebuild.xml"
    base_xml.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<iso_project image_name="orig.bin" cue_sheet="orig.cue">
  <track type="data">
    <license file="license_data.dat" />
    <directory_tree source="dump_files">
      <file name="SYSTEM.CNF" type="data" />
      <file name="SLPS_028.50" type="data" />
      <file name="SYNDROME." type="data" />
      <file name="LADY." type="mixed" />
    </directory_tree>
  </track>
</iso_project>
""",
        encoding="utf-8",
    )
    overlay = tmp_path / "overlay"
    overlay.mkdir()
    syn_patch = overlay / "SYNDROME"
    syn_patch.write_bytes(b"PATCHED_SYNDROME")

    records = patch_dumpsxiso_xml(base_xml, out_xml, overlay)
    assert len(records) == 1
    assert records[0]["disc_path"] == "SYNDROME."

    root = ET.parse(out_xml).getroot()
    syn_node = root.find(".//file[@name='SYNDROME.']")
    lady_node = root.find(".//file[@name='LADY.']")
    assert syn_node is not None and syn_node.attrib["source"] == str(syn_patch)
    assert lady_node is not None and lady_node.attrib["type"] == "mixed"


def test_normalize_cue_file(tmp_path: Path) -> None:
    cue = tmp_path / "game.cue"
    cue.write_text(
        'FILE "C:\\some\\dir\\Twilight Syndrome (Japan).bin" BINARY\n'
        "  TRACK 01 MODE2/2352\n"
        "    INDEX 01 00:00:00\n",
        encoding="utf-8",
    )
    normalize_cue_file(cue, "黄昏症候群 探索篇 (ZH-CAP0).bin")
    lines = cue.read_text(encoding="utf-8").splitlines()
    assert lines[0] == 'FILE "黄昏症候群 探索篇 (ZH-CAP0).bin" BINARY'
    assert lines[1].strip() == "TRACK 01 MODE2/2352"


def test_rebuild_ps1_disc_orchestration_mocked(tmp_path: Path) -> None:
    src_disc = tmp_path / "orig.bin"
    src_disc.write_bytes(b"SRC_DISC")
    overlay = tmp_path / "overlay"
    (overlay / "DAT" / "FONT").mkdir(parents=True)
    (overlay / "DAT" / "FONT" / "KFONT.CDB").write_bytes(b"KFONT_NEW")
    out_bin = tmp_path / "dist" / "out.bin"
    out_cue = tmp_path / "dist" / "out.cue"
    work_dir = tmp_path / "work"
    fake_dump = tmp_path / "dumpsxiso.exe"
    fake_mk = tmp_path / "mkpsxiso.exe"
    fake_dump.write_bytes(b"")
    fake_mk.write_bytes(b"")

    calls: list[list[str]] = []

    def _fake_run(cmd, **_kwargs):
        calls.append(cmd)
        exe_name = Path(cmd[0]).name.lower()
        if "dumpsxiso" in exe_name:
            xml_idx = cmd.index("-s") + 1
            _write_sample_dumpsxiso_xml(Path(cmd[xml_idx]))
        elif "mkpsxiso" in exe_name:
            o_idx = cmd.index("-o") + 1
            c_idx = cmd.index("-c") + 1
            Path(cmd[o_idx]).write_bytes(b"REBUILT_BIN")
            Path(cmd[c_idx]).write_text('FILE "temp.bin" BINARY\n  TRACK 01 MODE2/2352\n', encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    expected_verify = {
        "out_bin": str(out_bin),
        "out_cue": str(out_cue),
        "bin_size_bytes": 11,
        "sector_size": 2352,
        "user_offset": 24,
        "volume_id": "TWILIGHTSYNDROME",
        "boot_id": "SLPS_001.02",
        "file_count": 5,
        "cue_file_ref": "out.bin",
        "patched_files": [],
    }

    with (
        patch("duskport.engines.ps1.disc_rebuild.subprocess.run", side_effect=_fake_run),
        patch("duskport.engines.ps1.disc_rebuild.verify_rebuilt_disc", return_value=expected_verify),
    ):
        report = rebuild_ps1_disc(
            source_disc=src_disc,
            overlay_dir=overlay,
            out_bin=out_bin,
            out_cue=out_cue,
            work_dir=work_dir,
            dumpsxiso_bin=fake_dump,
            mkpsxiso_bin=fake_mk,
        )

    assert len(calls) == 2
    assert report["has_license"] is True
    assert report["xml_type_counts"]["mixed"] == 2
    assert out_cue.read_text(encoding="utf-8").splitlines()[0] == 'FILE "out.bin" BINARY'


def test_cli_ps1_rebuild_iso_parser() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "ps1-rebuild-iso",
            "game_123",
            "--overlay",
            "dist/patch",
            "--out-dir",
            "dist/out",
            "--name",
            "demo_zh",
            "--reuse-dump",
        ]
    )
    assert args.command == "ps1-rebuild-iso"
    assert args.game_id == "game_123"
    assert args.overlay == "dist/patch"
    assert args.out_dir == "dist/out"
    assert args.name == "demo_zh"
    assert args.reuse_dump is True
