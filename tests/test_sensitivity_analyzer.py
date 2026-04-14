"""
敏感性分析模块测试
"""

import pytest
import os
import sys
from datetime import datetime, time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.sensitivity_analyzer import (
    SensitivityAnalyzer, analyze_sensitivity,
    ResourceSlack, WhatIfScenario, SensitivityAnalysisReport
)
from src.data_loader import load_surgeries_from_csv, load_resource_pool


class TestSensitivityAnalyzer:
    """敏感性分析器测试"""

    @pytest.fixture
    def sample_data(self):
        """加载示例数据"""
        data_dir = os.path.join(os.path.dirname(__file__), '..', 'data')
        surgeries = load_surgeries_from_csv(os.path.join(data_dir, 'sample_surgeries.csv'))
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=os.path.join(data_dir, 'nurse_pool.json'),
            anesthesiologist_file=os.path.join(data_dir, 'anesthesiologist_pool.json'),
            instrument_file=os.path.join(data_dir, 'instrument_pool.json'),
            operating_room_file=os.path.join(data_dir, 'operating_rooms.json')
        )
        return surgeries, {
            'nurses': nurses,
            'anesthesiologists': anesthesiologists,
            'instruments': instruments,
            'operating_rooms': operating_rooms
        }

    def test_analyzer_initialization(self, sample_data):
        """测试分析器初始化"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )
        assert analyzer is not None
        assert len(analyzer.surgeries) == len(surgeries)

    def test_analyze_resource_slack(self, sample_data):
        """测试资源松弛分析"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )
        slacks = analyzer.analyze_resource_slack()

        assert len(slacks) > 0
        # 检查是否有各种资源类型
        resource_types = set(s.resource_type for s in slacks)
        assert 'room' in resource_types
        assert 'nurse' in resource_types
        assert 'anesthesiologist' in resource_types
        assert 'instrument' in resource_types

        # 检查排序（slack最小的在前）
        for i in range(len(slacks) - 1):
            assert slacks[i].slack_minutes <= slacks[i + 1].slack_minutes

    def test_what_if_scenario(self, sample_data):
        """测试 What-If 场景分析"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        # 测试移除手术室场景
        rooms = resource_pool['operating_rooms']
        if rooms:
            scenario = analyzer.what_if_scenario(
                scenario_name="测试移除手术室",
                remove_resource_type='room',
                remove_resource_id=rooms[0].id
            )

            assert scenario is not None
            assert scenario.scenario_name == "测试移除手术室"
            assert 'room' in scenario.description.lower() or '手术室' in scenario.description

    def test_run_common_scenarios(self, sample_data):
        """测试常见场景分析"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        scenarios = analyzer.run_common_scenarios()
        assert len(scenarios) > 0

    def test_full_analysis(self, sample_data):
        """测试完整分析"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        report = analyzer.analyze()

        assert isinstance(report, SensitivityAnalysisReport)
        assert isinstance(report.timestamp, datetime)
        assert len(report.resource_slacks) > 0
        assert len(report.what_if_scenarios) >= 0

    def test_text_report_generation(self, sample_data):
        """测试文本报告生成"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        report = analyzer.analyze()
        text_report = report.get_text_report()

        assert isinstance(text_report, str)
        assert len(text_report) > 0
        assert "敏感性分析报告" in text_report

    def test_json_report_generation(self, sample_data):
        """测试 JSON 报告生成"""
        surgeries, resource_pool = sample_data
        analyzer = SensitivityAnalyzer(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        report = analyzer.analyze()
        json_report = report.to_dict()

        assert isinstance(json_report, dict)
        assert 'timestamp' in json_report
        assert 'resource_slacks' in json_report
        assert 'what_if_scenarios' in json_report
        assert 'bottleneck_resources' in json_report
        assert 'recommendations' in json_report

    def test_resource_slack_to_dict(self):
        """测试 ResourceSlack to_dict 方法"""
        slack = ResourceSlack(
            resource_type='room',
            resource_id='OR001',
            resource_name='1号手术室',
            total_capacity_minutes=600,
            used_capacity_minutes=480,
            slack_minutes=120,
            slack_percentage=20.0,
            is_bottleneck=False
        )

        d = slack.to_dict()
        assert d['resource_type'] == 'room'
        assert d['resource_id'] == 'OR001'
        assert d['slack_minutes'] == 120
        assert d['slack_percentage'] == 20.0
        assert d['is_bottleneck'] is False

    def test_what_if_scenario_to_dict(self):
        """测试 WhatIfScenario to_dict 方法"""
        scenario = WhatIfScenario(
            scenario_name="测试场景",
            description="移除手术室 OR001",
            original_makespan=480,
            new_makespan=540,
            makespan_change=60,
            makespan_change_percentage=12.5,
            is_feasible=True,
            affected_surgeries=['S001', 'S002']
        )

        d = scenario.to_dict()
        assert d['scenario_name'] == "测试场景"
        assert d['original_makespan'] == 480
        assert d['new_makespan'] == 540
        assert d['makespan_change'] == 60
        assert d['is_feasible'] is True
        assert len(d['affected_surgeries']) == 2

    def test_analyze_sensitivity_convenience_function(self, sample_data):
        """测试便捷函数"""
        surgeries, resource_pool = sample_data

        report = analyze_sensitivity(
            surgeries=surgeries,
            operating_rooms=resource_pool['operating_rooms'],
            nurses=resource_pool['nurses'],
            anesthesiologists=resource_pool['anesthesiologists'],
            instruments=resource_pool['instruments']
        )

        assert isinstance(report, SensitivityAnalysisReport)
        assert len(report.resource_slacks) > 0
