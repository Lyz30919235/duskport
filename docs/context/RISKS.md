# RISKS.md — 已知风险、验证缺口与保护措施

> 本文档是项目有证据的问题、风险、验证缺口与保护措施的**单一权威来源**。任务涉及对应风险时读取；状态或证据变化时直接修订本文件。
> 核验日期：`2026-12-21`。

| 编号 | 级别 | 风险 / 验证缺口 | 现有证据 | 保护措施与缓解方案 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| R-001 | 高 | 商业版权游戏归档或本地秘密误上传 GitHub 公共仓库 | 根目录存在 3 个大型 `黄昏症候群*.zip`；本地后续会创建 `.env`、`workspace/`、`dist/` | 已在 `.gitignore` 强制排除 `*.zip`/`*.7z`/`*.rar`/`*.bin`/`*.cue`/`*.iso`/`*.img`/`*.chd`/`*.pbp`/`*.cdb`/`*.CDB`、字体二进制、`.env`、`workspace/`、`dist/`、`.agents/project-memory/`、`.agents/rules/agy-project-memory.md`；每次提交前强制核查 `git status --short` | 持续监控 |
| R-002 | 中 | 《探索篇》《究明篇》《再会篇》三部曲全盘中文镜像均已完成构建、索引/指针表同步、无损重打包与最终 `.bin` 端到端审计（合计 **19,699 条**），但尚未在 PS1 模拟器实机验收 | 《探索篇》`dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,559,392 B`，101 文件，4,692/4,692 行 EXACT）；《究明篇》`dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,413,856 B`，126 文件，6,764/6,764 行 EXACT）；《再会篇》`dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，6 文件，14 组 8,243/8,243 条 EXACT、`LADY` 495,194,112 B `mixed` 与 `<license>` 保留） | 未覆盖原盘镜像；均严格守住 RAM 安全上限或 `uint16`/`lh` 加载边界；待在 PS1 模拟器（DuckStation / RetroArch）实测三作显存页、字形黑影/灰度、断行、音视频与流程推进 | 待模拟器验收 |
| R-003 | 中 | Android 原生运行时 `.so` 底座与 APK 尚未真实编译或真机验收 | `duskport doctor` 显示 `ANDROID_HOME`/`cmake`/`ninja`/`gradle` 未安装，三套 `.so` 均处于“待编译”；CI 工作流尚未在 GitHub 运行 | 已编写本地引导脚本 `setup_windows_env.ps1` 与 GitHub Actions 工作流；待环境或仓库就绪后完成首轮真实编译与真机安装验收 | 待验证 |
| R-004 | 低 | 《再会篇》阶段一逆向与阶段二全盘汉化/最终 `.bin` 端到端审计已闭环；剩余可选 UI TIM 汉化替换与模拟器验收 | `2026-12-21` 完成全盘 14 组 / 8,243 条（51 批）精翻与 QA（`0/0`）、14 组中文字库重建与 `SYNDROME`/`SLPS_028.50` 同步回封、`disc_rebuild.py` 无扩展名尾点修复（`pytest` 46 passed）及最终 `.bin` 全量审计（6 文件、`LADY` 495,194,112 B `mixed`、4 容器/EXE SHA-256、90/90 未改条目、14/14 组 2048B 头与字模哈希、8,243/8,243 条 EXACT） | 详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)；实机运行验收归并至 R-002；`TWILIGHT` 256 张疑似 UI TIM 可按需后续替换 | 阶段二已闭环（待模拟器验收/可选 UI TIM） |
| R-005 | 低 | 公共仓库首次创建已完成，需持续防止后续提交泄露版权文件或密钥 | `2026-12-20` 已创建公共仓库 `https://github.com/Lyz30919235/duskport` 并完成 `main` 分支绑定推送 | 每次推送前严格执行 `git status --short` 核查，依赖 `.gitignore` 强制排除商业资源与 `.env`（参见 R-001） | 已缓解 |
| R-006 | 低 | 早期 `TranslationQA` 将 `[nl]` 计入整行宽度导致多行台词误报 | `2026-12-20` 已在 `src/duskport/translate/qa.py` 修复（先将 `[nl]` 转为换行再剥离控制标签逐行测宽），新增回归测试 `test_qa_splits_nl_tag_for_line_width` 并对全盘 4,692 条复检 `wide(>28)=0` | 已纳入自动化回归测试持续守护 | 已解决 |
| R-007 | 低 | 商业加密 PC `XP3` 封包与压缩型 `NSA`（SPB/LZSS）暂不支持直接纯 Python 解包 | `xp3.py` 遇 `FLAG_ENCRYPTED` 抛 `EncryptedXP3Error`；`nsa.py` 遇 `comp_type != 0` 抛 `NSAError` | 均已实现显式诊断异常，避免静默损坏；预留 `decrypt_hook` 扩展位 | 已知限制 |
| R-008 | 低 | `assets/fonts/` 尚未放置分发用开源字体文件 | 序章与《究明篇》中文字库重建当前引用本机系统字体 | 打包分发 APK 前须确认采用明确开源授权字体（如思源黑体 / 霞鹜文楷） | 待办 |
| R-009 | 高 | 《探索篇》`CAP0..CAPX.EXE` 亦含静态 `FontEntry` 指针表，旧免改 EXE 版镜像存在实机无法正确定位重压字形段的风险 | `2026-12-21` 已完成回迁修复：反汇编确认全部 6 个 `CAP*.EXE` 各含恰好 3 对紧邻 `lui+addiu`（1 ptr + 2 width）；已用 `exe_font_table.py` 模式 B 尾嵌同步并无损重建 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,559,392 B`）；直接自最终 `.bin` 验证 13/13 覆写文件 SHA-256、6/6 EXE 全部指针解压 128B 与 4,692/4,692 行往返解码 100% 一致 | 已新增 `test_exploration_chapters_constant_complete` 与 `test_parse_and_patch_exe_font_table_exploration_3refs` 回归守护（`pytest` 39 passed）；待模拟器人眼验收（见 R-002） | 已解决 |
