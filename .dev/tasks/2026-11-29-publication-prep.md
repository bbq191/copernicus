# 发布准备：权属、许可与历史对象的书面结论

- Task ID: 2026-11-29-publication-prep
- 负责 bot: copernicus
- 状态: verified
- 执行方: box-agent
- 分支: feat/publication-prep（从最新 origin/master 切出；写草稿时 tip 为 `a07c8e91bb3c869126362901d1a0cb8fa50e3827`，实装前再核对）
- 更新时间: 2026-11-29T10:48:51+08:00
- 引用: 2026-11-21-generalization-content、2026-11-19-generalization-readiness

2026-11-29：用户已确认本单并允许实装。本单不要标为 verified；完成后状态停在 done，审查栏写结论，等用户最终验收。不要改既有单 `2026-11-21-generalization-content`、`2026-11-19-generalization-readiness` 的状态（仍为 blocked），也不要改已 verified 的 `2026-11-27-sanitize-restored-docs`。

2026-11-29：用户确认将本单标为 verified。本单状态改为 verified。未改既有单 `2026-11-21-generalization-content` 与 `2026-11-19-generalization-readiness`（仍为 blocked），也未改已 verified 的 `2026-11-27-sanitize-restored-docs`。本单标为 verified 不等于已获得发布授权。

## 需求原文
> 用户已明确说「同意开新单开发」。新单不是功能开发，而是发布准备。2026-11-29 对 `2026-11-21-generalization-content` 的正式二审（基线 `5bff44e..a07c8e9`，HEAD `a07c8e9`）结论是不建议最终验收：技术侧（虚构示例、R1、`docs/back` 与 `docs/prob` 脱敏）已清，剩余阻断是该单既定的发布授权前提——权属、依赖再分发/AGPL 义务、历史 Git 对象的书面结论（主要依据该单及 `docs/generalization/blockers.md`）。本单只做仓库里能做、且不等于已经获得发布授权的工作：把上述书面结论写清楚，做依赖与材料许可盘点，并对敏感路径（含已从当前树删除、但仍留在历史中的对象，如 `backend/.env.prod`）做清点与处理方案。gitignore 不能当作已从历史中删除。不改仓库可见性，不新增或更换许可证，不部署，不公开发布，不改写已推送历史，不 force-push；这些若以后要做，必须另获用户明文授权。不打开或不读取真实 `.env` / 密钥。不要改既有单 `2026-11-21-generalization-content`、`2026-11-19-generalization-readiness` 的状态，也不要动已 verified 的 `2026-11-27-sanitize-restored-docs`。本单不要标 verified。

## 输入
- 背景：指向 vault `Projects/copernicus/context.md`，不复制。
- 依据：2026-11-29 正式二审（对比范围 `5bff44e..a07c8e9`，HEAD `a07c8e9`）。结论是不建议通过最终验收；技术侧已清，剩余是发布授权前提。行号与路径以当前 `origin/master` 为准。
- 说明：完成本单只是把现状、核验方法和处理方案写成可审查的文档，**不等于**公司、客户或权利人已经授权发布，也不等于可以改仓库可见性或对外开源。
- 涉及文件：
  - `.dev/tasks/2026-11-29-publication-prep.md`（新增：本任务单）
  - `docs/generalization/publication-conclusions.md`（新增：权属、依赖再分发/AGPL、历史对象的书面结论；必须写明本文件不构成发布授权）
  - `docs/generalization/historical-objects.md`（新增：敏感路径清点与处理方案；只记路径、提交号、是否仍在当前树，不写文件内容）
  - `docs/generalization/license-inventory.md`（修改：按公开元数据核验并注明日期与方法；仍不是 SBOM，也不是法律授权）
  - `docs/generalization/blockers.md`（修改：追加 2026-11-29 现状指针，指向上述结论与清点；保留 2026-11-21 表格和 2026-11-22 现状指针原文，不把旧表改写成今天）
  - `docs/generalization/README.md`（修改：在文档表中列入新文件；不把状态写成已获授权）

## 约束
- 不做：不改既有单 `2026-11-21-generalization-content`、`2026-11-19-generalization-readiness` 的正文或状态（仍为 blocked）；不改已 verified 的 `2026-11-27-sanitize-restored-docs`；不改 `backend/`、`frontend/`、`deploy/` 的代码、模板或测试；不改仓库可见性；不新增或更换项目许可证（不新增根目录 `LICENSE` 或 `CONTRIBUTING.md`）；不部署；不公开发布；不改写已推送历史；不 force-push。上述若以后要做，必须另获用户明文授权，不在本单执行。
- 不打开、不读取真实 `.env`、`.env.prod`、`.env.example`、密钥或 `auth*`。对历史对象也禁止 `git show`、`git cat-file -p`、checkout 或其它会打出内容的命令；只用 `git log --name-only`、`--diff-filter`、`git rev-list`、`git cat-file -e` 这类只确认路径是否存在的命令。gitignore 里的 `.env` / `.env.*` 规则不能写成「已经从历史中删除」。
- 不要把 `docs/back`、`docs/prob` 的脱敏或 R1 重复编号拒绝扩进本单。不要把本单标为 verified。
- 只在上面的分支工作；不合并；不改「涉及文件」以外的文件，确需改时写进「结果 → 偏离」。
- 提交信息用中文，`docs:` / `chore:` 等前缀 + 正文，不加 Co-Authored-By；作者与提交者只署真实项目参与者。
- 风险点：安全（历史环境文件、日志、抓包与模型权重仍在 Git 对象中）。不涉及设备行为、`install.sh` 实装、数据迁移或对外发布。
- 从最新 `origin/master` 切分支；不要使用 box 共享克隆里可能过期或分叉的本地 `master`。

## 分步任务

书面结论必须是可核对的现状陈述（仓库里有无许可证、依赖如何引用、哪些路径在不在当前树、历史中还有哪些对象），以及「若将来要发布，还缺什么」。不要写成已经获得授权，也不要给出「可以对外开源」的结论。

1. [ ] 子单：新增 `docs/generalization/publication-conclusions.md`。至少三节：权属；依赖再分发与 AGPL 义务；历史 Git 对象（细节指向 `historical-objects.md`）。权属只陈述可核验事实，例如当前树根目录没有 `LICENSE` 和 `CONTRIBUTING.md`（写草稿时在 `a07c8e9` 已确认），不编造公司或客户授权。AGPL 节根据当前树说明 `ultralytics` 的引用方式：`backend/pyproject.toml` 中为 `ultralytics>=8.3,<9.0`，`backend/src/copernicus/services/face_detector.py` 有 `from ultralytics import YOLO`；沿用现有口径——这表示分发时要单独确认义务，不是「凡是 AGPL 就一律不能发布」，也不是「可以发布」。模型权重不在版本库中，再分发许可未知，须写明。文首或每节结尾写清：本文件不是发布授权。自检：文件已存在；含「不构成发布授权」或同等表述；不含密钥、令牌或环境变量赋值。

2. [ ] 子单：新增 `docs/generalization/historical-objects.md`。把路径分成两类：仍在当前树跟踪的；已从当前树删除、但历史对象还在的。只记仓库相对路径、相关提交号、是否仍在当前树，以及处理方案。处理方案在本单只写到书面为止：默认维持历史不改写，直到用户另以明文授权历史改写或 force-push；可以列出将来若获授权时可能的选项，但本单不执行。写草稿时在 `origin/master` `a07c8e9` 已按「只看路径」核对、执行时须再跑一遍的起点如下（不要打开内容）：
   - 当前树：`backend/.env.example.public`（公开模板，设计上保留）；`backend/hotwords.txt`（已是虚构示例，不是环境文件，列入是为了分类清楚）。
   - 历史仅（当前树不存在）：`backend/.env.prod`（`caf9291` 从当前树删除，历史仍有，最早加入为 `9e534b1`）；`backend/.env.example`（`caf9291` 删除）；仓库根曾有 `.env.example`（`a235275` 删除）；`backend/uvicorn_log.json`（`3e62f69` 删除）；`docs/产说会检查规则.csv`（`3e62f69` 删除，只作已删除路径记录，不当示例、不打开）；`docs/intro/features.pdf`（`dc21a9e` 删除）；`backend/models/yolov8n-face.pt`（`7086861` 删除）；`backend/asset/tokenizer/special_tokens_map.json`、`tokenizer.json`、`tokenizer_config.json`（`7086861` 删除）；`localhost_Archive [26-05-20 15-49-04].har`（仓库根路径；`af170bf` 删除，这是 `blockers.md` 所说「本机抓包归档（文件名含日期）」的完整文件名，不打开内容）。
   - 用 `git log --name-only` / `--diff-filter` 检查是否还有同类历史路径遗漏，补进清单，同样不打开内容。不要为了「清单更干净」去改历史或改 `.gitignore` 冒充已删除。
   - 自检：文档只有路径、提交号与分类；对上述历史路径执行 `git cat-file -e origin/master:<path>` 应为不存在，`git rev-list --count origin/master -- <path>` 大于 0；全程没有 `git show` / `git cat-file -p` 这些文件。

3. [ ] 子单：改 `docs/generalization/license-inventory.md`。按公开的 PyPI / npm 包元数据核对该文件已列的直接依赖，写下核验日期与方法；版本许可证字段为空或未在该锁定版本核实的，继续标未知，不编造。不把本仓库源码上传到第三方扫描。保持文中已有声明：待权属确认；不是完整 SBOM；不是法律授权；不新增项目许可证。模型权重与素材再分发许可未知须保留。自检：能看到核验日期/方法；没有写成已获发布许可；工作区未新增根目录 `LICENSE` 或 `CONTRIBUTING.md`。

4. [ ] 子单：改 `docs/generalization/blockers.md`。保留 2026-11-21 各表和「2026-11-22 现状指针」原文，不把当时的「未提交」改写成仿佛一开始就是今天的状态。在文末追加「2026-11-29 现状指针」：指向 `publication-conclusions.md` 与 `historical-objects.md`；写明技术侧虚构示例、R1 与文档脱敏已在后续提交合入当前 master，但权属、许可与历史对象的发布阻断未解除；gitignore 不能当作历史已删除。自检：旧文仍在；新指针没有把阻断写成已经解除。

5. [ ] 子单：改 `docs/generalization/README.md`。在文档表中加入上述两个新文件，并保留「待权属确认 / 不构成发布授权」的口径。自检：目录能链到新文件；没有写成已获授权。

6. [ ] 全量自检：`git diff origin/master...HEAD` 只涉及上面列出的文件；三张既有任务单状态仍分别为 blocked、blocked、verified；根目录仍无 `LICENSE`、`CONTRIBUTING.md`；`backend/`、`frontend/`、`deploy/` 无代码改动。可选：对新增或修改的 `docs/generalization/` 文档跑 `backend/scripts/redaction_precheck.py`（只打印路径、类别和次数）。预检结果为零也不等于可以发布。本单只改文档，不要求重跑 pytest 或前端测试。

## 验收标准
- [ ] 功能：权属、依赖再分发/AGPL、历史对象都有书面结论；依赖与材料许可盘点已按公开元数据更新日期与方法；敏感路径已按「当前树 / 仅历史」清点并写了处理方案，且方案在本单未被执行（历史未改写）。
- [ ] 测试：第 6 步自检通过。上述历史敏感路径没有被用会打出内容的 git 命令打开。
- [ ] 不回归：未改既有任务单状态；未改 `backend/`、`frontend/`、`deploy/`；未新增或更换项目许可证；未改仓库可见性；未部署、未发布；未 force-push。所有结论文档都写明不构成发布授权。
- [ ] 「不做」的事确实没做；本单未标为 verified。

## 交付物
代码提交到上面的分支并推送；「结果」填好；状态改为 done 或 blocked。不要改为 verified。

## 给执行方的指令
box（`box-agent`）用 `oc-exec <仓库目录> .dev/tasks/2026-11-29-publication-prep.md --push`：状态、结果和推送由包装器处理，执行器只按「分步任务」改文档并跑验收命令。`--push` 时提交信息带 `[skip-notify]`，只发唤醒 B（不发唤醒 A）。不加 `--push` 时只在 box 本地提交，靠唤醒 B 通知。


## 结果
- 执行方 / 开始–结束时间：box-agent（oc-exec） / 2026-11-29T10:33:13+08:00–2026-11-29T10:34:57+08:00
- base..head：`5b7595ffd0e0728301311514cdabad9a9e361a7c..bde0a7c9e9d3b5ab88b5dc45cf1db513259bd330`
- 提交：
  | 提交号 | 说明 |
  |---|---|
  | d4b2732 | chore: 开始执行任务单 2026-11-29-publication-prep [skip-notify] |
  | bde0a7c | docs: 写入发布前提结论、历史对象清单并核对依赖许可 |
- 改动文件：`.dev/tasks/2026-11-29-publication-prep.md`,`docs/generalization/README.md` `docs/generalization/blockers.md`,`docs/generalization/historical-objects.md` `docs/generalization/license-inventory.md`,`docs/generalization/publication-conclusions.md`
- 测试：包装器未代跑验收命令，由负责 bot 按任务单核对
- 遇到的问题：无
- 偏离：无
- 新建文件（线索）：无
- 未完成：无
- 运行记录：`/home/box/oc-runs/2026-11-29-publication-prep-20261129-103313.json`
- 日志：`/home/box/oc-runs/2026-11-29-publication-prep-20261129-103313.log`
- 用时：实际运行 1.7 分钟（墙钟 104s / 实际运行 104s；超时按实际运行计）

## 审查
- 验收：通过。负责 bot 在 `feat/publication-prep`（审查时 head `4c2039c`，base `origin/master` `a07c8e9`）上独立核对：`git diff origin/master...HEAD` 仅 6 个涉及文件；三张既有单状态仍为 blocked / blocked / verified；根目录无 `LICENSE`、`CONTRIBUTING.md`；`backend/`、`frontend/`、`deploy/` 无改动。历史路径仅用 `ls-tree` / `cat-file -e` / `rev-list` / `log --diff-filter` 核对，提交号与清单一致；oc-exec 日志未见 `git show` / `git cat-file -p`。结论文档均写明不构成发布授权；`blockers.md` 仅追加「2026-11-29 现状指针」，旧文保留。许可清单锁定版本与 `uv.lock` / `package-lock.json` 一致，抽查公开 PyPI/npm 元数据（含 `ultralytics` 8.4.178 = AGPL-3.0）与文档一致。提交作者/提交者均为 afu，无 Co-Authored-By。分支已推送到 `origin/feat/publication-prep`。本单状态为 done，未标 verified。完成不等于已获得发布授权。
- 二审：正式二审（2026-11-29T10:37:35+08:00 Asia/Shanghai，81s，退出码 0）结论为建议通过。阻断无。建议：若将来获授权改写历史，先明确归档 `backend/asset/gpt/config.json` 的类别。线索无。负责 bot 核对引用行号属实，同意该建议（本单不执行历史改写，已将该路径登记为未核实类别）。
- 合并：已于 2026-11-29 快进合并进 master（`a07c8e9..17ebeae`），功能分支已删除。同日用户确认将本单标为 verified。未改既有单 `2026-11-21-generalization-content` 与 `2026-11-19-generalization-readiness`（仍为 blocked），也未改已 verified 的 `2026-11-27-sanitize-restored-docs`。本单标为 verified 不等于已获得发布授权。
