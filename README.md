# Copernicus

音视频转写、纪要和合规审核工作台。后端是 FastAPI，前端是 React。语音识别、文本纠正、纪要和合规审核都可以使用模型；内置合规规则和纪要模板只是虚构示例，正式使用时请换成自己的规则。

本说明按当前默认分支编写。未合并的其他分支不在这里当作已经支持的安装方式。

## 本地运行

下面两段都从仓库根目录开始。后端需要 Python 3.12。默认分支的 CI 用 pip，不要求 uv。仓库里虽然有 `uv.lock`，未合并分支上的 uv 流程不能当成这里的安装步骤。

```bash
cd backend
python3.12 -m venv .venv
. .venv/bin/activate
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install -e ".[dev]"
pytest -q
python run_dev.py
```

`python run_dev.py` 在 `backend/` 里启动开发服务，默认端口 8000。没有 NVIDIA GPU 时用上面的 CPU 版 PyTorch。有 GPU 时可以改用与本机 CUDA 匹配的 PyTorch 源，并在部署脚本里去掉 `--cpu`。模型权重不在仓库里，首次真实转写才会下载；测试使用假对象，不需要模型和外网大模型。

再开一个终端，仍从仓库根目录：

```bash
cd frontend
npm ci
npm test
npm run dev
```

开发时前端把 `/api` 代理到本机 `8000`，可用 `VITE_DEV_API_PROXY` 修改。复制 `backend/.env.example.public` 为 `backend/.env` 后再填写本机地址。公开模板里没有真实密钥。

## 部署

生产安装见 `docs/intro/deployment.md`。脚本默认使用公开模板，不读取环境凭据文件。GPU 是可选的。

## 规则

规则库页面和 `docs/intro/features.md` 说明了审核流程。内置 13 条规则保留原编号，只用于演示匹配和证据来源，不是法律判断。
