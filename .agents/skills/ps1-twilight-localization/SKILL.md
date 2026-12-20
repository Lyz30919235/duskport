---
name: ps1-twilight-localization
description: >-
  Guides reverse engineering, safe Chinese KFONT rebuilding, parallel script
  translation with QA, and lossless dumpsxiso/mkpsxiso disc rebuilding for
  PlayStation 1 Human Entertainment / Twilight Syndrome ADV games in DuskPort.
  Use when unpacking, comparing, translating, repacking, or verifying PS1
  .bin/.cue images, .CDB archives, Human LZ chunks, or KFONT banks.
---

# PS1《黄昏症候群》系列逆向与全盘汉化工作流

本技能沉淀自 DuskPort 对《黄昏症候群 探索篇》全盘 6 章 / 4,692 行的实证流程。推进《究明篇》《再会篇》或同类 PS1 ADV 汉化时按下列步骤执行。

## 1. 先查 EXE，再动数据（禁止凭猜测套用参数）

1. 使用 `duskport ingest` / `scan` / `extract` 解包原盘与全部 `.CDB`。
2. 反汇编目标游戏 `CAP*.EXE` / 主执行文件，核实两项硬约束：
   - **压缩指令集**：确认 Human LZ 控制字节边界（《探索篇》实证：`0x00..0x7F` 字面量、`0x80..0xBF` RLE、`0xC0..0xDF` LZSS **上限 35 字节**、`0xE0..0xEF` Delta 步进填充、`0xF0..0xFE` NOP、`0xFF` EOF）。严禁发出超出解密器范围的压缩指令。
   - **字库映射与 RAM 缓冲上限**：查找 `KFONT` 字符串引用附近的槽位表（《探索篇》为 `(0, 3, 1, 5, 2, 7)`）及目标内存地址与 `.text` 起始地址之差（《探索篇》`0x80035000 - 0x8001a200 = 53` 扇区，故须以 `<= 52` 扇区作为硬上限）。
3. 检查各正式 `KFONT` 槽位前 `0x10E`（270）个基础字模是否字节完全一致，确认 `script_id` 与 `kfont_slot` 的偏移关系（《探索篇》为 `script_id = kfont_slot - 2`）。

## 2. 字库复用识别与剧本批次抽取

1. 将已人工精校的 128B 字模构建 `sha256 -> char` 精确缓存，调用 `recognize_kfont_with_cache()` 仅对未命中槽位执行模板识别。
2. 抽取剧本时显式关闭不匹配的旧章汉字表（如 `use_cap0_kanji=False`），同时导出 `low_conf_hints`（置信度 `< 0.78` 的 `top3` 候选）与 `ctrls`（`[nl]` / `[ctrl:XXXX]` 序列）。
3. 跨章拆分为约 `150~170` 行/批的 `*_src.json`，并统一更新项目 `glossary.yaml` 中的角色译名、称谓与口径。

## 3. 并发精翻与强约束自检

1. 并发派发写权限子代理（建议每波 4~6 路、文件互不重叠），强制要求：
   - 对照 `glossary.yaml` 统一译名，保留原生“角色名「”对话格式（不擅自补写末尾右引号）；
   - 结合上下文与 `low_conf_hints` 纠偏 OCR 形近错字（注意间隔号统一用 `·` U+00B7，避免 `・` U+30FB 触发假名检查）；
   - **控制符序列 100% 守恒**、零假名/零 `<XXX>`/零占位符残留、单行视觉宽度 `<= 18` 全角字；
   - 每份 `*_zh.json` 必须通过批次校验脚本（退出码 `0`）。
2. 全部批次合并后，统一复核跨批易混人名，运行 `TranslationQA`（已修复 `[nl]` 换行测宽误报）与全量控制符序列比对，确保零 `error`、零假名残留、零控制符失配。

## 4. 安全字库重建与 `.CDB` 回封

1. 使用 `rebuild_kfont_chinese_safe(..., max_sectors=52)` 重建每章中文字库：
   - 默认按 `aa_full_prefix` → `crisp_full_prefix`（3 色锐利点阵）→ `crisp_trimmed_kana`（保留光标/空格/数字/标点）三层自动压入 `<= 52` 扇区；若仍超限，收敛仅出现 1 次的罕见字后复跑 QA。
2. 扫描每个重压后的字库与剧本块，断言 **`>= 0xE0`（除 `0xFF` 外）非法指令数为 `0`**。
3. 执行**无损往返反向解码核验**：将重编后的中文 `chunk_*.bin` 重新解压并反转解码，断言全部台词与译文 `dst` **100% 逐字相等**。
4. 按 `cdb_manifest.json` 严格槽位对齐回封全部修改的 `.CDB` 文件。

## 5. 无损光盘重打包与最终镜像端到端审计

1. 严禁使用手写扁平 XML 打包含音视频的 PS1 镜像。统一使用：
   ```powershell
   .\.venv\Scripts\duskport.exe ps1-rebuild-iso "<game_id>" --overlay "<patch_dir>" --out-dir "<out_dir>" --name "<disc_name>"
   ```
   （内部自动执行 `dumpsxiso` 保留 `<license>` 与 `mixed` 属性、XML 精确覆写、ASCII 暂存中转规避 Windows 中文路径问题、`mkpsxiso` 打包、`.cue` 规范化与 `PS1DiscImage` 校验。）
2. **最终 `.bin` 端到端审计清单**（必须直接从最终输出的 `.bin` 镜像读取，而非仅查中间补丁）：
   - 文件总数、`volume_id`、`BOOT`（`SYSTEM.CNF`）、`<license>` 及全部 `mixed` 音视频类型完整保留；
   - `.cue` 首行 `FILE "<bin_name>" BINARY` 与实际 `.bin` 文件名完全一致；
   - 镜内所有覆写 `.CDB` 的字节长度与 SHA-256 与补丁文件 100% 一致；
   - 从镜内解出所有修改的 `KFONT` 槽位（确认均 `<= 52` 扇区且 `0` 坏指令）与全部剧本块，完成往返解码 100% 一致校验。
3. 报告结果时必须明确区分“结构/字节/往返解码校验通过”与“PS1 模拟器/真机人眼字效验收待执行”。
