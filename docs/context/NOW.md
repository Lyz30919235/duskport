# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-30`（对象：DuskPort v0.1.0 工具链、《黄昏症候群》三部曲 **Release keystore 正式签名** `arm64-v8a` APK 封版、六维离线审计、静音隐身 MuMu 1 号实例端到端复测与 `pytest`/`duskport doctor` 回归；详见本页与 [RISKS.md](RISKS.md)）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化与 Android 独立移植（**已完成模拟器 Release 正式封版**：在未变动三张终盘 `.bin/.cue` 与三份 `DPD1` 差分的前提下，使用仓库外独立 Release keystore 正式签名重出三款 `arm64-v8a` Release APK——探索篇 v1.1.4 `versionCode=6`、究明篇 v1.1.4 `versionCode=6`、再会篇 v1.1.2 `versionCode=4`——输出至本地 `dist/apk_release/` 并生成 `SHA256SUMS.txt`，三作均已通过六维离线审计与静音隐身 MuMu 1 号实例卸旧装新端到端复测；**实体 Android 手机待有设备时补验**）。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-30`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 + 三引擎底座落位 | `.\.venv\Scripts\pytest.exe -v` 含 **62 项测试全部通过**（2.39s，含 `test_twilight_script_0x8900_narration_and_0x8200_choices`、`test_twilight_script_inline_stage_controls_r012`、`test_kfont_symbol_fallback_avoids_notdef_tofu`；工作区另有 3 项未跟踪的 `yuyami` 草稿测试一并计入）；`duskport doctor` 显示 **`kirikiri2`、`nscripter`、`ps1` 三套 `arm64-v8a` 底座全部已就绪** |
| Android Kirikiri2 / NScripter 原生 `arm64-v8a` `.so` 底座 | 云端交叉编译 + ELF64/SHA-256 离线校验通过（样本打包与装机实测待执行） | `2026-12-29`：完善 `android-shell/scripts/build_runtimes.sh` 与 `.github/workflows/build-android-runtimes.yml` 三引擎并行矩阵（commit `185c8f0`，Actions Run `52552521846` 全绿），从开源上游 `krkrsdl2/krkrsdl2` 与 `YuriSizuku/OnscripterYuri` 交叉编译并发布预发行归档，已拉取落位至 `android-shell/prebuilt_jniLibs/`（被 `.gitignore` 排除不入库）：`kirikiri2/arm64-v8a`（`libkrkrsdl2.so` `38,000,952 B`、`libSDL2.so` `6,137,008 B`）与 `nscripter/arm64-v8a`（`libonscripter.so` `2,428,152 B` 及 7 个伴生 SDL2/lua/bz2/jpeg `.so`），全部通过 ELF64-AArch64 与 `SHA256SUMS.txt` 校验 |
| Android PS1 `standalone` 运行时与双语虚拟光驱 / R-011 键盘焦点修复 | 代码完成 + CI `.so` 重建 + 模拟器实测通过 | `ps1_bridge.cpp`（commit `695582d`）补齐 `pcsx_rearmed_memcard1="libretro"` / `pcsx_rearmed_memcard2="none"` 与 `GET_DISK_CONTROL_INTERFACE_VERSION=0`；`TouchOverlayView.kt` 对 `menuBtn` 设 `isFocusable=false`。R-011 修复：`OriginalSettingsOverlay.kt` 根遮罩/`windowBox`/`ScrollView` 设 `isFocusable=false` 与 `descendantFocusability=FOCUS_BLOCK_DESCENDANTS` 并补充选中行自动滚动；`LauncherActivity.kt` 覆写 `dispatchKeyEvent` 抢先分发叠加层方向/左右切语言/回车确认/`BACK` 关闭（带 `repeatCount == 0` 防连击），三作静音隐身 MuMu 1 实测全通；新版 `arm64-v8a` 双 `.so`（`libpcsx_rearmed_libretro_android.so` `1,590,616 B`、`libduskport_libretro_bridge.so` `1,910,664 B`）已落位 |
| 《黄昏症候群》三部曲双语独立 `arm64-v8a` Android **Release 签名** APK（探索 **v1.1.4 `vc=6`**、究明 **v1.1.4 `vc=6`**、再会 **v1.1.2 `vc=4`**，输出于本地 `dist/apk_release/` 及 `SHA256SUMS.txt`，严禁入库） | Release keystore 正式签名 + 六维离线审计 + **MuMu 12 模拟器端到端复测通过**（**实体 Android 手机待有设备时补验**） | `2026-12-30` Release 封版产物（本地独立 Release 证书 `CN=DuskPort, OU=Release`、证书 SHA-256 指纹 `738ec8cd...1238`，非 Debug 签名，密钥库严格存于仓库外）：探索篇 `黄昏症候群_探索篇_v1.1.4_ZH_arm64_release.apk` `640,774,145 B`（SHA-256 `122cf3eda5612f09fffab8d3e1f49faeb9cf0a2cd6b3ef2a912e6079a75c2564`）、究明篇 `黄昏症候群_究明篇_v1.1.4_ZH_arm64_release.apk` `751,797,109 B`（`79c7d862745b2e28bc24ea164738cdd76483d65ccf4b97798f4df5e2a76fca06`）、再会篇 `黄昏症候群_再会篇_v1.1.2_ZH_arm64_release.apk` `693,272,385 B`（`aca46ca7bbc4a0563bc70d29880ee7db96eb69d48d7695af12d80d0d7668aa6a`）。三款均通过六维离线审计：`apksigner verify --verbose --print-certs`（APK v2 签名有效、非 Debug 证书）、`aapt2 dump badging`（包名/版本号/应用名/`arm64-v8a` 匹配）、`game.bin`/`game.cue`/`jp_delta.dpd` 均为 `ZIP_STORED(0)`、双 `.so` ELF64-AArch64 与 `SHA256SUMS.txt` 严格一致、包内大文件 SHA-256 与三张终盘及三份 `dist/jp_deltas/*.dpd` 一致。`2026-12-30` 静音隐身 MuMu 1 号实例（`-v 1`，Android 12，全程 `system_volume_close=true`、高频 `hide_window`、音频流 `3/1/2/5=0`，结束已关停并回读双 `false` 确认）卸载旧 Debug 版后全新安装三款 Release 包复测：三作首启释放 `.duskport_ready` 后强杀二次冷启均 `0.79~0.81s` 秒开；三作中文开场/对白/选项均目视确认清晰无错字无豆腐块（探索篇 `CAP0` 旧校舍怪谈与 12/13 级楼梯旁白；究明篇 `CAP5 seg 0` `A 「前情回顾 / B 「调查开始` 选项框与桌照开场对白 `事情的开始，总是从 美香开始的…………`；再会篇免责中文 UI TIM 与第一章林间对白 `绫：喂～，友里～ / 差不多该扔掉了`）；三作 R-011 硬件键盘叠加层（探索/究明 `twilight_human`、再会 `twilight_spike` 含滚底露出底部菜单项）、保存/读取槽位 1、往返中日热切换（`jp=1` / `jp=0` 并均复归 `zh`）与 `card1.srm (131,072 B)` 记忆卡恢复全部正常；15 份完整 `logcat` 共 `10,890` 行零 `non memcard1`、零 `FATAL`/崩溃/ANR（前期 `2026-12-28` R-012 深度剧情点实测记录仍有效） |
| PS1 核心逆向引擎与无损光盘重建链（`exe_font_table.py`、`kfont.py`、`twilight_script.py`、`tim.py`、`disc_rebuild.py`） | 代码完成 + 测试通过 + 实盘验证 | R-010/R-012 完善 `twilight_script.py`（依据 `CAP0.EXE`/`CAP5.EXE` 反汇编补齐 `_CTRL_INLINE_KEEP_TEXT_HI = range(0xC1, 0xDA) | {0x8B, 0x8C, 0x8E, 0x8F}` 与 `_ctrl_extra_words()` 变长参数消费，内联演出控制码执行后保持 `in_text=True`）；`kfont.py` 新增 `_resolve_font_for_char()` `.notdef` 豆腐块检测与自动符号回退（优先 `YuGothR.ttc` 等），杜绝 `♥`/`♪` 缺字；覆盖全部 13 个 `CAP*.EXE` `FontEntry` + `ScriptSegEntry` 双表同步与真实 `.VH` 扇区上限校验；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）全盘 14 组 / 8,243 条消息精翻、14 组中文字库重建、`TWILIGHT` 19 张关键日文 UI TIM 汉化与完整中文 PS1 镜像 | 最终 `.bin` 联合校验通过 + **MuMu 模拟器启动/对白/热切换实测通过** | `dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，光盘内容较 v1.1.0 未变）；v1.1.1 仅更新运行库桥接以启用 `memcard1=libretro`；51/51 批精翻零误差、19/19 UI TIM 一致；MuMu 实测标题 START 直达 `開始 / 準備`、第一章中文对话清晰、`jp=1` 热切换恢复 `131,072 B` 记忆卡 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》v5（R-012 根治）全盘 6 章 / 10 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.4 实测通过** | **6,905/6,905 条**终盘直读往返 EXACT（100% 零失配复用 v4 的 6,689 条 + 59 自动标点 + 157 实义，QA `errors=0, warnings=0`，零假名/零 `・`）；6 个 `KFONT` 槽位全部 `<= 45` 扇区（`44/45, 45/45, 43/45, 41/45, 45/45, 40/45`，`bad_lz=0`，`♥`/`♪` 经回退字体清晰渲染）；1,321 条剧本指针同步完成；输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,500,592 B`，SHA-256 `b637bcdff461bcb316c03637145c6055fff14638b10f5200d05d48fd53f783fd`），`dist/jp_deltas/tansaku_jp_delta.dpd`（`690,095 B`，SHA-256 `06e4ce5e32857f8b80c2a23fb6ce9f17290f2f2c6ba3d77d8358f1d70835d2f5`）校验 100% 无损还原原盘 |
| 《黄昏症候群究明篇》v5（R-012 根治）全盘 7 章 / 13 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.4 实测通过** | **8,735/8,735 条**终盘直读往返 EXACT（100% 零失配复用 v4 的 8,638 条 + 1 自动标点 + 96 实义，QA `errors=0, warnings=0`，零假名/零 `・`）；7 个 `KFONT` 槽位全部 `<=` 各自 `.VH` 上限（`42/45, 43/43, 40/45, 41/41, 40/45, 39/40, 19/19`，`bad_lz=0`，`♥` 经回退字体清晰渲染）；2,002 条剧本指针同步完成；输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,249,216 B`，SHA-256 `67e4daa17f4eb03f0204140454e886e3383c82e70f85857d8ae699f2b217c33e`），`dist/jp_deltas/kyumei_jp_delta.dpd`（`964,424 B`，SHA-256 `9f1eaf3689edf3e1fc63807ab0e4486cd56fc74b6d959598e72c3a91d504e49a`）校验 100% 无损还原原盘 |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已维护 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 同步 `main` 分支（最新核心修复 commit `695582d`；商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| 实体 Android 手机真机验收 / 发布授权 | **待有设备时补验** | **Release 签名 + MuMu 12 模拟器端到端实测已全部通过**；因当前无实体 Android 手机，真机安装与实测待有设备时补验，详见 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **实体 Android 手机真机验收待有设备时补验**：三部曲正式 Release 签名 APK（探索 v1.1.4、究明 v1.1.4、再会 v1.1.2）已完成六维离线审计并通过 MuMu 12（Android 12）静音隐身端到端复测；因当前无实体手机，真实手机上的首启释放耗时、触控手感、外放音频、帧率与长流程存档稳定性待后续有实体设备时补验。
2. **Kirikiri2 / NScripter 样本打包与装机实测待执行**：两套 `arm64-v8a` `.so` 底座已编译落位并通过 ELF64/SHA-256 校验，尚未接入具体合规样本工程做 APK 打包与模拟器/真机运行验收。
3. **《黄昏街道探险队》（《夕闇通り探検隊》）逆向待合入主线**：用户已本地合规入库镜像，工作区存在未提交的 `yuyami_*` 逆向草稿与 3 项草稿单测，待进一步完善容器/脚本/字库解析后再整合入库。

## 四、待核实事项

- 《探索篇》v1.1.4、《究明篇》v1.1.4、《再会篇》v1.1.2 **Release 正式签名包**在实体 Android `arm64-v8a` 手机上的首启 630~750 MB 镜像释放耗时、二次启动秒开、GLES 2.0 画面比例、AudioTrack CD-XA 语音流畅度、多点触控虚拟手柄与记忆卡/即时存档持久化（待有实体手机时补验）。
- 三部曲全流程（含后续章节、全部分支选项及结局）在模拟器/真机上的长期运行表现。
- `kirikiri2` / `nscripter` 底座在真实样本打包及 Android 运行时中的 `DT_NEEDED` 动态加载表现。

## 五、下一步优先级

1. 待具备实体 Android `arm64-v8a` 手机后，直接安装本地 `dist/apk_release/黄昏症候群_*_ZH_arm64_release.apk`（无需再重签）完成实体真机补验。
2. 推进《黄昏街道探险队》（《夕闇通り探検隊》）容器、脚本与字库逆向，待完善后整理入库。
3. 按需使用合规小型 Kirikiri2 / NScripter 样本验证新落位 `.so` 底座的端到端打包与启动。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
