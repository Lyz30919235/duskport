---
name: ps1-twilight-localization
description: >-
  Guides reverse engineering, static EXE FontEntry table synchronization,
  4-tier safe Chinese KFONT rebuilding (including 352B/512B CLUT and 14px
  drop-shadow glyphs), parallel script translation with QA, and lossless
  dumpsxiso/mkpsxiso disc rebuilding for PlayStation 1 Human Entertainment /
  Twilight Syndrome ADV games in DuskPort. Use when unpacking, comparing,
  translating, repacking, or verifying PS1 .bin/.cue images, .CDB archives,
  Human LZ chunks, FontEntry tables, or KFONT banks.
---

# PS1《黄昏症候群》系列逆向与全盘汉化工作流（v2）

本技能沉淀自 DuskPort 对《探索篇》（6 章 / 4,692 行）与《究明篇》（7 章 / 6,764 行）及《再会篇》结构探测的实证流程。推进 PS1 ADV 逆向、回迁、汉化或光盘重建时按下列步骤执行。

## 1. 先查架构与 EXE，再动数据（禁止猜测或强套旧参数）

1. 先做 ISO 根目录与主 EXE 只读探针，区分 Human 分章 EXE + `.CDB`（探索篇/究明篇）与 Spike 单 EXE 大包（再会篇：`TWILIGHT`/`SYNDROME`/`SAIKAI`/`LADY`），严禁跨代强套旧解析器。
2. 对 Human `.CDB` 游戏，反汇编全部 `CAP*.EXE` 核实四项硬约束：
   - **压缩指令集**：确认 Human LZ 边界（实证 88 核心指令：`0x00..0x7F` 字面量、`0x80..0xBF` RLE、`0xC0..0xDF` LZSS **上限 35B**、`0xE0..0xEF` Delta、`0xF0..0xFE` NOP、`0xFF` EOF），严禁发出超出解密器或已审计安全集的坏指令。
   - **槽位表与 RAM 缓冲上限**：提取 `KFONT` 字符串附近的 `slot_table`（探索篇 `(0,3,1,5,2,7)`；究明篇 `(2,3,0,5,6,4,7,0)`）及 `.text - 0x8001A200` 差值（预留至少 1 扇区安全余量，如 `52` 或 `53` 扇区）。
   - **静态 `FontEntry[N]` 指针表**：调用 `parse_exe_font_table()` 定位 `.data` 段活跃表（8 B/项：`ram_ptr, width`）及全代码段紧邻 `lui+addiu` 引用（探索篇 3 对：1 ptr + 2 width；究明篇 4 对：1 ptr + 3 width）；注意区分 0 引用死副本。**严禁只改 `KFONT.CDB` 不更新 EXE `FontEntry` 表**。
   - **CLUT 长度与前缀保留区**：确认 CLUT 为 32B 倍数（兼容 `352 B` / `512 B`）并原样保留；确认各正式槽位公共前缀边界与引擎硬编码标点分支（如究明篇 `0xBC/0xBD/0xBE`），中文字形统一分配在公共前缀之后（如 `>= 0xDC` / `>= 0x10E`）。
3. **文本安全边界分类**：
   - EXE 中紧邻 `BISLPS-*`/`bu00:` 的 Shift-JIS 串属 PS1 记忆卡 BIOS 标题，原样保留不盲改；
   - `.CDB` 中最大字形 ID 超出 EXE `FontEntry` 表项数或缺乏 `0x86xx` 结束码的文本块属废案块（如 `K6LINK/chunk_005.bin`），保持原样。

## 2. 精确字库识别与剧本批次抽取

1. 基于 `parse_exe_font_table()` 按真实 `script_id` 顺序导出每章字模，严禁用线性猜测偏移代替 `FontEntry` 表。
2. 构建已精校 128B 字模 `sha256 -> char` 缓存，调用 `recognize_kfont_with_cache()` 仅对未命中槽位做模板识别；对照 ASCII/PNG 切图核准公共前缀关键符号与低置信度（`< 0.78`）候选 `top3`。
3. 抽取全部正式剧本块（显式关闭不匹配的旧章汉字表），导出 `low_conf_hints` 与 `ctrls`，按 `150~170` 行/批拆分为 `batch_*_src.json`；继承前作 `glossary.yaml` 定稿人名、地名与角色口癖。

## 3. 并发精翻与强约束自检

1. 并发派发写权限子代理（每波 4~6 路、文件互不重叠），强制要求：
   - 严格对齐术语表与原生“角色名「”风格（不擅自补右引号）；
   - 结合上下文与 `low_conf_hints` 纠偏 OCR 形近错字（间隔号统一用 `·` U+00B7，禁用 `・` U+30FB）；
   - **控制符 `[nl]`/`[ctrl:XXXX]` 序列 100% 守恒**、零假名/零 `<XXX>`/零占位符、单行视觉宽度 `<= 18` 全角字；
   - 每份 `batch_*_zh.json` 必须通过批次校验脚本（退出码 `0`）。
2. 合并全盘后执行跨批人名/代号统一校订、特殊符号字体覆盖检查（确认无空白/缺字）及 DuskPort `TranslationQA`，确保 `errors=0, warnings=0`。

## 4. 4 层安全字库重建、`FontEntry` 同步与 `.CDB` 回封

1. 调用 `build_kfont_with_embedded_table(..., max_sectors=<章安全上限>)`（内置 4 层自适应策略，不改 `>= prefix_slot_count` 偏移）：
   - `aa_full_prefix` → `crisp_full_prefix` → `crisp_dedup_kana`（未用假名在 `FontEntry` 中复指空白字模实现 0B 冗余）→ `drop_shadow_dedup_kana`（`render_cjk_glyph_4bpp_drop_shadow`：1-bit 14px 白字 `0` + 右/下 1px 黑投影 `6` + 透明背景 `4`，居中严格用 `max(0, (15 - tw)//2 - bbox[0])`）。
   - 若仍超限，收敛单次低频同义字并重跑全量 QA 直至达标。
2. 调用 `patch_exe_font_table()` 同步对应 `CAP*.EXE`（`new_count <= orig` 原地覆写；否则 4B 对齐尾嵌于 `KFONT` 末尾并仅改紧邻 `lui+addiu` 引用——探索篇 3 对 / 究明篇 4 对，正确处理 MIPS 低 16 位有符号进位）。
3. 断言全部重压 `KFONT` 与剧本块 **`>= 0xE0`（除 `0xFF` 外）坏指令数为 `0`**；用 `read_font_table_at_refs()` 验证每个字形指针解压为 128B；对全部重编剧本块执行往返解码并断言与译文 `dst` **100% 逐字相等**。
4. 按 `cdb_manifest.json`（`CDBArchive.pack_from_manifest`）严格槽位对齐回封全部修改的 `.CDB`。

## 5. 无损光盘重打包与最终 `.bin` 联合端到端审计

1. 严禁手写扁平 XML 打包含音视频的 PS1 镜像。统一使用：
   ```powershell
   .\.venv\Scripts\duskport.exe ps1-rebuild-iso "<game_id>" --overlay "<patch_dir>" --out-dir "<out_dir>" --name "<disc_name>"
   ```
2. **最终 `.bin` 联合端到端审计**（必须直接从最终 `.bin` 读取，而非仅查中间补丁）：
   - 文件总数、`volume_id`、`BOOT`（`SYSTEM.CNF`）、`<license>` 及全部 `mixed` 音视频属性完整保留；
   - `.cue` 首行 `FILE "<bin_name>" BINARY` 与实际 `.bin` 文件名 100% 一致；
   - 镜内所有覆写 `.CDB` 与 `CAP*.EXE` 字节长度及 SHA-256 与补丁文件 100% 一致；
   - **同时从最终 `.bin` 解出全部覆写 `CAP*.EXE`、`KFONT.CDB` 与剧本块**：验证扇区均 `<=` 实测 RAM 安全上限、`0` 坏指令、`read_font_table_at_refs()` 全部指针合法解压 128B、全盘台词往返解码 **100% 逐字相等**。
3. 报告结论时必须严格区分“结构/字节/指针表/往返解码校验通过”与“PS1 模拟器/真机人眼验收尚未执行”。
