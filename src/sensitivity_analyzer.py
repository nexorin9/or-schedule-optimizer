"""
排程敏感性分析模块
评估关键资源变化对排程的影响，分析资源 slack 和 what-if 场景。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Any, Tuple
from datetime import datetime, timedelta

from .models import (
    Surgery, OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, ScheduleResult
)
from .constraint_solver import (
    SchedulingProblem, CPSATSolver, SolverConfig,
    MultiObjectiveConfig, create_scheduling_solver
)


@dataclass
class ResourceSlack:
    """资源松弛量/冗余度"""
    resource_type: str          # 'room', 'nurse', 'anesthesiologist', 'instrument'
    resource_id: str
    resource_name: str
    total_capacity_minutes: int  # 总可用容量（分钟）
    used_capacity_minutes: int   # 已使用容量（分钟）
    slack_minutes: int           # 冗余容量（分钟）
    slack_percentage: float      # 冗余百分比
    is_bottleneck: bool         # 是否为瓶颈资源

    def to_dict(self) -> dict:
        return {
            'resource_type': self.resource_type,
            'resource_id': self.resource_id,
            'resource_name': self.resource_name,
            'total_capacity_minutes': self.total_capacity_minutes,
            'used_capacity_minutes': self.used_capacity_minutes,
            'slack_minutes': self.slack_minutes,
            'slack_percentage': round(self.slack_percentage, 2),
            'is_bottleneck': self.is_bottleneck
        }


@dataclass
class WhatIfScenario:
    """What-If 场景分析结果"""
    scenario_name: str
    description: str
    original_makespan: int
    new_makespan: int
    makespan_change: int         # 正数表示延长，负数表示缩短
    makespan_change_percentage: float
    is_feasible: bool
    feasibility_issue: Optional[str] = None
    affected_surgeries: List[str] = field(default_factory=list)
    original_schedule_valid: bool = True
    new_schedule_valid: bool = True

    def to_dict(self) -> dict:
        return {
            'scenario_name': self.scenario_name,
            'description': self.description,
            'original_makespan': self.original_makespan,
            'new_makespan': self.new_makespan,
            'makespan_change': self.makespan_change,
            'makespan_change_percentage': round(self.makespan_change_percentage, 2),
            'is_feasible': self.is_feasible,
            'feasibility_issue': self.feasibility_issue,
            'affected_surgeries': self.affected_surgeries,
            'original_schedule_valid': self.original_schedule_valid,
            'new_schedule_valid': self.new_schedule_valid
        }


@dataclass
class SensitivityAnalysisReport:
    """敏感性分析完整报告"""
    timestamp: datetime
    original_schedule_results: List[ScheduleResult]
    resource_slacks: List[ResourceSlack] = field(default_factory=list)
    what_if_scenarios: List[WhatIfScenario] = field(default_factory=list)
    bottleneck_resources: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            'timestamp': self.timestamp.isoformat(),
            'resource_slacks': [s.to_dict() for s in self.resource_slacks],
            'what_if_scenarios': [s.to_dict() for s in self.what_if_scenarios],
            'bottleneck_resources': self.bottleneck_resources,
            'recommendations': self.recommendations
        }

    def get_text_report(self) -> str:
        """生成文本格式的分析报告"""
        lines = []
        lines.append("=" * 60)
        lines.append("排程敏感性分析报告")
        lines.append("=" * 60)
        lines.append(f"生成时间: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")

        # 资源松弛分析
        lines.append("\n## 资源松弛分析")
        lines.append("-" * 40)
        if self.resource_slacks:
            for slack in self.resource_slacks:
                status = "瓶颈" if slack.is_bottleneck else "正常"
                lines.append(
                    f"[{slack.resource_type.upper()}] {slack.resource_name} ({slack.resource_id}): "
                    f"容量 {slack.total_capacity_minutes} 分钟, "
                    f"使用 {slack.used_capacity_minutes} 分钟, "
                    f"松弛 {slack.slack_minutes} 分钟 ({slack.slack_percentage:.1f}%) "
                    f"[{status}]"
                )
        else:
            lines.append("无数据")

        # 瓶颈资源
        if self.bottleneck_resources:
            lines.append("\n## 瓶颈资源")
            lines.append("-" * 40)
            for res_id in self.bottleneck_resources:
                lines.append(f"  - {res_id}")
            lines.append("\n建议: 考虑增加瓶颈资源的数量或提高其效率")

        # What-If 场景分析
        if self.what_if_scenarios:
            lines.append("\n## What-If 场景分析")
            lines.append("-" * 40)
            for scenario in self.what_if_scenarios:
                lines.append(f"\n场景: {scenario.scenario_name}")
                lines.append(f"  描述: {scenario.description}")
                lines.append(f"  原 Makespan: {scenario.original_makespan} 分钟")
                lines.append(f"  新 Makespan: {scenario.new_makespan} 分钟")
                change_sign = "+" if scenario.makespan_change > 0 else ""
                lines.append(f"  变化: {change_sign}{scenario.makespan_change} 分钟 ({scenario.makespan_change_percentage:.1f}%)")
                lines.append(f"  可行: {'是' if scenario.is_feasible else '否'}")
                if scenario.feasibility_issue:
                    lines.append(f"  问题: {scenario.feasibility_issue}")
                if scenario.affected_surgeries:
                    lines.append(f"  影响手术: {', '.join(scenario.affected_surgeries)}")

        # 建议
        if self.recommendations:
            lines.append("\n## 改进建议")
            lines.append("-" * 40)
            for i, rec in enumerate(self.recommendations, 1):
                lines.append(f"  {i}. {rec}")

        lines.append("\n" + "=" * 60)
        return "\n".join(lines)


class SensitivityAnalyzer:
    """
    排程敏感性分析器

    主要功能：
    1. 分析资源松弛（slack）：评估各资源的冗余程度
    2. What-If 场景分析：评估移除某资源后的影响
    3. 识别瓶颈资源
    4. 生成改进建议
    """

    def __init__(
        self,
        surgeries: List[Surgery],
        operating_rooms: List[OperatingRoom],
        nurses: List[Nurse],
        anesthesiologists: List[Anesthesiologist],
        instruments: List[InstrumentSet],
        schedule_results: Optional[List[ScheduleResult]] = None,
        config: Optional[MultiObjectiveConfig] = None
    ):
        self.surgeries = surgeries
        self.operating_rooms = operating_rooms
        self.nurses = nurses
        self.anesthesiologists = anesthesiologists
        self.instruments = instruments
        self.schedule_results = schedule_results or []
        self.config = config or MultiObjectiveConfig()

        # 如果没有提供排程结果，先运行求解器
        if not self.schedule_results:
            solver_config = SolverConfig(time_limit_seconds=30)
            _, self.schedule_results = create_scheduling_solver(
                surgeries, operating_rooms, nurses,
                anesthesiologists, instruments,
                config=solver_config,
                multi_objective_config=self.config
            )

    def analyze_resource_slack(self) -> List[ResourceSlack]:
        """
        分析各资源的松弛量/冗余度

        返回:
            ResourceSlack 列表，按 slack 从小到大排序（瓶颈资源在前）
        """
        slacks = []

        # 计算总时间跨度
        makespan = self._calculate_makespan()

        # 手术室松弛
        for room in self.operating_rooms:
            total_capacity = (room.available_end.hour - room.available_start.hour) * 60
            used = self._get_room_used_minutes(room.id)
            slack = total_capacity - used
            slack_pct = (slack / total_capacity * 100) if total_capacity > 0 else 0

            slacks.append(ResourceSlack(
                resource_type='room',
                resource_id=room.id,
                resource_name=room.name,
                total_capacity_minutes=total_capacity,
                used_capacity_minutes=used,
                slack_minutes=slack,
                slack_percentage=slack_pct,
                is_bottleneck=slack_pct < 10  # 松弛小于10%视为瓶颈
            ))

        # 护士松弛
        for nurse in self.nurses:
            total_capacity = makespan
            used = self._get_nurse_used_minutes(nurse.id)
            slack = total_capacity - used
            slack_pct = (slack / total_capacity * 100) if total_capacity > 0 else 0

            slacks.append(ResourceSlack(
                resource_type='nurse',
                resource_id=nurse.id,
                resource_name=nurse.name,
                total_capacity_minutes=total_capacity,
                used_capacity_minutes=used,
                slack_minutes=slack,
                slack_percentage=slack_pct,
                is_bottleneck=slack_pct < 15
            ))

        # 麻醉师松弛
        for anes in self.anesthesiologists:
            total_capacity = makespan
            used = self._get_anesthesiologist_used_minutes(anes.id)
            slack = total_capacity - used
            slack_pct = (slack / total_capacity * 100) if total_capacity > 0 else 0

            slacks.append(ResourceSlack(
                resource_type='anesthesiologist',
                resource_id=anes.id,
                resource_name=anes.name,
                total_capacity_minutes=total_capacity,
                used_capacity_minutes=used,
                slack_minutes=slack,
                slack_percentage=slack_pct,
                is_bottleneck=slack_pct < 15
            ))

        # 器械包松弛
        for inst in self.instruments:
            total_capacity = makespan * inst.available_count
            used = self._get_instrument_used_minutes(inst.id)
            slack = total_capacity - used
            slack_pct = (slack / total_capacity * 100) if total_capacity > 0 else 0

            slacks.append(ResourceSlack(
                resource_type='instrument',
                resource_id=inst.id,
                resource_name=inst.name,
                total_capacity_minutes=total_capacity,
                used_capacity_minutes=used,
                slack_minutes=slack,
                slack_percentage=slack_pct,
                is_bottleneck=slack_pct < 20
            ))

        # 按 slack 排序
        slacks.sort(key=lambda x: x.slack_minutes)
        return slacks

    def what_if_scenario(
        self,
        scenario_name: str,
        remove_resource_type: Optional[str] = None,
        remove_resource_id: Optional[str] = None,
        reduce_capacity_pct: float = 0,
        add_resource_type: Optional[str] = None,
        add_resource_config: Optional[Dict[str, Any]] = None
    ) -> WhatIfScenario:
        """
        执行 What-If 场景分析

        参数:
            scenario_name: 场景名称
            remove_resource_type: 要移除的资源类型 ('room', 'nurse', 'anesthesiologist', 'instrument')
            remove_resource_id: 要移除的资源 ID
            reduce_capacity_pct: 降低容量的百分比 (0-100)
            add_resource_type: 要新增的资源类型
            add_resource_config: 新增资源的配置

        返回:
            WhatIfScenario 结果
        """
        # 计算原始 makespan
        original_makespan = self._calculate_makespan()

        # 复制资源列表
        surgeries = list(self.surgeries)
        operating_rooms = list(self.operating_rooms)
        nurses = list(self.nurses)
        anesthesiologists = list(self.anesthesiologists)
        instruments = list(self.instruments)

        description_parts = []

        # 移除资源
        if remove_resource_type and remove_resource_id:
            if remove_resource_type == 'room':
                operating_rooms = [r for r in operating_rooms if r.id != remove_resource_id]
                description_parts.append(f"移除手术室 {remove_resource_id}")
            elif remove_resource_type == 'nurse':
                nurses = [n for n in nurses if n.id != remove_resource_id]
                description_parts.append(f"移除护士 {remove_resource_id}")
            elif remove_resource_type == 'anesthesiologist':
                anesthesiologists = [a for a in anesthesiologists if a.id != remove_resource_id]
                description_parts.append(f"移除麻醉师 {remove_resource_id}")
            elif remove_resource_type == 'instrument':
                instruments = [i for i in instruments if i.id != remove_resource_id]
                description_parts.append(f"移除器械包 {remove_resource_id}")

        # 新增资源
        if add_resource_type and add_resource_config:
            if add_resource_type == 'room':
                new_room = OperatingRoom(**add_resource_config)
                operating_rooms.append(new_room)
                description_parts.append(f"新增手术室 {new_room.id}")
            elif add_resource_type == 'nurse':
                new_nurse = Nurse(**add_resource_config)
                nurses.append(new_nurse)
                description_parts.append(f"新增护士 {new_nurse.id}")
            elif add_resource_type == 'anesthesiologist':
                new_anes = Anesthesiologist(**add_resource_config)
                anesthesiologists.append(new_anes)
                description_parts.append(f"新增麻醉师 {new_anes.id}")
            elif add_resource_type == 'instrument':
                new_inst = InstrumentSet(**add_resource_config)
                instruments.append(new_inst)
                description_parts.append(f"新增器械包 {new_inst.id}")

        description = ", ".join(description_parts) if description_parts else "无变化"

        # 尝试求解
        solver_config = SolverConfig(time_limit_seconds=30)
        solver, results = create_scheduling_solver(
            surgeries, operating_rooms, nurses,
            anesthesiologists, instruments,
            config=solver_config,
            multi_objective_config=self.config
        )

        new_makespan = solver.get_makespan() if results else 0
        is_feasible = len(results) == len(surgeries) if surgeries else False

        # 计算变化
        makespan_change = new_makespan - original_makespan
        makespan_change_pct = (makespan_change / original_makespan * 100) if original_makespan > 0 else 0

        # 找出受影响的手术
        affected = []
        if is_feasible:
            original_dict = {r.surgery_id: r for r in self.schedule_results}
            new_dict = {r.surgery_id: r for r in results}

            for surgery_id, new_result in new_dict.items():
                if surgery_id in original_dict:
                    original = original_dict[surgery_id]
                    if (new_result.start_time and original.start_time and
                        new_result.start_time != original.start_time):
                        affected.append(surgery_id)

        # 确定不可行原因
        feasibility_issue = None
        if not is_feasible:
            if not anesthesiologists:
                feasibility_issue = "没有足够的麻醉师"
            elif not nurses:
                feasibility_issue = "没有足够的护士"
            elif not operating_rooms:
                feasibility_issue = "没有足够的手术室"
            elif len(results) < len(surgeries):
                feasibility_issue = f"只能安排 {len(results)}/{len(surgeries)} 台手术"

        return WhatIfScenario(
            scenario_name=scenario_name,
            description=description,
            original_makespan=original_makespan,
            new_makespan=new_makespan,
            makespan_change=makespan_change,
            makespan_change_percentage=makespan_change_pct,
            is_feasible=is_feasible,
            feasibility_issue=feasibility_issue,
            affected_surgeries=affected
        )

    def run_common_scenarios(self) -> List[WhatIfScenario]:
        """
        运行常见的 What-If 场景

        场景包括：
        1. 移除每间手术室的影响
        2. 移除每位护士的影响
        3. 移除每位麻醉师的影响
        4. 移除每个器械包的影响

        返回:
            WhatIfScenario 列表
        """
        scenarios = []

        # 手术室场景
        for room in self.operating_rooms:
            scenario = self.what_if_scenario(
                scenario_name=f"移除手术室 {room.id}",
                remove_resource_type='room',
                remove_resource_id=room.id
            )
            scenarios.append(scenario)

        # 护士场景
        for nurse in self.nurses:
            scenario = self.what_if_scenario(
                scenario_name=f"移除护士 {nurse.id}",
                remove_resource_type='nurse',
                remove_resource_id=nurse.id
            )
            scenarios.append(scenario)

        # 麻醉师场景
        for anes in self.anesthesiologists:
            scenario = self.what_if_scenario(
                scenario_name=f"移除麻醉师 {anes.id}",
                remove_resource_type='anesthesiologist',
                remove_resource_id=anes.id
            )
            scenarios.append(scenario)

        # 器械包场景（只分析多台器械）
        for inst in self.instruments:
            if inst.available_count > 1:
                scenario = self.what_if_scenario(
                    scenario_name=f"减少器械包 {inst.id} 一个单位",
                    remove_resource_type='instrument',
                    remove_resource_id=inst.id
                )
                scenarios.append(scenario)

        return scenarios

    def analyze(self) -> SensitivityAnalysisReport:
        """
        执行完整的敏感性分析

        返回:
            SensitivityAnalysisReport 完整报告
        """
        timestamp = datetime.now()

        # 分析资源松弛
        slacks = self.analyze_resource_slack()

        # 识别瓶颈资源
        bottleneck_resources = [s.resource_id for s in slacks if s.is_bottleneck]

        # 运行常见场景
        scenarios = self.run_common_scenarios()

        # 生成建议
        recommendations = self._generate_recommendations(slacks, scenarios)

        return SensitivityAnalysisReport(
            timestamp=timestamp,
            original_schedule_results=self.schedule_results,
            resource_slacks=slacks,
            what_if_scenarios=scenarios,
            bottleneck_resources=bottleneck_resources,
            recommendations=recommendations
        )

    def _generate_recommendations(
        self,
        slacks: List[ResourceSlack],
        scenarios: List[WhatIfScenario]
    ) -> List[str]:
        """根据分析结果生成改进建议"""
        recommendations = []

        # 基于瓶颈资源的建议
        bottleneck_types = {}
        for slack in slacks:
            if slack.is_bottleneck:
                if slack.resource_type not in bottleneck_types:
                    bottleneck_types[slack.resource_type] = []
                bottleneck_types[slack.resource_type].append(slack.resource_name)

        if 'room' in bottleneck_types:
            recommendations.append(
                f"手术室 {', '.join(bottleneck_types['room'])} 利用率较高，"
                f"建议优化排程或考虑增加手术室数量"
            )

        if 'nurse' in bottleneck_types:
            recommendations.append(
                f"护士 {', '.join(bottleneck_types['nurse'])} 工作负荷较大，"
                f"建议增加护士配置或优化人员排班"
            )

        if 'anesthesiologist' in bottleneck_types:
            recommendations.append(
                f"麻醉师 {', '.join(bottleneck_types['anesthesiologist'])} 为瓶颈，"
                f"建议适当增加麻醉师人手或优化手术顺序"
            )

        if 'instrument' in bottleneck_types:
            recommendations.append(
                f"器械包 {', '.join(bottleneck_types['instrument'])} 周转紧张，"
                f"建议增加器械包数量或缩短消毒-运输周期"
            )

        # 基于 What-If 场景的建议
        critical_scenarios = [s for s in scenarios if s.makespan_change > 30]
        if critical_scenarios:
            most_impactful = max(critical_scenarios, key=lambda x: x.makespan_change)
            recommendations.append(
                f"移除 {most_impactful.description.split(' ')[1]} 对排程影响最大 "
                f"(+{most_impactful.makespan_change} 分钟)，"
                f"建议作为重点保障对象"
            )

        # 基于松弛度的建议
        high_slack_resources = [s for s in slacks if s.slack_percentage > 30]
        if high_slack_resources:
            resource_names = [f"{s.resource_type}.{s.resource_name}" for s in high_slack_resources[:3]]
            recommendations.append(
                f"{', '.join(resource_names)} 存在较多冗余资源，"
                f"可考虑减少配置或调整排班提高利用率"
            )

        if not recommendations:
            recommendations.append("当前资源配置较为合理，排程效率良好")

        return recommendations

    def _calculate_makespan(self) -> int:
        """计算当前排程的 makespan"""
        if not self.schedule_results:
            return 480  # 默认8小时

        max_end = 0
        for result in self.schedule_results:
            if result.end_time:
                end_minutes = result.end_time.hour * 60 + result.end_time.minute
                max_end = max(max_end, end_minutes)
        return max_end if max_end > 0 else 480

    def _get_room_used_minutes(self, room_id: str) -> int:
        """获取手术室已使用分钟数"""
        total = 0
        for result in self.schedule_results:
            if result.room_id == room_id and result.end_time and result.start_time:
                start_minutes = result.start_time.hour * 60 + result.start_time.minute
                end_minutes = result.end_time.hour * 60 + result.end_time.minute
                total += (end_minutes - start_minutes)
        return total

    def _get_nurse_used_minutes(self, nurse_id: str) -> int:
        """获取护士已使用分钟数"""
        total = 0
        for result in self.schedule_results:
            if nurse_id in result.assigned_nurse_ids:
                if result.end_time and result.start_time:
                    start_minutes = result.start_time.hour * 60 + result.start_time.minute
                    end_minutes = result.end_time.hour * 60 + result.end_time.minute
                    total += (end_minutes - start_minutes)
        return total

    def _get_anesthesiologist_used_minutes(self, anes_id: str) -> int:
        """获取麻醉师已使用分钟数"""
        total = 0
        for result in self.schedule_results:
            if result.assigned_anesthesiologist_id == anes_id:
                if result.end_time and result.start_time:
                    start_minutes = result.start_time.hour * 60 + result.start_time.minute
                    end_minutes = result.end_time.hour * 60 + result.end_time.minute
                    total += (end_minutes - start_minutes)
        return total

    def _get_instrument_used_minutes(self, inst_id: str) -> int:
        """获取器械包已使用分钟数（含冷却时间）"""
        total = 0
        for result in self.schedule_results:
            if inst_id in result.assigned_instrument_ids:
                # 找到器械包获取冷却时间
                cooldown = 0
                for inst in self.instruments:
                    if inst.id == inst_id:
                        cooldown = inst.cooldown_minutes()
                        break
                if result.end_time and result.start_time:
                    start_minutes = result.start_time.hour * 60 + result.start_time.minute
                    end_minutes = result.end_time.hour * 60 + result.end_time.minute
                    total += (end_minutes - start_minutes + cooldown)
        return total


def analyze_sensitivity(
    surgeries: List[Surgery],
    operating_rooms: List[OperatingRoom],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    instruments: List[InstrumentSet],
    schedule_results: Optional[List[ScheduleResult]] = None
) -> SensitivityAnalysisReport:
    """
    便捷函数：执行敏感性分析

    参数:
        surgeries: 手术列表
        operating_rooms: 手术室列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        instruments: 器械包列表
        schedule_results: 现有排程结果（可选）

    返回:
        SensitivityAnalysisReport 报告
    """
    analyzer = SensitivityAnalyzer(
        surgeries=surgeries,
        operating_rooms=operating_rooms,
        nurses=nurses,
        anesthesiologists=anesthesiologists,
        instruments=instruments,
        schedule_results=schedule_results
    )
    return analyzer.analyze()
