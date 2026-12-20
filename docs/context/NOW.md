# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-20`（对象：DuskPort v0.1.0 工具链、基础文档与本地《黄昏症候群》实盘工作区）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化（当前已完成《探索篇》**全盘 6 章 / 10 个剧本块 / 4,692 行**汉化与完整中文 PS1 镜像构建）及后续模拟器实机与 Android APK 验证。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-20`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 32 项测试全部通过；已修复 `TranslationQA` 多行 `[nl]` 行宽误报（R-006） |
| PS1 核心逆向引擎与无损光盘重建链（ISO9660/Mode2、`.CDB`、Human LZ/RLE 完整指令集、`TIM`、`KFONT` 16×16 4bpp、剧本重编、`dumpsxiso`+`mkpsxiso`） | 代码完成 + 测试通过 + 实盘验证 | 按 `CAP0.EXE @ 0x80076820` MIPS 汇编实证补齐 `0xE0..0xEF` Delta 步进填充与 `0xF0..0xFE` NOP，修正 `_MAX_LZ=35`（清除序章旧字库 33 个 `>=0xE0` 坏指令），实现 52 扇区 RAM 安全字库构建器；`tests/test_ps1*.py` 与 `tests/test_twilight_ps1.py` 全通 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`（置信度 0.95）：探索篇 `SLPS_001.02`、究明篇 `SLPS_004.05`、再会篇 `SLPS_028.50`（仅本地 `workspace/`，不入仓库） |
| 《黄昏症候群探索篇》全盘与 25 个 `.CDB` 解包 | 本地执行验证 | 101 个文件全部解出，25/25 个 `.CDB` 无错解包；由 6 个 `CAP*.EXE` 实证 `slot_table=(0,3,1,5,2,7)` 及 `KFONT` RAM 缓冲上限 `53` 扇区（`0x8001a200..0x80035000`） |
| 《探索篇》全盘 6 章 / 10 个剧本块（`CAP0`~`CAP4` + `CAPX`）全量精翻、字库重建与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终镜像端到端校验通过 | **4,692/4,692 条**零 `error`、零控制符失配、零假名残留、零超宽行；6 个 `KFONT` 槽位均完整保留 270 原版基础前缀且严格 `<= 52` 扇区（`40/49/52/45/48/33` 扇区，`0` 坏指令）；已重建 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,540,576 B`，101 文件，保留 `<license>` 与 50 个 `mixed` 音视频）；直接从最终 `.bin` 解包校验 7 个 `.CDB` 与 4,692/4,692 条往返解码 100% 一致（并同步刷新修复版序章镜像） |
| 基础文档体系与 Git 忽略加固 | 完成并通过静态校验 | 9 份文档 0 断链、0 私有路径/密钥，AGENTS 7 条读/7 条写规则齐全，23 项测试全部通过 |
| 本地 Git 仓库初始化与首次提交 | 已完成（本地） | 分支 `main` 已提交首个合规 commit `06499eb`（80 文件，排除全部版权镜像、归档与秘密） |
| GitHub 公共仓库推送 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 已创建并绑定 `origin`，`main` 分支已同步推送（详见 `git ls-remote origin`） |
| PS1 模拟器运行验收 / Android APK 编译与真机安装验收 / 发布授权 | **尚未完成** | 均未执行，详见下方阻塞与 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **PS1 模拟器实机运行验收待执行**：《探索篇》全盘中文 `.bin/.cue` 镜像（含全部 6 章 4,692 行）已生成并通过最终镜像直接解包的字节、结构与往返解码校验，但本机未检测到已安装的 PS1 模拟器（如 DuckStation / RetroArch），尚未完成模拟器启动与人眼字效/折行验收。
2. **Android 运行时与 APK 构建阻塞**：本机未安装 `ANDROID_HOME`（Android SDK/NDK）、`CMake`、`Ninja`、`Gradle`，三大底座 `.so`（`libkrkrsdl2.so`、`libonscripter.so`、`libpcsx_rearmed_libretro_android.so`）均处于待编译状态。
3. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《究明篇》《再会篇》是否共用同一套 Human LZ/RLE + `.CDB` + `KFONT` 规范与 `KFONT` RAM 扇区上限（待核实）。
- 《探索篇》全盘 6 章中文字库与对话排版在真实 PS1 模拟器或实机中的显存观感、描边清晰度与流程推进（待验证）。

## 五、下一步优先级

1. 在 PS1 模拟器（如 DuckStation / RetroArch）中加载本地 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).cue` 完成全盘各章实机字效、描边、断行与对话推进验收。
2. 解包对比《究明篇》与《再会篇》，验证其与《探索篇》的格式复用性并复用 DuskPort 流水线推进汉化。
3. 通过 GitHub Actions（[../../.github/workflows/build-android-runtimes.yml](../../.github/workflows/build-android-runtimes.yml)）或本地 NDK 编译 Android 运行时 `.so` 底座并验证 APK 打包。

## 六、关键证据入口

- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
