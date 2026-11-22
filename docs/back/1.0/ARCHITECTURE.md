# Copernicus 架构文档

## 一、总架构

Copernicus 是一个基于 FastAPI 的语音转文字 + 语义纠错服务。整体架构采用**分层设计**，将音频预处理、ASR 推理、LLM 纠错三个阶段解耦为独立服务，通过 Pipeline 编排协调。

### 请求处理全流程

```
客户端
  |
  | HTTP POST (multipart/form-data: 音频文件 + 可选热词)
  v
+-------------------+
|   FastAPI Router   |  --- 参数校验、文件大小限制、热词解析
+-------------------+
  |
  v
+-------------------+
|  PipelineService   |  --- 编排层, 计时, 异常兜底
+-------------------+
  |
  |--- 1. AudioService.preprocess()     音频格式标准化
  |       |
  |       v
  |    ffmpeg (subprocess, to_thread)
  |       |
  |       v
  |    16kHz / mono / WAV 临时文件
  |
  |--- 2. ASRService.transcribe()       语音转文字
  |       |
  |       v
  |    FunASR AutoModel (to_thread)
  |       |
  |       v
  |    ASRResult { text, segments[] }
  |
  |--- 3. CorrectorService.correct()   语义纠错 (仅 /transcribe)
  |       |
  |       v
  |    chunk_text() --> 并发 LLM 调用 --> merge_chunks()
  |       |
  |       v
  |    纠正后文本
  |
  |--- 4. AudioService.cleanup()        清理临时文件
  |
  v
+-------------------+
|   JSON Response    |  --- raw_text + corrected_text + segments + processing_time_ms
+-------------------+
```

### 分层结构

```
+---------------------------------------------------+
|                   Router Layer                     |
|   routers/transcription.py                         |
|   职责: HTTP 端点定义、参数校验、响应序列化          |
+---------------------------------------------------+
        |  Depends(get_pipeline)
        v
+---------------------------------------------------+
|                  Service Layer                     |
|   services/pipeline.py    --- 编排                 |
|   services/audio.py       --- 音频预处理            |
|   services/asr.py         --- FunASR 封装          |
|   services/corrector.py   --- LLM 纠错             |
+---------------------------------------------------+
        |
        v
+---------------------------------------------------+
|               Infrastructure Layer                 |
|   config.py       --- pydantic-settings 配置管理    |
|   exceptions.py   --- 异常体系                      |
|   schemas/        --- Pydantic 数据模型             |
|   utils/text.py   --- 文本分块与合并工具             |
+---------------------------------------------------+
```

## 二、功能模块详解

### 2.1 应用入口 (main.py)

**职责**: 创建 FastAPI 实例，管理服务生命周期。

**关键技术**:

- **Lifespan 上下文管理器**: 在应用启动时初始化所有服务（加载 ASR 模型到内存），关闭时释放资源。ASR 模型体积达数 GB，必须在启动阶段一次性加载，避免每次请求重复加载。
- **全局异常处理器**: 捕获 `CopernicusError` 体系内的异常，统一返回 JSON 错误响应。

### 2.2 配置管理 (config.py)

**职责**: 集中管理所有可配置项，支持 `.env` 文件和环境变量。

**关键技术**:

- **pydantic-settings BaseSettings**: 自动从环境变量和 `.env` 文件读取配置，带类型校验。
- **设备自动检测**: `resolve_asr_device()` 方法检测 CUDA 可用性，自动选择 GPU 或 CPU。

**配置项分类**:

| 分类 | 配置项                                       | 说明                    |
| ---- | -------------------------------------------- | ----------------------- |
| ASR  | asr_model_dir, vad_model_dir, punc_model_dir | 三个 ModelScope 模型 ID |
| ASR  | asr_device, asr_batch_size                   | 推理设备与批处理大小    |
| LLM  | llm_api_key, llm_base_url, llm_model_name    | OpenAI 兼容 API 配置    |
| LLM  | llm_temperature                              | 低温 (0.1) 减少幻觉     |
| 分块 | correction_chunk_size, correction_overlap    | 800 字分块, 100 字重叠  |
| 上传 | upload_dir, max_upload_size_mb               | 临时文件目录与大小限制  |

### 2.3 音频预处理 (services/audio.py)

**职责**: 将上传的任意格式音频转换为 FunASR 要求的标准格式。

**处理流程**:

```
原始音频 (mp3/mp4/flac/...)
  |
  | write_bytes --> 临时文件
  v
ffmpeg -y -i input -ar 16000 -ac 1 -f wav output
  |
  | 转换完成后删除原始临时文件
  v
16kHz / 单声道 / WAV 文件
```

**关键技术**:

- **`asyncio.to_thread`**: ffmpeg 是同步阻塞进程调用，通过 `to_thread` 放入线程池执行，避免阻塞事件循环。这是 Windows 环境下的兼容方案，因为 Windows 的 `ProactorEventLoop` 不支持 `asyncio.create_subprocess_exec`。
- **UUID 命名**: 临时文件使用 UUID 命名，避免并发请求文件名冲突。
- **finally 清理**: 无论转换成功或失败，都会删除上传的原始文件。

### 2.4 ASR 服务 (services/asr.py)

**职责**: 封装 FunASR，执行语音转文字推理。

**核心技术**:

- **FunASR AutoModel**: 集成三个子模型的端到端推理管线:
  - **Paraformer-large**: 主 ASR 模型，阿里达摩院中文语音识别 SOTA
  - **FSMN-VAD**: 语音活动检测，自动断句、切除静音段
  - **CT-Transformer PUNC**: 标点恢复，为转写文本添加标点符号

**推理流程**:

```
WAV 文件路径
  |
  v
model.generate(input, batch_size_s, hotword?)
  |
  v
ASRResult
  +-- text: 完整转写文本 (含标点)
  +-- segments[]: 按句分段
        +-- text: 句子文本
        +-- start_ms: 起始时间戳
        +-- end_ms: 结束时间戳
```

**关键设计**:

- **热词支持**: 通过 `hotword` 参数传入空格拼接的热词列表，提升专有名词识别率。
- **延迟加载**: `from funasr import AutoModel` 写在 `__init__` 内部，避免未安装 funasr 时模块导入失败。

### 2.5 LLM 纠错服务 (services/corrector.py)

**职责**: 利用大语言模型对 ASR 输出文本进行语义级纠错。

**核心解决的问题**: ASR 模型无法通过声学特征区分同音字（如"受权" vs "授权"），LLM 可以根据上下文语义进行判断。

**处理流程**:

```
ASR 原始文本 (可能数千字)
  |
  v
chunk_text(text, 800, 100)   --- 按句子边界分块, 每块 800 字, 重叠 100 字
  |
  v
[ chunk_1, chunk_2, ..., chunk_n ]
  |
  | asyncio.gather (并发)
  v
[ LLM(chunk_1), LLM(chunk_2), ..., LLM(chunk_n) ]
  |
  v
merge_chunks(corrected, 100)  --- 去重叠区域, 合并为完整文本
  |
  v
纠正后文本
```

**关键技术**:

- **AsyncOpenAI**: 使用异步客户端，LLM API 调用为纯 IO 操作，不阻塞事件循环。
- **分块策略**: 长文本按 800 字分块（在句子边界处切割），相邻块保留 100 字重叠，确保上下文连贯性。
- **并发调用**: 多个分块通过 `asyncio.gather` 并发发送给 LLM，显著减少总耗时。
- **降级策略**: 任何单个分块的 LLM 调用失败时，返回该分块的原始文本，保证服务不崩溃。
- **Prompt 约束**: System Prompt 严格限制 LLM 行为 -- 禁止重写句子结构、禁止过度书面化口语词汇、仅输出修正文本。

### 2.6 Pipeline 编排 (services/pipeline.py)

**职责**: 协调音频预处理、ASR 推理、LLM 纠错的完整流程。

**两种处理模式**:

| 方法            | 流程                        | 适用场景               |
| --------------- | --------------------------- | ---------------------- |
| `process()`     | 预处理 --> ASR --> LLM 纠错 | 需要高质量文本输出     |
| `process_raw()` | 预处理 --> ASR              | 仅需原始转写，无需纠错 |

**关键技术**:

- **`asyncio.to_thread`**: FunASR 的 `model.generate()` 是同步阻塞调用，通过 `to_thread` 将其放入线程池，避免阻塞 FastAPI 的事件循环。
- **计时**: 使用 `time.perf_counter()` 精确计算整个处理链路的耗时（毫秒级）。
- **资源清理**: 在 `finally` 块中删除临时 WAV 文件，确保磁盘不会被临时文件填满。

### 2.7 文本工具 (utils/text.py)

**职责**: 为 LLM 纠错提供文本分块与合并能力。

**分块策略 `chunk_text()`**:

- 优先在句子边界处（`。！？；` 等标点）切割，避免句中断裂
- 从目标位置向前回溯（最多回退半个块大小），寻找最近的句子结束符
- 未找到边界时执行硬切割

**合并策略 `merge_chunks()`**:

- 保留第一个分块的全部内容
- 后续分块跳过前 `overlap` 个字符（该部分与前一分块末尾重复）
- 拼接所有非重叠部分

### 2.8 依赖注入 (dependencies.py)

**职责**: 通过 FastAPI 的 `Depends` 机制从 `app.state` 中获取 `PipelineService` 单例。

**设计意义**: 服务实例在 lifespan 中创建一次，所有请求共享同一实例，避免重复加载模型。

### 2.9 异常体系 (exceptions.py)

```
CopernicusError (基类)
  +-- AudioProcessingError   ffmpeg 转换失败
  +-- ASRError               FunASR 推理失败
  +-- CorrectionError        LLM 调用失败 (实际采用降级策略, 极少抛出)
```

### 2.10 数据模型 (schemas/transcription.py)

**响应模型**:

| 模型                     | 字段                                                     | 用途                |
| ------------------------ | -------------------------------------------------------- | ------------------- |
| TranscriptionResponse    | raw_text, corrected_text, segments[], processing_time_ms | 完整转写 + 纠错响应 |
| RawTranscriptionResponse | raw_text, segments[], processing_time_ms                 | 仅 ASR 响应         |
| HealthResponse           | asr_loaded, llm_reachable                                | 健康检查响应        |

## 三、API 端点

| 方法 | 路径                     | 输入                                             | 输出                     |
| ---- | ------------------------ | ------------------------------------------------ | ------------------------ |
| POST | `/api/v1/transcribe`     | multipart: file(音频) + hotwords(可选 JSON 数组) | TranscriptionResponse    |
| POST | `/api/v1/transcribe/raw` | 同上                                             | RawTranscriptionResponse |
| GET  | `/api/v1/health`         | 无                                               | HealthResponse           |

## 四、核心技术标记

| 技术                        | 用途                                       | 模块                                    |
| --------------------------- | ------------------------------------------ | --------------------------------------- |
| **FunASR Paraformer-large** | 中文语音识别 SOTA 模型                     | services/asr.py                         |
| **FunASR FSMN-VAD**         | 语音活动检测与自动断句                     | services/asr.py                         |
| **FunASR CT-Transformer**   | 标点恢复                                   | services/asr.py                         |
| **OpenAI AsyncClient**      | 异步 LLM API 调用 (兼容 DeepSeek/Qwen 等)  | services/corrector.py                   |
| **asyncio.to_thread**       | 将同步阻塞操作 (FunASR/ffmpeg) 放入线程池  | services/pipeline.py, services/audio.py |
| **asyncio.gather**          | 并发 LLM 分块纠错                          | services/corrector.py                   |
| **ffmpeg**                  | 音频格式转换 (任意格式 --> 16kHz/mono/WAV) | services/audio.py                       |
| **pydantic-settings**       | 配置管理，支持 .env 和环境变量             | config.py                               |
| **FastAPI Lifespan**        | ASR 模型生命周期管理 (启动加载/关闭释放)   | main.py                                 |
| **FastAPI Depends**         | 服务单例的依赖注入                         | dependencies.py                         |

## 五、关键设计决策

1. **ASR 模型在 Lifespan 中加载**: 模型体积数 GB，启动时一次性加载到内存/显存，所有请求复用同一实例。
2. **同步推理用 `to_thread` 包装**: FunASR 是同步库，直接在异步事件循环中调用会阻塞所有请求。
3. **LLM 调用使用 AsyncOpenAI**: API 调用是纯 IO 操作，原生异步最高效。
4. **文本分块纠错**: 800 字分块 + 100 字重叠 + 句子边界切割，平衡上下文质量与 LLM token 限制。
5. **降级策略**: LLM 失败时返回 ASR 原始文本，保证"有字可看"优于"报错崩溃"。
6. **Windows 兼容**: 使用 `subprocess.run` + `to_thread` 替代 `asyncio.create_subprocess_exec`，规避 Windows ProactorEventLoop 的限制。
