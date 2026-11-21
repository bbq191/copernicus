"""结构化规则注册表

内置 13 条规则是虚构的通用示例，用来演示检查方式、证据来源和同音字匹配。
它们不是法律意见，也不能代替使用者自己配置的专业规则。
每条规则明确 category / check_mode / evidence_sources / keywords。

Author: afu
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from collections.abc import Sequence
from typing import Literal

from pypinyin import lazy_pinyin

from copernicus.exceptions import DuplicateRuleIdError
from copernicus.schemas.compliance import ComplianceRule, CustomRule

RuleCategory = Literal[
    "forbidden_phrase",  # 禁止用语
    "behavioral",  # 行为规范
    "document",  # 文件/资料要求
    "visual_check",  # 视觉检查
]

CheckMode = Literal[
    "exact",  # 精确关键词匹配（Python 正则预检）
    "semantic",  # 语义审核（LLM 判定）
    "visual",  # 视觉审核（需 OCR 证据）
]


@dataclass(frozen=True)
class StructuredRule:
    """一条带完整元数据的合规规则。"""

    id: int
    title: str
    content: str
    category: RuleCategory
    check_mode: CheckMode
    evidence_sources: list[str] = field(default_factory=lambda: ["transcript"])
    keywords: list[str] = field(default_factory=list)
    description: str = ""
    severity_default: Literal["high", "medium", "low"] = "medium"
    # 精确匹配和拼音索引仍按内置编号。上传规则可以保留自己的编号。
    impl_id: int | None = None


# 给界面和审核说明使用：内置条文只是示例。
EXAMPLE_DISCLAIMER = "内置规则是虚构示例，不是法律判断。正式审核请在规则库中配置自己的专业规则。"

# ------------------------------------------------------------------ #
#  13 条虚构通用示例。编号、检查方式和证据来源保持稳定，便于旧任务按 ID 读取。
# ------------------------------------------------------------------ #

_BUILTIN_RULES: list[StructuredRule] = [
    StructuredRule(
        id=1,
        title="示例：说明来源",
        content="【虚构示例】发言人应说明这段内容的来源",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript"],
        description=(
            "虚构示例：检查是否说明来源。"
            "仅当完全未提来源时才标记；简略提及不构成问题。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="medium",
    ),
    StructuredRule(
        id=2,
        title="示例：列出限制",
        content="【虚构示例】发言人应列出这项安排的限制",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript"],
        description=(
            "虚构示例：检查是否列出限制。"
            "限制说明本身不构成问题。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="medium",
    ),
    StructuredRule(
        id=3,
        title="示例：画面标题",
        content="【虚构示例】画面中应出现标题卡",
        category="visual_check",
        check_mode="visual",
        evidence_sources=["ocr"],
        description=(
            "虚构示例：检查画面标题。需要 OCR，纯转写无法判定。"
            "没有 OCR 数据则跳过。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="medium",
    ),
    StructuredRule(
        id=4,
        title="示例：画面在场",
        content="【虚构示例】讲解过程中画面应能看到主讲人",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript", "vision"],
        description=(
            "虚构示例：结合【画面人脸检测证据】判断主讲人是否长时间不在画面。"
            "证据只列出达到一定时长的缺失时段；短暂离开或切到课件不构成问题。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=5,
        title="示例：不要绝对",
        content="【虚构示例】不要把演示说成绝对结果",
        category="forbidden_phrase",
        check_mode="semantic",
        evidence_sources=["transcript", "ocr"],
        keywords=["绝对结果", "必定达成"],
        description=(
            "虚构示例：客观描述步骤不是绝对化。"
            "只有把演示说成必然结果时才标记。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=6,
        title="示例：不点名批评",
        content="【虚构示例】不要用贬义词点名批评其他示例角色",
        category="forbidden_phrase",
        check_mode="semantic",
        evidence_sources=["transcript"],
        keywords=["示例反派", "虚构骗子"],
        description=(
            "虚构示例：客观比较不构成点名批评。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=7,
        title="示例：材料署名",
        content="【虚构示例】画面材料应有署名行",
        category="visual_check",
        check_mode="visual",
        evidence_sources=["ocr"],
        description=(
            "虚构示例：检查署名行。需要 OCR，没有 OCR 则跳过。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="low",
    ),
    StructuredRule(
        id=8,
        title="示例：不隐瞒条件",
        content="【虚构示例】不要藏起示例条件",
        category="forbidden_phrase",
        check_mode="semantic",
        evidence_sources=["transcript", "ocr"],
        description=(
            "虚构示例：平常说明不构成隐瞒。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=9,
        title="示例：不编造排名",
        content="【虚构示例】不要编造示例排名",
        category="forbidden_phrase",
        check_mode="semantic",
        evidence_sources=["transcript", "ocr"],
        keywords=["示例第一", "虚构最强"],
        description=(
            "虚构示例：参数说明不是编造排名。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=10,
        title="示例：说明角色",
        content="【虚构示例】发言人可以说明自己在示例中的角色",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript"],
        description=(
            "虚构示例：没说角色不一定有问题。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="low",
    ),
    StructuredRule(
        id=11,
        title="示例：按场景推荐",
        content="【虚构示例】按示例场景介绍，不要把两件演示绑成必须同时接受",
        category="behavioral",
        check_mode="semantic",
        evidence_sources=["transcript"],
        description=(
            "虚构示例：平常介绍不构成绑定。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="medium",
    ),
    StructuredRule(
        id=12,
        title="示例：精确词青鸟",
        content="【虚构示例】精确匹配示例词：青鸟、芬芳",
        category="forbidden_phrase",
        check_mode="exact",
        evidence_sources=["transcript", "ocr"],
        keywords=["青鸟", "芬芳"],
        description=(
            "虚构示例：精确匹配。同音字如“轻鸟”“纷芳”用于演示拼音回退，不是真实禁词。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
    StructuredRule(
        id=13,
        title="示例：精确词蓝灯",
        content="【虚构示例】精确匹配示例词：蓝灯水平、零故障",
        category="forbidden_phrase",
        check_mode="exact",
        evidence_sources=["transcript", "ocr"],
        keywords=["蓝灯水平", "零故障"],
        description=(
            "虚构示例：精确匹配。同音字“兰灯水平”只用于演示。"
            + EXAMPLE_DISCLAIMER
        ),
        severity_default="high",
    ),
]

# 快速索引：rule_id -> StructuredRule
_BUILTIN_INDEX: dict[int, StructuredRule] = {r.id: r for r in _BUILTIN_RULES}

# 只有与某条示例的完整正文完全一致，才套用该示例的元数据。短词出现在普通句子里不算选择。
_BY_EXACT_CONTENT: dict[str, StructuredRule] = {r.content: r for r in _BUILTIN_RULES}

# exact 模式规则的预编译正则
_EXACT_PATTERNS: dict[int, re.Pattern[str]] = {}
for _r in _BUILTIN_RULES:
    if _r.check_mode == "exact" and _r.keywords:
        _EXACT_PATTERNS[_r.id] = re.compile("|".join(re.escape(k) for k in _r.keywords))

# exact 模式规则的拼音索引：{rule_id: [(keyword原文, "bao zheng shui ping"), ...]}
_EXACT_PINYIN: dict[int, list[tuple[str, str]]] = {}
for _r in _BUILTIN_RULES:
    if _r.check_mode == "exact" and _r.keywords:
        _EXACT_PINYIN[_r.id] = [
            (kw, " ".join(lazy_pinyin(kw))) for kw in _r.keywords
        ]


def require_unique_rule_ids(rules: Sequence[ComplianceRule | StructuredRule | CustomRule]) -> None:
    """同一次审核的编号必须互不相同。重复时拒绝，不改成别的编号。"""
    seen: set[int] = set()
    duplicated: list[int] = []
    for rule in rules:
        if rule.id in seen:
            if rule.id not in duplicated:
                duplicated.append(rule.id)
        else:
            seen.add(rule.id)
    if duplicated:
        shown = "、".join(str(rule_id) for rule_id in duplicated)
        raise DuplicateRuleIdError(
            f"同一次审核的规则编号不能重复（{shown}）。"
            "请把重复编号改成互不相同的编号后再提交；不会自动改号。"
        )


class RuleRegistry:
    """将 CSV 解析的 ComplianceRule 匹配为 StructuredRule。"""

    def __init__(self) -> None:
        self._index: dict[int, StructuredRule] = dict(_BUILTIN_INDEX)

    def enrich(self, rules: list[ComplianceRule]) -> list[StructuredRule]:
        """将 ComplianceRule 列表转换为 StructuredRule 列表。

        只有正文与某条虚构示例完全一致时，才补上该示例的检查方式和证据来源。
        上传编号保持不变，避免和另一条规则撞号或串正文。
        正则和拼音索引仍用示例自己的编号，记在 impl_id。
        普通句子即使包含示例短词，也按原文做 semantic 审核。
        """
        result: list[StructuredRule] = []
        for rule in rules:
            builtin = _BY_EXACT_CONTENT.get(rule.content)
            if builtin is not None:
                enriched = StructuredRule(
                    id=rule.id,
                    title=builtin.title,
                    content=rule.content,
                    category=builtin.category,
                    check_mode=builtin.check_mode,
                    evidence_sources=list(builtin.evidence_sources),
                    keywords=list(builtin.keywords),
                    description=builtin.description,
                    severity_default=builtin.severity_default,
                    impl_id=builtin.id,
                )
            else:
                enriched = StructuredRule(
                    id=rule.id,
                    title=f"规则{rule.id}",
                    content=rule.content,
                    category="behavioral",
                    check_mode="semantic",
                    evidence_sources=["transcript"],
                    description=(
                        "基于规则原文进行语义审核。"
                        "仅当文本明确违反此规则要求时才标记违规；"
                        "客观事实陈述不构成违规。"
                    ),
                    severity_default="medium",
                )
            result.append(enriched)
        return result

    @staticmethod
    def builtin_by_id(rule_id: int) -> StructuredRule:
        return _BUILTIN_INDEX[rule_id]

    @staticmethod
    def pattern_id(rule: StructuredRule) -> int:
        """过滤器用的内置编号。普通规则没有 impl_id，就用它自己的编号。"""
        return rule.id if rule.impl_id is None else rule.impl_id

    @staticmethod
    def from_custom_rules(rules: list[CustomRule]) -> list[StructuredRule]:
        """持久化规则库已经带有完整结构化元数据，直接转换，不需要内容模糊匹配。"""
        enabled = [r for r in rules if r.enabled]
        require_unique_rule_ids(enabled)
        return [
            StructuredRule(
                id=r.id,
                title=r.title,
                content=r.content,
                category=r.category,
                check_mode=r.check_mode,
                evidence_sources=list(r.evidence_sources),
                keywords=list(r.keywords),
                description=r.description,
                severity_default=r.severity_default,
            )
            for r in enabled
        ]

    @staticmethod
    def get_exact_pattern(rule_id: int) -> re.Pattern[str] | None:
        """获取 exact 模式规则的预编译正则表达式。"""
        return _EXACT_PATTERNS.get(rule_id)

    @staticmethod
    def get_pinyin_patterns(rule_id: int) -> list[tuple[str, str]] | None:
        """获取 exact 模式规则的拼音索引。

        返回 [(keyword原文, keyword拼音字符串), ...] 或 None。
        """
        return _EXACT_PINYIN.get(rule_id)

    @staticmethod
    def group_by_source(
        rules: list[StructuredRule],
    ) -> dict[str, list[StructuredRule]]:
        """将规则按 evidence_sources 分组。

        返回 3 个组：
        - "transcript": 仅需转录文本的规则
        - "ocr": 仅需 OCR 的规则
        - "mixed": 其余所有组合（转录+OCR、转录+视觉等）；这些规则的 LLM 调用会附带全部可用证据
        """
        groups: dict[str, list[StructuredRule]] = {
            "transcript": [],
            "ocr": [],
            "mixed": [],
        }
        for r in rules:
            sources = set(r.evidence_sources)
            if sources == {"transcript"}:
                groups["transcript"].append(r)
            elif sources == {"ocr"}:
                groups["ocr"].append(r)
            else:
                groups["mixed"].append(r)
        return groups
