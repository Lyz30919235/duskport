"""人工审校工作流：CSV/JSON 导出与人工修改回导锁定（locked 状态防覆盖）。"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from duskport.models import DuskIRLine

CSV_FIELDS = ["id", "file", "line_no", "kind", "speaker", "src", "dst", "qa_flags", "status"]


def export_review_csv(lines: list[DuskIRLine], out_path: Path) -> Path:
    """导出带 UTF-8 BOM 的审校 CSV（Excel 直接打开无乱码）。"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for ln in lines:
            writer.writerow(
                {
                    "id": ln.id,
                    "file": ln.file,
                    "line_no": ln.line_no,
                    "kind": ln.kind,
                    "speaker": ln.speaker,
                    "src": ln.src,
                    "dst": ln.dst,
                    "qa_flags": ";".join(ln.qa_flags),
                    "status": ln.status,
                }
            )
    return out_path


def import_review_csv(csv_path: Path, lines: list[DuskIRLine]) -> tuple[list[DuskIRLine], int]:
    """回导审校 CSV：人工修改过译文或将 status 设为 locked 的条目将被锁定。"""
    index = {ln.id: ln for ln in lines}
    updated_count = 0

    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            lid = (row.get("id") or "").strip()
            if lid not in index:
                continue
            target = index[lid]
            new_dst = row.get("dst") or ""
            new_status = (row.get("status") or "").strip().lower()

            if new_status == "locked" or (new_dst != target.dst and new_dst.strip()):
                target.dst = new_dst
                target.status = "locked"
                target.qa_flags = []
                updated_count += 1

    return lines, updated_count


def export_review_json(lines: list[DuskIRLine], out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = [ln.model_dump() for ln in lines]
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def import_review_json(json_path: Path, lines: list[DuskIRLine]) -> tuple[list[DuskIRLine], int]:
    index = {ln.id: ln for ln in lines}
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    updated_count = 0
    for row in raw:
        lid = str(row.get("id", ""))
        if lid not in index:
            continue
        target = index[lid]
        new_dst = str(row.get("dst", ""))
        new_status = str(row.get("status", "")).strip().lower()
        if new_status == "locked" or (new_dst != target.dst and new_dst.strip()):
            target.dst = new_dst
            target.status = "locked"
            target.qa_flags = []
            updated_count += 1
    return lines, updated_count
