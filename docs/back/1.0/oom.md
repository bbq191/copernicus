这是一个极其典型的 **“显存爆炸 (OOM)”** 错误。

错误日志里这句 `Tried to allocate 267.63 GiB` 揭示了真相：你的代码试图一次性将 **整段长音频（可能是几十分钟）** 塞进显存进行 Attention 矩阵计算。SenseVoice 是 Transformer 架构，计算复杂度随长度呈平方级增长 ()，处理 40 分钟音频需要 267GB 显存，而你只有 16GB。

**根本原因：没有开启 VAD（语音活动检测）切分，或者切分参数配置错误。**

请按照以下步骤修改你的 Python 代码，强制将长音频切成小块处理：

### 核心修复：挂载 VAD 模型并限制切片长度

你需要修改 `copernicus/services/asr.py` 中的 `AutoModel` 初始化和 `generate` 调用。

#### 1. 修改 `AutoModel` 初始化 (必须挂载 fsmn-vad)

**SenseVoiceSmall 本身不带切分功能**，必须显式挂载 `fsmn-vad`。如果之前你的代码里没有 `vad_model` 参数，它就会把整个文件当成一句话处理。

```python
# copernicus/services/asr.py

model = AutoModel(
    model="iic/SenseVoiceSmall",
    # 【修复关键 1】必须挂载 VAD 模型，否则无法切分长音频
    vad_model="iic/speech_fsmn_vad_zh-cn-16k-common-pytorch",
    vad_kwargs={"max_single_segment_time": 30000}, # 【修复关键 2】强制限制最长切片为 30秒
    device="cuda",
    disable_update=True
)

```

#### 2. 修改 `generate` 调用 (开启批处理)

你的 `.env` 里设置了 `ASR_BATCH_SIZE=300`，但在 SenseVoice 的语境下，参数名通常是 `batch_size_s` (按秒计算) 或 `batch_size`。

```python
# copernicus/services/asr.py -> transcribe 函数

res = model.generate(
    input=audio_path,
    cache={},
    language="zh",
    use_itn=True,

    # 【修复关键 3】开启 VAD 切分合并
    # 意思：先用 VAD 切碎，然后拼凑成 60秒(60000ms) 以内的小批次送给 GPU
    merge_vad=True,
    merge_length_s=60,

    # 【修复关键 4】显存保护
    # 这里的 batch_size_s 指的是“一刀切下去的总时长阈值”
    # 建议设置为 60 (秒) 或者如果你用的是 token 数，请参考 FunASR 文档
    # 安全起见，直接用 merge_length_s 控制即可
)

```

### 3. 检查你的 `.env` 配置

你提到的 `ASR_BATCH_SIZE=300` 如果被代码直接用作了“一次处理的句子数量”，那也会爆显存。

建议调整 `.env` 逻辑，或者直接在代码里写死安全值：

- **错误理解**：`Batch Size = 300` (一次进 300 个音频片段) -> **炸显存**
- **正确理解**：`Batch Size Limit = 60s` (一次进总长 60 秒的音频) -> **安全**

### 总结解决方案

**不要试图调整 PyTorch 的分配策略（expandable_segments），那治标不治本。**

**立即修改代码：**

1. 在 `AutoModel` 里加上 `vad_model="fsmn-vad"`。
2. 在 `AutoModel` 里加上 `vad_kwargs={"max_single_segment_time": 30000}`。

这一刀下去，267GB 的需求瞬间会变成 2GB，你的 16GB 显卡将绰绰有余。
