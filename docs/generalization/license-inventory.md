# 依赖与第三方许可

状态：待权属确认。下表来自公开的 PyPI / npm 包元数据，没有上传本仓库源码。仓库没有项目级开源许可证，本文件不新增许可证，也不能当成发布许可。

下表是此前按公开元数据记下的版本，本轮没有重新查询 PyPI 或 npm。默认分支的 CI 和 `deploy/install.sh` 使用 pip，不把 `backend/uv.lock` 或未合并分支上的 uv 流程当成已经支持的安装方式。某个版本的许可证字段为空时，表中的对照不能当成该锁定版本已经核实。

## 仓库内已有文本

| 路径 | 结论 |
|---|---|
| `frontend/public/fonts/LICENSE.txt` | SIL Open Font License 1.1 |
| `frontend/public/fonts/NOTICE.md` | Noto Sans CJK 子集署名，保留 |

## Python 此前记录版本（非本轮 pip 安装实测清单）

| 包 | 锁定版本 | 公开元数据 |
|---|---|---|
| fastapi | 0.143.2 | PyPI `license_expression`：MIT |
| uvicorn | 0.54.0 | BSD-3-Clause |
| funasr | 1.4.16 | MIT |
| modelscope | 1.40.2 | PyPI `license_expression`：Apache-2.0 |
| torch | 2.14.1 | PyPI `license_expression`：Apache-2.0 及 LLVM-exception、BSD、BSL-1.0、MIT |
| torchaudio | 与 torch 同套 | 未单独打开该版本页面，标未知 |
| ultralytics | 8.4.178 | AGPL-3.0 |
| rapidocr | 3.10.0 | 该版本字段为空。项目当前页为 Apache-2.0，未在该版本核实 |
| pycorrector | 1.1.4 | Apache 2.0 |
| onnxruntime | 1.31.0 | MIT |
| transformers | 4.57.6 | Apache-2.0 |
| pypinyin | 0.55.0 | MIT |
| httpx | 0.28.1 | BSD-3-Clause |
| openpyxl | 3.1.5 | MIT |
| scikit-learn | 1.9.1 | 该版本字段为空。项目当前页为 BSD-3-Clause，未在该版本核实 |
| soundfile | 0.13.1 | BSD-3-Clause |
| flashtext | 2.7 | 分类器为 MIT，`license` 字段为空 |
| opencv-python-headless | 5.0.0.93 | 锁定版本未返回许可证字段。项目当前页写 Apache 2.0，未在 5.0.0.93 上核实 |

模型权重（ModelScope 语音模型、纠错模型、YOLO、ChatTTS）不在版本库中，再分发许可未知。

## 前端已安装的直接依赖

来自本机 `frontend/node_modules/*/package.json` 的 `license` 字段，不是扫描服务的结论。

| 包 | 版本 | license 字段 |
|---|---|---|
| react / react-dom | 19.3.0 | MIT |
| vite | 7.3.6 | MIT |
| vitest | 5.0.3 | MIT |
| axios | 1.20.0 | MIT |
| docx | 9.8.1 | MIT |
| jspdf | 4.2.1 | MIT |
| wavesurfer.js | 7.12.12 | BSD-3-Clause |
| zustand | 5.0.15 | MIT |
| typescript | 5.9.3 | Apache-2.0 |

`ultralytics` 8.4.178 的公开字段是 AGPL-3.0。这表示分发时要单独确认义务，不是“凡是 AGPL 就一律不能发布”的结论。清单没有覆盖传递依赖，也不是 SBOM。代码权属未确认之前，仍然不能把本仓库当作已经获准的开源发布。
