# 西安事变 · 蒋介石＆宋美龄识别器

<p align="center">
  <img src="docs/cover.png" width="680" alt="无处不在的蒋介石：标题里的蒋介石被整组圈出，Windows 记事本里的讲、介、石也被红圈连起来。">
</p>

在电脑和手机上寻找「蒋介石」和「宋美龄」，包括潜伏在「讲解诗」「松梅零」里的那两位。

| 平台 | 下载 | 源码 |
| --- | --- | --- |
| Windows x64 | [v2.0.0 便携版](https://github.com/Show-o4210/xian-incident/releases/tag/v2.0.0) | [desktop](desktop/) |
| macOS 14+ · Apple Silicon（实验性） | [v2.0.0 发布页](https://github.com/Show-o4210/xian-incident/releases/tag/v2.0.0) | [desktop](desktop/) |
| Linux x86_64 · KDE Plasma 6 / Wayland（实验性） | [v2.0.0 安装包](https://github.com/Show-o4210/xian-incident/releases/tag/v2.0.0) | [desktop](desktop/) |
| Android 10 及以上 | [v2.0.0 正式版 APK](https://github.com/Show-o4210/xian-incident/releases/download/v2.0.0/Xian-Incident-v2.0.0-android.apk) | [android](android/) |

## Android 实机演示

0.2.1 公开预览版可直接覆盖升级。调试版使用不同签名，无法直接覆盖。

**手机上怎么抓？** 允许悬浮窗并确认共享整个屏幕。单击悬浮球冻结搜查，双击切换连续监控，长按结束共享。绿环亮起时，画面停稳约 0.8 秒就会自动画圈。暂停监控仍保留共享会话。[查看权限、使用方法与限制](android/README.md)

<p align="center">
  <img src="docs/android-bilibili.gif" width="340" alt="Pixel 6 在哔哩哔哩搜索结果页滚动，停稳后自动圈出搜索框、视频标题和封面里的蒋介石，并将分散的同音字连起来">
  <br>
  <em>Pixel 6 实录 · 搜索框里的抓到了，封面里的也没放过。</em>
</p>

## 桌面版

画面静止约 0.65 秒后，程序在本机用 Windows 中文 OCR、Apple Vision 或 Tesseract（Linux）读取文字，再用不同颜色的手绘圈和连线标出每组命中。多圈组合按阅读顺序编号。标注不拦截点击，约 5.5 秒后消失。

![周末计划中的讲、介、石被连起来，接着在长江三峡的搜索结果里发现两组谐音](docs/preview.gif)

*左找右找，原来他藏在周末计划里。* 动图由模拟文档和哔哩哔哩「长江三峡」搜索录屏剪辑而成，圈选来自本项目的谐音识别结果。

## Windows 便携版

从 [GitHub Releases](https://github.com/Show-o4210/xian-incident/releases/latest) 下载 `Xian-Incident-v2.0.0-win-x64.zip`，完整解压后运行 **西安事变.exe**。请保留旁边的 `_internal` 文件夹。便携版自带 Python 运行环境，需要 Windows x64 和系统简体中文 OCR。首次运行默认待机。

- **开始抓捕** 开启连续监控，再点一次暂停。拖动悬浮栏左侧可移动它。
- **冻结** 或 **Ctrl + Alt + F** 立刻截取主屏，按 **Esc** 返回。
- **详情** 可切换识别模式、查看 OCR 原文和调整冷却。悬浮栏的 **×** 会结束程序。

如果已有旧版运行，请先退出旧版。程序只允许同时运行一个实例。

## macOS 14 及以上（Apple Silicon，实验性支持）

从 [GitHub Releases](https://github.com/Show-o4210/xian-incident/releases/latest) 查看 `Xian-Incident-v2.0.0-macos-arm64.zip` 是否可用，若尚未提供请从源码运行。应用未使用 Developer ID 签名或公证。如系统阻止打开，请从源码运行。

在项目目录使用原生 arm64 Python 3.14 创建环境。

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r desktop/requirements.txt
./启动.command
```

首次点击「开始抓捕」或「冻结」时，请按提示在「系统设置 → 隐私与安全性 → 屏幕与系统音频录制」中允许相应的应用，然后退出并重新打开。源码运行与打包应用可能需要分别授权。使用 Control + Option + F 冻结或返回，快捷键冲突时可直接点按钮。

Mac 版通过 ScreenCaptureKit 截取主屏，使用 Apple Vision 在本机识别中文。识别结果与 Windows 可能不同。运行 `.venv/bin/python desktop/verify.py` 可用合成图片和模拟截屏测试，无需录屏权限。

在 Mac 上构建本地应用并自检（未进行 Developer ID 签名或公证）：

```sh
.venv/bin/python -m pip install pyinstaller==6.22.3
.venv/bin/python desktop/build_release.py
dist/西安事变.app/Contents/MacOS/西安事变 --self-test
```

## Linux / KDE Plasma 6（实验性）

**从发布包安装**　下载 `Xian-Incident-v2.0.0-linux-x86_64.tar.gz`，在原生 KDE Plasma 6 Wayland 会话中使用。需要系统提供 Tesseract 和中文字体。以下依赖安装命令适用于 Debian / Ubuntu。

```sh
sudo apt install tesseract-ocr fonts-noto-cjk
tar -xzf Xian-Incident-v2.0.0-linux-x86_64.tar.gz
cd xian-incident-linux-x86_64
./desktop/install_linux.sh --bundle
```

从应用菜单或 KRunner 搜索「西安事变」。安装和卸载只涉及当前用户。程序通过 KWin ScreenShot2 截取主屏，用 Tesseract 在本机识别中文。默认的 **Ctrl + Alt + F** 由 KGlobalAccel 注册。X11 和 GNOME 未验证。

**截图授权**　部分 KWin 版本会核对桌面项的截图接口声明和实际运行程序。请通过安装后的入口启动。直接运行 `./启动.sh` 或 `.venv/bin/python desktop/main.py` 可能遇到 `NoAuthorized`。独立包固定使用自身的可执行文件。源码安装会为项目复制一份 Python 解释器，该副本也能运行其他脚本，请仅用它运行可信的项目代码。

KDE 下四个识别通道（原图 1×、原图 1.5×、绿色通道 1.5×、缩小 0.65×）与局部复查按 CPU 核数并行执行，每个 Tesseract 进程最多 2 个 OpenMP 线程，OCR 输入直接使用灰度图。实际速度随处理器、分辨率和文字密度变化。

**从源码安装**　需要 Python 3.10 及以上，在仓库根目录执行。

```sh
sudo apt install tesseract-ocr fonts-noto-cjk python3-venv   # Debian / Ubuntu
python3 -m venv .venv
.venv/bin/python -m pip install -r desktop/requirements.txt
./desktop/install_linux.sh
~/.local/bin/xian-incident
```

运行后主屏右上角出现悬浮栏，默认待机，用法与 Windows 版一致。若 Ctrl + Alt + F 已被占用，可在「系统设置 → 键盘 → 快捷键」中修改本程序的快捷键，或直接点悬浮栏的「冻结搜查」。在 Wayland 分数缩放下，标注位置按 KWin 截图返回的实际缩放比例换算。测试可在没有显示器的环境中运行：

```sh
QT_QPA_PLATFORM=offscreen .venv/bin/python desktop/verify.py
```

### 装进 KDE 应用菜单

```sh
./desktop/install_linux.sh                # 装到 ~/.local，不需要 root
./desktop/install_linux.sh --autostart    # 同时设为开机自启
./desktop/install_linux.sh --uninstall    # 卸载
```

安装会把启动包装器写进 `~/.local/bin`、桌面项和图标写进 `~/.local/share`、程序运行目录写进 `~/.local/opt/xian-incident`（源码版为专属解释器副本，独立包为程序本体），随后在应用菜单或 KRunner 搜「西安事变」即可启动；窗口图标与 Wayland app id（`xian-incident`）由程序自己声明。桌面项 `Exec` 指向实际运行的可执行文件而不是包装脚本，以满足 KWin 的截图授权检查。

想要不依赖虚拟环境的独立包，可以先用 PyInstaller 构建，再按独立包安装：

```sh
.venv/bin/python -m pip install pyinstaller==6.22.3
.venv/bin/python desktop/build_linux.py
./desktop/install_linux.sh --bundle          # 安装 dist/xian-incident 到 ~/.local/opt
.venv/bin/python desktop/ci/package_linux.py # 可选：打包成可分发 tar.gz 到 dist/
```

## Windows 从源码运行

本项目在 Windows、Python 3.14 x64 和简体中文 OCR 环境中测试。请确保 Windows 已安装简体中文的光学字符识别功能。在项目目录打开 PowerShell，首次运行以下命令。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r desktop/requirements.txt
.\启动.cmd
```

以后双击 **启动.cmd** 即可。默认在主屏右上角显示置顶悬浮栏，启动时处于待机状态。拖动「西安事变」可移动悬浮栏。点击「开始抓捕」或「暂停抓捕」切换实时监控。「详情」打开识别预览、模式和冷却设置。关闭详情窗口会保留悬浮栏，点击悬浮栏的 × 可退出程序。

## 冻结搜查

在主窗口点击「冻结搜查」，或在其他应用中按 **Ctrl + Alt + F**。快捷键仅在本程序运行且成功注册时生效。程序立即截取一次主屏，在全屏静态副本上按当前模式标出所有命中的独立组合，不等待静止，也不受冷却限制。后台应用继续运行。

- **← / →** 逐组查看，**A** 恢复全部。
- **空格** 隐藏或显示标注。左键点击画面可把工具栏移到另一边。
- **Esc**、右键或再次按快捷键退出，恢复原先的监控状态。

## 模式

| 模式 | 规则 |
| --- | --- |
| 精准 | 只匹配蒋、介、石或宋、美、龄这些原字，允许分散 |
| 谐音 | 允许同音字，忽略声调 |
| 空耳 | 额外允许一部分近音 |
| 魔怔 | 放开字序和距离限制，允许独立偏旁和单遍生僻字 |

前三种模式过滤常见独立偏旁。程序以 GB2312 一级字和常用谐音表粗略判断常见程度，其他候选字须在同一位置获得至少两种识别结果支持。不同遍次使用同一 OCR 引擎，仍可能一起读错。调试面板会显示命中字、无声调拼音、识别来源和被过滤的候选字。

## 隐私与限制

截图和 OCR 文本仅在本机内存中处理，不自动保存或上传。预览可能包含桌面的敏感内容，分享前请检查。当前仅支持主屏。艺术字体、动态页面和多音字可能导致误判。画面持续变化时，识别会等待，可手动取消。

## 构建 Windows 便携版

在已安装项目依赖的虚拟环境中安装 PyInstaller 6.21.0，运行 `python desktop/build_release.py`。生成目录为 `dist/西安事变`。可使用 `西安事变.exe --self-test` 运行合成图片识别自检，成功时退出码为 0。

## 测试

运行 `.\.venv\Scripts\python.exe desktop/verify.py`。测试使用合成图和模拟截屏，会短暂显示窗口和标注。

## 开源许可证

本项目的原创源代码及原创文档采用 [MIT License](LICENSE) 开源许可证。版权所有 © 2026 Show-o4210。

- Linux 随附的简体中文模型 [chi_sim.traineddata](https://github.com/tesseract-ocr/tessdata_fast/blob/87416418657359cb625c412a48b6e1d6d41c29bd/chi_sim.traineddata) 来自 Tesseract 的 tessdata_fast，遵循 [Apache License 2.0](desktop/tessdata/LICENSE)。
- PySide6 / Qt 等第三方依赖仍遵循其各自的许可证；分发便携版时须同时遵守所包含第三方组件的授权及分发要求。有关 Qt for Python 的许可信息，请参阅 [官方文档](https://doc.qt.io/qtforpython-6/)，MIT 许可证不会取代这些第三方许可证。
- `docs/preview.gif` 和 `docs/android-bilibili.gif` 中的哔哩哔哩搜索页面录屏及其他第三方素材不属于本项目的 MIT 授权范围，其权利归相应权利人所有。

## 自动构建

[Android CI](https://github.com/Show-o4210/xian-incident/actions/workflows/android.yml) 在安卓源码或工作流变更时运行单元测试和 Release 构建。从 v2.0.0 起，Android 使用统一版本标签，发布 APK 在本地签名。

[Desktop CI](https://github.com/Show-o4210/xian-incident/actions/workflows/desktop.yml) 在主分支和 PR 上运行 Windows x64、macOS arm64 和 Linux x86_64 测试并打包。Windows 云端机器缺少中文 OCR 或微软雅黑时，CI 会明确提示跳过中文 OCR 用例与打包自检，仍运行匹配与界面测试。发布前请在具备中文 OCR 的 Windows 上运行完整测试和便携版自检。

发布前更新 Android 版本号和 `docs/releases/vX.Y.Z.md`，推送对应标签。Windows 与 Linux 构建通过后创建发布草稿，macOS 构建通过后追加附件。维护者在本地签名并验证 Android APK，上传 APK 和对应的 `.sha256` 文件，核对各端附件后再公开发布。
