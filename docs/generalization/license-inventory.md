# 依赖与第三方许可

状态：待权属确认。本文件不是完整 SBOM，也不是法律授权，不能当成发布许可。仓库没有项目级开源许可证，本文件不新增也不更换许可证。

## 核验日期与方法

- 核验日期：2026-11-29。
- 方法：按 `backend/uv.lock` 与 `frontend/package-lock.json` 中的锁定版本，查询公开的 PyPI JSON API（`https://pypi.org/pypi/<name>/<version>/json`）和 npm registry（`https://registry.npmjs.org/<name>/<version>`）。优先记录 `license_expression`，没有时再看 `license` 字段与 `License ::` 分类器。
- 没有把本仓库源码上传到任何第三方扫描服务；下表是包元数据对照，不是对实际链接方式的法律判断。
- 默认分支的 CI 和 `deploy/install.sh` 使用 pip，不把 `backend/uv.lock` 或未合并分支上的 uv 流程当成已经支持的安装方式。这里的锁定版本只用于对照公开元数据。
- 某个版本的许可证字段为空或无法在该锁定版本核实时，继续标未知，不编造。

## 仓库内已有文本

| 路径 | 结论 |
|---|---|
| `frontend/public/fonts/LICENSE.txt` | SIL Open Font License 1.1 |
| `frontend/public/fonts/NOTICE.md` | Noto Sans CJK 子集署名，保留 |

## Python 直接依赖（按锁定版本核对的公开元数据）

| 包 | 锁定版本 | 公开元数据（2026-11-29 核验） |
|---|---|---|
| fastapi | 0.143.2 | `license_expression`：MIT |
| uvicorn | 0.54.0 | `license_expression`：BSD-3-Clause |
| python-multipart | 0.0.32 | `license_expression`：Apache-2.0 |
| pydantic-settings | 2.16.0 | `license_expression`：MIT |
| funasr | 1.4.16 | `license`：The MIT License；分类器 MIT |
| modelscope | 1.40.2 | `license_expression`：Apache-2.0 |
| torch | 2.14.1 | `license_expression`：Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND MIT |
| torchaudio | 2.11.0 | `license` 字段为空；分类器 BSD License。具体 BSD 变体未在该版本核实，标部分未知 |
| ultralytics | 8.4.178 | `license`：AGPL-3.0；分类器 AGPLv3+ |
| rapidocr | 3.10.0 | `license_expression`：Apache-2.0 |
| pycorrector | 1.1.4 | `license`：Apache 2.0 |
| onnxruntime | 1.31.0 | `license`：MIT License；分类器 MIT |
| transformers | 4.57.6 | `license`：Apache 2.0 License |
| pypinyin | 0.55.0 | `license`：MIT |
| httpx | 0.28.1 | `license`：BSD-3-Clause |
| openpyxl | 3.1.5 | `license`：MIT |
| scikit-learn | 1.9.1 | `license_expression`：BSD-3-Clause |
| soundfile | 0.14.0 | `license`：BSD 3-Clause License（早先记录的 0.13.1 与当前锁定版本不同，以本行为准） |
| flashtext | 2.7 | `license` 字段为空；分类器 MIT。按分类器记录，字段本身仍为空 |
| opencv-python-headless | 5.0.0.93 | `license`：Apache 2.0；分类器 Apache Software License |
| python-frontmatter | 1.3.0 | `license_expression`：MIT |

模型权重（ModelScope 语音模型、纠错模型、YOLO、ChatTTS）不在版本库中，再分发许可未知。

## 前端直接依赖（按锁定版本核对的公开元数据）

| 包 | 版本 | license 字段（2026-11-29 核验） |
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

## 分发口径

`ultralytics` 8.4.178 的公开字段是 AGPL-3.0。这表示分发时要单独确认义务，不是“凡是 AGPL 就一律不能发布”的结论，也不是“可以发布”。清单没有覆盖传递依赖，不是 SBOM。代码权属未确认、项目许可证未选择之前，仍然不能把本仓库当作已经获准的开源发布。**本文件不构成发布授权。**
