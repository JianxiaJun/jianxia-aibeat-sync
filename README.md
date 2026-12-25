# 剑侠AI卡点工具

<p>
  <a href="#中文">中文</a>
  ·
  <a href="#english">English</a>
</p>

---

## 中文

剑侠AI卡点工具（JIANXIA AI Beat Studio）是一款面向 Windows 的本地 AI 视频卡点与创作工作台。你提供图片、视频和音乐，软件在自己的电脑上完成节拍分析、画面编排和成片渲染，不需要把素材上传到云端。

它不是输入一句话就凭空生成视频的 AI 大模型，而是把 AI 节拍分析、图片／视频／混合卡点、模板编排、画幅重构、镜头分割、人声分离、音频处理、素材管理和成片输出集中在一个工作台里。界面支持 **简体中文** 和 **English**，品牌名称保持为「剑侠AI卡点工具」。

本仓库只公开源码。普通使用请下载 Windows 正式安装包：

https://jianxiaym.com/post/152.html

源码仓库：

https://github.com/JianxiaJun/jianxia-aibeat-sync

### 使用范围

源码仅供个人学习、研究与非商业使用，禁止商业用途。本许可不是 MIT 许可。完整条款见 [LICENSE](LICENSE)。

允许个人下载、查看、学习和修改源码，并在个人设备上处理自己有权使用的素材。未经书面许可，不得销售、出租、付费服务、商业项目集成、广告变现，也不得去除品牌标识后以其他名义对外提供。商业授权请通过 https://jianxiaym.com 联系作者。

### 当前功能

- **卡点创作**：图片、视频、混合卡点；本地 AI 分析节拍，转场、LUT 调色和动态光效跟随音乐，导出真实 MP4
- **多份生成与后台队列**：同一套配置可一次生成多份独立结果；长任务可排队、查看进度、取消和重试
- **模板卡点**：模板库、槽位时间线、逐槽绑定与锁定、批量修改，成品可拆槽二次编辑
- **画幅重构**：竖屏、横屏、方形、宽银幕与自定义画幅；模糊背景、留边、三联、裁切、三片分屏、运动关键帧与自动跟随
- **镜头分割**：按画面内容检测镜头切换，输出独立镜头文件
- **人声分离**：基于 Demucs 在本地拆分人声与伴奏，可导出 WAV、FLAC、MP3
- **音频工具箱**：裁剪、淡入淡出、音量、变速、静音、响度／峰值规范化等本地处理
- **我的素材 / 素材目录 / 历史记录**：本地素材库、外部目录识别、成片回看与失败任务重试
- **设置与帮助**：简体中文／English、界面缩放、引擎与 GPU 状态、诊断导出、内置帮助与引导

### 正式安装包和源码的区别

| | 正式安装包 | 本仓库源码 |
|---|---|---|
| 获取方式 | [官网下载页](https://jianxiaym.com/post/152.html) | 本仓库 |
| 适合谁 | 直接使用软件的用户 | 学习、研究和本地运行源码的用户 |
| Python / Node.js / FFmpeg | 已随安装包安装 | 需要自行安装 |
| 模型权重 | 随正式包提供 | 首次运行时下载并校验 |
| 启动方式 | 桌面或开始菜单快捷方式 | 先运行 `scripts\bootstrap.ps1`，再启动 |

直接双击源码目录里的 `启动.bat` 或 `桌面版.bat`，不会自动配好整套环境。

### 环境

- Windows 10 / 11 64 位。当前源码按 Windows x64 使用，不支持 macOS、Linux、手机端或 32 位 Windows
- Python 3.11
- Node.js 20 或更新版本
- FFmpeg 与 FFprobe，并加入 PATH
- 可选：NVIDIA 显卡。有可用 CUDA 时优先 GPU，否则自动回退 CPU

GPU 主要用于 Beat This 节拍分析和 Demucs 人声分离等神经网络推理。成片编码和部分音视频处理仍主要使用 CPU。没有 NVIDIA 显卡也可以运行，但首次模型加载和推理通常更慢。

源码仓库不包含模型权重、Python 虚拟环境、前端依赖、用户素材和正式安装包。

### 首次运行

先安装 Python 3.11、Node.js 和 FFmpeg，并确认它们可以在命令行中调用。然后在仓库根目录执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\bootstrap.ps1
```

该脚本会创建 `.venv`、安装依赖、下载并校验模型，然后构建界面。

模型也可以单独下载：

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'services\engine')
.\.venv\Scripts\python.exe .\scripts\fetch_models.py
```

首次启动引擎时，如果 `resources/models` 里还没有权重，也会自动下载：

- Beat This final0
- Demucs htdemucs

### 启动

浏览器版：

```powershell
.\启动.bat
```

桌面版：

```powershell
.\桌面版.bat
```

默认地址是 `http://127.0.0.1:8765`。用户素材、任务和成片保存在仓库下的 `data` 目录。

界面语言可在设置的「界面与外观」中切换为简体中文或 English。

### 目录

```text
apps/web                 Vue 3 工作台
apps/desktop             Electron 桌面壳
services/engine/jianxia  FastAPI 本地引擎
resources/luts           自制调色 LUT
resources/models         首次运行后保存下载的模型
resources/licenses       第三方组件许可说明
scripts                  安装依赖与下载模型
docs                     架构、接口与 GPU 说明
data                     运行后生成的本地数据，不纳入版本库
```

### 开发

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'services\engine')
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m jianxia --port 8765 --no-browser
npm run build:web
npm run desktop
```

### 说明

- 第三方组件许可见 [`resources/licenses/THIRD_PARTY_NOTICES.md`](resources/licenses/THIRD_PARTY_NOTICES.md)。
- 架构说明见 [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)，接口说明见 [`docs/API.md`](docs/API.md)，GPU 运行说明见 [`docs/GPU_RUNTIME.md`](docs/GPU_RUNTIME.md)。
- 源码运行需要自行安装 FFmpeg。正式安装包的下载与说明以网站页面为准。
- 请确保你使用的图片、视频、音乐及其他素材拥有合法权利。
- 品牌名称、图标与作者信息保留，不因源码公开而授权冒用。
- 软件按现状提供。请自行保留源素材与重要成片的备份。

---

## English

**剑侠AI卡点工具** (JIANXIA AI Beat Studio) is a local Windows studio for AI beat-synced video editing. You provide images, videos, and music. Beat analysis, shot arrangement, and final rendering all run on your own computer. Media files are not uploaded to the cloud.

This is not a text-to-video model that creates footage from a sentence. It is a desktop workbench that brings together AI beat analysis, image / video / mixed beat edits, template timelines, aspect-ratio reframing, shot splitting, vocal separation, audio tools, asset management, and MP4 export. The interface supports **Simplified Chinese** and **English**. The brand name stays **剑侠AI卡点工具**.

This repository publishes source code only. For normal use, download the official Windows installer:

https://jianxiaym.com/post/152.html

Source repository:

https://github.com/JianxiaJun/jianxia-aibeat-sync

### License

The source is for personal study, research, and non-commercial use only. Commercial use is prohibited. This is not an MIT license. See [LICENSE](LICENSE) for the full terms.

You may download, read, study, and modify the source for personal use, and run it on your own device with media you have the right to use. Without written permission, you may not sell, rent, offer paid services, include it in a commercial project, monetize it with ads, or remove the brand marks and redistribute it under another name. For commercial licensing, contact the author at https://jianxiaym.com.

### Features

- **Beat-synced editing**: image, video, and mixed media; local AI beat analysis; transitions, LUT color, and motion light effects that follow the music; real MP4 export
- **Multiple variants and a background queue**: generate several independent results from one setup; long jobs can queue, show progress, cancel, and retry
- **Template editing**: template library, slot timeline, per-slot binding and locking, batch edits, and re-editing a finished template by splitting it back into slots
- **Reframing**: vertical, horizontal, square, widescreen, and custom frames; blur background, letterbox, triple layout, crop, three-panel split, motion keyframes, and auto follow
- **Shot splitting**: detect shot changes from picture content and export separate clip files
- **Vocal separation**: split vocals and accompaniment locally with Demucs; export WAV, FLAC, or MP3
- **Audio toolbox**: trim, fade, volume, speed, silence, and loudness / peak normalization
- **Library, folders, and history**: local media library, external folder scan, playback of finished videos, and retry of failed jobs
- **Settings and help**: Simplified Chinese / English, UI scale, engine and GPU status, diagnostics export, and built-in guides

### Installer and source

| | Official installer | This source repository |
|---|---|---|
| Where to get it | [Official download page](https://jianxiaym.com/post/152.html) | This repository |
| Best for | People who want to use the app | People who want to study, research, or run the source |
| Python / Node.js / FFmpeg | Bundled with the installer | Must be installed separately |
| Model weights | Included with the official package | Downloaded and verified on first run |
| How to start | Desktop or Start menu shortcut | Run `scripts\bootstrap.ps1` first, then start the app |

Double-clicking `启动.bat` or `桌面版.bat` in a source checkout does not set up the environment automatically.

### Requirements

- Windows 10 / 11 64-bit. The current source build targets Windows x64. macOS, Linux, phones, and 32-bit Windows are not supported
- Python 3.11
- Node.js 20 or newer
- FFmpeg and FFprobe on PATH
- Optional: an NVIDIA GPU. CUDA is used when available; otherwise the app falls back to CPU

GPU acceleration is mainly used for neural inference such as Beat This beat analysis and Demucs vocal separation. Final encoding and some audio / video processing still run mainly on the CPU. The app can run without an NVIDIA GPU, but the first model load and inference are usually slower.

This repository does not include model weights, a Python virtual environment, frontend dependencies, user media, or the official installer.

### First run

Install Python 3.11, Node.js, and FFmpeg, and make sure they can be called from the command line. Then run this from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\bootstrap.ps1
```

The script creates `.venv`, installs dependencies, downloads and verifies the models, and builds the interface.

Models can also be downloaded on their own:

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'services\engine')
.\.venv\Scripts\python.exe .\scripts\fetch_models.py
```

If `resources/models` does not yet contain the weights, the engine also downloads them on first start:

- Beat This final0
- Demucs htdemucs

### Start

Browser version:

```powershell
.\启动.bat
```

Desktop version:

```powershell
.\桌面版.bat
```

The default address is `http://127.0.0.1:8765`. User media, jobs, and finished files are stored in the `data` folder under the repository.

Switch the interface language in Settings, under Interface and appearance, between Simplified Chinese and English.

### Layout

```text
apps/web                 Vue 3 workbench
apps/desktop             Electron desktop shell
services/engine/jianxia  FastAPI local engine
resources/luts           Original color LUTs
resources/models         Models saved after first-run download
resources/licenses       Third-party license notices
scripts                  Dependency setup and model download
docs                     Architecture, API, and GPU notes
data                     Local runtime data, not stored in git
```

### Development

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'services\engine')
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m jianxia --port 8765 --no-browser
npm run build:web
npm run desktop
```

### Notes

- Third-party licenses are listed in [`resources/licenses/THIRD_PARTY_NOTICES.md`](resources/licenses/THIRD_PARTY_NOTICES.md).
- Architecture notes: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). API notes: [`docs/API.md`](docs/API.md). GPU notes: [`docs/GPU_RUNTIME.md`](docs/GPU_RUNTIME.md).
- Running from source requires your own FFmpeg install. Installer download and usage notes are on the official website.
- Only use images, videos, music, and other media that you have the right to use.
- The brand name, icon, and author identity remain reserved. Publishing the source does not grant permission to reuse them.
- The software is provided as is. Keep backups of your source media and important finished files.
