# DuskPort

早期日本视觉小说（Galgame / AVG）**合规资源入库 → 引擎解包 → 氦模型自研提示词深度汉化与人工审校 → 双模式 Android APK 自主转译工具链**。

## 核心特点与自研边界

- **合规接入与防乱码入库**：仅支持面向合法直链的 `aria2` / 内置 `httpx` Range 断点续传下载（**不含任何绕过网盘付费限速的破解逻辑**），重点提供本地批量解压（自动修复日文 Windows ZIP 的 Shift-JIS/CP932 文件名乱码）、SHA-256 校验与 SQLite 资产去重入库。
- **插件化多引擎体系**：首期纯 Python 自研打通 **Kirikiri2 / KAG3**（`XP3` 解包/回封、`.ks` 提取回写、`Config.tjs` 字体注入）、**NScripter / ONScripter-Jh**（`nscript.dat` XOR `0x84` 编解码、`NSA` 解包/回封、`0.txt` 与 UTF-8 转换），并扩展 **PlayStation 1** 光盘镜像逆向体系（ISO9660/Mode2 提取与原地扇区补丁、`.CDB` 解包/回封、Human LZSS/RLE 双向无损编解码、`KFONT` 16×16 4bpp 描边中文字库重建及《黄昏症候群探索篇》序章剧本解析与重编），预留 `TranspileAdapter` 异构引擎扩展位。
- **氦模型自研汉化管线**：内置双层控制符占位保护（`PlaceholderGuard`）、按批动态裁剪的术语锁定表与角色人设卡、滑动上下文窗口、JSONLines 行号锚点、自动质检（对齐/标签完整/假名残留/术语命中/行宽预警）以及 CSV/JSON 人工审校锁定机制；支持独立 CLI 对接 `.env` 配置的氦模型/Ollama，或在 Antigravity 会话内直接协同内置氦模型完成分批精翻。
- **双模式混合可控 Android 封装**：基于自研 Gradle + Kotlin 模板工程（`android-shell/`），底层运行库源码级可审计编译自 `krkrsdl2/krkrsdl2`、`jh10001/ONScripter-Jh` 与 `libretro/pcsx_rearmed`（内置开源 HLE BIOS）；资源体积 ≤ 1.5GB 默认打包为**一游一包独立 APK**，> 1.5GB 自动切换为**独立启动器 APK + 带 SHA-256 校验清单的分离数据包**。

## 快速开始

```powershell
# 1. 创建并激活虚拟环境，安装项目与测试依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 2. 检查本机环境与运行时底座状态
.\.venv\Scripts\duskport.exe doctor

# 3. 运行全套自动化测试
.\.venv\Scripts\pytest.exe -v
```

## 配置氦模型 API

将 `.env.example` 复制为 `.env` 并填写：

```ini
DUSKPORT_LLM_PROTOCOL=gemini   # 可选：gemini | openai | ollama | mock
DUSKPORT_LLM_BASE_URL=https://generativelanguage.googleapis.com
DUSKPORT_LLM_API_KEY=你的密钥
DUSKPORT_LLM_MODEL=gemini-helium
```

## 端到端命令行流水线

```powershell
duskport ingest .\path\to\game_archive.zip
duskport list
duskport scan <game_id>
duskport extract <game_id>
duskport translate <game_id> --limit 50
duskport qa <game_id>
duskport review export <game_id> --file .\review.csv
duskport review import <game_id> --file .\review.csv
duskport pack <game_id>
duskport build-apk <game_id> --mode auto --prepare-only
```

## Android 原生运行时底座编译

- **本机引导**：运行 `android-shell/scripts/setup_windows_env.ps1` 查看 `aria2`、`7z`、Android SDK/NDK 与 CMake 的安装指引。
- **云端交叉编译**：推送到 GitHub 后手动触发 `.github/workflows/build-android-runtimes.yml`，下载 `duskport-prebuilt-jniLibs-<abi>` 并解压至 `android-shell/prebuilt_jniLibs/` 即可在本机快速出包。

## 项目文档导航

| 文档 | 职责 |
| :--- | :--- |
| [AGENTS.md](AGENTS.md) | 长期规则、合规红线、读写规范与验证要求 |
| [PROJECT_INDEX.md](PROJECT_INDEX.md) | “任务 → 文件或章节”条件路由索引 |
| [docs/context/NOW.md](docs/context/NOW.md) | 当前目标、已验证进展、阻塞与下一步 |
| [docs/context/MAP.md](docs/context/MAP.md) | 目录、模块、版本、配置与环境映射 |
| [docs/context/RUNBOOK.md](docs/context/RUNBOOK.md) | 有依据的操作步骤、前置条件与验证状态 |
| [docs/context/DECISIONS.md](docs/context/DECISIONS.md) | 已确认架构与合规决策记录 |
| [docs/context/RISKS.md](docs/context/RISKS.md) | 已知风险、验证缺口与保护措施 |
| [docs/context/history/README.md](docs/context/history/README.md) | 历史演进索引（按需检索） |
