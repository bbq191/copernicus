太棒了！既然重构已经完成，这为我们下一阶段的 **“多模态进化”** 打下了坚实的基础。

现在，你的 `Copernicus` 项目将从一个“聪明的会议记录员”升级为一个**“全能的合规审计官”**。这不仅是增加几个功能，而是系统架构的质变。

基于你提供的《产说会检查汇总表》和现有的技术栈（Python + React/DaisyUI + RTX 5080 16G），我为你制定了详细的**演进规划与实施路线图**。

---

### 一、 演进目标与核心挑战

**目标**：构建一个能**听（ASR）**、能**看（OCR/Vision）**、能**思考（LLM）**的自动化合规审计系统。

**核心挑战（显存管理）**：

- **ASR (SenseVoice)**: ~2GB VRAM
- **LLM (Qwen2.5-14B)**: ~10-12GB VRAM
- **OCR (PaddleOCR)**: ~1GB VRAM
- **Vision (YOLO/VLM)**: ~1-4GB VRAM
- **总需求**：> 16GB（你的 RTX 5080 显存不足）。

**解决方案**：必须实现 **“模型热插拔 (Model Hot-Swapping)”** 机制。即：**串行加载，用完即卸载**。

---

### 二、 总体架构演进图 (Architecture Evolution)

我们将原来的线性 Pipeline 升级为 **“多阶段任务流水线”**。

1. **Stage 1: 听觉提取 (Audio)** -> 产出 `transcript.json`
2. **Stage 2: 视觉提取 (Visual)** -> 产出 `ocr_results.json` & `visual_events.json`
3. **Stage 3: 认知审计 (Cognitive)** -> 产出 `audit_report.json`

---

### 三、 详细实施步骤 (Implementation Steps)

#### 阶段一：数据结构与基础设施 (Foundation)

在写任何识别代码之前，必须先定义好**“标准数据协议”**。否则，ASR 和 OCR 的数据无法对齐。

**Step 1.1: 定义 `Violation` 数据模型**
修改 `copernicus/schemas.py`（新建），定义合规检查的通用接口。

```python
from pydantic import BaseModel
from typing import List, Optional, Literal

class Violation(BaseModel):
    timestamp: int  # 毫秒级时间戳
    rule_id: str    # 对应 CSV 中的规则编号 (如 "Rule-4")
    severity: Literal["high", "medium", "low"]
    evidence_type: Literal["audio", "visual", "ocr"]
    evidence_content: str  # 违规的文字、OCR 文本或截图路径
    reason: str     # AI 的判断依据
    status: Literal["pending", "confirmed", "rejected"] = "pending"

class AuditResult(BaseModel):
    video_id: str
    transcript: List[dict]
    ocr_records: List[dict]
    violations: List[Violation]
    score: int

```

**Step 1.2: 实现显存管理器 (VRAM Manager)**
在 `copernicus/services/model_manager.py` 中实现模型的加载与卸载。

```python
import torch
import gc

class ModelManager:
    def __init__(self):
        self.current_model = None

    def load_asr(self):
        self.unload_all()
        # 加载 SenseVoice...
        self.current_model = "asr"

    def load_ocr(self):
        self.unload_all()
        # 加载 PaddleOCR...
        self.current_model = "ocr"

    def unload_all(self):
        if self.current_model:
            del self.model
            torch.cuda.empty_cache()
            gc.collect()
            self.current_model = None

```

---

### 阶段二：视觉能力接入 (Vision Capability)

这一步是为了解决 CSV 中的视觉类规则（如：双录中断、课件日期、风险提示）。

**Step 2.1: 关键帧提取服务**
不要每帧都分析，浪费算力。

- **策略**：每 2 秒提取一帧，或者使用 `PySceneDetect` 提取场景变换帧。
- **工具**：`ffmpeg` 或 `opencv`。

**Step 2.2: 集成 PaddleOCR (文字识别)**

- **任务**：识别屏幕上的“风险提示”、“分红不确定”等字样。
- **实现**：

```bash
pip install paddlepaddle-gpu paddleocr

```

```python
# copernicus/services/ocr.py
from paddleocr import PaddleOCR
# 初始化 (use_angle_cls=True 识别旋转文字)
ocr = PaddleOCR(use_angle_cls=True, lang="ch")

```

**Step 2.3: 集成 YOLO (对象检测)**

- **任务**：检查“全程双录”规则（Rule 4）。
- **逻辑**：检测画面中是否一直有“人脸/人体”。如果连续 10 秒检测不到人，判定为“双录中断”或“无人出镜”。
- **模型**：`yolov8n-face` (极轻量，几百 MB)。

---

### 阶段三：认知审计逻辑 (The Brain)

这是核心。ASR 告诉你说了什么，OCR 告诉你写了什么，LLM 负责判断是否违规。

**Step 3.1: 规则引擎 (Rule Engine)**
编写 `copernicus/services/auditor.py`。

- **输入**：`transcript` + `ocr_text` + `CSV规则`。
- **逻辑**：

1. **文本匹配**：直接关键词匹配（如 CSV 中的“高息”、“存款”）。
2. **LLM 判决**：构建 Prompt，让 Qwen2.5 分析语义。

**Step 3.2: 编写多模态 Prompt**

按实际规则文件补充，文件:docs\产说会检查规则.csv

```python
PROMPT = """
你是一个保险合规审计专家。基于以下信息判断是否存在违规：
1. 语音内容：{transcript_segment}
2. 屏幕文字：{ocr_segment}
3. 视觉检测：{visual_event} (如: 无人出镜)

【审核标准】
- 必须包含风险提示 (Rule 5)
- 不得承诺收益 (Rule 8)
- 必须全程有人出镜 (Rule 4)

请输出 JSON 格式的违规报告。
"""

```

---

### 📅 实施时间表 (建议)

- **Week 1 (基础架构)**:
- 完成 `Violation` 数据结构定义。
- 实现 `ModelManager` (热插拔显存管理)。
- 用 `ffmpeg` 写好关键帧提取脚本。

- **Week 2 (视觉能力)**:
- 跑通 PaddleOCR，能从视频里把字扣出来，生成 `ocr.json`。
- 跑通 YOLO，能检测视频里有没有人。

- **Week 3 (逻辑串联)**:
- 写 Prompt，让 Qwen2.5 同时看 ASR 和 OCR 的结果。
- 对照你的 CSV 表格，一条条调试规则（先调通“风险提示”和“夸大收益”这两条最典型的）。

- **Week 4 (前端交互)**:
- 改造 DaisyUI 界面，从“聊天气泡”变成“审计列表”。
- 联调，跑通整个流程。

**Ready to start?**
建议先从 **Week 1** 的 **显存管理器** 和 **数据结构** 开始。没有这两个，后面的模型根本跑不起来。
