from __future__ import annotations

from collections import Counter

from thesis_doctor.reference_profile import FormatRule, ReferenceProfile


REVIEW_CHECKABILITIES = {"partial", "manual", "unsupported"}


def build_manual_review_items(reference_profile: ReferenceProfile) -> list[dict[str, object]]:
    items: list[dict[str, object]] = []
    for rule in reference_profile.rules:
        if rule.checkability not in REVIEW_CHECKABILITIES:
            continue
        items.append(
            {
                "code": rule.code,
                "severity": "info",
                "category": rule.category,
                "target": rule.target,
                "checkability": rule.checkability,
                "source_preview": rule.source_preview,
                "confidence": rule.confidence,
                "limitations": list(rule.limitations),
                "manual_review_reason": _manual_review_reason(rule),
                "suggested_review_method": _suggested_review_method(rule),
            }
        )
    return items


def checkability_counts(reference_profile: ReferenceProfile) -> dict[str, int]:
    counter = Counter(rule.checkability for rule in reference_profile.rules)
    return {
        "auto": counter.get("auto", 0),
        "partial": counter.get("partial", 0),
        "manual": counter.get("manual", 0),
        "unsupported": counter.get("unsupported", 0),
    }


def _manual_review_reason(rule: FormatRule) -> str:
    if rule.checkability == "partial":
        return "This rule can be partially checked by heuristics, but the final layout should be reviewed manually."
    if rule.checkability == "manual":
        return "This rule depends on human judgment, physical submission details, or external instructions."
    if rule.checkability == "unsupported":
        return "This rule was recognized, but the current local checker does not support automatic validation yet."
    return "No manual review is required for this rule."


def _suggested_review_method(rule: FormatRule) -> str:
    category = rule.category
    target = rule.target
    if category in {"figure_caption", "table_caption"}:
        return "Open the thesis in Word/WPS and confirm the real visual position, numbering, spacing, and punctuation."
    if category == "references":
        return "Review the reference list against the school or journal guide; do not use this tool to verify authenticity."
    if category == "formula":
        return "Manually inspect formula objects and equation numbers in the rendered document."
    if category == "manual_review" or target == "manual_review_item":
        return "Check cover pages, signatures, binding, confidentiality, and other physical or policy requirements manually."
    if category == "page_setup":
        return "Confirm page header, footer, and page number settings in Word/WPS page setup."
    return "Use the source preview to locate the requirement, then confirm against the rendered document."
