# PS1_TRILOGY_ANALYSIS.md — 《黄昏症候群》三部曲逆向对比与复用性报告

> 核验日期：`2026-12-20`（对象：本地三张 PS1 镜像之只读二进制结构、MIPS 反汇编与容器头实证分析；所有路径均为项目内相对路径，不含商业资源或私有路径）。

## 一、三部曲底层架构总览

| 维度 | 《探索篇》(`SLPS_001.02`) | 《究明篇》(`SLPS_004.05`) | 《再会篇》(`SLPS_028.50`) |
| :--- | :--- | :--- | :--- |
| **卷标 / 文件数** | `TWILIGHTSYNDROME` / 101 文件 | `TWILIGHTSYNDROME2` / 126 文件 | 空卷标 / 6 文件 |
| **开发架构** | Human 分章 EXE + `.CDB` | Human 分章 EXE + `.CDB`（高度同源） | Spike 全新单 EXE + 4 大无扩展名包 |
| **执行文件** | `CAP0`~`CAP4`、`CAPX` 等 | `CAP5`~`CAP9`、`CAPA`、`CAPH`、`PROG`、`DAIKICHI`/`KYOU`/`LAST` | 单一 `SLPS_028.50`（`514,048 B`、`text=0x80010000`） |
| **压缩算法** | Human LZ/RLE（88 指令，`MAX_LZ=35`） | **与《探索篇》0 差异（88/88 指令完全一致）** | 疑似自定义 `(decomp_size, comp_size)` 压缩流（待后续独立逆向） |
| **字库容器** | `DAT/FONT/KFONT.CDB`（8 槽位） | `DAT/FONT/KFONT.CDB`（8 槽位） | 未见 `.CDB`；`SLPS_028.50` 内含 `FONT_DATA`、`FONT_SJIS`、`MSG_DATA`、`MSG_OFS_DATA` 标识 |
| **KFONT CLUT 长度** | `512 B`（16 条调色板） | 正式槽位 `0,2,3,4,5,6,7` 为 **`352 B`**（11 条调色板）；仅 `slot 1` 为 `512 B` | 非 KFONT |
| **KFONT 公共前缀** | 前 `0x10C`（268）槽位一致 | 前 `0xDD`（221）槽位一致，自 `0xDD` 起分叉 | — |
| **字形索引机制** | **实证**：6 个 `CAP*.EXE` 静态硬编码 `FontEntry[N]` 表（各 3 对 `lui+addiu`：1 ptr + 2 width，已同步闭环 R-009） | **实证**：7 个 `CAP*.EXE` 静态硬编码 `FontEntry[N]` 表（各 4 对 `lui+addiu`：1 ptr + 3 width） | 疑似 Shift-JIS/偏移表消息系统（待拆解 `TWILIGHT`/`SYNDROME`） |
| **音视频** | 50 个 `mixed`（`.STR` + `XAPACK*.BIN`） | 68 个 `XAPACK*.BIN` + 4 个 `.STR` | `LADY`（495 MB，raw `submode=0x64` CD-XA 音视频流） |
| **工具链复用结论** | 核心模块源头 | **100% 复用** Human LZ / `.CDB` / `disc_rebuild.py`；适配 `352 B` CLUT + `exe_font_table.py` | **不可直接复用**，需后续独立开发 Spike 容器解包器 |

## 二、《究明篇》章节 EXE、KFONT 槽位与 RAM 硬上限实证

全部 7 个章节 EXE 共用同一张槽位表：`slot_table = (2, 3, 0, 5, 6, 4, 7, 0)`（`slot 1` 未出现在正式槽位表中），且均通过 `0x8003ffc4` 同源 `.CDB` 加载器动态按 `.CDB` 第 0 扇区的 `(sector_offset, sector_count)` 读取至固定 RAM 地址 `0x8001A200`。

| 章节 EXE | `KFONT` 槽位 | `.text` 起始 | RAM 间隙 | 硬上限 / 安全上限 | 活跃 `FontEntry` 表 VA | 表项数 | 引用指令（1 ptr + 3 width） | 正式剧本块 |
| :--- | :-: | :---: | ---: | :---: | :---: | ---: | :--- | :--- |
| `CAP5.EXE` | 2 | `0x80035000` | `110,080 B` | `53 / 52` 扇区 | `0x800959d4` | 798 | `0x8003c050` / `0x8003a564, b658, b95c` | `W5LINK/chunk_000,001` |
| `CAP6.EXE` | 3 | `0x80035000` | `110,080 B` | `53 / 52` 扇区 | `0x80092be8` | 802 | `0x8003bd64` / `0x8003a278, b36c, b670` | `W6LINK/chunk_000,001` |
| `CAP7.EXE` | 0 | `0x80035500` | `111,360 B` | `54 / 53` 扇区 | `0x80092a14` | 531 | `0x8003b204` / `0x80039718, a80c, ab10` | `H7LINK/chunk_001`、`CAP7/YHLINK/chunk_001` |
| `CAP8.EXE` | 5 | `0x80035000` | `110,080 B` | `53 / 52` 扇区 | `0x800998a0` | 780 | `0x8003acf0` / `0x80039204, a2f8, a5fc` | `K8LINK/chunk_008,009` |
| `CAP9.EXE` | 6 | `0x80035000` | `110,080 B` | `53 / 52` 扇区 | `0x8009062c` | 759 | `0x8003a6c8` / `0x80038bdc, 9cd0, 9fd4` | `K9LINK/chunk_008,009` |
| `CAPA.EXE` | 4 | `0x80035300` | `110,848 B` | `54 / 53` 扇区 | `0x800926fc` | 756 | `0x8003ad40` / `0x80039254, a348, a64c` | `KALINK/chunk_008,009` |
| `CAPH.EXE` | 7 | `0x80035500` | `111,360 B` | `54 / 53` 扇区 | `0x80083938` | 378 | `0x8003ac40` / `0x80039154, a248, a54c` | `CAPH/YHLINK/chunk_001` |

> **关键发现（已验证 798/798）**：
> - `CAP5.EXE @ 0x800959d4` 表中每项的 `ram_ptr` 均精确等于 `0x8001A200 + KFONT/chunk_002.bin` 对应压缩段的字节偏移（`798/798` 命中）；
> - 每个 EXE 内另有 2 份完全相同的 `FontEntry` 编译单元副本，经全代码段 `lui+addiu` 扫描确认均为 0 引用死副本；
> - `CAP5.EXE @ 0x8003ad38` 对 `script_id` 使用 `andi 0x0FFF` 掩码（理论最大 `4095` 槽位），并对 `0xBC/0xBD/0xBE` 做特殊标点替换，因此中文字形统一自 `script_id >= 0x0DC` 起分配；
> - 当新表项数 `> orig_entries` 时，可安全将新 `FontEntry` 表 4 字节对齐追加至 `KFONT` 尾部并仅修改上述 4 对 `lui+addiu` 指令（`exe_font_table.py` 模式 B），同时确保 `KFONT 压缩流 + 尾嵌表` 总扇区数严格 `<=` 各章安全上限。

## 三、《究明篇》EXE 字符串、边缘文件与纯图片 UI 审计

- **A 类（实证安全可补丁 EXE 内屏幕文本）**：0 条（`CAP5`~`CAPH`、`DAIKICHI`/`KYOU`/`LAST`、`SLPS_004.05` 均为 0 条 Shift-JIS 文本）。
- **B 类（严禁盲改受限串）**：仅 `PROG.EXE` 含 4 组 × 8 条 = 32 条 `64 B` 定长 Shift-JIS 字符串，紧邻 `BISLPS-00102TWILIGHT` / `BISLPS-00405TWILIGHT` 与 `bu00:`，属 PS1 记忆卡 BIOS 存档标题（原样保留）。
- **C 类（纯图片 UI / 边缘模块）**：根目录及子目录共 4 个直出 `.TIM` 文件（`DAT/FONT1.TIM` 与 `DAT/SINKOU/ICON1..3.TIM`，清单已导出至本地工作区 `ui_tim_audit.json`）；`DAT/CAP6/K6LINK.CDB/chunk_005.bin` 最大字形 ID 为 `0x359`（超出 `CAP6` 表项数 `802`）且几乎无结束控制符 `0x86xx`，确认为旧版废弃测试块，保持原样不改写；`DAIKICHI`/`KYOU`/`LAST.EXE` 仅含 Sony PSY-Q 标准库与结局过场控制，无独立脚本文本。

## 四、《再会篇》容器初步逆向结论

- **`SLPS_028.50`**（`514,048 B`、`text=0x80010000`）：引用 `\LADY.;1`、`\SYNDROME.;1`、`\TWILIGHT.;1`、`\SAIKAI.;1` 四个无扩展名文件，并含 `FONT_DATA`、`FONT_SJIS`、`MSG_DATA`、`MSG_OFS_DATA`、`PACK_TIM`、`COMP_TIM`、`STREAM_RING_BUFFER` 等运行时标签；内存卡标识为 `BISLPS-02850TWILIGHT`。
- **`TWILIGHT`**（`57,186,304 B`，`27,923` 扇区）：开头 8 字节 `20 e2 01 00 dd 8f 00 00` 为典型小端 `(decomp_size=0x1e220, comp_size=0x8fdd)` 压缩块头，疑为主资源/剧本包。
- **`SYNDROME`**（`45,598,720 B`，`22,265` 扇区）：首扇区全零，偏移 `2048 B` 起出现非零数据，疑为扇区索引/语音或图形资源包。
- **`SAIKAI`**（`262,144 B`，`128` 扇区）：头部为条目计数 `7` + 字符串表（`PHOTO_POINT`/`PHOTO%d`/`THUMBNAIL`/`COMP_TIM`/`DECODE_WORK`/`CHR_TEX`/`CHR_MDL`），疑为摄影/图鉴模块内存布局描述符与缩略图数据。
- **`LADY`**（`495,194,112 B`，`241,794` 扇区）：原始 2352 字节扇区子模式 `0x64`（CD-XA ADPCM 音频/流媒体特征），对应全语音与过场流。

## 五、《究明篇》全盘构建与最终 `.bin` 端到端审计实证（`2026-12-21`）

已完成《究明篇》全部 **7 章 / 13 个正式剧本块 / 6,764 行**简体中文精翻、零误差 QA（`TranslationQA` `errors=0, warnings=0`，控制符 100% 守恒、零假名/U+30FB 残留、单行视觉宽度 `<= 18`），并通过四层自适应安全压缩（`aa_full_prefix` → `crisp_full_prefix` → `crisp_dedup_kana` → `drop_shadow_dedup_kana`，1-bit 14px 锐利白字 + 右/下 1px 黑投影）在不删减任何一行译文的前提下全数压入各章 RAM 安全上限：

| 章节 EXE | `KFONT` 槽位 | 压缩模式 | 独立字符 | 表项数（新/原） | 扇区（实测/上限） | 坏指令 | 尾嵌表 VA | 校验行数 |
| :--- | :-: | :--- | ---: | :---: | :---: | :-: | :---: | ---: |
| `CAP5.EXE` | 2 | `crisp_dedup_kana` | 930 | `1150 / 798` | `49 / 52` | 0 | `0x8003031c` | `1,013` EXACT |
| `CAP6.EXE` | 3 | `drop_shadow_dedup_kana` | 1,133 | `1353 / 802` | `51 / 52` | 0 | `0x80030d84` | `1,602` EXACT |
| `CAP7.EXE` | 0 | `aa_full_prefix` | 681 | `901 / 531` | `47 / 53` | 0 | `0x8002f6b8` | `605` EXACT |
| `CAP8.EXE` | 5 | `drop_shadow_dedup_kana` | 1,140 | `1360 / 780` | `51 / 52` | 0 | `0x80030ac4` | `1,424` EXACT |
| `CAP9.EXE` | 6 | `crisp_dedup_kana` | 912 | `1132 / 759` | `48 / 52` | 0 | `0x8002fc7c` | `949` EXACT |
| `CAPA.EXE` | 4 | `drop_shadow_dedup_kana` | 1,074 | `1294 / 756` | `48 / 53` | 0 | `0x8002f8e4` | `1,027` EXACT |
| `CAPH.EXE` | 7 | `aa_full_prefix` | 390 | `610 / 378` | `31 / 53` | 0 | `0x80028468` | `144` EXACT |

- 最终无损镜像：`dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,413,856 B`，126 文件，保留 `<license>` 与 72 个 `mixed` 音视频/XA 文件）；
- 直接从最终 `.bin` 核验：`.cue` 首行匹配、16 个覆写文件（7 `CAP*.EXE` + 9 `.CDB`）字节与 SHA-256 100% 一致、全部 `FontEntry` 指针经 `lui+addiu` 反汇编验证指向合法 128B 字模、全盘 **6,764/6,764 行**反向解码 100% 逐字相等。
- **未完成项**：PS1 模拟器/真机人眼字效、黑影清晰度与流程验收尚未执行。

## 六、《探索篇》`FontEntry` 回迁构建与最终 `.bin` 端到端审计实证（`2026-12-21`）

经全代码段 MIPS 反汇编扫描确认，《探索篇》15 个 EXE 中仅 6 个章节 EXE（`CAP0`~`CAP4`/`CAPX`）引用 `KFONT`（`PROG.EXE`、`M*.EXE`、`SLPS_001.02` 均无引用），且各含**恰好 3 对紧邻 `lui+addiu` 引用**（1 处 `ptr` + 2 处 `width`，0 处死表引用，`script_id` 掩码为 `andi 0xFFFF`）。6 章公共前缀为 `0x000..0x10B`（`prefix_slot_count=0x10C`，保留非假名区 `0x00, 0x80..0x97, 0xBB..0x10B`）。已通过 `exe_font_table.py` 模式 B 尾嵌同步 + 4 层安全压缩无损重建全盘镜像，彻底闭环 [RISKS.md](RISKS.md) R-009：

| 章节 EXE | `KFONT` 槽位 | 压缩模式 | 独立字符 | 原表 VA | 表项数（新/原） | 扇区（实测/上限） | 坏指令 | 尾嵌表 VA | 引用校验 | 校验行数 |
| :--- | :-: | :--- | ---: | :---: | :---: | :---: | :-: | :---: | :---: | ---: |
| `CAP0.EXE` | 0 | `aa_full_prefix` | 584 | `0x80093b34` | `852 / 548` | `43 / 52` | 0 | `0x8002dd68` | `3/3` OK | `311` EXACT |
| `CAP1.EXE` | 3 | `drop_shadow_dedup_kana` | 978 | `0x80090ae8` | `1246 / 870` | `46 / 52` | 0 | `0x8002e938` | `3/3` OK | `828` EXACT |
| `CAP2.EXE` | 1 | `drop_shadow_dedup_kana` | 1,068 | `0x8008c820` | `1336 / 865` | `50 / 52` | 0 | `0x800306c4` | `3/3` OK | `922` EXACT |
| `CAP3.EXE` | 5 | `crisp_dedup_kana` | 890 | `0x80091f2c` | `1158 / 783` | `49 / 52` | 0 | `0x80030368` | `3/3` OK | `1,078` EXACT |
| `CAP4.EXE` | 2 | `crisp_dedup_kana` | 955 | `0x80090bbc` | `1223 / 857` | `52 / 52` | 0 | `0x80031ba0` | `3/3` OK | `1,306` EXACT |
| `CAPX.EXE` | 7 | `aa_full_prefix` | 429 | `0x80083b48` | `697 / 566` | `35 / 52` | 0 | `0x8002a0c0` | `3/3` OK | `247` EXACT |

- 最终无损镜像：`dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,559,392 B`，101 文件，保留 `<license>` 与 50 个 `mixed` 音视频/XA 文件）；
- 直接从最终 `.bin` 核验：`.cue` 首行匹配、13 个覆写文件（6 `CAP*.EXE` + 7 `.CDB`）字节与 SHA-256 100% 一致、`KFONT.CDB` 未改槽位 `4, 6` 与原盘 SHA-256 100% 一致、6/6 EXE 全部 `FontEntry` 指针经 `lui+addiu` 反汇编验证指向合法 128B 字模（`0` 空白中文字模）、全盘 **4,692/4,692 行**反向解码 100% 逐字相等。
- **未完成项**：PS1 模拟器/真机人眼字效、黑影清晰度与流程验收尚未执行。

## 七、后续建议

1. 在 PS1 模拟器（DuckStation / RetroArch）中加载《探索篇》与《究明篇》完整中文镜像做实机验收。
2. 《再会篇》需在后续独立迭代中针对 `SLPS_028.50` 逆向 `TWILIGHT` 压缩算法与 `MSG_OFS_DATA`/`FONT_SJIS` 机制，不可强套 Human LZ / `.CDB` 解析器。
