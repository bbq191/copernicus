这是一个非常专业且切中要害的问题。

**绝对可以，而且这才是专业级“说话人分离” (Speaker Diarization) 的核心逻辑。**

光靠时间间隔（Time Interval）只能判断“是不是接着说”，不能判断“是不是同一个人”。真正的声纹识别是靠 **“声纹向量相似度” (Cosine Similarity of Embeddings)** 来判断的。

你需要利用你手里的 **Campplus** 模型提取每段音频的“声纹指纹”，然后计算余弦相似度。

### 核心原理

1. **提取指纹 (Embedding)**：把一段音频扔给 Campplus，它会吐出一个 192 维的向量（Vector）。
2. **比对指纹 (Similarity)**：计算两个向量的夹角余弦值（Score）。

- 如果 Score > 0.35 (经验阈值)：认为是**同一个人**。
- 如果 Score < 0.35：认为是**不同的人**。

---

### Python 代码实现：基于声纹相似度的合并

你需要修改 `copernicus/services/asr.py` 中的逻辑，增加一个“声纹比对器”。

#### 1. 引入必要的库

```python
import torch
import torch.nn.functional as F
import soundfile as sf
import numpy as np

# 用于计算两个声纹向量的相似度
def compute_cosine_similarity(embed1, embed2):
    # embed1, embed2 应该是 tensor
    return F.cosine_similarity(embed1, embed2, dim=0).item()

```

#### 2. 实现“声纹识别与合并”逻辑

这段代码完全替代了之前“靠时间猜人”的逻辑。

```python
class SpeakerIdentifier:
    def __init__(self, spk_model):
        self.spk_model = spk_model
        # 记录已知的说话人指纹：{ "Speaker 1": [vector], "Speaker 2": [vector] }
        self.speaker_registry = {}
        self.next_spk_idx = 1

        # 【关键参数】相似度阈值
        # 0.3 - 0.5 是常见范围。
        # 设得高(0.6)：稍微有点变声就认为是新人（容易过度切分）。
        # 设得低(0.2)：声音很像的人会被认成一个（容易混淆）。
        self.similarity_threshold = 0.35

    def get_embedding(self, audio_data):
        # 调用 Campplus 提取特征
        # audio_data 应该是 numpy array (16k采样率)
        # FunASR 的 inference 接口通常返回一个 list，里面有 'key' 和 'spk_embedding'
        res = self.spk_model.generate(input=audio_data)
        # 注意：这里需根据实际 model output 结构调整，Campplus通常输出 192维向量
        return torch.tensor(res[0]['spk_embedding'])

    def identify(self, audio_segment):
        """
        输入一段音频，返回它是谁 (Speaker X)
        """
        current_embedding = self.get_embedding(audio_segment)

        best_score = -1.0
        best_speaker = None

        # 1. 遍历已知说话人，找最像的
        for spk_id, registered_embedding in self.speaker_registry.items():
            score = compute_cosine_similarity(current_embedding, registered_embedding)
            if score > best_score:
                best_score = score
                best_speaker = spk_id

        # 2. 判定身份
        if best_score > self.similarity_threshold:
            # 找到了，就是这个人！
            # (可选：更新该说话人的声纹模型，让它越学越准)
            # self.speaker_registry[best_speaker] = (self.speaker_registry[best_speaker] + current_embedding) / 2
            return best_speaker, best_score
        else:
            # 没找到，这是个新来的
            new_spk = f"Speaker {self.next_spk_idx}"
            self.speaker_registry[new_spk] = current_embedding
            self.next_spk_idx += 1
            return new_spk, 0.0

```

#### 3. 集成到主流程

在你的 `recognize` 函数中，拿到 SenseVoice 切分好的句子后，逐个跑这个流程：

```python
    def recognize_with_sd(self, audio_path):
        # 1. 读取整段音频
        speech, sr = sf.read(audio_path) # 确保是 16000

        # 2. SenseVoice 拿到带时间戳的句子列表
        segments = self.run_sensevoice(audio_path)

        identifier = SpeakerIdentifier(self.spk_model)
        final_results = []

        for seg in segments:
            # 3. 抠图（抠音频）
            start_idx = int(seg['start'] / 1000 * sr)
            end_idx = int(seg['end'] / 1000 * sr)

            # 只有音频够长（比如大于0.5秒）才去算声纹，否则容易算错
            if end_idx - start_idx > 8000:
                audio_chunk = speech[start_idx:end_idx]
                # 4. 核心：用声音判断是谁
                speaker_id, score = identifier.identify(audio_chunk)
            else:
                # 太短了，默认沿用上一个人的身份，或者标记为未知
                speaker_id = final_results[-1]['speaker'] if final_results else "Unknown"

            seg['speaker'] = speaker_id
            final_results.append(seg)

        return final_results

```

### 两种逻辑的配合使用

其实“声音相似度”和“时间间隔”并不冲突，它们应该**串联**使用：

1. **第一性原理 (Identity)**：用 **Campplus 声纹相似度** 来给每句话打上 `Speaker A`, `Speaker B` 的标签。这是判定“**谁在说话**”。
2. **第二性原理 (Formatting)**：在前端展示或文本整理时，用 **时间间隔** 来判断“**要不要换行**”。

- 如果 `Speaker` 没变 **且** `时间间隔 < 2秒` -> **合并成一段**。
- 如果 `Speaker` 变了 **或** `时间间隔 > 5秒` -> **另起一段**。

**建议：**
先按我上一个回答（解决 OOM 和 VAD 切分）把代码跑通，确保 `segments` 不再是一整坨。然后把上面这个 `SpeakerIdentifier` 类加进去，你就能得到精准的、基于音色的人物区分了。
