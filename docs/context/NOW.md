# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-29`（对象：DuskPort v0.1.0 工具链、三引擎 Android 原生 `.so` 底座云端并行编译落位与 `duskport doctor` 全绿验证、`workspace/` 卫生瘦身，以及 R-012 根治后的三部曲 APK 实测结论；详见本页与 [RISKS.md](RISKS.md)）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化与 Android 独立移植（**已完成 R-012 同源内联演出控制码漏提取与 `♥`/`♪` 缺字豆腐块根治，升级重出探索/究明 v5 终盘、DPD1 差分与两款独立 APK：探索篇 v1.1.4 `versionCode=6`、究明篇 v1.1.4 `versionCode=6`，再会篇维持 v1.1.2 `versionCode=4`；三作均已通过六维离线审计与静音隐身 MuMu 1 号实例实测**），下一步推进真实 Android 手机真机验收。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-29`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 + 三引擎底座落位 | `.\.venv\Scripts\pytest.exe -v` 含 **62 项测试全部通过**（2.06s，含 `test_twilight_script_0x8900_narration_and_0x8200_choices`、`test_twilight_script_inline_stage_controls_r012`、`test_kfont_symbol_fallback_avoids_notdef_tofu`；工作区另有 3 项未跟踪的 `yuyami` 草稿测试一并计入）；`duskport doctor` 显示 **`kirikiri2`、`nscripter`、`ps1` 三套 `arm64-v8a` 底座全部已就绪** |
| Android Kirikiri2 / NScripter 原生 `arm64-v8a` `.so` 底座 | 云端交叉编译 + ELF64/SHA-256 离线校验通过（样本打包与装机实测待执行） | `2026-12-29`：完善 `android-shell/scripts/build_runtimes.sh` 与 `.github/workflows/build-android-runtimes.yml` 三引擎并行矩阵（commit `185c8f0`，Actions Run `52552521846` 全绿），从开源上游 `krkrsdl2/krkrsdl2` 与 `YuriSizuku/OnscripterYuri` 交叉编译并发布预发行归档，已拉取落位至 `android-shell/prebuilt_jniLibs/`（被 `.gitignore` 排除不入库）：`kirikiri2/arm64-v8a`（`libkrkrsdl2.so` `38,000,952 B`、`libSDL2.so` `6,137,008 B`）与 `nscripter/arm64-v8a`（`libonscripter.so` `2,428,152 B` 及 7 个伴生 SDL2/lua/bz2/jpeg `.so`），全部通过 ELF64-AArch64 与 `SHA256SUMS.txt` 校验 |
| Android PS1 `standalone` 运行时与双语虚拟光驱 / R-011 键盘焦点修复 | 代码完成 + CI `.so` 重建 + 模拟器实测通过 | `ps1_bridge.cpp`（commit `695582d`）补齐 `pcsx_rearmed_memcard1="libretro"` / `pcsx_rearmed_memcard2="none"` 与 `GET_DISK_CONTROL_INTERFACE_VERSION=0`；`TouchOverlayView.kt` 对 `menuBtn` 设 `isFocusable=false`。R-011 修复：`OriginalSettingsOverlay.kt` 根遮罩/`windowBox`/`ScrollView` 设 `isFocusable=false` 与 `descendantFocusability=FOCUS_BLOCK_DESCENDANTS` 并补充选中行自动滚动；`LauncherActivity.kt` 覆写 `dispatchKeyEvent` 抢先分发叠加层方向/左右切语言/回车确认/`BACK` 关闭（带 `repeatCount == 0` 防连击），三作静音隐身 MuMu 1 实测全通；新版 `arm64-v8a` 双 `.so`（`libpcsx_rearmed_libretro_android.so` `1,590,616 B`、`libduskport_libretro_bridge.so` `1,910,664 B`）已落位 |
| 《黄昏症候群》三部曲双语独立 `arm64-v8a` Android APK（探索 **v1.1.4 `vc=6`**、究明 **v1.1.4 `vc=6`**、再会 **v1.1.2 `vc=4`**，输出于本地 `dist/apk/`，严禁入库） | 构建 + 签名 + `ZIP_STORED` + SHA-256 + `DPD1` 还原 + **MuMu 模拟器实测通过**（真实手机真机待验） | 产物哈希：探索篇 v1.1.4 `641,547,359 B`（SHA-256 `cb01fdca533243bb14359824410149ecc182c53918ad89526df44852764dbe6d`）、究明篇 v1.1.4 `752,570,307 B`（`6ae2478b76ee26a2023c88aba5ead17fa49e6bdb5fbcb81c1085410eca558cb3`）、再会篇 v1.1.2 `694,045,979 B`（`3cf087402007ce3fd29d45816217e9635fd34cfe10f2bf4fd3c6b224940b15e3`）。均通过 `apksigner v2`、`aapt2 dump badging`、`game.bin`/`game.cue`/`jp_delta.dpd` `ZIP_STORED(0)`、双 `.so` ELF64/SHA-256 与大文件 SHA-256 六维离线审计。`2026-12-28` 静音隐身 MuMu 1 号实例（Android 12、`arm64-v8a`，全程 `system_volume_close=true`、`hide_window`、流 `3/1/2/5=0`，全新开局不加载旧 `.state`，结束已关停并双 `false` 确认）实测：两份 `logcat`（共 2,693 行）零 `non memcard1`、零 `FATAL`/崩溃/ANR，两作均验证 `card1.srm (131,072 B)` 正常写入。分作实测要点：《探索篇》v1.1.4 实机验证 R-012 根治——`CAP0 seg015:t16` 清晰渲染 `千里「不过，真的没问题吗 / 做这种事……`，`CAP0 seg021:t09` 清晰渲染 `美香「娇俏…可爱…小甜心♥`（经 `kfont.py` 自动符号回退，实心桃心 `♥` 清晰饱满无豆腐块）及同段 `美香「就是稍微调皮一下嘛 / 别生气啦`、`千里「由加里，我感觉到了哦 / 这栋校舍里，还有谁在……`，3F 女厕所闹鬼隔间 `seg042` 选项框（`A 「算了，回去吧 / B 「真没办法，做吧`）与选中 `A` 跳转分支（`由加里「果然还是太蠢了，回去吧` 与美香劝留对话）清晰无溢出；《究明篇》v1.1.4 实机验证 `CAP5 seg 0`（`A 「前情回顾 / B 「调查开始`）及选 `A` 后桌照开场回忆对话清晰完整无记忆卡报错；《再会篇》v1.1.2 沿用 `2026-12-27` 静音隐身 MuMu 1 复测通过结果 |
| PS1 核心逆向引擎与无损光盘重建链（`exe_font_table.py`、`kfont.py`、`twilight_script.py`、`tim.py`、`disc_rebuild.py`） | 代码完成 + 测试通过 + 实盘验证 | R-010/R-012 完善 `twilight_script.py`（依据 `CAP0.EXE`/`CAP5.EXE` 反汇编补齐 `_CTRL_INLINE_KEEP_TEXT_HI = range(0xC1, 0xDA) | {0x8B, 0x8C, 0x8E, 0x8F}` 与 `_ctrl_extra_words()` 变长参数消费，内联演出控制码执行后保持 `in_text=True`）；`kfont.py` 新增 `_resolve_font_for_char()` `.notdef` 豆腐块检测与自动符号回退（优先 `YuGothR.ttc` 等），杜绝 `♥`/`♪` 缺字；覆盖全部 13 个 `CAP*.EXE` `FontEntry` + `ScriptSegEntry` 双表同步与真实 `.VH` 扇区上限校验；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）全盘 14 组 / 8,243 条消息精翻、14 组中文字库重建、`TWILIGHT` 19 张关键日文 UI TIM 汉化与完整中文 PS1 镜像 | 最终 `.bin` 联合校验通过 + **MuMu 模拟器启动/对白/热切换实测通过** | `dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，光盘内容较 v1.1.0 未变）；v1.1.1 仅更新运行库桥接以启用 `memcard1=libretro`；51/51 批精翻零误差、19/19 UI TIM 一致；MuMu 实测标题 START 直达 `開始 / 準備`、第一章中文对话清晰、`jp=1` 热切换恢复 `131,072 B` 记忆卡 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》v5（R-012 根治）全盘 6 章 / 10 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.4 实测通过** | **6,905/6,905 条**终盘直读往返 EXACT（100% 零失配复用 v4 的 6,689 条 + 59 自动标点 + 157 实义，QA `errors=0, warnings=0`，零假名/零 `・`）；6 个 `KFONT` 槽位全部 `<= 45` 扇区（`44/45, 45/45, 43/45, 41/45, 45/45, 40/45`，`bad_lz=0`，`♥`/`♪` 经回退字体清晰渲染）；1,321 条剧本指针同步完成；输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,500,592 B`，SHA-256 `b637bcdff461bcb316c03637145c6055fff14638b10f5200d05d48fd53f783fd`），`dist/jp_deltas/tansaku_jp_delta.dpd`（`690,095 B`，SHA-256 `06e4ce5e32857f8b80c2a23fb6ce9f17290f2f2c6ba3d77d8358f1d70835d2f5`）校验 100% 无损还原原盘 |
| 《黄昏症候群究明篇》v5（R-012 根治）全盘 7 章 / 13 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.4 实测通过** | **8,735/8,735 条**终盘直读往返 EXACT（100% 零失配复用 v4 的 8,638 条 + 1 自动标点 + 96 实义，QA `errors=0, warnings=0`，零假名/零 `・`）；7 个 `KFONT` 槽位全部 `<=` 各自 `.VH` 上限（`42/45, 43/43, 40/45, 41/41, 40/45, 39/40, 19/19`，`bad_lz=0`，`♥` 经回退字体清晰渲染）；2,002 条剧本指针同步完成；输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,249,216 B`，SHA-256 `67e4daa17f4eb03f0204140454e886e3383c82e70f85857d8ae699f2b217c33e`），`dist/jp_deltas/kyumei_jp_delta.dpd`（`964,424 B`，SHA-256 `9f1eaf3689edf3e1fc63807ab0e4486cd56fc74b6d959598e72c3a91d504e49a`）校验 100% 无损还原原盘 |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已维护 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 同步 `main` 分支（最新核心修复 commit `695582d`；商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| 真实 Android 手机真机验收 / 发布授权 | **尚未完成** | 模拟器已验证通过，真机与正式 Release 签名尚未执行，详见 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **真实 Android 手机真机验收待执行**：三部新版 APK（探索 v1.1.4、究明 v1.1.4、再会 v1.1.2）虽已通过 MuMu Android 12（`arm64-v8a`）静音隐身复测，但尚未在真实 Android 手机上验证首启释放耗时、触控手感、外放音频、帧率与长流程存档稳定性；对外分发前仍需正式 Release keystore 签名。
2. **Kirikiri2 / NScripter 样本打包与装机实测待执行**：两套 `arm64-v8a` `.so` 底座已编译落位并通过 ELF64/SHA-256 校验，尚未接入具体合规样本工程做 APK 打包与模拟器/真机运行验收。
3. **《黄昏街道探险队》（《夕闇通り探検隊》）逆向待合入主线**：用户已本地合规入库镜像，工作区存在未提交的 `yuyami_*` 逆向草稿与 3 项草稿单测，待进一步完善容器/脚本/字库解析后再整合入库。

## 四、待核实事项

- 《探索篇》v1.1.4、《究明篇》v1.1.4、《再会篇》v1.1.2 在真实 Android `arm64-v8a` 手机上的首启 630~750 MB 镜像释放耗时、二次启动秒开、GLES 2.0 画面比例、AudioTrack CD-XA 语音流畅度、多点触控虚拟手柄与记忆卡/即时存档持久化。
- 三部曲全流程（含后续章节、全部分支选项及结局）在模拟器/真机上的长期运行表现。
- `kirikiri2` / `nscripter` 底座在真实样本打包及 Android 运行时中的 `DT_NEEDED` 动态加载表现。

## 五、下一步优先级

1. 将本地 `dist/apk/黄昏症候群_*_ZH_arm64.apk` 安装至真实 Android `arm64-v8a` 手机完成真机验收；若需对外分发，另行准备正式 Release keystore 签名。
2. 推进《黄昏街道探险队》（《夕闇通り探検隊》）容器、脚本与字库逆向，待完善后整理入库。
3. 按需使用合规小型 Kirikiri2 / NScripter 样本验证新落位 `.so` 底座的端到端打包与启动。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
