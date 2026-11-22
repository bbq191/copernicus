---
title: Copernicus V1.1 架构改造计划
author: afu
date: 2026-04-28
---

# Copernicus V1.1 架构改造计划

## 1. 可行性结论

**总体结论：可行，置信度评级：高。**

当前代码库已完成约 80% 的目标功能实现，架构骨架与三阶段设计高度吻合。主要改造工作集中在**接口整合**、**显存热插拔落地**和**生命周期管理**三个方向，无需重写核心逻辑。

---

## 2. 现状对比分析

### 2.1 存储层 (Storage)

| 目标能力 | 当前状态 | 差距 |
|---|---|---|
| 5-10MB 分片上传 | 已完成 (`UploadSessionService`) | 无 |
| MD5/SHA-256 去重 | 已完成 (SHA-256 哈希索引) | 目标描述为 MD5，实现为 SHA-256，功能等价，无需修改 |
| 断点续传 | 已完成 (sessions 目录 + offset 机制) | 无 |
| 分片合并触发任务 | 已完成 (最后一块自动 submit) | 无 |
| 24 小时生命周期清理 | **缺失** | 需新增定时清理任务 |

### 2.2 基础 AI 层 (Base AI)

| 目标能力 | 当前状态 | 差距 |
|---|---|---|
| SenseVoice ASR 转写 | 已完成 (`asr_mode="sensevoice"` 配置项) | 无 |
| 正则/NLP 物理清洗 | 已完成 (四阶段 CorrectorService 第一阶段) | 无 |
| LLM 文字纠错 | 已完成 (TextCorrectorService + LLM chunking) | 无 |
| 智能摘要 | 已完成 (EvaluatorService Map-Reduce) | 摘要逻辑散落于 evaluation 模块，需集成到标准纪要流程 |
| `POST /api/v1/tasks/standard_minutes` 端点 | **缺失** | 当前端点为 `/api/v1/tasks/transcript`，功能更窄（无摘要） |
| 显存预算 12GB 上限保障 | **缺失** | ModelManager 骨架存在，但加载器未注册，无实际限制 |

### 2.3 高阶 AI 层 (Advanced AI)

| 目标能力 | 当前状态 | 差距 |
|---|---|---|
| 关键帧 OCR 识别 | 已完成 (RapidOCR + KeyframeExtractStage + OCRScanStage) | 无 |
| 视觉行为检测 (YOLO) | 已完成 (FaceDetectorService + FaceDetectStage) | 无 |
| 规则库对齐 (CSV→JSON) | 已完成 (RuleRegistry 13 条规则 + CSV/XLSX 解析) | 无 |
| CoT 多模态判决 (14B) | 已完成 (ComplianceService Map-Reduce + CoT Prompt) | 无 |
| `POST /api/v1/tasks/compliance_audit` 端点 | **缺失** | 当前路径为 `/api/v1/compliance/audit/async` |
| 热插拔机制 (Base AI 卸载) | **缺失** | ModelManager Phase 0 骨架未注册实际加载器 |

---

## 3. 风险点评估

### 风险 1：显存预算 12GB 强约束（优先级：高）

ASR (2GB) + Qwen2.5-7B (7-9GB) 理论在限，但 Ollama 的显存占用因 num_ctx 而波动。当前 `ollama_num_ctx=32768` 配置在标准纪要场景下可能超出 12GB 上限。

**建议**：标准纪要任务强制使用 `ollama_num_ctx_correction=4096`，合规审计任务允许使用更高上限但需先卸载 ASR 缓存。

### 风险 2：热插拔的原子性（优先级：中）

合规审计卸载 ASR/基础模型后，若推理中途失败，需保证能回退到"仅文本审计"模式，且状态机不卡死。

**建议**：在 ModelManager 的 `acquire()` 上下文管理器中捕获异常，确保卸载的反向操作（重新加载）能被触发。

### 风险 3：24 小时清理与持久化的冲突（优先级：低）

持久化模块将原始视频保存在 `uploads/{task_id}/`，生命周期清理需区分"原始上传文件"和"任务产物"，避免误删转写结果。

**建议**：只清理 `uploads/{task_id}/raw.*`（原始媒体文件），保留 `transcript.json`、`compliance.json` 等结果文件。

---

## 4. 改造任务清单

### Task 1：新增 `/api/v1/tasks/standard_minutes` 端点（核心）

**目标**：创建统一的"标准纪要"接口，整合转写 + 纠错 + 摘要三步，对齐 intro.md 中的 Base AI 定义。

**具体工作**：

- 在 `routers/task.py` 中新增 `POST /api/v1/tasks/standard_minutes` 端点
- 请求体复用现有 `TranscriptRequest`，额外增加 `generate_summary: bool = True` 参数
- 任务执行逻辑：Pipeline (ASR + 纠错) 完成后，若 `generate_summary=True`，自动触发 EvaluatorService 生成摘要
- 响应体在 `TaskResultsResponse` 基础上增加 `summary: str | None` 字段
- 旧端点 `/api/v1/tasks/transcript` 保持不变（向后兼容）

**显存约束**：该端点创建的任务，在 LLM 调用前强制设置 `num_ctx=ollama_num_ctx_correction`（4096），确保 ASR + LLM 总占用 ≤ 12GB。

---

### Task 2：新增 `/api/v1/tasks/compliance_audit` 端点

**目标**：将合规审计端点迁移至 `/api/v1/tasks/` 命名空间，与任务管理体系统一。

**具体工作**：

- 在 `routers/task.py` 或 `routers/compliance.py` 中新增 `POST /api/v1/tasks/compliance_audit` 端点
- 内部逻辑与 `/api/v1/compliance/audit/async` 完全一致
- 旧端点保持不变（向后兼容）
- 统一任务状态查询路径：`/api/v1/tasks/{task_id}` 可查询合规审计任务进度

---

### Task 3：ModelManager 热插拔落地

**目标**：将 Phase 0 骨架升级为实际可用的显存热插拔机制。

**具体工作**：

- 在应用启动 (`main.py` lifespan) 时，向 ModelManager 注册以下加载器：
  - `asr`：加载/卸载 ASRService 中的 FunASR 模型实例
  - `ocr`：加载/卸载 OCRService 中的 RapidOCR 实例
  - `face`：加载/卸载 FaceDetectorService 中的 YOLO 实例
- 合规审计 Pipeline 启动前，通过 ModelManager 协调显存：
  - 执行视觉分析阶段（OCR/YOLO）前：`acquire("ocr")` 和 `acquire("face")`
  - 执行 LLM 推理前：`unload("asr")`，确保 14B 推理有足够显存空间
- 在 `config.py` 中新增 `vram_budget_gb: float = 12.0` 配置项，供 ModelManager 参考

**回退策略**：若卸载/加载失败，任务降级为"仅文本审计"并写入 warning 日志，不抛出 500 错误。

---

### Task 4：存储层生命周期管理

**目标**：实现 24 小时原始媒体文件自动清理，控制磁盘占用。

**具体工作**：

- 新增 `services/lifecycle.py`，实现 `LifecycleService`
- 清理策略：
  - 扫描 `uploads/` 目录下所有任务子目录
  - 若任务状态为 `completed` 或 `failed`，且最后修改时间 > 24 小时，则删除 `raw.*`（原始媒体文件）
  - 保留 `transcript.json`、`compliance.json`、`evaluation.json`、`meta.json` 等结果文件
  - 对 `processing` 状态的任务跳过，避免误删正在处理的文件
- 触发方式：在 `main.py` lifespan 中使用 `asyncio.create_task` 启动后台定时任务（每小时执行一次）
- 在 `config.py` 中新增 `media_retention_hours: int = 24` 配置项

---

### Task 5：显存预算可观测性

**目标**：在健康检查端点中暴露显存状态，便于运维监控。

**具体工作**：

- 扩展 `/health` 端点返回体，新增 `vram` 字段：
  - `loaded_models`：当前已加载的模型列表
  - `estimated_used_gb`：各模型显存估算总和
  - `budget_gb`：配置的显存上限
- 显存估算值从 ModelManager 中读取（每个模型注册时附带 `vram_estimate_gb` 元数据）

---

## 5. 优先级与实施顺序

```
Task 2（合规审计端点重命名）  ──  复杂度极低，1小时内完成，先做
     |
     v
Task 1（standard_minutes 端点）  ──  需整合摘要逻辑，半天工作量
     |
     v
Task 3（ModelManager 热插拔）  ──  核心改造，1-2天，有回退策略降低风险
     |
     v
Task 4（生命周期管理）  ──  独立模块，半天工作量
     |
     v
Task 5（显存可观测性）  ──  锦上添花，最后做
```

---

## 6. 不需要改造的部分

以下模块**无需修改**，可直接复用：

- Pipeline 编排框架（Stage Protocol + Orchestrator）
- 所有 Pipeline Stage（9 个阶段均已满足需求）
- CorrectorService（四阶段文字纠错）
- ComplianceService（Map-Reduce + CoT 多模态审计）
- RuleRegistry（13 条保险规则）
- OCRService、FaceDetectorService（已实现，纳入 ModelManager 管理即可）
- UploadSessionService（分片上传完整可用）
- PersistenceService（持久化逻辑完整）
- 前端轮询机制（已支持细粒度状态上报）
