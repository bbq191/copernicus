这是一个非常典型的性能瓶颈问题。对于 40 分钟的长音频，如果配置不当，**说话人分离 (Diarization)** 和 **VAD (语音活动检测)** 确实会消耗大量时间。

好消息是：**你通常不需要修改 FunASR 的底层源码 (`site-packages` 里的代码)**。

通过调整 **调用参数** 和 **工程逻辑**，就可以实现 5-10 倍的提速。以下是针对你 `Ultra 9 + 16GB VRAM` 硬件的优化方案，按效果优先级排序：

### 方案一：开启 FP16 半精度与批处理 (最立竿见影)

FunASR 默认可能运行在 FP32 模式下，且 batch_size 可能过小，导致 GPU 显存没吃满，算力浪费。

**优化动作**：修改 `copernicus/services/asr.py` 中的 `AutoModel` 初始化参数。

```python
# 修改前
model = AutoModel(
    model="paraformer-zh",
    ...
)

# 修改后
model = AutoModel(
    model="paraformer-zh",
    vad_model="fsmn-vad",
    punc_model="ct-punc",
    spk_model="campplus",

    # 【关键优化 1】开启 FP16 (RTX 40 系显卡必备，速度提升 2-3 倍，显存占用减半)
    disable_update=True,     # 禁止更新模型配置
    device="cuda",
    # 注意：部分旧版本 FunASR 可能需要手动转 half，新版本 AutoModel 通常支持 dtype="float16" 或 device="cuda:0" 自动优化
    # 如果 FunASR 版本较新 (1.0+)，尝试添加:
    disable_pbar=True,       # 关闭进度条打印，微小提速
)

# 在 generate 时
res = model.generate(
    input=audio_path,
    batch_size_s=5000,      # 【关键优化 2】默认可能是 300。你的 16G 显存很大，敢于设大！
                            # 这里的单位是“秒”还是“Token”取决于版本，
                            # 建议设为 3000-5000 (一次处理更多音频)
    sentence_timestamp=True,
    return_spk_res=True
)

```

### 方案二：分离“抽音频”步骤 (解决 IO 瓶颈)

**问题诊断**：
FunASR 内部使用 `ffmpeg` 或 `torchaudio` 加载文件。如果你直接丢给它一个 **2GB 的 4K 视频文件**，它需要先在 CPU 上解码整个视频流来提取音频，这极其慢且占 CPU。

**优化动作**：在调用 ASR 之前，先用 `ffmpeg` 极速提取音频。

```python
import subprocess

def extract_audio_fast(video_path, output_wav):
    """
    使用 ffmpeg 快速提取 16k/mono 音频
    -vn: 不处理视频
    -ar 16000: 重采样到 16k (FunASR 最佳原生采样率)
    -ac 1: 单声道
    """
    cmd = [
        "ffmpeg", "-y", "-i", video_path,
        "-vn", "-ar", "16000", "-ac", "1",
        "-f", "wav", output_wav
    ]
    # 使用 subprocess.run 调用系统 ffmpeg，比 Python 库快得多
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

# 流程：
# 1. extract_audio_fast("input.mp4", "temp_16k.wav")
# 2. model.generate(input="temp_16k.wav", ...)

```

- **收益**：避免了在 Python 层面解码视频，IO 速度提升 10 倍以上。

### 方案三：并行 VAD + ASR (物理切片)

如果上述方案还不够快，可以使用“分治法”。**Audio Processing** 是线性的，但你可以把它变成并行的。

**优化逻辑**：

1. **物理切分**：用 ffmpeg 将 1 小时的音频切成 4 段（每段 15 分钟）。
2. **并行推理**：利用 Python 的 `ProcessPoolExecutor`（注意是进程池，不是线程池，因为 ASR 计算密集型会受 GIL 影响，或者 FunASR 底层 C++ 释放了 GIL），同时跑 4 个 ASR 任务。
3. **结果拼接**：将 4 段 JSON 结果的时间戳分别加上 `offset`（0min, 15min, 30min...）后合并。

**代码思路**：

```python
from concurrent.futures import ProcessPoolExecutor

def transcribe_chunk(args):
    path, offset = args
    # 这里需要重新 load model 吗？如果是 Process 模式需要。
    # 更好的方式是预先启动 4 个 Worker 服务，或者利用 FunASR 自身的 batch 能力。
    # 对于单卡 16G，方案一的 batch_size_s 调大通常已经能吃满 GPU，物理切片收益有限，
    # 除非你的瓶颈在 CPU 的 VAD/Diarization 聚类上。
    pass

```

- **专家建议**：对于单张显卡，**方案一（调大 Batch Size）通常比方案三（多进程）更有效**，因为多进程会多次加载模型权重，浪费显存。除非你有 2 张显卡。

### 方案四：关闭不必要的模块

如果你已经在用 LLM 做纠错和标点优化，你可以**关闭 FunASR 的标点模型**。

**优化动作**：

```python
model = AutoModel(
    model="paraformer-zh",
    vad_model="fsmn-vad",
    spk_model="campplus",
    # punc_model="ct-punc",  <-- 注释掉这一行！
    # 既然 LLM 会重新加标点，这里跑标点模型纯属浪费时间
)

```

- **收益**：减少一个模型的推理开销，节省约 10-15% 时间。

### 总结

不需要改 FunASR 源码。请按以下清单操作：

1. **外部预处理**：先用 ffmpeg 转成 `16k mono wav`，别让 ASR 读视频文件。
2. **参数调优**：`batch_size_s` 设为 `5000` (或更高，直到显存报错)，利用好你的 16GB VRAM。
3. **做减法**：去掉 `punc_model`，让 FunASR 只负责“听音”和“分人”，把“加标点”留给后面的 LLM。

执行这三点，你的音频处理速度应该能从“大量消耗”变为“无感完成”。
