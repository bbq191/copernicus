# 配置迁移（只说明，不自动执行）

日期：2026-11-22。本文不读取、不打印、不覆盖任何环境文件。没有提供可以自动把旧文件写进 `backend/.env` 的脚本。

## 程序实际读哪里

`Settings` 使用 pydantic-settings，文件名写死为当前工作目录下的 `.env`（`backend/src/copernicus/config.py`）。优先级是：进程环境变量，然后是这个 `.env`，最后是代码默认值。

- 开发时在 `backend/` 执行 `python run_dev.py`，读的是 `backend/.env`。
- 生产单元的 `WorkingDirectory` 是应用目录下的 `backend/`，同样读该目录的 `.env`。单元不把应用配置放进 `EnvironmentFile`；只有 `HF_HUB_OFFLINE`、`MODELSCOPE_CACHE`、`PYTORCH_CUDA_ALLOC_CONF` 这类进程环境写在单元里（`deploy/templates/copernicus-backend.service.in`）。
- `backend/.env.example.public` 只是公开模板，不会被自动加载。
- 名为 `.env.prod` 或 `.env.example` 的文件不会被 `Settings` 自动打开。

## 索引里已经拿掉的两个路径

`backend/.env.prod` 和 `backend/.env.example` 不在当前树里。更早的提交仍然保存着这两个对象。拉取包含这次删除的提交时，Git 会从工作区删掉当时被跟踪的同名文件。

在拉取之前，把需要留下的副本复制到仓库外面。不要把副本再提交回仓库，也不要在工单或文档里粘贴内容。本文只支持事先做好的仓库外备份。没有备份时，交给已经授权的维护者处置；不要为了恢复去打印历史对象。工作区里这些被跟踪过的文件如果已经改过，正常拉取会停下来；不要用强制覆盖去解决。

`deploy/install.sh` 在 `backend/.env` 已经是普通文件时会原样保留，不会用模板覆盖。缺少该文件时，才从 `backend/.env.example.public`（或显式的 `ENV_TEMPLATE`）生成一份，并写入上传目录和 CORS。模板不能是符号链接，也不能使用 `.env`、`.env.prod`、`.env.example`、`auth.json` 这些文件名。

自己决定哪些键从备份抄进 `backend/.env`。不要运行会覆盖现有配置的迁移命令。
