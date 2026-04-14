"""
测试手术排班表数据读取适配层
"""

import pytest
import csv
import json
import os
import sys
import tempfile
from datetime import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.data_loader import (
    load_surgeries_from_csv,
    load_surgeries_from_json,
    load_resource_pool,
    validate_data_completeness,
    get_default_resource_pool,
    _parse_time
)
from src.models import Surgery, OperatingRoom, InstrumentSet, Nurse, Anesthesiologist


class TestParseTime:
    """测试时间解析函数"""

    def test_parse_hhmm(self):
        result = _parse_time("08:30")
        assert result == time(8, 30)

    def test_parse_hhmmss(self):
        result = _parse_time("14:30:45")
        assert result == time(14, 30, 45)

    def test_parse_empty_string(self):
        result = _parse_time("")
        assert result == time(8, 0)  # 默认值

    def test_parse_none(self):
        result = _parse_time(None)
        assert result == time(8, 0)  # 默认值


class TestLoadSurgeriesFromCSV:
    """测试从CSV加载手术数据"""

    def test_load_surgeries_from_csv(self):
        # 创建临时CSV文件
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'id', 'patient_id', 'procedure_name', 'estimated_duration',
                'required_instruments', 'required_nurses', 'required_anesthesiologist_id',
                'priority', 'preferred_room_id', 'emergency', 'early_start', 'late_start'
            ])
            writer.writeheader()
            writer.writerow({
                'id': 'SUR001',
                'patient_id': 'P001',
                'procedure_name': '腹腔镜胆囊切除术',
                'estimated_duration': '90',
                'required_instruments': 'INS001,INS002',
                'required_nurses': '2',
                'required_anesthesiologist_id': 'ANE001',
                'priority': '3',
                'preferred_room_id': 'OR1',
                'emergency': 'false',
                'early_start': '08:00',
                'late_start': '17:00'
            })
            csv_path = f.name

        try:
            surgeries = load_surgeries_from_csv(csv_path)

            assert len(surgeries) == 1
            surgery = surgeries[0]
            assert surgery.id == "SUR001"
            assert surgery.patient_id == "P001"
            assert surgery.procedure_name == "腹腔镜胆囊切除术"
            assert surgery.estimated_duration == 90
            assert surgery.required_instruments == ["INS001", "INS002"]
            assert surgery.required_nurses == 2
            assert surgery.required_anesthesiologist_id == "ANE001"
            assert surgery.priority == 3
            assert surgery.preferred_room_id == "OR1"
            assert surgery.emergency is False
            assert surgery.early_start == time(8, 0)
            assert surgery.late_start == time(17, 0)
        finally:
            os.unlink(csv_path)

    def test_load_surgeries_from_csv_with_emergency(self):
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=[
                'id', 'patient_id', 'procedure_name', 'estimated_duration',
                'required_instruments', 'required_nurses', 'required_anesthesiologist_id',
                'priority', 'preferred_room_id', 'emergency'
            ])
            writer.writeheader()
            writer.writerow({
                'id': 'SUR001',
                'patient_id': 'P001',
                'procedure_name': '急诊阑尾炎',
                'estimated_duration': '60',
                'required_instruments': '',
                'required_nurses': '1',
                'required_anesthesiologist_id': '',
                'priority': '1',
                'preferred_room_id': '',
                'emergency': 'true'
            })
            csv_path = f.name

        try:
            surgeries = load_surgeries_from_csv(csv_path)
            assert len(surgeries) == 1
            assert surgeries[0].emergency is True
        finally:
            os.unlink(csv_path)

    def test_load_csv_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_surgeries_from_csv('/nonexistent/path/surgeries.csv')


class TestLoadSurgeriesFromJSON:
    """测试从JSON加载手术数据"""

    def test_load_surgeries_from_json(self):
        # 创建临时JSON文件
        json_data = [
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
                "emergency": False,
                "early_start": "08:00",
                "late_start": "17:00"
            },
            {
                "id": "SUR002",
                "patient_id": "P002",
                "procedure_name": "骨折复位术",
                "estimated_duration": 120,
                "required_instruments": ["INS003"],
                "required_nurses": 1,
                "priority": 5
            }
        ]

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(json_data, f)
            json_path = f.name

        try:
            surgeries = load_surgeries_from_json(json_path)
            assert len(surgeries) == 2

            assert surgeries[0].id == "SUR001"
            assert surgeries[0].procedure_name == "腹腔镜胆囊切除术"
            assert surgeries[0].required_instruments == ["INS001", "INS002"]
            assert surgeries[0].emergency is False

            assert surgeries[1].id == "SUR002"
            assert surgeries[1].procedure_name == "骨折复位术"
            assert surgeries[1].priority == 5
            assert surgeries[1].emergency is False
        finally:
            os.unlink(json_path)

    def test_load_json_file_not_found(self):
        with pytest.raises(FileNotFoundError):
            load_surgeries_from_json('/nonexistent/path/surgeries.json')


class TestValidateDataCompleteness:
    """测试数据完整性校验"""

    def test_valid_data(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60,
                   required_instruments=["INS001"], required_anesthesiologist_id="ANE001")
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is True
        assert len(errors) == 0

    def test_duplicate_surgery_id(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试1", estimated_duration=60),
            Surgery(id="SUR001", patient_id="P002", procedure_name="测试2", estimated_duration=60)
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("重复" in e for e in errors)

    def test_missing_anesthesiologist_reference(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60,
                   required_anesthesiologist_id="ANE999")  # 不存在的麻醉师
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("麻醉师" in e and "ANE999" in e for e in errors)

    def test_missing_instrument_reference(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60,
                   required_instruments=["INS999"])  # 不存在的器械
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("器械" in e and "INS999" in e for e in errors)

    def test_invalid_time_window(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60,
                   early_start=time(17, 0), late_start=time(8, 0))  # 早于晚
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("最早开始时间" in e and "晚于" in e for e in errors)

    def test_invalid_duration(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=0)  # 时长为0
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("预估时长" in e and "大于 0" in e for e in errors)

    def test_invalid_priority(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60,
                   priority=15)  # 优先级超出范围
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室")]

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("优先级" in e and "1-10" in e for e in errors)

    def test_missing_operating_rooms(self):
        surgeries = [
            Surgery(id="SUR001", patient_id="P001", procedure_name="测试", estimated_duration=60)
        ]
        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = []  # 没有手术室

        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid is False
        assert any("缺少手术室" in e for e in errors)


class TestGetDefaultResourcePool:
    """测试默认资源池"""

    def test_get_default_resource_pool(self):
        nurses, anesthesiologists, instruments, operating_rooms = get_default_resource_pool()

        assert len(nurses) == 5
        assert len(anesthesiologists) == 3
        assert len(instruments) == 10
        assert len(operating_rooms) == 3

        # 验证护士属性
        assert nurses[0].id == "N001"
        assert nurses[0].name == "张护士"

        # 验证麻醉师属性
        assert anesthesiologists[0].id == "A001"

        # 验证器械包属性
        assert instruments[0].id == "INS001"
        assert instruments[0].sterilization_duration == 30
        assert instruments[0].cooldown_minutes() == 40  # 30 + 10

        # 验证手术室属性
        assert operating_rooms[0].id == "OR001"
        assert operating_rooms[0].available_start == time(8, 0)
        assert operating_rooms[0].available_end == time(18, 0)
