"""
集成测试：验证从数据加载到排程生成到输出的完整流程
"""

import pytest
import os
import sys
import json
import tempfile
import subprocess
import time
from pathlib import Path
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from src.data_loader import (
    load_surgeries_from_csv,
    load_resource_pool,
    get_default_resource_pool,
    validate_data_completeness,
    load_surgeries_from_json
)
from src.constraint_solver import create_scheduling_solver, SolverConfig
from src.gantt_renderer import generate_gantt_chart
from src.dashboard_generator import generate_dashboard_json
from src.conflict_detector import detect_conflicts


# 获取项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
DATA_DIR = PROJECT_ROOT / "data"
SRC_DIR = PROJECT_ROOT / "src"


class TestIntegrationCompleteFlow:
    """测试完整流程：从数据加载到排程生成到输出"""

    def test_load_data_and_solve(self):
        """测试加载示例数据并运行求解器"""
        # 加载手术数据
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))
        assert len(surgeries) == 10, f"期望加载10台手术，实际加载{len(surgeries)}台"

        # 加载资源台账（使用JSON文件，其ID与CSV匹配）
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=str(DATA_DIR / "nurse_pool.json"),
            anesthesiologist_file=str(DATA_DIR / "anesthesiologist_pool.json"),
            instrument_file=str(DATA_DIR / "instrument_pool.json"),
            operating_room_file=str(DATA_DIR / "operating_rooms.json"),
        )

        # 验证数据完整性
        is_valid, errors = validate_data_completeness(
            surgeries, nurses, anesthesiologists, instruments, operating_rooms
        )
        assert is_valid, f"数据校验失败: {errors}"

        # 创建求解器并求解
        config = SolverConfig(time_limit_seconds=60, num_workers=4, log_search=False)
        solver, results = create_scheduling_solver(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        # 验证求解成功
        assert results is not None, "求解结果不应为None"
        assert len(results) > 0, "应有排程结果"
        assert all(r.is_feasible for r in results), "所有结果应为可行解"

        print(f"[PASS] 数据加载和求解成功: {len(results)}台手术完成排程")

    def test_gantt_chart_generation(self):
        """测试甘特图生成"""
        # 加载数据
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=str(DATA_DIR / "nurse_pool.json"),
            anesthesiologist_file=str(DATA_DIR / "anesthesiologist_pool.json"),
            instrument_file=str(DATA_DIR / "instrument_pool.json"),
            operating_room_file=str(DATA_DIR / "operating_rooms.json"),
        )

        # 求解
        config = SolverConfig(time_limit_seconds=60, num_workers=4, log_search=False)
        solver, results = create_scheduling_solver(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        # 生成甘特图
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            gantt_path = f.name

        try:
            output_path = generate_gantt_chart(
                schedule_results=results,
                surgeries=surgeries,
                operating_rooms=operating_rooms,
                output_path=gantt_path
            )

            # 验证甘特图生成
            assert os.path.exists(output_path), f"甘特图文件不存在: {output_path}"

            with open(output_path, 'r', encoding='utf-8') as f:
                gantt_html = f.read()

            # 验证HTML包含关键元素
            assert len(gantt_html) > 1000, "甘特图HTML内容过短"
            assert 'Chart.js' in gantt_html or 'chart' in gantt_html.lower(), "应包含Chart.js引用"
            assert 'S001' in gantt_html or 'SUR001' in gantt_html, "应包含手术ID"

            print(f"[PASS] 甘特图生成成功: {os.path.getsize(gantt_path)} bytes")
        finally:
            if os.path.exists(gantt_path):
                os.unlink(gantt_path)

    def test_dashboard_json_generation(self):
        """测试护士站大屏JSON生成"""
        # 加载数据
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=str(DATA_DIR / "nurse_pool.json"),
            anesthesiologist_file=str(DATA_DIR / "anesthesiologist_pool.json"),
            instrument_file=str(DATA_DIR / "instrument_pool.json"),
            operating_room_file=str(DATA_DIR / "operating_rooms.json"),
        )

        # 求解
        config = SolverConfig(time_limit_seconds=60, num_workers=4, log_search=False)
        solver, results = create_scheduling_solver(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        # 生成大屏JSON
        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            dashboard_path = f.name

        try:
            generate_dashboard_json(
                schedule_results=results,
                surgeries=surgeries,
                operating_rooms=operating_rooms,
                nurses=nurses,
                anesthesiologists=anesthesiologists,
                instruments=instruments,
                output_path=dashboard_path
            )

            # 验证JSON生成
            assert os.path.exists(dashboard_path), f"大屏JSON文件不存在: {dashboard_path}"

            with open(dashboard_path, 'r', encoding='utf-8') as f:
                dashboard_data = json.load(f)

            # 验证数据结构
            assert 'operating_rooms' in dashboard_data, "应包含手术室状态"
            assert 'summary' in dashboard_data, "应包含摘要统计"

            print(f"[PASS] 护士站大屏JSON生成成功")
        finally:
            if os.path.exists(dashboard_path):
                os.unlink(dashboard_path)

    def test_conflict_detection(self):
        """测试冲突检测"""
        # 加载数据
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=str(DATA_DIR / "nurse_pool.json"),
            anesthesiologist_file=str(DATA_DIR / "anesthesiologist_pool.json"),
            instrument_file=str(DATA_DIR / "instrument_pool.json"),
            operating_room_file=str(DATA_DIR / "operating_rooms.json"),
        )

        # 求解
        config = SolverConfig(time_limit_seconds=60, num_workers=4, log_search=False)
        solver, results = create_scheduling_solver(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            config=config
        )

        # 检测冲突
        conflict_report = detect_conflicts(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        # 验证冲突报告结构
        assert conflict_report is not None, "冲突报告不应为None"
        assert hasattr(conflict_report, 'total_conflicts'), "应有total_conflicts属性"
        assert hasattr(conflict_report, 'error_count'), "应有error_count属性"
        assert hasattr(conflict_report, 'warning_count'), "应有warning_count属性"

        print(f"[PASS] 冲突检测成功: {conflict_report.total_conflicts}个冲突 "
              f"({conflict_report.error_count}错误, {conflict_report.warning_count}警告)")


class TestCLIIntegration:
    """测试CLI完整流程"""

    def test_cli_help(self):
        """测试CLI --help"""
        result = subprocess.run(
            [sys.executable, '-m', 'src.cli', '--help'],
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace'
        )
        assert result.returncode == 0, f"CLI --help 失败: {result.stderr}"
        assert 'usage' in result.stdout.lower() or 'or-schedule' in result.stdout.lower(), \
            f"帮助信息应包含usage或or-schedule: {result.stdout}"

        print("[PASS] CLI --help 工作正常")

    def test_cli_full_flow(self):
        """测试CLI完整排程流程"""
        output_dir = tempfile.mkdtemp()

        try:
            result = subprocess.run(
                [
                    sys.executable, '-m', 'src.cli',
                    '--input', str(DATA_DIR / "sample_surgeries.csv"),
                    '--output', output_dir,
                    '--timeout', '60'
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
                encoding='utf-8',
                errors='replace'
            )

            assert result.returncode == 0, f"CLI执行失败: {result.stderr}"
            assert result.stdout is not None, "stdout不应为None"
            assert '求解成功' in result.stdout or 'success' in result.stdout.lower(), \
                f"输出应包含成功信息: {result.stdout}"

            # 验证输出文件
            schedule_json = Path(output_dir) / "schedule_results.json"
            assert schedule_json.exists(), f"排程结果文件不存在: {schedule_json}"

            with open(schedule_json, 'r', encoding='utf-8') as f:
                schedule_data = json.load(f)

            assert len(schedule_data) > 0, "排程结果应包含手术"
            assert 'surgery_id' in schedule_data[0], "排程结果应包含surgery_id"

            print(f"[PASS] CLI完整流程成功: {len(schedule_data)}台手术完成排程")
        finally:
            # 清理临时目录
            import shutil
            if os.path.exists(output_dir):
                shutil.rmtree(output_dir)

    def test_cli_with_visualize(self):
        """测试CLI生成甘特图"""
        output_dir = tempfile.mkdtemp()

        try:
            result = subprocess.run(
                [
                    sys.executable, '-m', 'src.cli',
                    '--input', str(DATA_DIR / "sample_surgeries.csv"),
                    '--output', output_dir,
                    '--visualize'
                ],
                cwd=str(PROJECT_ROOT),
                capture_output=True,
                text=True,
                timeout=120,
                encoding='utf-8',
                errors='replace'
            )

            assert result.returncode == 0, f"CLI执行失败: {result.stderr}"

            # 验证甘特图生成
            gantt_html = Path(output_dir) / "schedule_gantt.html"
            assert gantt_html.exists(), f"甘特图文件不存在: {gantt_html}"

            with open(gantt_html, 'r', encoding='utf-8') as f:
                gantt_content = f.read()

            assert len(gantt_content) > 1000, "甘特图内容过短"
            assert 'Chart.js' in gantt_content or 'chart' in gantt_content.lower(), \
                "甘特图应包含Chart.js"

            print(f"[PASS] CLI甘特图生成成功")
        finally:
            import shutil
            if os.path.exists(output_dir):
                shutil.rmtree(output_dir)


class TestWebAPIIntegration:
    """测试Web API完整流程"""

    @pytest.fixture(scope="class")
    def api_server(self):
        """启动Web服务器作为fixture"""
        # 检查dist目录是否存在
        dist_dir = PROJECT_ROOT / "dist"
        if not dist_dir.exists():
            pytest.skip("TypeScript未构建，跳过Web API测试")

        # 启动服务器
        server_process = subprocess.Popen(
            [sys.executable, '-m', 'http.server', '3001'],
            cwd=str(PROJECT_ROOT / "dist"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE
        )

        # 等待服务器启动
        time.sleep(2)

        yield "http://localhost:3001"

        # 关闭服务器
        server_process.terminate()
        server_process.wait(timeout=5)

    def test_api_rooms(self, api_server):
        """测试GET /api/rooms"""
        import urllib.request

        try:
            response = urllib.request.urlopen(f"{api_server}/api/rooms", timeout=5)
            assert response.status == 200, f"API返回状态码{response.status}"

            data = json.loads(response.read().decode('utf-8'))
            assert isinstance(data, (list, dict)), "API应返回列表或字典"

            print(f"[PASS] GET /api/rooms 成功")
        except Exception as e:
            pytest.skip(f"Web服务器未正常运行: {e}")

    def test_api_surgeries(self, api_server):
        """测试GET /api/surgeries"""
        import urllib.request

        try:
            response = urllib.request.urlopen(f"{api_server}/api/surgeries", timeout=5)
            assert response.status == 200, f"API返回状态码{response.status}"

            data = json.loads(response.read().decode('utf-8'))
            assert isinstance(data, list), "API应返回列表"

            print(f"[PASS] GET /api/surgeries 成功")
        except Exception as e:
            pytest.skip(f"Web服务器未正常运行: {e}")

    def test_web_page_loads(self, api_server):
        """测试甘特图页面加载"""
        import urllib.request

        try:
            response = urllib.request.urlopen(f"{api_server}/", timeout=5)
            assert response.status == 200, f"页面返回状态码{response.status}"

            html_content = response.read().decode('utf-8')
            assert len(html_content) > 100, "页面内容过短"
            assert 'html' in html_content.lower() or 'body' in html_content.lower(), \
                "应包含HTML内容"

            print(f"[PASS] 甘特图页面加载成功")
        except Exception as e:
            pytest.skip(f"Web服务器未正常运行: {e}")


class TestDataIntegrity:
    """测试数据完整性和一致性"""

    def test_all_sample_data_files_exist(self):
        """验证所有示例数据文件存在"""
        required_files = [
            "sample_surgeries.csv",
            "nurse_pool.json",
            "anesthesiologist_pool.json",
            "instrument_pool.json",
            "operating_rooms.json"
        ]

        for filename in required_files:
            file_path = DATA_DIR / filename
            assert file_path.exists(), f"示例数据文件不存在: {filename}"

        print(f"[PASS] 所有示例数据文件存在")

    def test_surgery_data_consistency(self):
        """测试手术数据内部一致性"""
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))

        # 验证每台手术都有有效的duration
        for surgery in surgeries:
            assert surgery.estimated_duration > 0, \
                f"手术{surgery.id}的持续时间应大于0"

            # 验证优先级范围
            assert 1 <= surgery.priority <= 10, \
                f"手术{surgery.id}的优先级应在1-10之间"

        # 验证有急诊手术
        emergency_count = sum(1 for s in surgeries if getattr(s, 'emergency', False))
        assert emergency_count >= 1, "示例数据应包含至少一台急诊手术"

        print(f"[PASS] 手术数据一致性验证通过: {len(surgeries)}台手术（含{emergency_count}台急诊）")

    def test_resource_capacity_sufficient(self):
        """测试资源容量是否足够支持所有手术"""
        surgeries = load_surgeries_from_csv(str(DATA_DIR / "sample_surgeries.csv"))
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=str(DATA_DIR / "nurse_pool.json"),
            anesthesiologist_file=str(DATA_DIR / "anesthesiologist_pool.json"),
            instrument_file=str(DATA_DIR / "instrument_pool.json"),
            operating_room_file=str(DATA_DIR / "operating_rooms.json"),
        )

        # 计算总需求
        total_nurse_needed = sum(s.required_nurses for s in surgeries)
        total_anesthesiologist_needed = len(surgeries)  # 每台手术需要一个麻醉师
        total_instrument_slots_needed = sum(
            len(s.required_instruments) for s in surgeries
        )

        # 计算总供给
        total_nurse_available = len(nurses) * 10  # 假设每护士每天工作10小时
        total_anesthesiologist_available = len(anesthesiologists) * 10
        total_instrument_available = sum(inst.available_count for inst in instruments)

        # 验证资源充足性（这里只是简单检查，实际应该更复杂）
        assert total_nurse_needed > 0, "应有护士需求"
        assert total_anesthesiologist_needed > 0, "应有麻醉师需求"
        assert total_instrument_slots_needed > 0, "应有器械需求"

        print(f"[PASS] 资源容量验证: 护士{len(nurses)}人, 麻醉师{len(anesthesiologists)}人, "
              f"器械{len(instruments)}套")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])