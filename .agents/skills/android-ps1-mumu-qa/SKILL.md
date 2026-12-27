---
name: android-ps1-mumu-qa
description: >-
  Guides silent, hidden MuMu Android emulator verification, Android PS1
  standalone APK rebuilding and 6-point offline auditing, ADB/PowerShell 5.1
  binary screencap workflows, and overlay keyboard focus handling in DuskPort.
  Use when rebuilding, auditing, installing, or running end-to-end QA on PS1
  Android APKs or editing OriginalSettingsOverlay / LauncherActivity input code.
---

# Android PS1 独立包重打与静音隐身 MuMu 验收工作流

本技能沉淀自 DuskPort 对《黄昏症候群》三部曲独立 `arm64-v8a` APK 的构建、六维离线审计、R-011 按键焦点修复与静音隐身 MuMu 12 端到端实测流程。

## 1. 静音隐身 MuMu 验收硬性铁律（严禁违背）

1. **锁定目标实例与启动前静音**：仅使用用户指定的 MuMu 实例（如 `-v 1`）；调用 `launch` 前必须先执行并回读确认 `system_volume_close=true`：
   ```powershell
   & "<MUMU_MANAGER_EXE>" setting -v 1 -k system_volume_close -val true
   & "<MUMU_MANAGER_EXE>" setting -v 1 -k system_volume_close
   ```
2. **全程隐身防弹窗**：`control -v 1 launch` 后立即在轮询循环中每隔 `0.25~0.8s` 持续调用 `control -v 1 hide_window`，直到 `is_android_started: true` 且 `sys.boot_completed == 1`；此后每次截图、安装与启动 App 前再次调用 `hide_window`。
3. **系统级多通道静音**：ADB 就绪后立即执行并核验 `STREAM_MUSIC=0`（每次启动新 App 前复核）：
   ```powershell
   foreach ($s in 3, 1, 2, 5) {
     & $adb -s $serial shell cmd media_session volume --stream $s --set 0
   }
   & $adb -s $serial shell cmd media_session volume --stream 3 --get
   ```
4. **收尾或遇阻必关停并双 `false` 确认**：无论验收通过还是中途遇阻中止，必须立即执行 `control -v 1 shutdown`，并通过 `info -v 1` 确认 `"is_process_started": false` 且 `"is_android_started": false`。

## 2. PowerShell 5.1 + ADB 自动化防坑清单

1. **禁止重定向二进制截屏**：Windows PowerShell 5.1 中禁止用 `>` 重定向 `adb exec-out screencap -p`（会破坏 PNG）；统一通过 Python `subprocess.run([adb, "-s", serial, "exec-out", "screencap", "-p"], capture_output=True)` 检查 `\x89PNG` 魔数后以 `"wb"` 写入会话 `scratch/` 目录，再用 `read_file` 目视核验。
2. **每次 ADB 操作前自动重连**：跨命令执行时 adb daemon 可能断开，封装 helper 在每次操作前调用 `adb connect <ip>:<port>`，避免 `device not found`。
3. **Shell 语法与 `logcat` 扫描**：PowerShell 5.1 禁用 `&&`/`||`，统一使用 `;` 并检查 `$LASTEXITCODE`。每次启动待测 App 前执行 `logcat -c`；测试后导出完整 `logcat -d`，扫描 `non memcard1`、`FATAL EXCEPTION`、`SIGSEGV`、`SIGABRT`、`ANR in com.duskport`，并用 `run-as <pkg> ls -la files/saves` 核验 `card1.srm (131072 B)` 与即时存档槽 `slot_zh_1.state`。
4. **语言偏好复位**：热切换测试后 `duskport_prefs` 会持久化 `game_lang`，收尾前务必切回目标默认语言（如 `zh`），避免下次启动误入日文模式。

## 3. PS1 独立大包重打与六维离线审计

1. **低磁盘空间连续出包**：每个 640~755 MB 独立 APK 打包前清理 `android-shell/app/build/` 并携带 `--clean-staging`；存在 `dist/jp_deltas/*_jp_delta.dpd` 时 `gradle_driver.py` 会自动校验并复用。
2. **六维只读离线校验**（全部 PASS 才允许进入模拟器验收）：
   - `apksigner.bat verify --verbose <apk>`（确认 v2 签名有效）；
   - `aapt2.exe dump badging <apk>`（核对 `package`、`versionCode`、`versionName`、`application-label`）；
   - `zipfile` 确认 `assets/game/game.bin`、`game.cue`、`jp_delta.dpd` 均为 `ZIP_STORED(0)`；
   - 确认 `lib/arm64-v8a/` 双 `.so` 均为 ELF64-AArch64（`\x7fELF`、`class=2`、`machine=183`）且 SHA-256 严格匹配 `android-shell/prebuilt_jniLibs/ps1/arm64-v8a/SHA256SUMS.txt`；
   - 流式比对 APK 内 `game.bin`、`jp_delta.dpd` SHA-256 与本地终盘及 `dist/jp_deltas/*.dpd` 一致，并记录 APK 自身大小与 SHA-256；
   - 必要时（差分补丁或镜像有变更）调用 `verify_ps1_delta()` 确认 100% 字节无损还原原版日文盘。

## 4. Android 叠加层焦点与硬件按键分发规范（R-011 沉淀）

1. 根遮罩 `FrameLayout`、`windowBox` 与 `ScrollView` 必须设置 `isFocusable = false`、`isFocusableInTouchMode = false`，根遮罩加 `descendantFocusability = FOCUS_BLOCK_DESCENDANTS`（保留 `isClickable = true` + `onClose()` 供触屏点外关闭）。
2. 在 `Activity.dispatchKeyEvent(event)` 中、于视图焦点/点击分发之前抢先接管叠加层显示的按键：`ACTION_DOWN` 映射 `DPAD_UP/DOWN` 移选、`LEFT/RIGHT` 切语言、`ENTER/NUMPAD_ENTER/DPAD_CENTER/BUTTON_B` 触发当前项、`BACK/ESCAPE/BUTTON_A` 关闭（加 `repeatCount == 0` 防长按连击），且显示期间 `ACTION_DOWN/UP` 一律 `return true` 防误触与穿透。
3. 叠加层高亮变化时调用 `scrollView.post { scrollView.requestChildRectangleOnScreen(selectedRow, Rect(0, 0, w, h), true) }` 自动滚动露出底部菜单项。

## 5. 验收边界声明

- 只读验收阶段严禁静默修改源码或译文；若测出真实缺陷，先保留截图与 `logcat` 证据并汇报。
- 严格区分 **“MuMu 模拟器实测通过”** 与 **“真实 Android 手机真机待验”**（及 Debug 签名与正式 Release keystore 签名），严禁混淆。
