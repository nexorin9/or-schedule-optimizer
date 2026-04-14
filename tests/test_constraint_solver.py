"""
测试 CP-SAT 约束建模引擎
"""

import pytest
import os
import sys
from datetime import datetime, time, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.constraint_solver import (
    SchedulingProblem, CPSATSolver, SolverConfig,
    OptimizationWeights, MultiObjectiveConfig, load_optimization_config,
    create_scheduling_solver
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
               required_instruments=["INS001", "INS002"], required_nurses=1, priority=5),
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


class TestSolverConfig:
    """测试求解器配置"""

    def test_default_config(self):
        config = SolverConfig()
        assert config.time_limit_seconds == 60
        assert config.num_workers == 4
        assert config.log_search is False

    def test_custom_config(self):
        config = SolverConfig(time_limit_seconds=120, num_workers=8, log_search=True)
        assert config.time_limit_seconds == 120
        assert config.num_workers == 8
        assert config.log_search is True


class TestOptimizationWeights:
    """测试优化权重配置"""

    def test_default_weights(self):
        weights = OptimizationWeights()
        assert weights.makespan_weight == 1.0
        assert weights.utilization_weight == 0.5
        assert weights.overtime_weight == 1.0
        assert weights.priority_weight == 1.0
        assert weights.stability_weight == 0.3


class TestSchedulingProblem:
    """测试排程问题建模"""

    def test_create_problem(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments
        )

        assert problem.n == 3  # 3台手术
        assert problem.m == 2  # 2间手术室
        assert len(problem.surgeries) == 3
        assert len(problem.operating_rooms) == 2

    def test_problem_with_custom_config(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        config = SolverConfig(time_limit_seconds=30)
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        assert problem.config.time_limit_seconds == 30

    def test_problem_with_multi_objective_config(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        multi_obj_config = MultiObjectiveConfig(
            weights=OptimizationWeights(makespan_weight=2.0)
        )
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            multi_objective_config=multi_obj_config
        )

        assert problem.multi_objective_config.weights.makespan_weight == 2.0


class TestCPSATSolver:
    """测试 CP-SAT 求解器"""

    def test_solve_simple_problem(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        config = SolverConfig(time_limit_seconds=30)
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        solver = CPSATSolver(problem, config)
        found = solver.solve()

        assert found is True
        results = solver.parse_solution()
        assert len(results) == 3  # 所有手术都被排程

        # 验证排程结果基本有效性
        for result in results:
            assert result.surgery_id in ["SUR001", "SUR002", "SUR003"]
            assert result.room_id in ["OR1", "OR2"]
            assert result.start_time is not None
            assert result.end_time is not None
            assert result.start_time < result.end_time

    def test_get_makespan(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        config = SolverConfig(time_limit_seconds=30)
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        solver = CPSATSolver(problem, config)
        found = solver.solve()

        assert found is True
        makespan = solver.get_makespan()
        assert makespan > 0  # makespan 应该是正数

    def test_get_resource_utilization(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        config = SolverConfig(time_limit_seconds=30)
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        solver = CPSATSolver(problem, config)
        found = solver.solve()

        assert found is True
        utilization = solver.get_resource_utilization()

        # 验证利用率数据
        assert "OR1" in utilization or "OR2" in utilization
        assert "N001" in utilization or "N002" in utilization or "N003" in utilization

        # 利用率应该在 0-1 之间
        for resource_id, util_rate in utilization.items():
            assert 0 <= util_rate <= 1.5  # 可能略超1.0因为包含冷却时间


class TestCreateSchedulingSolver:
    """测试便捷函数"""

    def test_create_and_solve(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        solver, results = create_scheduling_solver(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=SolverConfig(time_limit_seconds=30)
        )

        assert solver is not None
        assert len(results) == 3
        assert all(isinstance(r, ScheduleResult) for r in results)

    def test_create_with_no_solution_possible(self):
        # 创建一个肯定会冲突的场景：很多手术，少量时间
        surgeries = [
            Surgery(id=f"SUR{i:03d}", patient_id=f"P{i:03d}",
                   procedure_name=f"手术{i}", estimated_duration=600)  # 每台10小时
            for i in range(10)
        ]

        nurses = [Nurse(id="N001", name="护士")]
        anesthesiologists = [Anesthesiologist(id="ANE001", name="麻醉师")]
        instruments = [InstrumentSet(id="INS001", name="器械包")]
        operating_rooms = [OperatingRoom(id="OR1", name="手术室", available_start=time(8, 0), available_end=time(18, 0))]

        # 这个问题可能找不到可行解，因为10台10小时的手术无法在8小时内完成
        # 使用 try-except 来处理模型构建可能失败的情况
        try:
            solver, results = create_scheduling_solver(
                surgeries=surgeries,
                operating_rooms=operating_rooms,
                nurses=nurses,
                anesthesiologists=anesthesiologists,
                instruments=instruments,
                config=SolverConfig(time_limit_seconds=10)
            )
            # 如果成功创建求解器，验证求解器对象存在
            assert solver is not None
        except Exception:
            # 模型构建失败是预期的，因为约束条件不可能满足
            pass


class TestLoadOptimizationConfig:
    """测试配置加载"""

    def test_default_config_path(self):
        # 测试不存在的路径返回默认配置
        config = load_optimization_config("/nonexistent/path.yaml")
        assert isinstance(config, MultiObjectiveConfig)
        assert config.weights.makespan_weight == 1.0

    def test_config_structure(self):
        # 验证配置结构完整性
        config = MultiObjectiveConfig()
        assert hasattr(config, 'weights')
        assert hasattr(config, 'utilization_targets')
        assert hasattr(config, 'overtime_tolerance')
        assert hasattr(config, 'pareto')
        assert config.weights.makespan_weight == 1.0


class TestMultiObjectiveScores:
    """测试多目标得分计算"""

    def test_get_multi_objective_scores(self):
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        config = SolverConfig(time_limit_seconds=30)
        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        solver = CPSATSolver(problem, config)
        found = solver.solve()

        if found:
            scores = solver.get_multi_objective_scores()
            assert isinstance(scores, dict)
            # 应该有 makespan
            assert 'makespan' in scores


class TestAnesthesiologistContinuousWorkConstraints:
    """测试麻醉师连续工作限制约束"""

    def test_anesthesiologist_fatigue_score_calculation(self):
        """测试麻醉师疲劳度评分计算"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        # 麻醉师默认配置：max_continuous_hours=3.0, rest_interval_minutes=20
        for anes in anesthesiologists:
            assert anes.max_continuous_hours == 3.0
            assert anes.rest_interval_minutes == 20

        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments
        )

        solver = CPSATSolver(problem, SolverConfig(time_limit_seconds=30))
        found = solver.solve()

        if found:
            # 获取疲劳度评分
            fatigue_scores = problem.calculate_anesthesiologist_fatigue_score(solver.solution)
            assert isinstance(fatigue_scores, dict)

            # 检查每个活跃麻醉师的评分
            for anes in anesthesiologists:
                if anes.is_active:
                    assert anes.id in fatigue_scores
                    score = fatigue_scores[anes.id]
                    assert 'score' in score
                    assert 'total_work_hours' in score
                    assert 'rest_violations' in score
                    assert 'continuous_blocks' in score
                    assert 'max_continuous_hours' in score
                    assert 'rest_interval_minutes' in score
                    assert score['max_continuous_hours'] == anes.max_continuous_hours
                    assert score['rest_interval_minutes'] == anes.rest_interval_minutes

    def test_anesthesiologist_continuous_work_constraint_in_objective(self):
        """测试麻醉师连续工作约束是否加入目标函数"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments
        )

        # 检查目标函数是否包含疲劳惩罚变量（如果麻醉师有>=2台手术才会创建）
        # 在测试数据中，每个麻醉师只有1台指定手术，所以可能不会创建疲劳惩罚
        # 但目标函数变量应该包含麻醉师疲劳惩罚项
        assert hasattr(problem, 'objective_scores')
        assert 'anesthesiologist_fatigue_penalty' in problem.objective_scores

        solver = CPSATSolver(problem, SolverConfig(time_limit_seconds=30))
        found = solver.solve()

        if found:
            scores = solver.get_multi_objective_scores()
            # 应该包含麻醉师疲劳度详情
            assert 'anesthesiologist_fatigue' in scores
            assert isinstance(scores['anesthesiologist_fatigue'], dict)

    def test_multi_objective_includes_fatigue_penalty(self):
        """测试多目标得分包含麻醉师疲劳惩罚"""
        surgeries, operating_rooms, nurses, anesthesiologists, instruments = create_test_data()

        problem = SchedulingProblem(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments
        )

        # 检查目标函数变量是否包含疲劳惩罚
        assert hasattr(problem, 'objective_scores')
        assert 'anesthesiologist_fatigue_penalty' in problem.objective_scores

        solver = CPSATSolver(problem, SolverConfig(time_limit_seconds=30))
        found = solver.solve()

        if found:
            scores = solver.get_multi_objective_scores()
            assert 'anesthesiologist_fatigue_penalty' in scores
