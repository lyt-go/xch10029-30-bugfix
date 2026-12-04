"""派工单：实际派出的班组与路段，一张单占一个现场名额。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class DispatchOrderService(BaseModuleService):
    MODULE = "dispatch_order"
    ENTITY = "派工单"
    OPERATION_TERM = "派工登记"
    LIST_FIELDS = [
        "派工单号", "受理号", "申请班组", "关联预警", "派车路段",
        "撤回路段", "派出时间", "备注说明",
    ]
    REQUIRED_FIELDS = ["受理号", "申请班组"]
    STATUS_ORDER = ["已派出", "已到场", "已结束"]
    ACTION_RULES = {"到场确认": "已到场", "结束派工": "已结束"}
    NEGATIVE_ACTIONS = []
