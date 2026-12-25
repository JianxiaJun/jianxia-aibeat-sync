# 剑侠AI卡点工具

本地运行的 Windows AI 视频卡点、模板编排、画幅重构与音频处理工具。素材分析、缩略图与成片渲染都在用户电脑完成，不上传云端。

本仓库只公开源码。Windows 安装包请到作者网站下载：

https://jianxiaym.com/post/152.html

## 使用范围

源码仅供个人学习、研究与非商业使用，禁止商业用途。完整条款见 [LICENSE](LICENSE)。

## 当前功能

- **卡点创作**：图片、视频、混合卡点，节拍分析、转场、LUT、动态光效与 MP4 导出
- **模板卡点**：模板库、槽位时间线、逐槽绑定与二次编辑
- **镜头分割**：按画面内容切分视频
- **人声分离**：Demucs 人声 / 伴奏分离
- **音频工具箱**：裁剪、淡入淡出、音量、变速等本地音频处理
- **画幅重构**：竖屏、横屏、方形与自定义画幅
- **我的素材 / 素材目录 / 历史记录**：本地素材库、目录识别与成片回看

## 环境

- Windows 10 / 11 x64
- Python 3.11
- Node.js 20 或更新版本
- FFmpeg 与 FFprobe，并加入 PATH
- 可选：NVIDIA 显卡。有 CUDA 时优先使用 GPU，否则回退 CPU

源码仓库不包含模型权重、Python 虚拟环境、前端依赖和用户素材。

## 首次运行

在仓库根目录执行：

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

## 启动

浏览器版：

```powershell
.\启动.bat
```

桌面版：

```powershell
.\桌面版.bat
```

默认地址是 `http://127.0.0.1:8765`。用户素材、任务和成片保存在仓库下的 `data` 目录。

## 目录

```text
apps/web                 Vue 3 工作台
apps/desktop             Electron 桌面壳
services/engine/jianxia  FastAPI 本地引擎
resources/luts           自制调色 LUT
resources/models         首次运行后保存下载的模型
scripts                  安装依赖与下载模型
docs                     架构、接口与 GPU 说明
data                     运行后生成的本地数据，不纳入版本库
```

## 开发

```powershell
$env:PYTHONPATH = (Join-Path (Get-Location) 'services\engine')
$env:PYTHONUTF8 = '1'
.\.venv\Scripts\python.exe -m jianxia --port 8765 --no-browser
npm run build:web
npm run desktop
```

## 说明

- 第三方组件许可见 `resources/licenses/THIRD_PARTY_NOTICES.md`。
- 源码运行需要自行安装 FFmpeg。安装包的下载与说明以网站页面为准。
- 品牌名称、图标与作者信息保留，不因源码公开而授权冒用。
