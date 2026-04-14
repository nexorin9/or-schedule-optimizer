"""
排程结果导出模块
将排程结果导出为 CSV/Excel 格式，供医院信息系统对接。
"""

import csv
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional

try:
    import openpyxl
    from openpyxl.styles import Font, Alignment, Border, Side, PatternFill
    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False

from .models import ScheduleResult, Surgery


def export_to_csv(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery],
    output_path: str,
    include_header: bool = True
) -> str:
    """
    将排程结果导出为 CSV 格式。

    导出字段：手术ID、患者ID、手术名称、开始时间、结束时间、手术室、分配护士、分配麻醉师、分配器械

    参数:
        schedule_results: 排程结果列表
        surgeries: 原始手术列表（用于获取患者ID和手术名称）
        output_path: 输出 CSV 文件路径
        include_header: 是否包含表头

    返回:
        导出文件路径
    """
    # 构建手术ID到手术对象的映射
    surgery_map: Dict[str, Surgery] = {s.id: s for s in surgeries}

    # 定义 CSV 字段
    fieldnames = [
        '手术ID',
        '患者ID',
        '手术名称',
        '开始时间',
        '结束时间',
        '手术室',
        '分配护士',
        '分配麻醉师',
        '分配器械',
        '总完成时间',
        '是否可行',
        '违反约束'
    ]

    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with open(output_file, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)

        if include_header:
            writer.writeheader()

        for result in schedule_results:
            surgery = surgery_map.get(result.surgery_id)

            row = {
                '手术ID': result.surgery_id,
                '患者ID': surgery.patient_id if surgery else '',
                '手术名称': surgery.procedure_name if surgery else '',
                '开始时间': result.start_time.strftime('%Y-%m-%d %H:%M:%S') if result.start_time else '',
                '结束时间': result.end_time.strftime('%Y-%m-%d %H:%M:%S') if result.end_time else '',
                '手术室': result.room_id,
                '分配护士': ', '.join(result.assigned_nurse_ids) if result.assigned_nurse_ids else '',
                '分配麻醉师': result.assigned_anesthesiologist_id or '',
                '分配器械': ', '.join(result.assigned_instrument_ids) if result.assigned_instrument_ids else '',
                '总完成时间': f"{result.makespan}分钟" if result.makespan else '',
                '是否可行': '是' if result.is_feasible else '否',
                '违反约束': '; '.join(result.violations) if result.violations else ''
            }
            writer.writerow(row)

    return str(output_file)


def export_to_excel(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery],
    output_path: str,
    sheet_name: str = '排程结果'
) -> str:
    """
    将排程结果导出为 Excel 格式。

    导出字段：手术ID、患者ID、手术名称、开始时间、结束时间、手术室、分配护士、分配麻醉师、分配器械

    参数:
        schedule_results: 排程结果列表
        surgeries: 原始手术列表（用于获取患者ID和手术名称）
        output_path: 输出 Excel 文件路径
        sheet_name: 工作表名称

    返回:
        导出文件路径

    异常:
        ImportError: 如果 openpyxl 未安装
    """
    if not OPENPYXL_AVAILABLE:
        raise ImportError(
            "openpyxl 未安装，请运行: pip install openpyxl\n"
            "或者使用 export_to_csv() 函数导出为 CSV 格式"
        )

    # 构建手术ID到手术对象的映射
    surgery_map: Dict[str, Surgery] = {s.id: s for s in surgeries}

    # 创建工作簿
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name

    # 定义表头
    headers = [
        '手术ID',
        '患者ID',
        '手术名称',
        '开始时间',
        '结束时间',
        '手术室',
        '分配护士',
        '分配麻醉师',
        '分配器械',
        '总完成时间',
        '是否可行',
        '违反约束'
    ]

    # 样式定义
    header_font = Font(bold=True, color='FFFFFF', size=11)
    header_fill = PatternFill(start_color='4472C4', end_color='4472C4', fill_type='solid')
    header_alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    cell_alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # 写入表头
    for col, header in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = header_alignment
        cell.border = thin_border

    # 写入数据
    for row_idx, result in enumerate(schedule_results, start=2):
        surgery = surgery_map.get(result.surgery_id)

        row_data = [
            result.surgery_id,
            surgery.patient_id if surgery else '',
            surgery.procedure_name if surgery else '',
            result.start_time.strftime('%Y-%m-%d %H:%M:%S') if result.start_time else '',
            result.end_time.strftime('%Y-%m-%d %H:%M:%S') if result.end_time else '',
            result.room_id,
            ', '.join(result.assigned_nurse_ids) if result.assigned_nurse_ids else '',
            result.assigned_anesthesiologist_id or '',
            ', '.join(result.assigned_instrument_ids) if result.assigned_instrument_ids else '',
            f"{result.makespan}分钟" if result.makespan else '',
            '是' if result.is_feasible else '否',
            '; '.join(result.violations) if result.violations else ''
        ]

        for col, value in enumerate(row_data, start=1):
            cell = ws.cell(row=row_idx, column=col, value=value)
            cell.alignment = cell_alignment
            cell.border = thin_border

            # 高亮不可行的行
            if col == 11 and value == '否':
                cell.fill = PatternFill(start_color='FFC7CE', end_color='FFC7CE', fill_type='solid')

    # 自动调整列宽
    column_widths = {
        'A': 12,  # 手术ID
        'B': 12,  # 患者ID
        'C': 20,  # 手术名称
        'D': 20,  # 开始时间
        'E': 20,  # 结束时间
        'F': 10,  # 手术室
        'G': 20,  # 分配护士
        'H': 15,  # 分配麻醉师
        'H': 20,  # 分配器械
        'I': 12,  # 总完成时间
        'J': 10,  # 是否可行
        'K': 30,  # 违反约束
    }

    # 实际列宽调整（基于内容）
    for col_idx, header in enumerate(headers, start=1):
        max_length = len(header)
        for row_idx in range(2, len(schedule_results) + 2):
            cell_value = str(ws.cell(row=row_idx, column=col_idx).value or '')
            if len(cell_value) > max_length:
                max_length = len(cell_value)
        adjusted_width = min(max_length + 2, 50)  # 最大50个字符
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        ws.column_dimensions[col_letter].width = adjusted_width

    # 设置行高
    ws.row_dimensions[1].height = 25
    for row_idx in range(2, len(schedule_results) + 2):
        ws.row_dimensions[row_idx].height = 20

    # 添加筛选器
    ws.auto_filter.ref = f"A1:{openpyxl.utils.get_column_letter(len(headers))}{len(schedule_results) + 1}"

    # 冻结首行
    ws.freeze_panes = 'A2'

    # 保存文件
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_file)

    return str(output_file)


def get_export_summary(
    schedule_results: List[ScheduleResult],
    surgeries: List[Surgery]
) -> Dict[str, Any]:
    """
    获取导出的摘要信息，用于预览。

    参数:
        schedule_results: 排程结果列表
        surgeries: 原始手术列表

    返回:
        摘要信息字典
    """
    total = len(schedule_results)
    feasible = sum(1 for r in schedule_results if r.is_feasible)
    infeasible = total - feasible

    # 按手术室分组统计
    room_stats: Dict[str, int] = {}
    for result in schedule_results:
        room_stats[result.room_id] = room_stats.get(result.room_id, 0) + 1

    # 计算平均手术时长
    total_duration = 0
    for result in schedule_results:
        if result.start_time and result.end_time:
            total_duration += (result.end_time - result.start_time).total_seconds() / 60
    avg_duration = total_duration / total if total > 0 else 0

    return {
        'total_surgeries': total,
        'feasible_count': feasible,
        'infeasible_count': infeasible,
        'room_statistics': room_stats,
        'average_surgery_duration_minutes': round(avg_duration, 1),
        'total_makespan_minutes': max((r.makespan for r in schedule_results), default=0)
    }
