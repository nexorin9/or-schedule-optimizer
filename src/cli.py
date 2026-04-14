"""
手术室排程优化系统 CLI
提供命令行界面调用 CP-SAT 求解器，生成排程结果、甘特图和护士站大屏 JSON。
"""

import argparse
import sys
import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from .data_loader import (
    load_surgeries_from_csv,
    load_surgeries_from_json,
    get_default_resource_pool,
    validate_data_completeness,
)
from .constraint_solver import create_scheduling_solver, SolverConfig
from .gantt_renderer import generate_gantt_chart
from .dashboard_generator import generate_dashboard_json
from .conflict_detector import detect_conflicts

__version__ = "1.0.0"


def parse_args(args: Optional[list] = None) -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        prog="or-schedule",
        description="手术室连台排程优化系统 — 用 CP-SAT 算法优化手术室资源分配",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
【基本用法】

  # 使用示例数据运行（默认输出到 ./output 目录）
  python -m src.cli --input data/sample_surgeries.csv

  # 生成甘特图 HTML 可视化
  python -m src.cli --input data/sample_surgeries.csv --visualize

  # 指定求解超时时间（秒）
  python -m src.cli --input data/sample_surgeries.csv --timeout 120

  # 指定输出目录
  python -m src.cli --input data/sample_surgeries.csv --output ./results/

  # 完整示例：生成甘特图 + 指定超时 + 输出到 results 目录
  python -m src.cli --input data/sample_surgeries.csv --visualize --timeout 120 --output results/

【高级用法】

  # 指定自定义资源台账文件
  python -m src.cli --input data/sample_surgeries.csv \\
      --nurses data/my_nurses.json \\
      --anesthesiologists data/my_anesthesiologists.json \\
      --instruments data/my_instruments.json \\
      --rooms data/my_rooms.json

  # 只生成护士站大屏 JSON（不生成甘特图）
  python -m src.cli --input data/sample_surgeries.csv --dashboard-only

  # 不生成护士站大屏 JSON
  python -m src.cli --input data/sample_surgeries.csv --no-dashboard

【输入文件格式】

  支持两种输入文件格式：
  - CSV 格式：适合手术排班表（如 data/sample_surgeries.csv）
  - JSON 格式：适合批量导入或系统对接

【常见问题】

  Q: 求解超时怎么办？
  A: 增加 --timeout 参数值，如 --timeout 300（5分钟）

  Q: 如何查看详细求解过程？
  A: 修改 config/default.yaml 中 solver_params.log_search=true

  Q: 提示"数据校验失败"怎么办？
  A: 检查 CSV/JSON 文件格式，确保必填字段完整，参考 README 数据格式说明

  Q: 如何处理急诊手术？
  A: 在 CSV 中设置 emergency=true，系统自动优先调度

【更多信息】

  完整文档请参考 README.md
  技术支持请联系项目维护者
        """
    )

    parser.add_argument(
        "--version",
        action="version",
        version=f"or-schedule {__version__}"
    )

    parser.add_argument(
        "--input", "-i",
        required=True,
        help="手术排班表文件路径（支持 CSV 或 JSON 格式）。"
        " CSV 格式适合手工编辑，JSON 格式适合系统对接。"
        " 必填参数。"
    )

    parser.add_argument(
        "--output", "-o",
        default="./output",
        help="结果输出目录。包含排程结果 JSON、甘特图、大屏 JSON 等。"
        " 默认为 ./output。目录不存在时自动创建。"
    )

    parser.add_argument(
        "--timeout", "-t",
        type=int,
        default=60,
        help="CP-SAT 求解器超时时间，单位秒。"
        " 复杂排程问题可能需要更长时间。"
        " 默认为 60 秒，建议范围 30-300 秒。"
    )

    parser.add_argument(
        "--visualize", "-v",
        action="store_true",
        help="生成交互式甘特图 HTML 文件（schedule_gantt.html）。"
        " 甘特图可在浏览器中打开，显示手术时间线和资源分配情况。"
        " 需要 templates/ 目录存在。"
    )

    parser.add_argument(
        "--nurses",
        default=None,
        help="自定义护士台账 JSON 文件路径。"
        " 如不指定，自动从 data/nurse_pool.json 加载。"
        " 用于接入医院现有护士排班系统。"
    )

    parser.add_argument(
        "--anesthesiologists",
        default=None,
        help="自定义麻醉师台账 JSON 文件路径。"
        " 如不指定，自动从 data/anesthesiologist_pool.json 加载。"
        " 用于接入医院现有麻醉师排班系统。"
    )

    parser.add_argument(
        "--instruments",
        default=None,
        help="自定义器械包台账 JSON 文件路径。"
        " 如不指定，自动从 data/instrument_pool.json 加载。"
        " 器械包包含消毒时间等循环约束信息。"
    )

    parser.add_argument(
        "--rooms",
        default=None,
        help="自定义手术室台账 JSON 文件路径。"
        " 如不指定，自动从 data/operating_rooms.json 加载。"
        " 定义手术室可用时间段和工作日配置。"
    )

    parser.add_argument(
        "--dashboard-only",
        action="store_true",
        help="只生成护士站大屏 JSON（dashboard_output.json）。"
        " 不生成甘特图，适合后台批量处理和系统集成。"
    )

    parser.add_argument(
        "--no-dashboard",
        action="store_true",
        help="不生成护士站大屏 JSON 文件。"
        " 适用于仅需要排程结果 JSON 的场景。"
    )

    return parser.parse_args(args)


def load_surgeries(file_path: str) -> list:
    """根据文件扩展名加载手术数据"""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".csv":
        return load_surgeries_from_csv(file_path)
    elif suffix == ".json":
        return load_surgeries_from_json(file_path)
    else:
        raise ValueError(f"不支持的文件格式: {suffix}，请使用 .csv 或 .json 文件")


def find_default_resource_pool(input_file: str) -> tuple:
    """
    尝试从输入文件同目录的 data/ 子目录加载资源台账。
    返回 (nurses, anesthesiologists, instruments, operating_rooms)
    """
    from .data_loader import load_resource_pool

    input_path = Path(input_file).resolve()
    # 尝试在 input_file/../data/ 或 input_file/../../data/ 查找
    possible_data_dirs = [
        input_path.parent / "data",
        input_path.parent.parent / "data",
    ]

    # 也尝试相对于 or-schedule-optimizer 目录的位置
    or_schedule_dir = Path(__file__).parent.parent
    if (or_schedule_dir / "data").exists():
        possible_data_dirs.append(or_schedule_dir / "data")

    for data_dir in possible_data_dirs:
        nurse_file = data_dir / "nurse_pool.json"
        anesthesiologist_file = data_dir / "anesthesiologist_pool.json"
        instrument_file = data_dir / "instrument_pool.json"
        room_file = data_dir / "operating_rooms.json"

        if all(f.exists() for f in [nurse_file, anesthesiologist_file, instrument_file, room_file]):
            return load_resource_pool(
                nurse_file=str(nurse_file),
                anesthesiologist_file=str(anesthesiologist_file),
                instrument_file=str(instrument_file),
                operating_room_file=str(room_file),
            )

    # 未找到，返回默认资源池
    return get_default_resource_pool()


def ensure_output_dir(output_dir: str) -> Path:
    """确保输出目录存在"""
    path = Path(output_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def print_header():
    """打印 CLI 头部信息"""
    print("=" * 60)
    print("  手术室连台排程优化系统 v{}".format(__version__))
    print("  基于 OR-Tools CP-SAT 约束规划算法")
    print("=" * 60)
    print()


def print_schedule_summary(results: list, makespan: int):
    """打印排程摘要"""
    print("-" * 60)
    print("  排程结果摘要")
    print("-" * 60)
    print(f"  总手术数:    {len(results)}")
    print(f"  预计完工时间: {makespan // 60}小时{makespan % 60}分钟 ({makespan}分钟)")
    print()

    # 按手术室分组统计
    room_stats = {}
    for r in results:
        room_id = r.room_id
        if room_id not in room_stats:
            room_stats[room_id] = {"count": 0, "total_duration": 0}
        room_stats[room_id]["count"] += 1
        duration = (r.end_time - r.start_time).total_seconds() / 60
        room_stats[room_id]["total_duration"] += duration

    print("  手术室负载:")
    for room_id, stats in sorted(room_stats.items()):
        print(f"    {room_id}: {stats['count']}台手术, 占用{stats['total_duration']:.0f}分钟")
    print()


def print_result_table(results: list):
    """打印排程结果表格"""
    print("-" * 60)
    print("  排程详情")
    print("-" * 60)
    print(f"  {'手术ID':<10} {'手术室':<8} {'开始时间':<10} {'结束时间':<10} {'持续':<6} {'护士':<8} {'麻醉师':<10}")
    print("  " + "-" * 58)

    for r in results:
        start_str = r.start_time.strftime("%H:%M")
        end_str = r.end_time.strftime("%H:%M")
        duration = int((r.end_time - r.start_time).total_seconds() / 60)
        nurses = ",".join(r.assigned_nurse_ids) if r.assigned_nurse_ids else "-"
        anes = r.assigned_anesthesiologist_id or "-"

        print(f"  {r.surgery_id:<10} {r.room_id:<8} {start_str:<10} {end_str:<10} {duration:<6} {nurses:<8} {anes:<10}")
    print()


def run(args: Optional[argparse.Namespace] = None) -> int:
    """
    运行 CLI 主逻辑

    Returns:
        0 表示成功，非0表示失败
    """
    if args is None:
        args = parse_args()

    print_header()

    # 加载手术数据
    print(f"[*] 加载手术数据: {args.input}")
    try:
        surgeries = load_surgeries(args.input)
        print(f"    成功加载 {len(surgeries)} 台手术")
    except FileNotFoundError as e:
        print(f"[!] 错误: {e}")
        return 1
    except Exception as e:
        print(f"[!] 错误: 无法解析手术数据 - {e}")
        return 1

    # 加载资源台账
    print(f"[*] 加载资源台账...")
    if args.nurses or args.anesthesiologists or args.instruments or args.rooms:
        # 从指定文件加载
        from .data_loader import load_resource_pool
        nurses, anesthesiologists, instruments, operating_rooms = load_resource_pool(
            nurse_file=args.nurses,
            anesthesiologist_file=args.anesthesiologists,
            instrument_file=args.instruments,
            operating_room_file=args.rooms,
        )
    else:
        # 自动查找 data/ 目录下的资源台账
        nurses, anesthesiologists, instruments, operating_rooms = find_default_resource_pool(args.input)

    print(f"    护士: {len(nurses)}人, 麻醉师: {len(anesthesiologists)}人")
    print(f"    器械包: {len(instruments)}套, 手术室: {len(operating_rooms)}间")

    # 数据校验
    print(f"[*] 校验数据完整性...")
    is_valid, errors = validate_data_completeness(
        surgeries, nurses, anesthesiologists, instruments, operating_rooms
    )
    if not is_valid:
        print(f"[!] 数据校验失败:")
        for err in errors:
            print(f"    - {err}")
        return 1
    print(f"    数据校验通过")

    # 创建求解器配置
    config = SolverConfig(
        time_limit_seconds=args.timeout,
        num_workers=4,
        log_search=False
    )

    # 执行求解
    print(f"[*] 开始求解（超时: {args.timeout}秒）...")
    solver, results = create_scheduling_solver(
        surgeries=surgeries,
        operating_rooms=operating_rooms,
        nurses=nurses,
        anesthesiologists=anesthesiologists,
        instruments=instruments,
        config=config
    )

    if not results:
        print(f"[!] 求解失败，未找到可行解")
        return 1

    makespan = solver.get_makespan()
    print(f"[+] 求解成功！")
    print_schedule_summary(results, makespan)
    print_result_table(results)

    # 确保输出目录存在
    output_dir = ensure_output_dir(args.output)

    # 保存排程结果 JSON
    schedule_output = output_dir / "schedule_results.json"
    print(f"[*] 保存排程结果: {schedule_output}")
    schedule_data = []
    for r in results:
        schedule_data.append({
            "surgery_id": r.surgery_id,
            "room_id": r.room_id,
            "start_time": r.start_time.isoformat(),
            "end_time": r.end_time.isoformat(),
            "assigned_nurse_ids": r.assigned_nurse_ids,
            "assigned_anesthesiologist_id": r.assigned_anesthesiologist_id,
            "assigned_instrument_ids": r.assigned_instrument_ids,
            "makespan": r.makespan,
            "is_feasible": r.is_feasible,
        })
    with open(schedule_output, 'w', encoding='utf-8') as f:
        json.dump(schedule_data, f, ensure_ascii=False, indent=2)

    # 生成护士站大屏 JSON
    if not args.no_dashboard:
        dashboard_output = output_dir / "dashboard_output.json"
        print(f"[*] 生成护士站大屏 JSON: {dashboard_output}")
        generate_dashboard_json(
            schedule_results=results,
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            output_path=str(dashboard_output)
        )

    # 生成甘特图
    if args.visualize and not args.dashboard_only:
        # 执行冲突检测
        conflict_report = detect_conflicts(
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            nurses=nurses,
            anesthesiologists=anesthesiologists,
            instruments=instruments,
            results=results
        )

        if conflict_report.total_conflicts > 0:
            print(f"[!] 检测到 {conflict_report.total_conflicts} 个冲突 "
                  f"({conflict_report.error_count} 错误, {conflict_report.warning_count} 警告)")

        gantt_output = output_dir / "schedule_gantt.html"
        print(f"[*] 生成甘特图: {gantt_output}")
        generate_gantt_chart(
            schedule_results=results,
            surgeries=surgeries,
            operating_rooms=operating_rooms,
            output_path=str(gantt_output),
            conflict_report=conflict_report
        )

    print()
    print(f"[+] 完成！结果已保存到: {output_dir}")
    return 0


def main():
    """入口函数"""
    sys.exit(run())


if __name__ == "__main__":
    main()