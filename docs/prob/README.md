# 历史部署样例

2026-11-22：这个目录在 `e319411` 被放回仓库。其中的单元、Nginx 样例和长篇安装笔记描述的是某一台当时的机器，不是 `deploy/templates/` 里的现行模板。

不要把样例里的地址、账号或路径抄到新环境。不要按笔记覆盖 `backend/.env`。现行步骤见 [deployment.md](../intro/deployment.md) 和 [migration.md](../generalization/migration.md)。`deploy/install.sh` 是 bash，生产安装需要 root；本轮没有真实执行它。
