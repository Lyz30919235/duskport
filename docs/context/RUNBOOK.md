# RUNBOOK.md — 操作步骤、前置条件与验证状态

> 本文档是可执行操作方法的**单一权威来源**。
> **重要声明**：文档中列出的命令仅作为有依据的操作参考，**不构成自动执行授权**；命令已配置不等于执行成功。
> 核验日期：`2026-12-22`（范围：本机 Windows PowerShell 5.1；注意 PowerShell 5.1 禁用 `&&`/`||`，请使用 `;`）。

## 一、已在本机验证通过的操作

### 1. 环境初始化与回归测试
- 前置条件：本机已安装 Python 3.11+。
- 执行命令：
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -e ".[dev]"
  .\.venv\Scripts\pytest.exe -v
  ```
- 已验证结果（`2026-12-20`）：依赖安装成功，测试 **`32 passed`**。

### 2. 环境诊断与资产库查看
- 执行命令：
  ```powershell
  .\.venv\Scripts\duskport.exe doctor
  .\.venv\Scripts\duskport.exe list
  ```
- 已验证结果（`2026-12-20`）：正常退出（退出码 `0`），正确显示本机工具状态及已入库三部《黄昏症候群》。

### 3. 本地游戏入库、引擎扫描与全量解包
- 前置条件：合法获取的本地游戏压缩包或目录，且磁盘剩余空间充裕。
- 执行命令：
  ```powershell
  .\.venv\Scripts\duskport.exe ingest ".\<游戏压缩包或目录>" --title "<中文标题>"
  .\.venv\Scripts\duskport.exe scan "<game_id>"
  .\.venv\Scripts\duskport.exe extract "<game_id>"
  ```
- 已验证范围（`2026-12-20`）：三部《黄昏症候群》完成 `ingest` 与 `scan`；《探索篇》完成完整 `extract`（101 个文件、25/25 `.CDB` 解包无错）。

### 4. 《黄昏症候群探索篇》序章字库导出与剧本解码
- 前置条件：已完成对应 `game_id` 的 `extract`。
- 执行命令：
  ```powershell
  .\.venv\Scripts\duskport.exe ps1-twilight "黄昏症候群探索篇_ebc99779"
  ```
- 已验证结果（`2026-12-20`）：成功产出 `kfont_000_sheet.png`、`kfont_000.tbl.json`、`cap0_ir.jsonl` 与零 `<XXX>` 残留的 `cap0_preview.txt`（311 条）。

## 二、已配置但尚未在本机完成执行的操作

### 5. 使用外部 API Key 跑独立 CLI 翻译
- 状态：**未在本机执行**（当前使用 Antigravity 内置氦模型完成序章精翻，未创建 `.env`）。
- 前置条件：将 `.env.example` 复制为 `.env` 并填入 `DUSKPORT_LLM_API_KEY`、`DUSKPORT_LLM_BASE_URL`、`DUSKPORT_LLM_MODEL`。
- 命令：
  ```powershell
  .\.venv\Scripts\duskport.exe translate "<game_id>" --limit 50
  .\.venv\Scripts\duskport.exe qa "<game_id>"
  ```

### 6. 《探索篇》全盘与序章无损中文镜像重建（`duskport ps1-rebuild-iso`）
- 状态：**已在本机执行并通过最终 `.bin` 端到端解包校验**（`2026-12-20`）；**尚未在 PS1 模拟器中完成启动与人眼字效验收**。
- 前置条件：已安装开源 `mkpsxiso v2.30`（含 `dumpsxiso` 与 `mkpsxiso`），本地存在原版镜像及补丁目录 `dist/黄昏症候群探索篇_full_zh/`（全盘 7 个 `.CDB`）或 `dist/黄昏症候群探索篇_cap0_zh/`（序章修复版）。
- 命令（全盘 6 章版）：
  ```powershell
  .\.venv\Scripts\duskport.exe ps1-rebuild-iso "黄昏症候群探索篇_ebc99779" --overlay "dist\黄昏症候群探索篇_full_zh" --out-dir "dist\黄昏症候群探索篇_full_zh" --name "黄昏症候群 探索篇 (ZH-FULL)" --reuse-dump
  ```
- 已验证结果（`2026-12-20`）：生成 `dist/黄昏症候群探索篇_full_zh/黄昏症候群 探索篇 (ZH-FULL).bin`（`636,540,576 B`）与规范化 `.cue`；保留 `<license>` 与全部 50 个 `mixed` 音视频文件（`data: 51, mixed: 50`），总文件数 `101`，`BOOT=SLPS_001.02`；直接从最终 `.bin` 解包校验全部 7 个 `.CDB`（`KFONT.CDB` + 6 个章节 `LINK.CDB`）SHA-256 100% 一致，6 个 `KFONT` 槽位均 `<= 52` 扇区（`40/49/52/45/48/33`，零 `>=0xE0` 坏指令），10 个剧本块 **4,692/4,692 行**往返解码逐字一致；同步刷新修复版 `黄昏症候群 探索篇 (ZH-CAP0).bin/.cue`。
- 待完成验收：在 DuckStation / RetroArch 等 PS1 模拟器加载 `.cue` 启动并抽检全部 6 章，人工确认中文字形、描边、断行及对话推进正常。

### 7. Android 最小环境、云端 `.so` 底座与 Gradle Wrapper
- 状态：**PS1 `arm64-v8a` 已在本机与 GitHub Actions 验证通过**（`2026-12-22`）；Kirikiri2 / NScripter 底座尚未触发云端编译。
- 本机最小 Android SDK 34（官方 Command-line Tools `24.0.0`，注意新版 `android.exe` 使用 `/` 分隔包名）：
  ```powershell
  $sdkRoot = "$env:LOCALAPPDATA\Android\Sdk"
  & "$sdkRoot\cmdline-tools\latest\bin\android.exe" --no-metrics --sdk="$sdkRoot" sdk install "platforms/android-34" "build-tools/34.0.0" "platform-tools"
  ```
- 云端 CI 构建（`android-shell/native/**`、`build_runtimes.sh` 或工作流变更推送 `main` 时自动触发 `ps1/arm64-v8a` 与主机 C++ `test_delta_host` 自测，也可手动 `workflow_dispatch`）：
  - Run `51031293366` 已全绿并发布公开 prerelease `runtime-ps1-arm64-v8a`（含 `libpcsx_rearmed_libretro_android.so`、`libduskport_libretro_bridge.so` 与 `SHA256SUMS.txt`），下载校验后解压至 `android-shell/prebuilt_jniLibs/ps1/arm64-v8a/`。
- `android-shell/` 已内置 Gradle 8.9 Wrapper（`gradlew` / `gradlew.bat` / `gradle/wrapper/`），无需系统全局安装 Gradle。

### 8. Android APK 预备与真实构建（含 PS1 三部曲双语独立 APK v1.1.0）
- 仅预备配置（已在合成测试与 CLI E2E 验证）：
  ```powershell
  .\.venv\Scripts\duskport.exe build-apk "<game_id>" --mode auto --prepare-only
  ```
- 真实构建 PS1 `standalone` 双语独立 APK（内置 0.6~1.4 MB `jp_delta.dpd` 差分补丁与 1:1 原作风格设置界面；**已于 `2026-12-22` 完成三部曲 v1.1.0 构建、v2 签名、ELF64 AArch64、`ZIP_STORED` 与双语双 SHA-256 校验；尚未在真机实测验收**）：
  ```powershell
  .\.venv\Scripts\duskport.exe build-apk "黄昏症候群探索篇_ebc99779" --mode standalone --build-type Debug --source-dir "dist\黄昏症候群探索篇_full_zh" --jp-source-bin "workspace\games\黄昏症候群探索篇_ebc99779\raw\黄昏症候群 探索篇 (Japan).bin" --ui-theme twilight_human --app-id "com.duskport.twilight_tansaku" --app-name "黄昏症候群 探索篇" --version-code 2 --version-name "1.1.0" --out-apk "dist\apk\黄昏症候群_探索篇_ZH_arm64.apk" --clean-staging
  .\.venv\Scripts\duskport.exe build-apk "黄昏症候群究明篇_5d55b8a1" --mode standalone --build-type Debug --source-dir "dist\黄昏症候群究明篇_full_zh" --jp-source-bin "workspace\games\黄昏症候群究明篇_5d55b8a1\raw\黄昏症候群 究明篇 (Japan).bin" --ui-theme twilight_human --app-id "com.duskport.twilight_kyumei" --app-name "黄昏症候群 究明篇" --version-code 2 --version-name "1.1.0" --out-apk "dist\apk\黄昏症候群_究明篇_ZH_arm64.apk" --clean-staging
  .\.venv\Scripts\duskport.exe build-apk "黄昏症候群再会篇_a06871ff" --mode standalone --build-type Debug --source-dir "dist\黄昏症候群再会篇_full_zh" --jp-source-bin "workspace\games\黄昏症候群再会篇_a06871ff\raw\黄昏症候群 再会篇 (Japan).bin" --ui-theme twilight_spike --app-id "com.duskport.twilight_saikai" --app-name "黄昏症候群 再会篇" --version-code 2 --version-name "1.1.0" --out-apk "dist\apk\黄昏症候群_再会篇_ZH_arm64.apk" --clean-staging
  ```
- 打包说明：`duskport build-apk` 会自动过滤研发报告、规范化非 ASCII 单轨 `.bin/.cue` 为 `game.bin` / `game.cue`，并在提供 `--jp-source-bin` 时复用或生成 `jp_delta.dpd`（每次强制校验 100% 还原 SHA-256 匹配原版日文盘）。
- APK 只读审计：使用 `build-tools/34.0.0/apksigner.bat verify --verbose`、`aapt2.exe dump badging` 及 Python `zipfile` 流式校验双 `.so` ELF 头、`ZIP_STORED(0)`、`game.bin` 与 `jp_delta.dpd` SHA-256。

### 9. 每次改动后的本地 Git 提交与 GitHub 公共仓库推送
- 前置条件：确认远程 `origin` 已绑定为您的 GitHub 公共仓库且本机认证有效。
- 命令：
  ```powershell
  git status --short
  git add .
  git commit -m "<简明中文提交说明>"
  git push -u origin main
  ```
- 安全检查：每次提交前必须人工/脚本核对 `git status --short` 中不含 `.env`、密钥、`workspace/`、`dist/` 或任何 `*.zip`/`*.bin`/`*.cue`/`*.iso`/`*.cdb`。
