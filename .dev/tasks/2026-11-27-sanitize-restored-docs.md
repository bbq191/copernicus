# 清理还原文档中的未脱敏历史材料

- Task ID: 2026-11-27-sanitize-restored-docs
- 负责 bot: copernicus
- 状态: verified
- 执行方: box-agent
- 分支: feat/sanitize-restored-docs（从最新 origin/master 切出；当前 tip 为 `ab934e8b50b454b2783af5f3507c1b5579e1b32e`）
- 更新时间: 2026-11-29T10:09:32+08:00
- 引用: 2026-11-21-generalization-content

2026-11-27：用户已确认本单并允许实装。本单不要标为 verified；完成后状态停在 done，审查栏写结论，等用户最终验收。不要改既有单 `2026-11-21-generalization-content` 的状态（仍为 blocked）。

2026-11-29：用户确认「已验证」。本单状态改为 verified。未改既有单 `2026-11-21-generalization-content` 与 `2026-11-19-generalization-readiness`（仍为 blocked）。

## 需求原文
> 用户已明确同意继续清技术侧：只写一份独立任务单，用于清理 2026-11-22 提交 `099a3e8`「还原文档」后又出现在 master 上的未脱敏历史材料，主要是 `docs/back`（尤其 `docs/back/1.0/Compliance.md`，以及 `Cognitive.md`、`Precision.md`、`Correct.md`）中的客户清单文件名与真实姓名示例，以及 `docs/prob` 中的硬编码 IP `130.100.100.167`、系统用户 `bht_admin`、路径如 `/opt/copernicus` 与 `/home/bht_admin`。以 2026-11-27 正式二审不通过结论为依据，但以核对过的路径与行号为准；当时说明里几处行号/路径有误，不要照抄。范围不要扩到 R1（已落地）或其它非本单技术阻断。目标是清掉/替换未脱敏历史材料，不要标 verified。既有单 `2026-11-21-generalization-content` 仍因这本文档问题保持 blocked，不要改它的状态。

## 输入
- 背景：指向 vault `Projects/copernicus/context.md`，不复制。
- 依据：2026-11-27 对 `5bff44e..ab934e8` 的正式二审审查结论为不通过，阻断来自 `099a3e8` 还原的历史文档。下面的路径与行号已在当前 master `ab934e8` 核对，不要使用当时说明里的错误行号或路径。当时说明曾误写：`Compliance.md` 第 24、95 行（实为空白行）、`Correct.md` 第 156 行（该文件只有 98 行）、`copernicus.conf` 第 52 行（IP 在第 3 行）、`deployment-centos.md` 第 165、170、1008、1089 行，以及并不存在的路径 `/home/bht_admin/app/copernicus`。
- 说明：现行公开部署文档已把 `/opt/copernicus`、`/data/copernicus` 作为通用安装路径；默认服务用户是 `copernicus`（见 `docs/intro/deployment.md`、`deploy/lib.sh`）。因此 `/opt/copernicus` 与 `/data/copernicus` 本身保留。本单要清的是与那台历史机器绑定的 IP、用户 `bht_admin` 及其家目录 `/home/bht_admin`。
- 涉及文件：
  - `docs/back/1.0/Compliance.md`（修改：客户清单文件名、真实姓名、「产说会」标题用语）
  - `docs/back/1.0/Cognitive.md`（修改：客户清单文件名）
  - `docs/back/1.0/Precision.md`（修改：客户清单文件名）
  - `docs/back/1.0/Correct.md`（修改：真实姓名示例）
  - `docs/back/1.1/speaker.md`（修改：第 23 行一处「产说会」场景表述，不含文件名或真实姓名，同目录一并改掉以免残留）
  - `docs/prob/copernicus.conf`（修改：硬编码 IP）
  - `docs/prob/copernicus-backend.service`（修改：`bht_admin` 与 `/home/bht_admin`）
  - `docs/prob/deployment-centos.md`（修改：硬编码 IP、`bht_admin`、`/home/bht_admin`）

## 约束
- 不做：不改既有单 `2026-11-21-generalization-content` 的正文或状态；不改 R1 重复编号拒绝的实现或测试；不改 `backend/`、`frontend/`、`deploy/` 代码与模板；不改 `docs/assets/compliance-flow.svg`；不改拼音回退证据截取、编码失败状态码映射；不打开、不读取真实 `.env` / `.env.prod` / 密钥（`deployment-centos.md` 里对 `.env` 的示例命令只改文档中的标识，不要在环境里执行，也不要打开真实环境文件）；不讨论、不改仓库可见性或其它授权事项；不把本单标为 verified。
- 不要把 `docs/back` 里未列出的保险业务讨论扩成全目录重写。`docs/generalization/blockers.md` 第 32 行只是已删除路径的清单一条，不要改。`docs/back/1.1/会议纪要模版.docx` 不含本单所列文件名、真实姓名或生产标识，不要改。
- 只在上面的分支工作；不合并；不改「涉及文件」以外的文件，确需改时写进「结果 → 偏离」。
- 提交信息用中文，`fix:` / `docs:` 等前缀 + 正文，不加 Co-Authored-By；作者与提交者只署真实项目参与者。
- 不读密钥、`.env`、`auth*`。
- 风险点：安全（未脱敏的客户痕迹与历史机器标识）。不涉及设备行为、`install.sh` 实装或数据迁移。
- 从最新 `origin/master` 切分支；不要使用 box 共享克隆里可能过期或分叉的本地 `master`。

## 分步任务

替换口径：客户清单文件名改为虚构文件名，例如 `示例检查汇总表.csv`、`示例检查汇总表-20240101.csv`、`示例检查规则.csv`；真实姓名改为 `示例人名`；同一段落里为说明该案例而出现的「产说会」改为「示例活动」或「示例宣讲」。不要编造新的真实人名、地名、客户名或内网 IP。`server_name` 改为 `_` 或 `example.com`；URL 与 CORS 示例改用 `http://example.com`（不要另写一个内网 IP）。服务用户改为现行默认 `copernicus`；带 `/home/bht_admin/.pyenv/...` 的 PATH 去掉该家目录或改成不绑定真实用户的写法。不必把历史单元/Nginx 样例改写成 `deploy/templates/` 的全文（现行模板无 `EnvironmentFile`、无 pyenv PATH）。`/opt/copernicus` 与 `/data/copernicus` 保留。

1. [ ] 子单：改 `docs/back/1.0/Compliance.md`。已核对位置：第 5 行《产说会检查汇总表》；第 22 行「钟南山禁毒口号」；第 81 行 `产说会检查汇总表 - 云和20240629 .csv`；第 83 行「钟南山院士」；第 90、92 行「钟南山」；第 152 行 `产说会检查汇总表 - 汇总.csv`；第 159 行「产说会」自动合规质检；第 165 行「钟南山」。按上面的口径替换。自检：`rg -n '产说会|云和20240629|钟南山' docs/back/1.0/Compliance.md` 无输出。
2. [ ] 子单：改 `docs/back/1.0/Cognitive.md`。已核对位置：第 5 行《产说会检查汇总表》；第 149 行 `docs\产说会检查规则.csv`。自检：`rg -n '产说会' docs/back/1.0/Cognitive.md` 无输出。
3. [ ] 子单：改 `docs/back/1.0/Precision.md`。已核对位置：第 77 行 `产说会检查汇总表.csv`。自检：`rg -n '产说会' docs/back/1.0/Precision.md` 无输出。
4. [ ] 子单：改 `docs/back/1.0/Correct.md`。已核对位置：第 42 行 `add_keyword("钟南山", "钟南山")`（该文件共 98 行）。自检：`rg -n '钟南山' docs/back/1.0/Correct.md` 无输出。
5. [ ] 子单：改 `docs/back/1.1/speaker.md`。已核对位置：第 23 行「商务会议、产说会这种偏正式的场景」。改为通用场景用语。自检：`rg -n '产说会' docs/back/1.1/speaker.md` 无输出。
6. [ ] 子单：改 `docs/prob/copernicus.conf`。已核对位置：第 3 行 `server_name 130.100.100.167;`（文件共 85 行）。按口径替换。第 18 行 `root /opt/copernicus/frontend/dist` 可保留。自检：`rg -n '130\.100\.100\.167|bht_admin' docs/prob/copernicus.conf` 无输出。
7. [ ] 子单：改 `docs/prob/copernicus-backend.service`。已核对位置：第 8–9 行 `User=` / `Group=bht_admin`；第 11 行 PATH 中的 `/home/bht_admin/.pyenv/...`。`WorkingDirectory` 与 `MODELSCOPE_CACHE` 中的 `/opt/copernicus` 可保留。自检：`rg -n 'bht_admin|/home/bht_admin' docs/prob/copernicus-backend.service` 无输出。
8. [ ] 子单：改 `docs/prob/deployment-centos.md`。已核对的 IP 位置：第 619、730、753、842、949、965 行（`CORS_ORIGINS`、`VITE_API_BASE_URL`、`server_name`、健康检查 URL，共 6 处）。已核对的用户与家目录：第 25、30–32、39、42、45、48、210、309、345、359、391、701、868–869、871、906、1087、1093 行等共 20 处 `bht_admin`，其中 `/home/bht_admin` 出现在第 30 行与第 871 行 PATH。按口径全文替换，不要漏掉嵌入的 Nginx/单元样例。`/opt/copernicus` 与 `/data/copernicus` 可保留。自检：`rg -n '130\.100\.100\.167|bht_admin|/home/bht_admin' docs/prob/deployment-centos.md` 无输出。
9. [ ] 全量自检：在任务分支上运行 `rg -n -e '产说会检查汇总表' -e '产说会检查规则' -e '云和20240629' -e '钟南山' -e '130\.100\.100\.167' -e 'bht_admin' -e '/home/bht_admin' -e '产说会' docs/back docs/prob`，应无输出。不要为了让命令无输出去改「涉及文件」之外的文件。

## 验收标准
- [ ] 功能：上述涉及文件中的客户清单文件名、真实姓名、硬编码 IP、`bht_admin` 与 `/home/bht_admin` 均已替换为虚构或现行公开口径，历史叙述仍可读。
- [ ] 测试：第 9 步的 `rg` 命令无输出。本单只改文档，不要求重跑 pytest、前端测试或安装脚本。
- [ ] 不回归：未改 `backend/`、`frontend/`、`deploy/`，未改既有任务单状态，未打开真实环境文件；`/opt/copernicus` 与 `/data/copernicus` 作为通用路径仍可出现。
- [ ] 「不做」的事确实没做；本单未标为 verified。

## 交付物
代码提交到上面的分支并推送；「结果」填好；状态改为 done 或 blocked。不要改为 verified。

## 给执行方的指令
box（`box-agent`）用 `oc-exec <仓库目录> .dev/tasks/2026-11-27-sanitize-restored-docs.md --push`：状态、结果和推送由包装器处理，执行器只按「分步任务」改代码并跑验收命令。`--push` 时提交信息带 `[skip-notify]`，只发唤醒 B（不发唤醒 A）。不加 `--push` 时只在 box 本地提交，靠唤醒 B 通知。

## 结果
- 执行方 / 开始–结束时间：box-agent（oc-exec） / 2026-11-27T17:09:43+08:00–2026-11-27T17:11:27+08:00
- base..head：`4527948c3ccf51222c20643b3f1891cb2b5003e6..70067c3781cc63ccfd1d658bb144c0b26a8abc8c`
- 提交：
  | 提交号 | 说明 |
  |---|---|
  | 6dc6bfe | chore: 开始执行任务单 2026-11-27-sanitize-restored-docs [skip-notify] |
  | 70067c3 | docs: 清理还原文档中的未脱敏历史材料 |
- 改动文件：`.dev/tasks/2026-11-27-sanitize-restored-docs.md`,`docs/back/1.0/Cognitive.md` `docs/back/1.0/Compliance.md`,`docs/back/1.0/Correct.md` `docs/back/1.0/Precision.md`,`docs/back/1.1/speaker.md` `docs/prob/copernicus-backend.service`,`docs/prob/copernicus.conf` `docs/prob/deployment-centos.md`
- 测试：包装器未代跑验收命令，由负责 bot 按任务单核对
- 遇到的问题：无
- 偏离：无
- 新建文件（线索）：无
- 未完成：无
- 运行记录：`/home/box/oc-runs/2026-11-27-sanitize-restored-docs-20261127-170943.json`
- 日志：`/home/box/oc-runs/2026-11-27-sanitize-restored-docs-20261127-170943.log`
- 用时：实际运行 1.7 分钟（墙钟 104s / 实际运行 104s；超时按实际运行计）

## 审查
- 验收：通过。负责 bot 在 `feat/sanitize-restored-docs`（head 当时为 `70eed5e`）上复跑第 9 步 `rg`，无输出；`git diff origin/master...HEAD` 仅新增本任务单，并修改 8 个涉及文件（各文件替换与任务单口径一致：虚构文件名/`示例人名`/`示例活动`/`示例宣讲`、`example.com`、服务用户 `copernicus`、PATH 已去掉 `/home/bht_admin/.pyenv`；`/opt/copernicus` 与 `/data/copernicus` 保留）。既有单 `.dev/tasks/2026-11-21-generalization-content.md` 状态仍为 blocked；未改 `backend/`、`frontend/`、`deploy/`。提交作者/提交者均为 afu `<377810+bbq191@users.noreply.github.com>`，无 Co-Authored-By；包装器提交带 `[skip-notify]`。分支已推送到 `origin/feat/sanitize-restored-docs`。
- 二审：（2026-11-27T17:14:02+08:00，用时 100s）。结论「建议通过」；阻断 / 建议 / 线索均为无。负责 bot 核对行号与替换内容后同意该结论，无额外阻断。
- 合并：已于 2026-11-27 快进合并进 master（`ab934e8..4eef089`），功能分支已删除。2026-11-29 用户确认「已验证」，本单状态改为 verified。未改既有单 `2026-11-21-generalization-content` 与 `2026-11-19-generalization-readiness`（仍为 blocked）。
