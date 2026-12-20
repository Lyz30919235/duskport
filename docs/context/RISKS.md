# RISKS.md — 已知风险、验证缺口与保护措施

> 本文档是项目有证据的问题、风险、验证缺口与保护措施的**单一权威来源**。任务涉及对应风险时读取；状态或证据变化时直接修订本文件。
> 核验日期：`2026-12-20`。

| 编号 | 级别 | 风险 / 验证缺口 | 现有证据 | 保护措施与缓解方案 | 状态 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| R-001 | 高 | 商业版权游戏归档或本地秘密误上传 GitHub 公共仓库 | 根目录存在 3 个大型 `黄昏症候群*.zip`；本地后续会创建 `.env`、`workspace/`、`dist/` | 已在 `.gitignore` 强制排除 `*.zip`/`*.7z`/`*.rar`/`*.bin`/`*.cue`/`*.iso`/`*.img`/`*.chd`/`*.pbp`/`*.cdb`/`*.CDB`、字体二进制、`.env`、`workspace/`、`dist/`；每次提交前强制核查 `git status --short` | 持续监控 |
| R-002 | 中 | 《探索篇》序章中文镜像已完成无损重打包与字节校验，但尚未在 PS1 模拟器实机验收 | `KFONT.CDB` 原 `602,112B` → 新 `628,736B`（`+26,624B`，+13 扇区）；`2026-12-20` 已安装 `mkpsxiso v2.30` 并输出 `dist/黄昏症候群探索篇_cap0_zh/黄昏症候群 探索篇 (ZH-CAP0).bin/.cue`（101 文件、保留 `<license>` 与 50 个 `mixed` 音视频，镜内覆盖 SHA-256 100% 匹配） | 未覆盖原盘镜像；重建工具链已修正旧扁平 XML 缺陷并经 `PS1DiscImage`/`CDBArchive` 校验；待用户在 PS1 模拟器实测显存页、字形描边、换行与对话推进 | 待模拟器验收 |
| R-003 | 中 | Android 原生运行时 `.so` 底座与 APK 尚未真实编译或真机验收 | `duskport doctor` 显示 `ANDROID_HOME`/`cmake`/`ninja`/`gradle` 未安装，三套 `.so` 均处于“待编译”；CI 工作流尚未在 GitHub 运行 | 已编写本地引导脚本 `setup_windows_env.ps1` 与 GitHub Actions 工作流；待环境或仓库就绪后完成首轮真实编译与真机安装验收 | 待验证 |
| R-004 | 中 | 《探索篇》其余 9 个剧本块及《究明篇》《再会篇》的码表与压缩格式复用性未验证 | 仅《探索篇》序章 `K0LINK/chunk_013.bin` + `KFONT/chunk_000.bin` 完成零残留实盘验证；其余两部仅完成 `scan` | 批量开翻前必须逐块检查 `human_decompress_all` 完整性与图谱抽样核对，禁止直接套用 `CAP0` 汉字表 | 待核实 |
| R-005 | 低 | 公共仓库首次创建已完成，需持续防止后续提交泄露版权文件或密钥 | `2026-12-20` 已创建公共仓库 `https://github.com/Lyz30919235/duskport` 并完成 `main` 分支绑定推送 | 每次推送前严格执行 `git status --short` 核查，依赖 `.gitignore` 强制排除商业资源与 `.env`（参见 R-001） | 已缓解 |
| R-006 | 低 | 早期 `TranslationQA` 按整条字符串估算行宽，将 `[nl]` 控制标签计入宽度产生 52 条误报 | 《探索篇》序章 QA 报告：`error=0`，`LINE_TOO_WIDE=52`（多为已含 `[nl]` 的多行台词） | 后续可优化 `TranslationQA` 在检查行宽前先按 `[nl]` 切段并剥离 `[ctrl:XXXX]`；当前以人工审校 CSV 核对显示宽度 | 待优化 |
| R-007 | 低 | 商业加密 PC `XP3` 封包与压缩型 `NSA`（SPB/LZSS）暂不支持直接纯 Python 解包 | `xp3.py` 遇 `FLAG_ENCRYPTED` 抛 `EncryptedXP3Error`；`nsa.py` 遇 `comp_type != 0` 抛 `NSAError` | 均已实现显式诊断异常，避免静默损坏；预留 `decrypt_hook` 扩展位 | 已知限制 |
| R-008 | 低 | `assets/fonts/` 尚未放置分发用开源字体文件 | 序章中文字库预览与重建当前引用系统字体 | 打包分发 APK 前须确认采用明确开源授权字体（如思源黑体 / 霞鹜文楷） | 待办 |
