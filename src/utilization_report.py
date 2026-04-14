"""
手术室资源利用率分析报告
计算手术室、器械包、护士、麻醉师的利用率，生成文本报告。
"""

from datetime import datetime, time, timedelta
from typing import List, Dict, Optional
from dataclasses import dataclass

from .models import ScheduleResult, OperatingRoom, InstrumentSet, Nurse, Anesthesiologist


@dataclass
class UtilizationReport:
    """利用率报告"""
    timestamp: datetime
    room_utilization: Dict[str, float]  # room_id -> utilization rate (0-1)
    instrument_utilization: Dict[str, float]  # instrument_id -> utilization rate
    nurse_utilization: Dict[str, float]  # nurse_id -> utilization rate
    anesthesiologist_utilization: Dict[str, float]  # anesthesiologist_id -> utilization rate
    total_surgery_time: int  # 总手术时长（分钟）
    total_available_time: int  # 总可用时间（分钟）
    makespan: int  # 总完成时间（分钟）

    def generate_text_report(
        self,
        room_names: Dict[str, str],
        instrument_names: Dict[str, str],
        nurse_names: Dict[str, str],
        anesthesiologist_names: Dict[str, str]
    ) -> str:
        """
        生成文本格式的利用率报告

        参数:
            room_names: 手术室ID到名称的映射
            instrument_names: 器械ID到名称的映射
            nurse_names: 护士ID到名称的映射
            anesthesiologist_names: 麻醉师ID到名称的映射
        """
        lines = []
        lines.append("=" * 60)
        lines.append("手术室资源利用率分析报告")
        lines.append(f"生成时间: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 60)
        lines.append("")

        # 摘要
        lines.append("【摘要统计】")
        lines.append(f"  总手术时长: {self.total_surgery_time} 分钟 ({self.total_surgery_time / 60:.1f} 小时)")
        lines.append(f"  总完成时间: {self.makespan} 分钟 ({self.makespan / 60:.1f} 小时)")
        lines.append(f"  整体效率: {self.total_surgery_time / self.makespan * 100:.1f}%" if self.makespan > 0 else "  整体效率: N/A")
        lines.append("")

        # 手术室利用率
        lines.append("【手术室利用率】")
        if not self.room_utilization:
            lines.append("  无数据")
        else:
            for room_id, util in sorted(self.room_utilization.items(), key=lambda x: x[1], reverse=True):
                room_name = room_names.get(room_id, room_id)
                bar = self._utilization_bar(util)
                lines.append(f"  {room_name}: {util * 100:5.1f}% {bar}")
        lines.append("")

        # 器械包利用率
        lines.append("【器械包利用率】")
        if not self.instrument_utilization:
            lines.append("  无数据")
        else:
            for inst_id, util in sorted(self.instrument_utilization.items(), key=lambda x: x[1], reverse=True):
                inst_name = instrument_names.get(inst_id, inst_id)
                bar = self._utilization_bar(util)
                lines.append(f"  {inst_name}: {util * 100:5.1f}% {bar}")
        lines.append("")

        # 护士利用率
        lines.append("【护士利用率】")
        if not self.nurse_utilization:
            lines.append("  无数据")
        else:
            for nurse_id, util in sorted(self.nurse_utilization.items(), key=lambda x: x[1], reverse=True):
                nurse_name = nurse_names.get(nurse_id, nurse_id)
                bar = self._utilization_bar(util)
                lines.append(f"  {nurse_name}: {util * 100:5.1f}% {bar}")
        lines.append("")

        # 麻醉师利用率
        lines.append("【麻醉师利用率】")
        if not self.anesthesiologist_utilization:
            lines.append("  无数据")
        else:
            for anes_id, util in sorted(self.anesthesiologist_utilization.items(), key=lambda x: x[1], reverse=True):
                anes_name = anesthesiologist_names.get(anes_id, anes_id)
                bar = self._utilization_bar(util)
                lines.append(f"  {anes_name}: {util * 100:5.1f}% {bar}")
        lines.append("")

        lines.append("=" * 60)
        return "\n".join(lines)

    @staticmethod
    def _utilization_bar(rate: float, width: int = 20) -> str:
        """生成利用率条形图"""
        filled = int(rate * width)
        empty = width - filled
        return "[" + "=" * filled + "-" * empty + "]"


def calculate_room_utilization(
    results: List[ScheduleResult],
    rooms: List[OperatingRoom],
    makespan: int
) -> Dict[str, float]:
    """
    计算每间手术室的利用率

    利用率 = 手术室占用时长 / 总可用时长

    参数:
        results: 排程结果列表
        rooms: 手术室列表
        makespan: 总完成时间（分钟）

    返回:
        手术室利用率字典 {room_id: utilization_rate}
    """
    if makespan <= 0:
        return {room.id: 0.0 for room in rooms}

    utilization = {}

    for room in rooms:
        # 计算该手术室被占用的总时长
        total_used = 0
        for result in results:
            if result.room_id == room.id:
                if result.start_time and result.end_time:
                    # 计算占用时长（分钟）
                    duration = (result.end_time - result.start_time).total_seconds() / 60
                    total_used += duration

        utilization[room.id] = total_used / makespan

    return utilization


def calculate_instrument_utilization(
    results: List[ScheduleResult],
    instruments: List[InstrumentSet],
    makespan: int
) -> Dict[str, float]:
    """
    计算每个器械包的利用率

    利用率 = (手术时长 + 消毒冷却时长) / 总时间

    参数:
        results: 排程结果列表
        instruments: 器械包列表
        makespan: 总完成时间（分钟）

    返回:
        器械包利用率字典 {instrument_id: utilization_rate}
    """
    if makespan <= 0:
        return {inst.id: 0.0 for inst in instruments}

    utilization = {}

    for inst in instruments:
        total_used = 0
        cooldown = inst.cooldown_minutes()

        for result in results:
            if inst.id in result.assigned_instrument_ids:
                if result.start_time and result.end_time:
                    # 手术时长 + 消毒冷却时长
                    surgery_duration = (result.end_time - result.start_time).total_seconds() / 60
                    total_used += surgery_duration + cooldown

        utilization[inst.id] = total_used / makespan

    return utilization


def calculate_staff_utilization(
    results: List[ScheduleResult],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    makespan: int
) -> tuple[Dict[str, float], Dict[str, float]]:
    """
    计算护士和麻醉师的工作时长利用率

    利用率 = 工作时长 / 总可用时长

    参数:
        results: 排程结果列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        makespan: 总完成时间（分钟）

    返回:
        (护士利用率字典, 麻醉师利用率字典)
    """
    if makespan <= 0:
        return (
            {n.id: 0.0 for n in nurses},
            {a.id: 0.0 for a in anesthesiologists}
        )

    nurse_util = {}
    for nurse in nurses:
        total_used = 0
        for result in results:
            if nurse.id in result.assigned_nurse_ids:
                if result.start_time and result.end_time:
                    duration = (result.end_time - result.start_time).total_seconds() / 60
                    total_used += duration
        nurse_util[nurse.id] = total_used / makespan

    anes_util = {}
    for anes in anesthesiologists:
        total_used = 0
        for result in results:
            if result.assigned_anesthesiologist_id == anes.id:
                if result.start_time and result.end_time:
                    duration = (result.end_time - result.start_time).total_seconds() / 60
                    total_used += duration
        anes_util[anes.id] = total_used / makespan

    return nurse_util, anes_util


def generate_utilization_report(
    results: List[ScheduleResult],
    rooms: List[OperatingRoom],
    instruments: List[InstrumentSet],
    nurses: List[Nurse],
    anesthesiologists: List[Anesthesiologist],
    makespan: int
) -> UtilizationReport:
    """
    生成完整的资源利用率报告

    参数:
        results: 排程结果列表
        rooms: 手术室列表
        instruments: 器械包列表
        nurses: 护士列表
        anesthesiologists: 麻醉师列表
        makespan: 总完成时间（分钟）

    返回:
        UtilizationReport 对象
    """
    # 计算各项利用率
    room_util = calculate_room_utilization(results, rooms, makespan)
    instrument_util = calculate_instrument_utilization(results, instruments, makespan)
    nurse_util, anes_util = calculate_staff_utilization(results, nurses, anesthesiologists, makespan)

    # 计算总手术时长
    total_surgery_time = 0
    for result in results:
        if result.start_time and result.end_time:
            total_surgery_time += (result.end_time - result.start_time).total_seconds() / 60

    return UtilizationReport(
        timestamp=datetime.now(),
        room_utilization=room_util,
        instrument_utilization=instrument_util,
        nurse_utilization=nurse_util,
        anesthesiologist_utilization=anes_util,
        total_surgery_time=int(total_surgery_time),
        total_available_time=makespan,
        makespan=makespan
    )
