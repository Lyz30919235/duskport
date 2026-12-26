# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-26`（对象：DuskPort v0.1.0 工具链、Android PS1 独立打包链 v1.1.1、MuMu Android 12 静音隐身实机验收、基础文档与本地《黄昏症候群》三部曲工作区）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化与 Android 独立移植（**三部曲 v1.1.1 `versionCode=3` 独立 `arm64-v8a` APK 均已完成构建、双语双 SHA-256 校验，并在静音隐藏的 MuMu Android 12 模拟器上完成启动、对话推进与中日热切换实机验收**），下一步补齐 `0x8900`/`0x8200` 旁白与选项段汉化，并推进真实 Android 手机真机验收。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-26`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 **59 项测试全部通过**（含新增 6 级单色字库降级与 `ScriptSegEntry` 指针表跨块同步测试；工作区另有 3 项未跟踪的 `yuyami` 草稿测试一并计入）；`duskport doctor` 正常，PS1 底座已就绪 |
| Android PS1 `standalone` 运行时与双语虚拟光驱修复（v1.1.1，commit `695582d`） | 代码完成 + CI `.so` 重建 + 模拟器实测通过 | `ps1_bridge.cpp` 补齐 `pcsx_rearmed_memcard1="libretro"` / `pcsx_rearmed_memcard2="none"` 与 `GET_DISK_CONTROL_INTERFACE_VERSION` 返回 0，彻底消除 `non memcard1 config?` 及《再会篇》“未插入记忆卡”阻塞；`TouchOverlayView.kt` 对 `menuBtn` 设置 `isFocusable=false`/`isFocusableInTouchMode=false` 修复硬件回车误触菜单；新版 `arm64-v8a` 双 `.so`（`libpcsx_rearmed_libretro_android.so` `1,590,616 B`，SHA-256 `501874ab...`；`libduskport_libretro_bridge.so` `1,910,664 B`，SHA-256 `1a17c6c6...`）已落位 |
| 《黄昏症候群》三部曲双语独立 `arm64-v8a` Android APK（v1.1.1，`versionCode=3`，输出于本地 `dist/apk/`，严禁入库） | 构建 + 签名 + `ZIP_STORED` + SHA-256 + **MuMu 模拟器实机验收通过**（真实手机真机待验） | 三部均通过 `apksigner` v2、`ZIP_STORED(0)`、`game.bin` 与新版 `libduskport_libretro_bridge.so` SHA-256 100% 匹配：《探索篇》`dist/apk/黄昏症候群_探索篇_ZH_arm64.apk`（`641,540,255 B`，SHA-256 `c887e86edb277a6816a6c39026e82ffb3b8cc7dff260eae2cbcb077f3496396a`）、《究明篇》`dist/apk/黄昏症候群_究明篇_ZH_arm64.apk`（`752,566,335 B`，SHA-256 `1453cb24970fd8ab10459490658e1ed5f87c5f27c89cd46c1fe04b3f78fe47a6`）、《再会篇》`dist/apk/黄昏症候群_再会篇_ZH_arm64.apk`（`694,045,287 B`，SHA-256 `45e9208e6b1670eb31232a527e581f9f3a9bfd213d04f24aaf5792c53aaf4b26`）。MuMu Android 12（`arm64-v8a`，静音隐藏）实测三作均无 `non memcard1 config?`、可正常推进第一章中文对白并完成 `简体中文 <-> 日本語` 热切换；《探索篇》额外验证穿过此前卡死的校舍画面并完成槽位 1 即时存/读档；《究明篇》实测 `CAP5 seg 4`/`seg 5` 完整清晰无 `1`/`么` 错字截断（`seg 2`/`seg 3` 属 `0x8900` 漏提旁白，见 `R-010`）；《再会篇》START 直达 `開始 / 準備` |
| PS1 核心逆向引擎与无损光盘重建链（`exe_font_table.py`、`kfont.py`、`twilight_script.py`、`tim.py`、`disc_rebuild.py`） | 代码完成 + 测试通过 + 实盘验证 | 新增 `render_cjk_glyph_4bpp_mono()` 与 6 级 KFONT 安全降级；新增 `patch_exe_script_pointer_tables()` / `verify_exe_script_pointer_tables()`（基址 `0x801F0000`，单块上限 28 扇区），覆盖全部 13 个 `CAP*.EXE` 的静态 `ScriptSegEntry`（`<III`）指针表（含 `CAP1`/`CAP3`/`CAP7` 特殊布局）；`TWILIGHT_EXPLORATION_CHAPTERS` 与 `TWILIGHT_KYUMEI_CHAPTERS` 已收紧至真实 `SsVabOpenHead` `.VH` 缓冲硬上限；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）全盘 14 组 / 8,243 条消息精翻、14 组中文字库重建、`TWILIGHT` 19 张关键日文 UI TIM 汉化与完整中文 PS1 镜像 | 最终 `.bin` 联合校验通过 + **MuMu 模拟器启动/对白/热切换实测通过** | `dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，光盘内容较 v1.1.0 未变）；v1.1.1 仅更新运行库桥接以启用 `memcard1=libretro`；51/51 批精翻零误差、19/19 UI TIM 一致；MuMu 实测标题 START 直达 `開始 / 準備`、第一章中文对话清晰、`jp=1` 热切换恢复 `131,072 B` 记忆卡 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》v3 全盘 6 章 / 10 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 校验通过 + `DPD1` 差分通过 + **MuMu 模拟器实测通过** | **4,692/4,692 条**往返一致；6 个 `KFONT` 槽位全部 `<= 45` 扇区（`43/40/43/42/45/35`，`0x80031000` 上限，`0` 坏指令）；1,321 条剧本指针同步完成（`142+284+292+318+229+56`）；输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,495,888 B`，SHA-256 `628491bbe4bcea48a0a4f838cc859f75fe28c95d14dc201519195669a088397c`），`dist/jp_deltas/tansaku_jp_delta.dpd` 校验无损还原原盘（`636,488,832 B`）；MuMu 实测顺利穿过校舍画面，连续中文对话清晰，槽位 1 即时存/读档与中日热切换往返（`jp=1`/`jp=0`）通过 |
| 《黄昏症候群究明篇》v3 全盘 7 章 / 13 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 校验通过 + `DPD1` 差分通过 + **MuMu 模拟器实测通过**（旁白 `0x8900` 待补译） | **6,764/6,764 条**往返一致；7 个 `KFONT` 槽位全部 `<=` 各自 `.VH` 上限（`42/45, 43/43, 45/45, 41/41, 41/45, 39/40, 19/19`，`0` 坏指令）；2,002 条剧本指针同步完成（`341+510+264+386+252+227+22`）；输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,284,496 B`，SHA-256 `0e96875f821e3ad00d4c8e7e032f480a0f47d50223fec8ee83159ba9cafddc14`），`dist/jp_deltas/kyumei_jp_delta.dpd`（`925,841 B`）校验无损还原原盘（`747,296,256 B`）；MuMu 实测 `CAP5 seg 4`/`seg 5` 清晰流畅无错字截断、中日热切换往返（`jp=1`/`jp=0`）通过；新发现 `0x8900`/`0x8200` 旁白与选项段未提取（见 `R-010`） |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已维护 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 同步 `main` 分支（最新核心修复 commit `695582d`；商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| 真实 Android 手机真机验收 / 发布授权 | **尚未完成** | 模拟器已验证通过，真机与正式 Release 签名尚未执行，详见 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **《探索篇》《究明篇》`0x8900`/`0x8200` 旁白与选项段漏提（新发现，`R-010`）**：`parse_twilight_chunk` 当前仅以 `_CTRL_TEXT_START_HI = {0x83, 0x8D}` 作为正文起点，未覆盖 `0x8900`/`0x8200` 类无 `<8dXX>` 标签旁白与选项 span（实测《究明篇》`CAP5 seg 2`/`seg 3` 出现原版汉字撞新字库 + 假名置空成空白现象）。
2. **真实 Android 手机真机验收待执行**：三部 v1.1.1 APK 虽已通过 MuMu Android 12（`arm64-v8a`）静音隐身验收，但尚未在真实 Android 手机上验证首启释放耗时、触控手感、外放音频、帧率与长流程存档稳定性；对外分发前仍需正式 Release keystore 签名。
3. **其他引擎 Android 运行时待编译**：`Kirikiri2`（`libkrkrsdl2.so`）与 `NScripter`（`libonscripter.so`）底座尚未在 GitHub Actions 触发编译（PS1 双 `.so` 与本机最小 Android SDK 34 已就绪）。
4. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《探索篇》《究明篇》《再会篇》三部曲 v1.1.1 APK 在真实 Android `arm64-v8a` 手机上的首启 630~750 MB 镜像释放耗时、二次启动秒开、GLES 2.0 画面比例、AudioTrack CD-XA 语音流畅度、多点触控虚拟手柄与记忆卡/即时存档持久化。
- 三部曲全流程（含后续章节、分支选项与结局）在模拟器/真机上的长期运行表现。

## 五、下一步优先级

1. 专项扩展 `parse_twilight_chunk` 支持 `0x8900`/`0x8200` 无说话人旁白与选项段，补提补译《探索篇》与《究明篇》漏提段落，保持 `KFONT` `.VH` 上限与 `ScriptSegEntry` 指针表同步后重出盘与 APK（解决 `R-010`）。
2. 将本地 `dist/apk/黄昏症候群_*_ZH_arm64.apk` 安装至真实 Android `arm64-v8a` 手机完成真机验收；若需对外分发，另行准备正式 Release keystore 签名。
3. 按需在 GitHub Actions 触发 `engine=kirikiri2` / `nscripter` 编译以补齐其余两套 Android 原生底座。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
