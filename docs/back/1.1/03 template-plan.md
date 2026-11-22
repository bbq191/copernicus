---
title: Copernicus V1.1 动态模板驱动会议纪要 — 开发计划
author: afu
date: 2026-04-29
---

# Copernicus V1.1 动态模板驱动会议纪要 — 开发计划

## 1. 背景与目标

当前 `EvaluatorService` 的系统提示词完全硬编码，固定输出包含评分、分析、摘要的通用文本评估 JSON。这一设计与"会议纪要"的实际业务需求存在根本矛盾：

- 夕会纪要需要按说话人列出"今日总结"与"明日计划"
- 公文纪要需要正式段落体，不需要评分
- 周例会纪要需要区分汇报内容与会议要求

**本次改造目标**：将 Prompt 从代码中分离，改为由 `.md` 模板文件驱动，支持在不改动任何代码的前提下扩展或修改纪要格式。

本次改造为**纯后端改造，不涉及前端**。

---

## 2. 整体架构设计

### 2.1 核心思路

```
模板文件 (.md)
    |
    v
TemplateManager (启动时一次性加载，驻留内存)
    |
    v
Router 接收 template_id 参数
    |
    v
TaskStore 将 template_id 传入后台任务
    |
    v
EvaluatorService 接收 template_prompt，动态构建 Map / Reduce Prompt
    |
    v
LLM 按模板排版，输出 {formatted_content, title}
```

### 2.2 模板文件格式规范（YAML Front-Matter）

每个模板文件由两部分组成：

- **头部（Front-Matter）**：使用 `---` 包裹的 YAML 块，包含 `id`、`name`、`description` 三个元数据字段，供 `GET /api/v1/templates` 接口返回给 API 调用方。
- **正文**：对 LLM 的 Prompt 指令，描述输出格式要求和提取规则。正文是给 LLM 读的，必须写成**指令语气**，而非输出样例。

4 个模板的元数据规划如下：

| 文件名 | id | name | description |
|---|---|---|---|
| `universal.md` | universal | 通用模版 | 适用于一般会议，输出主题、内容、结论与待办 |
| `official.md` | official | 公文模版 | 适用于正式公文会议，输出正式段落体纪要 |
| `weekly.md` | weekly | 周例会 | 适用于周例会，区分汇报内容与会议要求 |
| `daily_evening.md` | daily_evening | 夕会 | 适用于每日复盘，按说话人输出今日总结与明日计划 |

**重要**：docx 原件中的内容是*输出样例*，编写 `.md` 文件时需将其改写为 LLM 可执行的*指令*，需内容负责人确认后再动手。

### 2.3 EvaluationResult Schema 变更

废弃旧结构（meta / scores / analysis / summary），统一替换为：

| 字段 | 类型 | 说明 |
|---|---|---|
| `formatted_content` | `str` | LLM 按模板排版后的完整 Markdown 正文 |
| `title` | `str`（默认空字符串）| LLM 从内容中提炼的会议标题，用于存档和日志标识 |

`scores`、`analysis`、`meta.keywords`、`summary` 等字段全部废弃。这些字段属于通用文本评估语义，与"模板化会议纪要"定位不符。

### 2.4 Map-Reduce Prompt 动态注入机制

**Map 阶段**（分段提取要点）：提示词中注入模板内容，让 LLM 知晓最终需要生成什么格式，以便有针对性地提取素材，而非盲目总结。

**Reduce 阶段 / 直接评估阶段**（最终输出）：提示词中注入模板内容，要求 LLM 严格按模板排版，并将结果包裹在指定 JSON 结构中输出。JSON 仅用于搬运 Markdown 字符串，不承载结构化的内容约束。

---

## 3. 变更文件清单

共 **9 个文件**，其中 4 个为新建 `.md` 模板，5 个为 Python 代码修改。

### 3.1 新建文件

```
backend/templates/
    universal.md        新建，通用模版（同时作为 fallback 默认模板）
    official.md         新建，公文模版
    weekly.md           新建，周例会
    daily_evening.md    新建，夕会
```

### 3.2 修改文件

```
backend/src/copernicus/
    config.py                    新增 templates_dir 配置项
    schemas/evaluation.py        EvaluationResult 精简为 {formatted_content, title}
    services/template_manager.py 新建，TemplateManager 模块
    services/evaluator.py        Prompt 动态化，函数签名新增 template_prompt 参数
    services/task_store.py       submit_text_evaluation 新增 template_id 参数
    routers/evaluation.py        两个端点新增 template_id 字段 + 新增 GET /templates 端点

tests/
    test_evaluator.py            同步更新断言（匹配新 Schema）
```

---

## 4. 各模块详细说明

### 4.1 config.py

新增一个配置项：

- `templates_dir`：模板目录的路径，类型为 `Path`，默认值 `./templates`。生产部署时可通过环境变量覆盖为绝对路径，避免工作目录不一致导致加载失败。

### 4.2 schemas/evaluation.py

`EvaluationResult` 精简后只保留两个字段，其余嵌套模型（`EvaluationMeta`、`EvaluationScores`、`EvaluationAnalysis`）全部删除。

`EvaluationResponse` 中的 `evaluation` 字段类型引用保持不变，不需要单独修改。

### 4.3 services/template_manager.py（新建）

该模块承担三个职责：

1. **加载**：在服务启动时，遍历 `templates_dir` 目录，解析所有 `.md` 文件的 Front-Matter 和正文，存入内存字典，以 `id` 为键。
2. **查询元数据**：对外提供方法，返回所有模板的 `id / name / description` 列表，供 `GET /api/v1/templates` 使用。
3. **查询 Prompt**：对外提供方法，按 `template_id` 返回模板正文（即 Prompt 指令）。`template_id` 不存在时，自动 fallback 到 `universal` 模板；若 `universal` 也不存在，则返回一条最简指令兜底。

**生命周期**：`TemplateManager` 的实例在 `main.py` 的 `lifespan` 事件中初始化（而非模块级直接实例化），确保它能感知 `settings.templates_dir` 配置，并在其他服务之前完成加载。

**依赖注入**：在 `dependencies.py` 中新增 `get_template_manager` 函数，Router 层通过 FastAPI `Depends` 获取单例，保持与其他服务一致的注入模式。

**第三方依赖**：需在 `pyproject.toml`（或 `requirements.txt`）中新增 `python-frontmatter` 依赖，用于解析 YAML Front-Matter。

### 4.4 services/evaluator.py

主要变更是**函数签名升级**和**静态 Prompt 动态化**：

- 将文件开头的两个硬编码常量字符串替换为两个动态构建函数：`build_map_prompt(template_prompt)` 和 `build_reduce_evaluation_prompt(template_prompt)`。
- `evaluate`、`_evaluate_direct`、`_map_chunk`、`_reduce`、`_call_evaluation_llm` 五个方法均新增 `template_prompt: str` 参数，由外部传入，内部不再依赖全局常量。
- `_call_evaluation_llm` 中的 JSON 解析逻辑需同步更新，改为解析 `{formatted_content, title}` 结构，并构造新版 `EvaluationResult`。
- Map 阶段的 `num_predict` 参数可适当提高（当前 1024），因为新 Map Prompt 指导 LLM 提取与模板对应的具体素材，输出量会增加。

### 4.5 services/task_store.py

`submit_text_evaluation` 方法新增可选参数 `template_id: str = "universal"`，默认值保证向后兼容。该参数传入后台异步任务 `_run_text_evaluation`，后者负责调用 `template_manager.get_template_prompt(template_id)` 取出 Prompt，再传入 `EvaluatorService.evaluate`。

由于 `_run_text_evaluation` 是 `task_store` 的内部方法，需确认其能访问到 `TemplateManager` 实例，建议在 `TaskStore.__init__` 中新增 `template_manager` 参数，与 `evaluator`、`compliance` 等服务保持一致的注入模式。

### 4.6 routers/evaluation.py

**修改已有端点**：

- `POST /evaluate/text/async`：Form 中新增 `template_id: str = Form(default="universal")` 字段，透传给 `store.submit_text_evaluation`。
- `POST /evaluate/transcript/async`：同样新增 `template_id` 字段（可作为 Query 参数或 Header，以兼容不方便改造 Form 的第三方系统），默认值 `"universal"`。

**新增端点**：

```
GET /api/v1/templates
```

返回所有可用模板的元数据列表，格式如下：

```
[
  {"id": "universal",     "name": "通用模版",  "description": "..."},
  {"id": "official",      "name": "公文模版",  "description": "..."},
  {"id": "weekly",        "name": "周例会",    "description": "..."},
  {"id": "daily_evening", "name": "夕会",      "description": "..."}
]
```

该接口无副作用，无需鉴权，API 调用方在提交评估任务前可先调用此接口获取合法的 `template_id`。

---

## 5. 接口变更汇总

| 接口 | 类型 | 变更内容 |
|---|---|---|
| `GET /api/v1/templates` | 新增 | 返回所有模板元数据列表 |
| `POST /api/v1/evaluate/text/async` | 修改 | Form 新增可选字段 `template_id`，默认 `"universal"` |
| `POST /api/v1/evaluate/transcript/async` | 修改 | 新增可选字段 `template_id`，默认 `"universal"` |
| 任务结果 `evaluation` 字段 | 修改 | 废弃 `meta/scores/analysis/summary`，新增 `formatted_content` 和 `title` |

旧版 `scores`、`analysis` 等字段在任务结果中**不再返回**，API 调用方需同步更新对结果的解析逻辑。

---

## 6. 数据流程图

```
                     启动阶段
                        |
            TemplateManager 扫描 templates/ 目录
                        |
              加载 4 个 .md 文件到内存字典
                        |
                     就绪

                     运行阶段
                        |
     POST /evaluate/text/async  {text, template_id}
                        |
              Router 取出 template_id
                        |
       TaskStore.submit_text_evaluation(text, template_id)
                        |
              后台异步任务启动
                        |
     TemplateManager.get_template_prompt(template_id)
                        |
          EvaluatorService.evaluate(text, template_prompt)
                        |
                  文本长度判断
               /                \
          短文本                 长文本
             |                     |
     _evaluate_direct          _evaluate_map_reduce
             |                  /              \
     Reduce Prompt         Map Prompt      Map Prompt（并发）
             |              各分段提取素材        |
             |                  \              /
             |               合并分段要点
             |                     |
             |                Reduce Prompt
             |                     |
             +---------------------+
                        |
             LLM 输出 {formatted_content, title}
                        |
            EvaluationResult(formatted_content, title)
                        |
               持久化写入 evaluation.json
                        |
              任务状态置为 completed
```

---

## 7. 实施顺序

按依赖关系，建议严格按以下顺序执行，每步完成后运行现有测试，确认无回归：

```
Step 1：新建 templates/ 目录，编写 4 个 .md 模板文件
        前置：需内容负责人确认每个模板的 Prompt 指令内容
        验证：人工检查 YAML Front-Matter 语法是否合法

Step 2：config.py 新增 templates_dir 配置项

Step 3：schemas/evaluation.py 精简 EvaluationResult

Step 4：新建 services/template_manager.py，并在 main.py lifespan 中初始化
        验证：启动服务后调用 GET /api/v1/templates，确认 4 个模板均返回

Step 5：修改 services/evaluator.py（Prompt 动态化 + Schema 适配）
        验证：运行 test_evaluator.py（此时会因 Schema 变更而失败，需同步更新断言）

Step 6：修改 services/task_store.py（新增 template_id 参数）

Step 7：修改 routers/evaluation.py（新增 template_id 字段 + GET /templates 端点）
        验证：端到端提交一个带 template_id 的评估任务，检查结果中 formatted_content 是否按模板排版
```

---

## 8. 注意事项

1. **模板文件不进入 Docker 镜像构建缓存层**：`templates/` 目录应与业务代码分开管理，建议在 `Dockerfile` 中单独 `COPY templates/ ./templates/`，以便修改模板时无需重新构建整个镜像。

2. **热更新需重启**：当前设计为启动时一次性加载，修改模板文件后需重启 FastAPI 进程才能生效。如需运行时热更新，可在 `TemplateManager` 中暴露 `reload()` 方法并配套一个管理端点，但当前业务规模不需要，按需扩展。

3. **Reduce Prompt 的 JSON 转义**：模板正文中可能含有 `{` 和 `}` 等字符（如示例章节中的占位说明），在将其嵌入 Python f-string 时需对花括号做双写转义（`{{` 和 `}}`），否则会触发 `KeyError`。

4. **fallback 优先于报错**：`TemplateManager.get_template_prompt` 在找不到指定 `template_id` 时，应静默 fallback 到 `universal` 并写入 warning 日志，不应向调用方抛出 4xx 错误。API 调用方若传入非法 `template_id`，得到的是通用纪要而非错误，行为符合鲁棒性原则。

5. **python-frontmatter 依赖版本**：当前最高版本为 1.1.0，安装时建议锁定小版本（如 `python-frontmatter>=1.0,<2.0`）。
