"""
护士站大屏 JSON 输出模块
生成护士站大屏所需的状态 JSON，供护士站系统对接。
"""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict, Any, Optional

from .models import (
    Surgery, OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, ScheduleResult, DashboardOutput
)


def generate_dashboard_json(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery],
    operating_rooms: List[OperatingRoom],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet],
    output_path: Optional[str] = None
) -> DashboardOutput:
    """
    生成护士站大屏 JSON 数据。

    参数:
        schedule_results: 排程结果列表
        surgeries: 原始手术列表
        operating_rooms: 手术室列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        instruments: 器械包列表
        output_path: 输出文件路径，默认输出到 data/dashboard_output.json

    返回:
        DashboardOutput 对象
    """
    if output_path is None:
        output_path = Path(__file__).parent.parent / "data" / "dashboard_output.json"
    else:
        output_path = Path(output_path)

    # 确保输出目录存在
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 创建手术 ID -> Surgery 映射
    surgery_map: Dict[str, Surgery] = {s.id: s for s in surgeries}

    # 创建手术室 ID -> OperatingRoom 映射
    room_map: Dict[str, OperatingRoom] = {r.id: r for r in operating_rooms}

    # 当前时间（用于判断手术状态）
    now = datetime.now()
    current_minutes = now.hour * 60 + now.minute

    # 按手术室分组排程结果
    room_schedules: Dict[str, List[ScheduleResult]] = {}
    for room in operating_rooms:
        room_schedules[room.id] = []

    for result in schedule_results:
        if result.room_id in room_schedules:
            room_schedules[result.room_id].append(result)

    # 按开始时间排序
    for room_id in room_schedules:
        room_schedules[room_id].sort(key=lambda x: x.start_time)

    # 构建手术室状态
    operating_room_states = []
    for room in operating_rooms:
        schedules = room_schedules.get(room.id, [])

        # 找到当前手术、下一手术
        current_surgery = None
        next_surgery = None

        for schedule in schedules:
            start_minutes = schedule.start_time.hour * 60 + schedule.start_time.minute
            end_minutes = schedule.end_time.hour * 60 + schedule.end_time.minute

            if start_minutes <= current_minutes < end_minutes:
                # 手术进行中
                current_surgery = schedule
            elif start_minutes > current_minutes and next_surgery is None:
                # 下一台手术
                next_surgery = schedule

        # 确定状态
        if current_surgery:
            status = "running"
        elif next_surgery:
            status = "waiting"
        else:
            status = "completed"

        # 获取手术详情
        current_surgery_info = None
        if current_surgery:
            surgery = surgery_map.get(current_surgery.surgery_id)
            if surgery:
                current_surgery_info = {
                    "surgery_id": current_surgery.surgery_id,
                    "patient_id": current_surgery.patient_id if hasattr(current_surgery, 'patient_id') else surgery.patient_id,
                    "procedure_name": surgery.procedure_name,
                    "start_time": current_surgery.start_time.strftime("%H:%M"),
                    "end_time": current_surgery.end_time.strftime("%H:%M"),
                    "elapsed_minutes": current_minutes - (current_surgery.start_time.hour * 60 + current_surgery.start_time.minute),
                    "remaining_minutes": (current_surgery.end_time.hour * 60 + current_surgery.end_time.minute) - current_minutes,
                    "assigned_nurses": current_surgery.assigned_nurse_ids,
                    "assigned_anesthesiologist": current_surgery.assigned_anesthesiologist_id,
                    "assigned_instruments": current_surgery.assigned_instrument_ids,
                }

        next_surgery_info = None
        if next_surgery:
            surgery = surgery_map.get(next_surgery.surgery_id)
            if surgery:
                next_surgery_info = {
                    "surgery_id": next_surgery.surgery_id,
                    "patient_id": next_surgery.patient_id if hasattr(next_surgery, 'patient_id') else surgery.patient_id,
                    "procedure_name": surgery.procedure_name,
                    "estimated_start_time": next_surgery.start_time.strftime("%H:%M"),
                    "estimated_duration": surgery.estimated_duration,
                    "priority": surgery.effective_priority(),
                    "assigned_nurses": next_surgery.assigned_nurse_ids,
                    "assigned_anesthesiologist": next_surgery.assigned_anesthesiologist_id,
                    "assigned_instruments": next_surgery.assigned_instrument_ids,
                }

        room_state = {
            "room_id": room.id,
            "room_name": room.name,
            "status": status,
            "current_surgery": current_surgery_info,
            "next_surgery": next_surgery_info,
            "scheduled_count": len(schedules),
        }
        operating_room_states.append(room_state)

    # 构建即将开始的手术列表（所有手术室）
    upcoming_surgeries = []
    for room_id, schedules in room_schedules.items():
        for schedule in schedules:
            start_minutes = schedule.start_time.hour * 60 + schedule.start_time.minute
            if start_minutes > current_minutes:
                surgery = surgery_map.get(schedule.surgery_id)
                if surgery:
                    upcoming_surgeries.append({
                        "room_id": room_id,
                        "room_name": room_map.get(room_id, room_map.get(room_id, {})).name if isinstance(room_map.get(room_id), OperatingRoom) else room_id,
                        "surgery_id": schedule.surgery_id,
                        "procedure_name": surgery.procedure_name,
                        "estimated_start_time": schedule.start_time.strftime("%H:%M"),
                        "estimated_duration": surgery.estimated_duration,
                        "priority": surgery.effective_priority(),
                    })

    # 按开始时间排序
    upcoming_surgeries.sort(key=lambda x: x["estimated_start_time"])

    # 资源冲突预警检测
    resource_alerts = _detect_resource_alerts(
        schedule_results, surgeries, nurses, anesthesiologists, instruments
    )

    # 摘要统计
    total_surgeries = len(schedule_results)
    completed_count = sum(1 for r in schedule_results
                          if (r.end_time.hour * 60 + r.end_time.minute) <= current_minutes)
    in_progress_count = sum(1 for r in schedule_results
                             if (r.start_time.hour * 60 + r.start_time.minute) <= current_minutes < (r.end_time.hour * 60 + r.end_time.minute))
    waiting_count = total_surgeries - completed_count - in_progress_count

    # 计算平均连台间隔
    avg_turnaround = _calculate_avg_turnaround(schedule_results, room_schedules)

    summary = {
        "total_surgeries": total_surgeries,
        "completed": completed_count,
        "in_progress": in_progress_count,
        "waiting": waiting_count,
        "avg_turnaround_min": avg_turnaround,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    # 构建 DashboardOutput
    dashboard = DashboardOutput(
        timestamp=datetime.now(),
        operating_rooms=operating_room_states,
        upcoming_surgeries=upcoming_surgeries,
        resource_alerts=resource_alerts,
        summary=summary,
    )

    # 序列化为 JSON
    dashboard_json = _serialize_dashboard(dashboard)

    # 写入文件
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(dashboard_json, f, ensure_ascii=False, indent=2)

    return dashboard


def _detect_resource_alerts(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet]
) -> List[Dict[str, Any]]:
    """
    检测资源冲突预警。

    检测类型：
    - 护士人手不足
    - 器械不足
    - 麻醉师冲突
    - 手术室过载
    """
    alerts = []

    # 创建手术 ID -> Surgery 映射
    surgery_map: Dict[str, Surgery] = {s.id: s for s in surgeries}

    # 当前时间
    now = datetime.now()
    current_minutes = now.hour * 60 + now.minute

    # 检查进行中手术的资源使用情况
    for result in schedule_results:
        start_minutes = result.start_time.hour * 60 + result.start_time.minute
        end_minutes = result.end_time.hour * 60 + result.end_time.minute

        if start_minutes <= current_minutes < end_minutes:
            surgery = surgery_map.get(result.surgery_id)
            if not surgery:
                continue

            # 检查护士数量
            if len(result.assigned_nurse_ids) < surgery.required_nurses:
                alerts.append({
                    "type": "nurse",
                    "severity": "warning",
                    "surgery_id": result.surgery_id,
                    "message": f"手术 {surgery.procedure_name} 护士人手不足（需要{surgery.required_nurses}人，实际{len(result.assigned_nurse_ids)}人）",
                    "room_id": result.room_id,
                })

            # 检查麻醉师
            if surgery.required_anesthesiologist_id and not result.assigned_anesthesiologist_id:
                alerts.append({
                    "type": "anesthesiologist",
                    "severity": "error",
                    "surgery_id": result.surgery_id,
                    "message": f"手术 {surgery.procedure_name} 缺少指定麻醉师 {surgery.required_anesthesiologist_id}",
                    "room_id": result.room_id,
                })

    # 检查器械冲突（同一器械在同一时间段被用于多台手术）
    instrument_usage: Dict[str, List[ScheduleResult]] = {}
    for result in schedule_results:
        for inst_id in result.assigned_instrument_ids:
            if inst_id not in instrument_usage:
                instrument_usage[inst_id] = []
            instrument_usage[inst_id].append(result)

    for inst_id, results in instrument_usage.items():
        # 检查是否有时间重叠
        for i in range(len(results)):
            for j in range(i + 1, len(results)):
                r1, r2 = results[i], results[j]
                # 简化：只检查同手术室的连续手术
                if r1.room_id != r2.room_id:
                    continue

                # 检查时间重叠
                r1_start = r1.start_time.hour * 60 + r1.start_time.minute
                r1_end = r1.end_time.hour * 60 + r1.end_time.minute
                r2_start = r2.start_time.hour * 60 + r2.start_time.minute
                r2_end = r2.end_time.hour * 60 + r2.end_time.minute

                if not (r1_end <= r2_start or r2_end <= r1_start):
                    surgery1 = surgery_map.get(r1.surgery_id)
                    surgery2 = surgery_map.get(r2.surgery_id)
                    inst_name = next((i.name for i in instruments if i.id == inst_id), inst_id)
                    alerts.append({
                        "type": "instrument",
                        "severity": "warning",
                        "instrument_id": inst_id,
                        "instrument_name": inst_name,
                        "message": f"器械 {inst_name} 在 {r1.room_id} 手术室存在时间冲突：{surgery1.procedure_name} 与 {surgery2.procedure_name}",
                        "room_id": r1.room_id,
                    })

    # 检查护士过载（同一护士同时参与多台手术）
    nurse_assignments: Dict[str, List[ScheduleResult]] = {}
    for result in schedule_results:
        for nurse_id in result.assigned_nurse_ids:
            if nurse_id not in nurse_assignments:
                nurse_assignments[nurse_id] = []
            nurse_assignments[nurse_id].append(result)

    for nurse_id, results in nurse_assignments.items():
        for i in range(len(results)):
            for j in range(i + 1, len(results)):
                r1, r2 = results[i], results[j]
                # 检查时间重叠
                r1_start = r1.start_time.hour * 60 + r1.start_time.minute
                r1_end = r1.end_time.hour * 60 + r1.end_time.minute
                r2_start = r2.start_time.hour * 60 + r2.start_time.minute
                r2_end = r2.end_time.hour * 60 + r2.end_time.minute

                if not (r1_end <= r2_start or r2_end <= r1_start):
                    surgery1 = surgery_map.get(r1.surgery_id)
                    surgery2 = surgery_map.get(r2.surgery_id)
                    nurse_name = next((n.name for n in nurses if n.id == nurse_id), nurse_id)
                    alerts.append({
                        "type": "nurse_overload",
                        "severity": "error",
                        "nurse_id": nurse_id,
                        "nurse_name": nurse_name,
                        "message": f"护士 {nurse_name} 在时间上存在冲突：{surgery1.procedure_name} 与 {surgery2.procedure_name}",
                        "room_id": r1.room_id,
                    })

    return alerts


def _calculate_avg_turnaround(
    schedule_results: List[ScheduleResult],
    room_schedules: Dict[str, List[ScheduleResult]]
) -> float:
    """
    计算平均连台间隔时间（分钟）。
    """
    total_turnaround = 0
    count = 0

    for room_id, schedules in room_schedules.items():
        if len(schedules) < 2:
            continue

        for i in range(len(schedules) - 1):
            current_end = schedules[i].end_time.hour * 60 + schedules[i].end_time.minute
            next_start = schedules[i + 1].start_time.hour * 60 + schedules[i + 1].start_time.minute
            turnaround = next_start - current_end
            if turnaround >= 0:
                total_turnaround += turnaround
                count += 1

    if count == 0:
        return 0.0
    return round(total_turnaround / count, 1)


def _serialize_dashboard(dashboard: DashboardOutput) -> Dict[str, Any]:
    """
    将 DashboardOutput 序列化为字典（用于 JSON 序列化）。
    """
    return {
        "timestamp": dashboard.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
        "operating_rooms": dashboard.operating_rooms,
        "upcoming_surgeries": dashboard.upcoming_surgeries,
        "resource_alerts": dashboard.resource_alerts,
        "summary": dashboard.summary,
    }
