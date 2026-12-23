"""确定性的本地规则分类器，用作离线方案和模型兜底。"""

from __future__ import annotations

from dataclasses import dataclass

from src.config import OrganizerConfig
from src.core.models import FileInfo


@dataclass(frozen=True)
class Classification:
    category: str
    confidence: float
    reason: str


class RuleClassifier:
    """按文件名关键词与扩展名评分，给出可解释的分类建议。"""

    def __init__(self, config: OrganizerConfig):
        self.config = config

    def classify(self, file_info: FileInfo) -> Classification:
        name = file_info.relative_path.rsplit("/", 1)[-1].lower()
        suffix = file_info.suffix.lower()
        scores: list[tuple[float, int, str, str]] = []

        for index, rule in enumerate(self.config.categories.values()):
            if rule.name == self.config.fallback_category:
                continue
            keyword_hits = [kw for kw in rule.keywords if kw and kw in name]
            extension_hit = bool(suffix and suffix in rule.extensions)
            score = 0.0
            if keyword_hits:
                score += min(0.60, 0.50 + 0.05 * (len(keyword_hits) - 1))
            if extension_hit:
                score += 0.45
            if score <= 0:
                continue
            evidence: list[str] = []
            if keyword_hits:
                evidence.append("关键词 " + "、".join(keyword_hits[:3]))
            if extension_hit:
                evidence.append(f"扩展名 {suffix}")
            scores.append(
                (round(min(score, 1.0), 2), index, rule.name, " + ".join(evidence))
            )

        if not scores:
            return Classification(
                self.config.fallback_category,
                0.2,
                "未命中本地规则，归入待确认",
            )

        scores.sort(key=lambda row: (-row[0], row[1]))
        best_score, _, best_name, evidence = scores[0]
        if best_score < self.config.rule_min_confidence:
            return Classification(
                self.config.fallback_category,
                best_score,
                f"规则证据不足（{evidence}），归入待确认",
            )
        return Classification(best_name, best_score, f"命中{evidence}")

    def hints(self, files: list[FileInfo]) -> dict[str, dict[str, object]]:
        """生成供模型参考的规则建议，不作为最终决定。"""

        hints: dict[str, dict[str, object]] = {}
        for file_info in files:
            result = self.classify(file_info)
            hints[file_info.relative_path] = {
                "category": result.category,
                "confidence": result.confidence,
                "reason": result.reason,
            }
        return hints
