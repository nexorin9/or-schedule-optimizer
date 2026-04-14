"""
连台间隔分析模块
计算手术室连台间隔时间，识别瓶颈环节，生成改进建议。
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from collections import defaultdict

from .models import ScheduleResult, Surgery, InstrumentSet


@dataclass
class TurnaroundResult:
    """单次连台间隔结果"""
    room_id: str
    previous_surgery_id: str
    next_surgery_id: str
    previous_end_time: datetime
    next_start_time: datetime
    turnaround_minutes: int
    bottleneck_reason: Optional[str] = None  # 瓶颈原因（如器械消毒、护士转场等）


@dataclass
class RoomTurnaroundSummary:
    """手术室连台间隔汇总"""
    room_id: str
    total_turnaround_minutes: int
    average_turnaround_minutes: float
    max_turnaround_minutes: int
    min_turnaround_minutes: int
    num_turnarounds: int  # 连台次数
    turnaround_details: List[TurnaroundResult] = field(default_factory=list)


@dataclass
class BottleneckAnalysis:
    """瓶颈分析结果"""
    instrument_id: str
    instrument_name: str
    bottleneck_count: int  # 导致瓶颈的次数
    total_cooldown_minutes: int  # 该器械总冷却时间
    utilization_rate: float  # 使用率
    suggestion: str  # 改进建议


@dataclass
class TurnaroundReport:
    """连台间隔分析报告"""
    overall_average_minutes: float
    total_turnaround_minutes: int
    total_turnarounds: int
    room_summaries: Dict[str, RoomTurnaroundSummary] = field(default_factory=dict)
    bottlenecks: List[BottleneckAnalysis] = field(default_factory=list)
    improvement_suggestions: List[str] = field(default_factory=list)


class TurnaroundAnalyzer:
    """
    手术室连台间隔时间分析器

    连台间隔定义：一台手术结束到下一台手术开始的时间间隔。
    正常间隔时间：15-30分钟（包含上一台手术收拾、消毒、下一台手术准备）
    过长间隔：超过30分钟，需要分析原因

    瓶颈识别：
    1. 器械消毒时间过长
    2. 护士/麻醉师转场时间过长
    3. 手术室准备时间过长
    """

    def __init__(
        self,
        schedule_results: List[ScheduleResult],
        surgeries: List[Surgery],
        instruments: List[InstrumentSet],
        cooldown_threshold_minutes: int = 30
    ):
        """
        初始化分析器

        参数:
            schedule_results: 排程结果列表
            surgeries: 手术列表（用于获取器械需求）
            instruments: 器械包列表
            cooldown_threshold_minutes: 冷却阈值，超过此值认为存在瓶颈（默认30分钟）
        """
        self.schedule_results = schedule_results
        self.surgeries = {s.id: s for s in surgeries}
        self.instruments = {i.id: i for i in instruments}
        self.cooldown_threshold = cooldown_threshold_minutes

    def calculate_turnaround_times(self) -> Dict[str, RoomTurnaroundSummary]:
        """
        计算各手术室的连台间隔时间

        返回:
            Dict[str, RoomTurnaroundSummary]: 按手术室ID索引的汇总
        """
        # 按手术室分组，按时间排序
        room_schedules: Dict[str, List[ScheduleResult]] = defaultdict(list)
        for result in self.schedule_results:
            if result.start_time and result.end_time:
                room_schedules[result.room_id].append(result)

        # 对每个手术室的手术按开始时间排序
        for room_id in room_schedules:
            room_schedules[room_id].sort(key=lambda x: x.start_time)

        room_summaries: Dict[str, RoomTurnaroundSummary] = {}

        for room_id, schedules in room_schedules.items():
            turnaround_details: List[TurnaroundResult] = []
            total_turnaround = 0
            max_turnaround = 0
            min_turnaround = float('inf')

            # 计算相邻手术的间隔
            for i in range(len(schedules) - 1):
                current = schedules[i]
                next_surgery = schedules[i + 1]

                if current.end_time and next_surgery.start_time:
                    # 计算间隔（分钟）
                    delta = next_surgery.start_time - current.end_time
                    turnaround_minutes = int(delta.total_seconds() / 60)

                    if turnaround_minutes >= 0:  # 忽略负间隔（重叠）
                        turnaround_details.append(TurnaroundResult(
                            room_id=room_id,
                            previous_surgery_id=current.surgery_id,
                            next_surgery_id=next_surgery.surgery_id,
                            previous_end_time=current.end_time,
                            next_start_time=next_surgery.start_time,
                            turnaround_minutes=turnaround_minutes
                        ))
                        total_turnaround += turnaround_minutes
                        max_turnaround = max(max_turnaround, turnaround_minutes)
                        min_turnaround = min(min_turnaround, turnaround_minutes)

            num_turnarounds = len(turnaround_details)
            avg_turnaround = total_turnaround / num_turnarounds if num_turnarounds > 0 else 0

            room_summaries[room_id] = RoomTurnaroundSummary(
                room_id=room_id,
                total_turnaround_minutes=total_turnaround,
                average_turnaround_minutes=round(avg_turnaround, 1),
                max_turnaround_minutes=max_turnaround if num_turnarounds > 0 else 0,
                min_turnaround_minutes=min_turnaround if num_turnarounds > 0 else 0,
                num_turnarounds=num_turnarounds,
                turnaround_details=turnaround_details
            )

        return room_summaries

    def identify_bottleneck_instruments(
        self,
        room_summaries: Dict[str, RoomTurnaroundSummary]
    ) -> List[BottleneckAnalysis]:
        """
        识别导致连台间隔过长的瓶颈器械

        策略：
        1. 找出超过阈值的连台间隔
        2. 分析该间隔涉及的手术使用了哪些器械
        3. 统计各器械导致的瓶颈次数
        4. 结合器械的消毒时长计算总冷却时间

        参数:
            room_summaries: 连台间隔汇总

        返回:
            List[BottleneckAnalysis]: 瓶颈器械列表，按瓶颈次数降序
        """
        # 统计每个器械导致的瓶颈次数
        instrument_bottleneck_count: Dict[str, int] = defaultdict(int)
        instrument_cooldown_total: Dict[str, int] = defaultdict(int)
        instrument_usage_count: Dict[str, int] = defaultdict(int)

        # 用于记录使用了哪些器械的手术
        surgery_instruments: Dict[str, List[str]] = {}
        for result in self.schedule_results:
            if result.assigned_instrument_ids:
                surgery_instruments[result.surgery_id] = result.assigned_instrument_ids

        # 分析每个超长间隔
        for room_id, summary in room_summaries.items():
            for detail in summary.turnaround_details:
                if detail.turnaround_minutes > self.cooldown_threshold:
                    # 找出超长间隔对应的前后手术
                    prev_surgery_id = detail.previous_surgery_id
                    next_surgery_id = detail.next_surgery_id

                    # 获取涉及的器械
                    prev_instruments = surgery_instruments.get(prev_surgery_id, [])
                    next_instruments = surgery_instruments.get(next_surgery_id, [])

                    # 找出共同使用的器械（复用器械会导致等待）
                    shared_instruments = set(prev_instruments) & set(next_instruments)

                    # 如果有共享器械，很可能是瓶颈
                    for inst_id in shared_instruments:
                        instrument_bottleneck_count[inst_id] += 1
                        if inst_id in self.instruments:
                            instrument_cooldown_total[inst_id] += (
                                self.instruments[inst_id].cooldown_minutes()
                            )

                    # 统计器械使用次数（用于计算利用率）
                    for inst_id in prev_instruments:
                        instrument_usage_count[inst_id] += 1
                    for inst_id in next_instruments:
                        instrument_usage_count[inst_id] += 1

        # 构建瓶颈分析结果
        bottlenecks: List[BottleneckAnalysis] = []
        total_surgeries = len(self.schedule_results)

        for inst_id, count in instrument_bottleneck_count.items():
            if inst_id in self.instruments:
                instrument = self.instruments[inst_id]
                total_usage = instrument_usage_count.get(inst_id, 1)
                utilization = total_usage / max(total_surgeries, 1)

                # 生成改进建议
                if count >= 3:
                    suggestion = (
                        f"【高优先级】器械「{instrument.name}」频繁成为瓶颈，"
                        f"建议增加 {max(1, count // 3)} 套以缓解消毒等待"
                    )
                elif count >= 1:
                    suggestion = (
                        f"器械「{instrument.name}」存在一定等待，"
                        f"可考虑增加备用器械或优化消毒流程"
                    )
                else:
                    suggestion = "监控使用情况，确认是否需要优化"

                bottlenecks.append(BottleneckAnalysis(
                    instrument_id=inst_id,
                    instrument_name=instrument.name,
                    bottleneck_count=count,
                    total_cooldown_minutes=instrument_cooldown_total.get(inst_id, 0),
                    utilization_rate=round(utilization, 2),
                    suggestion=suggestion
                ))

        # 按瓶颈次数降序排列
        bottlenecks.sort(key=lambda x: x.bottleneck_count, reverse=True)
        return bottlenecks

    def generate_improvement_suggestions(
        self,
        room_summaries: Dict[str, RoomTurnaroundSummary],
        bottlenecks: List[BottleneckAnalysis]
    ) -> List[str]:
        """
        根据分析结果生成改进建议

        参数:
            room_summaries: 连台间隔汇总
            bottlenecks: 瓶颈器械列表

        返回:
            List[str]: 改进建议列表
        """
        suggestions: List[str] = []

        # 分析整体情况
        all_turnarounds = []
        for summary in room_summaries.values():
            all_turnarounds.extend(summary.turnaround_details)

        if not all_turnarounds:
            suggestions.append("当前排程数据不足，无法生成改进建议")
            return suggestions

        # 计算整体统计
        overall_avg = sum(t.turnaround_minutes for t in all_turnarounds) / len(all_turnarounds)
        excessive_count = sum(
            1 for t in all_turnarounds
            if t.turnaround_minutes > self.cooldown_threshold
        )

        # 生成整体建议
        if overall_avg > self.cooldown_threshold:
            suggestions.append(
                f"⚠️ 当前平均连台间隔 {overall_avg:.1f} 分钟，超过建议阈值 {self.cooldown_threshold} 分钟"
            )
            suggestions.append("建议：优化手术室排程策略，减少非必要等待")
        else:
            suggestions.append(
                f"✓ 当前平均连台间隔 {overall_avg:.1f} 分钟，在合理范围内"
            )

        # 超长间隔占比
        excessive_ratio = excessive_count / len(all_turnarounds) * 100
        if excessive_ratio > 30:
            suggestions.append(
                f"⚠️ 超长间隔（>{self.cooldown_threshold}min）占比 {excessive_ratio:.0f}%，"
                "建议重点关注手术室协调流程"
            )
        elif excessive_ratio > 0:
            suggestions.append(
                f"○ 超长间隔（>{self.cooldown_threshold}min）占比 {excessive_ratio:.0f}%，"
                "整体可控但仍有优化空间"
            )

        # 找出间隔最长的手术室
        worst_rooms = sorted(
            room_summaries.items(),
            key=lambda x: x[1].average_turnaround_minutes,
            reverse=True
        )[:2]

        for room_id, summary in worst_rooms:
            if summary.average_turnaround_minutes > self.cooldown_threshold:
                suggestions.append(
                    f"• 手术室 {room_id} 平均间隔 {summary.average_turnaround_minutes} 分钟，"
                    f"最高 {summary.max_turnaround_minutes} 分钟，需重点优化"
                )

        # 器械瓶颈建议
        if bottlenecks:
            suggestions.append("")
            suggestions.append("【器械优化建议】")
            for bottleneck in bottlenecks[:3]:  # 只显示前3个
                suggestions.append(f"• {bottleneck.suggestion}")

        # 流程优化建议
        suggestions.append("")
        suggestions.append("【流程优化建议】")
        suggestions.append("1. 术前准备前置：消毒包提前 30 分钟送达手术室")
        suggestions.append("2. 并行准备：下一台手术的护士和麻醉师可提前到场准备")
        suggestions.append("3. 实时协调：建立手术室协调群，及时通报进度调整")
        suggestions.append("4. 器械保障：与消毒供应室建立快速通道机制")

        return suggestions

    def analyze(self) -> TurnaroundReport:
        """
        执行完整分析

        返回:
            TurnaroundReport: 完整的连台间隔分析报告
        """
        # 计算连台间隔
        room_summaries = self.calculate_turnaround_times()

        # 识别瓶颈器械
        bottlenecks = self.identify_bottleneck_instruments(room_summaries)

        # 生成改进建议
        improvement_suggestions = self.generate_improvement_suggestions(
            room_summaries, bottlenecks
        )

        # 计算整体统计
        all_details = []
        for summary in room_summaries.values():
            all_details.extend(summary.turnaround_details)

        total_turnaround = sum(d.turnaround_minutes for d in all_details)
        total_turnarounds = len(all_details)
        overall_avg = (
            total_turnaround / total_turnarounds
            if total_turnarounds > 0 else 0
        )

        return TurnaroundReport(
            overall_average_minutes=round(overall_avg, 1),
            total_turnaround_minutes=total_turnaround,
            total_turnarounds=total_turnarounds,
            room_summaries=room_summaries,
            bottlenecks=bottlenecks,
            improvement_suggestions=improvement_suggestions
        )

    def get_turnaround_text_report(self, report: TurnaroundReport) -> str:
        """
        生成文本格式的分析报告

        参数:
            report: 分析报告

        返回:
            str: 格式化的文本报告
        """
        lines = []
        lines.append("=" * 60)
        lines.append("手术室连台间隔分析报告")
        lines.append("=" * 60)
        lines.append("")

        # 整体统计
        lines.append("【整体统计】")
        lines.append(f"  总连台次数: {report.total_turnarounds}")
        lines.append(f"  总间隔时间: {report.total_turnaround_minutes} 分钟")
        lines.append(f"  平均间隔: {report.overall_average_minutes} 分钟")
        lines.append("")

        # 各手术室明细
        lines.append("【各手术室明细】")
        for room_id in sorted(report.room_summaries.keys()):
            summary = report.room_summaries[room_id]
            lines.append(f"  手术室 {room_id}:")
            lines.append(f"    连台次数: {summary.num_turnarounds}")
            lines.append(f"    平均间隔: {summary.average_turnaround_minutes} 分钟")
            lines.append(f"    最大间隔: {summary.max_turnaround_minutes} 分钟")
            lines.append(f"    最小间隔: {summary.min_turnaround_minutes} 分钟")
            lines.append("")

        # 瓶颈器械
        if report.bottlenecks:
            lines.append("【瓶颈器械 TOP 5】")
            for i, b in enumerate(report.bottlenecks[:5], 1):
                lines.append(f"  {i}. {b.instrument_name} (ID: {b.instrument_id})")
                lines.append(f"     瓶颈次数: {b.bottleneck_count}, 冷却总时长: {b.total_cooldown_minutes}min")
                lines.append(f"     利用率: {b.utilization_rate:.0%}")
            lines.append("")

        # 改进建议
        lines.append("【改进建议】")
        for suggestion in report.improvement_suggestions:
            lines.append(f"  {suggestion}")
        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)


def analyze_turnaround(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery],
    instruments: List[InstrumentSet],
    cooldown_threshold_minutes: int = 30
) -> TurnaroundReport:
    """
    便捷函数：执行连台间隔分析

    参数:
        schedule_results: 排程结果列表
        surgeries: 手术列表
        instruments: 器械包列表
        cooldown_threshold_minutes: 冷却阈值

    返回:
        TurnaroundReport: 分析报告
    """
    analyzer = TurnaroundAnalyzer(
        schedule_results=schedule_results,
        surgeries=surgeries,
        instruments=instruments,
        cooldown_threshold_minutes=cooldown_threshold_minutes
    )
    return analyzer.analyze()