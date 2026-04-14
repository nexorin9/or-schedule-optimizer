"""
手术排程冲突检测与预警模块
检测排程结果中的资源冲突、时间窗口违规、优先级违规等问题。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime, time, timedelta

from .models import (
    Surgery, OperatingRoom, Nurse,
    Anesthesiologist, InstrumentSet, ScheduleResult
)


@dataclass
class Conflict:
    """冲突记录"""
    conflict_type: str          # resource_conflict / time_window_violation / priority_violation
    severity: str               # warning / error
    surgery_id: str
    message: str
    details: Dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "conflict_type": self.conflict_type,
            "severity": self.severity,
            "surgery_id": self.surgery_id,
            "message": self.message,
            "details": self.details
        }


@dataclass
class ConflictReport:
    """冲突检测报告"""
    timestamp: datetime
    total_conflicts: int = 0
    error_count: int = 0
    warning_count: int = 0
    conflicts: List[Conflict] = field(default_factory=list)

    def add_conflict(self, conflict: Conflict):
        self.conflicts.append(conflict)
        self.total_conflicts += 1
        if conflict.severity == "error":
            self.error_count += 1
        else:
            self.warning_count += 1

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "total_conflicts": self.total_conflicts,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "conflicts": [c.to_dict() for c in self.conflicts]
        }

    def has_critical_errors(self) -> bool:
        """是否存在关键错误（error 级别）"""
        return self.error_count > 0

    def get_conflict_summary(self) -> str:
        """生成冲突摘要文本"""
        lines = []
        lines.append(f"冲突检测报告 ({self.timestamp.strftime('%Y-%m-%d %H:%M:%S')})")
        lines.append(f"总计: {self.total_conflicts} 个冲突 ({self.error_count} 错误, {self.warning_count} 警告)")
        lines.append("")
        for conflict in self.conflicts:
            severity_icon = "❌" if conflict.severity == "error" else "⚠️"
            lines.append(f"{severity_icon} [{conflict.conflict_type}] {conflict.message}")
        return "\n".join(lines)


class ConflictDetector:
    """
    手术排程冲突检测器

    检测三类冲突：
    1. 资源冲突（resource_conflict）：护士、麻醉师、器械包被重复分配
    2. 时间窗口违规（time_window_violation）：手术安排在允许时间范围外
    3. 优先级违规（priority_violation）：高优先级手术安排过于靠后
    """

    def __init__(
        self,
        surgeries: List[Surgery],
        operating_rooms: List[OperatingRoom],
        nurses: List[Nurse],
        anesthesiologists: List[Anesthesiologist],
        instruments: List[InstrumentSet],
        results: List[ScheduleResult]
    ):
        self.surgeries = {s.id: s for s in surgeries}
        self.operating_rooms = {r.id: r for r in operating_rooms}
        self.nurses = {n.id: n for n in nurses}
        self.anesthesiologists = {a.id: a for a in anesthesiologists}
        self.instruments = {i.id: i for i in instruments}
        self.results = results
        self.report: Optional[ConflictReport] = None

    def detect_all(self) -> ConflictReport:
        """
        执行所有冲突检测

        返回:
            ConflictReport 冲突报告
        """
        self.report = ConflictReport(timestamp=datetime.now())

        self.detect_resource_conflicts()
        self.detect_time_window_violations()
        self.detect_priority_violations()
        self.detect_operating_room_overlap()

        return self.report

    def detect_resource_conflicts(self) -> List[Conflict]:
        """
        检测资源冲突（资源被同时分配给多台手术）

        返回:
            Conflict 列表
        """
        conflicts = []

        # 构建资源使用时间表
        # key: resource_id, value: list of (surgery_id, start_time, end_time)
        nurse_usage: Dict[str, List[Tuple[str, datetime, datetime]]] = {}
        anes_usage: Dict[str, List[Tuple[str, datetime, datetime]]] = {}
        instrument_usage: Dict[str, List[Tuple[str, datetime, datetime]]] = {}

        for result in self.results:
            # 护士冲突
            for nurse_id in result.assigned_nurse_ids:
                if nurse_id not in nurse_usage:
                    nurse_usage[nurse_id] = []
                nurse_usage[nurse_id].append(
                    (result.surgery_id, result.start_time, result.end_time)
                )

            # 麻醉师冲突
            if result.assigned_anesthesiologist_id:
                anes_id = result.assigned_anesthesiologist_id
                if anes_id not in anes_usage:
                    anes_usage[anes_id] = []
                anes_usage[anes_id].append(
                    (result.surgery_id, result.start_time, result.end_time)
                )

            # 器械冲突
            for instrument_id in result.assigned_instrument_ids:
                if instrument_id not in instrument_usage:
                    instrument_usage[instrument_id] = []
                instrument_usage[instrument_id].append(
                    (result.surgery_id, result.start_time, result.end_time)
                )

        # 检测护士时间重叠
        for nurse_id, usages in nurse_usage.items():
            conflicts.extend(self._check_time_overlap(
                nurse_id, usages, "nurse", self.nurses.get(nurse_id)
            ))

        # 检测麻醉师时间重叠
        for anes_id, usages in anes_usage.items():
            conflicts.extend(self._check_time_overlap(
                anes_id, usages, "anesthesiologist", self.anesthesiologists.get(anes_id)
            ))

        # 检测器械时间重叠
        for instrument_id, usages in instrument_usage.items():
            conflicts.extend(self._check_time_overlap(
                instrument_id, usages, "instrument", self.instruments.get(instrument_id)
            ))

        for c in conflicts:
            self.report.add_conflict(c)

        return conflicts

    def _check_time_overlap(
        self,
        resource_id: str,
        usages: List[Tuple[str, datetime, datetime]],
        resource_type: str,
        resource_obj: Optional[object]
    ) -> List[Conflict]:
        """
        检测时间重叠冲突

        参数:
            resource_id: 资源ID
            usages: 使用记录列表 [(surgery_id, start, end), ...]
            resource_type: 资源类型 (nurse/anesthesiologist/instrument)
            resource_obj: 资源对象（用于获取名称）

        返回:
            Conflict 列表
        """
        conflicts = []
        resource_name = getattr(resource_obj, 'name', resource_id) if resource_obj else resource_id

        # 按开始时间排序
        sorted_usages = sorted(usages, key=lambda x: x[1])

        for i in range(len(sorted_usages)):
            for j in range(i + 1, len(sorted_usages)):
                surgery_i, start_i, end_i = sorted_usages[i]
                surgery_j, start_j, end_j = sorted_usages[j]

                # 检查时间重叠（考虑边界：结束时间 == 开始时间不算重叠）
                if start_i < end_j and start_j < end_i:
                    # 发现重叠
                    overlap_start = max(start_i, start_j)
                    overlap_end = min(end_i, end_j)
                    overlap_minutes = int((overlap_end - overlap_start).total_seconds() / 60)

                    conflict = Conflict(
                        conflict_type="resource_conflict",
                        severity="error",
                        surgery_id=f"{surgery_i},{surgery_j}",
                        message=(
                            f"{resource_type.capitalize()} {resource_name} "
                            f"时间冲突: 手术 {surgery_i} 和 {surgery_j} 时间重叠 {overlap_minutes} 分钟"
                        ),
                        details={
                            "resource_id": resource_id,
                            "resource_type": resource_type,
                            "resource_name": resource_name,
                            "surgery_1": surgery_i,
                            "surgery_1_start": start_i.isoformat(),
                            "surgery_1_end": end_i.isoformat(),
                            "surgery_2": surgery_j,
                            "surgery_2_start": start_j.isoformat(),
                            "surgery_2_end": end_j.isoformat(),
                            "overlap_minutes": overlap_minutes
                        }
                    )
                    conflicts.append(conflict)

        return conflicts

    def detect_time_window_violations(self) -> List[Conflict]:
        """
        检测时间窗口违规（手术安排在允许时间范围外）

        返回:
            Conflict 列表
        """
        conflicts = []

        for result in self.results:
            surgery = self.surgeries.get(result.surgery_id)
            if not surgery:
                continue

            room = self.operating_rooms.get(result.room_id)
            if not room:
                continue

            start_time = result.start_time.time()
            start_minutes = start_time.hour * 60 + start_time.minute
            end_time = result.end_time.time()
            end_minutes = end_time.hour * 60 + end_time.minute

            # 检查手术室可用时间
            room_start = room.available_start.hour * 60 + room.available_start.minute
            room_end = room.available_end.hour * 60 + room.available_end.minute

            if start_minutes < room_start:
                conflict = Conflict(
                    conflict_type="time_window_violation",
                    severity="error",
                    surgery_id=result.surgery_id,
                    message=(
                        f"手术 {surgery.procedure_name} 开始时间 {start_time} "
                        f"早于手术室 {room.name} 开门时间 {room.available_start}"
                    ),
                    details={
                        "room_id": room.id,
                        "room_name": room.name,
                        "scheduled_start": start_time.isoformat(),
                        "room_available_start": room.available_start.isoformat()
                    }
                )
                conflicts.append(conflict)

            if end_minutes > room_end:
                conflict = Conflict(
                    conflict_type="time_window_violation",
                    severity="error",
                    surgery_id=result.surgery_id,
                    message=(
                        f"手术 {surgery.procedure_name} 结束时间 {end_time} "
                        f"晚于手术室 {room.name} 关门时间 {room.available_end}"
                    ),
                    details={
                        "room_id": room.id,
                        "room_name": room.name,
                        "scheduled_end": end_time.isoformat(),
                        "room_available_end": room.available_end.isoformat()
                    }
                )
                conflicts.append(conflict)

            # 检查手术自身的时间窗口约束
            if surgery.early_start:
                early_minutes = surgery.early_start.hour * 60 + surgery.early_start.minute
                if start_minutes < early_minutes:
                    conflict = Conflict(
                        conflict_type="time_window_violation",
                        severity="warning",
                        surgery_id=result.surgery_id,
                        message=(
                            f"手术 {surgery.procedure_name} 开始时间 {start_time} "
                            f"早于要求的最早开始时间 {surgery.early_start}"
                        ),
                        details={
                            "scheduled_start": start_time.isoformat(),
                            "early_start_required": surgery.early_start.isoformat()
                        }
                    )
                    conflicts.append(conflict)

            if surgery.late_start:
                late_minutes = surgery.late_start.hour * 60 + surgery.late_start.minute
                if start_minutes > late_minutes:
                    conflict = Conflict(
                        conflict_type="time_window_violation",
                        severity="error",
                        surgery_id=result.surgery_id,
                        message=(
                            f"手术 {surgery.procedure_name} 开始时间 {start_time} "
                            f"晚于要求的最晚开始时间 {surgery.late_start}"
                        ),
                        details={
                            "scheduled_start": start_time.isoformat(),
                            "late_start_allowed": surgery.late_start.isoformat()
                        }
                    )
                    conflicts.append(conflict)

        for c in conflicts:
            self.report.add_conflict(c)

        return conflicts

    def detect_priority_violations(self) -> List[Conflict]:
        """
        检测优先级违规（高优先级手术安排过于靠后）

        规则：优先级 1-3 的手术如果排在下午（14:00之后），则警告

        返回:
            Conflict 列表
        """
        conflicts = []

        for result in self.results:
            surgery = self.surgeries.get(result.surgery_id)
            if not surgery:
                continue

            priority = surgery.effective_priority()
            start_time = result.start_time.time()
            start_minutes = start_time.hour * 60 + start_time.minute

            # 优先级 1-2（最高）的手术，如果安排在 14:00 后，给出警告
            if priority <= 2 and start_minutes >= 14 * 60:
                conflict = Conflict(
                    conflict_type="priority_violation",
                    severity="warning",
                    surgery_id=result.surgery_id,
                    message=(
                        f"高优先级手术 {surgery.procedure_name} (优先级={priority}) "
                        f"安排在 {start_time}，建议优先安排"
                    ),
                    details={
                        "priority": priority,
                        "scheduled_start": start_time.isoformat(),
                        "suggestion": "Consider scheduling high-priority surgeries before 14:00"
                    }
                )
                conflicts.append(conflict)

            # 优先级 3 的手术，如果安排在 16:00 后，给出警告
            if priority == 3 and start_minutes >= 16 * 60:
                conflict = Conflict(
                    conflict_type="priority_violation",
                    severity="warning",
                    surgery_id=result.surgery_id,
                    message=(
                        f"较高优先级手术 {surgery.procedure_name} (优先级={priority}) "
                        f"安排在 {start_time}，可能影响急诊响应"
                    ),
                    details={
                        "priority": priority,
                        "scheduled_start": start_time.isoformat()
                    }
                )
                conflicts.append(conflict)

            # 急诊手术如果不在最前面，给出警告
            if surgery.emergency:
                # 找比这个急诊更早开始的非急诊手术数量
                later_non_emergency = 0
                for other_result in self.results:
                    other_surgery = self.surgeries.get(other_result.surgery_id)
                    if other_surgery and not other_surgery.emergency:
                        if other_result.start_time > result.start_time:
                            later_non_emergency += 1

                if later_non_emergency > 0:
                    conflict = Conflict(
                        conflict_type="priority_violation",
                        severity="warning",
                        surgery_id=result.surgery_id,
                        message=(
                            f"急诊手术 {surgery.procedure_name} 之后仍有 "
                            f"{later_non_emergency} 台非急诊手术待执行"
                        ),
                        details={
                            "emergency": True,
                            "scheduled_start": start_time.isoformat(),
                            "later_non_emergency_count": later_non_emergency
                        }
                    )
                    conflicts.append(conflict)

        for c in conflicts:
            self.report.add_conflict(c)

        return conflicts

    def detect_operating_room_overlap(self) -> List[Conflict]:
        """
        检测手术室时间重叠（同一手术室同时进行多台手术）

        返回:
            Conflict 列表
        """
        conflicts = []

        # 按手术室分组
        room_schedules: Dict[str, List[Tuple[str, datetime, datetime]]] = {}
        for result in self.results:
            if result.room_id not in room_schedules:
                room_schedules[result.room_id] = []
            room_schedules[result.room_id].append(
                (result.surgery_id, result.start_time, result.end_time)
            )

        # 检查每个手术室的排程重叠
        for room_id, schedules in room_schedules.items():
            room = self.operating_rooms.get(room_id)
            room_name = room.name if room else room_id

            # 按开始时间排序
            sorted_schedules = sorted(schedules, key=lambda x: x[1])

            for i in range(len(sorted_schedules)):
                for j in range(i + 1, len(sorted_schedules)):
                    surgery_i, start_i, end_i = sorted_schedules[i]
                    surgery_j, start_j, end_j = sorted_schedules[j]

                    # 检查时间重叠
                    if start_i < end_j and start_j < end_i:
                        overlap_start = max(start_i, start_j)
                        overlap_end = min(end_i, end_j)
                        overlap_minutes = int((overlap_end - overlap_start).total_seconds() / 60)

                        conflict = Conflict(
                            conflict_type="resource_conflict",
                            severity="error",
                            surgery_id=f"{surgery_i},{surgery_j}",
                            message=(
                                f"手术室 {room_name} 时间冲突: "
                                f"手术 {surgery_i} 和 {surgery_j} 同时占用 {overlap_minutes} 分钟"
                            ),
                            details={
                                "room_id": room_id,
                                "room_name": room_name,
                                "surgery_1": surgery_i,
                                "surgery_1_start": start_i.isoformat(),
                                "surgery_1_end": end_i.isoformat(),
                                "surgery_2": surgery_j,
                                "surgery_2_start": start_j.isoformat(),
                                "surgery_2_end": end_j.isoformat(),
                                "overlap_minutes": overlap_minutes
                            }
                        )
                        conflicts.append(conflict)

        for c in conflicts:
            self.report.add_conflict(c)

        return conflicts


def detect_conflicts(
    surgeries: List[Surgery],
    operating_rooms: List[OperatingRoom],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet],
    results: List[ScheduleResult]
) -> ConflictReport:
    """
    便捷函数：执行冲突检测

    参数:
        surgeries: 手术列表
        operating_rooms: 手术室列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        instruments: 器械包列表
        results: 排程结果

    返回:
        ConflictReport 冲突报告
    """
    detector = ConflictDetector(
        surgeries=surgeries,
        operating_rooms=operating_rooms,
        nurses=nurses,
        anesthesiologists=anesthesiologists,
        instruments=instruments,
        results=results
    )
    return detector.detect_all()
