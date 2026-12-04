"""现场核验受理与派车裁定。

同一预警只有一个可派班组名额。受理范围必须先过证据核算：
- 撤回的位移范围不授权派车；
- 受理可以缩到仍有依据的一段继续确认；
- 单独申请该段的班组同样有资格送审；
- 两边同时申领时，先落地的派工单占用唯一名额，另一方只能等待。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.evidence import (
    acceptance_status,
    dispatchable_segments,
    register_dispatch,
    warning_evidence,
)
from app.services.base import BaseModuleService
from app.store import store

ACTION_ALIASES = {
    "受理确认": "受理确认",
    "确认受理": "受理确认",
    "资格确认": "受理确认",
    "核验确认": "核验确认",
    "确认核验": "核验确认",
    "开始核验": "核验确认",
    "缩范围": "缩范围",
    "缩小范围": "缩范围",
    "确认范围": "缩范围",
    "提交": "提交送审",
    "提交送审": "提交送审",
    "送审": "提交送审",
    "派车": "派车",
    "提交派车": "派车",
    "派出": "派车",
    "退回": "退回",
}

ACTION_RULES = {
    "受理确认": "待派车",
    "核验确认": "待派车",
    "缩范围": "待派车",
    "提交送审": "待派车",
    "派车": "已派车",
    "退回": "已退回",
}


class VerificationServiceService(BaseModuleService):
    MODULE = "verification_service"
    ENTITY = "现场核验受理"
    OPERATION_TERM = "受理登记"
    LIST_FIELDS = [
        "受理号", "关联预警", "申请班组", "申请范围", "有效范围",
        "申请类型", "派车状态", "派车路段", "派工单号", "申请时间", "备注说明",
    ]
    REQUIRED_FIELDS = ["受理号", "关联预警", "申请班组"]
    STATUS_ORDER = ["待受理", "待派车", "已派车", "已核验", "已退回"]
    ACTION_RULES = ACTION_RULES
    NEGATIVE_ACTIONS = []

    def _action_modules(self, action: str) -> tuple[str, ...]:
        if self._normalise(action) in ("派车", "提交送审"):
            return ("dispatch_order",)
        return ()

    @staticmethod
    def _normalise(action: str) -> str:
        return ACTION_ALIASES.get(action, action)

    def _run_action(
        self, entry_id: int, action: str, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        incoming = action
        action = self._normalise(action)
        if action not in ACTION_RULES:
            return None, f"动作「{incoming}」不属于{self.MODULE}可执行范围"
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        warning = self._warning_for(entry)
        if warning is None:
            return None, f"受理 {entry.get('受理号')} 关联的预警不存在"
        evidence = warning_evidence(warning)

        if action == "退回":
            entry["status"] = "已退回"
            entry["pending"] = False
            return entry, f"受理{entry.get('受理号')}已退回"

        if action == "派车":
            return self._dispatch(entry, warning, evidence, values)

        if action == "缩范围":
            return self._narrow(entry, warning, evidence, values)

        if action == "核验确认":
            if entry.get("status") not in ("待受理", "待派车", "已核验"):
                return None, f"受理 {entry.get('受理号')} 当前为{entry.get('status')}，不能重复核验"
            segments = self._scope_segments(entry, warning)
            invalid = [seg for seg in segments if seg not in evidence["有效路段"]]
            if invalid:
                return None, (
                    f"受理范围含无有效依据路段：{'、'.join(invalid)}；"
                    "未证实的路段不能冒用其他来源的覆盖，请先把申请缩到仍有依据的路段"
                )
            entry["status"] = "待派车"
            entry["pending"] = True
            entry["受理时间"] = entry.get("受理时间") or datetime.now().strftime("%Y-%m-%d %H:%M")
            entry["核验结论"] = f"可继续确认：{'、'.join(segments)}"
            return entry, f"受理{entry.get('受理号')}已核验，可继续确认{'、'.join(segments)}"

        if action == "受理确认":
            if entry.get("status") not in ("待受理", "待派车"):
                return None, f"受理 {entry.get('受理号')} 当前为{entry.get('status')}，不能重复受理"
            segments = self._scope_segments(entry, warning)
            invalid = [seg for seg in segments if seg not in evidence["有效路段"]]
            if invalid:
                entry["待缩范围"] = invalid
            entry["status"] = "待派车"
            entry["pending"] = True
            entry["受理时间"] = entry.get("受理时间") or datetime.now().strftime("%Y-%m-%d %H:%M")
            return entry, (
                f"受理{entry.get('受理号')}已确认资格，"
                + (f"需缩范围后才能派车：{'、'.join(invalid)}" if invalid else "范围依据完整")
            )

        if action == "提交送审":
            segments = self._scope_segments(entry, warning)
            if entry.get("派车状态") == "已派车":
                return None, f"受理{entry.get('受理号')}已派车，不能再送审"
            invalid = [seg for seg in segments if seg not in evidence["有效路段"]]
            if invalid:
                return None, (
                    f"受理范围含无有效依据路段：{'、'.join(invalid)}；撤回的位移范围不授权派车，"
                    "请先缩到仍有依据的路段"
                )
            entry["送审时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            dispatched = [
                a for a in store.rows(self.MODULE)
                if str(a.get("关联预警")) == str(entry.get("关联预警"))
                and a.get("派车状态") == "已派车" and a.get("id") != entry.get("id")
            ]
            if dispatched:
                entry["status"] = "待派车"
                entry["pending"] = True
                return entry, (
                    f"受理{entry.get('受理号')}已送审，但唯一名额已由"
                    f"{dispatched[0].get('申请班组')}的{dispatched[0].get('派工单号')}占用，只能等待"
                )
            return self._dispatch(entry, warning, evidence, values, submitted=True)

        return None, f"动作「{incoming}」尚未实现"

    def _dispatch(
        self, entry: dict[str, Any], warning: dict[str, Any],
        evidence: dict[str, Any], values: dict[str, Any],
        *, submitted: bool = False,
    ) -> tuple[dict[str, Any] | None, str]:
        if entry.get("派车状态") == "已派车":
            return None, f"受理{entry.get('受理号')}已经派车，不能重复占用名额"
        if entry.get("status") == "待受理" and not submitted:
            return None, f"受理{entry.get('受理号')}尚未确认核验资格，不能直接派车"
        segments = self._scope_segments(entry, warning)
        requested = str(values.get("派车路段") or "").strip()
        if requested:
            requested_segments = [seg for seg in segments if seg in requested]
            if not requested_segments:
                return None, f"派车路段「{requested}」不在受理范围{'、'.join(segments) or '（空）'}内"
            segments = requested_segments
        invalid = [seg for seg in segments if seg not in evidence["有效路段"]]
        if invalid:
            return None, (
                f"撤回的位移范围不授权派车：{'、'.join(invalid)}；"
                "请先把受理缩到仍有依据的路段"
            )
        dispatched = [
            a for a in store.rows(self.MODULE)
            if str(a.get("关联预警")) == str(entry.get("关联预警"))
            and a.get("派车状态") == "已派车" and a.get("id") != entry.get("id")
        ]
        if dispatched:
            entry["status"] = "待派车"
            return entry, (
                f"唯一名额已由{dispatched[0].get('申请班组')}的"
                f"{dispatched[0].get('派工单号')}占用，受理{entry.get('受理号')}只能等待"
            )
        order = register_dispatch(
            acceptance=entry,
            warning=warning,
            segments=segments,
            evidence=evidence,
        )
        entry["status"] = "已派车"
        entry["pending"] = False
        entry["派车状态"] = "已派车"
        entry["派车路段"] = "、".join(segments)
        entry["派工单号"] = order["派工单号"]
        entry["派出时间"] = order["派出时间"]
        return entry, (
            f"受理{entry.get('受理号')}已派车，派工单{order['派工单号']}，"
            f"路段{'、'.join(segments)}"
        )

    def _narrow(
        self, entry: dict[str, Any], warning: dict[str, Any],
        evidence: dict[str, Any], values: dict[str, Any],
    ) -> tuple[dict[str, Any] | None, str]:
        if entry.get("派车状态") == "已派车":
            return None, f"受理{entry.get('受理号')}已派车，不能再缩范围"
        target = str(values.get("派车路段") or values.get("缩到路段") or "").strip()
        current = self._scope_segments(entry, warning)
        if target:
            narrowed = [seg for seg in current if seg in target]
        else:
            narrowed = [seg for seg in current if seg in evidence["有效路段"]]
        if not narrowed:
            return None, "缩范围后没有仍有依据的路段可作为受理范围"
        invalid = [seg for seg in narrowed if seg not in evidence["有效路段"]]
        if invalid:
            return None, f"撤回的位移范围不授权继续确认：{'、'.join(invalid)}"
        removed = [seg for seg in current if seg not in narrowed]
        entry["有效范围"] = "、".join(narrowed)
        entry["范围依据"] = [
            base for base in (warning.get("依据来源") or [])
            if str(base.get("监测段落")) in narrowed
        ]
        entry["缩范围记录"] = (
            f"{datetime.now().strftime('%Y-%m-%d %H:%M')} 从「{entry.get('申请范围')}」"
            f"缩到「{entry.get('有效范围')}」，撤回路段：{'、'.join(removed) or '无'}"
        )
        entry["status"] = "待派车"
        entry["pending"] = True
        return entry, (
            f"受理{entry.get('受理号')}已缩到{'、'.join(narrowed)}，"
            f"撤回路段不授权派车：{'、'.join(removed) or '无'}"
        )

    @staticmethod
    def _scope_segments(entry: dict[str, Any], warning: dict[str, Any]) -> list[str]:
        from app.evidence import range_segments

        return range_segments(entry.get("有效范围") or entry.get("申请范围"), warning)

    @staticmethod
    def _warning_for(entry: dict[str, Any]) -> dict[str, Any] | None:
        return next(
            (w for w in store.rows("early_warning")
             if str(w.get("预警编号")) == str(entry.get("关联预警"))),
            None,
        )

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        entry = super().get_entry(entry_id)
        if entry is not None:
            entry["受理核算"] = acceptance_status(entry)
            warning = self._warning_for(entry)
            if warning is not None:
                evidence = warning_evidence(warning)
                entry["可派车路段"] = dispatchable_segments(
                    warning, entry.get("有效范围") or entry.get("申请范围")
                )
                entry["预警有效路段"] = evidence["有效路段"]
                entry["预警撤回路段"] = evidence["失效路段"]
                entry["预警未证实路段"] = evidence["未证实路段"]
        return entry

    def domain_snapshot(self) -> dict[str, Any]:
        snapshot = super().domain_snapshot()
        snapshot.update({
            "待派车": sum(1 for r in store.rows(self.MODULE) if r.get("status") == "待派车"),
            "已派车": sum(1 for r in store.rows(self.MODULE) if r.get("派车状态") == "已派车"),
        })
        return snapshot
