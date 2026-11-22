# Copernicus

音视频听写与合规审核工作台。上传录音或录像后，系统可以完成带说话人和时间戳的转写、文本纠正和会议纪要，并可选做合规审核与多说话人音频合成。内置规则和纪要模板是虚构示例，不是专业结论。

![系统总览](docs/assets/system-overview.svg)

**技术栈**：后端 FastAPI + FunASR（Paraformer / SenseVoice）+ Ollama 或 OpenAI 兼容 LLM + ChatTTS + RapidOCR + YOLO；前端 React 19 + TypeScript + Vite + Zustand + DaisyUI。

## 仓库结构

| 目录 | 内容 |
|---|---|
| `backend/` | FastAPI 后端。`pyproject.toml` 要求 Python ≥ 3.12。CI 和 `deploy/install.sh` 用 pip，不把未合并的 uv 流程当成这里的安装步骤 |
| `frontend/` | React 前端（开发端口 3000，已配置 `/api` 代理到 8000） |
| `deploy/` | 生产部署：`install.sh` / `uninstall.sh` 与 systemd、Nginx 配置模板 |
| `docs/` | 文档（见下方导航），图片在 `docs/assets/`（全部为 SVG） |
| `logs/` | 开发日志（每 8 小时一个文件，已 gitignore） |

## 快速开始

下面的本地命令从仓库根目录开始，不需要 root。路径写成可执行文件，fish 和 bash 都能直接运行。`deploy/*.sh` 是 bash 脚本，生产安装才需要 root。

1. 后端使用公开模板，不使用已经从当前树拿掉的旧环境文件名。若本机还留着那些被跟踪过的文件，先把副本放到仓库外，再拉取；说明见 [migration.md](docs/generalization/migration.md)。

```
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
backend/.venv/bin/python -m pip install -e "./backend[dev]"
```

没有 NVIDIA GPU 时用上面的 CPU 版 PyTorch。生产脚本默认安装索引不同，见部署文档。模型不在仓库里。

2. 另开一个终端，仍从仓库根目录进入后端再启动。`run_dev.py` 不会自己切换目录。配置读的是当前工作目录下的 `.env`，所以必须先进入 `backend/`，才会读到 `backend/.env`；没有该文件就用代码默认值。开发服务监听 `0.0.0.0:8000`。

```
cd backend
.venv/bin/python run_dev.py
```

3. 再另开一个终端，从仓库根目录进入前端。开发端口是 3000，`/api` 代理到 8000。CI 使用 Node 22；安装脚本只检查 Node ≥ 20。锁文件是 `package-lock.json`。

```
cd frontend
npm ci
npm run dev
```

4. 检查同样不需要 root，也不下载模型。后端测试使用假对象。本轮文档修改没有重跑这些测试。

从仓库根目录进入 `backend/`：

```
cd backend
.venv/bin/ruff check src tests
.venv/bin/pytest -q
```

从仓库根目录进入 `frontend/` 后执行 `npx tsc -b`、`npm run lint`、`npm test`。GitHub Actions 在推送到 `master` 和 PR 时运行后端、前端和部署脚本检查。`cbbebd3` 那次推送的 CI 已成功；这次文档改动还没有提交，因此没有新的 CI。

**生产部署**：`deploy/install.sh` 是 bash，并且调用 `require_root`。在仓库根目录用 `sudo bash deploy/install.sh --dry-run` 预演。本轮没有真实执行安装。详见 [部署指南](docs/intro/deployment.md)。

## 文档导航

现状文档与代码放在一起维护。图在 `docs/assets/`，全部是 SVG。

仓库里的 `openapi.json` 是未更新的历史快照，缺少 `duplicate_rule_id` 等当前约定，不能当作现行接口定义，也不能用来生成新的客户端。需要现行说明时，只在已经授权、并且已经在跑的受控实例上查看 `/docs`。原始规范用该实例 `/docs` 实际加载的地址；当前代码没有改 `openapi_url`，库默认是 `/openapi.json`，若部署改过就以实例为准。不要为了刷新仓库快照去导入应用、启动模型或读取真实环境文件。

| 文档 | 讲什么 | 适合谁 |
|---|---|---|
| [features.md](docs/intro/features.md) | 从上传到纪要、合规、音频合成的链路 | 所有人，建议第一篇 |
| [backend-architecture.md](docs/backend-architecture.md) | 后端分层、流水线、任务、合规、配置 | 后端开发 |
| [frontend-architecture.md](docs/frontend-architecture.md) | 前端分层、状态和审核工作台 | 前端开发 |
| [third-party-integration.md](docs/third-party-integration.md) | REST 接入、错误码和重试 | 外部集成方 |
| [concurrency-capacity.md](docs/concurrency-capacity.md) | 排队、显存和容量上限 | 运维 |
| [deployment.md](docs/intro/deployment.md) | 安装脚本、模型、配置和排错 | 运维 |
| [migration.md](docs/generalization/migration.md) | 环境文件从哪读、拉取前如何备份 | 已有部署 |

其他目录是历史材料，不以它们代替上表：

- `docs/study/`：早期源码的学习笔记。
- `docs/back/`、`docs/front/`：早期设计和前端方案。
- `docs/prob/`：旧的手工部署样例。现行单元和 Nginx 模板在 `deploy/templates/`。样例里的机器地址和账号不要抄到新环境。

### 推荐阅读路径

- **新成员上手**：`features.md` → 按方向读 `backend-architecture.md` 或 `frontend-architecture.md`
- **外部系统对接**：`third-party-integration.md`
- **部署上线**：`deployment.md` → `concurrency-capacity.md`

## 当前状态与已知限制

- `cbbebd3` 的 CI 和 notify-afu 都已成功。那次结果不能代替本轮文档改动，也不能代替某台生产机器上的安装。本轮没有运行 `install.sh`。
- 没有鉴权，请放在受控网络或网关之后。
- 内置 13 条规则和五份纪要模板是虚构示例。上传正文只有与示例全文完全一致时才套用示例元数据，外部编号保持不变。同一批编号重复时返回 422，`code` 为 `duplicate_rule_id`。旧编号不再表示过去的行业规则。
- 没有合规评测集，不能给出准确率。人脸检测只进入声明了 vision 证据的规则；自定义 exact 规则默认不再做内置正则校验。
- 纪要正文是自由文本。行动项和决议另一次调用模型提取，本轮没有用真实模型评估。

完整列表见各文档末尾的"已知限制"。
