# history/ — 历史演进索引

> 本目录仅用于**按需追溯**项目历史阶段背景。日常任务默认不读取本目录；需要了解某项设计演变时先按关键字检索。

## 里程碑索引

| 阶段 | 日期 | 摘要 | 检索关键字 |
| :--- | :--- | :--- | :--- |
| Phase 1 | 2026-12-20 | 初始化 DuskPort 工程骨架、配置模板、自研翻译提示词、合规下载、CP932 防乱码解压与 SQLite 资产库 | `pyproject.toml`, `ingest`, `catalog` |
| Phase 2 | 2026-12-20 | 完成插件化引擎抽象、指纹识别及 Kirikiri2/KAG3 与 NScripter/ONScripter-Jh 双主力纯 Python 适配器 | `xp3`, `kag_parser`, `nsa`, `nscript.dat` |
| Phase 3 | 2026-12-20 | 完成 `PlaceholderGuard`、动态术语/人设注入、氦模型双协议/Ollama/Mock 客户端、QA 质检与人工审校锁定机制 | `guard`, `glossary`, `qa`, `review` |
| Phase 4 | 2026-12-20 | 建立 `android-shell/` 双维度 Flavor（`standalone`/`external`）工程、环境引导脚本、CI 交叉编译工作流与 15 项基础测试 | `android-shell`, `packager`, `build-android-runtimes` |
| Phase 5 | 2026-12-20 | 增强 ZIP GBK/CP932 智能判定；针对三部《黄昏症候群》实为 PS1 光盘的实证，新增纯 Python PS1 引擎（ISO9660/Mode2、`.CDB`、`TIM`）与 Android `ps1` Flavor；完成三部曲入库识别与《探索篇》全盘/25 个 `.CDB` 解包（20 项测试通过） | `ps1`, `iso9660`, `cdb`, `tim`, `pcsx_rearmed` |
| Phase 6 | 2026-12-20 | 攻克 Human LZSS/RLE 双向无损编解码、`KFONT.CDB` 16×16 4bpp 描边点阵字库（8 块 5,627 字）与《探索篇》三段逻辑 ID 映射，新增 `ps1-twilight` 子命令（23 项测试通过） | `human_lz`, `kfont`, `twilight_script`, `ps1-twilight` |
| Phase 7 | 2026-12-20 | 精校序章码表达零残留并修正 `0xF2/0xF3` 标点；使用 Antigravity 内置氦模型并行精翻序章 311 条台词（零 `error`、零假名残留）；思源黑体 854 字重建与 `.CDB` 补丁回封（`K0LINK.CDB` `+0B`、`KFONT.CDB` `+26,624B`） | `cap0`, `glossary.yaml`, `kfont_000_zh`, `mkpsxiso.xml` |
| 文档体系初始化 | 2026-12-20 | 新增 `AGENTS.md`、`PROJECT_INDEX.md`、`docs/context/` 专题文档，加固 `.gitignore` 严防商业资源与秘密入仓 | `AGENTS.md`, `PROJECT_INDEX.md`, `NOW.md` |

> 当前实时状态请勿查阅本索引，请以 [../NOW.md](../NOW.md) 为准。
