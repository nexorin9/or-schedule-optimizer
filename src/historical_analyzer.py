"""
历史排程对比分析模块
支持导入历史排程数据，进行历史对比分析，生成对比报告。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from .data_loader import HistoricalSchedule, HistoricalComparisonReport


@dataclass
class RoomUtilization:
    """手术室利用率"""
    room_id: str
    total_available_minutes: int = 0
    total_used_minutes: int = 0

    @property
    def utilization_rate(self) -> float:
        if self.total_available_minutes == 0:
            return 0.0
        return self.total_used_minutes / self.total_available_minutes


@dataclass
class TurnaroundStats:
    """连台间隔统计"""
    room_id: str
    turnarounds: List[int] = field(default_factory=list)  # 各连台间隔（分钟）

    @property
    def avg_turnaround(self) -> float:
        if not self.turnarounds:
            return 0.0
        return sum(self.turnarounds) / len(self.turnarounds)

    @property
    def min_turnaround(self) -> int:
        return min(self.turnarounds) if self.turnarounds else 0

    @property
    def max_turnaround(self) -> int:
        return max(self.turnarounds) if self.turnarounds else 0


class HistoricalAnalyzer:
    """历史排程分析器"""

    def __init__(self, historical_schedules: List[HistoricalSchedule],
                 operating_room_available_hours: int = 10):
        """
        初始化历史分析器

        Args:
            historical_schedules: 历史排程列表
            operating_room_available_hours: 手术室可用时长（小时），默认10小时
        """
        self.historical_schedules = historical_schedules
        self.operating_room_available_minutes = operating_room_available_hours * 60

    def calculate_room_utilization(self) -> Dict[str, RoomUtilization]:
        """
        计算各手术室利用率

        Returns:
            Dict[room_id, RoomUtilization]
        """
        room_usage: Dict[str, int] = {}

        for schedule in self.historical_schedules:
            room_id = schedule.room_id
            duration = int((schedule.end_time - schedule.start_time).total_seconds() / 60)

            if room_id not in room_usage:
                room_usage[room_id] = 0
            room_usage[room_id] += duration

        result = {}
        for room_id, used_minutes in room_usage.items():
            result[room_id] = RoomUtilization(
                room_id=room_id,
                total_available_minutes=self.operating_room_available_minutes,
                total_used_minutes=used_minutes
            )

        return result

    def calculate_turnaround_stats(self) -> Dict[str, TurnaroundStats]:
        """
        计算各手术室连台间隔统计

        Returns:
            Dict[room_id, TurnaroundStats]
        """
        # 按手术室分组并按开始时间排序
        room_surgeries: Dict[str, List[HistoricalSchedule]] = {}
        for schedule in self.historical_schedules:
            room_id = schedule.room_id
            if room_id not in room_surgeries:
                room_surgeries[room_id] = []
            room_surgeries[room_id].append(schedule)

        # 计算每个手术室的连台间隔
        result = {}
        for room_id, surgeries in room_surgeries.items():
            surgeries.sort(key=lambda s: s.start_time)
            turnarounds = []
            for i in range(1, len(surgeries)):
                prev_end = surgeries[i - 1].end_time
                curr_start = surgeries[i].start_time
                gap = int((curr_start - prev_end).total_seconds() / 60)
                turnarounds.append(max(0, gap))

            result[room_id] = TurnaroundStats(room_id=room_id, turnarounds=turnarounds)

        return result

    def compare_schedules(
        self,
        current_results: List,
        historical_date: str,
        current_date: str
    ) -> HistoricalComparisonReport:
        """
        对比当前排程与历史排程

        Args:
            current_results: 当前排程结果列表
            historical_date: 历史排程日期
            current_date: 当前排程日期

        Returns:
            HistoricalComparisonReport
        """
        # 计算当前排程的手术室利用率
        current_room_usage: Dict[str, int] = {}
        current_surgery_times: Dict[str, Tuple[datetime, datetime]] = {}

        for result in current_results:
            room_id = result.room_id
            duration = int((result.end_time - result.start_time).total_seconds() / 60)

            if room_id not in current_room_usage:
                current_room_usage[room_id] = 0
            current_room_usage[room_id] += duration

            current_surgery_times[result.surgery_id] = (result.start_time, result.end_time)

        # 计算历史排程的手术室利用率
        historical_room_usage: Dict[str, int] = {}
        historical_surgery_times: Dict[str, Tuple[datetime, datetime]] = {}

        for schedule in self.historical_schedules:
            room_id = schedule.room_id
            duration = int((schedule.end_time - schedule.start_time).total_seconds() / 60)

            if room_id not in historical_room_usage:
                historical_room_usage[room_id] = 0
            historical_room_usage[room_id] += duration

            historical_surgery_times[schedule.surgery_id] = (schedule.start_time, schedule.end_time)

        # 计算利用率变化
        room_utilization_change = {}
        all_rooms = set(current_room_usage.keys()) | set(historical_room_usage.keys())

        for room_id in all_rooms:
            current_util = current_room_usage.get(room_id, 0) / self.operating_room_available_minutes
            historical_util = historical_room_usage.get(room_id, 0) / self.operating_room_available_minutes

            room_utilization_change[room_id] = {
                "current": round(current_util * 100, 1),
                "historical": round(historical_util * 100, 1),
                "change": round((current_util - historical_util) * 100, 1)
            }

        # 计算总延误变化
        current_total_delay = sum(
            max(0, int((end - start).total_seconds() / 60 - 90))  # 假设计划90分钟
            for _, (start, end) in current_surgery_times.items()
        )

        historical_total_delay = sum(
            max(0, schedule.delay_minutes)
            for schedule in self.historical_schedules
            if schedule.delay_minutes > 0
        )

        # 计算手术时间变化（相比历史）
        surgeries_earlier = 0
        surgeries_later = 0
        surgeries_same = 0

        for surgery_id, (current_time) in current_surgery_times.items():
            if surgery_id in historical_surgery_times:
                hist_time = historical_surgery_times[surgery_id]
                # 比较开始时间
                current_start = current_time[0]
                hist_start = hist_time[0]

                # 简化比较：只看同一天的相对变化
                time_diff = int((hist_start - current_start).total_seconds() / 60)
                if time_diff > 5:
                    surgeries_earlier += 1
                elif time_diff < -5:
                    surgeries_later += 1
                else:
                    surgeries_same += 1

        # 生成发现
        findings = []

        # 利用率变化发现
        for room_id, util in room_utilization_change.items():
            change = util["change"]
            if change > 5:
                findings.append(f"手术室 {room_id} 利用率提升 {change}%（历史: {util['historical']}%，当前: {util['current']}%）")
            elif change < -5:
                findings.append(f"手术室 {room_id} 利用率下降 {abs(change)}%（历史: {util['historical']}%，当前: {util['current']}%）")

        # 延误变化发现
        delay_change = historical_total_delay - current_total_delay
        if delay_change > 10:
            findings.append(f"当前排程总延误减少约 {delay_change} 分钟，效率提升")
        elif delay_change < -10:
            findings.append(f"当前排程总延误增加约 {abs(delay_change)} 分钟，需关注")

        # 连台间隔变化
        hist_turnaround = self.calculate_turnaround_stats()
        if hist_turnaround:
            for room_id, stats in hist_turnaround.items():
                if stats.avg_turnaround > 30:
                    findings.append(f"手术室 {room_id} 历史平均连台间隔 {stats.avg_turnaround:.0f} 分钟，可能存在瓶颈")

        return HistoricalComparisonReport(
            current_date=current_date,
            historical_date=historical_date,
            total_surgeries=len(current_results),
            room_utilization_change=room_utilization_change,
            avg_turnaround_change=0.0,  # 简化版
            total_delay_change=delay_change,
            surgeries_earlier=surgeries_earlier,
            surgeries_later=surgeries_later,
            surgeries_same=surgeries_same,
            findings=findings
        )

    def get_text_report(self, report: HistoricalComparisonReport) -> str:
        """
        生成文本格式的对比报告

        Args:
            report: 历史对比报告

        Returns:
            格式化的文本报告
        """
        lines = []
        lines.append("=" * 60)
        lines.append("  历史排程对比分析报告")
        lines.append("=" * 60)
        lines.append(f"  当前日期: {report.current_date}")
        lines.append(f"  对比历史: {report.historical_date}")
        lines.append(f"  手术总数: {report.total_surgeries}")
        lines.append("")

        lines.append("-" * 60)
        lines.append("  手术室利用率对比")
        lines.append("-" * 60)

        for room_id, util in sorted(report.room_utilization_change.items()):
            change_str = f"+{util['change']}%" if util['change'] >= 0 else f"{util['change']}%"
            lines.append(f"  {room_id}: 历史 {util['historical']}% -> 当前 {util['current']}% ({change_str})")

        lines.append("")
        lines.append("-" * 60)
        lines.append("  排程时间变化")
        lines.append("-" * 60)
        lines.append(f"  提前完成: {report.surgeries_earlier} 台")
        lines.append(f"  延后完成: {report.surgeries_later} 台")
        lines.append(f"  基本一致: {report.surgeries_same} 台")
        lines.append(f"  延误变化: {report.total_delay_change} 分钟")

        if report.findings:
            lines.append("")
            lines.append("-" * 60)
            lines.append("  分析发现")
            lines.append("-" * 60)
            for finding in report.findings:
                lines.append(f"  • {finding}")

        lines.append("")
        lines.append("=" * 60)

        return "\n".join(lines)


def compare_with_historical(
    current_results: List,
    historical_schedules: List[HistoricalSchedule],
    historical_date: str,
    current_date: Optional[str] = None,
    operating_room_available_hours: int = 10
) -> Tuple[HistoricalComparisonReport, str]:
    """
    对比当前排程与历史排程的便捷函数

    Args:
        current_results: 当前排程结果列表
        historical_schedules: 历史排程列表
        historical_date: 历史排程日期
        current_date: 当前日期（默认当天）
        operating_room_available_hours: 手术室可用时长（小时）

    Returns:
        (HistoricalComparisonReport, text_report) 元组
    """
    if current_date is None:
        current_date = datetime.now().strftime("%Y-%m-%d")

    analyzer = HistoricalAnalyzer(
        historical_schedules=historical_schedules,
        operating_room_available_hours=operating_room_available_hours
    )

    report = analyzer.compare_schedules(
        current_results=current_results,
        historical_date=historical_date,
        current_date=current_date
    )

    text_report = analyzer.get_text_report(report)

    return report, text_report