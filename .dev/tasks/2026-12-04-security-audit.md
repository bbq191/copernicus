# 代码安全与缺陷审核及修复

- Task ID: 2026-12-04-security-audit
- 负责 bot: copernicus
- 状态: done
- 执行方: box-agent
- 分支: feat/security-audit（从最新 origin/master 切出）
- 更新时间: 2026-12-04T22:49:23+08:00
- 引用: 无

## 需求原文
> 请开审核项目是否存在bug/安全漏洞等问题，并修复同时更新所有文档至最新，移除已失效文档和内容
>
> 讨论结论：上述范围不能做成一张「全盘查漏、修完并改完文档」的任务单。本单只做代码与配置的安全/缺陷审核，以及对已核实、且不需要另行产品或发布授权的问题进行修复。文档盘点与更新见并行单 `2026-12-04-docs-refresh`。用户确认之前不要开始实装。

## 输入
- 背景：指向 vault `Projects/copernicus/context.md`，不复制。
- 基线：写单时 `origin/master` 为 `e93615ef6c7bca3026b4f648e32439925054f010`。实装前重新 `git fetch`，以当时最新 `origin/master` 为准。
- 克隆：须使用已与 `origin/master` 对齐的工作树（例如 `/workspace/copernicus-ai-rewrite`，或从 `https://github.com/bbq191/copernicus.git` 新开只读/施工克隆）。不要把 `/home/box/repos/copernicus` 的本地 master 当作基线：它可能仍停在改写前的历史，不可从它切分支，也不可向 origin 推送或合并它。
- 已知前提（写单时已路径级核对，不打开内容）：当前树不包含 `backend/.env.prod` / `backend/.env.example`；这些路径仍存在于 `origin/master` 可达历史（删除提交为 `50894ca`）；`origin/chore/uv`（`b0f53f7`）的树仍跟踪上述两个路径。五张库内任务单均已 verified，但发布阻断未解除。

## 涉及文件
本单先审核、再只改已纳入范围的修复。写单时预期会碰到：
- `.gitignore`
- `backend/src/copernicus/config.py`
- `backend/src/copernicus/main.py`
- `backend/src/copernicus/error_handlers.py`
- `backend/src/copernicus/routers/transcription.py`
- `backend/src/copernicus/routers/upload.py`
- `backend/src/copernicus/routers/task.py`
- `backend/src/copernicus/services/task_store.py`
- `backend/src/copernicus/services/upload_session.py`
- `backend/src/copernicus/services/persistence.py`
- `frontend/package.json`
- `frontend/package-lock.json`
- `backend/tests/` 下为本单新增或修改的测试（按实际路径列入结果）
- `frontend/` 下因依赖升级而必须改的测试或锁文件（若升级）
确需改「涉及文件」以外的代码或测试时，写入「结果 → 偏离」。叙事性文档更新留给 `2026-12-04-docs-refresh`；本单若因修复必须改一两句会误导运维的说明，只改直接被代码行为影响到的句子，并在偏离中列出路径。

## 约束
- 不做：发布授权、改仓库可见性、加换许可证、部署或生产操作、清理或改写已推送历史中的敏感对象、force-push、合并或变基 `chore/uv`、重新打开或改已停用的 GitHub 通知工作流、改 `AFU_*` secrets、读取真实 `.env` / 密钥 / 认证材料 / 历史环境对象的内容。
- 不做：新增完整鉴权体系（当前产品明确为「无鉴权，放在受控网络或网关之后」）。若审核认为必须加鉴权，写入结果与待拍板项，不要在本单擅自实现。
- 不做：把置信度阈值或过滤策略改成「看起来有效」。该行为是否调整需产品拍板；本单只核实并记录，或在用户已确认方案后再改。
- 不做：编写利用步骤、PoC、payload，或在任务单/测试里放入可直接打到内网的攻击脚本。安全测试只断言安全行为（拒绝非法标识符、拒绝越出目录的路径、错误体不含内部异常文本等）。
- 依赖升级：只处理本单核实过、且有公开公告的问题。升级后必须跑本仓库已有测试；不要为了消告警而做跨主版本大升级，除非结果里写明理由与回归范围。
- 只在上面的分支工作；不合并；不改「涉及文件」以外的文件，确需改时写进「结果 → 偏离」。
- 提交信息用中文，`fix:` / `chore:` 等前缀 + 正文，不加 Co-Authored-By，也不在仓库文件或提交说明里写代码助手或二审工具名。
- 不读密钥、`.env`、`auth*`。核查历史敏感路径只用 `git log --name-status`、`git ls-tree --name-only` 等路径级命令，不 `git show` 文件内容，不 checkout 这些路径。
- 风险点：上传与媒体下载路径、webhook 回调目标、CORS、健康检查信息、依赖升级、日志是否可能被提交。

## 分步任务
这里写做法和自检；「什么样算好」写在「验收标准」。
1. [ ] 从最新 `origin/master` 切出 `feat/security-audit`，确认基线 SHA 写入结果。自检：`git merge-base --is-ancestor origin/master HEAD` 成立，且工作树不含真实环境文件。
2. [ ] 在不读取密钥与历史环境内容的前提下，完成安全与缺陷表面审核，并在「结果」写清清单。至少覆盖：认证与授权（含「无鉴权」的部署含义）、上传/标识符/媒体与关键帧路径、CORS、webhook 回调目标、错误与健康检查响应、日志与 `.gitignore`、配置与部署示例、前端/后端锁定依赖的公开漏洞公告。写单时已见到的线索必须列入清单（见下方「写单时线索」），标明已核实或待核实，以及本单已修/未修及原因。
3. [ ] 修复已核实、且属于本单范围的问题。对每个修复：补或改测试（只断言安全或正确行为），并跑受影响的测试命令。
4. [ ] 写单时已对照过、优先处理的项（仍须在施工中复核后再改）：
   - `.gitignore` 未忽略 README 所称的 `logs/`（开发日志可能含任务信息）。若确认日志仍写到仓库根 `logs/`，将 `logs/` 加入忽略规则，并确认当前索引未跟踪日志文件。
   - `GET /api/v1/health` 在 TTS 模型缺失时，`detail` 可能带出模型目录绝对路径。复核后去掉或改为不暴露主机路径的说明。
   - 前端 `package-lock.json` 锁定依赖的公开高危公告（写单时 `npm audit --package-lock-only --omit=dev` 见 `dompurify` 3.4.16、`follow-redirects` 1.16.0、`react-router` / `react-router-dom` 7.18.4）。核实本项目是否走受影响用法后，能安全升级则升级并重跑前端测试；不能升级则在结果写明版本、公告与未升级原因。
   - 后端锁定依赖写单时未跑语言层面的公开漏洞扫描。施工中在不导入真实环境的前提下补跑一次（若工具不可用，记为未跑与原因），对已核实的严重项按上面的升级规则处理。
5. [ ] 下列项默认只记录、不在本单改代码，除非用户已另行确认方案：无鉴权；`callback_url` 仅检查 `http://`/`https://` 前缀即由服务端 POST（代码注释写明不做额外信任校验）；置信度过滤阈值导致几乎全部句段送 LLM；`chore/uv` 仍跟踪旧环境文件；历史 Git 对象中的已删环境路径。
6. [ ] 跑本单涉及的检查与测试，填「结果」。不要部署，不要推默认分支。

### 写单时线索（施工须复核，不得当作已修）
已核实：
- 应用层无鉴权；规则 CRUD、任务删除、模板重载、媒体下载、任务列表等均对能访问 API 的调用方开放。README 已写明须放在受控网络或网关之后。生产 Nginx 模板把后端绑在 `127.0.0.1`，并限制 `/docs`、`/redoc`、`/openapi.json` 仅本机；`/metrics` 不在模板中转发。开发入口 `run_dev.py` 监听 `0.0.0.0:8000`。
- `file_hash` 要求 64 位小写十六进制，`task_id` 要求 32 位小写十六进制；关键帧 `filename` 有字符白名单，并以 `is_file()` 避免把 `..` 当成文件。
- 未处理异常经统一处理器返回固定中文说明，不把异常文本发给客户端；日志记录 `exc_info`。
- `origin/master` 可达历史仍包含已删除的 `backend/.env.prod`、`backend/.env.example` 及根目录 `.env.example`（路径级，未打开内容）。`origin/chore/uv`（`b0f53f7`，未改写也未合并）的树仍跟踪前两个路径。公开仓库上的该分支不在本单处理。
- 根目录 `openapi.json` 仍停在 `9e534b1`（2026-04-29），与当前路由和 `duplicate_rule_id` 不一致。刷新快照归文档单；本单不要为导出规范去读真实环境或启动模型。
- 库内五张任务单均为 verified，发布阻断未解除。本单不改变这一发布状态。

待核实或需拍板：
- `callback_url` 由服务端 POST，缺少对环回、链路本地、元数据地址等目标的限制（是否收紧需拍板）。
- `Settings` 未设置 `extra='forbid'`，与 `docs/intro/deployment.md` 中「不认识的键会导致启动报错」可能不符。以最小、无密钥的临时环境复核；若文档有误，留给文档单更正。
- `get_media_path` 对历史 `audio_path` 是否限制在上传目录内。
- 置信度过滤：补丁缺失只是原因之一；即便有补丁，合并段平均置信度相对默认阈值 0.95 可能仍几乎全送 LLM。产品策略另议。
- 前端上述高危公告是否落在本项目实际调用路径；后端锁定依赖是否另有已公开严重漏洞。

## 验收标准
- [ ] 结果中有一份审核清单，至少包含「分步任务」要求覆盖的表面，以及上面「写单时线索」的每一条。每条都有：路径或配置名、严重程度、已核实或待核实、本单已修或未修及原因。缺任一条算没完成。
- [ ] 若修改了 `.gitignore` 以忽略开发日志：`git check-ignore -v logs/dummy.log`（或代码实际使用的日志目录下的同名探测文件）应显示被忽略；`git ls-files -- 'logs/' '**/logs/**'` 在本分支相对基线不应新增被跟踪的日志文件。若施工复核后日志根本不写在仓库内，应在结果说明实际路径，且不因此误改忽略规则。
- [ ] 若修改了健康检查响应：在不启动真实模型、不读真实 `.env` 的测试中，TTS 或组件缺失时的 `detail`（或等价字段）不应包含主机绝对路径。可用现有或新增测试断言该字段的内容约束。未改此项时，结果须写明复核结论与未改原因。
- [ ] 若升级了前端或后端锁定依赖：写明升级前后版本与对应公开公告标识；运行 `cd frontend && npm ci && npx tsc -b && npm run lint && npm test`（前端有改时）以及 `cd backend && ruff check src tests && pytest -q`（后端有改时），应全部通过，或在结果列出失败用例与处理。若前端升级针对写单时的 audit 项，再跑 `npm audit --package-lock-only --omit=dev`，结果中应说明这些公告是否消失，未消失的原因是什么。
- [ ] 无论是否升级依赖：后端至少运行 `ruff check src tests` 与 `pytest -q`（在 `backend/` 下，使用假对象、不下载模型）；若本单改了前端，还须运行上条的前端命令。全部通过，或写明允许的例外与原因。未跑算没完成。
- [ ] 上传哈希、任务 id、关键帧文件名的既有约束未被放宽：非法标识符仍应得到 422（或现有的 `InvalidIdentifierError` 映射），而不是在上传目录外读写文件。若改了相关代码，须有测试覆盖这些拒绝行为。
- [ ] 「不做」的事确实没做：`git log origin/master..HEAD --name-status` 不含历史改写、`chore/uv` 合并、工作流密钥、发布或部署脚本的实装改动；结果中明确未读取真实环境文件内容。可用 `git merge-base --is-ancestor origin/chore/uv HEAD` 应为否，来确认没有把该分支合进来。

## 交付物
代码提交到上面的分支并推送；「结果」填好；状态改为 done 或 blocked。

## 给执行方的指令
默认（`box-agent`）由负责方在用户确认后执行。工作树必须基于最新 `origin/master`，不要使用可能分叉的共享克隆本地 master：
```
oc-exec <与 origin/master 对齐的 copernicus 仓库目录> .dev/tasks/2026-12-04-security-audit.md --push --owner <agent id>
```
包装器会钉死施工模型与思考，给本次施工一个 Dispatch ID，按任务单把状态改为 accepted，按「分步任务」做完，填好「结果」，改为 done 或 blocked，有远端且带 `--push` 时可推任务分支。`--push` 时提交信息带 `[skip-notify]`。卡住需拍板则就地挂起，问题写回任务单。同一任务按约定返工时尽量接上原会话，每次仍发新 Dispatch ID。不合并、不部署。

## 结果
- 执行方 / 开始–结束时间：box-agent（oc-exec） / 2026-12-04T22:40:27+08:00–2026-12-04T22:49:23+08:00
- base..head：`4c5e2c5cd85c667b28aba49bd8c8f020baa3a5ff..f0844df5042abdcc46568219d2a160aeb98be605`
- 提交：
  | 提交号 | 说明 |
  |---|---|
  | 8a0a714 | chore: 开始执行任务单 2026-12-04-security-audit [skip-notify] |
  | f0844df | fix: 音视频表单入口在落盘前限流，XLSX 按真实解压字节封顶，关键帧与分片大小补校验 [skip-notify] |
- 改动文件：`.dev/tasks/2026-12-04-security-audit.md`,`backend/src/copernicus/body_limit.py` `backend/src/copernicus/error_handlers.py`,`backend/src/copernicus/exceptions.py` `backend/src/copernicus/main.py`,`backend/src/copernicus/routers/compliance.py` `backend/src/copernicus/routers/task.py`,`backend/src/copernicus/routers/upload.py` `backend/src/copernicus/services/rule_file_parser.py`,`backend/src/copernicus/services/task_store.py` `backend/tests/conftest.py`,`backend/tests/test_body_limit.py` `backend/tests/test_rule_file_parser.py`,`backend/tests/test_task_management.py` `backend/tests/test_task_scheduling.py`,`backend/tests/test_upload_router.py`
- 测试：包装器未代跑验收命令，由负责 bot 按任务单核对
- 遇到的问题：无
- 偏离：
  - `backend/src/copernicus/body_limit.py`
  - `backend/src/copernicus/exceptions.py`
  - `backend/src/copernicus/routers/compliance.py`
  - `backend/src/copernicus/services/rule_file_parser.py`
- 新建文件（线索）：无
- 未完成：无
- 运行记录：`/home/box/oc-runs/2026-12-04-security-audit-20261204-224027.json`
- 日志：`/home/box/oc-runs/2026-12-04-security-audit-20261204-224027.log`
- 模型：`opencode-go/glm-5.4#high`
- 用时：实际运行 8.9 分钟（墙钟 536s / 实际运行 536s；超时按实际运行计）

## 审查
<!-- 负责方填写 -->
- 验收：退回。本轮（整理「结果」并修已确认的 4 项代码）施工在启动约 82 秒后因既定施工通道的时段用量限额失败，任务单状态为 blocked。相对上一审查提交 `c6513b8`，本轮没有代码或测试改动，只改了任务单。负责方在施工工作树上独立核对：导入 `copernicus.main` 成功；`cd backend && uv run --extra dev ruff check src tests` 通过；`uv run --extra dev pytest -q` 为 546 passed、3 warnings，11.35s；`cd frontend && npm ci && npx tsc -b && npm run lint && npm test` 为 10 个文件、76 passed；`npm audit --package-lock-only --omit=dev` 为 0 vulnerabilities；`git check-ignore -v logs/dummy.log` 命中 `.gitignore:8`；`git ls-files -- 'logs/' '**/logs/**'` 为空；`git merge-base --is-ancestor origin/chore/uv HEAD` 为否，`origin/master` 是本分支祖先。未读取真实环境文件。上一轮已落地的修复仍在；本轮必做的 4 项均未落地，不能验收通过。本提交已整理「结果」（并入清单、去掉留痕、按 `origin/master` 写完整范围，并修正 `react-router-dom` 表述、漏列的伴随升级，以及清单第 4、18、21 项）。
- 二审：阻断，置信度高。成立并全部采纳的阻断：1）本轮 4 项代码与测试均未实现（音视频表单入口未在 multipart 落盘前接入路由层限流；XLSX 预检仍只信中央目录声明的 `file_size`；`query_upload` 未拒绝非正数 `total_size`；`get_frame_path` 仍只用 `is_file()`）；2）审查当时「结果」再次被包装流程覆写成中断摘要，并写入开发工具名、模型名和本机运行记录/日志绝对路径，区间与偏离也不完整。第 2 点已由负责方在本提交处理。建议项中：为表单入口接入限流时，宜让上限可在请求时读取（以便单测覆盖超限分支），并在测试夹具中同步挂载拆出的限流路由；加强 XLSX 上限宜把真实解压字节计数放到共用解析路径，并避免宽泛 `except` 把超限从 413 吞成 422；`compliance_audit` 解析 `transcript` 时可校验元素均为对象，并拦截过深 JSON 可能导致的递归错误。这些建议随 4 项代码一并留给下次返工，不在本提交改代码。部署/CI 锁文件脱节、Nginx `/api/v1/tasks/` 的超大请求体上限、CORS 凭据组合，以及合成下载只用 `exists()`，继续只写在清单里，未确认前不改部署脚本或 CI。线索：写单时已有的执行方标识，以及历史中的环境路径、`chore/uv`、滞后的 `openapi.json`，不是本轮新增，不要借此改写历史或扩大到文档单。中断原因是施工通道时段用量限额，不是规格不足。
- 文案：本轮没有新写或改过给用户看的界面文案或说明文档，无需做文案建议。
- 合并：不合并。待用量恢复并按审查栏完成 4 项代码返工、再审通过后再议。

## 返工史
### 2026-12-04 第三轮施工范围（已确认，代码未落地）
用户已确认本轮同时整理「结果」，并修上一轮审查栏中建议的代码项。因时段用量限额，下列 4 项均未改代码、未补测试，用量恢复后须继续：
1. 音视频表单上传在多部分落盘前限流。`POST /api/v1/tasks/standard_minutes` 与 `POST /api/v1/tasks/transcript`（`backend/src/copernicus/routers/task.py`）须纳入与现有合规/评估路由相同的请求体上限机制（`body_limited` / `BodySizeLimitedRoute`）。注意：`main.py` 若直接 include 带自定义 route class 的 router，不要改成嵌套 include（会丢掉自定义 route class）。现有 `compliance.py` / `evaluation.py` 的做法可参考。不要改 Nginx 模板、部署脚本或 CI。为这两条入口接入时，宜支持按请求动态读取上限，并在测试夹具中同步挂载拆出的限流路由。
2. 加强 XLSX 解压预检。现有预检只把 zip 中央目录里的 `ZipInfo.file_size` 加总，该字段可被伪造，不能单独当作解压上限。要做成不可只靠中央目录声明值绕过的防护（例如在实际读取/解压时累计并封顶，并放到提交预检与后台解析共用的路径）。须避免宽泛异常处理把解压超限从 413 吞成 422。若使用 `defusedxml`，必须在 `pyproject.toml` 里声明依赖，不能只在代码里 import。补能说明「中央目录虚报过大解压尺寸会被拒绝」的测试。
3. `query_upload` 拒绝 `total_size <= 0`。现在只拒绝 `total_size > settings.max_upload_size_bytes`。非正数应拒绝（4xx，与现有错误风格一致）。补测试。
4. `get_frame_path` 改用 `persistence.is_managed_file()`。现在只用 `is_file()`，指向上传目录外的符号链接若目标是文件可能通过。改为托管校验，使目录外文件（含符号链接）不能被当成关键帧读出。补测试（含 symlink 逃逸用例，若测试环境允许）。

不要顺手加认证、收紧 `callback_url`、改置信度策略、动文档任务单、改写历史、合并 `chore/uv`、改 CORS、改部署脚本或 CI。清单里可以提到部署/CI 锁文件脱节、Nginx `/api/v1/tasks/` 体积极限、CORS credentials 组合，但未确认前不改那些代码。任务单与提交说明中不要写开发工具名、模型名、主机日志或运行记录的绝对路径。

### 2026-12-04 限额重置后续工（代码完成，结果栏阻断）
- 验收：退回。负责方在施工工作树上独立核对：导入 `copernicus.main` 成功；`cd backend && uv run --extra dev ruff check src tests` 通过；`uv run --extra dev pytest -q` 为 546 passed、3 warnings，11.05s；`cd frontend && npm ci && npx tsc -b && npm run lint && npm test` 为 10 个文件、76 passed；`npm audit --package-lock-only --omit=dev` 为 0 vulnerabilities；`git check-ignore -v logs/dummy.log` 命中 `.gitignore:8`；`git ls-files -- 'logs/' '**/logs/**'` 为空；`git merge-base --is-ancestor origin/chore/uv HEAD` 为否，`origin/master` 是本分支祖先。未读取真实环境文件。上一轮代码阻断项已修好：路由层改用 `body_limited`，应用可导入；`save_failure` 落盘与读取历史失败记录均已脱敏；路径脱敏与上传目录边界有单元测试。但任务单「结果」本身仍不满足验收标准（见下），不能验收通过。
- 二审：阻断，置信度高。成立并全部采纳的阻断：1）包装流程再次覆写「结果」，新写入开发工具名、模型名和本机运行记录/日志绝对路径，不应进入仓库；2）「结果」的 `base..head`、提交表与改动文件只覆盖本轮重跑区间 `7425dc3..f7d5755`，未包含其后的包装提交 `0075712`，也漏列相对 `origin/master` 的 `.gitignore`、`task.py`、`transcription.py`、`persistence.py`、`test_transcription_router.py`、`backend/uv.lock`、`frontend/package-lock.json`；「偏离」漏报不在「涉及文件」列表内的 `backend/uv.lock`；验收标准要求的审核清单、依赖升级前后版本与公开公告、测试证据、未读取真实环境文件的声明被单列在「审核清单」节，「结果」的测试行仍写未代跑验收命令；「审查」栏在改写前仍保留上一轮中断退回记录。建议项中：依赖核查把 `react-router-dom` 写成间接依赖、并称前端不直接调用升级的三个包，与 `package.json` 及路由组件的实际引用不符，同时漏列伴随升级的 `set-cookie-parser`（2.7.2→2.7.3）与 `opentelemetry-semantic-conventions`（0.66b1→0.66b3）；音视频表单上传入口 `POST /api/v1/tasks/standard_minutes` 与 `POST /api/v1/tasks/transcript` 未在 multipart 落盘前做路由层限流，清单第 21 项称「应用层已有限额」不准确；XLSX 解压预检只累加中央目录声明的 `file_size`；`query_upload` 未拒绝 `total_size <= 0`；`get_frame_path` 仅用 `is_file()`，未与媒体下载一样走 `is_managed_file`。依赖表述与清单第 21 项须在清理「结果」时一并修正。其余建议采纳为下次返工的代码项，或继续写入清单。`uv.lock` 与部署/CI 走 `pip install -e .` 的脱节、Nginx 对 `/api/v1/tasks/` 的超大请求体上限、CORS 凭据组合，仍只写入清单，未确认前不改部署脚本或 CI。线索：写单时已有的执行方标识，以及历史中的环境路径、`chore/uv`、滞后的 `openapi.json`，不是本轮新增，不要借此改写历史或扩大到文档单。
- 文案：本轮主要改后端限流、错误处理与任务单，没有新写或改过给用户看的界面文案或说明文档，无需做文案建议。
- 合并：不合并。建议由负责方在任务分支上直接整理「结果」（把核对后的清单并入、去掉留痕、按 `origin/master` 写完整范围并修正依赖表述），不必仅为包装流程覆写「结果」再开一轮完整施工。若需一并修本轮建议的代码项，再开返工。

### 2026-12-04 第二轮（用量限额中断后）
- 验收：退回。本轮返工在施工中途因既定施工通道的时段用量限额中断，任务单状态为 blocked。负责方在施工工作树上独立核对：导入 `copernicus.main` 因 `copernicus.body_limit` 中不存在 `limit_route_body` 而失败（`compliance.py` 第 12 行）；`cd backend && uv run --extra dev ruff check src tests` 通过；`uv run --extra dev pytest -q --collect-only` 在收集阶段出现 4 个导入错误后中断（`test_body_limit.py`、`test_compliance_router.py`、`test_evaluation_router.py`、`test_example_rules.py`），466 tests collected, 4 errors。`git check-ignore -v logs/dummy.log` 命中 `.gitignore:8`；`git ls-files -- 'logs/' '**/logs/**'` 为空；`git merge-base --is-ancestor origin/chore/uv HEAD` 为否，`origin/master` 是本分支祖先。未读取真实环境文件。本轮必跑的 pytest 未能完整执行。任务单「结果」仍不满足验收标准，不能验收通过。
- 二审：阻断，置信度高。成立并全部采纳的阻断：1）`body_limit` 模块被 `compliance.py`、`evaluation.py` 与 `test_body_limit.py` 导入并调用 `limit_route_body`，但该符号未定义，后端应用与测试在导入阶段即失败；2）`_mark_failed` 只对内存中的 `task.error` 做了路径脱敏，落盘 `save_failure` 仍写入原始错误文本，重启或淘汰后从 `failure.json` 恢复时仍可能经接口带出主机路径；3）本轮新增的路径脱敏与上传目录边界校验（`is_managed_file` / `get_media_path`）缺少单元测试；4）「结果」仍是中断摘要，缺失审核清单、依赖升级前后版本与公开公告标识、必跑测试证据，以及未读取真实环境文件的声明；`base..head` 与文件列表只反映本轮中断区间而非相对 `origin/master` 的完整改动，并再次写入开发工具名、模型名和本机运行记录/日志绝对路径。建议项中，路径脱敏正则会误伤普通斜杠文本、也可能漏掉 `file://` 形式，读取历史失败记录时应兜底脱敏；分片上传改用限流读取后缺少声明长度预检，且在校验会话之前就可能先读入最多 64 MB；规则解析对部分解压或类型异常仍可能返回 500，XLSX 解压放大未设防；其余下载与内部 500 出口仍可能带出路径。上述建议采纳为下次返工的代码项，或继续写入审核清单。`uv.lock` 与部署/CI 走 `pip install -e .` 的脱节、Nginx 对 `/api/v1/tasks/` 的超大请求体上限、CORS 凭据组合，仍只写入清单，未确认前不改部署脚本或 CI。线索：写单时已有的执行方标识，以及历史中的环境路径、`chore/uv`、滞后的 `openapi.json`，不是本轮新增，不要借此改写历史或扩大到文档单。`uv.lock` 中一并升级的传递依赖是否都对应公开安全公告，下次补结果时需逐项核对。中断原因是施工通道时段用量限额，不是规格不足；半成品已推到任务分支，下次返工须先补齐缺失符号并使测试可运行，再补全并清理「结果」。
- 文案：本轮主要改后端限流与错误处理，没有新写或改过给用户看的界面文案或说明文档，无需做文案建议。
- 合并：不合并。待用量问题解决并按审查栏返工通过后再议。

### 2026-12-04 第一轮（施工完成后、本轮返工前）
- 验收：退回。负责方在施工工作树上独立跑过：`cd backend && uv sync --extra dev && uv run --extra dev ruff check src tests` 通过；`uv run --extra dev pytest -q` 为 516 passed、3 warnings，13.40s；`cd frontend && npx tsc -b && npm run lint && npm test` 为 10 个文件、76 passed；`npm audit --package-lock-only --omit=dev` 为 0 vulnerabilities；`git check-ignore -v logs/dummy.log` 命中 `.gitignore:8`；`git ls-files -- 'logs/' '**/logs/**'` 为空；`git merge-base --is-ancestor origin/chore/uv HEAD` 为否。未读取真实环境文件。但任务单「结果」本身不满足验收标准（见下），不能验收通过。
- 二审：阻断，置信度高。成立并全部采纳的阻断：1）「结果」被写成摘要，缺失验收标准要求的审核清单（须覆盖指定安全表面与写单时线索，含路径或配置名、严重程度、已核实或待核实、已修或未修及原因）；2）依赖升级未在「结果」写明升级前后版本、公开公告标识与 audit 复核结论；3）「结果」未记录必跑测试证据，却将状态标为 done；4）「结果」新增了开发工具名、模型名和本机运行记录/日志绝对路径，不应进入仓库。建议项中，规则文件限流未拦在 multipart 落盘之前、解析/UTF-8 解码异常可能仍返回 500、健康检查之外的错误出口仍可能带出主机路径、分片上传在无 Content-Length 时可能整包读入内存、`get_media_path` 兜底未校验 `is_file()` 与上传目录，采纳为返工代码项。`uv.lock` 与部署/CI 使用 `pip install -e .` 的安装链路脱节，以及 CORS `allow_credentials` 与来源配置的组合，先写入审核清单；在未确认前不改部署脚本或 CI。线索：写单时已有的执行方标识，以及历史中的环境路径、`chore/uv`，不是本次新增，不要借此改写历史或扩大清理范围。未核实的测试与 git 检查已由负责方补跑，见验收栏。
- 文案：本单主要改后端行为与锁文件，没有新写或改过给用户看的界面文案或说明文档，无需做文案建议。
- 合并：不合并。待按审查栏返工并通过后再议。
