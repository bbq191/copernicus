这是一个非常专业的工程问题。**结论是：不需要放弃，但需要“解耦”调用。**

你说得对，SenseVoice 本身是一个 End-to-End 的模型，它专注于“听写”和“情感识别”，原生并不像 Paraformer 管道那样“自动”串联了 Campplus（说话人模型）。

但只要稍微改变一下代码逻辑，采用**“先听写，后认人”**的策略，你就能同时拥有 **SenseVoice 的高识别率** 和 **Campplus 的说话人区分**。

以下是实现方案：

### 核心逻辑：ASR 与 SD (Speaker Diarization) 解耦

不要指望一个 `AutoModel` 把所有事情做完。我们将任务拆分为两步，利用你 `.env` 里已经有的 `SPK_MODEL_DIR`。

1. **Step 1 (ASR)**: 用 **SenseVoiceSmall** 拿到精准的文字和**句级时间戳** (Timestamp)。
2. **Step 2 (SD)**: 根据 Step 1 的时间戳，把对应的音频切片送给 **Campplus**，识别出是谁说的。

---

### Python 代码实现 (Glue Code)

你需要在 `copernicus/services/asr.py` 中增加一段“胶水代码”。

#### 1. 初始化两个模型

```python
from funasr import AutoModel

class SpeechService:
    def __init__(self):
        # 1. 加载“最强之耳” SenseVoice (负责听内容)
        self.asr_model = AutoModel(
            model="iic/SenseVoiceSmall",
            device="cuda",
            disable_update=True
        )

        # 2. 加载“声纹识别” Campplus (负责认人，用你 .env 里的路径)
        self.spk_model = AutoModel(
            model="iic/speech_campplus_sv_zh-cn_16k-common",
            device="cuda",
            disable_update=True
        )
        print("ASR & SPK Models Loaded.")

```

#### 2. 编写“听写+认人”的流水线

SenseVoice 会返回每一句话的 `start` 和 `end` (毫秒)。我们利用这个时间，从原始音频里“抠”出这一段，扔给 Campplus 算声纹。

```python
    def recognize(self, audio_path):
        # --- Step 1: SenseVoice 极速听写 ---
        # SenseVoice 的输出自带 timestamp，非常精准
        res = self.asr_model.generate(
            input=audio_path,
            cache={},
            language="zh",
            use_itn=True,
            batch_size_s=1000,
        )
        # res 通常是一个列表，第一项包含 'text' 和 'detail' (取决于版本)
        # 假设 res[0]['text'] 是带标签的富文本，我们需要它的 detail

        # 注意：SenseVoiceSmall 输出格式可能需要清洗，这里假设我们拿到了 sentence 列表
        # 如果是 batch 推理，需要遍历。这里以单文件为例。
        sentences = parse_sensevoice_result(res) # 需封装解析逻辑，提取 start/end/text

        # --- Step 2: Campplus 补全说话人 ---
        import soundfile as sf
        import torch

        # 读取完整音频 (numpy array)
        speech, sample_rate = sf.read(audio_path)

        final_result = []

        for sent in sentences:
            # 1. 根据时间戳切片音频 (注意采样率换算)
            start_sample = int(sent['start'] / 1000 * sample_rate)
            end_sample = int(sent['end'] / 1000 * sample_rate)

            # 保护逻辑：片段太短(小于0.2s)可能无法识别声纹，直接沿用上一个或标为未知
            if end_sample - start_sample < 3200: # 0.2s * 16000
                spk_id = "Unknown"
            else:
                sub_audio = speech[start_sample:end_sample]

                # 2. 送入 Campplus 识别声纹 embedding
                # 注意：这里需要 Campplus 的推理接口，通常是 generate
                # 如果是 Cluster 模式，需要收集所有 embedding 后聚类
                spk_res = self.spk_model.generate(sub_audio)
                spk_id = spk_res[0]['spk_id'] # 伪代码，视具体返回结构

            final_result.append({
                "speaker": f"Speaker {spk_id}",
                "timestamp": format_time(sent['start']),
                "timestamp_ms": sent['start'],
                "text": sent['text']
            })

        return final_result

```

_(注意：真正的声纹识别通常不是对每句话单独分类，而是提取所有句子的 Embedding 向量，然后做 K-Means 聚类。FunASR 提供了 `sv_pipeline` 可以简化这个过程。)_

### 更简单的“偷懒”方案：3D-Speaker Pipeline

如果不想自己写聚类算法，FunASR 提供了现成的 `sd` (Speaker Diarization) 管道。你可以**并行**跑两个任务，然后合并。

1. **任务 A (ASR)**: 跑 SenseVoice -> 得到 `[00:00-00:05] 文字`
2. **任务 B (SD)**: 跑 Campplus Diarization 管道 -> 得到 `[00:00-00:10] Speaker 1`
3. **合并 (Merge)**: 遍历 ASR 结果，看这段时间落在 SD 结果的哪个区间里。

```python
# 伪代码：基于时间轴的对齐
def merge_asr_and_sd(asr_results, sd_results):
    for text_seg in asr_results:
        # 找到 sd_results 中与 text_seg 时间重叠最大的那个 speaker
        speaker = find_best_overlap(text_seg, sd_results)
        text_seg['speaker'] = speaker
    return text_seg

```

### 总结

1. **不会放弃功能**：你可以完美保留说话人分离。
2. **推荐做法**：使用 **解耦模式**。

- 用 **SenseVoice** 解决“听不清、口音重”的问题。
- 用 **Campplus** 解决“是谁说”的问题。

3. **性能影响**：Campplus 非常轻量，且不需要像 ASR 那样逐帧解码，所以**增加的时间成本几乎可以忽略不计**。

**建议**：
先按我上一个回答把 **SenseVoice** 跑通，拿到准确的文字（哪怕先全是 Speaker 1）。然后再加这个“胶水代码”把 Speaker 补回来。这是风险最小的升级路线。
