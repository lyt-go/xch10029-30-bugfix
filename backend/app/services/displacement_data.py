"""位移监测领域服务。

“标记正常”必须把读数落到“正常范围”：实际状态就是正常范围，不能再沿用
加速变形的旧结论。当这条位移曾作为某次预警依据时，纠正要同时登记纠正记录，
把被撤回的路段从预警证据里剥出来，供值班人复核。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.evidence import register_correction, warning_evidence
from app.services.base import BaseModuleService
from app.store import store

ACTION_LABELS = {
    "标记正常": "标记正常",
    "加速警报": "加速警报",
    "临滑预警": "临滑预警",
}


class DisplacementDataService(BaseModuleService):
    MODULE = "displacement_data"
    ENTITY = "位移数据"
    OPERATION_TERM = "采集录入"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "关联设备", "关联隐患点", "监测段落", "水平位移", "垂直位移", "合位移",
        "方向角", "采集时间", "数据质量", "备注说明",
    ]
    REQUIRED_FIELDS = ["关联设备", "水平位移", "垂直位移"]
    STATUS_ORDER = ["已采集", "正常范围", "加速变形", "临滑预警"]
    ACTION_RULES = {
        "采集录入": "正常范围",
        "标记正常": "正常范围",
        "加速警报": "加速变形",
        "加速变形": "加速变形",
        "临滑预警": "临滑预警",
    }
    NEGATIVE_ACTIONS = ["加速警报", "加速变形", "临滑预警"]

    def _action_modules(self, action: str) -> tuple[str, ...]:
        if action in ACTION_LABELS:
            return ("early_warning", "displacement_correction")
        return ()

    def _before_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> tuple[bool, str]:
        if action == "标记正常" and entry.get("status") == "正常范围":
            return True, "该位移读数已是正常范围，无需重复纠正"
        return False, ""

    def _is_pending(self, target: str) -> bool:
        # 标记正常即确认读数落在正常范围，不再停留在待处理。
        if target == "正常范围":
            return False
        return super()._is_pending(target)

    def _after_transition(
        self, entry: dict[str, Any], action: str, target: str, previous: Any
    ) -> str:
        if action not in ACTION_LABELS or previous is None:
            return ""
        if action != "标记正常" and str(previous) == str(target):
            return ""
        warnings = self._linked_warnings(entry)
        corrections = []
        for warning in warnings:
            correction = register_correction(
                displacement={
                    **entry,
                    "原状态": previous,
                    "纠正动作": ACTION_LABELS[action],
                    "纠正人": "监测员",
                    "纠正时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
                },
                warning_no=str(warning.get("预警编号", "")),
            )
            corrections.append(correction["纠正单号"])
        if not corrections:
            return f"{self.ENTITY}已{action}，当前状态：{target}"
        return (
            f"{self.ENTITY}已{action}，当前状态：{target}；"
            f"已登记纠正记录 {'、'.join(corrections)}"
        )

    @staticmethod
    def _linked_warnings(entry: dict[str, Any]) -> list[dict[str, Any]]:
        device = str(entry.get("关联设备", ""))
        linked = []
        for warning in store.rows("early_warning"):
            bases = warning.get("依据来源") or []
            if not bases and str(warning.get("触发来源")) == "displacement_data":
                bases = [{"来源编号": "", "数据ID": warning.get("触发数据ID")}]
            if any(
                str(base.get("来源编号", "")) == device
                or str(base.get("数据ID", "")) == str(entry.get("id"))
                for base in bases
            ):
                linked.append(warning)
        return linked

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = super().get_entry(entry_id)
        if entry is not None:
            entry["预警依据核算"] = self._evidence_for(entry)
        return entry

    def _evidence_for(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        device = str(entry.get("关联设备", ""))
        results = []
        for warning in self._linked_warnings(entry):
            evidence = warning_evidence(warning)
            results.append({
                "预警编号": evidence["预警编号"],
                "预警等级": evidence["预警等级"],
                "预警状态": evidence["预警状态"],
                "具体依据": [
                    item for item in evidence["依据"]
                    if item["来源编号"] == device
                    or str(item["数据ID"]) == str(entry.get("id"))
                ],
                "复核结论": evidence["复核结论"],
                "关联纠正记录": evidence["关联纠正记录"],
                "原发布依据": evidence["原发布依据"],
            })
        return results
