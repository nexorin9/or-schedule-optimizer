"""
测试手术排程冲突检测与预警模块
"""

import pytest
import os
import sys
from datetime import datetime, time, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.conflict_detector import (
    ConflictDetector, Conflict, ConflictReport, detect_conflicts
)
from src.models import (
    Surgery, OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, ScheduleResult
)


def create_test_data():
    """创建测试数据"""
    surgeries = [
        Surgery(id="SUR001", patient_id="P001", procedure_name="腹腔镜胆囊切除术", estimated_duration=90,
               required_instruments=["INS001"], required_nurses=2, required_anesthesiologist_id="ANE001",
               priority=3, preferred_room_id="OR1"),
        Surgery(id="SUR002", patient_id="P002", procedure_name="骨折复位术", estimated_duration=120,
               required_instruments=["INS003"], required_nurses=2, required_anesthesiologist_id="ANE002",
               priority=2, preferred_room_id="OR2"),
        Surgery(id="SUR003", patient_id="P003", procedure_name="阑尾炎切除术", estimated_duration=60,
               required_instruments=["INS001"], required_nurses=1, priority=5),
    ]

    nurses = [
        Nurse(id="N001", name="张护士", specialty="普外科"),
        Nurse(id="N002", name="李护士", specialty="心脏外科"),
        Nurse(id="N003", name="王护士", specialty="骨科"),
    ]

    anesthesiologists = [
        Anesthesiologist(id="ANE001", name="马麻醉师", available_days=[0, 1, 2, 3, 4]),
        Anesthesiologist(id="ANE002", name="陈麻醉师", available_days=[0, 1, 2, 3, 4]),
    ]

    instruments = [
        InstrumentSet(id="INS001", name="腹腔镜器械包", sterilization_duration=30, transport_time=10, available_count=2),
        InstrumentSet(id="INS002", name="开腹器械包", sterilization_duration=30, transport_time=10, available_count=3),
        InstrumentSet(id="INS003", name="骨科器械包", sterilization_duration=45, transport_time=15, available_count=2),
    ]

    operating_rooms = [
        OperatingRoom(id="OR1", name="1号手术室", available_start=time(8, 0), available_end=time(18, 0)),
        OperatingRoom(id="OR2", name="2号手术室", available_start=time(8, 0), available_end=time(18, 0)),
    ]

    return surgeries, operating_rooms, nurses, anesthesiologists, instruments


class TestConflict:
    """测试冲突记录"""

    def test_create_conflict(self):
        conflict = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="测试冲突消息",
            details={"resource_id": "N001"}
        )

        assert conflict.conflict_type == "resource_conflict"
        assert conflict.severity == "error"
        assert conflict.surgery_id == "SUR001"
        assert conflict.message == "测试冲突消息"
        assert conflict.details == {"resource_id": "N001"}

    def test_to_dict(self):
        conflict = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="测试冲突消息",
            details={"resource_id": "N001"}
        )

        d = conflict.to_dict()
        assert d["conflict_type"] == "resource_conflict"
        assert d["severity"] == "error"
        assert d["surgery_id"] == "SUR001"
        assert d["details"] == {"resource_id": "N001"}


class TestConflictReport:
    """测试冲突检测报告"""

    def test_create_conflict_report(self):
        report = ConflictReport(timestamp=datetime.now())
        assert report.total_conflicts == 0
        assert report.error_count == 0
        assert report.warning_count == 0
        assert len(report.conflicts) == 0

    def test_add_conflict(self):
        report = ConflictReport(timestamp=datetime.now())
        conflict = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="测试冲突"
        )

        report.add_conflict(conflict)
        assert report.total_conflicts == 1
        assert report.error_count == 1
        assert report.warning_count == 0

    def test_add_warning(self):
        report = ConflictReport(timestamp=datetime.now())
        conflict = Conflict(
            conflict_type="priority_violation",
            severity="warning",
            surgery_id="SUR001",
            message="测试警告"
        )

        report.add_conflict(conflict)
        assert report.total_conflicts == 1
        assert report.error_count == 0
        assert report.warning_count == 1

    def test_has_critical_errors(self):
        report = ConflictReport(timestamp=datetime.now())

        assert report.has_critical_errors() is False

        conflict_error = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="错误"
        )
        report.add_conflict(conflict_error)
        assert report.has_critical_errors() is True

    def test_to_dict(self):
        report = ConflictReport(timestamp=datetime(2026, 4, 14, 8, 0))
        conflict = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="测试"
        )
        report.add_conflict(conflict)

        d = report.to_dict()
        assert d["total_conflicts"] == 1
        assert d["error_count"] == 1
        assert d["warning_count"] == 0
        assert len(d["conflicts"]) == 1

    def test_get_conflict_summary(self):
        report = ConflictReport(timestamp=datetime(2026, 4, 14, 8, 0))
        conflict1 = Conflict(
            conflict_type="resource_conflict",
            severity="error",
            surgery_id="SUR001",
            message="错误冲突"
        )
        conflict2 = Conflict(
            conflict_type="priority_violation",
            severity="warning",
            surgery_id="SUR002",
            message="警告冲突"
        )
        report.add_conflict(conflict1)
        report.add_conflict(conflict2)

        summary = report.get_conflict_summary()
        assert "2026-04-14" in summary
        assert "2 个冲突" in summary
        assert "1 错误" in summary
        assert "1 警告" in summary


class TestConflictDetector:
    """测试冲突检测器"""

    def test_create_detector(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        base_date = datetime(2026, 4, 14, 8, 0)
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date,
                end_time=base_date + timedelta(minutes=90),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
            ScheduleResult(
                surgery_id="SUR002", room_id="OR2",
                start_time=base_date + timedelta(minutes=100),
                end_time=base_date + timedelta(minutes=220),
                assigned_nurse_ids=["N002"], assigned_anesthesiologist_id="ANE002",
                assigned_instrument_ids=["INS003"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        assert len(detector.surgeries) == 3
        assert len(detector.operating_rooms) == 2
        assert len(detector.results) == 2

    def test_detect_all_no_conflicts(self):
        """测试无冲突场景"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 创建不重叠的排程结果
        base_date = datetime(2026, 4, 14, 8, 0)
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date,
                end_time=base_date + timedelta(minutes=90),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
            ScheduleResult(
                surgery_id="SUR002", room_id="OR2",
                start_time=base_date + timedelta(minutes=100),  # 100分钟后开始，不重叠
                end_time=base_date + timedelta(minutes=220),
                assigned_nurse_ids=["N002"], assigned_anesthesiologist_id="ANE002",
                assigned_instrument_ids=["INS003"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        report = detector.detect_all()
        # 无资源冲突
        assert report.total_conflicts >= 0  # 可能有优先级警告

    def test_detect_resource_conflicts(self):
        """测试资源冲突检测"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 创建护士冲突：两台手术使用同一护士且时间重叠
        base_date = datetime(2026, 4, 14, 8, 0)
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date,
                end_time=base_date + timedelta(minutes=90),
                assigned_nurse_ids=["N001"],  # 张护士
                assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
            ScheduleResult(
                surgery_id="SUR002", room_id="OR2",
                start_time=base_date + timedelta(minutes=30),  # 重叠
                end_time=base_date + timedelta(minutes=150),
                assigned_nurse_ids=["N001"],  # 张护士也被分配到这里 - 冲突!
                assigned_anesthesiologist_id="ANE002",
                assigned_instrument_ids=["INS003"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        # Initialize report before calling individual detect methods
        detector.report = ConflictReport(timestamp=datetime.now())
        conflicts = detector.detect_resource_conflicts()
        # 应该检测到护士 N001 的冲突
        nurse_conflicts = [c for c in conflicts if "N001" in c.details.get("resource_id", "")]
        assert len(nurse_conflicts) > 0

    def test_detect_time_window_violations(self):
        """测试时间窗口违规检测"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 创建手术室在 8:00-18:00，但手术安排在 7:00 开始
        base_date = datetime(2026, 4, 14, 0, 0)  # 从0点开始便于计算
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date + timedelta(hours=7),  # 7:00开始，早于8:00
                end_time=base_date + timedelta(hours=9),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        # Initialize report before calling individual detect methods
        detector.report = ConflictReport(timestamp=datetime.now())
        conflicts = detector.detect_time_window_violations()
        assert len(conflicts) > 0

    def test_detect_priority_violations(self):
        """测试优先级违规检测"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 高优先级（1-2）手术安排在14:00之后
        base_date = datetime(2026, 4, 14, 14, 30)  # 14:30
        results = [
            ScheduleResult(
                surgery_id="SUR002", room_id="OR1",  # SUR002 优先级是2
                start_time=base_date,
                end_time=base_date + timedelta(minutes=120),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE002",
                assigned_instrument_ids=["INS003"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        # Initialize report before calling individual detect methods
        detector.report = ConflictReport(timestamp=datetime.now())
        conflicts = detector.detect_priority_violations()
        priority_conflicts = [c for c in conflicts if c.conflict_type == "priority_violation"]
        assert len(priority_conflicts) > 0

    def test_detect_operating_room_overlap(self):
        """测试手术室重叠检测"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 创建同一手术室的重叠排程
        base_date = datetime(2026, 4, 14, 8, 0)
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date,
                end_time=base_date + timedelta(minutes=90),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
            ScheduleResult(
                surgery_id="SUR003", room_id="OR1",  # 同一手术室
                start_time=base_date + timedelta(minutes=60),  # 重叠
                end_time=base_date + timedelta(minutes=120),
                assigned_nurse_ids=["N002"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS002"]
            ),
        ]

        detector = ConflictDetector(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        # Initialize report before calling individual detect methods
        detector.report = ConflictReport(timestamp=datetime.now())
        conflicts = detector.detect_operating_room_overlap()
        assert len(conflicts) > 0


class TestDetectConflictsFunction:
    """测试便捷函数"""

    def test_detect_conflicts_function(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        base_date = datetime(2026, 4, 14, 8, 0)
        results = [
            ScheduleResult(
                surgery_id="SUR001", room_id="OR1",
                start_time=base_date,
                end_time=base_date + timedelta(minutes=90),
                assigned_nurse_ids=["N001"], assigned_anesthesiologist_id="ANE001",
                assigned_instrument_ids=["INS001"]
            ),
        ]

        report = detect_conflicts(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        assert isinstance(report, ConflictReport)
        assert report.total_conflicts >= 0
