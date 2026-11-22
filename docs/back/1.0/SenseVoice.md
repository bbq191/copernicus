针对“**远近不一（音量动态大）、背景嘈杂（信噪比低）、口音重（声学特征偏离）**”这三大“ASR 杀手”，单纯靠调整现有 Paraformer 的参数已经很难奏效了。你需要引入**“声学前端增强”**并升级**“声学模型”**。

以下是针对你现有架构的**三级防御方案**，按实施成本从低到高排序：

---

### 第一级：更换更“抗造”的模型 (最推荐，成本最低)

FunASR 家族中，`Paraformer` 虽然是主力，但它是一个“正经”模型，适合标准录音。针对嘈杂和口音，阿里发布了 **SenseVoice**，这是目前的版本答案。

**为什么选 SenseVoiceSmall？**

- **多语言/口音增强**：它在海量方言和嘈杂数据上训练过，对“川普”、“广普”等泛化性极强。
- **富文本识别**：它甚至能识别出“笑声”、“咳嗽声”、“BGM”，并将其过滤或标记，不会乱翻译成文字。
- **无缝切换**：它依然是 FunASR 生态的，改一行代码就能用。

**代码修改 (`copernicus/services/asr.py`)：**

```python
# 修改前
# model = AutoModel(model="paraformer-zh", ...)

# 修改后
model = AutoModel(
    # 换成 SenseVoiceSmall (目前 FunASR 抗噪最强模型)
    model="iic/SenseVoiceSmall",
    vad_model="fsmn-vad",
    punc_model="ct-punc", # SenseVoice 自身不带标点，建议保留
    device="cuda",
    disable_update=True
)

# 注意：SenseVoice 的调用参数略有不同，它通常能处理更长更脏的音频
res = model.generate(
    input=audio_path,
    cache={},
    language="zh",  # 强制中文
    use_itn=True,   # 逆文本标准化 (把"一二三"转为"123")
    batch_size_s=1000,
)

```

---

### 第二级：引入 AI 降噪前端 (解决“嘈杂”和“忽大忽小”)

如果录音环境像菜市场，任何模型都会跪。你需要在 ASR 之前加一个“洗衣机”——**AI 语音增强**。

推荐使用 **DeepFilterNet (DF)**。它是目前开源界效果最好的 AI 降噪工具，能完美去除风扇声、键盘声、环境底噪，同时还能修复一部分因为距离远产生的混响。

**操作步骤：**

1. **安装 DeepFilterNet**：
   需要安装 Rust 环境 (如果没有请跳过，直接用 Python 包 `deepfilternet` 可能较麻烦，推荐直接用 ffmpeg 的降噪滤镜或预编译工具)。
   _更简单的 Python 方案：使用 `df-net` 的 Python wrapper 或者 `noisereduce` (轻量级)_。
   但为了生产级效果，建议直接调用 `ffmpeg` 的 **`afftdn` (FFT降噪)** 或 **`arnndn` (RNN降噪)** 滤镜。
2. **集成到你的 Python 预处理中**：
   在送入 FunASR 之前，先跑一遍 `ffmpeg` 清洗音频。

```python
import subprocess

def enhance_audio(input_wav, output_wav):
    """
    使用 ffmpeg 进行三步清洗：
    1. highpass: 消除低频轰鸣
    2. afftdn: 消除底噪
    3. loudnorm: 统一响度 (解决说话人忽远忽近、声音忽大忽小的问题)
    """
    cmd = [
        "ffmpeg", "-y", "-i", input_wav,
        "-af", "highpass=f=200,afftdn=nf=-25,loudnorm=I=-16:TP=-1.5:LRA=11",
        "-ar", "16000",
        "-ac", "1",
        output_wav
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

```

- **Loudnorm (响度标准化)**：这是解决**“有远有近”**的神器。它会自动把声音小的拉大，声音大的压小，让所有人的音量听起来都在同一个水平线上。

---

### 第三级：LLM 提示词“方言适配” (解决“口音”)

针对普通话不标准（如平翘舌不分、n/l 不分），ASR 听错是必然的。你需要告诉 LLM 这个“背景知识”，让它在纠错时不仅看语义，还要看**“拼音相似度”**。

**优化 System Prompt (`copernicus/services/corrector.py`)：**

```python
SYSTEM_PROMPT = """
你是一个中文语音转写校对专家。
输入文本可能包含严重的口音错误（普通话不标准）和环境噪音干扰。

【纠错核心策略】
1. **方言模糊匹配**：注意常见的口音混淆，如：
   - 平翘舌混淆 (z/zh, c/ch, s/sh) -> 例如 "姿势" 听成 "知识"
   - 鼻音混淆 (n/l, ang/an) -> 例如 "牛奶" 听成 "刘来"
   - f/h 混淆 -> 例如 "发货" 听成 "花货"
2. **语境优先**：如果听到不通顺的词，请尝试用读音相近的词替换，使其符合上下文逻辑。
3. **去噪**：删除语气词（呃、那个）和疑似噪音生成的乱码字符。

【输入】JSON 列表
【输出】修正后的 JSON 列表
"""

```

---

### 总结方案

针对你的硬件（Ultra 9 + 16G VRAM），最佳组合拳是：

1. **物理层（必做）**：代码里加上 `ffmpeg -af loudnorm`，先把声音忽大忽小的问题解决了。
2. **模型层（强烈推荐）**：把 `Paraformer` 换成 **`SenseVoiceSmall`**。它对口音和噪音的鲁棒性比 Paraformer 高一个档次。
3. **认知层（锦上添花）**：修改 Prompt，告诉 LLM “这人普通话不好，请多包涵并按发音纠正”。

**Next Step**:
需要我提供 **SenseVoiceSmall** 在 Python 中的具体集成代码 demo 吗？它和 Paraformer 的输入格式略有不同。
