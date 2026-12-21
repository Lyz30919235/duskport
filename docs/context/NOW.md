# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-21`（对象：DuskPort v0.1.0 工具链、基础文档与本地《黄昏症候群》三部曲工作区）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化（《探索篇》**6 章 / 10 剧本块 / 4,692 行**与《究明篇》**7 章 / 13 剧本块 / 6,764 行**均已完成汉化与最终 `.bin` 端到端审计；《再会篇》**14 组 / 8,243 条消息**已完成阶段一逆向、纯 Python Spike 模块、原盘 100% 无损往返、全盘抽取与样例中文冒烟测试）及后续全盘翻译、模拟器实机与 Android APK 验证。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-21`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 **45 项测试全部通过**（含 `tests/test_ps1_kyumei.py` 7 项、`tests/test_ps1_saikai.py` 6 项）；`duskport doctor` 正常 |
| PS1 核心逆向引擎与无损光盘重建链（ISO9660/Mode2、`.CDB`、Human LZ/RLE、`TIM`、`KFONT` 32B 倍数 CLUT 与 4 层安全压缩、`exe_font_table.py`、`dumpsxiso`+`mkpsxiso`） | 代码完成 + 测试通过 + 实盘验证 | 实证《究明篇》8 个 EXE 与《探索篇》`CAP0.EXE` 的 88 条 Human LZ 核心指令 0 差异；`kfont.py` 支持 `352 B`/`512 B` CLUT 与 14px `drop_shadow` 3 色渲染；`exe_font_table.py` 实现活跃 `FontEntry` 表定位与尾嵌补丁（《探索篇》3 对 `lui+addiu` / 《究明篇》4 对 `lui+addiu`）；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）阶段一逆向、Spike 解封模块、全盘抽取与样例中文冒烟 | 代码完成 + 测试通过 + 实盘无损往返与冒烟通过 | 新增 `spike_hlz.py`/`saikai_container.py`/`saikai_font.py`/`saikai_script.py` 并接入 `PS1Adapter`（`detect` 评分 `0.95`）；`SAIKAI`(17)/`SYNDROME`(146)/`TWILIGHT`(1,235) 原盘回封 SHA-256 100% 一致；`TWILIGHT` 扫出 **577 张 TIM**（疑似 UI 256 张），24/24 `PACK_TIM`（197 张子图）与 20/20 `HLZ_TIM` 重压回封 100% 一致；全盘抽取 **14 组 / 8,243 条 / 1,170 独立字符**，14/14 组 4 件套原盘 SHA-256 往返一致；第 0 组 20 条样例中文注入 + `sequential_repack` + `SLPS_028.50` 索引同步通过反向校验（763/763 EXACT，142/142 未改条目一致，QA `0/0`）；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》全盘 6 章 / 10 个剧本块精翻、`FontEntry` 指针表同步与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终 `.bin` 端到端校验通过 | **4,692/4,692 条**零 `error`、零 `warning`、零 `U+30FB` 残留；6 个 `KFONT` 槽位 `<= 52` 扇区（`43/46/50/49/52/35` 扇区，`0` 坏指令，未改槽位 `4,6` 原样保留）；6 个 `CAP*.EXE` 尾嵌 `FontEntry` 表同步完成（各 3 对 `lui+addiu` 1 ptr + 2 width，`R-009` 已闭环）；已无损输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,559,392 B`，101 文件，保留 `<license>` 与 50 个 `mixed` 音视频）；直接从最终 `.bin` 核验 13 个覆写文件 SHA-256 100% 一致、全部 `FontEntry` 指针解压 128B 合法（`0` 空白中文字模）、**4,692/4,692 行**往返解码 100% 一致 |
| 《黄昏症候群究明篇》全盘 7 章 / 13 个剧本块（`CAP5`~`CAP9`/`CAPA`/`CAPH`）全量精翻、`FontEntry` 指针表同步与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终 `.bin` 端到端校验通过 | **6,764/6,764 条**零 `error`、零 `warning`、零假名/U+30FB 残留、零控制符失配、单行宽 `<= 18`；继承《探索篇》定稿术语（美香/由加里/千里等）；7 个 `KFONT` 槽位均严格 `<=` 各章 RAM 安全上限（`49/51/47/51/48/48/31` 扇区，`0` 坏指令）；7 个 `CAP*.EXE` 尾嵌 `FontEntry` 表同步完成（`PROG.EXE` 记忆卡 BIOS 标题保持原样）；已无损输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,413,856 B`，126 文件，保留 `<license>` 与 72 个 `mixed` 音视频）；直接从最终 `.bin` 核验 16 个覆写文件 SHA-256 100% 一致、全部 `FontEntry` 指针解压 128B 合法、**6,764/6,764 行**往返解码 100% 一致 |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已新增 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 持续同步 `main` 分支（商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| PS1 模拟器运行验收 / Android APK 编译与真机安装验收 / 发布授权 | **尚未完成** | 均未执行，详见下方阻塞与 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **PS1 模拟器实机运行验收待执行**：《究明篇》与《探索篇》全盘中文 `.bin/.cue` 镜像均已通过最终镜像字节、结构与往返解码校验，但本机未检测到已安装的 PS1 模拟器（如 DuckStation / RetroArch），尚未完成模拟器启动与人眼字效/阴影/折行验收。
2. **Android 运行时与 APK 构建阻塞**：本机未安装 `ANDROID_HOME`（Android SDK/NDK）、`CMake`、`Ninja`、`Gradle`，三大底座 `.so`（`libkrkrsdl2.so`、`libonscripter.so`、`libpcsx_rearmed_libretro_android.so`）均处于待编译状态。
3. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《再会篇》阶段二全盘 **8,243 条**日文剧本精翻、全盘中文字库重建、UI TIM 替换评估与完整中文 PS1 镜像构建（见 [RISKS.md](RISKS.md) R-004）。
- 《究明篇》《探索篇》全盘中文字库与对话排版在真实 PS1 模拟器或实机中的显存观感、黑影清晰度与流程推进（待验证）。

## 五、下一步优先级

1. 在 PS1 模拟器（如 DuckStation / RetroArch）中加载本地 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).cue` 与 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).cue` 完成双作实机字效、黑影/描边、断行与流程推进验收。
2. 启动《再会篇》（`SLPS_028.50`）阶段二：基于已抽取的 14 组 / 8,243 条 `ir_all.jsonl` 分批并行精翻、构建全盘中文字库并无损重打包完整中文镜像；或通过 GitHub Actions 编译 Android 运行时 `.so` 底座并验证 APK 打包。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
