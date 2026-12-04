"""预警发布领域服务。

预警详情必须能重新打开当时采用的依据：原发布依据、位移纠正记录、
当前有效/失效路段，以及基于纠正核对单核定的派车结果。
"""
from __future__ import annotations

from typing import Any

from app.evidence import dispatch_adjudication, warning_evidence
from app.services.base import BaseModuleService
from app.store import store


class EarlyWarningService(BaseModuleService):
    MODULE = "early_warning"
    ENTITY = "预警信息"
    OPERATION_TERM = "分析研判"
    ACTION_HOLD = None
    LIST_FIELDS = ["预警编号", "隐患点", "预警等级", "影响范围", "发布范围", "发布人", "发布时间", "备注说明"]
    REQUIRED_FIELDS = ["预警编号", "隐患点", "预警等级"]
    STATUS_ORDER = ["待研判", "已研判", "已发布", "已解除"]
    ACTION_RULES = {"分析研判": "已研判", "确认发布": "已发布", "解除预警": "已解除", "升级预警": "待研判"}
    NEGATIVE_ACTIONS = []

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = super().get_entry(entry_id)
        if entry is not None:
            evidence = warning_evidence(entry)
            entry["预警依据核算"] = evidence
            entry["位移纠正核对单"] = self._correction_checklist(str(entry.get("预警编号", "")), evidence)
            entry["派车核定"] = dispatch_adjudication(str(entry.get("预警编号", "")))
        return entry

    def _correction_checklist(self, warning_no: str, evidence: dict[str, Any]) -> dict[str, Any]:
        corrections = [
            row for row in store.rows("displacement_correction")
            if str(row.get("关联预警")) == warning_no
        ]
        return {
            "预警编号": warning_no,
            "核对项": [
                {
                    "纠正单号": row.get("纠正单号"),
                    "关联位移编号": row.get("关联位移编号"),
                    "纠正动作": row.get("纠正动作"),
                    "纠正时间": row.get("纠正时间"),
                    "原位移状态": row.get("原位移状态"),
                    "纠正后状态": row.get("纠正后状态"),
                    "影响路段": row.get("影响路段"),
                    "状态": row.get("status"),
                }
                for row in corrections
            ],
            "有效路段": evidence["有效路段"],
            "失效路段": evidence["失效路段"],
            "未证实路段": evidence["未证实路段"],
            "复核结论": evidence["复核结论"],
        }
