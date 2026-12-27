# NOW.md — 当前状态与接续入口

> 本文档是当前目标、进展、阻塞、下一步与证据入口的**单一权威来源**。接续任务时读取；状态实质变化时直接修订本文件，不堆叠矛盾快照。
> 核验日期：`2026-12-27`（对象：DuskPort v0.1.0 工具链、R-011 键盘焦点修复、三款新版独立 APK 静音隐身 MuMu 1 号实例 Android 12 复测及回归验证；详见本页与 [RISKS.md](RISKS.md)）。

## 一、当前目标

1. 维护 DuskPort 合规、自研可控的早期日本视觉小说/主机 ADV 汉化与 Android APK 转译工具链。
2. 推进《黄昏症候群》三部曲本地汉化与 Android 独立移植（**已完成 R-011 叠加层键盘焦点修复并升级重打三款 APK：探索篇 v1.1.3 `versionCode=5`、究明篇 v1.1.3 `versionCode=5`、再会篇 v1.1.2 `versionCode=4`；三作均通过离线校验与静音隐身 MuMu 1 号实例复测**，并如实记录复测中捕获的《探索篇》`CAP0` 局部漏提取缺陷 R-012），下一步推进 R-012 专项排查与真实 Android 手机真机验收。
3. 建立并维持精简可接续的基础文档体系，每次实质改动同步提交 Git 与 GitHub 公共仓库（见 [../../AGENTS.md](../../AGENTS.md)）。

## 二、已验证进展（区分完成层级）

| 事项 | 状态层级 | 证据与范围（核验日期：`2026-12-27`） |
| :--- | :--- | :--- |
| DuskPort 核心工具链（入库 / Kirikiri2 / NScripter / 翻译 QA / Android 打包路由） | 代码完成 + 测试通过 | `.\.venv\Scripts\pytest.exe -v` 含 **60 项测试全部通过**（3.41s，含 `test_twilight_script_0x8900_narration_and_0x8200_choices`；工作区另有 3 项未跟踪的 `yuyami` 草稿测试一并计入）；`duskport doctor` 正常，PS1 底座已就绪 |
| Android PS1 `standalone` 运行时与双语虚拟光驱 / R-011 键盘焦点修复 | 代码完成 + CI `.so` 重建 + 模拟器实测通过 | `ps1_bridge.cpp`（commit `695582d`）补齐 `pcsx_rearmed_memcard1="libretro"` / `pcsx_rearmed_memcard2="none"` 与 `GET_DISK_CONTROL_INTERFACE_VERSION=0`；`TouchOverlayView.kt` 对 `menuBtn` 设 `isFocusable=false`。本次修复 R-011：`OriginalSettingsOverlay.kt` 根遮罩/`windowBox`/`ScrollView` 设 `isFocusable=false` 与 `descendantFocusability=FOCUS_BLOCK_DESCENDANTS` 并补充选中行自动滚动；`LauncherActivity.kt` 新增 `dispatchKeyEvent` 抢先分发叠加层方向/左右切语言/回车确认/`BACK` 关闭（带 `repeatCount == 0` 防连击），三作静音隐身 MuMu 1 实测全通；新版 `arm64-v8a` 双 `.so`（`libpcsx_rearmed_libretro_android.so` `1,590,616 B`、`libduskport_libretro_bridge.so` `1,910,664 B`）已落位 |
| 《黄昏症候群》三部曲双语独立 `arm64-v8a` Android APK（探索 **v1.1.3 `vc=5`**、究明 **v1.1.3 `vc=5`**、再会 **v1.1.2 `vc=4`**，输出于本地 `dist/apk/`，严禁入库） | 构建 + 签名 + `ZIP_STORED` + SHA-256 + `DPD1` 还原 + **MuMu 模拟器复测通过**（真实手机真机待验） | 产物哈希：探索篇 `641,568,719 B`（SHA-256 `4db2aedb9fa12a86f659ed0d627ccfe521e727f25cc0e45b38cdb38d6e03c352`）、究明篇 `752,570,311 B`（`98d81d2b18f502a9bcea5d1f6102e04e2c39d863aff2eb00112250f4422babc7`）、再会篇 `694,045,979 B`（`3cf087402007ce3fd29d45816217e9635fd34cfe10f2bf4fd3c6b224940b15e3`）。`2026-12-27` 静音隐身 MuMu 1 号实例（Android 12、`arm64-v8a`，全程 `system_volume_close=true`、`hide_window`、`STREAM_MUSIC=0`，结束已关停并验证双 `false`）复测：三份 `logcat`（共 8,040 行）零 `non memcard1`、零 `FATAL`/崩溃/ANR，三作均验证 `card1.srm (131,072 B)` 与 `slot_zh_1.state (4,456,448 B)` 正常、`game_lang=zh`。分作要点：《探索篇》v1.1.3 通过 R-011（`BACK` 开菜单 → `DPAD_DOWN` + `ENTER` 存槽 1 菜单不关 + `BACK` 关闭；`DPAD_DOWN×4` + `ENTER` 读档正常），从 2F 绕远路经开放楼梯上 3F 进入女厕所闹鬼隔间（自动推进于 `seg038` 第一项进入 `seg041` `A 「开灯吧 / B 「不开也行` 二选一清晰无空白无溢出，选 `A` 正常跳转至 `由加里「啊，麻烦你了，拜托`），**另如实发现两处同源漏提取瑕疵见 [RISKS.md](RISKS.md) R-012**；《究明篇》v1.1.3 标题 `開始 / 準備` 无记忆卡报错，游戏内 `KEYCODE_ENTER` 不误弹菜单，菜单内 `DPAD_DOWN` + `ENTER` 存槽 1 不关菜单并弹 Toast，`DPAD_UP` + `DPAD_RIGHT` 硬件键盘往返热切语言（`jp=1` / `jp=0` 日志正常且留回 `zh`）；《再会篇》v1.1.2 START 直达 `開始 / 準備` 无阻塞，`twilight_spike` 深蓝暗夜设置界面 `DPAD_DOWN` + `ENTER` 存槽 1 不关菜单、连按 `DPAD_DOWN` 自动滚动到底部露出「声音输出 / 返回标题画面 / 返回游戏」、`BACK` 正常关闭 |
| PS1 核心逆向引擎与无损光盘重建链（`exe_font_table.py`、`kfont.py`、`twilight_script.py`、`tim.py`、`disc_rebuild.py`） | 代码完成 + 测试通过 + 实盘验证 | R-010 扩展 `twilight_script.py`（`_CTRL_TEXT_START_HI = {0x82, 0x83, 0x89, 0x8D}`、`_CTRL_TEXT_PAGE_BREAK_HI = {0x86}`、`_CTRL_TEXT_END_HI = {0x8A, 0xA8, 0xFF}`，过滤纯空格填充且遇起点码先 flush 不吞后续对话，识别 `0x98xx+0x8200` 选项为 `choice`）；继续覆盖全部 13 个 `CAP*.EXE` 的 `FontEntry` + `ScriptSegEntry`（`<III`，基址 `0x801F0000`）双表同步与真实 `.VH` 扇区上限校验；详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群再会篇》（`SLPS_028.50`）全盘 14 组 / 8,243 条消息精翻、14 组中文字库重建、`TWILIGHT` 19 张关键日文 UI TIM 汉化与完整中文 PS1 镜像 | 最终 `.bin` 联合校验通过 + **MuMu 模拟器启动/对白/热切换实测通过** | `dist/黄昏症候群再会篇_full_zh/黄昏症候群 再会篇 (ZH-FULL).bin/.cue`（`688,303,392 B`，光盘内容较 v1.1.0 未变）；v1.1.1 仅更新运行库桥接以启用 `memcard1=libretro`；51/51 批精翻零误差、19/19 UI TIM 一致；MuMu 实测标题 START 直达 `開始 / 準備`、第一章中文对话清晰、`jp=1` 热切换恢复 `131,072 B` 记忆卡 |
| 《黄昏症候群》三部曲本地入库与引擎识别 | 本地执行验证 | 均识别为 `ps1`；前两部高度同源（Human LZ/`.CDB`），第三部为 Spike 单 EXE + 4 大无扩展名包，详见 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md) |
| 《黄昏症候群探索篇》v4（R-010 修复）全盘 6 章 / 10 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.2 实测通过** | **6,689/6,689 条**往返一致（严格复用既有 4,692 条，新增 950 条自动标点与 1,047 条实义 `0x8900`/`0x8200`/`0x8600` 段落，QA `errors=0, warnings=0`）；6 个 `KFONT` 槽位全部 `<= 45` 扇区（`44/44/45/41/45/40`，`0` 坏指令）；1,321 条剧本指针同步完成；输出 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin/.cue`（`636,507,648 B`，SHA-256 `ea898bcdf455e53bf364c3287ec1e06da34ebfbcaa01820f1100d38a66b72c5b`），`dist/jp_deltas/tansaku_jp_delta.dpd`（`704,402 B`，SHA-256 `c4fb2a3bb469b7f735ec1ca6874a39b6d2d3845f093ff7ed015e828f70945085`）校验无损还原原盘；MuMu v1.1.2 实测校舍开场文字清晰、中日热切换往返（`jp=1`/`jp=0`）通过、无 `non memcard1 config?` |
| 《黄昏症候群究明篇》v4（R-010 修复）全盘 7 章 / 13 剧本块精翻、`FontEntry` + `ScriptSegEntry` 双表同步与完整中文 PS1 镜像 | 最终 `.bin` 直读审计通过 + `DPD1` 差分通过 + **MuMu v1.1.2 实测通过** | **8,638/8,638 条**往返一致（严格复用既有 6,764 条，新增 369 条自动标点与 1,505 条实义 `0x8900`/`0x8200`/`0x8600` 段落，`cap8` 仅收敛新增 37 条低频词压进 `41/41` 扇区，QA `errors=0, warnings=0`）；7 个 `KFONT` 槽位全部 `<=` 各自 `.VH` 上限（`42/45, 43/43, 40/45, 41/41, 40/45, 39/40, 19/19`，`0` 坏指令）；2,002 条剧本指针同步完成；输出 `dist/黄昏症候群究明篇_full_zh/黄昏症候群 究明篇 (ZH-FULL).bin/.cue`（`747,249,216 B`，SHA-256 `1ade4ed68ae9698031cf138ce7b71ca7b504c41260e0bd279e77e27e8823d254`），`dist/jp_deltas/kyumei_jp_delta.dpd`（`964,424 B`，SHA-256 `9f1eaf3689edf3e1fc63807ab0e4486cd56fc74b6d959598e72c3a91d504e49a`）校验无损还原原盘；MuMu v1.1.2 实测 `CAP5 seg 0`（`A 「前情回顾` / `B 「调查开始`）与 `seg 2`/`seg 3` 桌照回忆旁白清晰完整零空白零错字、中日热切换往返（`jp=1`/`jp=0`）通过、无 `non memcard1 config?` |
| Workspace Skill 与基础文档护栏 | 完成并通过核验 | 已维护 `.agents/skills/ps1-twilight-localization/SKILL.md` 并同步 `AGENTS.md` 第六节端到端校验护栏 |
| 本地 Git 与 GitHub 公共仓库同步 | 已完成并核验 | 公共仓库 `https://github.com/Lyz30919235/duskport` 同步 `main` 分支（最新核心修复 commit `695582d`；商业镜像/归档/秘密/`workspace/`/`dist/` 严格排除） |
| 真实 Android 手机真机验收 / 发布授权 | **尚未完成** | 模拟器已验证通过，真机与正式 Release 签名尚未执行，详见 [RISKS.md](RISKS.md) |

## 三、当前阻塞

1. **真实 Android 手机真机验收待执行**：三部新版 APK（探索 v1.1.3、究明 v1.1.3、再会 v1.1.2）虽已通过 MuMu Android 12（`arm64-v8a`）静音隐身复测，但尚未在真实 Android 手机上验证首启释放耗时、触控手感、外放音频、帧率与长流程存档稳定性；对外分发前仍需正式 Release keystore 签名。
2. **《探索篇》`CAP0` 局部漏提取缺陷待排查修复（R-012）**：`2026-12-27` 实测捕获 `CAP0 seg015:t16` 与 `seg021:t09` 两处同源截断漏提取（渲染为中日混杂字库错位），待后续专项修复 `twilight_script.py` 并增量重出镜像/APK。
3. **其他引擎 Android 运行时待编译**：`Kirikiri2`（`libkrkrsdl2.so`）与 `NScripter`（`libonscripter.so`）底座尚未在 GitHub Actions 触发编译（PS1 双 `.so` 与本机最小 Android SDK 34 已就绪）。
4. **《黄昏街道探险队》（《夕闇通り探検隊》）资源**：属受版权保护的商业 PS1 游戏，按合规规则不代寻/下载，待用户通过合法途径自行提供本地镜像。

## 四、待核实事项

- 《探索篇》v1.1.3、《究明篇》v1.1.3、《再会篇》v1.1.2 在真实 Android `arm64-v8a` 手机上的首启 630~750 MB 镜像释放耗时、二次启动秒开、GLES 2.0 画面比例、AudioTrack CD-XA 语音流畅度、多点触控虚拟手柄与记忆卡/即时存档持久化。
- 三部曲全流程（含后续章节、分支选项、定格核验《探索篇》`seg038` 三选一文本本身及结局）在模拟器/真机上的长期运行表现。

## 五、下一步优先级

1. 专项排查并修复 **R-012**（`twilight_script.py` 在 `CAP0 seg015:t16` / `seg021:t09` 及全盘同型控制符截断处漏提取）。
2. 将本地 `dist/apk/黄昏症候群_*_ZH_arm64.apk` 安装至真实 Android `arm64-v8a` 手机完成真机验收；若需对外分发，另行准备正式 Release keystore 签名。
3. 按需在 GitHub Actions 触发 `engine=kirikiri2` / `nscripter` 编译以补齐其余两套 Android 原生底座。

## 六、关键证据入口

- 三部曲逆向对比与《究明篇》实证报告：[PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)
- 项目结构与版本映射：[MAP.md](MAP.md)
- 操作与验证步骤：[RUNBOOK.md](RUNBOOK.md)
- 已确认决策：[DECISIONS.md](DECISIONS.md)
- 风险与验证缺口：[RISKS.md](RISKS.md)
- 阶段历史索引：[history/README.md](history/README.md)
