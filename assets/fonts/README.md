# DuskPort 开源中文字体规范（R-008）

本目录用于本地放置构建与字体注入阶段所需的**明确开源授权**中文字体文件，**严禁将任何二进制字体文件（`*.ttf`、`*.otf`、`*.ttc`）或版权来源不明的系统字体提交至 Git 公共仓库**（已在 `.gitignore` 中排除）。

## 推荐开源字体（SIL Open Font License 1.1）

| 字体名称 | 推荐文件名 | 授权协议 | 官方获取渠道 |
| :--- | :--- | :--- | :--- |
| 思源黑体（Noto Sans CJK SC） | `NotoSansCJKsc-Regular.otf` / `NotoSansSC-Regular.ttf` | SIL OFL 1.1 | https://github.com/notofonts/noto-cjk |
| 思源黑体（Source Han Sans SC） | `SourceHanSansSC-Regular.otf` | SIL OFL 1.1 | https://github.com/adobe-fonts/source-han-sans |
| 霞鹜文楷（LXGW WenKai） | `LXGWWenKai-Regular.ttf` | SIL OFL 1.1 | https://github.com/lxgw/LxgwWenKai |

## 分发策略说明

1. **Kirikiri2 / NScripter 引擎**：打包时通过 `duskport pack` 按 `configs/default.toml` 中的 `assets.font_search_dirs` 从本目录（或本机字体目录）读取开源字体注入游戏包；对外分发 APK 前须确认采用 SIL OFL 1.1 等可再分发授权字体并保留其 `OFL.txt` 版权声明。
2. **PS1《黄昏症候群》三部曲**：全套简体中文字模已直接烘焙在光盘镜像的 `KFONT` / `SYNDROME` 字库槽位内，且 Android 启动壳（`android-shell/`）仅调用系统原生 UI 字体显示引导进度与虚拟手柄按键标签，**APK 打包与运行时无需内置任何外部 TTF/OTF 字体文件**。
3. **本机字库重建说明**：历史上本地执行中文字库点阵栅格化时若引用了本机系统字体，仅产出像素位图进本地 `dist/` 镜像，不随源码或 APK 分发系统字体文件。
