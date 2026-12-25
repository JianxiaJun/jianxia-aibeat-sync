# 系统架构

## 运行时

- 桌面壳：Electron 主进程管理本地引擎、窗口、通知、剪贴板及独立悬浮播放器；预加载脚本只暴露受控 IPC。
- 前端：Vue 3 + TypeScript + Vite，九个侧边栏入口由 `App.vue` 调度。
- 后端：FastAPI + Pydantic，本地任务通过 JobManager 提交、取消、记录并写入 `data/jobs`。
- 素材：LibraryService 以真实目录为来源；AssetStore 为运行兼容索引与媒体访问。

## 保留的创作／处理模式

| 模式 | 前端 | 后端入口 | 说明 |
|---|---|---|---|
| 卡点创作 | `JxControlRail.vue` 等卡点工作区 | `/api/v1/analyze`、`/api/v1/render` | Beat This 节拍分析，FFmpeg 真实渲染 |
| 镜头分割 | `JxSceneWorkspace.vue` | `/api/v1/video/scene-split` | PySceneDetect 内容检测 |
| 人声分离 | `JxVocalWorkspace.vue` | `/api/v1/vocal/separate` | Demucs 双轨、切片、WAV/FLAC/MP3 |
| 音频工具箱 | `JxAudioToolbox.vue` | `/api/v1/audio/process` | FFmpeg 音频处理模式 |
| 画幅重构 | `JxReframeWorkspace.vue` | `/api/v1/reframe/*` | 模糊、留边、三联、裁切、三片分屏、关键帧／自动跟随 |
| 模板卡点 | `JxTemplateWorkspace.vue` | `/api/v1/templates/*` | 开放模板格式、槽位编辑、导入拆槽、复用 VideoRenderer |

## 共享渲染与模型

- `render/video_renderer.py` 为卡点、模板等成片路径提供通用 FFmpeg 渲染、转场、LUT、动态光效。
- `resources/models/beat_this-final0.ckpt` 为共享节拍模型，不归任何独立模式独占。
- Demucs 模型只服务人声分离；OpenCV／PySceneDetect 服务镜头、画幅等视觉模块。
- 文档仅描述当前保留的模块；共享模型与通用渲染能力由多个模式共同使用。

## 资产与输出

- `data/library` 为真实素材库；分类目录由 LibraryService 管理。
- `data/outputs/<模式>/<模式-YYYY-MM-DD>/` 存放按模式和日期分类的成片。
- `data/templates` 为用户模板；`data/cache/thumbnails` 为可重建缓存。
- 清理缓存、清理任务临时文件与删除用户素材必须保持语义隔离。

## 桌面小窗

历史成片可从主窗口打开独立 Electron 悬浮播放器。该窗口不依赖主窗口最小化生命周期，默认置顶、可拖动、可关闭；网页版没有桌面桥接时回退到原生 Picture-in-Picture。
