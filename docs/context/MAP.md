# MAP.md — 目录、模块、配置与环境映射

> 本文档是仓库结构、版本、配置项与环境关系的**单一权威来源**。定位修改对象或运行环境时读取；映射变化时更新，不虚构未验证环境。
> 核验日期：`2026-12-21`（对象：当前仓库目录树、`pyproject.toml`、`configs/default.toml` 及本机 `duskport doctor` 输出）。

## 一、仓库受控目录映射

| 路径 | 职责 |
| :--- | :--- |
| `pyproject.toml` | 包定义（`duskport` `0.1.0`，`requires-python >= 3.11`）、依赖清单与 CLI 入口 `duskport` |
| `configs/default.toml` | 默认运行参数（`workspace_dir`、`dist_dir`、`standalone_max_mb=1536`、`chunk_size=20` 等） |
| `configs/prompts/` | 自研翻译提示词（`system_vn_zh.md`、`system_menu_zh.md`）与术语人设卡模板（`glossary_template.yaml`） |
| `.env.example` | 氦模型 / LLM 协议、外部工具路径与 `ANDROID_HOME` 配置模板（不含真实密钥） |
| `src/duskport/cli.py` | 统一命令行入口（`doctor`/`ingest`/`list`/`scan`/`extract`/`translate`/`qa`/`review`/`pack`/`build-apk`/`ps1-twilight`/`ps1-rebuild-iso`） |
| `src/duskport/config.py` / `models.py` | `.env` 与 TOML 配置加载、Pydantic 核心数据模型 |
| `src/duskport/ingest/` | 合规下载（`downloader.py`）、GBK/CP932 智能防乱码解压（`archive.py`）、SHA-256 与 SQLite 入库（`catalog.py`） |
| `src/duskport/engines/base.py` / `detector.py` | `EngineAdapter` 与 `TranspileAdapter` 抽象基类、引擎指纹评分与注册表 |
| `src/duskport/engines/kirikiri/` | 纯 Python `XP3` 读写、KAG `.ks` 解析回写与 `Config.tjs` 字体注入 |
| `src/duskport/engines/nscripter/` | 纯 Python `nscript.dat` (XOR `0x84`)、`NSA` 读写与 `0.txt` UTF-8 转换 |
| `src/duskport/engines/ps1/` | 纯 Python ISO9660/Mode2、`.CDB`、`TIM` 扫描、Human LZ/RLE 完整指令集（含 Delta 步进与 35B LZ 上限）、`KFONT` 16×16 4bpp（兼容 `352 B`/`512 B` CLUT、14px `drop_shadow` 3 色渲染与 4 层安全压缩）、`exe_font_table.py`（PS-X EXE 静态 `FontEntry` 指针表定位与尾嵌补丁）、《黄昏症候群》探索篇/究明篇映射与 `disc_rebuild.py` 无损重建链；以及解耦的 Spike《再会篇》模块：`spike_hlz.py`（4KB LZSS）、`saikai_container.py`（三大容器自适应解封与 `PACK_TIM`）、`saikai_font.py`（2048B 保留头 + 16×16 4bpp 灰度字库）、`saikai_script.py`（14 组 / 8,243 条剧本） |
| `src/duskport/assets/` | 编码探测与 CJK 折行、开源中文字体查找/部署、UI 图片扫描与覆盖 |
| `src/duskport/translate/` | 控制符占位保护、动态术语人设注入、提示词组装、Gemini/OpenAI/Ollama/Mock 客户端、QA 质检、断点续翻与审校 CSV/JSON |
| `src/duskport/android/` | 双模式体积路由打包（`standalone`/`external`）、Gradle 属性驱动与底座 `.so` 检查 |
| `android-shell/` | 自研 Android Gradle + Kotlin 封装模板工程（`kirikiri`/`nscripter`/`ps1` × `standalone`/`external`）与引导/编译脚本 |
| `.github/workflows/build-android-runtimes.yml` | GitHub Actions 手动触发交叉编译 Android `.so` 底座工作流 |
| `.agents/skills/ps1-twilight-localization/` | PS1《黄昏症候群》系列逆向、安全字库重建、并发精翻与无损重打包工作流 Skill |
| `tests/` | 自动化单元测试与合成样本端到端测试（11 个测试文件，共 45 项；含 `tests/test_ps1_rebuild.py`、`tests/test_ps1_kyumei.py` 与 `tests/test_ps1_saikai.py`） |
| `docs/context/` | 专题上下文文档（含 [PS1_TRILOGY_ANALYSIS.md](PS1_TRILOGY_ANALYSIS.md)）与 `history/` 历史索引 |

## 二、核心依赖与版本

- Python 最低要求：`>= 3.11`（当前本机已验证环境：`Python 3.13.15`）
- 运行依赖（权威源见 [../../pyproject.toml](../../pyproject.toml)）：`pydantic>=2.7`、`httpx>=0.27`、`pyyaml>=6.0`、`charset-normalizer>=3.3`、`pillow>=10.0`
- 开发依赖：`pytest>=8.0`

## 三、本机环境核验现状（核验日期：`2026-12-20`）

| 工具 / 资产 | 当前状态 | 备注 |
| :--- | :--- | :--- |
| `python` / `.venv` | 已就绪 | 可运行全部纯 Python 流水线与 `pytest` |
| `git` | 已就绪 | 全局已配 `credential.helper=manager`、`init.defaultbranch=main`；远程 `origin` 为公共仓库 `https://github.com/Lyz30919235/duskport.git` |
| `java` / `javac` | 已就绪 | JDK 21 |
| `aria2c` / `7z` / `cmake` / `ninja` / `gradle` | 未安装 | 可选或按需安装 |
| `dumpsxiso` / `mkpsxiso` | 已就绪（v2.30） | 已安装于用户程序目录并加入用户 `PATH`，用于 PS1 光盘无损导出与重打包 |
| `ANDROID_HOME` | 未配置 | 本机真实编译 APK 前置条件 |
| `gh`（GitHub CLI） | 未安装 | 如需命令行自动建仓需另行安装并登录 |
| 底座 `libkrkrsdl2.so` / `libonscripter.so` / `libpcsx_rearmed_libretro_android.so` | 待编译 | 默认目录 `android-shell/prebuilt_jniLibs/<engine>/arm64-v8a/` |

## 四、本地忽略目录（不进入 Git 与公共仓库）

| 路径 | 用途 |
| :--- | :--- |
| `.venv/` | 本地 Python 隔离虚拟环境 |
| `.env` | 本地 LLM API Key 与私有配置（当前本机尚未创建） |
| `workspace/` | 本地 SQLite 资产库 `catalog.db`、解包游戏文件、翻译缓存、审校表与中间图谱 |
| `dist/` | 本地生成的回封补丁包、分离数据包与构建清单 |
| 根目录 `*.zip` 等归档/镜像 | 本地商业游戏镜像，已在 `.gitignore` 强制排除 |
| `android-shell/prebuilt_jniLibs/` | 编译产出的原生 `.so` 运行时底座 |
