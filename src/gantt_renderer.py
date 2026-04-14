"""
排程甘特图 HTML 生成器
用 Chart.js 实现手术排程甘特图可视化，支持手术室颜色编码和悬停详情。
"""

import os
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from pathlib import Path

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .conflict_detector import ConflictReport

from .models import ScheduleResult, Surgery, OperatingRoom
from .data_loader import HistoricalSchedule


class GanttChartRenderer:
    """
    手术排程甘特图渲染器

    使用 Chart.js 生成交互式甘特图，支持：
    - 手术室颜色编码
    - 悬停显示手术详情
    - 优先级颜色标记
    """

    # 手术室颜色配置
    ROOM_COLORS = [
        'rgba(54, 162, 235, 0.85)',   # 蓝色 - OR001
        'rgba(255, 99, 132, 0.85)',   # 红色 - OR002
        'rgba(75, 192, 192, 0.85)',   # 青色 - OR003
        'rgba(255, 206, 86, 0.85)',   # 黄色 - OR004
        'rgba(153, 102, 255, 0.85)', # 紫色 - OR005
        'rgba(255, 159, 64, 0.85)',  # 橙色 - OR006
    ]

    # 优先级颜色
    PRIORITY_COLORS = {
        1: 'rgba(255, 0, 0, 0.9)',      # 红色 - 最高优先级
        2: 'rgba(255, 127, 0, 0.85)',    # 橙色
        3: 'rgba(255, 193, 7, 0.85)',    # 黄色
        4: 'rgba(76, 175, 80, 0.85)',    # 绿色
        5: 'rgba(0, 123, 255, 0.85)',   # 蓝色
    }

    def __init__(self, schedule_results: List[ScheduleResult], surgeries: List[Surgery],
                 operating_rooms: List[OperatingRoom], output_path: Optional[str] = None,
                 conflict_report: Optional['ConflictReport'] = None,
                 actual_results: Optional[List[ScheduleResult]] = None,
                 historical_schedules: Optional[List[HistoricalSchedule]] = None):
        """
        初始化甘特图渲染器

        Args:
            schedule_results: 排程结果列表（计划排程）
            surgeries: 手术列表（用于获取详情）
            operating_rooms: 手术室列表
            output_path: 输出 HTML 文件路径
            conflict_report: 冲突检测报告（可选，用于标记冲突手术）
            actual_results: 实际执行结果列表（可选，用于实际vs计划对比）
            historical_schedules: 历史排程列表（可选，用于历史对比）
        """
        self.schedule_results = schedule_results
        self.surgeries = {s.id: s for s in surgeries}
        self.operating_rooms = {r.id: r for r in operating_rooms}
        self.output_path = output_path or self._get_default_output_path()
        self.conflict_report = conflict_report
        # 实际执行结果（用于实际vs计划对比）
        self.actual_results = {r.surgery_id: r for r in actual_results} if actual_results else {}
        # 历史排程数据（用于历史对比）
        self.historical_schedules = historical_schedules or []

        # 收集所有手术室 ID，按顺序排列
        self.room_ids = [r.id for r in operating_rooms]
        self.room_names = {r.id: r.name for r in operating_rooms}

        # 构建冲突手术映射
        self._conflict_map = self._build_conflict_map()

    def _build_conflict_map(self) -> Dict[str, List[Dict]]:
        """
        构建冲突映射：手术ID -> 冲突列表

        Returns:
            Dict: {surgery_id: [{type, severity, message, details}, ...]}
        """
        if not self.conflict_report:
            return {}

        conflict_map: Dict[str, List[Dict]] = {}

        for conflict in self.conflict_report.conflicts:
            # 解析涉及的手术ID
            surgery_ids = conflict.surgery_id.split(',')
            for sid in surgery_ids:
                sid = sid.strip()
                if sid not in conflict_map:
                    conflict_map[sid] = []
                conflict_map[sid].append({
                    'type': conflict.conflict_type,
                    'severity': conflict.severity,
                    'message': conflict.message,
                    'details': conflict.details
                })

        return conflict_map

    def _has_conflict(self, surgery_id: str) -> bool:
        """检查手术是否有冲突"""
        return surgery_id in self._conflict_map

    def _get_conflict_color(self, surgery_id: str) -> str:
        """
        获取冲突标记颜色
        - error: 红色边框
        - warning: 橙色边框
        """
        if not self._has_conflict(surgery_id):
            return ""

        # 检查是否有 error 级别的冲突
        for conflict in self._conflict_map.get(surgery_id, []):
            if conflict['severity'] == 'error':
                return 'rgba(255, 0, 0, 0.9)'  # 红色

        return 'rgba(255, 165, 0, 0.85)'  # 橙色（warning）

    def _build_conflict_tooltip_html(self, surgery_id: str) -> str:
        """生成冲突 tooltip HTML"""
        if not self._has_conflict(surgery_id):
            return ""

        conflicts = self._conflict_map.get(surgery_id, [])
        html = '<div class="tooltip-conflict-section">'
        html += '<div class="tooltip-conflict-header">⚠️ 冲突预警</div>'

        for conflict in conflicts:
            severity_icon = '❌' if conflict['severity'] == 'error' else '⚠️'
            html += f'<div class="tooltip-conflict-item">'
            html += f'{severity_icon} [{conflict["type"]}] {conflict["message"]}'
            html += '</div>'

        html += '</div>'
        return html

    def _render_conflict_html(self, surgery_id: str) -> str:
        """为手术生成冲突 HTML 片段（用于嵌入 JS）"""
        if not self._has_conflict(surgery_id):
            return ''

        conflicts = self._conflict_map.get(surgery_id, [])
        parts = []
        for conflict in conflicts:
            severity_icon = '❌' if conflict['severity'] == 'error' else '⚠️'
            parts.append(f'{severity_icon} [{conflict["type"]}] {conflict["message"]}')

        return '<div class="tooltip-conflict-section"><div class="tooltip-conflict-header">⚠️ 冲突预警</div>' + \
               ''.join(f'<div class="tooltip-conflict-item">{p}</div>' for p in parts) + \
               '</div>'

    def _get_default_output_path(self) -> str:
        """获取默认输出路径"""
        current_dir = Path(__file__).parent.parent
        return str(current_dir / "templates" / "schedule_gantt.html")

    def _minutes_to_time_str(self, minutes: int) -> str:
        """将分钟数转换为时间字符串 (HH:MM)"""
        hours = minutes // 60
        mins = minutes % 60
        return f"{hours:02d}:{mins:02d}"

    def _get_room_color(self, room_id: str) -> str:
        """获取手术室颜色"""
        try:
            idx = self.room_ids.index(room_id)
            return self.ROOM_COLORS[idx % len(self.ROOM_COLORS)]
        except ValueError:
            return self.ROOM_COLORS[0]

    def _get_priority_color(self, surgery: Surgery) -> str:
        """获取优先级颜色"""
        priority = surgery.effective_priority()
        return self.PRIORITY_COLORS.get(priority, self.ROOM_COLORS[4])

    def _build_chart_data(self) -> Dict:
        """构建 Chart.js 数据结构"""
        # 按手术室分组
        room_surgeries: Dict[str, List] = {rid: [] for rid in self.room_ids}

        for result in self.schedule_results:
            surgery = self.surgeries.get(result.surgery_id)
            if not surgery:
                continue

            # 计算开始和结束时间（分钟）
            base_date = result.start_time.replace(hour=0, minute=0, second=0, microsecond=0)
            start_minutes = int((result.start_time - base_date).total_seconds() / 60)
            end_minutes = int((result.end_time - base_date).total_seconds() / 60)
            duration = end_minutes - start_minutes

            # 检查是否有实际执行数据
            has_actual = result.surgery_id in self.actual_results
            actual_data = None
            if has_actual:
                actual_result = self.actual_results[result.surgery_id]
                if actual_result.has_actual_times():
                    actual_start = actual_result.actual_start_time
                    actual_end = actual_result.actual_end_time
                    if actual_start and actual_end:
                        actual_base = actual_start.replace(hour=0, minute=0, second=0, microsecond=0)
                        actual_start_minutes = int((actual_start - actual_base).total_seconds() / 60)
                        actual_end_minutes = int((actual_end - actual_base).total_seconds() / 60)
                        actual_duration = actual_end_minutes - actual_start_minutes
                        # 计算偏差
                        deviation = actual_start_minutes - start_minutes  # 正数=延误，负数=提前
                        actual_data = {
                            'actual_start_minutes': actual_start_minutes,
                            'actual_end_minutes': actual_end_minutes,
                            'actual_duration': actual_duration,
                            'actual_start_str': actual_start.strftime('%H:%M'),
                            'actual_end_str': actual_end.strftime('%H:%M'),
                            'deviation_minutes': deviation,
                            'deviation_str': f"+{deviation}分钟" if deviation > 0 else f"{deviation}分钟" if deviation < 0 else "准时",
                            'is_delayed': deviation > 0,
                            'is_early': deviation < 0,
                        }

            surgery_data = {
                'id': surgery.id,
                'patient_id': surgery.patient_id,
                'procedure_name': surgery.procedure_name,
                'start_minutes': start_minutes,
                'end_minutes': end_minutes,
                'duration': duration,
                'start_time_str': result.start_time.strftime('%H:%M'),
                'end_time_str': result.end_time.strftime('%H:%M'),
                'room_id': result.room_id,
                'room_name': self.room_names.get(result.room_id, result.room_id),
                'priority': surgery.effective_priority(),
                'is_emergency': surgery.emergency,
                'assigned_nurses': result.assigned_nurse_ids,
                'assigned_anesthesiologist': result.assigned_anesthesiologist_id,
                'assigned_instruments': result.assigned_instrument_ids,
                'makespan': result.makespan,
                'has_conflict': self._has_conflict(surgery.id),
                'conflict_color': self._get_conflict_color(surgery.id),
                'conflicts': self._conflict_map.get(surgery.id, []),
                'conflict_html': self._render_conflict_html(surgery.id),
                # 实际vs计划对比数据
                'has_actual': has_actual,
                'actual': actual_data,
            }
            room_surgeries[result.room_id].append(surgery_data)

        # 构建历史排程数据映射
        historical_map: Dict[str, Dict] = {}
        for hist in self.historical_schedules:
            key = hist.surgery_id
            if key not in historical_map:
                base_date = hist.start_time.replace(hour=0, minute=0, second=0, microsecond=0)
                start_minutes = int((hist.start_time - base_date).total_seconds() / 60)
                end_minutes = int((hist.end_time - base_date).total_seconds() / 60)
                historical_map[key] = {
                    'start_minutes': start_minutes,
                    'end_minutes': end_minutes,
                    'duration': end_minutes - start_minutes,
                    'start_time_str': hist.start_time.strftime('%H:%M'),
                    'end_time_str': hist.end_time.strftime('%H:%M'),
                    'room_id': hist.room_id,
                    'actual_duration': hist.actual_duration,
                    'delay_minutes': hist.delay_minutes,
                    'notes': hist.notes or '',
                }

        # 将历史数据添加到每个手术
        for room_id in room_surgeries:
            for surgery_data in room_surgeries[room_id]:
                surgery_id = surgery_data['id']
                if surgery_id in historical_map:
                    surgery_data['has_historical'] = True
                    surgery_data['historical'] = historical_map[surgery_id]
                else:
                    surgery_data['has_historical'] = False

        return room_surgeries

    def _generate_datasets(self, room_surgeries: Dict) -> List[Dict]:
        """生成 Chart.js datasets（支持实际vs计划对比 + 历史排程叠加）"""
        datasets = []

        # 检查是否有任何实际数据
        has_any_actual = any(
            s.get('has_actual', False) and s.get('actual')
            for surgeries in room_surgeries.values()
            for s in surgeries
        )

        # 检查是否有任何历史数据
        has_any_historical = any(
            s.get('has_historical', False)
            for surgeries in room_surgeries.values()
            for s in surgeries
        )

        for room_id in self.room_ids:
            surgeries = room_surgeries.get(room_id, [])
            room_name = self.room_names.get(room_id, room_id)
            room_color = self._get_room_color(room_id)

            if not surgeries:
                # 空手术室 - 添加一个空白条目用于显示标签
                datasets.append({
                    'label': room_name,
                    'data': [{'x': 0, 'y': room_id, 'w': 0, 'surgery': None}],
                    'backgroundColor': 'transparent',
                    'borderColor': 'transparent',
                    'borderWidth': 0,
                    'barPercentage': 0.6,
                })
                continue

            # 按开始时间排序
            surgeries.sort(key=lambda x: x['start_minutes'])

            # 计划数据（原始颜色，半透明）
            planned_data = []
            # 实际数据（深色实心）
            actual_data = []
            # 历史数据（灰色虚线）
            historical_data = []

            for surgery in surgeries:
                planned_data.append({
                    'x': [surgery['start_minutes'], surgery['end_minutes']],
                    'y': room_id,
                    'surgery': surgery,
                })
                # 如果有实际数据，创建实际条
                if surgery.get('has_actual') and surgery.get('actual'):
                    actual = surgery['actual']
                    actual_data.append({
                        'x': [actual['actual_start_minutes'], actual['actual_end_minutes']],
                        'y': room_id,
                        'surgery': surgery,
                    })
                # 如果有历史数据，创建历史条（虚线）
                if surgery.get('has_historical') and surgery.get('historical'):
                    hist = surgery['historical']
                    historical_data.append({
                        'x': [hist['start_minutes'], hist['end_minutes']],
                        'y': room_id,
                        'surgery': surgery,
                    })

            # 检查是否有冲突手术
            has_any_conflict = any(s.get('has_conflict', False) for s in surgeries)

            # 添加计划数据集（半透明）
            datasets.append({
                'label': room_name + ' (计划)',
                'data': planned_data,
                'backgroundColor': room_color.replace('0.85', '0.4'),  # 半透明
                'borderColor': room_color.replace('0.85', '0.6'),
                'borderWidth': 2,
                'borderRadius': 4,
                'barPercentage': 0.5,
                'hasConflicts': has_any_conflict,
                'isPlanned': True,
            })

            # 如果有实际数据，添加实际数据集（实心）
            if actual_data:
                # 使用深色版本
                actual_color = room_color.replace('0.85', '1') if '0.85' in room_color else room_color
                datasets.append({
                    'label': room_name + ' (实际)',
                    'data': actual_data,
                    'backgroundColor': actual_color,
                    'borderColor': actual_color,
                    'borderWidth': 2,
                    'borderRadius': 4,
                    'barPercentage': 0.5,
                    'hasConflicts': has_any_conflict,
                    'isActual': True,
                })

            # 如果有历史数据，添加历史数据集（虚线边框）
            if historical_data:
                historical_color = 'rgba(128, 128, 128, 0.8)'  # 灰色
                datasets.append({
                    'label': room_name + ' (历史)',
                    'data': historical_data,
                    'backgroundColor': 'transparent',
                    'borderColor': historical_color,
                    'borderWidth': 3,
                    'borderRadius': 4,
                    'barPercentage': 0.5,
                    'hasConflicts': has_any_conflict,
                    'isHistorical': True,
                })

        return datasets

    def _generate_html(self, room_surgeries: Dict) -> str:
        """生成完整的 HTML 页面"""
        datasets = self._generate_datasets(room_surgeries)
        datasets_json = self._escape_json(str(datasets))

        # 收集所有手术信息用于 tooltip
        all_surgeries = []
        for results in room_surgeries.values():
            all_surgeries.extend(results)
        all_surgeries_json = self._escape_json(str(all_surgeries))

        makespan = max(
            (r.end_time for r in self.schedule_results),
            default=datetime.now(),
            key=lambda dt: (dt.hour * 60 + dt.minute)
        )
        makespan_minutes = makespan.hour * 60 + makespan.minute if makespan else 720

        html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>手术室排程甘特图</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/chartjs-chart-matrix@2.0.1/dist/chartjs-chart-matrix.min.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 20px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }}
        .header h1 {{
            color: #2d3748;
            font-size: 24px;
            margin-bottom: 8px;
        }}
        .header p {{
            color: #718096;
            font-size: 14px;
        }}
        .stats {{
            display: flex;
            gap: 24px;
            margin-top: 16px;
            flex-wrap: wrap;
        }}
        .stat-item {{
            background: #f7fafc;
            padding: 12px 20px;
            border-radius: 8px;
            border-left: 4px solid #667eea;
        }}
        .stat-item .label {{
            color: #718096;
            font-size: 12px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}
        .stat-item .value {{
            color: #2d3748;
            font-size: 20px;
            font-weight: 600;
            margin-top: 4px;
        }}
        .chart-container {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        }}
        .chart-wrapper {{
            position: relative;
            height: 500px;
            margin-top: 20px;
        }}
        .legend {{
            display: flex;
            gap: 20px;
            margin-top: 20px;
            flex-wrap: wrap;
            justify-content: center;
        }}
        .legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 13px;
            color: #4a5568;
        }}
        .legend-color {{
            width: 16px;
            height: 16px;
            border-radius: 4px;
        }}
        .priority-legend {{
            display: flex;
            gap: 16px;
            margin-left: 40px;
            padding-left: 20px;
            border-left: 1px solid #e2e8f0;
        }}
        .tooltip-custom {{
            position: absolute;
            background: rgba(0, 0, 0, 0.85);
            color: white;
            padding: 12px 16px;
            border-radius: 8px;
            font-size: 13px;
            pointer-events: none;
            z-index: 1000;
            max-width: 300px;
            display: none;
            box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
        }}
        .tooltip-custom.visible {{
            display: block;
        }}
        .tooltip-title {{
            font-weight: 600;
            font-size: 14px;
            margin-bottom: 8px;
            padding-bottom: 8px;
            border-bottom: 1px solid rgba(255, 255, 255, 0.2);
        }}
        .tooltip-row {{
            display: flex;
            justify-content: space-between;
            margin: 4px 0;
        }}
        .tooltip-label {{
            color: #a0aec0;
        }}
        .tooltip-value {{
            font-weight: 500;
            margin-left: 16px;
        }}
        .tooltip-emergency {{
            background: #e53e3e;
            color: white;
            padding: 2px 8px;
            border-radius: 4px;
            font-size: 11px;
            font-weight: 600;
            margin-left: 8px;
        }}
        .tooltip-conflict-section {{
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px solid rgba(255, 255, 255, 0.2);
        }}
        .tooltip-conflict-header {{
            color: #ffa500;
            font-weight: 600;
            margin-bottom: 8px;
        }}
        .tooltip-conflict-item {{
            font-size: 12px;
            color: #ffd700;
            margin: 4px 0;
            padding: 4px;
            background: rgba(255, 0, 0, 0.15);
            border-radius: 4px;
            border-left: 3px solid #ff4500;
        }}
        .conflict-marker {{
            position: absolute;
            top: 0;
            right: 0;
            width: 0;
            height: 0;
            border-top: 12px solid red;
            border-left: 12px solid transparent;
        }}
        .deviation-legend {{
            margin-left: 40px;
            padding-left: 20px;
            border-left: 1px solid #e2e8f0;
        }}
        .actual-legend {{
            margin-left: 40px;
            padding-left: 20px;
            border-left: 1px solid #e2e8f0;
        }}
        .historical-legend {{
            margin-left: 40px;
            padding-left: 20px;
            border-left: 1px solid #e2e8f0;
        }}
        .tooltip-historical-section {{
            margin-top: 12px;
            padding-top: 12px;
            border-top: 1px solid rgba(255, 255, 255, 0.2);
        }}
        .tooltip-historical-header {{
            color: #a0aec0;
            font-weight: 600;
            margin-bottom: 8px;
        }}
        .tooltip-historical-item {{
            font-size: 12px;
            color: #cbd5e0;
            margin: 4px 0;
            padding: 4px;
            background: rgba(128, 128, 128, 0.15);
            border-radius: 4px;
            border-left: 3px solid #808080;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>手术室连台排程甘特图</h1>
            <p>基于 CP-SAT 算法优化的手术室排程结果可视化</p>
            <div class="stats">
                <div class="stat-item">
                    <div class="label">手术总数</div>
                    <div class="value">{len(self.schedule_results)}</div>
                </div>
                <div class="stat-item">
                    <div class="label">手术室数量</div>
                    <div class="value">{len(self.operating_rooms)}</div>
                </div>
                <div class="stat-item">
                    <div class="label">预计完工时间</div>
                    <div class="value">{self._minutes_to_time_str(makespan_minutes)}</div>
                </div>
                <div class="stat-item">
                    <div class="label">急诊手术</div>
                    <div class="value">{sum(1 for s in self.surgeries.values() if s.emergency)}</div>
                </div>
                {self._generate_conflict_stats_html()}
                {self._generate_deviation_stats_html()}
            </div>
        </div>

        <div class="chart-container">
            <div class="chart-wrapper">
                <canvas id="ganttChart"></canvas>
            </div>
            <div class="legend">
                <span style="color: #4a5568; font-weight: 500;">手术室：</span>
                {self._generate_legend_html()}
            </div>
        </div>
    </div>

    <div id="tooltip" class="tooltip-custom"></div>

    <script>
        const ROOM_COLORS = {str(self.ROOM_COLORS)};
        const datasets = {datasets_json};
        const allSurgeries = {all_surgeries_json};

        // 检查是否有实际数据
        const hasActualData = datasets.some(ds => ds.isActual);

        // 构建 Chart.js 数据
        const chartDatasets = datasets.map((ds, idx) => {{
            const color = ROOM_COLORS[idx % ROOM_COLORS.length];
            const barData = ds.data.filter(d => d.surgery !== null).map(d => {{
                // x 可以是 [start, end] 数组或单个值
                const xVal = d.x;
                const startMin = Array.isArray(xVal) ? xVal[0] : xVal;
                const endMin = Array.isArray(xVal) ? xVal[1] : xVal + (d.surgery ? d.surgery.duration : 0);
                const duration = endMin - startMin;
                return {{
                    x: startMin,
                    w: duration,
                    xEnd: endMin,
                    y: d.y || ds.label,
                    surgery: d.surgery
                }};
            }});

            // 添加空数据条目用于显示 Y 轴标签
            if (barData.length === 0) {{
                barData.push({{
                    x: 0,
                    w: 0,
                    xEnd: 0,
                    y: ds.label,
                    surgery: null
                }});
            }}

            return {{
                label: ds.label,
                data: barData,
                backgroundColor: ds.backgroundColor || color,
                borderColor: ds.borderColor || color.replace('0.85', '1'),
                borderWidth: 2,
                borderRadius: 6,
                barPercentage: 0.5,
                isPlanned: ds.isPlanned || false,
                isActual: ds.isActual || false,
            }};
        }});

        // 获取 Y 轴标签（手术室名称，去除 (计划)/(实际) 后缀）
        const roomLabels = [...new Set(datasets.map(ds => ds.label.replace(' (计划)', '').replace(' (实际)', '')))];

        const ctx = document.getElementById('ganttChart').getContext('2d');

        // 格式化 X 轴时间
        const tickCallback = (value) => {{
            const hours = Math.floor(value / 60);
            const mins = value % 60;
            return hours + ':' + (mins < 10 ? '0' : '') + mins;
        }};

        const chart = new Chart(ctx, {{
            type: 'bar',
            data: {{
                labels: roomLabels,
                datasets: chartDatasets
            }},
            options: {{
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        display: false
                    }},
                    tooltip: {{
                        enabled: false,
                        external: function(context) {{
                            const tooltipEl = document.getElementById('tooltip');

                            context.chart.canvas.addEventListener('mousemove', (e) => {{
                                const elements = context.chart.getElementsAtEventForMode(e, 'point', {{intersect: true}}, false);
                                if (elements.length > 0) {{
                                    const element = elements[0];
                                    const datasetIndex = element.datasetIndex;
                                    const dataIndex = element.dataIndex;
                                    const surgery = chartDatasets[datasetIndex].data[dataIndex].surgery;

                                    if (surgery) {{
                                        // 判断是计划条还是实际条
                                        const isPlannedBar = chartDatasets[datasetIndex] && chartDatasets[datasetIndex].isPlanned;
                                        const isActualBar = chartDatasets[datasetIndex] && chartDatasets[datasetIndex].isActual;

                                        let tooltipContent = `
                                            <div class="tooltip-title">
                                                ${{surgery.procedure_name}}
                                                ${{surgery.is_emergency ? '<span class="tooltip-emergency">急诊</span>' : ''}}
                                                ${{isPlannedBar ? '<span style="background: #667eea; color: white; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 8px;">计划</span>' : ''}}
                                                ${{isActualBar ? '<span style="background: #48bb78; color: white; padding: 2px 8px; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 8px;">实际</span>' : ''}}
                                            </div>
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">患者ID：</span>
                                                <span class="tooltip-value">${{surgery.patient_id}}</span>
                                            </div>
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">手术ID：</span>
                                                <span class="tooltip-value">${{surgery.id}}</span>
                                            </div>
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">手术室：</span>
                                                <span class="tooltip-value">${{surgery.room_name}}</span>
                                            </div>`;

                                        // 如果有实际数据，显示实际vs计划对比
                                        if (surgery.has_actual && surgery.actual) {{
                                            const actual = surgery.actual;
                                            tooltipContent += `
                                            <div style="margin-top: 8px; padding-top: 8px; border-top: 1px solid rgba(255,255,255,0.2);">
                                                <div style="color: #a0aec0; font-size: 11px; margin-bottom: 6px;">实际 vs 计划对比</div>
                                                <div class="tooltip-row">
                                                    <span class="tooltip-label">计划时间：</span>
                                                    <span class="tooltip-value">${{surgery.start_time_str}} - ${{surgery.end_time_str}}</span>
                                                </div>
                                                <div class="tooltip-row">
                                                    <span class="tooltip-label">实际时间：</span>
                                                    <span class="tooltip-value">${{actual.actual_start_str}} - ${{actual.actual_end_str}}</span>
                                                </div>
                                                <div class="tooltip-row">
                                                    <span class="tooltip-label">偏差：</span>
                                                    <span class="tooltip-value" style="color: ${{actual.is_delayed ? '#fc8181' : actual.is_early ? '#68d391' : '#fff'}}">${{actual.deviation_str}}</span>
                                                </div>
                                            </div>`;
                                        }} else {{
                                            // 没有实际数据，显示计划时间
                                            tooltipContent += `
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">开始时间：</span>
                                                <span class="tooltip-value">${{surgery.start_time_str}}</span>
                                            </div>
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">结束时间：</span>
                                                <span class="tooltip-value">${{surgery.end_time_str}}</span>
                                            </div>
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">持续时间：</span>
                                                <span class="tooltip-value">${{surgery.duration}} 分钟</span>
                                            </div>`;
                                        }}

                                        tooltipContent += `
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">优先级：</span>
                                                <span class="tooltip-value">${{surgery.priority === 1 ? '最高' : surgery.priority}}</span>
                                            </div>
                                            ${{surgery.assigned_nurses && surgery.assigned_nurses.length > 0 ? `
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">分配护士：</span>
                                                <span class="tooltip-value">${{surgery.assigned_nurses.join(', ')}}</span>
                                            </div>` : ''}}
                                            ${{surgery.assigned_anesthesiologist ? `
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">麻醉师：</span>
                                                <span class="tooltip-value">${{surgery.assigned_anesthesiologist}}</span>
                                            </div>` : ''}}
                                            ${{surgery.assigned_instruments && surgery.assigned_instruments.length > 0 ? `
                                            <div class="tooltip-row">
                                                <span class="tooltip-label">使用器械：</span>
                                                <span class="tooltip-value">${{surgery.assigned_instruments.join(', ')}}</span>
                                            </div>` : ''}}
                                            ${{surgery.has_conflict ? surgery.conflict_html : ''}}
                                        `;
                                        tooltipEl.innerHTML = tooltipContent;
                                        tooltipEl.classList.add('visible');

                                        const rect = context.chart.canvas.getBoundingClientRect();
                                        tooltipEl.style.left = (e.clientX - rect.left + 10) + 'px';
                                        tooltipEl.style.top = (e.clientY - rect.top - 10) + 'px';
                                    }}
                            }});

                            context.chart.canvas.addEventListener('mouseout', () => {{
                                tooltipEl.classList.remove('visible');
                            }});
                        }}
                    }}
                }},
                scales: {{
                    x: {{
                        type: 'linear',
                        position: 'top',
                        min: 0,
                        max: {makespan_minutes + 60},
                        title: {{
                            display: true,
                            text: '时间',
                            color: '#4a5568',
                            font: {{ size: 13, weight: '500' }}
                        }},
                        ticks: {{
                            callback: tickCallback,
                            color: '#718096',
                            font: {{ size: 11 }}
                        }},
                        grid: {{
                            color: '#e2e8f0'
                        }}
                    }},
                    y: {{
                        title: {{
                            display: true,
                            text: '手术室',
                            color: '#4a5568',
                            font: {{ size: 13, weight: '500' }}
                        }},
                        ticks: {{
                            color: '#4a5568',
                            font: {{ size: 12, weight: '500' }}
                        }},
                        grid: {{
                            display: false
                        }}
                    }}
                }}
            }}
        }});
    </script>
</body>
</html>'''
        return html

    def _generate_legend_html(self) -> str:
        """生成图例 HTML"""
        legend_html = ''
        for idx, room_id in enumerate(self.room_ids):
            room_name = self.room_names.get(room_id, room_id)
            color = self.ROOM_COLORS[idx % len(self.ROOM_COLORS)]
            legend_html += f'''
                <div class="legend-item">
                    <div class="legend-color" style="background: {color}"></div>
                    <span>{room_name}</span>
                </div>'''

        # 检查是否有实际数据
        has_actual = bool(self.actual_results)

        legend_html += f'''
                <div class="priority-legend">
                    <span style="color: #4a5568; font-weight: 500;">优先级：</span>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(255, 0, 0, 0.9)"></div>
                        <span>最高 (急诊)</span>
                    </div>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(255, 127, 0, 0.85)"></div>
                        <span>高</span>
                    </div>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(255, 193, 7, 0.85)"></div>
                        <span>中</span>
                    </div>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(0, 123, 255, 0.85)"></div>
                        <span>低</span>
                    </div>
                </div>'''

        # 如果有实际数据，添加实际vs计划图例
        if has_actual:
            legend_html += '''
                <div class="actual-legend">
                    <span style="color: #4a5568; font-weight: 500;">实际vs计划：</span>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(54, 162, 235, 0.4); border: 2px solid rgba(54, 162, 235, 0.6);"></div>
                        <span>计划条 (半透明)</span>
                    </div>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(54, 162, 235, 1);"></div>
                        <span>实际条 (实心)</span>
                    </div>
                </div>'''

        # 如果有历史数据，添加历史排程图例
        has_historical = bool(self.historical_schedules)
        if has_historical:
            legend_html += '''
                <div class="historical-legend">
                    <span style="color: #4a5568; font-weight: 500;">历史对比：</span>
                    <div class="legend-item">
                        <div class="legend-color" style="background: transparent; border: 3px dashed rgba(128, 128, 128, 0.8);"></div>
                        <span>历史排程 (虚线)</span>
                    </div>
                </div>'''

        legend_html += self._generate_conflict_legend_html()
        return legend_html

    def _generate_conflict_legend_html(self) -> str:
        """生成冲突标记图例 HTML"""
        if not self.conflict_report or self.conflict_report.total_conflicts == 0:
            return ''

        return '''
                <div class="conflict-legend" style="margin-left: 40px; padding-left: 20px; border-left: 1px solid #e2e8f0;">
                    <span style="color: #4a5568; font-weight: 500;">冲突标记：</span>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(255, 0, 0, 0.9); border: 2px solid red;"></div>
                        <span>错误 (红色边框)</span>
                    </div>
                    <div class="legend-item">
                        <div class="legend-color" style="background: rgba(255, 165, 0, 0.85); border: 2px solid orange;"></div>
                        <span>警告 (橙色边框)</span>
                    </div>
                </div>'''

    def _generate_conflict_stats_html(self) -> str:
        """生成冲突统计 HTML"""
        if not self.conflict_report or self.conflict_report.total_conflicts == 0:
            return ''

        error_count = self.conflict_report.error_count
        warning_count = self.conflict_report.warning_count

        # 根据是否有错误设置颜色
        if error_count > 0:
            border_color = '#e53e3e'
            value_color = '#e53e3e'
        else:
            border_color = '#ffa500'
            value_color = '#ffa500'

        return f'''
                <div class="stat-item" style="border-left-color: {border_color};">
                    <div class="label" style="color: {value_color};">冲突预警</div>
                    <div class="value" style="color: {value_color};">{error_count} 错误, {warning_count} 警告</div>
                </div>'''

    def _generate_deviation_stats_html(self) -> str:
        """生成实际vs计划偏差统计 HTML"""
        if not self.actual_results:
            return ''

        deviations = []
        delayed_count = 0
        early_count = 0
        on_time_count = 0

        for result in self.schedule_results:
            if result.surgery_id in self.actual_results:
                actual = self.actual_results[result.surgery_id]
                if actual.has_actual_times():
                    deviation = actual.get_deviation_minutes()
                    if deviation is not None:
                        deviations.append(deviation)
                        if deviation > 0:
                            delayed_count += 1
                        elif deviation < 0:
                            early_count += 1
                        else:
                            on_time_count += 1

        if not deviations:
            return ''

        avg_deviation = sum(deviations) / len(deviations)
        max_delay = max(deviations)
        max_early = min(deviations)

        # 根据平均偏差设置颜色
        if avg_deviation > 10:
            border_color = '#e53e3e'
            value_color = '#e53e3e'
        elif avg_deviation > 0:
            border_color = '#ffa500'
            value_color = '#ffa500'
        else:
            border_color = '#48bb78'
            value_color = '#48bb78'

        avg_str = f"+{avg_deviation:.0f}分钟" if avg_deviation > 0 else f"{avg_deviation:.0f}分钟"

        return f'''
                <div class="stat-item" style="border-left-color: {border_color};">
                    <div class="label" style="color: {value_color};">实际vs计划</div>
                    <div class="value" style="color: {value_color};">平均偏差 {avg_str}</div>
                </div>
                <div class="stat-item" style="border-left-color: #48bb78;">
                    <div class="label">准时/提前</div>
                    <div class="value" style="color: #48bb78;">{on_time_count + early_count}台</div>
                </div>
                <div class="stat-item" style="border-left-color: #ffa500;">
                    <div class="label">延误</div>
                    <div class="value" style="color: #ffa500;">{delayed_count}台</div>
                </div>'''

    def _escape_json(self, s: str) -> str:
        """转义 JSON 字符串"""
        return (s.replace('\\', '\\\\')
                 .replace('"', '\\"')
                 .replace('\n', '\\n')
                 .replace('\r', '\\r')
                 .replace('\t', '\\t'))

    def render(self) -> str:
        """
        渲染甘特图 HTML

        Returns:
            输出 HTML 文件的路径
        """
        # 确保输出目录存在
        output_dir = os.path.dirname(self.output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)

        # 构建数据
        room_surgeries = self._build_chart_data()

        # 生成 HTML
        html = self._generate_html(room_surgeries)

        # 写入文件
        with open(self.output_path, 'w', encoding='utf-8') as f:
            f.write(html)

        return self.output_path


def generate_gantt_chart(schedule_results: List[ScheduleResult], surgeries: List[Surgery],
                        operating_rooms: List[OperatingRoom], output_path: Optional[str] = None,
                        conflict_report: Optional['ConflictReport'] = None,
                        actual_results: Optional[List[ScheduleResult]] = None,
                        historical_schedules: Optional[List[HistoricalSchedule]] = None) -> str:
    """
    便捷函数：生成排程甘特图

    Args:
        schedule_results: 排程结果列表
        surgeries: 手术列表
        operating_rooms: 手术室列表
        output_path: 输出 HTML 文件路径
        conflict_report: 冲突检测报告（可选，用于标记冲突手术）
        actual_results: 实际执行结果列表（可选，用于实际vs计划对比）
        historical_schedules: 历史排程列表（可选，用于历史对比）

    Returns:
        输出 HTML 文件的路径
    """
    renderer = GanttChartRenderer(
        schedule_results=schedule_results,
        surgeries=surgeries,
        operating_rooms=operating_rooms,
        output_path=output_path,
        conflict_report=conflict_report,
        actual_results=actual_results,
        historical_schedules=historical_schedules
    )
    return renderer.render()