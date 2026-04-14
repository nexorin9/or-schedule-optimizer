"""
手术排班表数据读取适配层
支持从 CSV/JSON 格式读取手术排班表和资源台账数据。
"""

import csv
import json
import yaml
from dataclasses import dataclass, field
from datetime import datetime, time
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

from .models import (
    Surgery, OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, ScheduleResult, DashboardOutput
)


@dataclass
class HistoricalSchedule:
    """历史排程记录"""
    date: str                           # 日期 (YYYY-MM-DD)
    surgery_id: str
    room_id: str
    start_time: datetime
    end_time: datetime
    assigned_nurse_ids: List[str] = field(default_factory=list)
    assigned_anesthesiologist_id: Optional[str] = None
    assigned_instrument_ids: List[str] = field(default_factory=list)
    planned_duration: int = 0          # 计划时长（分钟）
    actual_duration: int = 0            # 实际时长（分钟）
    delay_minutes: int = 0              # 延误分钟数
    notes: Optional[str] = None         # 备注


@dataclass
class HistoricalComparisonReport:
    """历史对比报告"""
    current_date: str
    historical_date: str
    total_surgeries: int = 0
    room_utilization_change: dict = field(default_factory=dict)
    # {room_id: {"current": float, "historical": float, "change": float}}
    avg_turnaround_change: float = 0.0
    total_delay_change: int = 0
    surgeries_earlier: int = 0
    surgeries_later: int = 0
    surgeries_same: int = 0
    findings: List[str] = field(default_factory=list)


@dataclass
class TimeWindowConfig:
    """手术时段配置"""
    default_start: time = time(8, 0)
    default_end: time = time(18, 0)
    max_workday_minutes: int = 600
    lunch_break_start: time = time(12, 0)
    lunch_break_duration: int = 60
    consider_lunch_break: bool = False


@dataclass
class ResourceLimitsConfig:
    """资源上限配置"""
    max_instruments_per_room: int = 3
    max_nurses_per_surgery: int = 4
    max_anesthesiologists_per_surgery: int = 2
    nurse_max_continuous_minutes: int = 240
    anesthesiologist_max_continuous_minutes: int = 180
    nurse_min_rest_minutes: int = 30
    anesthesiologist_min_rest_minutes: int = 20
    default_sterilization_duration: int = 30
    default_transport_time: int = 10


@dataclass
class SolverConfigData:
    """求解器参数配置"""
    time_limit_seconds: int = 120
    num_workers: int = 4
    log_search: bool = False
    enumerate_all_solutions: bool = False


@dataclass
class OptimizationWeightsData:
    """多目标优化权重配置"""
    makespan_weight: float = 1.0
    utilization_weight: float = 0.5
    overtime_weight: float = 1.0
    priority_weight: float = 1.0
    stability_weight: float = 0.3


@dataclass
class UtilizationTargetsData:
    """资源利用率目标"""
    operating_room: float = 0.85
    nurse: float = 0.75
    anesthesiologist: float = 0.80
    instrument: float = 0.70


@dataclass
class OvertimeToleranceData:
    """加班时间容忍配置"""
    max_overtime_minutes: int = 60
    warning_overtime_minutes: int = 30


@dataclass
class ParetoData:
    """Pareto前沿求解配置"""
    enabled: bool = False
    max_solutions: int = 10
    objective_weights: List[Dict[str, float]] = field(default_factory=list)


@dataclass
class AppConfig:
    """完整应用配置"""
    time_window: TimeWindowConfig = field(default_factory=TimeWindowConfig)
    resource_limits: ResourceLimitsConfig = field(default_factory=ResourceLimitsConfig)
    solver_params: SolverConfigData = field(default_factory=SolverConfigData)
    optimization_weights: OptimizationWeightsData = field(default_factory=OptimizationWeightsData)
    utilization_targets: UtilizationTargetsData = field(default_factory=UtilizationTargetsData)
    overtime_tolerance: OvertimeToleranceData = field(default_factory=OvertimeToleranceData)
    pareto: ParetoData = field(default_factory=ParetoData)


def load_surgeries_from_csv(file_path: str) -> List[Surgery]:
    """
    从 CSV 文件加载手术列表。

    CSV 格式要求：
        id, patient_id, procedure_name, estimated_duration,
        required_instruments, required_nurses, required_anesthesiologist_id,
        priority, preferred_room_id, emergency, early_start, late_start

    参数:
        file_path: CSV 文件路径

    返回:
        Surgery 对象列表
    """
    surgeries = []
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"CSV 文件不存在: {file_path}")

    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # 解析 required_instruments（逗号分隔的 ID 列表）
            required_instruments = []
            if row.get('required_instruments', '').strip():
                required_instruments = [
                    i.strip() for i in row['required_instruments'].split(',')
                    if i.strip()
                ]

            # 解析时间字段
            early_start = None
            if row.get('early_start', '').strip():
                early_start = _parse_time(row['early_start'])

            late_start = None
            if row.get('late_start', '').strip():
                late_start = _parse_time(row['late_start'])

            surgery = Surgery(
                id=row['id'].strip(),
                patient_id=row['patient_id'].strip(),
                procedure_name=row['procedure_name'].strip(),
                estimated_duration=int(row['estimated_duration']),
                required_instruments=required_instruments,
                required_nurses=int(row.get('required_nurses', '1') or 1),
                required_anesthesiologist_id=row.get('required_anesthesiologist_id', '').strip() or None,
                priority=int(row.get('priority', '5') or 5),
                preferred_room_id=row.get('preferred_room_id', '').strip() or None,
                emergency=row.get('emergency', '').strip().lower() in ('true', '1', 'yes', '是'),
                early_start=early_start,
                late_start=late_start,
            )
            surgeries.append(surgery)

    return surgeries


def load_surgeries_from_json(file_path: str) -> List[Surgery]:
    """
    从 JSON 文件加载手术列表。

    JSON 格式:
        [
            {
                "id": "SUR001",
                "patient_id": "P001",
                "procedure_name": "腹腔镜胆囊切除术",
                "estimated_duration": 90,
                "required_instruments": ["INS001", "INS002"],
                "required_nurses": 2,
                "required_anesthesiologist_id": "ANE001",
                "priority": 3,
                "preferred_room_id": "OR1",
                "emergency": false,
                "early_start": "08:00",
                "late_start": "17:00"
            },
            ...
        ]

    参数:
        file_path: JSON 文件路径

    返回:
        Surgery 对象列表
    """
    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"JSON 文件不存在: {file_path}")

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError("JSON 根节点必须是数组")

    surgeries = []
    for item in data:
        # 解析时间字段
        early_start = None
        if item.get('early_start'):
            early_start = _parse_time(item['early_start'])

        late_start = None
        if item.get('late_start'):
            late_start = _parse_time(item['late_start'])

        surgery = Surgery(
            id=item['id'],
            patient_id=item['patient_id'],
            procedure_name=item['procedure_name'],
            estimated_duration=item['estimated_duration'],
            required_instruments=item.get('required_instruments', []),
            required_nurses=item.get('required_nurses', 1),
            required_anesthesiologist_id=item.get('required_anesthesiologist_id'),
            priority=item.get('priority', 5),
            preferred_room_id=item.get('preferred_room_id'),
            emergency=item.get('emergency', False),
            early_start=early_start,
            late_start=late_start,
        )
        surgeries.append(surgery)

    return surgeries


def load_resource_pool(
    nurse_file: Optional[str] = None,
    anesthesiologist_file: Optional[str] = None,
    instrument_file: Optional[str] = None,
    operating_room_file: Optional[str] = None
) -> Tuple[List[Nurse], List[Anesthesiologist], List[InstrumentSet], List[OperatingRoom]]:
    """
    加载资源台账（护士、麻醉师、器械包、手术室）。

    参数:
        nurse_file: 护士台账 JSON 文件路径
        anesthesiologist_file: 麻醉师台账 JSON 文件路径
        instrument_file: 器械包台账 JSON 文件路径
        operating_room_file: 手术室台账 JSON 文件路径

    返回:
        (nurses, anesthesiologists, instruments, operating_rooms) 元组
    """
    nurses = []
    anesthesiologists = []
    instruments = []
    operating_rooms = []

    # 加载护士
    if nurse_file:
        nurses = _load_nurses_from_json(nurse_file)

    # 加载麻醉师
    if anesthesiologist_file:
        anesthesiologists = _load_anesthesiologists_from_json(anesthesiologist_file)

    # 加载器械包
    if instrument_file:
        instruments = _load_instruments_from_json(instrument_file)

    # 加载手术室
    if operating_room_file:
        operating_rooms = _load_operating_rooms_from_json(operating_room_file)

    return nurses, anesthesiologists, instruments, operating_rooms


def _load_nurses_from_json(file_path: str) -> List[Nurse]:
    """从 JSON 加载护士台账"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    nurses = []
    for item in data:
        nurse = Nurse(
            id=item['id'],
            name=item['name'],
            specialty=item.get('specialty'),
            working_hours_start=_parse_time(item.get('working_hours_start', '08:00')),
            working_hours_end=_parse_time(item.get('working_hours_end', '18:00')),
            max_continuous_hours=float(item.get('max_continuous_hours', 4.0)),
            rest_interval_minutes=int(item.get('rest_interval_minutes', 30)),
            preference_score=int(item.get('preference_score', 0)),
            is_active=item.get('is_active', True),
        )
        nurses.append(nurse)
    return nurses


def _load_anesthesiologists_from_json(file_path: str) -> List[Anesthesiologist]:
    """从 JSON 加载麻醉师台账"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    anesthesiologists = []
    for item in data:
        anesthesiologist = Anesthesiologist(
            id=item['id'],
            name=item['name'],
            available_days=item.get('available_days', [0, 1, 2, 3, 4]),
            max_continuous_hours=float(item.get('max_continuous_hours', 3.0)),
            rest_interval_minutes=int(item.get('rest_interval_minutes', 20)),
            is_active=item.get('is_active', True),
        )
        anesthesiologists.append(anesthesiologist)
    return anesthesiologists


def _load_instruments_from_json(file_path: str) -> List[InstrumentSet]:
    """从 JSON 加载器械包台账"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    instruments = []
    for item in data:
        instrument = InstrumentSet(
            id=item['id'],
            name=item['name'],
            sterilization_duration=int(item.get('sterilization_duration', 30)),
            transport_time=int(item.get('transport_time', 10)),
            available_count=int(item.get('available_count', 1)),
            is_available=item.get('is_available', True),
        )
        instruments.append(instrument)
    return instruments


def _load_operating_rooms_from_json(file_path: str) -> List[OperatingRoom]:
    """从 JSON 加载手术室台账"""
    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    rooms = []
    for item in data:
        room = OperatingRoom(
            id=item['id'],
            name=item['name'],
            available_start=_parse_time(item.get('available_start', '08:00')),
            available_end=_parse_time(item.get('available_end', '18:00')),
            is_active=item.get('is_active', True),
        )
        rooms.append(room)
    return rooms


def _parse_time(time_str: str) -> time:
    """解析时间字符串为 time 对象"""
    if not time_str:
        return time(8, 0)

    # 支持 HH:MM 或 HH:MM:SS 格式
    parts = time_str.strip().split(':')
    hour = int(parts[0])
    minute = int(parts[1]) if len(parts) > 1 else 0
    second = int(parts[2]) if len(parts) > 2 else 0

    return time(hour, minute, second)


def validate_data_completeness(
    surgeries: List[Surgery],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet],
    operating_rooms: List[OperatingRoom]
) -> Tuple[bool, List[str]]:
    """
    校验数据完整性。

    检查项：
    - 手术 ID 唯一性
    - 手术引用的资源是否存在
    - 护士/麻醉师/器械数量是否满足最低需求
    - 时间窗口是否合法

    参数:
        surgeries: 手术列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        instruments: 器械包列表
        operating_rooms: 手术室列表

    返回:
        (is_valid, error_messages) 元组
    """
    errors = []

    # 1. 检查手术 ID 唯一性
    surgery_ids = [s.id for s in surgeries]
    if len(surgery_ids) != len(set(surgery_ids)):
        duplicate_ids = [sid for sid in surgery_ids if surgery_ids.count(sid) > 1]
        errors.append(f"手术 ID 重复: {set(duplicate_ids)}")

    # 2. 检查手术引用的资源是否存在
    nurse_ids = {n.id for n in nurses}
    anesthesiologist_ids = {a.id for a in anesthesiologists}
    instrument_ids = {i.id for i in instruments}
    room_ids = {r.id for r in operating_rooms}

    for surgery in surgeries:
        # 检查麻醉师
        if surgery.required_anesthesiologist_id:
            if surgery.required_anesthesiologist_id not in anesthesiologist_ids:
                errors.append(
                    f"手术 {surgery.id} 引用的麻醉师 {surgery.required_anesthesiologist_id} 不存在"
                )

        # 检查器械包
        for inst_id in surgery.required_instruments:
            if inst_id not in instrument_ids:
                errors.append(
                    f"手术 {surgery.id} 引用的器械包 {inst_id} 不存在"
                )

        # 检查偏好手术室
        if surgery.preferred_room_id and surgery.preferred_room_id not in room_ids:
            errors.append(
                f"手术 {surgery.id} 偏好的手术室 {surgery.preferred_room_id} 不存在"
            )

    # 3. 检查资源数量是否满足最低需求
    if not operating_rooms:
        errors.append("缺少手术室配置")

    if not nurses:
        errors.append("缺少护士配置")

    if not instruments:
        errors.append("缺少器械包配置")

    # 4. 检查时间窗口合法性
    for surgery in surgeries:
        if surgery.early_start and surgery.late_start:
            if surgery.early_start > surgery.late_start:
                errors.append(
                    f"手术 {surgery.id} 的最早开始时间 {surgery.early_start} "
                    f"晚于最晚开始时间 {surgery.late_start}"
                )

    # 5. 检查手术时长合理性
    for surgery in surgeries:
        if surgery.estimated_duration <= 0:
            errors.append(f"手术 {surgery.id} 的预估时长必须大于 0")
        if surgery.estimated_duration > 480:  # 超过 8 小时
            errors.append(f"手术 {surgery.id} 的预估时长 {surgery.estimated_duration}min 超过 8 小时，可能数据有误")

    # 6. 检查优先级范围
    for surgery in surgeries:
        if not (1 <= surgery.priority <= 10):
            errors.append(f"手术 {surgery.id} 的优先级 {surgery.priority} 不在 1-10 范围内")

    is_valid = len(errors) == 0
    return is_valid, errors


def get_default_resource_pool() -> Tuple[List[Nurse], List[Anesthesiologist], List[InstrumentSet], List[OperatingRoom]]:
    """
    返回默认资源池（内存中的示例数据）。
    用于快速测试，无需读取文件。
    注意：ID 必须与 data/*.json 文件中的 ID 保持一致
    """
    nurses = [
        Nurse(id="N001", name="张护士", specialty="普外科"),
        Nurse(id="N002", name="李护士", specialty="心脏外科"),
        Nurse(id="N003", name="王护士", specialty="骨科"),
        Nurse(id="N004", name="赵护士", specialty="神经外科"),
        Nurse(id="N005", name="刘护士", specialty="普外科"),
    ]

    anesthesiologists = [
        Anesthesiologist(id="A001", name="赵志刚", available_days=[0, 1, 2, 3, 4]),
        Anesthesiologist(id="A002", name="钱伟民", available_days=[0, 1, 2, 3, 4]),
        Anesthesiologist(id="A003", name="孙建波", available_days=[1, 2, 3, 4, 5]),
    ]

    instruments = [
        InstrumentSet(id="INS001", name="腹腔镜器械包", sterilization_duration=30, transport_time=10, available_count=2),
        InstrumentSet(id="INS002", name="开腹器械包", sterilization_duration=30, transport_time=10, available_count=3),
        InstrumentSet(id="INS003", name="骨科器械包", sterilization_duration=45, transport_time=15, available_count=2),
        InstrumentSet(id="INS004", name="心脏器械包", sterilization_duration=60, transport_time=20, available_count=1),
        InstrumentSet(id="INS005", name="神经外科器械包", sterilization_duration=45, transport_time=15, available_count=1),
        InstrumentSet(id="INS006", name="泌尿外科器械包", sterilization_duration=30, transport_time=10, available_count=2),
        InstrumentSet(id="INS007", name="眼科器械包", sterilization_duration=20, transport_time=5, available_count=3),
        InstrumentSet(id="INS008", name="整形器械包", sterilization_duration=30, transport_time=10, available_count=2),
        InstrumentSet(id="INS009", name="胸外科器械包", sterilization_duration=45, transport_time=15, available_count=1),
        InstrumentSet(id="INS010", name="急诊器械包", sterilization_duration=20, transport_time=5, available_count=3),
    ]

    operating_rooms = [
        OperatingRoom(id="OR001", name="1号手术室"),
        OperatingRoom(id="OR002", name="2号手术室"),
        OperatingRoom(id="OR003", name="3号手术室"),
    ]

    return nurses, anesthesiologists, instruments, operating_rooms


def load_config(config_path: Optional[str] = None) -> AppConfig:
    """
    从YAML文件加载应用配置

    参数:
        config_path: 配置文件路径，如果为None则使用默认路径

    返回:
        AppConfig对象
    """
    if config_path is None:
        # 尝试从默认路径加载
        default_paths = [
            Path(__file__).parent.parent / "config" / "default.yaml",
            Path("config/default.yaml"),
        ]
        for path in default_paths:
            if path.exists():
                config_path = str(path)
                break

    if config_path and Path(config_path).exists():
        with open(config_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
    else:
        # 返回默认配置
        return AppConfig()

    # 解析 time_window 配置
    time_window_data = data.get('time_window', {})
    time_window = TimeWindowConfig(
        default_start=_parse_time(time_window_data.get('default_start', '08:00')),
        default_end=_parse_time(time_window_data.get('default_end', '18:00')),
        max_workday_minutes=int(time_window_data.get('max_workday_minutes', 600)),
        lunch_break_start=_parse_time(time_window_data.get('lunch_break_start', '12:00')),
        lunch_break_duration=int(time_window_data.get('lunch_break_duration', 60)),
        consider_lunch_break=bool(time_window_data.get('consider_lunch_break', False)),
    )

    # 解析 resource_limits 配置
    resource_data = data.get('resource_limits', {})
    resource_limits = ResourceLimitsConfig(
        max_instruments_per_room=int(resource_data.get('max_instruments_per_room', 3)),
        max_nurses_per_surgery=int(resource_data.get('max_nurses_per_surgery', 4)),
        max_anesthesiologists_per_surgery=int(resource_data.get('max_anesthesiologists_per_surgery', 2)),
        nurse_max_continuous_minutes=int(resource_data.get('nurse_max_continuous_minutes', 240)),
        anesthesiologist_max_continuous_minutes=int(resource_data.get('anesthesiologist_max_continuous_minutes', 180)),
        nurse_min_rest_minutes=int(resource_data.get('nurse_min_rest_minutes', 30)),
        anesthesiologist_min_rest_minutes=int(resource_data.get('anesthesiologist_min_rest_minutes', 20)),
        default_sterilization_duration=int(resource_data.get('default_sterilization_duration', 30)),
        default_transport_time=int(resource_data.get('default_transport_time', 10)),
    )

    # 解析 solver_params 配置
    solver_data = data.get('solver_params', {})
    solver_params = SolverConfigData(
        time_limit_seconds=int(solver_data.get('time_limit_seconds', 120)),
        num_workers=int(solver_data.get('num_workers', 4)),
        log_search=bool(solver_data.get('log_search', False)),
        enumerate_all_solutions=bool(solver_data.get('enumerate_all_solutions', False)),
    )

    # 解析 optimization_weights 配置
    opt_weights_data = data.get('optimization_weights', {})
    optimization_weights = OptimizationWeightsData(
        makespan_weight=float(opt_weights_data.get('makespan_weight', 1.0)),
        utilization_weight=float(opt_weights_data.get('utilization_weight', 0.5)),
        overtime_weight=float(opt_weights_data.get('overtime_weight', 1.0)),
        priority_weight=float(opt_weights_data.get('priority_weight', 1.0)),
        stability_weight=float(opt_weights_data.get('stability_weight', 0.3)),
    )

    # 解析 utilization_targets 配置
    util_data = data.get('utilization_targets', {})
    utilization_targets = UtilizationTargetsData(
        operating_room=float(util_data.get('operating_room', 0.85)),
        nurse=float(util_data.get('nurse', 0.75)),
        anesthesiologist=float(util_data.get('anesthesiologist', 0.80)),
        instrument=float(util_data.get('instrument', 0.70)),
    )

    # 解析 overtime_tolerance 配置
    overtime_data = data.get('overtime_tolerance', {})
    overtime_tolerance = OvertimeToleranceData(
        max_overtime_minutes=int(overtime_data.get('max_overtime_minutes', 60)),
        warning_overtime_minutes=int(overtime_data.get('warning_overtime_minutes', 30)),
    )

    # 解析 pareto 配置
    pareto_data = data.get('pareto', {})
    pareto = ParetoData(
        enabled=bool(pareto_data.get('enabled', False)),
        max_solutions=int(pareto_data.get('max_solutions', 10)),
        objective_weights=pareto_data.get('objective_weights', []),
    )

    return AppConfig(
        time_window=time_window,
        resource_limits=resource_limits,
        solver_params=solver_params,
        optimization_weights=optimization_weights,
        utilization_targets=utilization_targets,
        overtime_tolerance=overtime_tolerance,
        pareto=pareto,
    )


def get_default_config() -> AppConfig:
    """
    返回默认配置。
    用于快速测试，无需读取文件。
    """
    return AppConfig()


def load_historical_schedules(file_path: str) -> List[HistoricalSchedule]:
    """
    从 JSON 文件加载历史排程数据。

    JSON 格式:
        [
            {
                "date": "2026-04-10",
                "surgery_id": "SUR001",
                "room_id": "OR1",
                "start_time": "2026-04-10T08:30:00",
                "end_time": "2026-04-10T10:00:00",
                "assigned_nurse_ids": ["N001"],
                "assigned_anesthesiologist_id": "ANE001",
                "assigned_instrument_ids": ["INS001"],
                "planned_duration": 90,
                "actual_duration": 95,
                "delay_minutes": 5,
                "notes": "腹腔镜手术，顺畅"
            },
            ...
        ]

    参数:
        file_path: JSON 文件路径

    返回:
        HistoricalSchedule 对象列表
    """
    from .data_loader import HistoricalSchedule

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"历史排程文件不存在: {file_path}")

    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError("历史排程 JSON 根节点必须是数组")

    schedules = []
    for item in data:
        schedule = HistoricalSchedule(
            date=item.get('date', ''),
            surgery_id=item['surgery_id'],
            room_id=item['room_id'],
            start_time=datetime.fromisoformat(item['start_time']),
            end_time=datetime.fromisoformat(item['end_time']),
            assigned_nurse_ids=item.get('assigned_nurse_ids', []),
            assigned_anesthesiologist_id=item.get('assigned_anesthesiologist_id'),
            assigned_instrument_ids=item.get('assigned_instrument_ids', []),
            planned_duration=item.get('planned_duration', 0),
            actual_duration=item.get('actual_duration', 0),
            delay_minutes=item.get('delay_minutes', 0),
            notes=item.get('notes'),
        )
        schedules.append(schedule)

    return schedules


def load_historical_schedules_from_dir(dir_path: str) -> Dict[str, List[HistoricalSchedule]]:
    """
    从目录加载多天的历史排程数据。

    目录结构:
        dir_path/
            2026-04-10.json
            2026-04-11.json
            ...

    参数:
        dir_path: 目录路径

    返回:
        Dict: {date: [HistoricalSchedule, ...]}
    """
    path = Path(dir_path)

    if not path.exists() or not path.is_dir():
        raise FileNotFoundError(f"历史排程目录不存在或不是目录: {dir_path}")

    result = {}
    for json_file in sorted(path.glob("*.json")):
        date_str = json_file.stem  # 文件名不含扩展名作为日期
        schedules = load_historical_schedules(str(json_file))
        result[date_str] = schedules

    return result


def get_default_historical_schedules() -> List[HistoricalSchedule]:
    """
    返回默认的历史排程数据（内存中的示例数据）。
    用于快速测试，无需读取文件。
    """
    base_date = "2026-04-10"

    schedules = [
        HistoricalSchedule(
            date=base_date,
            surgery_id="SUR001",
            room_id="OR1",
            start_time=datetime.fromisoformat(f"{base_date}T08:30:00"),
            end_time=datetime.fromisoformat(f"{base_date}T10:00:00"),
            assigned_nurse_ids=["N001"],
            assigned_anesthesiologist_id="ANE001",
            assigned_instrument_ids=["INS001"],
            planned_duration=90,
            actual_duration=95,
            delay_minutes=5,
        ),
        HistoricalSchedule(
            date=base_date,
            surgery_id="SUR002",
            room_id="OR1",
            start_time=datetime.fromisoformat(f"{base_date}T10:30:00"),
            end_time=datetime.fromisoformat(f"{base_date}T12:00:00"),
            assigned_nurse_ids=["N002"],
            assigned_anesthesiologist_id="ANE002",
            assigned_instrument_ids=["INS002"],
            planned_duration=90,
            actual_duration=85,
            delay_minutes=-5,
        ),
        HistoricalSchedule(
            date=base_date,
            surgery_id="SUR003",
            room_id="OR2",
            start_time=datetime.fromisoformat(f"{base_date}T08:00:00"),
            end_time=datetime.fromisoformat(f"{base_date}T09:30:00"),
            assigned_nurse_ids=["N003"],
            assigned_anesthesiologist_id="ANE001",
            assigned_instrument_ids=["INS003"],
            planned_duration=90,
            actual_duration=90,
            delay_minutes=0,
        ),
        HistoricalSchedule(
            date=base_date,
            surgery_id="SUR004",
            room_id="OR2",
            start_time=datetime.fromisoformat(f"{base_date}T10:00:00"),
            end_time=datetime.fromisoformat(f"{base_date}T11:00:00"),
            assigned_nurse_ids=["N003"],
            assigned_anesthesiologist_id="ANE002",
            assigned_instrument_ids=["INS004"],
            planned_duration=60,
            actual_duration=65,
            delay_minutes=5,
        ),
        HistoricalSchedule(
            date=base_date,
            surgery_id="SUR005",
            room_id="OR3",
            start_time=datetime.fromisoformat(f"{base_date}T08:00:00"),
            end_time=datetime.fromisoformat(f"{base_date}T09:00:00"),
            assigned_nurse_ids=["N004"],
            assigned_anesthesiologist_id="ANE003",
            assigned_instrument_ids=["INS005"],
            planned_duration=60,
            actual_duration=60,
            delay_minutes=0,
        ),
    ]

    return schedules
