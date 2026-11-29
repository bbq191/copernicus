# 通用化准备（内部）

状态：待权属确认。仓库根目录的 README 是按当前代码新写的使用说明，不是恢复已删除的旧文档，也不构成发布授权。

本目录只记录内部技术准备：哪些可以配置，哪些还不能当成通用开源代码。产品本身的转写、模型调用和合规审核逻辑仍在原处，没有改成另一套业务。

## 文档

| 文件 | 内容 |
|---|---|
| `security-boundary.md` | 部署与安全边界，只写可配置项和公开默认值 |
| `license-inventory.md` | 直接依赖与第三方许可的公开元数据核对（2026-11-29）；不是 SBOM，也不是授权 |
| `publication-conclusions.md` | 权属、依赖再分发/AGPL 与历史对象的书面结论；不构成发布授权 |
| `historical-objects.md` | 敏感路径的“当前树 / 仅历史”清点与处理方案；本单未执行历史改写 |
| `blockers.md` | 对外开源阻断项 |

## 2026-11-22 现状指针

上面几节保留当时的写法。此后虚构示例已经合入 `cbbebd3`。`e319411` 又把早期文档放回仓库。现行安装、规则和配置说明以 README、`docs/intro/`、`docs/backend-architecture.md`、`docs/third-party-integration.md` 和 `migration.md` 为准。`docs/back/`、`docs/front/`、`docs/prob/`、`docs/study/` 仍是历史材料。

权属、许可和历史对象的发布阻断没有取消。本目录不把任务标成 verified，也不新增项目许可证。
