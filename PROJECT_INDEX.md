# PROJECT_INDEX.md — 项目条件路由索引

> DuskPort：面向早期日本视觉小说与经典主机 ADV（Kirikiri2/KAG3、NScripter、PS1）的合规资源入库、自研汉化质检与 Android APK 封装工具链。
> 本文件仅作**条件路由**（不是必读清单），不复制专题正文。

## 任务 → 文件或章节路由

| 当前任务 | 优先读取位置 | 说明 |
| :--- | :--- | :--- |
| 确认长期约定、合规红线与读写规则 | [AGENTS.md](AGENTS.md) | 唯一规则权威来源 |
| 了解项目用途、基本使用与快速开始 | [README.md](README.md) | 入口概览与文档导航 |
| 接续当前进度、阻塞、下一步与证据 | [docs/context/NOW.md](docs/context/NOW.md) | 当前状态权威来源 |
| 定位目录结构、模块职责、版本与环境映射 | [docs/context/MAP.md](docs/context/MAP.md) | 结构与映射权威来源 |
| 执行环境安装、测试、解包、字库重建或打包命令 | [docs/context/RUNBOOK.md](docs/context/RUNBOOK.md) | 操作与验证权威来源 |
| 查阅已确认的架构、合规与技术决策 | [docs/context/DECISIONS.md](docs/context/DECISIONS.md) | 决策权威来源 |
| 评估已知问题、验证缺口与保护措施 | [docs/context/RISKS.md](docs/context/RISKS.md) | 风险权威来源 |
| 追溯早期阶段里程碑与背景 | [docs/context/history/README.md](docs/context/history/README.md) | 历史索引（默认不读） |
| 调整合规下载、防乱码解压或资产入库 | `src/duskport/ingest/` | 仅按符号定位相关文件 |
| 调整 Kirikiri2 / NScripter / PS1 引擎解析 | `src/duskport/engines/` | 含 `kirikiri/`、`nscripter/`、`ps1/` |
| 调整翻译提示词、术语模板或占位保护/QA | `configs/prompts/`、`src/duskport/translate/` | 默认配置见 `configs/default.toml` |
| 调整 Android 封装模板、底座脚本或 CI | `android-shell/`、`.github/workflows/build-android-runtimes.yml` | 编译前先读 `RUNBOOK.md` 与 `RISKS.md` |
| 核对或补充自动化单元测试 | `tests/` | 按被改模块仅读对应测试文件 |

## 默认不读取的目录

以下目录为本地运行产物、依赖或敏感配置，默认**不读取**、**不提交 Git**：

- `.venv/`、`workspace/`、`dist/`、`.env`、`__pycache__/`、`.pytest_cache/`
- 根目录本地商业游戏归档（`*.zip` 等）
