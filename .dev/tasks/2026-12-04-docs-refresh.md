# 文档盘点与更新

- Task ID: 2026-12-04-docs-refresh
- 负责 bot: copernicus
- 状态: pending
- 执行方: box-agent
- 分支: feat/docs-refresh（从最新 origin/master 切出；若安全单将先合入，以合入后的 origin/master 为基，否则在最新 master 上开分支并在结果注明是否需 rebase）
- 更新时间: 2026-12-04T11:53+08:00
- 引用: 无

## 需求原文
> 请开审核项目是否存在bug/安全漏洞等问题，并修复同时更新所有文档至最新，移除已失效文档和内容
>
> 讨论结论：上述范围不能做成一张全盘任务单。本单只做仓库里给人看的说明的盘点与更新：修正已过时或自相矛盾的现行说明，清理会误导读者把它当成现行步骤的表述，并标明历史材料。不删除历史决策与书面结论正文，也不把「过时」理解成把学习笔记或已验收任务单一并删掉。代码安全修复见并行单 `2026-12-04-security-audit`。用户确认之前不要开始实装。

## 输入
- 背景：指向 vault `Projects/copernicus/context.md`，不复制。
- 基线：写单时 `origin/master` 为 `e93615ef6c7bca3026b4f648e32439925054f010`。实装前重新 `git fetch`。不要使用 `/home/box/repos/copernicus` 里可能停在改写前的本地 master。
- 现行说明（写单时的分类，施工须再对一遍链接与表述）：`README.md`，`docs/intro/features.md`，`docs/intro/deployment.md`，`docs/backend-architecture.md`，`docs/frontend-architecture.md`，`docs/third-party-integration.md`，`docs/concurrency-capacity.md`，`docs/generalization/migration.md`，`docs/generalization/security-boundary.md`，`docs/generalization/README.md` 中指向现行文档的导航。
- 历史材料，默认保留目录与正文，只更新目录级指针：`docs/back/`，`docs/front/`，`docs/prob/`，`docs/study/`。
- 必须保留正文、不得当作失效文档删除的书面结论：`docs/generalization/publication-conclusions.md`，`docs/generalization/historical-objects.md`，`docs/generalization/license-inventory.md`，`docs/generalization/blockers.md`。允许在文首或 README 追加「改写后提交指针」，不改写当时结论的原句。
- 已 verified 的任务单 `.dev/tasks/*.md` 是当时记录，本单不改写其正文，也不删除。
- 根目录 `openapi.json` 最后提交仍为 `9e534b1`，不能当成已与当前接口同步。

## 涉及文件
- `README.md`
- `.gitignore`（仅当安全单未处理、且本单必须修正「logs/ 已 gitignore」这一句所对应的规则时；若安全单已改，本单只改说明文字）
- `docs/intro/features.md`
- `docs/intro/deployment.md`
- `docs/backend-architecture.md`
- `docs/frontend-architecture.md`
- `docs/third-party-integration.md`
- `docs/concurrency-capacity.md`
- `docs/generalization/README.md`
- `docs/generalization/migration.md`
- `docs/generalization/security-boundary.md`
- `docs/generalization/publication-conclusions.md`（只追加指针，不删不改历史正文）
- `docs/generalization/historical-objects.md`（只追加指针，不删不改历史正文）
- `docs/generalization/license-inventory.md`（只追加指针，不删不改历史正文）
- `docs/generalization/blockers.md`（只追加指针，不删不改历史正文）
- `docs/back/README.md`
- `docs/front/README.md`
- `docs/prob/README.md`
- `docs/study/copernicus_study.md`（仅当文首指针需要与现行文档对齐时）
- `docs/study/copernicus_frontend_study.md`（同上）
- `openapi.json`（仅当能在无真实 `.env`、不下载模型的前提下安全重新导出；否则不改文件，只把现行文档中的警告写清楚）
- 若新增极短的「改写前后提交对照」段落，放在 `docs/generalization/README.md`，不另造目录来替换历史结论

## 约束
- 不做：发布、改可见性、加换许可证、部署、清理历史敏感对象、改写已推送 Git 历史、合并 `chore/uv`、重开通知工作流、改 `AFU_*` secrets。
- 不做：删除或改写 `docs/generalization/` 下 publication-conclusions、historical-objects、license-inventory、blockers 的历史正文；删除 `docs/back/`、`docs/front/`、`docs/prob/`、`docs/study/` 整目录；改写或删除已 verified 任务单正文。
- 不做：打开或打印真实 `.env`、密钥、以及历史环境对象的内容。提及这些路径时只写路径与提交号。
- 不做：为了刷新 `openapi.json` 而导入会读取真实环境或下载/加载模型的应用。只有在干净环境、仅用公开默认配置、且能证明未读真实密钥时才可重新导出。
- 不做：把「本轮未复测吞吐/显存」「内置规则是虚构示例」等仍然成立的限制写成已过时而删掉。
- 只在上面的分支工作；不合并；不改「涉及文件」以外的文件，确需改时写进「结果 → 偏离」。
- 提交信息用中文，`docs:` 等前缀 + 正文，不加 Co-Authored-By，仓库文件与提交说明中不写代码助手或二审工具名。
- 风险点：误删历史结论或学习笔记；用已不可达的旧提交号当作现行引用；把未复测的容量数字写成当前基准。

## 分步任务
1. [ ] 从约定基线切出 `feat/docs-refresh`。自检：相对链接先摸一遍，列出「现行 / 历史保留 / 疑似失效表述」。
2. [ ] 修正现行说明里已经与仓库现状矛盾的句子。写单时已见到、必须处理的包括：
   - `README.md`、`docs/frontend-architecture.md` 等仍写「这次文档改动还没有提交，因此没有新的 CI」「本文的链接修正没有重跑前端测试」——这些说明在文档已进入当前 `master` 之后已过时。应改为以当前 `origin/master` 为准的表述，不要再引用已不存在的 `cbbebd3`、`e319411` 等提交号当作可点击的现行历史，除非同时给出改写后仍可达的对应提交。
   - `README.md` 写 `logs/`「已 gitignore」，但写单时 `.gitignore` 并无 `logs/`。应与安全单对齐：要么忽略规则已存在并核对说明，要么改正说明，避免继续声称已被忽略。
   - `docs/intro/deployment.md` 第 129、172 行附近称「`.env` 里不认识的键会导致启动报错」。须对照 `backend/src/copernicus/config.py` 的 `Settings`（写单时未见 `extra='forbid'`），用无密钥的最小环境核实；文档与代码不一致时改文档，不要为了迁就文档去改运行时行为（行为改动属于安全单且需单独说明）。
   - `docs/intro/deployment.md` 第 145、175 行与 `docs/backend-architecture.md` 将「几乎所有句段都送 LLM」主要归因于 FunASR 补丁丢失。须改成与已知限制一致：补丁缺失会使置信度不可用；即便有补丁，默认阈值与合并段平均置信度仍可能导致过滤几乎不生效。不要把未做的产品策略改动写成已经修好。
   - `docs/back/README.md`、`docs/front/README.md`、`docs/prob/README.md`、`docs/generalization/README.md` 仍用 `e319411` / `cbbebd3` 等改写前、当前 `origin/master` 不可达或根本不存在的提交号。保留「这些目录是历史材料」的含义，把指针改成改写后仍可达的对应提交（写单时：`0bd40d2` 还原文档，`7c5a47e` 按当前实现更新项目文档，`e7e534f` 合入虚构示例，`50894ca` 替换为虚构示例，`fe4247f` 收口内部准备），或改成不依赖失效提交号的日期/事件描述，并在 generalization README 追加对照，而不是改写结论正文。
   - `docs/generalization/historical-objects.md` 写单时仍把核验基准写成 `a07c8e9`（该对象在当前 clone 中即使存在也不可由 `origin/master` 到达）。追加指针说明改写后的核验应对照当前 `origin/master` 及仍可达的路径级提交（例如删除跟踪的 `50894ca`，公开模板加入的改写对应为 `fe4247f`），不删除原表。
3. [ ] 检查所有现行文档与历史目录 README 的相对链接、图片路径。写单时相对链接均可解析；若施工中发现新的死链或指向旧路径的链接，一并修好。不要把历史正文里过时的代码路径「纠正」成当前代码，以免把笔记改成假的当时记录；只需保证文首指针指向现行文档。
4. [ ] `openapi.json`：优先尝试在干净环境导出与当前代码一致的快照（应用 `version` 现为 `1.1.0`，应包含 `duplicate_rule_id` 以及规则库、合成、健康存活探针等当前路由，并不再把已移除的 `/api/v1/transcribe/transcript`、`/api/v1/tasks/{task_id}/audio`、`/api/v1/tasks/{task_id}/rerun-evaluation`、`/api/v1/compliance/audit/async` 当作现行接口）。若无法安全导出，则不改该文件，并确认 README 与 `docs/third-party-integration.md` 仍明确禁止用仓库快照生成客户端。
5. [ ] 不把历史目录或书面结论删掉。若发现某处现行导航把 `docs/prob/` 或 `docs/back/` 写成现行步骤，改为指向 `docs/intro/deployment.md` / `deploy/templates/`，并保留「样例里的地址和账号不要抄到新环境」这类警告。
6. [ ] 自检全部改过的 Markdown 相对链接；把对照表和未改项写入结果。

## 验收标准
- [ ] 现行说明（「输入」中列出的那些路径）中，不再出现「这次文档改动还没有提交，因此没有新的 CI」或等价含义。检查方法：在本分支对上述现行文件执行全文搜索（例如 `rg -n '还没有提交|没有新的 CI|docs-current-9854' README.md docs/intro docs/backend-architecture.md docs/frontend-architecture.md docs/third-party-integration.md docs/concurrency-capacity.md docs/generalization/README.md docs/generalization/migration.md docs/generalization/security-boundary.md`），应无匹配；若有意保留一句作为对某次未合并工作的历史说明，结果须引用路径与理由。缺这项搜索记录算没完成。
- [ ] 上述现行文件以及 `docs/back/README.md`、`docs/front/README.md`、`docs/prob/README.md`、`docs/generalization/README.md` 不再把写单时已确认缺失或对 `origin/master` 不可达的提交号（至少包括 `cbbebd3`、`e319411`）当作可在当前仓库 `git cat-file -t` 成功且为 `origin/master` 祖先的现行引用。检查方法：对文档里出现的每个短提交号，用 `git cat-file -t <sha>` 与 `git merge-base --is-ancestor <sha> origin/master` 核对；仍引用不可达号时，同一处必须有改写后可达提交或「仅作历史编号、当前仓库不可达」的明确说明。未做这张提交号核对表算没完成。
- [ ] `README.md` 关于开发日志是否被 gitignore 的说法，与本分支 `.gitignore` 及 `git check-ignore` 的实际结果一致。
- [ ] `docs/intro/deployment.md`（及若被改到的后端架构文档）对「未知配置键」和「句段全部送 LLM」的说明与代码/已知限制一致：未知键行为以对 `Settings` 的核实为准；全部送 LLM 不得只写成「补丁丢失」。检查方法：阅读对应段落，并能在结果中引用修改后的路径与行号。
- [ ] 下列文件在本分支仍然存在，且其历史结论正文未被删减：`docs/generalization/publication-conclusions.md`、`historical-objects.md`、`license-inventory.md`、`blockers.md`。可用 `git diff origin/master -- docs/generalization/publication-conclusions.md docs/generalization/historical-objects.md docs/generalization/license-inventory.md docs/generalization/blockers.md`：只允许文首/文末指针或对照说明，不应出现把原表或原结论段落删空的 diff。`docs/back/`、`docs/front/`、`docs/prob/`、`docs/study/` 目录仍在。`.dev/tasks/` 下五张已 verified 任务单的正文无本单改写。
- [ ] 本单改过的 Markdown 里，相对链接和 `docs/assets/` 图路径都指向存在的文件（可用脚本或手工把链接解析到文件系统）。出现死链算没完成。
- [ ] 关于 `openapi.json`：若已重新导出，文件头信息版本应与当前应用一致（写单时代码为 `1.1.0`），应能检索到 `duplicate_rule_id`，且不应再把已移除的 `/api/v1/transcribe/transcript` 列为当前路径；同时说明导出命令与「未读真实环境、未下载模型」的证据。若未导出，README 与 `docs/third-party-integration.md` 仍须明确该文件是旧快照、不能用来生成客户端，且结果写明未导出原因。
- [ ] 「不做」的事确实没做：无发布/部署/历史改写；`git log origin/master..HEAD --name-only` 不出现任务单正文被改、书面结论被删的路径。不把未复测的吞吐数字改写成「当前已验证基准」。

## 交付物
文档提交到上面的分支并推送；「结果」填好；状态改为 done 或 blocked。

## 给执行方的指令
默认（`box-agent`）由负责方在用户确认后执行。工作树必须基于最新 `origin/master`（若安全单已合入则以其后的 master 为基）：
```
oc-exec <与 origin/master 对齐的 copernicus 仓库目录> .dev/tasks/2026-12-04-docs-refresh.md --push --owner <agent id>
```
包装器会钉死施工模型与思考，给本次施工一个 Dispatch ID，按任务单把状态改为 accepted，按「分步任务」做完，填好「结果」，改为 done 或 blocked，有远端且带 `--push` 时可推任务分支。`--push` 时提交信息带 `[skip-notify]`。卡住需拍板则就地挂起，问题写回任务单。同一任务按约定返工时尽量接上原会话，每次仍发新 Dispatch ID。不合并、不部署。

## 结果
<!-- 执行方填写 -->
- 执行方 / 开始–结束时间：
- base..head：
- 提交：| 步骤 | 提交号 | 文件 | 说明 |
- 测试：| 命令 | 通过 / 失败 / 未跑 | 摘要 |
- 提交号核对表：
- 遇到的问题：
- 偏离：无
- 未完成：

## 审查
<!-- 负责方填写 -->
- 验收：通过 / 退回（附关键证据：命令、路径:行号；长输出写路径）
- 二审：阻断 / 建议 / 线索，依据、置信度、未核实，及采纳与否和理由（结论写进本栏，不提交回执文件，不写工具名）
- 文案：建议或无需修改，以及是否采纳和理由（仅施工新写或改过用户可见文字时才做；与二审分开，只读、非阻断，不因此退回开发或挡住合并；不提交回执，不写工具名）
- 合并：PR 链接、合并提交号；状态保持 done，写「已合并 <sha>，待最终验收」，等 vinci 最终通过后再改为 verified
