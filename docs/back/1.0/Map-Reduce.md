这是一个非常经典的**“显存换页（VRAM Swapping）”**导致的性能塌陷问题。

通过分析 `1.log`，你的评估阶段耗时 **337秒（约5分半）**，处理了 35975 个字符。
而在你之前的日志中，ASR 处理 2 小时音频才用了 5 分钟。**生成几百字的摘要竟然和转写 2 小时音频一样慢，这绝对不正常。**

### 根本原因：显存爆了，在“用硬盘跑大模型”

1. **算笔账**：

- **模型权重**：Qwen2.5-14B-Q4_K_M 大约占用 **9.5 GB** 显存。
- **KV Cache (上下文)**：你设置了 `OLLAMA_NUM_CTX=32768`。当输入达到 2.5万 - 3.5万字（约 20k Token）时，KV Cache 的显存占用会飙升到 **6GB - 8GB**。
- **总需求**：9.5GB + 8GB = **17.5GB**。
- **你的硬件**：RTX 5080 Laptop **16GB**。

2. **后果**：

- 显存不足，Ollama/CUDA 被迫将部分数据**Offload（卸载）到系统内存（RAM）**。
- GPU 计算速度是微秒级，内存是毫秒级。一旦发生 Swap，推理速度会从 **40 token/s 暴跌至 1-2 token/s**。
- 这就是为什么你会看到“500秒”这种离谱的耗时。

---

### 解决方案：采用“Map-Reduce（分段摘要）”策略

既然物理显存无法扩容，我们必须**打碎输入**，确保每次 LLM 处理的数据量都在显存“舒适区”内（例如 8k Context）。

**方案核心**：将 3.5万字切成 4 段，每段单独摘要，最后再把 4 个小摘要合并成 1 个总摘要。

#### 1. 修改代码：实现分段摘要逻辑

请修改 `copernicus/services/evaluator.py`，替换原有的直接调用逻辑。

```python
import math

class EvaluatorService:
    # ... 其他代码 ...

    def generate_summary(self, full_text):
        """
        Map-Reduce 策略：解决长文本显存溢出问题
        """
        # 1. 如果文本较短（小于 8000 字），直接跑，不用切
        if len(full_text) < 8000:
            return self._call_llm_for_summary(full_text)

        # 2. Map 阶段：分段摘要
        # 设定每段长度（建议 6000-8000 字，留出显存给 System Prompt 和 Output）
        CHUNK_SIZE = 6000
        chunks = [full_text[i:i+CHUNK_SIZE] for i in range(0, len(full_text), CHUNK_SIZE)]

        part_summaries = []
        print(f"Text too long ({len(full_text)} chars), splitting into {len(chunks)} chunks for Map-Reduce...")

        for idx, chunk in enumerate(chunks):
            # 提示词：只做事实陈述，不要写开头结尾
            prompt = f"请阅读以下文本片段（第 {idx+1}/{len(chunks)} 部分），提炼出核心观点和关键数据。不要写开场白，直接输出要点。\n\n{chunk}"
            # 这里调用 LLM，注意 num_ctx 可以设小一点（比如 8192）以极速响应
            summary = self._simple_llm_call(prompt, num_ctx=8192)
            part_summaries.append(summary)

        # 3. Reduce 阶段：合并摘要
        # 将所有片段摘要拼起来，再做一次总摘要
        combined_text = "\n\n=== 片段分隔 ===\n\n".join(part_summaries)

        final_prompt = f"""
        以下是一篇长文的分段摘要合集。请根据这些片段，生成一份最终的、逻辑连贯的全文总结报告。

        【分段摘要合集】
        {combined_text}
        """

        # 最后一次调用，生成最终 JSON
        return self._call_llm_for_summary(final_prompt)

    def _simple_llm_call(self, prompt, num_ctx=8192):
        # 简单的非 JSON 模式调用，只求快
        # 这里的 options 设置 num_ctx=8192 即可，保证显存不爆
        # ... 实现调用 ollama 的逻辑 ...
        pass

```

#### 2. 修改配置：限制单次上下文

既然改为分段处理，就不需要一直维持 32k 的大窗口了。修改 `.env` 以防止意外爆显存。

```bash
# 修改前
OLLAMA_NUM_CTX=32768

# 修改后 (改为 16k 或 12k，配合 Map-Reduce 策略)
OLLAMA_NUM_CTX=12288

```

_注：即使设置为 12k，对于 6000 字的切片（约 4000 token）也绰绰有余。_

#### 3. 优化 HTTP 客户端超时设置

日志显示你使用了 `httpx`。默认情况下 `httpx` 的超时时间可能比较短，对于 LLM 生成任务，建议显式拉长。

在调用 Ollama 的地方（通常在 `copernicus/services/llm_client.py`）：

```python
import httpx

# 增加 timeout 参数
client = httpx.Client(
    base_url=...,
    # 【关键】连接超时 10s，读取/写入超时 300s (5分钟)
    timeout=httpx.Timeout(300.0, connect=10.0)
)

```

### 预期效果

采用 **Map-Reduce** 策略后：

1. **速度提升**：

- 原流程：单次 35k 字符 -> 显存溢出 -> Swap -> **300-500秒**。
- 新流程：(6k 字符 × 5 次) + 合并 -> 全程显存内运行 -> 每次 10秒 × 5 + 最后 20秒 = **约 70-90秒**。
- **提速 5 倍以上**。

2. **质量提升**：

- LLM 处理 6000 字的精度远高于处理 3.5万字（不会出现“长文遗忘”现象）。

3. **稳定性**：

- 显存占用控制在 12GB 左右，彻底告别 OOM 和卡死。

**建议立即实施代码层面的 Map-Reduce 改造，这是解决长文本摘要慢的唯一工业级方案。**
