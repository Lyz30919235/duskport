"""DuskPort 统一命令行入口（简体中文交互输出）。"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from duskport import __version__
from duskport.android.gradle_driver import GradleBuildError, GradleDriver
from duskport.android.packager import AndroidPackager
from duskport.android.runtime_manager import RuntimeManager
from duskport.assets.fonts import find_font_file
from duskport.assets.ui_scanner import apply_ui_overrides, scan_ui_assets
from duskport.config import AppConfig, load_config
from duskport.engines.detector import build_default_registry, detect_engine
from duskport.engines.ps1 import (
    PS1DiscRebuildError,
    auto_recognize_kfont,
    export_sheet_png,
    extract_twilight_ir,
    find_psxiso_tools,
    load_kfont_chunk,
    load_tbl_map,
    rebuild_ps1_disc,
    save_tbl_json,
)
from duskport.ingest.archive import batch_ingest_directory, ingest_path
from duskport.ingest.catalog import GameCatalog
from duskport.ingest.downloader import CompliantDownloader
from duskport.models import BuildMode, EngineType, GameStatus
from duskport.translate.glossary import GlossaryStore
from duskport.translate.pipeline import TranslationPipeline, load_ir_jsonl, save_ir_jsonl
from duskport.translate.provider import build_provider
from duskport.translate.qa import TranslationQA
from duskport.translate.review import (
    export_review_csv,
    export_review_json,
    import_review_csv,
    import_review_json,
)


def _require_game(catalog: GameCatalog, game_id: str):
    rec = catalog.get_game(game_id)
    if rec is None:
        raise SystemExit(f"错误：资产库中未找到游戏 ID：{game_id}")
    return rec


def cmd_doctor(cfg: AppConfig, _args: argparse.Namespace) -> int:
    print(f"DuskPort v{__version__} 环境诊断")
    print("=" * 48)
    print(f"项目根目录：{cfg.project_root}")
    print(f"工作区目录：{cfg.workspace_path}")
    print(f"默认翻译端：{cfg.llm_protocol} / 模型：{cfg.llm_model} / API Key 已配置：{'是' if cfg.llm_api_key else '否'}")
    print("-" * 48)
    for name in ("python", "git", "java", "javac", cfg.aria2_bin, cfg.sevenzip_bin, "cmake", "ninja", "gradle"):
        found = shutil.which(name)
        status = f"已就绪 ({found})" if found else "未安装（可选/按需）"
        print(f"  {name:<12} : {status}")
    dumpsxiso_bin, mkpsxiso_bin = find_psxiso_tools()
    print(f"  {'dumpsxiso':<12} : {f'已就绪 ({dumpsxiso_bin})' if dumpsxiso_bin else '未安装（PS1 重打包按需）'}")
    print(f"  {'mkpsxiso':<12} : {f'已就绪 ({mkpsxiso_bin})' if mkpsxiso_bin else '未安装（PS1 重打包按需）'}")
    print(f"  {'ANDROID_HOME':<12} : {cfg.android_home or '未配置（可用 --prepare-only 或云端 CI 编译底座）'}")
    print("-" * 48)
    rt = RuntimeManager(cfg.android_shell_path)
    for eng, info in rt.status_report(cfg.android.default_abi).items():
        if info["ready"]:
            flag = "已就绪"
        else:
            missing = info.get("missing_sos") or []
            flag = f"待编译（缺: {', '.join(missing)}）" if missing else "待编译"
        print(f"  底座 [{eng:<9}] {info['so_name']} ({info['abi']}): {flag}")
    return 0


def cmd_ingest(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    target = args.target
    storage_dir = cfg.workspace_path / "games"

    if target.startswith("http://") or target.startswith("https://"):
        downloader = CompliantDownloader(aria2_bin=cfg.aria2_bin)
        inbox = cfg.workspace_path / "inbox"
        print(f"正在通过合规下载器获取直链：{target}")
        downloaded = downloader.download(target, inbox)
        print(f"下载完成：{downloaded}")
        rec, is_new = ingest_path(downloaded, storage_dir, catalog, title=args.title, sevenzip_bin=cfg.sevenzip_bin)
        print(f"{'已入库' if is_new else '已存在（跳过重复）'}：{rec.game_id} | {rec.title} | SHA-256={rec.sha256[:12]}…")
        return 0

    path = Path(target)
    if args.batch:
        results = batch_ingest_directory(path, storage_dir, catalog, sevenzip_bin=cfg.sevenzip_bin)
        for rec, is_new in results:
            print(f"{'已入库' if is_new else '重复跳过'}：{rec.game_id} | {rec.title} ({rec.size_bytes} B)")
        print(f"批量处理完成，共扫描 {len(results)} 项。")
        return 0

    rec, is_new = ingest_path(path, storage_dir, catalog, title=args.title, sevenzip_bin=cfg.sevenzip_bin)
    print(f"{'已入库' if is_new else '已存在（跳过重复）'}：{rec.game_id} | {rec.title} | 路径={rec.install_dir}")
    return 0


def cmd_list(cfg: AppConfig, _args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    games = catalog.list_games()
    if not games:
        print("当前资产库为空。请使用 `duskport ingest <路径或直链>` 添加游戏。")
        return 0
    for g in games:
        mb = g.size_bytes / (1024 * 1024)
        print(f"{g.game_id} | {g.title} | 引擎={g.engine.value} | 状态={g.status.value} | {mb:.2f} MB")
    return 0


def cmd_scan(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    eng, score, evidence = detect_engine(Path(rec.install_dir))
    catalog.update_game(rec.game_id, engine=eng, status=GameStatus.SCANNED)
    print(f"引擎识别结果：{eng.value}（置信度：{score:.2f}）")
    for ev in evidence:
        print(f"  - {ev}")
    return 0


def cmd_extract(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    if rec.engine == EngineType.UNKNOWN:
        eng, _score, _ev = detect_engine(Path(rec.install_dir))
        rec = catalog.update_game(rec.game_id, engine=eng)
    adapter = build_default_registry().get(rec.engine)
    work_dir = cfg.game_work_dir(rec.game_id)
    unpacked = adapter.unpack(Path(rec.install_dir), work_dir)
    ir_lines = adapter.extract_ir(unpacked)
    ir_path = work_dir / "ir.jsonl"
    save_ir_jsonl(ir_path, ir_lines)
    ui_items = scan_ui_assets(unpacked, work_dir / "ui_assets_manifest.json")
    catalog.update_game(rec.game_id, status=GameStatus.EXTRACTED)
    print(f"解包完成：{unpacked}")
    print(f"已抽取统一剧本 IR：{len(ir_lines)} 条 -> {ir_path}")
    print(f"已归档疑似含字 UI 图片：{len(ui_items)} 张 -> {work_dir / 'ui_assets_manifest.json'}")
    return 0


def cmd_translate(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id)
    ir_path = work_dir / "ir.jsonl"
    ir_lines = load_ir_jsonl(ir_path)
    if not ir_lines:
        raise SystemExit(f"错误：未找到待翻译剧本 {ir_path}，请先运行 `duskport extract {rec.game_id}`。")

    glossary_path = Path(args.glossary) if args.glossary else (work_dir / "glossary.yaml")
    glossary = GlossaryStore.from_yaml(glossary_path)
    provider = build_provider(cfg, override=args.provider)
    pipeline = TranslationPipeline(
        provider=provider,
        prompts_dir=cfg.prompts_path,
        glossary=glossary,
        chunk_size=args.chunk_size or cfg.translate.chunk_size,
        context_window=cfg.translate.context_window,
        max_line_width=cfg.translate.max_line_width,
        qa_max_retries=cfg.translate.qa_max_retries,
    )
    cache_path = work_dir / "translation_cache.jsonl"
    merged, issues = pipeline.run(ir_lines, cache_path=cache_path, limit=args.limit)
    catalog.update_game(rec.game_id, status=GameStatus.TRANSLATED)

    err_cnt = sum(1 for i in issues if i.severity == "error")
    warn_cnt = sum(1 for i in issues if i.severity == "warning")
    print(f"翻译完成（引擎：{provider.name}）：共 {len(merged)} 条，缓存写入 {cache_path}")
    print(f"质检摘要：错误 {err_cnt} 条，告警 {warn_cnt} 条")
    return 0


def cmd_qa(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id)
    cache_path = work_dir / "translation_cache.jsonl"
    lines = load_ir_jsonl(cache_path)
    glossary = GlossaryStore.from_yaml(work_dir / "glossary.yaml")
    qa = TranslationQA(glossary=glossary, max_line_width=cfg.translate.max_line_width)
    issues = qa.check_all(lines)
    save_ir_jsonl(cache_path, lines)

    err_cnt = sum(1 for i in issues if i.severity == "error")
    warn_cnt = sum(1 for i in issues if i.severity == "warning")
    print(f"全量质检完成：条目 {len(lines)}，错误 {err_cnt}，告警 {warn_cnt}")
    for issue in issues[:20]:
        print(f"  [{issue.severity}] {issue.line_id} ({issue.code}): {issue.message}")
    return 0


def cmd_review(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id)
    cache_path = work_dir / "translation_cache.jsonl"
    lines = load_ir_jsonl(cache_path)
    file_path = Path(args.file)

    if args.action == "export":
        if file_path.suffix.lower() == ".json":
            export_review_json(lines, file_path)
        else:
            export_review_csv(lines, file_path)
        print(f"已导出审校文件：{file_path}（共 {len(lines)} 条）")
        return 0

    if file_path.suffix.lower() == ".json":
        lines, updated = import_review_json(file_path, lines)
    else:
        lines, updated = import_review_csv(file_path, lines)
    save_ir_jsonl(cache_path, lines)
    catalog.update_game(rec.game_id, status=GameStatus.REVIEWED)
    print(f"已回导并锁定人工审校条目：{updated} 条 -> {cache_path}")
    return 0


def cmd_pack(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id)
    unpacked_dir = work_dir / "unpacked"
    cache_path = work_dir / "translation_cache.jsonl"
    lines = load_ir_jsonl(cache_path) if cache_path.is_file() else load_ir_jsonl(work_dir / "ir.jsonl")

    adapter = build_default_registry().get(rec.engine)
    font_src = find_font_file(cfg.assets.default_font, [cfg.resolve_path(d) for d in cfg.assets.font_search_dirs])
    modified = adapter.inject_ir(
        unpacked_dir,
        lines,
        font_src=font_src,
        max_line_width=cfg.translate.max_line_width,
    )
    replaced_ui = apply_ui_overrides(modified, work_dir / "ui_override")
    packed_dir = adapter.repack(modified, work_dir / "packed")
    catalog.update_game(rec.game_id, status=GameStatus.PACKED)
    print(f"回封完成：{packed_dir}")
    print(f"字体注入：{font_src if font_src else '未找到本地中文字体（请放置到 assets/fonts/）'}")
    print(f"已覆盖人工 UI 修图：{len(replaced_ui)} 张")
    return 0


def cmd_build_apk(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    packed_dir = Path(args.source_dir).resolve() if args.source_dir else (cfg.game_work_dir(rec.game_id) / "packed")
    if not packed_dir.is_dir():
        raise SystemExit(f"错误：未找到待打包资源目录：{packed_dir}")

    packager = AndroidPackager(
        dist_dir=cfg.dist_path,
        standalone_max_mb=cfg.android.standalone_max_mb,
        package_prefix=cfg.android.package_prefix,
        default_abi=cfg.android.default_abi,
    )
    spec = packager.stage(
        record=rec,
        packed_dir=packed_dir,
        requested_mode=BuildMode(args.mode),
        app_name=args.app_name,
        application_id=args.app_id,
        version_code=args.version_code,
        version_name=args.version_name,
        skip_staging_copy=bool(args.source_dir),
        ui_theme=args.ui_theme,
        jp_source_bin=str(Path(args.jp_source_bin).resolve()) if args.jp_source_bin else "",
    )
    driver = GradleDriver(cfg.android_shell_path, android_home=cfg.android_home)
    props = driver.write_properties(
        spec,
        keystore_path=args.keystore or "",
        store_pass=args.store_pass or "",
        key_alias=args.key_alias or "",
        key_pass=args.key_pass or "",
        sync_assets=bool(args.prepare_only),
    )
    print(f"已判定打包模式：{spec.pack_mode}（体积 {spec.total_size_bytes:,} B，阈值 {cfg.android.standalone_max_mb} MB）")
    print(f"包名：{spec.application_id} | 应用名：{spec.app_name} | Gradle 配置：{props}")
    if spec.datapack_manifest:
        print(f"分离数据包校验清单：{spec.datapack_manifest}")

    if args.prepare_only:
        catalog.update_game(rec.game_id, status=GameStatus.APK_PREPARED)
        return 0

    try:
        out_apk = Path(args.out_apk).resolve() if args.out_apk else None
        result_path = driver.assemble(
            spec,
            build_type=args.build_type,
            out_apk=out_apk,
            clean_staging=bool(args.clean_staging),
            keystore_path=args.keystore or "",
            store_pass=args.store_pass or "",
            key_alias=args.key_alias or "",
            key_pass=args.key_pass or "",
        )
        catalog.update_game(rec.game_id, status=GameStatus.APK_BUILT)
        print(f"APK 构建完成：{result_path}")
        return 0
    except GradleBuildError as exc:
        catalog.update_game(rec.game_id, status=GameStatus.APK_PREPARED)
        print(f"提示：{exc}")
        return 1


def cmd_ps1_twilight(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id)
    unpacked = work_dir / "unpacked" / "cdb"
    out_dir = work_dir / "twilight"
    out_dir.mkdir(parents=True, exist_ok=True)

    chunk_idx = int(args.chunk)
    kfont_chunk = unpacked / "DAT" / "FONT" / "KFONT.CDB" / f"chunk_{chunk_idx:03d}.bin"
    if not kfont_chunk.is_file():
        raise SystemExit(f"错误：未找到字库子块 {kfont_chunk}，请先运行 `duskport extract {rec.game_id}`。")

    bank = load_kfont_chunk(kfont_chunk)
    sheet_png = export_sheet_png(bank, out_dir / f"kfont_{chunk_idx:03d}_sheet.png")
    print(f"已导出 KFONT 图谱：{sheet_png}（共 {len(bank.glyphs)} 字）")

    tbl_path = out_dir / f"kfont_{chunk_idx:03d}.tbl.json"
    entries = auto_recognize_kfont(bank)
    save_tbl_json(entries, tbl_path)
    hi_conf = sum(1 for e in entries if float(e["confidence"]) >= 0.70)
    avg_conf = sum(float(e["confidence"]) for e in entries) / max(1, len(entries))
    print(f"已完成本地点阵自动识别：{tbl_path}")
    print(f"  置信度统计：高置信度(>=0.70) {hi_conf}/{len(entries)} ({hi_conf*100/max(1,len(entries)):.1f}%)，平均={avg_conf:.3f}")

    # 默认映射探索篇序章剧本块（后续可通过 --script 覆盖）
    script_rel = args.script or "DAT/CAP0/K0LINK.CDB/chunk_013.bin"
    script_path = unpacked / Path(script_rel)
    if script_path.is_file():
        tbl_map = load_tbl_map(tbl_path)
        ir_lines = extract_twilight_ir(
            script_path,
            tbl_map,
            len(bank.glyphs),
            rel_label=Path(script_rel).stem,
            use_twilight_map=True,
        )
        ir_out = out_dir / f"cap{chunk_idx}_ir.jsonl"
        save_ir_jsonl(ir_out, ir_lines)
        preview_out = out_dir / f"cap{chunk_idx}_preview.txt"
        preview_lines = [
            f"[{ln.id}] ({ln.speaker or ln.kind}) {ln.src}"
            for ln in ir_lines
        ]
        preview_out.write_text("\n".join(preview_lines) + "\n", encoding="utf-8")
        print(f"已解码剧本 {script_rel}：{len(ir_lines)} 条 -> {ir_out}")
        print(f"可读日文剧本预览：{preview_out}")
    else:
        print(f"提示：未找到指定剧本块 {script_path}，已仅完成字库导出与识别。")
    return 0


def _find_default_source_disc(raw_dir: Path) -> Path | None:
    if not raw_dir.is_dir():
        return None
    candidates = [
        p
        for p in raw_dir.rglob("*")
        if p.is_file() and p.suffix.lower() in {".bin", ".iso"}
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_size)


def cmd_ps1_rebuild_iso(cfg: AppConfig, args: argparse.Namespace) -> int:
    catalog = GameCatalog(cfg.catalog_db_path)
    rec = _require_game(catalog, args.game_id)
    work_dir = cfg.game_work_dir(rec.game_id) / "ps1_rebuild"

    if args.source_disc:
        source_disc = Path(args.source_disc).resolve()
    else:
        source_disc = _find_default_source_disc(cfg.game_work_dir(rec.game_id) / "raw")
        if source_disc is None:
            raise SystemExit(
                f"错误：未在 {cfg.game_work_dir(rec.game_id) / 'raw'} 下找到 .bin/.iso 原版镜像，请使用 --source-disc 指定。"
            )

    overlay_dir = Path(args.overlay).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (cfg.dist_path / f"{rec.game_id}_zh")
    base_name = args.name or f"{rec.title}_zh"
    out_bin = out_dir / f"{base_name}.bin"
    out_cue = out_dir / f"{base_name}.cue"

    try:
        report = rebuild_ps1_disc(
            source_disc=source_disc,
            overlay_dir=overlay_dir,
            out_bin=out_bin,
            out_cue=out_cue,
            work_dir=work_dir,
            reuse_dump=bool(args.reuse_dump),
        )
    except PS1DiscRebuildError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1

    import json

    report_path = out_dir / "rebuild_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"PS1 光盘无损重建完成：{out_bin}")
    print(f"  CUE 清单：{out_cue} -> FILE \"{report['cue_file_ref']}\" BINARY")
    print(
        f"  镜像体积：{report['bin_size_bytes']:,} B | 扇区：{report['sector_size']}/{report['user_offset']} | "
        f"卷标：{report['volume_id']} | BOOT：{report['boot_id']} | 文件数：{report['file_count']}"
    )
    print(f"  License 保留：{'是' if report['has_license'] else '否'} | XML 文件类型分布：{report['xml_type_counts']}")
    for pf in report["patched_files"]:
        extra = ""
        if pf.get("cdb_valid"):
            extra = f" | CDB 槽位 {pf['valid_slots']}/{pf['slot_count']}"
        print(
            f"  已校验覆盖：{pf['disc_path']} | LBA={pf['lba']} | {pf['size_bytes']:,} B | "
            f"SHA-256={pf['sha256'][:12]}…{extra}"
        )
    print(f"  校验报告：{report_path}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="duskport",
        description="DuskPort：早期日本视觉小说合规入库、氦模型自研汉化与 Android APK 自主转译工具链",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="检查本机工具链与运行时底座就绪状态")
    p_doc.set_defaults(func=cmd_doctor)

    p_ing = sub.add_parser("ingest", help="本地游戏归档/目录入库或合规直链下载入库")
    p_ing.add_argument("target", help="本地目录、压缩包路径或 http/https 合法直链")
    p_ing.add_argument("--title", default=None, help="自定义游戏标题")
    p_ing.add_argument("--batch", action="store_true", help="批量扫描目录下全部压缩包与文件夹")
    p_ing.set_defaults(func=cmd_ingest)

    p_list = sub.add_parser("list", help="查看本地资产库中的游戏与进度状态")
    p_list.set_defaults(func=cmd_list)

    p_scan = sub.add_parser("scan", help="自动识别游戏引擎指纹")
    p_scan.add_argument("game_id")
    p_scan.set_defaults(func=cmd_scan)

    p_ext = sub.add_parser("extract", help="解包游戏并抽取统一剧本 DuskIR")
    p_ext.add_argument("game_id")
    p_ext.set_defaults(func=cmd_extract)

    p_tr = sub.add_parser("translate", help="调用氦模型/Ollama/Mock 执行自研翻译与 QA 质检")
    p_tr.add_argument("game_id")
    p_tr.add_argument("--provider", choices=["helium", "gemini", "openai", "ollama", "mock"], default=None)
    p_tr.add_argument("--glossary", default=None, help="术语表 YAML 路径")
    p_tr.add_argument("--limit", type=int, default=None, help="仅翻译前 N 条待译文本（适合试翻抽检）")
    p_tr.add_argument("--chunk-size", type=int, default=None)
    p_tr.set_defaults(func=cmd_translate)

    p_qa = sub.add_parser("qa", help="重新运行全量自动化质检")
    p_qa.add_argument("game_id")
    p_qa.set_defaults(func=cmd_qa)

    p_rev = sub.add_parser("review", help="导出或回导人工审校表格（CSV/JSON）")
    p_rev.add_argument("action", choices=["export", "import"])
    p_rev.add_argument("game_id")
    p_rev.add_argument("--file", required=True, help="审校 CSV 或 JSON 文件路径")
    p_rev.set_defaults(func=cmd_review)

    p_pack = sub.add_parser("pack", help="回写中文剧本、注入字体与人工修图并完成回封")
    p_pack.add_argument("game_id")
    p_pack.set_defaults(func=cmd_pack)

    p_apk = sub.add_parser("build-apk", help="按体积阈值执行双模式 APK 预备或真实构建")
    p_apk.add_argument("game_id")
    p_apk.add_argument("--mode", choices=["auto", "standalone", "external"], default="auto")
    p_apk.add_argument("--build-type", choices=["Debug", "Release"], default="Debug")
    p_apk.add_argument("--source-dir", default=None, help="自定义已回封游戏目录（如 dist/<game>_full_zh）")
    p_apk.add_argument("--app-id", default=None, help="覆盖 Android applicationId")
    p_apk.add_argument("--app-name", default=None, help="覆盖 Android 应用显示名称")
    p_apk.add_argument("--version-code", type=int, default=1, help="Android versionCode")
    p_apk.add_argument("--version-name", default="1.0.0", help="Android versionName")
    p_apk.add_argument("--out-apk", default=None, help="构建完成后输出 APK 的目标路径")
    p_apk.add_argument("--clean-staging", action="store_true", help="构建完成后清理 standalone/assets/game 临时目录")
    p_apk.add_argument("--ui-theme", choices=["twilight_human", "twilight_spike"], default="twilight_human", help="原作风格设置界面主题")
    p_apk.add_argument("--jp-source-bin", default=None, help="可选：原版日文 .bin 路径，自动生成并校验双语切换差分 jp_delta.dpd")
    p_apk.add_argument("--keystore", default=None, help="可选 Release 签名密钥库路径")
    p_apk.add_argument("--store-pass", default=None, help="密钥库密码")
    p_apk.add_argument("--key-alias", default=None, help="签名密钥别名")
    p_apk.add_argument("--key-pass", default=None, help="签名密钥密码")
    p_apk.add_argument("--prepare-only", action="store_true", help="仅生成资源与 Gradle 配置")
    p_apk.set_defaults(func=cmd_build_apk)

    p_tw = sub.add_parser("ps1-twilight", help="《黄昏症候群》KFONT 字库导出/识别与剧本解码")
    p_tw.add_argument("game_id")
    p_tw.add_argument("--chunk", type=int, default=0, help="KFONT.CDB 子块序号（默认 0=序章）")
    p_tw.add_argument("--script", default=None, help="相对 cdb/ 的剧本子块路径")
    p_tw.set_defaults(func=cmd_ps1_twilight)

    p_rb = sub.add_parser("ps1-rebuild-iso", help="基于 dumpsxiso + mkpsxiso 无损重建并校验 PS1 中文镜像")
    p_rb.add_argument("game_id")
    p_rb.add_argument("--overlay", required=True, help="补丁文件根目录（按光盘相对路径存放）")
    p_rb.add_argument("--out-dir", default=None, help="输出镜像目录（默认 dist/<game_id>_zh）")
    p_rb.add_argument("--name", default=None, help="输出文件主名（不含 .bin/.cue）")
    p_rb.add_argument("--source-disc", default=None, help="原版 .bin/.iso 镜像路径（默认自动在 raw/ 下查找）")
    p_rb.add_argument("--reuse-dump", action="store_true", help="复用已有的 dumpsxiso 解包基线与 disc_layout.xml")
    p_rb.set_defaults(func=cmd_ps1_rebuild_iso)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    cfg = load_config()
    return args.func(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
