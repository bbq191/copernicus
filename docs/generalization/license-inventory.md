# 依赖与第三方许可核验（未完成）

状态：待权属确认。本次没有联网查询许可数据库，也没有把代码上传到第三方扫描服务。下表只说明仓库里能不能看到许可证文本。除字体外，都不能当成已经核验通过。

## 已在仓库中保留的许可

| 路径 | 结论 |
|---|---|
| `frontend/public/fonts/LICENSE.txt` | SIL Open Font License 1.1，保留 |
| `frontend/public/fonts/NOTICE.md` | Noto Sans CJK 子集的署名与生成方式，保留 |

仓库没有项目级开源许可证。本轮不新增。

## Python 直接依赖

来源：`backend/pyproject.toml`。仓库未附这些项目的许可证全文。

| 包 | 核验 |
|---|---|
| fastapi, uvicorn, python-multipart, pydantic-settings, httpx, openpyxl, python-frontmatter | 未见仓库内文本 |
| funasr, modelscope, torch, torchaudio | 未见仓库内文本；权重另计 |
| scikit-learn, soundfile, pycorrector, transformers | 未见仓库内文本 |
| flashtext, rapidocr, onnxruntime, pypinyin | 未见仓库内文本 |
| ultralytics, opencv-python-headless | 未见仓库内文本。上游常见的强 copyleft 许可尚未用版本号核对，列为阻断，不能写成已证实 |

开发依赖 pytest、pytest-asyncio、pytest-cov、ruff 同样未见仓库内许可证文本。

## 模型标识

运行配置引用的模型标识包括 ModelScope 上的语音模型、HuggingFace 上的纠错模型，以及 YOLO 人脸权重和 ChatTTS 权重的约定路径。权重文件当前不在版本库中。再分发许可不明，不能随开源发布。

## 前端直接依赖

来源：`frontend/package.json`。锁文件未逐条核对。包括 axios、react、react-dom、vite、vitest、docx、jspdf、wavesurfer.js、zustand 等。仓库内没有这些包的许可证全文。

## 使用方式

在权属和上表都有书面结论之前，依赖清单只用于内部排期，不能附在对外发布说明里。
