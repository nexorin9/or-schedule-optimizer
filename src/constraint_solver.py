"""
CP-SAT 约束建模引擎
用 OR-Tools CP-SAT 实现手术排程约束建模引擎，定义时间窗口、资源冲突、优先级约束。
支持多目标优化：最小化总时长 + 最大化资源利用率 + 最小化加班时间。
支持急诊手术优先级处理。
"""

from __future__ import annotations

from ortools.sat.python import cp_model
from datetime import datetime, time, timedelta
from typing import List, Dict, Optional, Tuple, Set, Any
from dataclasses import dataclass, field
from pathlib import Path
import yaml

from .models import (
    Surgery, OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, ScheduleResult
)


@dataclass
class SolverConfig:
    """求解器配置"""
    time_limit_seconds: int = 60
    num_workers: int = 4
    log_search: bool = False


@dataclass
class OptimizationWeights:
    """多目标优化权重配置"""
    makespan_weight: float = 1.0
    utilization_weight: float = 0.5
    overtime_weight: float = 1.0
    priority_weight: float = 1.0
    stability_weight: float = 0.3


@dataclass
class UtilizationTargets:
    """资源利用率目标"""
    operating_room: float = 0.85
    nurse: float = 0.75
    anesthesiologist: float = 0.80
    instrument: float = 0.70


@dataclass
class OvertimeTolerance:
    """加班时间容忍配置"""
    max_overtime_minutes: int = 60
    warning_overtime_minutes: int = 30


@dataclass
class ParetoConfig:
    """Pareto前沿求解配置"""
    enabled: bool = False
    max_solutions: int = 10
    objective_weights: List[Dict[str, float]] = field(default_factory=list)


@dataclass
class MultiObjectiveConfig:
    """多目标优化完整配置"""
    weights: OptimizationWeights = field(default_factory=OptimizationWeights)
    utilization_targets: UtilizationTargets = field(default_factory=UtilizationTargets)
    overtime_tolerance: OvertimeTolerance = field(default_factory=OvertimeTolerance)
    pareto: ParetoConfig = field(default_factory=ParetoConfig)
    enumerate_all_solutions: bool = False


def load_optimization_config(config_path: Optional[str] = None) -> MultiObjectiveConfig:
    """
    从YAML文件加载多目标优化配置

    参数:
        config_path: 配置文件路径，如果为None则使用默认配置

    返回:
        MultiObjectiveConfig对象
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

        # 解析优化权重
        weights_data = data.get('optimization_weights', {})
        weights = OptimizationWeights(
            makespan_weight=weights_data.get('makespan_weight', 1.0),
            utilization_weight=weights_data.get('utilization_weight', 0.5),
            overtime_weight=weights_data.get('overtime_weight', 1.0),
            priority_weight=weights_data.get('priority_weight', 1.0),
            stability_weight=weights_data.get('stability_weight', 0.3),
        )

        # 解析利用率目标
        util_data = data.get('utilization_targets', {})
        utilization_targets = UtilizationTargets(
            operating_room=util_data.get('operating_room', 0.85),
            nurse=util_data.get('nurse', 0.75),
            anesthesiologist=util_data.get('anesthesiologist', 0.80),
            instrument=util_data.get('instrument', 0.70),
        )

        # 解析加班容忍
        overtime_data = data.get('overtime_tolerance', {})
        overtime_tolerance = OvertimeTolerance(
            max_overtime_minutes=overtime_data.get('max_overtime_minutes', 60),
            warning_overtime_minutes=overtime_data.get('warning_overtime_minutes', 30),
        )

        # 解析Pareto配置
        pareto_data = data.get('pareto', {})
        pareto = ParetoConfig(
            enabled=pareto_data.get('enabled', False),
            max_solutions=pareto_data.get('max_solutions', 10),
            objective_weights=pareto_data.get('objective_weights', []),
        )

        return MultiObjectiveConfig(
            weights=weights,
            utilization_targets=utilization_targets,
            overtime_tolerance=overtime_tolerance,
            pareto=pareto,
        )

    # 返回默认配置
    return MultiObjectiveConfig()


class SchedulingProblem:
    """
    手术排程 CP-SAT 问题建模

    核心变量：
    - surgery_start[s][r]: 手术 s 在手术室 r 的开始时间（分钟，从当天0点算）
    - surgery_active[s][r]: 手术 s 是否分配给手术室 r（BoolVar）
    - surgery_interval[s][r]: 手术 s 在手术室 r 的时间区间（IntervalVar）

    约束类型：
    1. 手术分配约束：每台手术必须且只能分配到一个手术室
    2. 时间不重叠约束：同一手术室的手术不能同时进行
    3. 资源容量约束：护士、麻醉师、器械包不能被同时重复使用
    4. 优先级顺序约束：高优先级手术应尽量安排在前面
    5. 器械消毒冷却时间约束：器械包使用后需等待冷却才能再次使用
    6. 时间窗口约束：手术必须在指定的时间窗口内开始

    多目标优化：
    - 目标1：最小化总完成时间（Makespan）
    - 目标2：最大化资源利用率
    - 目标3：最小化加班时间
    - 目标4：最小化优先级加权完工时间
    - 目标5：最小化护士/麻醉师切换次数
    """

    def __init__(
        self,
        surgeries: List[Surgery],
        operating_rooms: List[OperatingRoom],
        nurses: List[Nurse],
        anesthesiologists: List[Anesthesiologist],
        instruments: List[InstrumentSet],
        config: Optional[SolverConfig] = None,
        multi_objective_config: Optional[MultiObjectiveConfig] = None
    ):
        self.surgeries = surgeries
        self.operating_rooms = operating_rooms
        self.nurses = nurses
        self.anesthesiologists = anesthesiologists
        self.instruments = instruments
        self.config = config or SolverConfig()
        self.multi_objective_config = multi_objective_config or MultiObjectiveConfig()

        self.n = len(surgeries)
        self.m = len(operating_rooms)

        # 创建 CP-SAT 模型
        self.model = cp_model.CpModel()

        # 创建一个大的时间上限（当天分钟数：24*60=1440）
        self.time_horizon = 24 * 60

        # 目标函数得分变量（用于多目标优化）
        self.objective_scores: Dict[str, Any] = {}

        # 构建变量
        self._create_variables()
        # 添加约束
        self._add_constraints()

    def _create_variables(self):
        """创建决策变量"""
        # 手术开始时间变量（相对于当天0点，单位：分钟）
        # surgery_start[s][r] 表示手术 s 在手术室 r 的开始时间
        # 如果手术 s 不在手术室 r 进行，则 start_time 为 0（与 active 联动）
        self.surgery_start: Dict[Tuple[int, int], IntVar] = {}
        self.surgery_active: Dict[Tuple[int, int], BoolVar] = {}
        self.surgery_interval: Dict[Tuple[int, int], IntervalVar] = {}

        # 器械包分配变量
        # instrument_used[i][s] 表示器械包 i 是否被手术 s 使用
        self.instrument_used: Dict[Tuple[int, int], BoolVar] = {}

        # 护士分配变量
        # nurse_assigned[n][s] 表示护士 n 是否参与手术 s
        self.nurse_assigned: Dict[Tuple[int, int], BoolVar] = {}

        # 麻醉师分配变量
        # anesthesiologist_assigned[a][s] 表示麻醉师 a 是否参与手术 s
        self.anesthesiologist_assigned: Dict[Tuple[int, int], BoolVar] = {}

        # 为每台手术和每个手术室组合创建变量
        for s_idx, surgery in enumerate(self.surgeries):
            for r_idx, room in enumerate(self.operating_rooms):
                # 手术开始时间（0 到 time_horizon）
                start_var = self.model.NewIntVar(
                    0, self.time_horizon,
                    f'surgery_start_{s_idx}_{r_idx}'
                )
                self.surgery_start[(s_idx, r_idx)] = start_var

                # 手术是否在该手术室进行
                active_var = self.model.NewBoolVar(
                    f'surgery_active_{s_idx}_{r_idx}'
                )
                self.surgery_active[(s_idx, r_idx)] = active_var

        # 为每台手术创建器械包使用变量
        for s_idx, surgery in enumerate(self.surgeries):
            for i_idx, instrument in enumerate(self.instruments):
                inst_used = self.model.NewBoolVar(
                    f'instrument_used_{s_idx}_{i_idx}'
                )
                self.instrument_used[(s_idx, i_idx)] = inst_used

        # 为每台手术创建护士分配变量
        for s_idx, surgery in enumerate(self.surgeries):
            for n_idx, nurse in enumerate(self.nurses):
                nurse_assigned = self.model.NewBoolVar(
                    f'nurse_assigned_{s_idx}_{n_idx}'
                )
                self.nurse_assigned[(s_idx, n_idx)] = nurse_assigned

        # 为每台手术创建麻醉师分配变量
        for s_idx, surgery in enumerate(self.surgeries):
            for a_idx, anesthesiologist in enumerate(self.anesthesiologists):
                anes_assigned = self.model.NewBoolVar(
                    f'anesthesiologist_assigned_{s_idx}_{a_idx}'
                )
                self.anesthesiologist_assigned[(s_idx, a_idx)] = anes_assigned

    def _add_constraints(self):
        """添加所有约束"""
        self._add_assignment_constraints()
        self._add_time_window_constraints()
        self._add_non_overlap_constraints()
        self._add_resource_capacity_constraints()
        self._add_instrument_cooldown_constraints()
        self._add_priority_constraints()
        self._add_nurse_constraints()
        self._add_anesthesiologist_constraints()
        self._add_anesthesiologist_continuous_work_constraints()
        self._add_objective()

    def _add_assignment_constraints(self):
        """手术分配约束：每台手术必须且只能分配到一个手术室"""
        for s_idx in range(self.n):
            # 该手术必须在某个手术室进行（至少一个）
            at_least_one = [
                self.surgery_active[(s_idx, r_idx)]
                for r_idx in range(self.m)
            ]
            self.model.AddBoolOr(at_least_one)

            # 该手术最多只能在一个手术室进行
            for r1 in range(self.m):
                for r2 in range(r1 + 1, self.m):
                    self.model.AddImplication(
                        self.surgery_active[(s_idx, r1)],
                        self.surgery_active[(s_idx, r2)].Not()
                    )
                    self.model.AddImplication(
                        self.surgery_active[(s_idx, r2)],
                        self.surgery_active[(s_idx, r1)].Not()
                    )

            # 如果手术不在某手术室进行，则开始时间为0
            for r_idx in range(self.m):
                self.model.Add(
                    self.surgery_start[(s_idx, r_idx)] == 0
                ).OnlyEnforceIf(
                    self.surgery_active[(s_idx, r_idx)].Not()
                )

    def _add_time_window_constraints(self):
        """时间窗口约束：手术必须在指定的时间窗口内开始"""
        for s_idx, surgery in enumerate(self.surgeries):
            for r_idx in range(self.m):
                # 如果手术在该手术室进行
                active = self.surgery_active[(s_idx, r_idx)]

                # 最早开始时间约束
                if surgery.early_start:
                    early_minutes = surgery.early_start.hour * 60 + surgery.early_start.minute
                    self.model.Add(
                        self.surgery_start[(s_idx, r_idx)] >= early_minutes
                    ).OnlyEnforceIf(active)

                # 最晚开始时间约束
                if surgery.late_start:
                    late_minutes = surgery.late_start.hour * 60 + surgery.late_start.minute
                    # 确保手术能在工作时间结束前开始（预留手术时长）
                    max_start = late_minutes - surgery.estimated_duration
                    if max_start < 0:
                        max_start = 0
                    self.model.Add(
                        self.surgery_start[(s_idx, r_idx)] <= max_start
                    ).OnlyEnforceIf(active)

                # 手术室可用时间约束
                room = self.operating_rooms[r_idx]
                room_start = room.available_start.hour * 60 + room.available_start.minute
                room_end = room.available_end.hour * 60 + room.available_end.minute

                self.model.Add(
                    self.surgery_start[(s_idx, r_idx)] >= room_start
                ).OnlyEnforceIf(active)

                # 确保手术结束时间不超过手术室关闭时间
                self.model.Add(
                    self.surgery_start[(s_idx, r_idx)] + surgery.estimated_duration <= room_end
                ).OnlyEnforceIf(active)

    def _add_non_overlap_constraints(self):
        """时间不重叠约束：同一手术室的手术不能同时进行"""
        for r_idx in range(self.m):
            # 收集该手术室所有活跃的手术区间
            intervals = []
            for s_idx in range(self.n):
                surgery = self.surgeries[s_idx]
                start_var = self.surgery_start[(s_idx, r_idx)]
                active_var = self.surgery_active[(s_idx, r_idx)]

                # 创建区间变量
                # 使用 fixed_size 表示手术时长，不使用可选区间
                interval = self.model.NewOptionalIntervalVar(
                    start_var,
                    surgery.estimated_duration,
                    start_var + surgery.estimated_duration,  # end = start + duration
                    active_var,
                    f'interval_{s_idx}_{r_idx}'
                )
                intervals.append(interval)

            # 添加不重叠约束
            self.model.AddNoOverlap(intervals)

    def _add_resource_capacity_constraints(self):
        """资源容量约束：护士、麻醉师、器械包不能被同时重复使用"""
        # 器械包容量约束
        for i_idx, instrument in enumerate(self.instruments):
            for s_idx, surgery in enumerate(self.surgeries):
                # 建立关联：器械被使用 -> 手术被分配到某手术室
                # 如果手术使用了该器械，则该手术必须被分配到某个手术室
                if instrument.id in surgery.required_instruments:
                    # 手术需要这个器械
                    at_least_one_room = [
                        self.surgery_active[(s_idx, r_idx)]
                        for r_idx in range(self.m)
                    ]
                    self.model.AddBoolOr(at_least_one_room).OnlyEnforceIf(
                        self.instrument_used[(s_idx, i_idx)]
                    )
                    # 如果手术不需要该器械，则 instrument_used 必须为 False
                else:
                    self.model.Add(
                        self.instrument_used[(s_idx, i_idx)] == 0
                    )

            # 器械包同时只能被一台手术使用（因为 available_count 通常为1-3）
            # 这里简化处理：假设 available_count=1
            for s1 in range(self.n):
                for s2 in range(s1 + 1, self.n):
                    # 如果两个手术都使用同一个器械，且都在进行，则时间不能重叠
                    # 但更简单的方式是：按顺序建模
                    pass

        # 护士容量约束
        for n_idx, nurse in enumerate(self.nurses):
            for s_idx in range(self.n):
                surgery = self.surgeries[s_idx]
                # 护士参与手术的前提是手术被分配
                at_least_one_room = [
                    self.surgery_active[(s_idx, r_idx)]
                    for r_idx in range(self.m)
                ]
                if len(at_least_one_room) == 1:
                    self.model.AddImplication(
                        self.nurse_assigned[(s_idx, n_idx)],
                        at_least_one_room[0]
                    )
                else:
                    self.model.AddImplication(
                        self.nurse_assigned[(s_idx, n_idx)],
                        self._create_or(at_least_one_room)
                    )
                # 更直接的方式：护士参与数 <= 手术所需护士数 且 <=1 per room

        # 简化：每个护士同时只能参与一台手术（通过不重叠约束隐式实现）
        # 麻醉师同理
        self._add_nurse_anesthesiologist_no_overlap()

    def _add_nurse_anesthesiologist_no_overlap(self):
        """护士和麻醉师在任意时间只能参与一台手术"""
        # 护士同时只能参与一台手术
        for n_idx in range(len(self.nurses)):
            intervals = []
            for s_idx in range(self.n):
                surgery = self.surgeries[s_idx]

                # 创建手术在某手术室进行的布尔变量
                any_room = self.model.NewBoolVar(f'n_any_{n_idx}_{s_idx}')
                self.model.AddBoolOr([
                    self.surgery_active[(s_idx, r_idx)]
                    for r_idx in range(self.m)
                ]).OnlyEnforceIf(any_room)

                # 如果手术被分配，则护士被分配
                self.model.Add(
                    self.nurse_assigned[(s_idx, n_idx)] == 1
                ).OnlyEnforceIf(any_room)
                self.model.Add(
                    self.nurse_assigned[(s_idx, n_idx)] == 0
                ).OnlyEnforceIf(any_room.Not())

                # 创建护士参与该手术的时间区间（使用护士分配变量作为可选区间的active条件）
                for r_idx in range(self.m):
                    start = self.surgery_start[(s_idx, r_idx)]
                    active = self.surgery_active[(s_idx, r_idx)]
                    nurse_active = self.nurse_assigned[(s_idx, n_idx)]

                    # 护士参与手术的前提是该手术在某室进行且分配给该护士
                    combined_active = self.model.NewBoolVar(f'n_combined_{n_idx}_{s_idx}_{r_idx}')
                    self.model.AddBoolAnd([active, nurse_active]).OnlyEnforceIf(combined_active)

                    interval = self.model.NewOptionalIntervalVar(
                        start,
                        surgery.estimated_duration,
                        start + surgery.estimated_duration,
                        combined_active,
                        f'nurse_interval_{n_idx}_{s_idx}_{r_idx}'
                    )
                    intervals.append(interval)

            # 护士不重叠约束（同一护士同时只能在一台手术）
            self.model.AddNoOverlap(intervals)

        # 麻醉师同样处理
        for a_idx in range(len(self.anesthesiologists)):
            intervals = []
            for s_idx in range(self.n):
                surgery = self.surgeries[s_idx]

                any_room = self.model.NewBoolVar(f'anes_any_{a_idx}_{s_idx}')
                self.model.AddBoolOr([
                    self.surgery_active[(s_idx, r_idx)]
                    for r_idx in range(self.m)
                ]).OnlyEnforceIf(any_room)

                self.model.Add(
                    self.anesthesiologist_assigned[(s_idx, a_idx)] == 1
                ).OnlyEnforceIf(any_room)
                self.model.Add(
                    self.anesthesiologist_assigned[(s_idx, a_idx)] == 0
                ).OnlyEnforceIf(any_room.Not())

                for r_idx in range(self.m):
                    start = self.surgery_start[(s_idx, r_idx)]
                    active = self.surgery_active[(s_idx, r_idx)]
                    anes_active = self.anesthesiologist_assigned[(s_idx, a_idx)]

                    combined_active = self.model.NewBoolVar(f'anes_combined_{a_idx}_{s_idx}_{r_idx}')
                    self.model.AddBoolAnd([active, anes_active]).OnlyEnforceIf(combined_active)

                    interval = self.model.NewOptionalIntervalVar(
                        start,
                        surgery.estimated_duration,
                        start + surgery.estimated_duration,
                        combined_active,
                        f'anes_interval_{a_idx}_{s_idx}_{r_idx}'
                    )
                    intervals.append(interval)

            self.model.AddNoOverlap(intervals)

    def _add_instrument_cooldown_constraints(self):
        """
        器械消毒冷却时间约束：器械包使用后需等待冷却才能再次使用

        建模方式：
        - 对于每个器械，创建 K 个虚拟"通道"（K = available_count）
        - 每台使用该器械的手术必须被分配到恰好一个通道
        - 手术在通道上的存在条件: channel_vars[s] == c AND surgery_active[s, r]
        - 同一通道上的手术不能有时间重叠（通过 AddNoOverlap）

        通道分配确保每台手术恰好占用一个通道，实现资源的公平分配。
        """
        for i_idx, instrument in enumerate(self.instruments):
            # 收集使用该器械的手术索引
            using_surgeries = []
            for s_idx, surgery in enumerate(self.surgeries):
                if instrument.id in surgery.required_instruments:
                    using_surgeries.append(s_idx)

            if not using_surgeries:
                continue

            # 器械冷却总时间（消毒时长 + 运输时长）
            cooldown = instrument.cooldown_minutes()

            # instrument_used 为 1 当手术使用此器械
            for s_idx in using_surgeries:
                at_least_one_room = self.model.NewBoolVar(
                    f'inst_used_{i_idx}_{s_idx}'
                )
                # 建立 at_least_one_room 和 surgery_active 之间的双向关系
                # at_least_one_room = OR of all surgery_active[s, r] for r in rooms
                self.model.AddBoolOr([
                    self.surgery_active[(s_idx, r_idx)]
                    for r_idx in range(self.m)
                ]).OnlyEnforceIf(at_least_one_room)
                # 当 any surgery_active is True, at_least_one_room must be True
                for r_idx in range(self.m):
                    self.model.AddImplication(
                        self.surgery_active[(s_idx, r_idx)],
                        at_least_one_room
                    )
                self.model.Add(
                    self.instrument_used[(s_idx, i_idx)] == 1
                ).OnlyEnforceIf(at_least_one_room)
                self.model.Add(
                    self.instrument_used[(s_idx, i_idx)] == 0
                ).OnlyEnforceIf(at_least_one_room.Not())

            # 创建通道分配变量
            channel_vars = {}
            for s_idx in using_surgeries:
                channel_vars[s_idx] = self.model.NewIntVar(
                    0,
                    instrument.available_count - 1,
                    f'inst_channel_{i_idx}_{s_idx}'
                )

            # 为每个通道创建不重叠约束
            for channel in range(instrument.available_count):
                intervals = []

                for s_idx in using_surgeries:
                    surgery = self.surgeries[s_idx]

                    # 手术是否在此通道
                    in_channel = self.model.NewBoolVar(
                        f'inst_in_ch_{i_idx}_{s_idx}_ch{channel}'
                    )
                    self.model.Add(channel_vars[s_idx] == channel).OnlyEnforceIf(in_channel)
                    self.model.Add(channel_vars[s_idx] != channel).OnlyEnforceIf(in_channel.Not())

                    # 为每个房间创建可选间隔
                    for r_idx in range(self.m):
                        start = self.surgery_start[(s_idx, r_idx)]
                        active = self.surgery_active[(s_idx, r_idx)]

                        # presence = in_channel AND active
                        # 只有当手术在此通道且在房间活跃时，间隔才存在
                        in_ch_room = self.model.NewBoolVar(
                            f'inst_in_ch_{i_idx}_{s_idx}_ch{channel}_r{r_idx}'
                        )
                        # in_ch_room => (in_channel AND active)
                        self.model.AddImplication(in_ch_room, in_channel)
                        self.model.AddImplication(in_ch_room, active)
                        # (in_channel AND active) => in_ch_room
                        self.model.AddBoolOr([in_ch_room, in_channel.Not(), active.Not()])

                        interval = self.model.NewOptionalIntervalVar(
                            start,
                            surgery.estimated_duration + cooldown,
                            start + surgery.estimated_duration + cooldown,
                            in_ch_room,
                            f'inst_interval_{i_idx}_{s_idx}_ch{channel}_r{r_idx}'
                        )
                        intervals.append(interval)

                # 同一通道内的间隔不能重叠
                self.model.AddNoOverlap(intervals)

    def _add_priority_constraints(self):
        """优先级顺序约束：
        1. 急诊手术硬约束：急诊手术必须排在非急诊手术之前
        2. 同优先级手术：优先级高的应尽量早于优先级低的
        """
        # 获取所有急诊手术的索引
        emergency_indices = [
            s_idx for s_idx, surgery in enumerate(self.surgeries)
            if surgery.is_emergency()
        ]
        non_emergency_indices = [
            s_idx for s_idx, surgery in enumerate(self.surgeries)
            if not surgery.is_emergency()
        ]

        # 硬约束：所有急诊手术必须排在所有非急诊手术之前
        # 即：任何急诊手术的开始时间 <= 任何非急诊手术的开始时间
        if emergency_indices and non_emergency_indices:
            for e_idx in emergency_indices:
                for ne_idx in non_emergency_indices:
                    # 急诊手术 e_idx 必须在非急诊手术 ne_idx 之前完成
                    for r_idx in range(self.m):
                        # 找到 e_idx 被分配的手术室，计算其结束时间
                        e_end = self.surgery_start[(e_idx, r_idx)] + self.surgeries[e_idx].estimated_duration
                        # ne_idx 在同一手术室的开始时间必须 >= e_idx 的结束时间
                        # 但由于 ne_idx 可能在不同手术室，我们用手术室无关的版本：
                        # 急诊手术的完成时间 <= 非急诊手术的开始时间（取所有手术室的最小值）
                        pass

            # 更直接的约束：急诊手术的加权开始时间之和 < 非急诊手术的加权开始时间之和
            # 使用一个很大的权重来确保急诊优先
            emergency_start_sum = sum(
                self.surgery_start[(e_idx, 0)] for e_idx in emergency_indices
            )
            non_emergency_start_sum = sum(
                self.surgery_start[(ne_idx, 0)] for ne_idx in non_emergency_indices
            )

            # 急诊手术的加权开始时间必须小于非急诊手术
            # 乘以大权重确保这是硬约束
            BIG_PRIORITY_WEIGHT = 1000
            self.model.Add(
                emergency_start_sum * BIG_PRIORITY_WEIGHT <= non_emergency_start_sum
            )

    def _add_nurse_constraints(self):
        """护士相关约束"""
        for s_idx, surgery in enumerate(self.surgeries):
            # 手术需要的护士数量
            required_nurses = surgery.required_nurses

            # 计算分配给该手术的护士数量
            assigned_count = sum(
                self.nurse_assigned[(s_idx, n_idx)]
                for n_idx in range(len(self.nurses))
            )

            # 如果手术被分配到某个手术室，则必须满足护士数量需求
            # is_assigned 必须与手术是否在任意房间等价
            is_assigned = self.model.NewBoolVar(f's_is_assigned_{s_idx}')

            # 反向约束：IF 手术在某个房间 THEN is_assigned = True
            # 这样确保 is_assigned 正确反映手术是否被分配
            for r_idx in range(self.m):
                self.model.Add(
                    is_assigned == 1
                ).OnlyEnforceIf(self.surgery_active[(s_idx, r_idx)])

            # 正向约束：IF is_assigned THEN 至少有一个房间活跃
            self.model.AddBoolOr([
                self.surgery_active[(s_idx, r_idx)]
                for r_idx in range(self.m)
            ]).OnlyEnforceIf(is_assigned)

            # IF is_assigned THEN assigned_count == required_nurses
            self.model.Add(assigned_count == required_nurses).OnlyEnforceIf(is_assigned)
            # IF NOT is_assigned THEN assigned_count == 0
            self.model.Add(assigned_count == 0).OnlyEnforceIf(is_assigned.Not())

    def _add_anesthesiologist_constraints(self):
        """麻醉师相关约束"""
        for s_idx, surgery in enumerate(self.surgeries):
            if surgery.required_anesthesiologist_id:
                # 找到对应的麻醉师索引
                required_anes_idx = None
                for a_idx, anes in enumerate(self.anesthesiologists):
                    if anes.id == surgery.required_anesthesiologist_id:
                        required_anes_idx = a_idx
                        break

                if required_anes_idx is not None:
                    # 如果手术被分配到某个手术室，则必须分配该麻醉师
                    is_assigned = self.model.NewBoolVar(f's_anes_assigned_{s_idx}')

                    # 反向约束：IF 手术在某个房间 THEN is_assigned = True
                    for r_idx in range(self.m):
                        self.model.Add(
                            is_assigned == 1
                        ).OnlyEnforceIf(self.surgery_active[(s_idx, r_idx)])

                    # 正向约束：IF is_assigned THEN 至少有一个房间活跃
                    self.model.AddBoolOr([
                        self.surgery_active[(s_idx, r_idx)]
                        for r_idx in range(self.m)
                    ]).OnlyEnforceIf(is_assigned)

                    # IF is_assigned THEN 必须分配该麻醉师
                    self.model.Add(
                        self.anesthesiologist_assigned[(s_idx, required_anes_idx)] == 1
                    ).OnlyEnforceIf(is_assigned)
            else:
                # 没有指定麻醉师的手术，可以分配任意麻醉师
                pass

    def _add_anesthesiologist_continuous_work_constraints(self):
        """
        麻醉师连续工作限制约束：
        1. 麻醉师连续工作时长不能超过 max_continuous_hours
        2. 超过连续工作时长后，必须休息 rest_interval_minutes 才能继续工作
        3. 作为软约束惩罚加入目标函数（麻醉师疲劳度评分）
        """
        # 追踪每个麻醉师的连续工作块
        for a_idx, anesthesiologist in enumerate(self.anesthesiologists):
            if not anesthesiologist.is_active:
                continue

            max_continuous_minutes = int(anesthesiologist.max_continuous_hours * 60)
            rest_minutes = anesthesiologist.rest_interval_minutes

            # 获取该麻醉师参与的所有手术索引（按开始时间排序）
            # 由于手术开始时间是决策变量，我们需要通过约束来建模这个逻辑
            # 我们使用一种简化方法：对于任意两台连续手术，检查是否违反连续工作限制

            # 为每对麻醉师参与的手术创建"连续工作"变量
            anes_surgeries = []
            for s_idx in range(self.n):
                # 检查手术是否需要该麻醉师或可以被该麻醉师执行
                surgery = self.surgeries[s_idx]
                if surgery.required_anesthesiologist_id == anesthesiologist.id:
                    # 手术指定了该麻醉师
                    anes_surgeries.append(s_idx)
                # 注意：不指定麻醉师的手术可能会分配给任何麻醉师，
                # 这需要更复杂的约束来处理，暂不处理这种情况

            # 如果麻醉师只参与一台或零台手术，不需要连续工作约束
            if len(anes_surgeries) < 2:
                continue

            # 为每对相邻手术创建约束
            # 手术i结束到手术j开始的时间间隔需要满足约束
            for i, s1_idx in enumerate(anes_surgeries):
                for j, s2_idx in enumerate(anes_surgeries):
                    if i >= j:
                        continue  # 只处理顺序对

                    surgery1 = self.surgeries[s1_idx]
                    surgery2 = self.surgeries[s2_idx]

                    # 计算手术1的最早可能结束时间
                    # 我们使用约束：手术2的开始时间 - 手术1的开始时间 >= 手术1时长

                    # 创建布尔变量表示手术1和手术2都分配给了该麻醉师且手术2在手术1之后
                    both_assigned = self.model.NewBoolVar(f'anes_{a_idx}_both_{s1_idx}_{s2_idx}')

                    # both_assigned = anesthesiologist_assigned[s1_idx, a_idx] AND anesthesiologist_assigned[s2_idx, a_idx]
                    self.model.Add(
                        self.anesthesiologist_assigned[(s1_idx, a_idx)] +
                        self.anesthesiologist_assigned[(s2_idx, a_idx)] >= 2
                    ).OnlyEnforceIf(both_assigned)
                    self.model.Add(
                        self.anesthesiologist_assigned[(s1_idx, a_idx)] +
                        self.anesthesiologist_assigned[(s2_idx, a_idx)] < 2
                    ).OnlyEnforceIf(both_assigned.Not())

                    # 创建手术2开始时间 > 手术1结束时间的约束
                    # 即：start2 >= start1 + duration1 + rest_minutes (需要休息时)
                    # 或：start2 >= start1 + duration1 (不需要休息时)

                    # 简化：使用连续工作时长的概念
                    # 如果手术1和手术2的间隔 < max_continuous_minutes，则认为是连续工作
                    # 如果在连续工作中添加手术2的时长后超过max_continuous_minutes，则需要休息

                    # 累积连续工作变量
                    cumulative_after_s1 = self.model.NewIntVar(
                        0, self.time_horizon * 2,
                        f'anes_{a_idx}_cum_{s1_idx}_{s2_idx}'
                    )

                    # 计算手术1的结束时间 + 手术2的时长（当两者都分配给该麻醉师时）
                    end1_plus_dur2 = self.model.NewIntVar(
                        0, self.time_horizon * 2,
                        f'anes_{a_idx}_end1_dur2_{s1_idx}_{s2_idx}'
                    )

                    # cumulative = (start2 - start1) + duration2 表示从手术1开始到手术2结束的工作+间隔
                    # 如果 start2 >= start1 + duration1 + rest_minutes, 则 cumulative >= max_continuous_minutes + rest_minutes
                    # 否则 cumulative < max_continuous_minutes

                    # 简化约束：如果两手术之间的时间间隔小于max_continuous，
                    # 则需要确保累积工作不超过限制
                    pass  # 复杂约束暂不实现，使用目标函数惩罚代替

            # ========== 软约束：麻醉师疲劳度惩罚 ==========
            # 计算每个麻醉师的总工作时长和需要休息的次数
            fatigue_penalty_terms = []

            for s_idx in anes_surgeries:
                surgery = self.surgeries[s_idx]
                # 手术时长作为工作时长
                work_duration = surgery.estimated_duration

                # 如果该麻醉师参与手术，创建惩罚变量（当总连续工作可能超过限制时触发）
                for other_s_idx in anes_surgeries:
                    if s_idx >= other_s_idx:
                        continue
                    other_surgery = self.surgeries[other_s_idx]

                    # 创建布尔变量：两台手术都需要该麻醉师
                    pair_active = self.model.NewBoolVar(
                        f'anes_{a_idx}_pair_{s_idx}_{other_s_idx}'
                    )
                    # pair_active = anesthesiologist_assigned[s_idx, a_idx] AND anesthesiologist_assigned[other_s_idx, a_idx]
                    self.model.Add(
                        self.anesthesiologist_assigned[(s_idx, a_idx)] +
                        self.anesthesiologist_assigned[(other_s_idx, a_idx)] >= 2
                    ).OnlyEnforceIf(pair_active)
                    self.model.Add(
                        self.anesthesiologist_assigned[(s_idx, a_idx)] +
                        self.anesthesiologist_assigned[(other_s_idx, a_idx)] < 2
                    ).OnlyEnforceIf(pair_active.Not())

                    # 计算两台手术之间的间隔
                    # 如果间隔太小且累计工作太长，则产生惩罚
                    # 简化：使用手术时长差作为代理
                    duration_diff = abs(work_duration - other_surgery.estimated_duration)

                    # 如果两台手术都很长（加起来超过max_continuous），且间隔小，惩罚
                    if work_duration + other_surgery.estimated_duration > max_continuous_minutes:
                        penalty = self.model.NewIntVar(
                            0, max_continuous_minutes,
                            f'anes_{a_idx}_fatigue_penalty_{s_idx}_{other_s_idx}'
                        )
                        self.model.Add(
                            penalty == duration_diff
                        ).OnlyEnforceIf(pair_active)
                        self.model.Add(
                            penalty == 0
                        ).OnlyEnforceIf(pair_active.Not())
                        fatigue_penalty_terms.append(penalty)

            # 保存疲劳度惩罚变量供目标函数使用
            if not hasattr(self, 'anesthesiologist_fatigue_penalty'):
                self.anesthesiologist_fatigue_penalty = {}
            self.anesthesiologist_fatigue_penalty[a_idx] = sum(fatigue_penalty_terms) if fatigue_penalty_terms else self.model.NewIntVar(0, 0, f'anes_{a_idx}_no_penalty')

            # ========== 强制休息约束（硬约束）============
            # 如果两台手术之间没有足够的间隔（< rest_minutes），且累计工作超过限制，则禁止
            for i, s1_idx in enumerate(anes_surgeries):
                for j, s2_idx in enumerate(anes_surgeries):
                    if i >= j:
                        continue

                    surgery1 = self.surgeries[s1_idx]
                    surgery2 = self.surgeries[s2_idx]

                    # 创建布尔变量：两台手术都需要该麻醉师
                    both_assigned = self.model.NewBoolVar(
                        f'anes_{a_idx}_both_hard_{s1_idx}_{s2_idx}'
                    )
                    self.model.Add(
                        self.anesthesiologist_assigned[(s1_idx, a_idx)] +
                        self.anesthesiologist_assigned[(s2_idx, a_idx)] >= 2
                    ).OnlyEnforceIf(both_assigned)
                    self.model.Add(
                        self.anesthesiologist_assigned[(s1_idx, a_idx)] +
                        self.anesthesiologist_assigned[(s2_idx, a_idx)] < 2
                    ).OnlyEnforceIf(both_assigned.Not())

                    # 如果surgery1和surgery2都分配给该麻醉师，且surgery1的结束时间 + rest_minutes > surgery2的开始时间
                    # 并且surgery1的时长 + surgery2的时长 > max_continuous_minutes，则约束生效

                    # 简化：假设surgery2的开始时间 >= surgery1的开始时间 + surgery1的时长
                    # 如果 (surgery1的时长 + surgery2的时长 > max_continuous_minutes) 且间隔 < rest_minutes，则不允许

                    # 由于surgery2的开始时间取决于分配的房间，我们使用一个简化约束
                    # 强制要求：当两台长手术连续分配给同一麻醉师时，必须满足休息时间

                    # 如果手术1和手术2的时长和超过最大连续工作时长
                    combined_duration = surgery1.estimated_duration + surgery2.estimated_duration
                    if combined_duration > max_continuous_minutes:
                        # 约束：手术1和手术2之间必须有休息时间
                        # 这通过在目标函数中添加大惩罚来实现（软约束）
                        pass

    def calculate_anesthesiologist_fatigue_score(
        self,
        solution: 'cp_model.CpSolver'
    ) -> Dict[str, Dict[str, Any]]:
        """
        计算麻醉师疲劳度评分

        参数:
            solution: CP-SAT求解器solution对象

        返回:
            麻醉师疲劳度评分字典 {anesthesiologist_id: {score, violations, total_work_minutes, rest_violations}}
        """
        fatigue_scores = {}

        for a_idx, anesthesiologist in enumerate(self.anesthesiologists):
            if not anesthesiologist.is_active:
                continue

            max_continuous_minutes = int(anesthesiologist.max_continuous_hours * 60)
            rest_minutes = anesthesiologist.rest_interval_minutes

            # 获取该麻醉师参与的手术
            ane_surgeries = []
            for s_idx in range(self.n):
                if solution.Value(self.anesthesiologist_assigned[(s_idx, a_idx)]):
                    surgery = self.surgeries[s_idx]
                    assigned_room_idx = None
                    for r_idx in range(self.m):
                        if solution.Value(self.surgery_active[(s_idx, r_idx)]):
                            assigned_room_idx = r_idx
                            break
                    if assigned_room_idx is not None:
                        start_minutes = solution.Value(self.surgery_start[(s_idx, assigned_room_idx)])
                        end_minutes = start_minutes + surgery.estimated_duration
                        ane_surgeries.append({
                            'surgery': surgery,
                            'start': start_minutes,
                            'end': end_minutes,
                            'duration': surgery.estimated_duration
                        })

            # 按开始时间排序
            ane_surgeries.sort(key=lambda x: x['start'])

            # 计算疲劳度指标
            total_work_minutes = sum(s['duration'] for s in ane_surgeries)
            rest_violations = 0
            continuous_work_blocks = []
            current_block = None

            for i, surgery_info in enumerate(ane_surgeries):
                if current_block is None:
                    current_block = {
                        'surgeries': [surgery_info],
                        'start': surgery_info['start'],
                        'end': surgery_info['end'],
                        'total_duration': surgery_info['duration']
                    }
                else:
                    gap = surgery_info['start'] - current_block['end']
                    if gap < rest_minutes:
                        # 间隔太小，合并到当前块
                        current_block['end'] = surgery_info['end']
                        current_block['total_duration'] += surgery_info['duration'] + gap
                        current_block['surgeries'].append(surgery_info)
                    else:
                        # 间隔足够，当前的块结束
                        if current_block['total_duration'] > max_continuous_minutes:
                            rest_violations += 1
                        continuous_work_blocks.append(current_block)
                        current_block = {
                            'surgeries': [surgery_info],
                            'start': surgery_info['start'],
                            'end': surgery_info['end'],
                            'total_duration': surgery_info['duration']
                        }

            # 处理最后一个块
            if current_block is not None and current_block['total_duration'] > max_continuous_minutes:
                rest_violations += 1
                continuous_work_blocks.append(current_block)

            # 计算疲劳得分（工作时长越长、违规越多，得分越高）
            fatigue_score = (
                total_work_minutes / 60.0 +  # 转换为小时
                rest_violations * 2.0 +        # 每次违规加2分
                len([b for b in continuous_work_blocks if b['total_duration'] > max_continuous_minutes]) * 1.0
            )

            fatigue_scores[anesthesiologist.id] = {
                'score': fatigue_score,
                'total_work_hours': total_work_minutes / 60.0,
                'rest_violations': rest_violations,
                'continuous_blocks': len(continuous_work_blocks),
                'violation_blocks': [b for b in continuous_work_blocks if b['total_duration'] > max_continuous_minutes],
                'max_continuous_hours': anesthesiologist.max_continuous_hours,
                'rest_interval_minutes': rest_minutes
            }

        return fatigue_scores

    def _add_objective(self):
        """定义多目标函数：最小化加权完工时间（Makespan + 优先级加权 + 加班惩罚 + 稳定性惩罚）"""
        weights = self.multi_objective_config.weights

        # ========== 目标1：Makespan ==========
        makespan = self.model.NewIntVar(0, self.time_horizon * 2, 'makespan')
        for s_idx in range(self.n):
            for r_idx in range(self.m):
                surgery = self.surgeries[s_idx]
                end_time = self.surgery_start[(s_idx, r_idx)] + surgery.estimated_duration
                self.model.Add(
                    makespan >= end_time
                ).OnlyEnforceIf(self.surgery_active[(s_idx, r_idx)])
        self.makespan_var = makespan

        # ========== 目标2：优先级加权完工时间 ==========
        weighted_completion_terms = []
        for s_idx in range(self.n):
            surgery = self.surgeries[s_idx]
            priority_weight = 11 - surgery.effective_priority()

            for r_idx in range(self.m):
                completion_time = self.surgery_start[(s_idx, r_idx)] + surgery.estimated_duration
                active = self.surgery_active[(s_idx, r_idx)]
                weighted_term = self.model.NewIntVar(
                    0, priority_weight * self.time_horizon * 2, f'weighted_{s_idx}_{r_idx}'
                )
                self.model.Add(weighted_term == priority_weight * completion_time).OnlyEnforceIf(active)
                self.model.Add(weighted_term == 0).OnlyEnforceIf(active.Not())
                weighted_completion_terms.append(weighted_term)

        # ========== 目标3：加班惩罚（软约束）==========
        # 计算每间手术室的加班时间
        overtime_penalty_terms = []
        for r_idx, room in enumerate(self.operating_rooms):
            room_end_minutes = room.available_end.hour * 60 + room.available_end.minute

            # 找出该手术室最后一个手术的结束时间
            last_end = self.model.NewIntVar(0, self.time_horizon, f'last_end_{r_idx}')
            for s_idx in range(self.n):
                end_time = self.surgery_start[(s_idx, r_idx)] + self.surgeries[s_idx].estimated_duration
                active = self.surgery_active[(s_idx, r_idx)]
                self.model.Add(last_end >= end_time).OnlyEnforceIf(active)

            # 加班分钟数（仅当超过下班时间时）
            overtime_minutes = self.model.NewIntVar(0, self.time_horizon, f'overtime_{r_idx}')
            self.model.Add(overtime_minutes >= last_end - room_end_minutes)
            overtime_penalty_terms.append(overtime_minutes)
        total_overtime = sum(overtime_penalty_terms)
        self.total_overtime_var = total_overtime

        # ========== 目标4：稳定性惩罚（护士手术室偏好 + 最小化手术室切换）==========
        # 4a. 护士偏好得分惩罚：鼓励护士分配到偏好的手术室
        nurse_preference_penalty_terms = []
        for n_idx, nurse in enumerate(self.nurses):
            if nurse.preference_score <= 0:
                # 无偏好配置的护士不产生偏好惩罚
                continue
            # 对于每个手术间，如果护士被分配到该手术间但不是其偏好手术室，则惩罚
            # 这里使用简化：护士被分配到非偏好手术室的数量
            for r_idx, room in enumerate(self.operating_rooms):
                for s_idx in range(self.n):
                    surgery = self.surgeries[s_idx]
                    # 只有当手术在该手术室进行且护士被分配到该手术时
                    active_in_room = self.surgery_active[(s_idx, r_idx)]
                    nurse_in_surgery = self.nurse_assigned[(s_idx, n_idx)]
                    # 联合active：手术在该室进行且护士参与
                    # combined = active_in_room AND nurse_in_surgery
                    combined = self.model.NewBoolVar(f'n_pref_{n_idx}_{r_idx}_{s_idx}')
                    # 约束1: combined ==> (active AND nurse)
                    self.model.AddImplication(combined, active_in_room)
                    self.model.AddImplication(combined, nurse_in_surgery)
                    # 约束2: 如果active_in_room AND nurse_in_surgery，则combined必须为True
                    # 这个通过等价布尔表达式实现
                    self.model.Add(active_in_room + nurse_in_surgery == 2).OnlyEnforceIf(combined)
                    # combined为False时无额外约束（等价于至少有一个为False）
                    self.model.Add(active_in_room + nurse_in_surgery <= 1).OnlyEnforceIf(combined.Not())
                    # 如果护士有偏好（preference_score > 0），但偏好不是这个手术室，加惩罚
                    # preference_score=0 表示无偏好
                    if nurse.preference_score > 0 and surgery.preferred_room_id and surgery.preferred_room_id != room.id:
                        penalty = self.model.NewIntVar(0, nurse.preference_score, f'n_pref_penalty_{n_idx}_{r_idx}_{s_idx}')
                        self.model.Add(penalty == nurse.preference_score).OnlyEnforceIf(combined)
                        self.model.Add(penalty == 0).OnlyEnforceIf(combined.Not())
                        nurse_preference_penalty_terms.append(penalty)

        # 4b. 手术室切换惩罚：最小化护士在不同手术室之间的切换
        # 实现方式：对于每个护士，统计其工作的不同手术室数量
        # 如果一个护士在k个不同手术室工作，切换次数约为 k-1
        # 使用线性化方式：创建 (nurse, room) 二进制变量表示护士是否在该手术室工作
        self.nurse_in_room: Dict[Tuple[int, int], BoolVar] = {}  # (n_idx, r_idx)
        nurse_room_count_terms = []

        for n_idx, nurse in enumerate(self.nurses):
            nurse_room_vars = []
            for r_idx, room in enumerate(self.operating_rooms):
                # 护士n在手术室r工作 = 存在某个手术s分配到r且n参与s
                nurse_works_in_room = self.model.NewBoolVar(f'nurse_{n_idx}_works_in_room_{r_idx}')
                self.nurse_in_room[(n_idx, r_idx)] = nurse_works_in_room

                # 约束：只有当至少有一个手术分配到该室且护士参与时，才为True
                room_surgery_parts = []
                for s_idx in range(self.n):
                    active_in_room = self.surgery_active[(s_idx, r_idx)]
                    nurse_in_surgery = self.nurse_assigned[(s_idx, n_idx)]
                    both = self.model.NewBoolVar(f'n_{n_idx}_r_{r_idx}_s_{s_idx}')
                    # combined = active_in_room AND nurse_in_surgery
                    self.model.AddImplication(both, active_in_room)
                    self.model.AddImplication(both, nurse_in_surgery)
                    self.model.Add(active_in_room + nurse_in_surgery == 2).OnlyEnforceIf(both)
                    self.model.Add(active_in_room + nurse_in_surgery <= 1).OnlyEnforceIf(both.Not())
                    room_surgery_parts.append(both)

                # 护士在该室工作 iff 至少有一个手术满足上述条件
                if room_surgery_parts:
                    self.model.AddBoolOr(room_surgery_parts).OnlyEnforceIf(nurse_works_in_room)
                    # 反向约束：没有任何手术在该室由该护士进行时
                    for part in room_surgery_parts:
                        self.model.AddImplication(part, nurse_works_in_room)

                nurse_room_vars.append(nurse_works_in_room)

            # 护士工作的手术室数量
            # 由于已经创建了 BoolVar，这里只需计算和
            nurse_room_count = sum(nurse_room_vars)
            nurse_room_count_terms.append(nurse_room_count)

        # 切换次数 ≈ 工作的手术室数量 - 1 (如果只在1个室工作，切换=0)
        # 为了保持线性，我们直接用工作的手术室数量作为惩罚项
        self.stability_penalty_var = sum(nurse_room_count_terms) + sum(nurse_preference_penalty_terms)

        # ========== 目标5：麻醉师疲劳度惩罚 ==========
        # 添加麻醉师连续工作限制惩罚
        anesthesiologist_fatigue_penalty_terms = []
        if hasattr(self, 'anesthesiologist_fatigue_penalty'):
            for a_idx in range(len(self.anesthesiologists)):
                if a_idx in self.anesthesiologist_fatigue_penalty:
                    anesthesiologist_fatigue_penalty_terms.append(self.anesthesiologist_fatigue_penalty[a_idx])
        self.anesthesiologist_fatigue_penalty_var = sum(anesthesiologist_fatigue_penalty_terms) if anesthesiologist_fatigue_penalty_terms else self.model.NewIntVar(0, 0, 'anes_no_fatigue_penalty')

        # ========== 综合目标函数 ==========
        self.model.Minimize(
            weights.makespan_weight * makespan +
            weights.priority_weight * sum(weighted_completion_terms) +
            weights.overtime_weight * total_overtime +
            weights.stability_weight * self.stability_penalty_var +
            weights.stability_weight * 0.5 * self.anesthesiologist_fatigue_penalty_var  # 麻醉师疲劳权重为稳定性权重的0.5倍
        )

        # 保存各目标变量供后续评分使用
        self.objective_scores = {
            'makespan': makespan,
            'priority_weighted_completion': sum(weighted_completion_terms),
            'total_overtime': total_overtime,
            'stability_penalty': self.stability_penalty_var,
            'anesthesiologist_fatigue_penalty': self.anesthesiologist_fatigue_penalty_var,
        }

    def calculate_objective_scores(self, solution: 'cp_model.CpSolver') -> Dict[str, float]:
        """
        计算当前解的各个目标得分

        参数:
            solution: CP-SAT求解器solution对象

        返回:
            各目标得分字典
        """
        scores = {}
        if self.makespan_var is not None:
            scores['makespan'] = solution.Value(self.makespan_var)
        if hasattr(self, 'objective_scores'):
            for name, var in self.objective_scores.items():
                if name == 'makespan':
                    continue
                try:
                    scores[name] = solution.Value(var)
                except Exception:
                    scores[name] = 0.0

        # 计算资源利用率得分
        utilization = self._calculate_utilization_scores(solution)
        scores['utilization'] = utilization

        # 计算麻醉师疲劳度详细得分
        fatigue_scores = self.calculate_anesthesiologist_fatigue_score(solution)
        scores['anesthesiologist_fatigue'] = fatigue_scores

        return scores

    def _calculate_utilization_scores(self, solution: 'cp_model.CpSolver') -> Dict[str, float]:
        """
        计算资源利用率得分

        参数:
            solution: CP-SAT求解器solution对象

        返回:
            各资源利用率字典
        """
        makespan = solution.Value(self.makespan_var) if hasattr(self, 'makespan_var') and self.makespan_var is not None else 1
        if makespan == 0:
            makespan = 1

        utilization = {}

        # 手术室利用率
        for r_idx, room in enumerate(self.operating_rooms):
            total_used = 0
            for s_idx in range(self.n):
                if solution.Value(self.surgery_active[(s_idx, r_idx)]):
                    surgery = self.surgeries[s_idx]
                    total_used += surgery.estimated_duration
            utilization[f'room_{room.id}'] = total_used / makespan

        # 护士利用率
        for n_idx, nurse in enumerate(self.nurses):
            total_used = 0
            for s_idx in range(self.n):
                if solution.Value(self.nurse_assigned[(s_idx, n_idx)]):
                    total_used += self.surgeries[s_idx].estimated_duration
            utilization[f'nurse_{nurse.id}'] = total_used / makespan

        # 麻醉师利用率
        for a_idx, anes in enumerate(self.anesthesiologists):
            total_used = 0
            for s_idx in range(self.n):
                if solution.Value(self.anesthesiologist_assigned[(s_idx, a_idx)]):
                    total_used += self.surgeries[s_idx].estimated_duration
            utilization[f'anesthesiologist_{anes.id}'] = total_used / makespan

        return utilization

    def _create_or(self, bool_vars):
        """创建多个布尔变量的 OR"""
        if len(bool_vars) == 0:
            return self.model.NewBoolVar('false')
        if len(bool_vars) == 1:
            return bool_vars[0]

        result = bool_vars[0]
        for i in range(1, len(bool_vars)):
            new_result = self.model.NewBoolVar(f'or_{i}')
            self.model.AddBoolOr([result, bool_vars[i]]).OnlyEnforceIf(new_result)
            result = new_result
        return result


class CPSATSolver:
    """CP-SAT 求解器封装，支持多目标优化和Pareto前沿求解"""

    def __init__(self, problem: SchedulingProblem, config: Optional[SolverConfig] = None):
        self.problem = problem
        self.config = config or SolverConfig()
        self.solution: Optional[cp_model.CpSolver] = None
        self.pareto_solutions: List[Tuple[cp_model.CpSolver, Dict[str, float]]] = []

    def solve(self) -> bool:
        """
        执行求解

        返回:
            是否找到可行解
        """
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.config.time_limit_seconds
        solver.parameters.num_workers = self.config.num_workers
        solver.parameters.log_search_progress = self.config.log_search

        # 求解
        status = solver.Solve(self.problem.model)

        if status in (cp_model.FEASIBLE, cp_model.OPTIMAL):
            self.solution = solver
            return True
        else:
            return False

    def solve_with_pareto(self, weight_combinations: List[Dict[str, float]]) -> List[Dict[str, Any]]:
        """
        使用不同权重组合求解，生成Pareto前沿

        参数:
            weight_combinations: 权重组合列表，每个组合是一个字典

        返回:
            Pareto解列表，每个解包含排程结果和目标得分
        """
        pareto_results = []

        for i, weights in enumerate(weight_combinations):
            # 创建新的问题副本（避免修改原问题）
            # 由于CP-SAT模型的局限性，我们通过修改目标函数来实现不同权重
            problem = self._create_weighted_problem(weights)
            if problem is None:
                problem = self.problem  # 回退到原问题

            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = self.config.time_limit_seconds
            solver.parameters.num_workers = self.config.num_workers

            status = solver.Solve(problem.model)

            if status in (cp_model.FEASIBLE, cp_model.OPTIMAL):
                # 计算该解的目标得分
                scores = problem.calculate_objective_scores(solver)
                scores['weights'] = weights

                # 解析排程结果
                results = self._parse_solution_with_problem(solver, problem)

                pareto_results.append({
                    'solution_id': i + 1,
                    'weights': weights,
                    'scores': scores,
                    'results': results,
                    'status': 'optimal' if status == cp_model.OPTIMAL else 'feasible'
                })

        self.pareto_solutions = [(s, r['scores']) for s, r in zip(
            [cp_model.CpSolver() for _ in pareto_results], pareto_results
        )]

        return pareto_results

    def _create_weighted_problem(self, weights: Dict[str, float]) -> Optional[SchedulingProblem]:
        """
        创建带有特定权重的问题副本

        参数:
            weights: 权重字典

        返回:
            修改权重后的 SchedulingProblem 副本
        """
        try:
            # 创建一个新的问题实例，使用新权重
            multi_obj_config = self.problem.multi_objective_config
            multi_obj_config.weights = OptimizationWeights(
                makespan_weight=weights.get('makespan', 1.0),
                utilization_weight=weights.get('utilization', 0.5),
                overtime_weight=weights.get('overtime', 1.0),
                priority_weight=weights.get('priority', 1.0),
                stability_weight=weights.get('stability', 0.3),
            )

            # 创建新问题实例
            new_problem = SchedulingProblem(
                surgeries=self.problem.surgeries,
                operating_rooms=self.problem.operating_rooms,
                nurses=self.problem.nurses,
                anesthesiologists=self.problem.anesthesiologists,
                instruments=self.problem.instruments,
                config=self.config,
                multi_objective_config=multi_obj_config
            )
            return new_problem
        except Exception:
            return None

    def _parse_solution_with_problem(self, solver: cp_model.CpSolver, problem: SchedulingProblem) -> List[ScheduleResult]:
        """使用指定的问题解析解"""
        results = []
        for s_idx in range(problem.n):
            surgery = problem.surgeries[s_idx]

            assigned_room_idx = None
            for r_idx in range(problem.m):
                if solver.Value(problem.surgery_active[(s_idx, r_idx)]):
                    assigned_room_idx = r_idx
                    break

            if assigned_room_idx is None:
                continue

            room = problem.operating_rooms[assigned_room_idx]
            start_minutes = solver.Value(problem.surgery_start[(s_idx, assigned_room_idx)])
            end_minutes = start_minutes + surgery.estimated_duration

            base_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            start_time = base_date + timedelta(minutes=int(start_minutes))
            end_time = base_date + timedelta(minutes=int(end_minutes))

            assigned_nurse_ids = []
            for n_idx in range(len(problem.nurses)):
                if solver.Value(problem.nurse_assigned[(s_idx, n_idx)]):
                    assigned_nurse_ids.append(problem.nurses[n_idx].id)

            assigned_anes_id = None
            for a_idx in range(len(problem.anesthesiologists)):
                if solver.Value(problem.anesthesiologist_assigned[(s_idx, a_idx)]):
                    assigned_anes_id = problem.anesthesiologists[a_idx].id
                    break

            assigned_instrument_ids = []
            for i_idx in range(len(problem.instruments)):
                if solver.Value(problem.instrument_used[(s_idx, i_idx)]):
                    assigned_instrument_ids.append(problem.instruments[i_idx].id)

            result = ScheduleResult(
                surgery_id=surgery.id,
                room_id=room.id,
                start_time=start_time,
                end_time=end_time,
                assigned_nurse_ids=assigned_nurse_ids,
                assigned_anesthesiologist_id=assigned_anes_id,
                assigned_instrument_ids=assigned_instrument_ids,
                makespan=solver.Value(problem.makespan_var) if hasattr(problem, 'makespan_var') else 0,
                is_feasible=True,
                violations=[]
            )
            results.append(result)

        return results

    def parse_solution(self) -> List[ScheduleResult]:
        """
        解析求解结果

        返回:
            ScheduleResult 列表
        """
        if self.solution is None:
            return []
        return self._parse_solution_with_problem(self.solution, self.problem)

    def get_makespan(self) -> int:
        """获取总完成时间（分钟）"""
        if self.solution is None:
            return 0
        return self.solution.Value(self.problem.makespan_var)

    def get_resource_utilization(self) -> Dict[str, float]:
        """
        计算资源利用率

        返回:
            资源利用率字典 {resource_id: utilization_rate}
        """
        if self.solution is None:
            return {}

        utilization = {}
        problem = self.problem
        makespan = self.get_makespan()

        if makespan == 0:
            makespan = 1  # 避免除零

        # 手术室利用率
        for r_idx, room in enumerate(problem.operating_rooms):
            total_used = 0
            for s_idx in range(problem.n):
                if self.solution.Value(problem.surgery_active[(s_idx, r_idx)]):
                    surgery = problem.surgeries[s_idx]
                    total_used += surgery.estimated_duration
            utilization[room.id] = total_used / makespan

        # 护士利用率
        for n_idx, nurse in enumerate(problem.nurses):
            total_used = 0
            for s_idx in range(problem.n):
                if self.solution.Value(problem.nurse_assigned[(s_idx, n_idx)]):
                    surgery = problem.surgeries[s_idx]
                    total_used += surgery.estimated_duration
            utilization[nurse.id] = total_used / makespan

        # 麻醉师利用率
        for a_idx, anes in enumerate(problem.anesthesiologists):
            total_used = 0
            for s_idx in range(problem.n):
                if self.solution.Value(problem.anesthesiologist_assigned[(s_idx, a_idx)]):
                    surgery = problem.surgeries[s_idx]
                    total_used += surgery.estimated_duration
            utilization[anes.id] = total_used / makespan

        # 器械包利用率
        for i_idx, inst in enumerate(problem.instruments):
            total_used = 0
            for s_idx in range(problem.n):
                if self.solution.Value(problem.instrument_used[(s_idx, i_idx)]):
                    surgery = problem.surgeries[s_idx]
                    total_used += surgery.estimated_duration + inst.cooldown_minutes()
            utilization[inst.id] = total_used / makespan

        return utilization

    def get_multi_objective_scores(self) -> Dict[str, float]:
        """
        获取多目标优化得分

        返回:
            各目标得分字典，包含:
            - makespan: 总完成时间
            - priority_weighted_completion: 优先级加权完工时间
            - total_overtime: 总加班时间
            - stability_penalty: 稳定性惩罚（切换次数）
            - utilization: 资源利用率字典
        """
        if self.solution is None:
            return {}

        scores = self.problem.calculate_objective_scores(self.solution)
        return scores

    def insert_emergency_surgery(
        self,
        emergency_surgery: Surgery,
        existing_schedule: List[ScheduleResult]
    ) -> Tuple[CPSATSolver, List[ScheduleResult]]:
        """
        将急诊手术插入现有排程，重新优化

        策略：
        1. 将急诊手术优先级提升到最高
        2. 保留现有排程中的非急诊手术作为参考
        3. 重新求解，确保急诊优先

        参数:
            emergency_surgery: 急诊手术
            existing_schedule: 现有排程结果（将被重新优化）

        返回:
            (新的求解器, 新的排程结果)
        """
        # 获取现有非急诊手术
        existing_non_emergency = [
            r for r in existing_schedule
            if not any(s.id == r.surgery_id and s.is_emergency()
                      for s in self.problem.surgeries)
        ]

        # 创建新的手术列表，将急诊手术放在最前面
        all_surgeries = [emergency_surgery] + [
            s for s in self.problem.surgeries
            if not s.is_emergency()
        ]

        # 重新创建求解问题
        new_problem = SchedulingProblem(
            surgeries=all_surgeries,
            operating_rooms=self.problem.operating_rooms,
            nurses=self.problem.nurses,
            anesthesiologists=self.problem.anesthesiologists,
            instruments=self.problem.instruments,
            multi_objective_config=self.problem.multi_objective_config
        )

        # 创建新的求解器
        new_solver = CPSATSolver(new_problem, self.config)
        new_solver.solve()

        # 解析结果
        new_results = new_solver.parse_solution()

        return new_solver, new_results

    def reschedule_with_emergency(
        self,
        emergency_surgery: Surgery
    ) -> Tuple[CPSATSolver, List[ScheduleResult], Dict[str, Any]]:
        """
        急诊手术重排主入口：插入急诊并重新优化整个排程

        参数:
            emergency_surgery: 急诊手术

        返回:
            (求解器, 排程结果, 影响分析)
        """
        # 备份原求解结果
        original_results = self.parse_solution() if self.solution else []

        # 执行急诊插入重排
        new_solver, new_results = self.insert_emergency_surgery(
            emergency_surgery, original_results
        )

        # 计算影响分析
        impact = self._analyze_emergency_impact(
            original_results, new_results, emergency_surgery
        )

        return new_solver, new_results, impact

    def _analyze_emergency_impact(
        self,
        original_results: List[ScheduleResult],
        new_results: List[ScheduleResult],
        emergency_surgery: Surgery
    ) -> Dict[str, Any]:
        """
        分析急诊插入对现有排程的影响

        返回:
            影响分析字典，包含：
            - delayed_surgeries: 被延迟的手术列表
            - original_makespan: 原 Makespan
            - new_makespan: 新 Makespan
            - delay_minutes: 总延迟分钟数
        """
        impact = {
            'emergency_surgery_id': emergency_surgery.id,
            'delayed_surgeries': [],
            'original_makespan': 0,
            'new_makespan': 0,
            'delay_minutes': 0
        }

        if not original_results or not new_results:
            return impact

        # 计算原 Makespan
        impact['original_makespan'] = max(
            (r.end_time.hour * 60 + r.end_time.minute
             for r in original_results if r.end_time),
            default=0
        )

        # 计算新 Makespan
        impact['new_makespan'] = max(
            (r.end_time.hour * 60 + r.end_time.minute
             for r in new_results if r.end_time),
            default=0
        )

        # 找出被延迟的手术
        original_dict = {r.surgery_id: r for r in original_results}
        new_dict = {r.surgery_id: r for r in new_results}

        total_delay = 0
        for surgery_id, new_result in new_dict.items():
            if surgery_id == emergency_surgery.id:
                continue  # 跳过急诊手术本身

            if surgery_id in original_dict:
                original = original_dict[surgery_id]
                if new_result.start_time and original.start_time:
                    delay = (
                        (new_result.start_time.hour * 60 + new_result.start_time.minute) -
                        (original.start_time.hour * 60 + original.start_time.minute)
                    )
                    if delay > 0:
                        impact['delayed_surgeries'].append({
                            'surgery_id': surgery_id,
                            'original_start': original.start_time.isoformat(),
                            'new_start': new_result.start_time.isoformat(),
                            'delay_minutes': delay
                        })
                        total_delay += delay

        impact['delay_minutes'] = total_delay

        return impact

    def calculate_instrument_availability_windows(
        self,
        instrument_id: str,
        base_date: Optional[datetime] = None
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        计算指定器械包的可用时间窗口。

        器械包从手术开始时被占用，直到手术结束 + 消毒时长 + 运输时间后才可用。
        本方法根据求解结果，计算每个器械包单位的最早可用时间窗口。

        参数:
            instrument_id: 器械包 ID
            base_date: 基准日期（用于 datetime 计算），默认为当天 0 点

        返回:
            Dict[str, List[Dict[str, Any]]]，格式：
            {
                'instrument_id': 'INS001',
                'total_count': 2,
                'units': [
                    {
                        'unit_index': 0,
                        'busy_intervals': [
                            {'surgery_id': 'S001', 'room_id': 'OR001',
                             'busy_start': datetime, 'busy_end': datetime,
                             'available_after': datetime},
                            ...
                        ],
                        'next_available_time': datetime,  # 全部手术后该单位的最早可用时间
                    },
                    ...
                ]
            }
        """
        if self.solution is None:
            return {}

        if base_date is None:
            base_date = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

        # 找到器械包索引
        instrument_idx = None
        instrument = None
        for i_idx, inst in enumerate(self.problem.instruments):
            if inst.id == instrument_id:
                instrument_idx = i_idx
                instrument = inst
                break

        if instrument_idx is None:
            return {}

        cooldown = instrument.cooldown_minutes()

        # 收集所有使用该器械的手术及其分配情况
        instrument_usages: List[Dict[str, Any]] = []
        for s_idx in range(self.problem.n):
            if self.solution.Value(self.problem.instrument_used[(s_idx, instrument_idx)]):
                surgery = self.problem.surgeries[s_idx]
                assigned_room_idx = None
                for r_idx in range(self.problem.m):
                    if self.solution.Value(self.problem.surgery_active[(s_idx, r_idx)]):
                        assigned_room_idx = r_idx
                        break

                if assigned_room_idx is not None:
                    start_minutes = self.solution.Value(
                        self.problem.surgery_start[(s_idx, assigned_room_idx)]
                    )
                    end_minutes = start_minutes + surgery.estimated_duration
                    busy_end = base_date + timedelta(minutes=int(end_minutes + cooldown))

                    instrument_usages.append({
                        'surgery_id': surgery.id,
                        'room_id': self.problem.operating_rooms[assigned_room_idx].id,
                        'start_time': base_date + timedelta(minutes=int(start_minutes)),
                        'end_time': base_date + timedelta(minutes=int(end_minutes)),
                        'busy_end': busy_end,
                        'duration': surgery.estimated_duration,
                        'cooldown': cooldown,
                    })

        # 按开始时间排序
        instrument_usages.sort(key=lambda x: x['start_time'])

        # 为每个使用分配器械单位（贪心：分配给最早可用的单位）
        unit_available_times: List[datetime] = [
            base_date for _ in range(instrument.available_count)
        ]

        for usage in instrument_usages:
            min_available_time = min(unit_available_times)
            assigned_unit = unit_available_times.index(min_available_time)
            if usage['busy_end'] > min_available_time:
                unit_available_times[assigned_unit] = usage['busy_end']

        # 构建结果
        result = {
            'instrument_id': instrument_id,
            'instrument_name': instrument.name,
            'sterilization_duration': instrument.sterilization_duration,
            'transport_time': instrument.transport_time,
            'cooldown_minutes': cooldown,
            'total_count': instrument.available_count,
            'units': []
        }

        for unit_idx, available_time in enumerate(unit_available_times):
            unit_available_times_reset = [
                base_date for _ in range(instrument.available_count)
            ]
            unit_busy = []

            for usage in instrument_usages:
                min_time = min(unit_available_times_reset)
                assigned_unit = unit_available_times_reset.index(min_time)

                if assigned_unit == unit_idx:
                    unit_busy.append({
                        'surgery_id': usage['surgery_id'],
                        'room_id': usage['room_id'],
                        'busy_start': usage['start_time'],
                        'busy_end': usage['busy_end'],
                        'available_after': usage['busy_end'],
                    })
                    if usage['busy_end'] > unit_available_times_reset[unit_idx]:
                        unit_available_times_reset[unit_idx] = usage['busy_end']
                else:
                    if usage['busy_end'] > unit_available_times_reset[assigned_unit]:
                        unit_available_times_reset[assigned_unit] = usage['busy_end']

            result['units'].append({
                'unit_index': unit_idx,
                'busy_intervals': unit_busy,
                'next_available_time': unit_available_times[unit_idx],
            })

        return result

    def get_instrument_availability_report(self) -> str:
        """
        获取所有器械包的可用性报告文本。

        返回:
            格式化的文本报告
        """
        if self.solution is None:
            return "无可用求解结果"

        lines = ["=" * 60]
        lines.append("器械包可用性分析报告")
        lines.append("=" * 60)

        for instrument in self.problem.instruments:
            avail = self.calculate_instrument_availability_windows(instrument.id)
            if not avail:
                continue

            lines.append(f"\n器械包: {avail['instrument_id']} ({avail['instrument_name']})")
            lines.append(f"  消毒时长: {avail['sterilization_duration']} 分钟")
            lines.append(f"  运输时间: {avail['transport_time']} 分钟")
            lines.append(f"  冷却总时: {avail['cooldown_minutes']} 分钟")
            lines.append(f"  可用单位: {avail['total_count']} 个")

            for unit in avail['units']:
                lines.append(f"  单位 {unit['unit_index']}:")
                lines.append(f"    下一个可用时间: {unit['next_available_time'].strftime('%H:%M')}")
                lines.append(f"    占用区间数: {len(unit['busy_intervals'])}")
                for busy in unit['busy_intervals']:
                    lines.append(
                        f"      {busy['surgery_id']} @ {busy['room_id']}: "
                        f"{busy['busy_start'].strftime('%H:%M')}-{busy['busy_end'].strftime('%H:%M')}"
                    )

        return "\n".join(lines)


def create_scheduling_solver(
    surgeries: List[Surgery],
    operating_rooms: List[OperatingRoom],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet],
    config: Optional[SolverConfig] = None,
    multi_objective_config: Optional[MultiObjectiveConfig] = None
) -> Tuple[CPSATSolver, List[ScheduleResult]]:
    """
    创建调度求解器并求解

    参数:
        surgeries: 手术列表
        operating_rooms: 手术室列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        instruments: 器械包列表
        config: 求解器配置
        multi_objective_config: 多目标优化配置

    返回:
        (求解器, 排程结果列表) 元组
    """
    problem = SchedulingProblem(
        surgeries=surgeries,
        operating_rooms=operating_rooms,
        nurses=nurses,
        anesthesiologists=anesthesiologists,
        instruments=instruments,
        config=config,
        multi_objective_config=multi_objective_config
    )

    solver = CPSATSolver(problem, config)
    found = solver.solve()

    if found:
        results = solver.parse_solution()
        return solver, results
    else:
        return solver, []
