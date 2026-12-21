# DECISIONS.md — 已确认决策记录

> 本文档是项目已确认架构、合规与技术决策的**单一权威来源**。涉及相关选择时读取；仅在决策被正式确认或替代时更新，不将待确认建议写成已决定。

## 决策总表

| 编号 | 状态 | 决策主题 | 日期 |
| :--- | :--- | :--- | :--- |
| D-001 | 已确认 | 工具链核心自研 + 混合可控 Android 运行时 | 2026-12-20 |
| D-002 | 已确认 | 严守合规下载边界，拒绝绕过网盘限速与代寻商业镜像 | 2026-12-20 |
| D-003 | 已确认 | 翻译采用自研提示词/管线 + 氦模型（CLI 与 Antigravity 内置双通道） | 2026-12-20 |
| D-004 | 已确认 | PC 视觉小说首期插件化双主力引擎（Kirikiri2 / NScripter） | 2026-12-20 |
| D-005 | 已确认 | Android 双模式自动打包（阈值默认 1.5 GB） | 2026-12-20 |
| D-006 | 已确认 | 汉化深度范围（剧本 + 系统菜单 + 开源中文字体 + UI 人工替换位） | 2026-12-20 |
| D-007 | 已确认 | 针对真实样本新增 PS1 汉化与安卓封装体系 | 2026-12-20 |
| D-008 | 已替代（见 D-010） | 《探索篇》采用 `KFONT` 槽位扩展方案（已回迁升级为静态 `FontEntry` 表同步，R-009 已闭环） | 2026-12-21 |
| D-009 | 已确认 | 每次改动提交 Git 并推送至 GitHub 公共仓库（排除版权资源与秘密） | 2026-12-20 |
| D-010 | 已确认 | 《探索篇》与《究明篇》统一采用 `exe_font_table` 静态指针表同步 + 4 层安全字库压缩（含 14px 黑影点阵） | 2026-12-21 |

## 决策明细

### D-001：工具链核心自研 + 混合可控 Android 运行时
- **内容**：自研解包、封包、码表、提示词与质检、字库重建和打包编排工程；运行时底座从开源 C++ 项目（`krkrsdl2`、`ONScripter-Jh`、`pcsx_rearmed` + 开源 HLE BIOS）源码级可审计编译。
- **理由**：兼顾自主可控性与老引擎复杂演出特效兼容性，避免从零重写全部原生渲染器或依赖黑盒套壳。
- **影响范围**：`src/duskport/`、`android-shell/`、`.github/workflows/build-android-runtimes.yml`。

### D-002：合规下载与版权边界
- **内容**：不搜索、编写或集成任何绕过百度网盘付费限速的破解工具；不代寻或下载受版权保护的商业游戏镜像（如《夕闇通り探検隊》）；下载器仅支持合法直链的 `aria2` 或内置 `httpx` Range 断点续传。
- **理由**：严守法律、平台与账号安全红线。
- **影响范围**：`src/duskport/ingest/downloader.py`、`AGENTS.md`、`.gitignore`。

### D-003：翻译架构（自研管线 + 氦模型）
- **内容**：自研提示词、占位符保护、动态术语/人设注入、自动 QA 与审校锁定机制；支持通过 `.env` 在独立 CLI 调用氦模型/Ollama，或在 Antigravity 会话内直接调度内置氦模型（`Gemini Helium (High)`）并行精翻，无需外部 API Key。
- **理由**：保证控制符零损坏、角色口癖统一且无需依赖黑盒机翻成品。
- **影响范围**：`configs/prompts/`、`src/duskport/translate/`。

### D-004：PC 视觉小说双主力引擎与可扩展架构
- **内容**：首期以插件化 `EngineAdapter` 架构完整打通 Kirikiri2/KAG3 与 NScripter/ONScripter-Jh，并预留 `TranspileAdapter` 供异构老引擎扩展。
- **理由**：覆盖最经典日系视觉小说生态并保留横向扩展能力。
- **影响范围**：`src/duskport/engines/`。

### D-005：Android 双模式交付（默认阈值 1.5 GB）
- **内容**：资源体积 `<= 1536 MB` 默认路由至 `standalone`（一游一包独立 APK）；`> 1536 MB` 自动路由至 `external`（轻壳启动器 APK + 带 `manifest.sha256.json` 校验清单的分离数据包）。
- **理由**：兼顾中小体积作品开箱即玩体验与大体量全语音/光盘镜像在 Android 11+ 上的安装兼容性。
- **影响范围**：`configs/default.toml`、`src/duskport/android/`、`android-shell/`。

### D-006：汉化深度策略
- **内容**：覆盖完整剧情文本、系统菜单与开源中文字体嵌入；UI 按钮图片自动扫描归档并预留 `ui_override/` 人工替换位，不做劣质自动擦除 P 图。
- **理由**：在文字汉化完整性与美术质量间取得平衡。
- **影响范围**：`src/duskport/assets/`。

### D-007：新增 PS1 汉化与安卓封装体系
- **内容**：经只读二进制核查，工作区三部《黄昏症候群》实为 PS1 光盘镜像，故在 DuskPort 新增纯 Python PS1 核心引擎（ISO9660/Mode2、`.CDB`、`TIM`、Human LZ/RLE、`KFONT`）及 Android `ps1` Flavor。
- **理由**：原版横版探索、演出与音画逻辑保留最完整，避免转译丢失核心玩法。
- **影响范围**：`src/duskport/engines/ps1/`、`src/duskport/android/`、`android-shell/`。

### D-008：《探索篇》免改 EXE 中文字库槽位扩展策略
- **内容**：完整保留原版 `KFONT/chunk_000.bin` 前 `0x10E`（270 个）系统与基础字形，全部简体中文追加在 `>= 0x10E`，回写剧本采用 `script_id = kfont_id - 2`（即 `>= 0x10C`）。
- **理由**：契合游戏原生汉字线性索引逻辑，零修改 PS-X EXE 指令即可原生渲染简体中文，降低崩溃风险。
- **影响范围**：`src/duskport/engines/ps1/twilight_script.py`、`kfont.py`。

### D-009：Git 与 GitHub 公共仓库版本同步
- **内容**：每次实质性改动提交本地 Git 并同步推送至 GitHub 公共仓库；所有版权游戏镜像、归档、`workspace/`、`dist/` 与 `.env` 严格排除。
- **理由**：留存可审计、可回滚的公开工具链版本历史，同时守住版权与秘密安全底线。
- **影响范围**：`.gitignore`、`AGENTS.md`、`docs/context/RUNBOOK.md`。

### D-010：《探索篇》与《究明篇》静态 `FontEntry` 指针表同步 + 4 层安全字库压缩
- **内容**：经 MIPS 反汇编实证，《探索篇》6 个章节 EXE（`CAP0`~`CAP4`/`CAPX`，各含 3 对紧邻 `lui+addiu`：1 ptr + 2 width，`prefix_slot_count=0x10C`）与《究明篇》7 个章节 EXE（`CAP5`~`CAP9`/`CAPA`/`CAPH`，各含 4 对紧邻 `lui+addiu`：1 ptr + 3 width，`prefix_slot_count=0xDC`）均直接查 `.data` 段静态 `FontEntry[N]` 表（8 B/项：`ram_ptr, width`）渲染字形。因此双作统一采用 `exe_font_table.py`，在 `new_count > orig_entries` 时将新表 4 字节对齐尾嵌于 `KFONT` 压缩流末尾并仅修改上述紧邻 `lui+addiu` 指令；字库压缩内置 4 层自适应策略（`aa_full_prefix` → `crisp_full_prefix` → `crisp_dedup_kana` → `drop_shadow_dedup_kana`），严守各章实测 RAM 安全上限（52/53 扇区）与 `0` 坏指令；`PROG.EXE` 内 PS1 记忆卡 BIOS Shift-JIS 标题保持原样不盲改。
- **理由**：实证表明不更新 `FontEntry` 表无法在重压后正确定位中文字形；尾嵌表 + 14px 黑影点阵方案实现零删字、零降字号、零崩溃隐患的双作全盘（4,692 + 6,764 行）镜像构建。
- **影响范围**：`src/duskport/engines/ps1/exe_font_table.py`、`kfont.py`、`twilight_script.py`、`docs/context/PS1_TRILOGY_ANALYSIS.md`。

## 开放建议与待确认项（非已确认决定）

- **《再会篇》独立容器适配**：已初步确认《再会篇》更换为 Spike 新架构（`TWILIGHT`/`SYNDROME`/`SAIKAI`/`LADY`），待后续独立逆向解包器与 `MSG_OFS_DATA`/`FONT_SJIS` 方案。
