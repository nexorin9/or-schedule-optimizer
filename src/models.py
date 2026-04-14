"""
手术室资源数据模型
定义手术室排程优化系统中的核心实体：手术室、器械包、护士、麻醉师、手术记录。
"""

from dataclasses import dataclass, field
from typing import List, Optional
from datetime import datetime, time


@dataclass
class OperatingRoom:
    """手术室"""
    id: str
    name: str
    available_start: time = field(default_factory=lambda: time(8, 0))  # 默认8:00开始
    available_end: time = field(default_factory=lambda: time(18, 0))   # 默认18:00结束
    is_active: bool = True

    def __repr__(self):
        return f"OperatingRoom(id={self.id}, name={self.name})"


@dataclass
class InstrumentSet:
    """器械包（消毒包）"""
    id: str
    name: str
    sterilization_duration: int = 30  # 消毒时长（分钟）
    transport_time: int = 10           # 运输时间（分钟）
    available_count: int = 1            # 可用数量
    is_available: bool = True           # 当前是否可用

    def cooldown_minutes(self) -> int:
        """消毒包冷却总时长（消毒+运输）"""
        return self.sterilization_duration + self.transport_time

    def __repr__(self):
        return f"InstrumentSet(id={self.id}, name={self.name}, count={self.available_count})"


@dataclass
class Nurse:
    """护士"""
    id: str
    name: str
    specialty: Optional[str] = None      # 专业特长（如：心脏外科、普外科）
    working_hours_start: time = field(default_factory=lambda: time(8, 0))
    working_hours_end: time = field(default_factory=lambda: time(18, 0))
    max_continuous_hours: float = 4.0   # 最大连续工作时长（小时）
    rest_interval_minutes: int = 30     # 间隔休息时长（分钟）
    preference_score: int = 0           # 手术室偏好得分（越低越稳定）
    is_active: bool = True

    def __repr__(self):
        return f"Nurse(id={self.id}, name={self.name}, specialty={self.specialty})"


@dataclass
class Anesthesiologist:
    """麻醉师"""
    id: str
    name: str
    available_days: List[int] = field(default_factory=list)  # 可用天（0=周一...6=周日）
    max_continuous_hours: float = 3.0    # 最大连续工作时长（小时）
    rest_interval_minutes: int = 20      # 间隔休息时长（分钟）
    is_active: bool = True

    def __repr__(self):
        return f"Anesthesiologist(id={self.id}, name={self.name})"


@dataclass
class Surgery:
    """手术记录"""
    id: str
    patient_id: str
    procedure_name: str                  # 手术名称
    estimated_duration: int              # 预估时长（分钟）
    required_instruments: List[str] = field(default_factory=list)  # 所需器械包ID列表
    required_nurses: int = 1            # 所需护士人数
    required_anesthesiologist_id: Optional[str] = None
    priority: int = 5                   # 优先级（1=最高，10=最低），默认5
    preferred_room_id: Optional[str] = None  # 偏好手术室
    emergency: bool = False              # 是否急诊
    early_start: Optional[time] = None   # 最早开始时间
    late_start: Optional[time] = None    # 最晚开始时间
    scheduled_start: Optional[datetime] = None  # 实际排程开始时间
    scheduled_end: Optional[datetime] = None    # 实际排程结束时间
    assigned_room_id: Optional[str] = None
    assigned_nurse_ids: List[str] = field(default_factory=list)
    assigned_anesthesiologist_id: Optional[str] = None
    assigned_instrument_ids: List[str] = field(default_factory=list)

    def __repr__(self):
        return (f"Surgery(id={self.id}, procedure={self.procedure_name}, "
                f"duration={self.estimated_duration}min, priority={self.priority})")

    def is_emergency(self) -> bool:
        return self.emergency

    def effective_priority(self) -> int:
        """急诊优先级提升（急诊=最高优先级1）"""
        return 1 if self.emergency else self.priority


@dataclass
class ScheduleResult:
    """排程结果"""
    surgery_id: str
    room_id: str
    start_time: datetime
    end_time: datetime
    assigned_nurse_ids: List[str]
    assigned_anesthesiologist_id: Optional[str]
    assigned_instrument_ids: List[str]
    makespan: int = 0                    # 总完成时间
    is_feasible: bool = True
    violations: List[str] = field(default_factory=list)  # 违反的约束清单
    # 实际执行时间（可选，用于实际vs计划对比）
    actual_start_time: Optional[datetime] = None
    actual_end_time: Optional[datetime] = None

    def has_actual_times(self) -> bool:
        """检查是否有实际执行时间记录"""
        return self.actual_start_time is not None and self.actual_end_time is not None

    def get_deviation_minutes(self) -> Optional[int]:
        """
        计算时间偏差（分钟）
        正数表示延误，负数表示提前
        只有在有实际时间时才计算
        """
        if not self.has_actual_times():
            return None
        # 比较开始时间的偏差
        planned_start = self.start_time
        actual_start = self.actual_start_time
        if planned_start and actual_start:
            delta = actual_start - planned_start
            return int(delta.total_seconds() / 60)
        return None

    def __repr__(self):
        return (f"ScheduleResult(surgery={self.surgery_id}, room={self.room_id}, "
                f"start={self.start_time.strftime('%H:%M') if self.start_time else 'N/A'})")


@dataclass
class DashboardOutput:
    """护士站大屏输出"""
    timestamp: datetime
    operating_rooms: List[dict] = field(default_factory=list)
    # 每间手术室状态：{room_id, room_name, status: running/waiting/completed, current_surgery, next_surgery}
    upcoming_surgeries: List[dict] = field(default_factory=list)
    # 即将开始的手术列表
    resource_alerts: List[dict] = field(default_factory=list)
    # 资源预警：{type, message, severity: warning/error}
    summary: dict = field(default_factory=dict)
    # 摘要：{total_surgeries, completed, in_progress, waiting, avg_turnaround_min}

    def __repr__(self):
        return f"DashboardOutput(rooms={len(self.operating_rooms)}, alerts={len(self.resource_alerts)})"
