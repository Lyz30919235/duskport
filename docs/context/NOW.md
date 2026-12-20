# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-20`（对象：DuskPort v0.1.0 工具链、基础文档与本地《黄昏症候群》实盘工作区）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化（当前已完成《探索篇》序章闭环）及后续可运行镜像/APK 验证。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-20`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 23 项测试全部通过（1.58s）；覆盖合成样本端到端闭环 |
| PS1 核心逆向引擎（ISO9660/Mode2、`.CDB`、Human LZ/RLE、`TIM`、`KFONT` 16×16 4bpp、剧本重编） | 代码完成 + 测试通过 + 实盘验证 | `tests/test_ps1.py` 与 `tests/test_twilight_ps1.py` 通过；真实 `KFONT/chunk_000` 往返重压字节完全相等 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`（置信度 0.95）：探索篇 `SLPS_001.02`、究明篇 `SLPS_004.05`、再会篇 `SLPS_028.50`（仅本地 `workspace/`，不入仓库） |
| 《黄昏症候群探索篇》全盘与 25 个 `.CDB` 解包 | 本地执行验证 | 101 个文件全部解出，25/25 个 `.CDB` 无错解包 |
| 《探索篇》序章（`CAP0`）精校码表 + 内置氦模型精翻 311 条 + 思源黑体 854 字库重建 + `.CDB` 回封 | 代码完成 + 质检通过 + 产物已生成 | 311/311 条零 `error`、零假名残留；`K0LINK.CDB` 回封差值 `+0B`；`KFONT.CDB` 增 13 扇区（`+26,624B`），补丁已输出至本地 `dist/` |
| 基础文档体系与 Git 忽略加固 | 完成并通过静态校验 | 9 份文档 0 断链、0 私有路径/密钥，AGENTS 7 条读/7 条写规则齐全，23 项测试全部通过 |
| 本地 Git 仓库初始化与首次提交 | 已完成（本地） | 分支 `main` 已提交首个合规 commit `06499eb`（80 文件，排除全部版权镜像、归档与秘密） |
| GitHub 公共仓库推送 | **阻塞（待建仓）** | 只读探测目标公共仓库不存在（`Repository not found`），且本机未安装 `gh` CLI |
| PS1 模拟器运行验收 / Android APK 编译与真机安装验收 / 发布授权 | **尚未完成** | 均未执行，详见下方阻塞与 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **《探索篇》序章中文镜像重打包阻塞**：`KFONT.CDB` 增容 13 扇区（`+26,624B`）超出原盘分配槽位，本机未安装 `mkpsxiso`，暂无法一键重打包出完整 `.bin/.cue` 镜像进行 PS1 模拟器验收。
2. **Android 运行时与 APK 构建阻塞**：本机未安装 `ANDROID_HOME`（Android SDK/NDK）、`CMake`、`Ninja`、`Gradle`，三大底座 `.so`（`libkrkrsdl2.so`、`libonscripter.so`、`libpcsx_rearmed_libretro_android.so`）均处于待编译状态。
3. **GitHub 公共仓库推送阻塞**：本机未安装 `gh` CLI，只读探测 `https://github.com/Lyz30919235/duskport.git` 返回 `Repository not found`（退出码 `128`），SSH 主机密钥亦未验证。需用户先在 GitHub 网页新建公共仓库（或提供目标仓库 URL），再执行 `git remote add origin <url>; git push -u origin main`。
4. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《探索篇》其余 9 个章节剧本块是否完全复用 `CAP0` 的 `0x00..0x10B` 码表结构（待核实）。
- 《究明篇》《再会篇》是否共用同一套 Human LZ/RLE + `.CDB` + `KFONT` 规范（待核实）。
- 序章 584 字中文 `KFONT/chunk_000.bin` 在真实 PS1 模拟器或实机中的显存占用、行宽折行与字体观感（待验证）。

## 五、下一步优先级

1. 完成基础文档校验与本地 Git 首次合规提交；在用户创建 GitHub 公共仓库或完成 `gh` 登录授权后执行首次 `git push`。
2. 安装开源 `mkpsxiso` 后使用本地 `dist/黄昏症候群探索篇_cap0_zh/mkpsxiso.xml` 重建序章中文 `.bin/.cue` 镜像，在 PS1 模拟器中完成首轮实机字效验收。
3. 验收通过后，复用既定流水线批量扩展《探索篇》其余 9 个剧本块，随后解包对比《究明篇》与《再会篇》。
4. 通过 GitHub Actions（[../../.github/workflows/build-android-runtimes.yml](../../.github/workflows/build-android-runtimes.yml)）或本地 NDK 编译 Android 运行时 `.so` 底座并验证 APK 打包。

## 六、关键证据入口

- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
