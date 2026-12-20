# RUNBOOK.md — 操作步骤、前置条件与验证状态

> 本文档是可执行操作方法的**单一权威来源**。
> **重要声明**：文档中列出的命令仅作为有依据的操作参考，**不构成自动执行授权**；命令已配置不等于执行成功。
> 核验日期：`2026-12-20`（范围：本机 Windows PowerShell 5.1；注意 PowerShell 5.1 禁用 `&&`/`||`，请使用 `;`）。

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

### 7. Android 环境引导与运行时 `.so` 底座编译
- 状态：**未执行**（本机暂缺 Android SDK/NDK、`CMake`、`Ninja` 与 `Gradle`）。
- 本地检查命令（仅检查与提示安装指令）：
  ```powershell
  .\android-shell\scripts\setup_windows_env.ps1
  ```
- 云端 CI 构建（需先推送至 GitHub 公共仓库）：在 GitHub Actions 中手动触发 `.github/workflows/build-android-runtimes.yml`，选择 `engine`（`all` / `kirikiri2` / `nscripter` / `ps1`）与 `abi`（默认 `arm64-v8a`），下载产物并解压至 `android-shell/prebuilt_jniLibs/`。
- 注意：`build-android-runtimes.yml` 尚未在真实 GitHub 仓库上触发运行过（已配置 ≠ 执行成功）。

### 8. Android APK 预备与真实构建
- 仅预备配置（已在合成测试与 CLI E2E 验证）：
  ```powershell
  .\.venv\Scripts\duskport.exe build-apk "<game_id>" --mode auto --prepare-only
  ```
- 真实构建（**未执行**，依赖 `ANDROID_HOME`、Gradle 及对应 `.so` 底座）：
  ```powershell
  .\.venv\Scripts\duskport.exe build-apk "<game_id>" --mode auto --build-type Debug
  ```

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
