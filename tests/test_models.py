"""
测试手术室资源数据模型
"""

import pytest
from datetime import time, datetime
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.models import (
    OperatingRoom, InstrumentSet, Nurse,
    Anesthesiologist, Surgery, ScheduleResult, DashboardOutput
)


class TestOperatingRoom:
    """测试手术室模型"""

    def test_create_operating_room(self):
        room = OperatingRoom(id="OR1", name="1号手术室")
        assert room.id == "OR1"
        assert room.name == "1号手术室"
        assert room.available_start == time(8, 0)
        assert room.available_end == time(18, 0)
        assert room.is_active is True

    def test_create_with_custom_hours(self):
        room = OperatingRoom(
            id="OR2",
            name="2号手术室",
            available_start=time(7, 0),
            available_end=time(20, 0)
        )
        assert room.available_start == time(7, 0)
        assert room.available_end == time(20, 0)

    def test_repr(self):
        room = OperatingRoom(id="OR1", name="1号手术室")
        assert "OperatingRoom" in repr(room)
        assert "OR1" in repr(room)


class TestInstrumentSet:
    """测试器械包模型"""

    def test_create_instrument_set(self):
        instrument = InstrumentSet(id="INS001", name="腹腔镜器械包")
        assert instrument.id == "INS001"
        assert instrument.name == "腹腔镜器械包"
        assert instrument.sterilization_duration == 30
        assert instrument.transport_time == 10
        assert instrument.available_count == 1
        assert instrument.is_available is True

    def test_cooldown_minutes(self):
        instrument = InstrumentSet(
            id="INS001",
            name="腹腔镜器械包",
            sterilization_duration=45,
            transport_time=15
        )
        assert instrument.cooldown_minutes() == 60  # 45 + 15

    def test_repr(self):
        instrument = InstrumentSet(id="INS001", name="腹腔镜器械包", available_count=3)
        assert "InstrumentSet" in repr(instrument)
        assert "INS001" in repr(instrument)
        assert "count=3" in repr(instrument)


class TestNurse:
    """测试护士模型"""

    def test_create_nurse(self):
        nurse = Nurse(id="N001", name="张护士", specialty="普外科")
        assert nurse.id == "N001"
        assert nurse.name == "张护士"
        assert nurse.specialty == "普外科"
        assert nurse.max_continuous_hours == 4.0
        assert nurse.rest_interval_minutes == 30
        assert nurse.preference_score == 0
        assert nurse.is_active is True

    def test_create_with_custom_hours(self):
        nurse = Nurse(
            id="N002",
            name="李护士",
            working_hours_start=time(7, 0),
            working_hours_end=time(19, 0),
            max_continuous_hours=6.0,
            preference_score=5
        )
        assert nurse.working_hours_start == time(7, 0)
        assert nurse.working_hours_end == time(19, 0)
        assert nurse.max_continuous_hours == 6.0
        assert nurse.preference_score == 5


class TestAnesthesiologist:
    """测试麻醉师模型"""

    def test_create_anesthesiologist(self):
        anes = Anesthesiologist(id="ANE001", name="马麻醉师")
        assert anes.id == "ANE001"
        assert anes.name == "马麻醉师"
        assert anes.available_days == []  # 默认空列表
        assert anes.max_continuous_hours == 3.0
        assert anes.rest_interval_minutes == 20
        assert anes.is_active is True

    def test_create_with_custom_days(self):
        anes = Anesthesiologist(
            id="ANE002",
            name="陈麻醉师",
            available_days=[1, 2, 3, 4, 5]
        )
        assert anes.available_days == [1, 2, 3, 4, 5]


class TestSurgery:
    """测试手术模型"""

    def test_create_surgery(self):
        surgery = Surgery(
            id="SUR001",
            patient_id="P001",
            procedure_name="腹腔镜胆囊切除术",
            estimated_duration=90
        )
        assert surgery.id == "SUR001"
        assert surgery.patient_id == "P001"
        assert surgery.procedure_name == "腹腔镜胆囊切除术"
        assert surgery.estimated_duration == 90
        assert surgery.priority == 5
        assert surgery.emergency is False

    def test_is_emergency(self):
        surgery_normal = Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60)
        surgery_emergency = Surgery(id="SUR002", patient_id="P002", procedure_name="急诊", estimated_duration=60, emergency=True)

        assert surgery_normal.is_emergency() is False
        assert surgery_emergency.is_emergency() is True

    def test_effective_priority(self):
        surgery_normal = Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60, priority=3)
        surgery_emergency = Surgery(id="SUR002", patient_id="P002", procedure_name="急诊", estimated_duration=60, priority=3, emergency=True)

        # 普通手术优先级不变
        assert surgery_normal.effective_priority() == 3
        # 急诊手术优先级提升为1
        assert surgery_emergency.effective_priority() == 1

    def test_effective_priority_emergency_overrides(self):
        # 急诊应该总是返回1，不管原始priority是多少
        surgery = Surgery(id="SUR001", patient_id="P001", procedure_name="急诊", estimated_duration=60, priority=5, emergency=True)
        assert surgery.effective_priority() == 1


class TestScheduleResult:
    """测试排程结果模型"""

    def test_create_schedule_result(self):
        result = ScheduleResult(
            surgery_id="SUR001",
            room_id="OR1",
            start_time=datetime(2026, 4, 14, 8, 0),
            end_time=datetime(2026, 4, 14, 9, 30),
            assigned_nurse_ids=["N001", "N002"],
            assigned_anesthesiologist_id="ANE001",
            assigned_instrument_ids=["INS001"]
        )
        assert result.surgery_id == "SUR001"
        assert result.room_id == "OR1"
        assert result.assigned_nurse_ids == ["N001", "N002"]
        assert result.assigned_anesthesiologist_id == "ANE001"
        assert result.assigned_instrument_ids == ["INS001"]
        assert result.makespan == 0
        assert result.is_feasible is True
        assert result.violations == []

    def test_repr(self):
        result = ScheduleResult(
            surgery_id="SUR001",
            room_id="OR1",
            start_time=datetime(2026, 4, 14, 8, 0),
            end_time=datetime(2026, 4, 14, 9, 30),
            assigned_nurse_ids=["N001"],
            assigned_anesthesiologist_id=None,
            assigned_instrument_ids=[]
        )
        assert "SUR001" in repr(result)
        assert "OR1" in repr(result)


class TestDashboardOutput:
    """测试护士站大屏输出模型"""

    def test_create_dashboard_output(self):
        dashboard = DashboardOutput(
            timestamp=datetime(2026, 4, 14, 8, 0),
            operating_rooms=[
                {"room_id": "OR1", "room_name": "1号手术室", "status": "running"}
            ],
            upcoming_surgeries=[{"surgery_id": "SUR001", "patient_id": "P001"}],
            resource_alerts=[{"type": "instrument", "message": "器械不足", "severity": "warning"}],
            summary={"total_surgeries": 10, "completed": 3, "in_progress": 2}
        )
        assert len(dashboard.operating_rooms) == 1
        assert len(dashboard.upcoming_surgeries) == 1
        assert len(dashboard.resource_alerts) == 1
        assert dashboard.summary["total_surgeries"] == 10

    def test_repr(self):
        dashboard = DashboardOutput(
            timestamp=datetime(2026, 4, 14, 8, 0),
            operating_rooms=[],
            upcoming_surgeries=[],
            resource_alerts=[{"type": "instrument", "message": "test", "severity": "warning"}],
            summary={}
        )
        assert "DashboardOutput" in repr(dashboard)
