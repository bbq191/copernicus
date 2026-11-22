这是一个典型的 **“上下文溢出 (Context Overflow)”** 导致的“假死”现象。

虽然 HTTP 返回了 200 OK，但 `title=` 和 `total_score=0` 表明 LLM 没有生成任何有效内容，或者生成的内容因为被截断而无法解析。

**根本原因诊断：**
你的输入文本被截断后仍有 **25,000 字符**（约等于 15k - 20k Tokens），而 **Ollama 默认的上下文窗口 (`num_ctx`) 只有 2048 或 4096 Tokens**。

当输入超过 `num_ctx` 时，Ollama 会自动丢弃大部分输入（通常是丢弃最早的 Prompt 指令），导致模型只看到一堆没头没脑的文字，完全不知道要干什么，于是输出空字符串或乱码，导致解析失败。

---

### 解决方案：三步修复

#### 第一步：强制扩大 Ollama 上下文窗口 (最关键)

你的 64GB 内存完全足够支撑 **32k** 上下文。你需要在 Python 调用 Ollama 时显式传递 `num_ctx` 参数。

**修改 `copernicus/services/evaluator.py` (或调用 LLM 的地方)：**

```python
# 原来的调用可能长这样：
# response = client.chat(model=..., messages=...)

# 修改为：
response = client.chat(
    model='qwen2.5:14b-instruct-q4_k_m',
    messages=[...],
    options={
        "num_ctx": 32768,  # 【关键】默认只有 2048，必须手动改为 32k
        "temperature": 0.1,
    },
    format='json' # 确保开启 JSON 模式
)

```

**或者，如果你使用环境变量控制 Ollama：**
虽然环境变量 `OLLAMA_NUM_CTX` 也可以设置默认值，但建议在代码里传参更稳妥。

#### 第二步：增加“原始响应”日志 (用于调试)

现在的日志只告诉你结果是空的 (`title=, total_score=0`)，没告诉你 LLM 到底吐出了什么。请在代码中打印 LLM 的 `raw_content`。

**修改代码逻辑：**

```python
# 在解析 JSON 之前，先打印原始返回
result_content = response['message']['content']
logger.info(f"LLM Raw Response: {result_content[:200]}...") # 打印前200个字符看看

try:
    data = json.loads(result_content)
except:
    logger.error("JSON Parse Failed! Raw content is not JSON.")

```

#### 第三步：检查 Prompt 位置

当文本极长（25000字）时，如果 System Prompt 在最前面，可能会因为距离太远被模型“遗忘”。

建议采用 **“三明治结构”**，在用户输入的**末尾**再重复一次指令：

```python
user_content = f"""
【待分析文本】
{long_text}

【再次提醒】
请忽略上述文本中的口语，仅输出 JSON 格式的摘要分析，包含 title, summary, scores。
"""

```

### 总结

问题不在后端逻辑，而在 **Ollama 的默认配置限制了你的发挥**。
只要把 `num_ctx` 从默认的 `4096` 改为 `32768`，你的 25000 字长文就能被完整“吃”进去，摘要也就自然能生成了。
