# GPU inference runtime · RTX 5070 Ti Laptop实测

## 当前环境

- 显卡：NVIDIA GeForce RTX 5070 Ti Laptop GPU，12200 MiB显存，驱动621.47，compute capability 12.0（sm_120）。
- 项目 `.venv`：Python 3.11.9，`torch 2.7.1+cu128`，`torchaudio 2.7.1+cu128`，CUDA Runtime 12.8，cuDNN 9 随 torch 包内置。
- torch / torchaudio：由 `scripts/bootstrap.ps1` 从官方 `https://download.pytorch.org/whl/cu128` 安装 `2.7.1+cu128`。Demucs 自身仍由项目固定 `demucs==4.0.1`。
- 模型权重不随源码仓库分发。首次启动或运行 `scripts/fetch_models.py` 时下载 Beat This final0 与 Demucs htdemucs。
- 系统已装 CUDA Toolkit 12.9，仅作为开发工具保留；推理用 torch 自带 CUDA 12.8 DLL。

## 显卡兼容范围

本 runtime `torch.cuda.get_arch_list()`：

```text
sm_50, sm_60, sm_61, sm_70, sm_75, sm_80, sm_86, sm_90, sm_100, sm_120
```

- RTX 50 系：Blackwell sm_120 明确包含，本机真实矩阵/卷积/Beat This/Demucs 均跑通。
- RTX 30 系：Ampere sm_86 明确包含。
- RTX 40 系：Ada sm_89，cu128 官方支持；使用同 8.x 体系兼容二进制。本机无实体 40 卡，未做硬件实跑。
- RTX 20/GTX16：Turing sm_75 包含。
- 其他无 NVIDIA/CUDA、驱动异常、架构不受支持或运行时 OOM：自动使用 CPU。

## 设备策略与回退

- 默认 `JIANXIA_TORCH_DEVICE=auto`（Settings 默认已从 cpu 改为 auto）。
- 启动时 `DeviceManager.resolve()` 检查 torch CUDA 构建、驱动枚举、设备编号、架构信息，并真实启动 32×32 GPU 张量乘验证上下文。
- 后台预热顺序：Beat This 模型加载 + 空信号 forward；Demucs htdemucs 加载 + 3 秒静音 forward。首次 CUDA kernel 初始化可能需数秒到十余秒，由后台完成；UI health 分别显示 warming/ready。
- 任务级回退：Beat This / Demucs 的模型加载或真实推理若出现 CUDA OOM、CUBLAS/CUDNN/CUFFT/驱动/内核错误，则：
  1. 记录组件、原设备、错误摘要；
  2. 释放 GPU 模型并 `torch.cuda.empty_cache()`；
  3. DeviceManager 降级到 CPU，后续任务继续用 CPU；
  4. 当前任务在 CPU 上重试一次；Beat This CPU 也失败时才进入原有 librosa fallback。
- 普通代码/形状错误不会触发降级。
- 分析结果和分离结果新增 `device_used / device_name / fallback_reason / inference_ms`；health 新增设备、CUDA、显存、warmup 与回退事件。
- 人声分离输入解码改用 FFmpeg→float32→torch，不再依赖 `demucs.audio.AudioFile` 的 torchaudio 路径；输出继续用 numpy/soundfile PCM16 WAV。匹配的 torchaudio 保留给 Demucs/openunmix 的传递 import 与重采样工具。

## 真实性能基准（同一台机器、同一素材）

### Beat This! final0

| 场景 | CPU | CUDA GPU | 说明 |
|---|---:|---:|---|
| 24秒示例曲，单次模型前向（预热后） | 约692 ms | 约95–177 ms | 约4–7倍；端到端还含 FFmpeg 解码、librosa 包络与强度计算，收益小于纯推理 |
| 4分34秒 DJ版整曲，端到端分析（预热后） | 9.64 s | 1.78 s | 约5.4倍；模型前向 8.83 s → 1.06 s |

GPU结果对照：示例曲BPM130.43、52拍点与CPU完全一致；274秒DJ曲BPM142.86、811拍点、建议阈值0.58一致，强度相关0.999999，拍点最大时间差20ms（GPU/CPU浮点舍入差异，不保证逐位相同）。

首次 CUDA 前向有一次性 kernel/JIT 初始化成本；实测冷启动可达十余秒，热缓存下后台预热约1.7秒。它被放入后台 warmup，避免算作每次分析的固定成本；引擎健康接口约3.6秒可用，两个模型预热完成后约8.8秒（磁盘缓存已热）。

### Demucs htdemucs · 24秒示例曲双声道44.1k

| 场景 | 总耗时 | 模型推理 | 实际设备 |
|---|---:|---:|---|
| CPU | 11.90 s | 11.19 s | cpu |
| GPU 首次冷启动（独立进程） | 13.4–23.6 s | 12.4–22.3 s | cuda:0 |
| GPU 预热后（同进程） | **1.24–1.58 s** | **1.06–1.33 s** | cuda:0 |
| 加速比（预热后 vs CPU） | **约7.5–9.6×** | 约8–10× | RTX 5070 Ti Laptop |

峰值显存：allocated约604 MiB，reserved约804 MiB；12GB显存余量充足。实际Web UI通过真实人声工作区执行：`elapsed_seconds=1.58`、`inference_ms=1325`、`device_used=cuda`，两轨正常播放；见截图。

GPU与CPU结果不是逐位相同（FP/TF32与cuDNN算子顺序）。合成示例曲：伴奏轨相关0.99981、SNR约34.3 dB；人声轨在该合成示例中本身接近静音底噪（RMS约0.00036），绝对差异很小。输出均为24秒、1,058,400采样×2声道的合法PCM16 WAV。

## 降级实测

- 无效设备 `cuda:99`：健康状态自动为CPU，原因“CUDA 设备编号 99 不存在”。
- `JIANXIA_TORCH_DEVICE=cpu`：强制CPU，不标记为GPU故障。
- Beat This注入 `CUDA out of memory`：自动CPU重载并完成，`engine=beat_this-final0, device_used=cpu, beat_count=52`，结果含回退原因。
- Demucs注入 `CUDA out of memory`：日志显示“GPU 推理异常 · 自动回退 CPU”，CPU完成两轨与切片，`device_used=cpu`，文件大小正常。
- 非设备错误 `ValueError('bad tensor shape')` 不降级。
- GPU自动化6项 + 全后端套件34 passed（包含真实CUDA Beat This/Demucs、注入OOM回退、渲染与既有功能）。

## 范围说明

本次只让神经网络推理使用GPU。FFmpeg成片编码仍libx264 CPU，PySceneDetect/OpenCV、librosa DSP和音频滤镜仍CPU；NVENC硬件编码不在此次范围。
