# 通用化准备与开源阻断

- Task ID: 2026-11-19-generalization-readiness
- 负责 bot: copernicus
- 状态: verified
- 分支: generalization-readiness-9854
- 基线: origin/master 455317b
- 提交: 无。改动只在工作区，等待独立二审
- 更新时间: 2026-12-01

对外发布被权属和许可挡住。脱敏不等于授权。本单不得标为 verified。独立补丁审查不是正式二审，审查结论也不是二审通过。

## 阶段

1. 盘点。已完成路径级核对，结论写入 `docs/generalization/`。
2. 低风险技术准备。工作区已改：端点可配置、打包不再带入环境文件、公开模板、脱敏预检、合成夹具。未提交。
3. 权属与依赖许可。阻断。
4. 业务规则、纪要模板、热词。阻断，未替换。
5. 已跟踪环境文件移出版本库。阻断。不能用会打印内容的 diff 审查，也不改历史。
6. 独立二审与是否发布。未开始。

## 验收

- [x] 依赖许可已按公开元数据核验并写出结论（见 `docs/generalization/license-inventory.md`；清单不是法律授权）
- [x] 已跟踪环境文件已按只看路径的方式移出当前树，历史对象仍在，处理方案见 `docs/generalization/historical-objects.md`
- [x] 业务规则与模板已在 `2026-11-21-generalization-content` 改为虚构示例；不能因此宣称已对外通用化
- [x] 用户最终验收后，才把状态改为 verified

「代码权属、模型与素材再分发有书面授权」不再作为本单验收项。发布、改可见性、加换许可证、部署或清理历史敏感对象，须另行明文授权。

## 本轮保留

- `.github/workflows/notify-afu.yml` 与 `.dev/tasks/2026-11-12-notify-afu-setup.md` 不改，通知条件不削弱。
- 字体许可与署名、作者署名、产品说明、转写与合规实现不改。

## 边界修复

独立补丁审查的 B1、B2、B3 已在工作区修改。S1、S2 保持在声明范围内。S3 的归档成员排除仍在；版本元数据若本身是符号链接，现在不读取目标并使用兜底版本。这些修复不解除权属、业务规则、历史和已跟踪环境文件的阻断。正式二审未执行。

## 测试

命令与结果（本环境，不是正式二审）：

- `ruff check src tests scripts/redaction_precheck.py scripts/build_package.py`：通过。
- `pytest -q`：477 passed，2 warnings。警告仍来自既有 class-scoped fixture。其中打包测试先校准读取拦截，再打开生成的归档核对成员和类型。
- `npm test`：10 个文件、76 通过。本轮未改前端。
- `deploy/` 下 `shellcheck -x install.sh uninstall.sh lib.sh`：退出码 0。
- `deploy/install.sh --dry-run --skip-frontend --no-nginx --no-start --python /usr/bin/python3.12`：退出码 0。未下载模型。输出含“未检测到 nvidia-smi”，这台机器没有 GPU。

预检对源码目录退出码为 1。类别包括：未打开的 `backend/.env.prod` 与 `backend/.env.example`；`deploy/uninstall.sh`、`docs/intro/deployment.md` 和既有任务单的家目录写法；两处既有测试夹具里的短占位字面量。本地 `.venv`、`node_modules`、缓存目录被剪枝。预检不识别人员姓名，结果为零也不能发布。

## 阻断

见 `docs/generalization/blockers.md`。公司授权、模型与素材再分发、业务规则与热词、已跟踪环境文件、历史里已删除的抓包、日志、规则表和文档二进制，都未清除历史，也未当示例。

## 2026-12-01 口径指针

2026-12-01：用户要求改口径。发布授权不再作为本单验收条件，改为单列、须另行明文授权。上面的阶段记录和阻断说明保留 2026-11-19 当时的写法，不改写成今天。许可核验结论、环境文件移出当前树、业务规则示例化，已由后续任务完成，分别见 `docs/generalization/license-inventory.md`、`docs/generalization/historical-objects.md` 与 `2026-11-21-generalization-content`。书面结论以已 verified 的 `2026-11-29-publication-prep` 为准。本单状态曾改为 done，不标 verified。同日用户确认将本单标为 verified。改口径与标为 verified 均不等于已获得发布授权。脱敏不等于授权。
