"""模块服务基类：共享查询、登记、动作和统计骨架，业务差异留在各模块文件。"""
from __future__ import annotations

from typing import Any

from app.store import store


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    NEGATIVE_ACTIONS: list[str] = []
    ACTION_HOLD = None

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        with store.edit(self.MODULE, *self._create_modules()):
            return self._create_entry(values)

    def _create_modules(self) -> tuple[str, ...]:
        return ()

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        extras = {
            key: value for key, value in values.items()
            if key not in self.LIST_FIELDS and key not in ("id", "status", "pending", "abnormal")
        }
        entry.update(extras)
        rows.append(entry)
        return entry, []

    def run_action(
        self, entry_id: int, action: str, values: dict[str, Any] | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        modules = self._action_modules(action)
        with store.edit(self.MODULE, *modules):
            return self._run_action(entry_id, action, values or {})

    def _action_modules(self, action: str) -> tuple[str, ...]:
        """动作需要连带写入的模块；默认只改本模块。"""
        return ()

    def _run_action(
        self, entry_id: int, action: str, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.MODULE}可执行范围"
        hold = self.ACTION_HOLD
        if hold and action == hold['action']:
            field = hold['match_field']
            if not entry.get(field):
                return None, f"缺少{field}，无法核验"
            if any(row.get(field) == entry[field] and row['status'] == hold['source_status']
                   for row in store.rows(hold['source'])):
                return None, hold['message']
        rejected, message = self._before_transition(entry, action, target)
        if rejected:
            return None, message
        previous_status = entry.get("status")
        self._transition(entry, action, target, previous_status, values)
        entry["status"] = target
        entry["pending"] = self._is_pending(target)
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        result = self._after_transition(entry, action, target, previous_status)
        return entry, result or f"{self.ENTITY}已{action}"

    def _is_pending(self, target: str) -> bool:
        return target not in ("已确认", self.STATUS_ORDER[-1])

    def _before_transition(
        self, entry: dict[str, Any], action: str, target: str
    ) -> tuple[bool, str]:
        """返回 (是否拒绝, 拒绝原因)；默认不设额外校验。"""
        return False, ""

    def _transition(
        self,
        entry: dict[str, Any],
        action: str,
        target: str,
        previous: Any,
        values: dict[str, Any],
    ) -> None:
        """动作副作用；默认无。"""

    def _after_transition(
        self, entry: dict[str, Any], action: str, target: str, previous: Any
    ) -> str:
        """动作完成后生成回执文案；返回空串则用默认文案。"""
        return ""

    def domain_snapshot(self) -> dict[str, Any]:
        """返回本模块的状态统计与业务对象，供其他模块读取。"""
        rows = store.rows(self.MODULE)
        by_status = {
            status: sum(1 for row in rows if row.get("status") == status)
            for status in self.STATUS_ORDER
        }
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": by_status,
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }
