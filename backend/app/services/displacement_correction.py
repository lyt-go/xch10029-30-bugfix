"""位移纠正核对单：值班人拿到的一张可复核凭证。

登记纠正时自动生成；值班人补充核实人、复核备注，状态从“待核验”走到“已核验”。
核对单本身不改预警结论，只把证据边界固定下来。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.evidence import warning_evidence
from app.services.base import BaseModuleService
from app.store import store


class DisplacementCorrectionService(BaseModuleService):
    MODULE = "displacement_correction"
    ENTITY = "位移纠正核对单"
    OPERATION_TERM = "纠正登记"
    LIST_FIELDS = [
        "纠正单号", "关联位移编号", "关联预警", "原位移状态", "纠正后状态",
        "纠正动作", "纠正人", "纠正时间", "影响路段", "处置结论", "核实人",
    ]
    REQUIRED_FIELDS = ["关联位移编号", "关联预警"]
    STATUS_ORDER = ["待核验", "已核验", "已撤销"]
    ACTION_RULES = {"确认核验": "已核验", "撤销纠正": "已撤销"}
    NEGATIVE_ACTIONS = []

    def _before_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> tuple[bool, str]:
        if action == "确认核验" and entry.get("status") != "待核验":
            return True, f"核对单{entry.get('纠正单号')}当前为{entry.get('status')}，无需重复核验"
        return False, ""

    def _after_transition(
        self, entry: dict[str, Any], action: str, target: str, previous: Any
    ) -> str:
        if action == "确认核验":
            entry["核实人"] = entry.get("核实人") or "值班人"
            entry["核实时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            return f"核对单{entry.get('纠正单号')}已核验，值班人可据此复核预警证据"
        return ""

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = super().get_entry(entry_id)
        if entry is not None:
            warning = next(
                (w for w in store.rows("early_warning")
                 if str(w.get("预警编号")) == str(entry.get("关联预警"))),
                None,
            )
            if warning is not None:
                evidence = warning_evidence(warning)
                entry["预警复核"] = {
                    "预警编号": evidence["预警编号"],
                    "复核结论": evidence["复核结论"],
                    "有效路段": evidence["有效路段"],
                    "失效路段": evidence["失效路段"],
                    "未证实路段": evidence["未证实路段"],
                }
        return entry

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        snapshot["待核验"] = sum(
            1 for r in store.rows(self.MODULE) if r.get("status") == "待核验"
        )
        return snapshot
