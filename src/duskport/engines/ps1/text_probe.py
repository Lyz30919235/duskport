"""PS1 可执行体/数据块 Shift-JIS 文本探查、安全原地回写与全景逆向分析报告生成。"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from duskport.models import DuskIRLine

from .tim import scan_tim_headers


def _is_sjis_pair(b1: int, b2: int) -> bool:
    lead_ok = (0x81 <= b1 <= 0x84) or (0x88 <= b1 <= 0x9F) or (0xE0 <= b1 <= 0xEA)
    trail_ok = (0x40 <= b2 <= 0xFC) and (b2 != 0x7F)
    return lead_ok and trail_ok


def extract_sjis_entries(
    data: bytes,
    rel_path: str,
    min_chars: int = 4,
) -> list[DuskIRLine]:
    """从 PS1 二进制文件扫描合法 Shift-JIS 日文字符串，记录精确 offset 与 byte_len。"""
    results: list[DuskIRLine] = []
    n = len(data)
    i = 0
    seq_no = 0

    while i < n - 1:
        start = i
        chars = 0
        while i < n - 1:
            b1, b2 = data[i], data[i + 1]
            if _is_sjis_pair(b1, b2):
                chars += 1
                i += 2
            elif b1 == 0x20 and chars > 0:
                # 允许句内半角空格
                i += 1
            else:
                break

        if chars >= min_chars:
            raw_slice = data[start:i]
            try:
                text = raw_slice.decode("cp932").rstrip(" ")
            except UnicodeDecodeError:
                text = ""
            if text and any(("\u3040" <= c <= "\u30ff") or c in "「」。、！？『』" for c in text):
                # 排除紧随未校验控制符后的伪串：计算含尾部连续 0x00 的安全可写槽位
                slot_end = i
                while slot_end < n and data[slot_end] == 0:
                    slot_end += 1
                # 若无 \x00 终止符且紧邻非 ASCII 字节，按原字符串字节数严格锁定
                byte_len = len(raw_slice)
                seq_no += 1
                results.append(
                    DuskIRLine(
                        id=f"{rel_path}@0x{start:06X}",
                        file=rel_path,
                        line_no=seq_no,
                        kind="dialogue" if ("「" in text or "『" in text) else "ui",
                        src=text,
                        meta={
                            "offset": start,
                            "byte_len": byte_len,
                            "encoding": "cp932",
                        },
                    )
                )
        if i == start:
            i += 1

    return results


def apply_sjis_inplace(
    data: bytes,
    lines: list[DuskIRLine],
    encoding: str = "cp932",
) -> tuple[bytes, int, list[str]]:
    """按 meta.offset 与 meta.byte_len 安全原地回写译文，超长条目记录告警而不破坏后续指令。"""
    buf = bytearray(data)
    applied = 0
    warnings: list[str] = []

    for ln in lines:
        if not ln.dst.strip():
            continue
        if "offset" not in ln.meta or "byte_len" not in ln.meta:
            continue
        off = int(ln.meta["offset"])
        max_len = int(ln.meta["byte_len"])
        if off < 0 or off + max_len > len(buf):
            warnings.append(f"{ln.id}: 偏移越界，已跳过")
            continue

        target_enc = str(ln.meta.get("encoding") or encoding)
        try:
            encoded = ln.dst.encode(target_enc)
        except UnicodeEncodeError:
            warnings.append(f"{ln.id}: 译文含 {target_enc} 不可编码汉字（需构建自定义字库 .tbl），已跳过")
            continue

        if len(encoded) > max_len:
            warnings.append(
                f"{ln.id}: 译文字节数超限 ({len(encoded)} > {max_len})，请缩短译文或使用扩容指针表"
            )
            continue

        buf[off : off + len(encoded)] = encoded
        if len(encoded) < max_len:
            buf[off + len(encoded) : off + max_len] = b"\x00" * (max_len - len(encoded))
        applied += 1

    return bytes(buf), applied, warnings


def analyze_ps1_unpacked(unpacked_dir: Path, report_dir: Path) -> dict[str, object]:
    """生成已解包 PS1 光盘的全景逆向分析报告（JSON + 简体中文 Markdown）。"""
    iso_dir = unpacked_dir / "iso"
    cdb_root = unpacked_dir / "cdb"
    layout_path = iso_dir / "disc_layout.json"
    layout = json.loads(layout_path.read_text(encoding="utf-8")) if layout_path.is_file() else {}

    exe_summaries: list[dict[str, object]] = []
    tim_summaries: list[dict[str, object]] = []
    cdb_summaries: list[dict[str, object]] = []
    other_counts: dict[str, int] = {}

    total_sjis = 0
    for fp in sorted(p for p in iso_dir.rglob("*") if p.is_file() and p.name != "disc_layout.json"):
        rel = fp.relative_to(iso_dir).as_posix()
        data = fp.read_bytes()
        suffix = fp.suffix.lower() or "(no_ext)"
        other_counts[suffix] = other_counts.get(suffix, 0) + 1

        if data.startswith(b"PS-X EXE"):
            hits = extract_sjis_entries(data, rel, min_chars=4)
            total_sjis += len(hits)
            tims = scan_tim_headers(data)
            exe_summaries.append(
                {
                    "path": rel,
                    "size_bytes": len(data),
                    "sjis_strings": len(hits),
                    "tim_count": len(tims),
                    "samples": [h.src[:40] for h in hits[:5]],
                }
            )
            for t in tims:
                tim_summaries.append({"source": rel, **asdict(t)})
        elif suffix == ".tim":
            tims = scan_tim_headers(data)
            for t in tims:
                tim_summaries.append({"source": rel, **asdict(t)})

    if cdb_root.is_dir():
        for manifest_path in sorted(cdb_root.rglob("cdb_manifest.json")):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            cdb_rel = manifest_path.parent.relative_to(cdb_root).as_posix()
            cdb_tim_count = 0
            cdb_sjis_count = 0
            for chunk_file in sorted(manifest_path.parent.glob("chunk_*.bin")):
                cdata = chunk_file.read_bytes()
                tims = scan_tim_headers(cdata)
                cdb_tim_count += len(tims)
                if "FONT" in cdb_rel.upper() or len(tims) > 0:
                    for t in tims:
                        tim_summaries.append(
                            {"source": f"{cdb_rel}/{chunk_file.name}", **asdict(t)}
                        )
                if len(cdata) <= 512 * 1024:
                    shits = extract_sjis_entries(cdata, f"{cdb_rel}/{chunk_file.name}", min_chars=5)
                    cdb_sjis_count += len(shits)
            cdb_summaries.append(
                {
                    "path": cdb_rel,
                    "slot_count": manifest.get("slot_count", 0),
                    "valid_chunks": manifest.get("valid_chunk_count", 0),
                    "tim_count": cdb_tim_count,
                    "sjis_strings": cdb_sjis_count,
                }
            )

    report: dict[str, object] = {
        "volume_id": layout.get("volume_id", ""),
        "boot_id": layout.get("boot_id", ""),
        "file_type_counts": other_counts,
        "total_exe_sjis_strings": total_sjis,
        "exe_files": exe_summaries,
        "cdb_archives": cdb_summaries,
        "tim_assets_count": len(tim_summaries),
        "tim_assets_preview": tim_summaries[:40],
    }

    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "ps1_analysis_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    md_lines = [
        f"# PS1 光盘逆向分析报告：{layout.get('boot_id') or layout.get('volume_id') or '未知'}",
        "",
        f"- **卷标**：`{layout.get('volume_id', '')}`",
        f"- **启动编号**：`{layout.get('boot_id', '')}`",
        f"- **文件总数**：`{layout.get('file_count', 0)}`",
        f"- **可执行体明文 Shift-JIS 字符串总计**：`{total_sjis}` 条",
        f"- **已识别 `.CDB` 归档数量**：`{len(cdb_summaries)}` 个",
        f"- **已识别合法 `TIM` 贴图/字库总数**：`{len(tim_summaries)}` 张",
        "",
        "## 一、文件扩展名分布",
        "",
        "| 扩展名 | 数量 |",
        "| :--- | ---: |",
    ]
    for ext, cnt in sorted(other_counts.items()):
        md_lines.append(f"| `{ext}` | {cnt} |")

    md_lines.extend(["", "## 二、PS-X 可执行体明细", "", "| 文件 | 大小 (B) | Shift-JIS 条数 | TIM 数 | 示例文本 |", "| :--- | ---: | ---: | ---: | :--- |"])
    for item in exe_summaries:
        sample = " / ".join(item["samples"][:2]) if item["samples"] else "（未检出明文 SJIS，可能使用自定义码表/压缩）"
        md_lines.append(
            f"| `{item['path']}` | {item['size_bytes']} | {item['sjis_strings']} | {item['tim_count']} | {sample} |"
        )

    md_lines.extend(["", "## 三、`.CDB` 归档明细", "", "| 归档路径 | 槽位数 | 有效块数 | TIM 数 | 明文 SJIS |", "| :--- | ---: | ---: | ---: | ---: |"])
    for item in cdb_summaries:
        md_lines.append(
            f"| `{item['path']}` | {item['slot_count']} | {item['valid_chunks']} | {item['tim_count']} | {item['sjis_strings']} |"
        )

    font_tims = [t for t in tim_summaries if "FONT" in str(t["source"]).upper()]
    if font_tims:
        md_lines.extend(["", "## 四、字库相关 TIM 探测（`FONT` 目录）", "", "| 来源 | 偏移 | 位深 | 像素尺寸 | 字节数 |", "| :--- | :--- | ---: | :--- | ---: |"])
        for t in font_tims[:25]:
            md_lines.append(
                f"| `{t['source']}` | `0x{t['offset']:06X}` | {t['bpp']}bpp | {t['width_px']}×{t['height_px']} | {t['total_bytes']} |"
            )

    md_lines.extend(
        [
            "",
            "## 五、后续汉化建议",
            "",
            "- 若可执行体内检出大量明文 Shift-JIS（如 `PROG.EXE`），可直接使用 `ir.jsonl` 接入氦模型进行试翻与安全原地回写；",
            "- 若章回脚本 `CAP*.EXE` / `K*LINK.CDB` 未检出明文 Shift-JIS，说明其采用自定义压缩或索引码表映射至 `KFONT.CDB` 点阵字库，下一步需围绕 `KFONT.CDB` 码表与 `CAP0.EXE` 文本解码例程构建 `.tbl` 映射与中文字库重建器。",
        ]
    )
    (report_dir / "ps1_analysis_report.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report
