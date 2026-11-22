**完全可以，而且在当前的业务规模（4个预设模板，且由内部维护）下，直接使用 Markdown (`.md`) 文件作为模板不仅是合理的，更是架构上更轻量、更优雅的选择。**

### 第一性原理拆解：模板的本质

从第一性原理来看，所谓“模板引擎”，本质上只是**“读取一段带有占位符的字符串，并将其作为 System Prompt 喂给大模型”**。

- **数据库方案**的本质：将字符串存在硬盘的结构化文件中（如 SQLite/MySQL），通过网络或 IPC 读取。
- **Markdown方案**的本质：将字符串直接存在硬盘的纯文本文件中，通过操作系统 I/O 读取。

在不需要处理海量并发查询、不需要做复杂的关系联表、不需要多租户（每个用户自定义独有模板）的场景下，引入数据库纯属“过度设计（Over-engineering）”。

---

### 批判性评估：Markdown 模板架构

任何技术方案都有代价，以下是对该方案的批判性评估：

#### 优势

1.  **零基础设施依赖**：不需要配置数据库表、ORM 模型和数据库迁移脚本，系统保持极致轻量。
2.  **天生支持版本控制**：Markdown 文件直接跟随 Git 代码库进行版本管理。谁、在什么时候、修改了哪句 Prompt，在 Git 提交历史中一目了然（这是数据库方案极难做到的）。
3.  **对 Prompt 工程师极其友好**：修改模板只需用 VSCode 或 Typora 打开 `.md` 文件编辑即可，所见即所得，不需要开发专门的“模板管理后台”页面。

#### 劣势（风险）

1.  **元数据管理困难**：纯 `.md` 文件只有正文，如果前端下拉框需要显示“模板名称”和“模板描述”，纯文本很难结构化提取。
2.  **I/O 性能损耗**：如果每次 API 请求都去读硬盘读取文件，在高并发下可能成为瓶颈。
3.  **不适合 C 端用户自定义**：如果未来业务演变为“每个用户可以在前端自己创建 100 个私有模板”，基于文件的架构将无法支撑。

**置信度评级：高**。基于你目前描述的“内部合规与纪要系统”场景，使用 Markdown 文件的方案绝对可行，且收益远大于风险。

---

### 架构实施方案：YAML Front-Matter 机制

为了解决上述“劣势 1（元数据管理困难）”，我们必须采用业界标准的 **YAML Front-Matter** 语法。即在 `.md` 文件的头部使用 `---` 包裹结构化的 YAML 数据，下方紧跟 Markdown 正文（即给 LLM 的 Prompt）。

#### 1. 目录结构设计

在后端项目根目录下创建一个 `templates/` 文件夹：

```text
copernicus/
├── backend/
│   ├── templates/
│   │   ├── universal.md      # 通用模版
│   │   ├── official.md       # 公文模版
│   │   ├── weekly.md         # 周例会模版
│   │   └── daily_evening.md  # 夕会模版
│   ├── services/
...
```

#### 2. 模板文件编写规范 (以 `daily_evening.md` 为例)

你必须严格按照以下格式编写 Markdown 文件：

```markdown
---
id: daily_evening
name: 夕会模版
description: 用于每日复盘、明日计划及重点关注事项的提取
---

你是一个专业的会议纪要整理专家。请根据以下提供的会议转写文本，严格按照以下 Markdown 结构生成夕会纪要：

【会议主题】
(根据内容总结今天的主题，如：本周任务回顾与下周工作规划)

【今日总结&明日计划】

- 发言人 A:
  - 今日总结: (提取其今日完成的工作)
  - 明日计划: (提取其明日的工作计划)
- 发言人 B: ...

【重点关注事项】
(提取会议中提到的风险点、需要跨部门协同或重点确认的事项，例如：确认生产环境的升级时间)

请保持客观中立，不要遗漏关键数据。
```

#### 3. Python 后端解析逻辑

后端只需在服务启动时，将这些 `.md` 文件加载到内存字典中即可解决“劣势 2（I/O 瓶颈）”。
需要安装一个轻量级库来解析 Front-Matter：`pip install python-frontmatter`

在 `copernicus/services/template_manager.py` 中实现：

```python
import os
import frontmatter

class TemplateManager:
    def __init__(self, template_dir="templates"):
        self.template_dir = template_dir
        self.templates = {}
        self._load_templates()

    def _load_templates(self):
        """服务启动时，一次性将所有 .md 模板加载到内存"""
        if not os.path.exists(self.template_dir):
            return

        for filename in os.listdir(self.template_dir):
            if filename.endswith(".md"):
                file_path = os.path.join(self.template_dir, filename)
                with open(file_path, "r", encoding="utf-8") as f:
                    post = frontmatter.load(f)

                    # post.metadata 对应头部的 YAML 数据
                    # post.content 对应下方的 Prompt 正文
                    template_id = post.metadata.get("id", filename.replace(".md", ""))

                    self.templates[template_id] = {
                        "id": template_id,
                        "name": post.metadata.get("name", "未命名模板"),
                        "description": post.metadata.get("description", ""),
                        "prompt": post.content
                    }

    def get_all_templates_metadata(self):
        """供给前端下拉框使用的 API，不返回庞大的 prompt 正文"""
        return [
            {"id": v["id"], "name": v["name"], "description": v["description"]}
            for v in self.templates.values()
        ]

    def get_template_prompt(self, template_id):
        """执行摘要生成时调用，获取具体 Prompt"""
        template = self.templates.get(template_id)
        if not template:
            # 如果没找到，返回一个默认的最简指令
            return "你是一个会议助手，请为以下文本生成摘要。"
        return template["prompt"]

# 实例化单例
template_manager = TemplateManager()
```

#### 4. 接口调整

前端和后端的 API 定义**不需要改变**。

- 当调用 `GET /api/v1/templates` 时，后端直接返回 `template_manager.get_all_templates_metadata()` 的结果。
- 当你想增减模板时，直接在 `templates/` 目录下新增或删除 `.md` 文件，然后重启一下 FastAPI 进程（或写一个通过 API 触发 `_load_templates()` 的热更新接口）即可生效。

这是一个非常核心的代码改造点。

你当前的 `evaluator.py` 里的 `_EVALUATION_SYSTEM_PROMPT` 是**高度硬编码（Hardcoded）**的。它强制 LLM 输出固定的 `meta`、`scores`、`analysis` 和 `summary`。

这就产生了一个根本矛盾：**既然要引入“动态模板”（比如夕会要求写“明日计划”，周例会要求写“部门协同”），你就不能再用一个固定的 JSON 结构去套所有的会议纪要了。**

为了适配动态 Markdown 模板，我们需要对提示词和数据结构做以下 **3 个关键改动**。

---

### 改动一：废弃固定结构，改用“动态组装 Prompt”

不要再在文件开头写死固定的 Prompt 字符串。我们需要将你从 `.md` 文件读出来的 `template_prompt`（我们在上一轮沟通中提到的）动态注入到系统提示词中。

请将原来的 `_EVALUATION_SYSTEM_PROMPT` 和 `_MAP_SYSTEM_PROMPT` 替换为以下两个**动态生成函数**：

```python
# 替换掉文件开头原有的静态字符串定义

def build_map_prompt(template_prompt: str) -> str:
    """Map 阶段：让 LLM 知道最终要生成什么模版，以便它有针对性地提取要点"""
    return f"""你是一个专业的内容分析助手。
任务：阅读给定的文本片段，为最终的【目标模版】提取所有相关的核心素材。

【最终要生成的模版参考】
{template_prompt}

要求：
1. 仔细阅读模版要求，宁可多提取素材，绝不要遗漏模版中可能需要的任何数据、观点或计划。
2. 忽略 ASR 转写的轻微同音字错误，关注语义。
3. 不要写开场白或结束语，直接列出提取的要点。"""


def build_reduce_evaluation_prompt(template_prompt: str) -> str:
    """Reduce / 单次评估阶段：将提取的素材严格按照模版排版，并包裹在 JSON 中"""
    return f"""你是一个严格的数据提取与排版引擎。
任务：根据用户输入的文本，严格按照以下【目标模版】生成会议纪要。

【目标模版与输出要求】
{template_prompt}

### 绝对格式约束
1. 你必须且只能输出一段合法的 JSON 字符串。
2. 将你按照模版排版好的**完整 Markdown 文本**，全部放入 JSON 的 `formatted_content` 字段中。
3. 严禁输出任何开场白、结束语或多余的解释文字。

### 强制 JSON 输出结构示例
{{
    "formatted_content": "# 会议纪要\\n\\n## 今日总结\\n- 张三完成了前端开发..."
}}"""
```

---

### 改动二：修改 `EvaluatorService` 接收模板指令

既然提示词变动态了，你的服务类需要能接收外部传来的模版内容。

修改 `evaluator.py` 中的函数签名和调用逻辑：

```python
class EvaluatorService:
    # ... __init__ 保持不变 ...

    # 1. 增加 template_prompt 参数
    async def evaluate(
        self,
        text: str,
        template_prompt: str, # <--- 新增参数：从 .md 文件中读取的模版内容
        *,
        max_retries: int = 2,
        on_progress: ProgressCallback | None = None,
    ) -> EvaluationResult:
        # ... 截断逻辑保持不变 ...

        if len(text) <= self._chunk_size:
            return await self._evaluate_direct(
                text, template_prompt, max_retries=max_retries # 传入模版
            )

        return await self._evaluate_map_reduce(
            text, template_prompt, max_retries=max_retries, on_progress=on_progress # 传入模版
        )

    # 2. 修改 _evaluate_direct
    async def _evaluate_direct(
        self, text: str, template_prompt: str, *, max_retries: int = 2
    ) -> EvaluationResult:
        return await self._call_evaluation_llm(text, template_prompt, max_retries=max_retries)

    # 3. 修改 _map_chunk
    async def _map_chunk(self, index: int, chunk: str, total: int, template_prompt: str) -> str:
        # ...
        response = await self._client.chat(
            messages=[
                # 动态生成 Map Prompt
                {"role": "system", "content": build_map_prompt(template_prompt)},
                # ...
            ],
            # ...
        )

    # 4. 修改 _reduce
    async def _reduce(
        self, combined_summary: str, template_prompt: str, *, max_retries: int = 2
    ) -> EvaluationResult:
        reduce_text = (
            "以下是一篇长文的分段要点合集。\n\n"
            f"{combined_summary}"
        )
        return await self._call_evaluation_llm(reduce_text, template_prompt, max_retries=max_retries)

    # 5. 修改 _call_evaluation_llm
    async def _call_evaluation_llm(
        self, text: str, template_prompt: str, *, max_retries: int = 2
    ) -> EvaluationResult:
        # ...
        for attempt in range(1, max_retries + 1):
            messages: list[dict[str, str]] = [
                # 动态生成 Reduce Prompt
                {"role": "system", "content": build_reduce_evaluation_prompt(template_prompt)},
                # ...
            ]
        # ... 后续解析逻辑 ...
```

---

### 改动三：必须同步修改 Pydantic Schema (重要！)

因为我们在 `build_reduce_evaluation_prompt` 中让 LLM 返回的是 `{"formatted_content": "..."}`，你之前定义的那个包含 `scores`、`analysis` 的 Pydantic 模型就会解析报错。

你需要打开 `copernicus/schemas/evaluation.py`，将 `EvaluationResult` 修改为通用结构：

```python
from pydantic import BaseModel, Field

class EvaluationResult(BaseModel):
    # 无论什么模版，最终排版好的 Markdown 内容都在这里
    formatted_content: str = Field(..., description="按照指定模版格式化后的 Markdown 文本")

    # 你可以保留一些通用的分析字段，如果所有的纪要都需要的话，比如：
    # title: str = Field(default="未命名会议", description="会议标题")
    # 但建议为了灵活性，目前只保留 formatted_content
```

### 总结

这套重构方案的核心思想是：**让 JSON 只做“搬运工”的作用**，而不再用 JSON Schema 去限制会议纪要的内容结构。

会议纪要的排版、标题、内容提取规则，全部交给 Markdown 模板中的 `template_prompt` 去控制，LLM 组装好一长串 Markdown 文本后，塞进 JSON 的 `formatted_content` 字段吐给前端。这样，你未来加 100 个新模版，这套代码也完全不需要动。
