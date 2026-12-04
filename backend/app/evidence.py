"""预警依据核算：把位移纠正、降雨有效性和路段覆盖统一成一份可复核的证据台账。

规则：
- 一条预警可以有多条依据，每条依据只覆盖它自己的监测段落。
- 位移纠正后原位移状态退出“加速变形/临滑预警”，该条位移依据即撤回，
  但同一条预警的其他依据（例如 RN-851 降雨）不受牵连。
- 没有任何有效依据覆盖的路段记为“未证实”，不能被其他路段的依据顶替。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.store import store

CRITICAL_DISPLACEMENT_STATUSES = ("加速变形", "临滑预警")
VALID_RAINFALL_STATUSES = ("暴雨预警", "特大暴雨")
VALID_INSPECT_STATUSES = ("需应急", "情况恶化")

SOURCE_LABELS = {
    "displacement_data": "位移监测",
    "位移监测": "位移监测",
    "rainfall_record": "降雨记录",
    "降雨记录": "降雨记录",
    "site_inspect": "现场检查",
    "现场检查": "现场检查",
}


def _normalise_source(raw: dict[str, Any], warning: dict[str, Any]) -> dict[str, Any]:
    """把发布时记录的依据整理成统一结构；兼容只有单一触发来源的旧预警。"""
    source = dict(raw)
    if not source.get("来源类型") and warning.get("触发来源"):
        kind = warning.get("触发来源", "")
        source["来源类型"] = kind
        source["来源编号"] = _legacy_source_number(kind, warning.get("触发数据ID"))
        source["数据ID"] = warning.get("触发数据ID")
        source["监测段落"] = warning.get("隐患点", "")
    kind = source.get("来源类型", "")
    source["来源类型"] = SOURCE_LABELS.get(kind, str(kind))
    return source


def _legacy_source_number(kind: str, data_id: Any) -> str:
    if not data_id:
        return ""
    try:
        data_id = int(data_id)
    except (TypeError, ValueError):
        return str(data_id)
    module = {
        "displacement_data": "displacement_data",
        "rainfall_record": "rainfall_record",
        "site_inspect": "site_inspect",
    }.get(kind)
    if module:
        row = store.find(module, data_id)
        if row:
            return str(
                row.get("关联设备") or row.get("监测站点") or row.get("关联巡查路线") or ""
            )
    return f"{kind}-{data_id}"


def _corrections_for(warning_no: str, data_id: Any) -> list[dict[str, Any]]:
    return [
        row for row in store.rows("displacement_correction")
        if row.get("关联预警") == warning_no
        and str(row.get("关联数据ID", "")) == str(data_id)
    ]


def _source_state(
    source: dict[str, Any], warning_no: str
) -> tuple[str, str, dict[str, Any] | None]:
    """返回（证据状态：有效/已撤回/已失效/未证实，说明，关联纠正记录）。"""
    kind = source.get("来源类型")
    data_id = source.get("数据ID")
    if kind == "位移监测":
        row = store.find("displacement_data", data_id) if data_id else None
        corrections = _corrections_for(warning_no, data_id)
        correction = corrections[-1] if corrections else None
        if row is None:
            return "未证实", "位移数据不存在，无法核对", correction
        if row.get("status") not in CRITICAL_DISPLACEMENT_STATUSES:
            if correction:
                note = (
                    f"已于{correction.get('纠正时间', '')}标记为"
                    f"{correction.get('纠正后状态', row.get('status'))}，原加速结论撤回"
                )
            else:
                note = f"位移数据当前为{row.get('status')}，原加速结论已撤回"
            return "已撤回", note, correction
        return "有效", f"位移数据当前为{row.get('status')}，仍可作为依据", correction
    if kind == "降雨记录":
        row = store.find("rainfall_record", data_id) if data_id else None
        if row is None:
            return "未证实", "降雨记录不存在，无法核对", None
        if row.get("status") not in VALID_RAINFALL_STATUSES:
            return "已失效", f"降雨记录当前为{row.get('status')}，不再支持预警", None
        return "有效", f"降雨记录当前为{row.get('status')}，仍可作为依据", None
    if kind == "现场检查":
        row = store.find("site_inspect", data_id) if data_id else None
        if row is None:
            return "未证实", "现场检查记录不存在，无法核对", None
        if row.get("status") not in VALID_INSPECT_STATUSES:
            return "已失效", f"现场检查当前为{row.get('status')}，不再支持预警", None
        return "有效", f"现场检查当前为{row.get('status')}，仍可作为依据", None
    return "未证实", "无法识别依据类型", None


def warning_evidence(warning: dict[str, Any]) -> dict[str, Any]:
    warning_no = str(warning.get("预警编号", ""))
    coverage = [str(seg) for seg in (warning.get("覆盖路段") or [])]
    bases = [
        _normalise_source(raw, warning) for raw in (warning.get("依据来源") or [])
    ]
    if not bases and warning.get("触发来源"):
        # 旧预警只登记了单一触发来源，按当时的数据回填一条依据。
        bases = [_normalise_source({}, warning)]
    evidence = []
    valid_segments: list[str] = []
    invalid_segments: list[str] = []
    for base in bases:
        state, note, correction = _source_state(base, warning_no)
        segment = str(base.get("监测段落") or "全段")
        evidence.append({
            "来源类型": base.get("来源类型"),
            "来源编号": base.get("来源编号", ""),
            "数据ID": base.get("数据ID"),
            "监测段落": segment,
            "状态": state,
            "依据说明": note,
            "纠正单号": correction.get("纠正单号") if correction else "",
            "纠正时间": correction.get("纠正时间") if correction else "",
        })
        if state == "有效":
            if segment not in valid_segments:
                valid_segments.append(segment)
        elif segment not in invalid_segments:
            invalid_segments.append(segment)
        if segment not in coverage:
            coverage.append(segment)
    unproven = [
        seg for seg in coverage if seg not in valid_segments and seg not in invalid_segments
    ]
    invalid_segments = [seg for seg in invalid_segments if seg not in valid_segments]
    corrections = [
        row for row in store.rows("displacement_correction")
        if row.get("关联预警") == warning_no
    ]
    if valid_segments:
        conclusion = f"仍有{len(valid_segments)}段依据有效：{'、'.join(valid_segments)}"
        if invalid_segments:
            conclusion += f"；已撤回路段：{'、'.join(invalid_segments)}"
        if unproven:
            conclusion += f"；未证实路段：{'、'.join(unproven)}"
    else:
        conclusion = "全部依据已失效，预警不应继续按原等级记分"
    return {
        "预警编号": warning_no,
        "隐患点": warning.get("隐患点", ""),
        "预警等级": warning.get("预警等级", ""),
        "预警状态": warning.get("status", ""),
        "发布时间": warning.get("发布时间", ""),
        "覆盖路段": coverage,
        "依据": evidence,
        "有效路段": valid_segments,
        "失效路段": invalid_segments,
        "未证实路段": unproven,
        "复核结论": conclusion,
        "需复核": bool(invalid_segments or unproven),
        "关联纠正记录": [
            {
                "id": c.get("id"),
                "纠正单号": c.get("纠正单号", ""),
                "关联位移编号": c.get("关联位移编号", ""),
                "纠正时间": c.get("纠正时间", ""),
                "纠正后状态": c.get("纠正后状态", ""),
                "状态": c.get("status", ""),
            }
            for c in corrections
        ],
        "原发布依据": warning.get("依据来源") or [],
    }


def _segment_list(warning: dict[str, Any]) -> list[str]:
    coverage = [str(seg) for seg in (warning.get("覆盖路段") or [])]
    for base in warning.get("依据来源") or []:
        segment = str(base.get("监测段落") or "")
        if segment and segment not in coverage:
            coverage.append(segment)
    return coverage or ["全段"]


def range_segments(range_text: str, warning: dict[str, Any]) -> list[str]:
    """把受理范围文本解析成路段列表；“整段/全部/空”表示预警覆盖的所有路段。"""
    segments = _segment_list(warning)
    text = str(range_text or "")
    if not text or "整段" in text or "全部" in text:
        return segments
    return [seg for seg in segments if seg in text]


def dispatchable_segments(warning: dict[str, Any], range_text: str) -> list[str]:
    evidence = warning_evidence(warning)
    return [
        seg for seg in range_segments(range_text, warning)
        if seg in evidence["有效路段"]
    ]


def acceptance_status(acceptance: dict[str, Any]) -> dict[str, Any]:
    """核算一张受理当前能否继续确认、能否派车、是否在等待唯一名额。"""
    warning = next(
        (w for w in store.rows("early_warning")
         if str(w.get("预警编号")) == str(acceptance.get("关联预警"))),
        None,
    )
    if warning is None:
        return {
            "受理号": acceptance.get("受理号"),
            "结论": "关联预警不存在",
            "可派车": False,
            "等待原因": "关联预警不存在",
        }
    evidence = warning_evidence(warning)
    scope = acceptance.get("有效范围") or acceptance.get("申请范围")
    scope_segments = range_segments(scope, warning)
    others = [
        a for a in store.rows("verification_service")
        if str(a.get("关联预警")) == str(acceptance.get("关联预警"))
        and a.get("派车状态") == "已派车" and a.get("id") != acceptance.get("id")
    ]
    blockers = []
    if acceptance.get("派车状态") == "已派车":
        blockers.append("本受理已派车")
    if acceptance.get("status") == "待受理":
        blockers.append("尚未确认核验资格")
    if acceptance.get("status") == "已核验":
        blockers.append("本受理已核验归档")
    if not scope_segments:
        blockers.append("受理范围为空")
    missing = [seg for seg in scope_segments if seg not in evidence["有效路段"]]
    if missing:
        blockers.append(f"受理范围含无有效依据路段：{'、'.join(missing)}")
    if others:
        blockers.append(
            f"唯一名额已被{others[0].get('申请班组')}的{others[0].get('派工单号')}占用"
        )
    dispatch_ok = (
        acceptance.get("status") == "待派车"
        and acceptance.get("派车状态") != "已派车"
        and bool(scope_segments)
        and not missing
        and not others
    )
    return {
        "受理号": acceptance.get("受理号"),
        "申请班组": acceptance.get("申请班组"),
        "关联预警": acceptance.get("关联预警"),
        "申请范围": acceptance.get("申请范围"),
        "有效范围": scope,
        "派车状态": acceptance.get("派车状态"),
        "可派车路段": [seg for seg in scope_segments if seg in evidence["有效路段"]],
        "可派车": dispatch_ok,
        "等待原因": "；".join(dict.fromkeys(blockers)),
        "结论": (
            f"可派车：{'、'.join(seg for seg in scope_segments if seg in evidence['有效路段'])}"
            if dispatch_ok
            else "等待：" + "；".join(dict.fromkeys(blockers))
        ),
    }


def dispatch_adjudication(warning_no: str) -> dict[str, Any]:
    """核定同一预警的核验名额：撤回范围不授权派车，一个名额只能发给一方。"""
    warning = next(
        (w for w in store.rows("early_warning")
         if str(w.get("预警编号")) == warning_no), None
    )
    if warning is None:
        return {"预警编号": warning_no, "结论": "预警不存在", "受理核算": [], "最终派车": None}
    evidence = warning_evidence(warning)
    acceptances = [
        a for a in store.rows("verification_service")
        if str(a.get("关联预警")) == warning_no
    ]
    reviewed = [acceptance_status(a) for a in acceptances]
    dispatched = [a for a in acceptances if a.get("派车状态") == "已派车"]
    final = None
    if dispatched:
        order = next(
            (o for o in store.rows("dispatch_order")
             if o.get("受理号") == dispatched[0].get("受理号")),
            None,
        )
        final = {
            "班组": dispatched[0].get("申请班组"),
            "受理号": dispatched[0].get("受理号"),
            "路段": dispatched[0].get("派车路段"),
            "派工单号": dispatched[0].get("派工单号"),
            "时间": (order or {}).get("派出时间") or dispatched[0].get("派出时间", ""),
        }
    # 尚未派车时的竞争态势：多张受理同时有资格，名额先落地者得。
    contenders = [
        item for item in reviewed
        if item["可派车"]
    ]
    if final:
        conclusion = f"名额已发给{final['班组']}（{final['受理号']}，{final['路段']}）"
    elif len(contenders) > 1:
        names = "、".join(f"{c['申请班组']}（{c['受理号']}）" for c in contenders)
        conclusion = (
            f"{names}同时具备资格，但只有一个名额；先完成派车的一方占用，"
            "另一方只能等待"
        )
    elif contenders:
        conclusion = (
            f"名额可发给{contenders[0]['申请班组']}（{contenders[0]['受理号']}），"
            f"路段：{'、'.join(contenders[0]['可派车路段'])}"
        )
    else:
        conclusion = "暂无可派车的受理：名额尚未派出，仅可派往仍有依据的路段"
    waiting = []
    for item in reviewed:
        if final and final["受理号"] == item["受理号"]:
            waiting.append({
                "受理号": item["受理号"],
                "申请班组": item["申请班组"],
                "判定": "已拿到现场名额",
                "等待原因": "",
            })
        elif final:
            waiting.append({
                "受理号": item["受理号"],
                "申请班组": item["申请班组"],
                "判定": "因另一笔已派而等待",
                "等待原因": item["等待原因"] or f"名额已由{final['班组']}占用",
            })
        elif item["可派车"]:
            waiting.append({
                "受理号": item["受理号"],
                "申请班组": item["申请班组"],
                "判定": "尚有资格，等待先落地（另一张受理仍有资格）",
                "等待原因": "名额未决出，另一张受理同样具备资格",
            })
        else:
            waiting.append({
                "受理号": item["受理号"],
                "申请班组": item["申请班组"],
                "判定": "等待",
                "等待原因": item["等待原因"],
            })
    return {
        "预警编号": warning_no,
        "预警等级": warning.get("预警等级"),
        "有效路段": evidence["有效路段"],
        "撤回路段": evidence["失效路段"],
        "未证实路段": evidence["未证实路段"],
        "受理核算": reviewed,
        "最终派车": final,
        "唯一名额": 1,
        "名额归属": final["班组"] if final else "待定",
        "各方判定": waiting,
        "结论": conclusion,
    }


def register_correction(*, displacement: dict[str, Any], warning_no: str) -> dict[str, Any]:
    """在位移服务的事务里登记纠正记录（调用方负责 store.edit 事务）。"""
    rows = store.rows("displacement_correction")
    sequence = max((int(row.get("id", 0)) for row in rows), default=0) + 1
    affected = str(displacement.get("监测段落") or "全段")
    record = {
        "id": sequence,
        "status": "待核验",
        "pending": True,
        "abnormal": False,
        "纠正单号": f"DC-{warning_no}-{sequence:02d}",
        "关联位移编号": displacement.get("关联设备", ""),
        "关联数据ID": displacement.get("id"),
        "关联预警": warning_no,
        "原位移状态": displacement.get("原状态") or "",
        "纠正后状态": displacement.get("status", ""),
        "纠正动作": displacement.get("纠正动作", ""),
        "纠正人": displacement.get("纠正人", ""),
        "纠正时间": displacement.get("纠正时间", ""),
        "影响路段": affected,
        "影响来源": [f"位移监测 {displacement.get('关联设备', '')}（{affected}）"],
        "处置结论": f"{affected}位移依据撤回，其余依据不受影响",
        "核实人": "",
    }
    rows.append(record)
    return record


def register_dispatch(
    *,
    acceptance: dict[str, Any],
    warning: dict[str, Any],
    segments: list[str],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    """登记派工单；调用方在同一事务里已经确认没有其他已派车受理。"""
    rows = store.rows("dispatch_order")
    sequence = max((int(row.get("id", 0)) for row in rows), default=0) + 1
    warning_no = str(warning.get("预警编号", ""))
    record = {
        "id": sequence,
        "status": "已派出",
        "pending": False,
        "abnormal": False,
        "派工单号": f"DO-{warning_no}-{sequence:02d}",
        "受理号": acceptance.get("受理号"),
        "申请班组": acceptance.get("申请班组"),
        "关联预警": warning_no,
        "派车路段": "、".join(segments),
        "路段依据": {
            seg: [
                f"{item['来源类型']} {item['来源编号']}"
                for item in evidence["依据"]
                if item["监测段落"] == seg and item["状态"] == "有效"
            ]
            for seg in segments
        },
        "撤回路段": "、".join(evidence["失效路段"]),
        "派出时间": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "备注说明": (
            f"依据{dict.fromkeys(evidence['有效路段'])}核定，"
            f"撤回范围不授权派车"
        ),
    }
    rows.append(record)
    return record
