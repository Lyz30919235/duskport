# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-22`（对象：DuskPort v0.1.0 工具链、Android PS1 独立打包链、基础文档与本地《黄昏症候群》三部曲工作区）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化与 Android 独立移植（**三部曲全套简体中文 PS1 `.bin/.cue` 镜像与三部曲独立 `arm64-v8a` Android APK 均已完成构建、签名、ELF、未压缩 STORED 与内嵌镜像 SHA-256 逐字节审计**），下一步推进 PS1 模拟器及 Android 真机实机安装运行验收。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-22`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 **54 项测试全部通过**（含 `tests/test_android_packager.py` 6 项、`tests/test_ps1_delta.py` 2 项、`tests/test_ps1_kyumei.py` 7 项、`tests/test_ps1_saikai.py` 8 项、`tests/test_ps1_rebuild.py` 7 项）；`duskport doctor` 正常 |
| Android PS1 `standalone` 双语虚拟光驱与 1:1 原作风格设置界面（v1.1.0） | 代码完成 + 云端 `.so` 编译通过 + 本机 SDK 就绪 | 新增 `disc_delta.py`（PS1 Mode2 Form1/Form2 标准 MSF+EDC+P/Q ECC 重算与 `DPD1` 差分）；`android-shell/native/ps1_bridge/` 升级完整 `retro_vfs_interface` v3 + `ps1_delta.cpp`（主机 C++ `test_delta_host` 自测通过），实现零额外镜像占用的中/日盘实时映射与瞬时软重启；新增 `OriginalSettingsOverlay.kt` 1:1 复刻两套原作视觉皮肤（`twilight_human` 黑底双细框明朝体 + 白底青字高亮条、`twilight_spike` 深蓝暗夜渐变 + 银边发光高亮框），全部字样与右上角按钮随中/日文实时切换，支持触屏+手柄导航，即时存档分语言隔离（`slot_zh/jp_1..3.state`）、记忆卡 `.srm` 共享；GitHub Actions Run `51031293366` 全绿产出新版 `libpcsx_rearmed_libretro_android.so`（`1,590,616 B`）与 `libduskport_libretro_bridge.so`（`1,910,456 B`） |
| 《黄昏症候群》三部曲双语独立 `arm64-v8a` Android APK（v1.1.0，`versionCode=2`，输出于本地 `dist/apk/`，严禁入库） | 本机 APK 构建 + v2 签名 + ELF + `ZIP_STORED` + 双语双 SHA-256 校验通过（**未在真机安装运行验收**） | 三部均通过 `apksigner` v2、`aapt2`（包名/中文应用名/`versionCode=2`/`versionName=1.1.0`/`arm64-v8a`）、双 `.so` `ELF64 LE AArch64`、`assets/game/` 三文件均为 `ZIP_STORED(0)`，且 `game.bin` 与中文终盘 SHA-256 100% 一致、`jp_delta.dpd` 还原原版日文盘 SHA-256 100% 一致：《探索篇》`dist/apk/黄昏症候群_探索篇_ZH_arm64.apk`（`641,586,763 B`，`jp_delta.dpd` `655.9 KB`，`twilight_human`）、《究明篇》`dist/apk/黄昏症候群_究明篇_ZH_arm64.apk`（`752,647,571 B`，`jp_delta.dpd` `857.4 KB`，`twilight_human`）、《再会篇》`dist/apk/黄昏症候群_再会篇_ZH_arm64.apk`（`694,045,075 B`，`jp_delta.dpd` `1,353.4 KB`，`twilight_spike`） |
| PS1 核心逆向引擎与无损光盘重建链（ISO9660/Mode2、`.CDB`、Human LZ/RLE、`TIM`、`KFONT` 32B 倍数 CLUT 与 4 层安全压缩、`exe_font_table.py`、`dumpsxiso`+`mkpsxiso`） | 代码完成 + 测试通过 + 实盘验证 | 实证《究明篇》8 个 EXE 与《探索篇》`CAP0.EXE` 的 88 条 Human LZ 核心指令 0 差异；`kfont.py` 支持 `352 B`/`512 B` CLUT 与 14px `drop_shadow` 3 色渲染；`tim.py` 已补全精确解析（兼容 `img_bnum` 偏小容错）、ABGR1555/PIL 渲染与无损写回（非透明纯黑强制 `0x8000`）；`exe_font_table.py` 实现活跃 `FontEntry` 表定位与尾嵌补丁（《探索篇》3 对 `lui+addiu` / 《究明篇》4 对 `lui+addiu`）；`disc_rebuild.py` 已修复无扩展名 ISO9660 文件尾点匹配（兼容 `SYNDROME.`↔`SYNDROME`）；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）全盘 14 组 / 8,243 条消息精翻、14 组中文字库重建、`TWILIGHT` 19 张关键日文 UI TIM 汉化、`SYNDROME`/`TWILIGHT`/`SLPS_028.50` 同步回封与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终 `.bin` 联合端到端校验通过 | 51/51 批精翻零误差通过 7 项硬约束与 `TranslationQA`（**8,243/8,243 条** `errors=0, warnings=0`、控制符 100% 守恒、零假名/U+30FB 残留、25 说话人严格对齐、保留 `group_11:m0000`）；14 组简体中文字库（4bpp 抗锯齿灰度 14px，复用原盘字模 + `simhei.ttf`）全数 `0` 空白非空格字模、`FONT_SJIS` 最大 `1,742 B < 32,768 B`、`MSG_OFS_DATA` 最大 `0x99D2 <= 0xFFFF`；`TWILIGHT` 全量审计 **577/577** 张 TIM 无损往返后，筛选 285 张候选并锁定汉化 12 个容器条目 / **19 张**日文 UI TIM（`t0001` 免责页 + `t0174..t0263` 10 张章节标题卡 + `PACK_TIM 1064` 内 8 张 4bpp 相册按钮），原地无损回封 `TWILIGHT`（`57,186,304 B`，`mode=inplace`）；`SYNDROME`（`45,598,720 B -> 45,826,048 B`）顺序重排并同步更新 `SLPS_028.50`（`514,048 B` 不变，仅改 `0x556a8..0x581d0` 连续两张容器索引表，BIOS 记忆卡受限串完好）；已无损输出 `dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，6 文件，保留 `<license>` 与 `495,194,112 B` `LADY` `mixed` CD-XA 流）；直接从最终 `.bin` 联合审计确认 4 容器/EXE SHA-256 100% 一致、`SYNDROME` `90/90` 未改条目一致、`14/14` 组 `2048 B` 保留头与逐字模哈希一致、**8,243/8,243 条**往返解码 100% 逐字相等、`TWILIGHT` **19/19 张**修改 TIM 解码/尺寸/BPP/VRAM 坐标/SHA-256 100% 一致、`1,223/1,223` 未改条目与 `1064` **8/8** 未改子图 SHA-256 一致；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》全盘 6 章 / 10 个剧本块精翻、`FontEntry` 指针表同步与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终 `.bin` 端到端校验通过 | **4,692/4,692 条**零 `error`、零 `warning`、零 `U+30FB` 残留；6 个 `KFONT` 槽位 `<= 52` 扇区（`43/46/50/49/52/35` 扇区，`0` 坏指令，未改槽位 `4,6` 原样保留）；6 个 `CAP*.EXE` 尾嵌 `FontEntry` 表同步完成（各 3 对 `lui+addiu` 1 ptr + 2 width，`R-009` 已闭环）；已无损输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,559,392 B`，101 文件，保留 `<license>` 与 50 个 `mixed` 音视频）；直接从最终 `.bin` 核验 13 个覆写文件 SHA-256 100% 一致、全部 `FontEntry` 指针解压 128B 合法（`0` 空白中文字模）、**4,692/4,692 行**往返解码 100% 一致 |
| 《黄昏症候群究明篇》全盘 7 章 / 13 个剧本块（`CAP5`~`CAP9`/`CAPA`/`CAPH`）全量精翻、`FontEntry` 指针表同步与完整中文 PS1 镜像构建 | 代码完成 + 全量 QA 通过 + 最终 `.bin` 端到端校验通过 | **6,764/6,764 条**零 `error`、零 `warning`、零假名/U+30FB 残留、零控制符失配、单行宽 `<= 18`；继承《探索篇》定稿术语（美香/由加里/千里等）；7 个 `KFONT` 槽位均严格 `<=` 各章 RAM 安全上限（`49/51/47/51/48/48/31` 扇区，`0` 坏指令）；7 个 `CAP*.EXE` 尾嵌 `FontEntry` 表同步完成（`PROG.EXE` 记忆卡 BIOS 标题保持原样）；已无损输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,413,856 B`，126 文件，保留 `<license>` 与 72 个 `mixed` 音视频）；直接从最终 `.bin` 核验 16 个覆写文件 SHA-256 100% 一致、全部 `FontEntry` 指针解压 128B 合法、**6,764/6,764 行**往返解码 100% 一致 |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已新增 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 持续同步 `main` 分支（商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| PS1 模拟器运行验收 / Android 真机安装运行验收 / 发布授权 | **尚未完成** | 均未执行，详见下方阻塞与 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **PS1 模拟器与 Android 真机实机运行验收待执行**：《探索篇》《究明篇》《再会篇》三部曲全盘中文 `.bin/.cue` 镜像（合计 **19,699 条**）及三部独立 `arm64-v8a` Android APK 均已通过构建、签名与字节级端到端校验，但尚未在 PS1 模拟器（DuckStation / RetroArch）或真实 Android 手机上安装启动完成画面、CD-XA 声音、触控手柄与存档读档的人眼实测验收。
2. **其他引擎 Android 运行时待编译**：`Kirikiri2`（`libkrkrsdl2.so`）与 `NScripter`（`libonscripter.so`）底座尚未在 GitHub Actions 触发编译（PS1 双 `.so` 与本机最小 Android SDK 34 已就绪）。
3. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《探索篇》《究明篇》《再会篇》三部曲独立 APK 在真实 Android `arm64-v8a` 设备上的首启 630~750 MB 镜像释放耗时、二次启动秒开、GLES 2.0 画面比例、AudioTrack CD-XA 语音流畅度、多点触控虚拟手柄与记忆卡/即时存档持久化（待实机验证）。
- 三部曲全盘中文字库、对话排版、《再会篇》19 张关键汉化 UI TIM 与流程推进在真实 PS1 模拟器或实机中的表现（待验证）。

## 五、下一步优先级

1. 将本地 `dist/apk/黄昏症候群_*_ZH_arm64.apk` 安装至 Android `arm64-v8a` 真机（或在 PS1 模拟器加载 `.cue`），完成首部及三部曲实机画面、声音、手柄、字效/UI TIM、断行与存档验收；若需对外分发，另行准备正式 Release keystore 签名。
2. 按需在 GitHub Actions 触发 `engine=kirikiri2` / `nscripter` 编译以补齐其余两套 Android 原生底座。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
