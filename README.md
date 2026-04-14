# 手术室连台排程优化系统

## 项目简介

手术室连台排程优化系统（OR Schedule Optimizer）将手术室资源（消毒包、器械、护士、麻醉师）建模为约束条件，用 OR-Tools CP-SAT 算法计算最优手术顺序，输出排程表并推送至护士站大屏，减少连台间隔，提升手术室运转效率。

## 功能特性

- **智能排程引擎**：基于 OR-Tools CP-SAT 约束规划算法，求解手术室最优排程
- **资源约束建模**：支持消毒包循环时间、器械容量、护士/麻醉师排班等多维约束
- **甘特图可视化**：HTML 甘特图展示手术排程，支持手术室颜色编码和详情悬停
- **护士站大屏输出**：生成 JSON 格式护士站大屏数据，支持系统对接
- **CLI 管理工具**：命令行工具支持数据加载、排程求解、结果导出
- **多目标优化**：支持最小化总时长、最大化资源利用率、最小化加班时间
- **冲突检测与预警**：自动检测资源冲突、时间窗口违规、优先级违规
- **历史排程回放**：支持历史排程对比分析
- **敏感性分析**：评估关键资源变化对排程的影响

## 技术栈

- **Python**：核心约束求解引擎 + 数据模型 + CLI
- **TypeScript/Node.js**：CLI 工具 + Web 可视化 + API 服务
- **OR-Tools**：Google CP-SAT 约束规划求解器
- **Chart.js / D3.js**：甘特图可视化

## 技术架构

```
┌─────────────────────────────────────────────────────────────┐
│                      用户交互层                              │
├─────────────────────┬─────────────────────────────────────┤
│   Python CLI        │   TypeScript CLI + Web 服务器       │
│   (src/cli.py)      │   (src/typescript/cli.ts, server.ts)│
└─────────┬───────────┴──────────────┬──────────────────────┘
          │                          │
┌─────────▼──────────────────────────▼──────────────────────┐
│                     核心求解引擎                             │
├─────────────────────┬─────────────────────────────────────┤
│   约束建模引擎       │   数据加载适配层                      │
│   (constraint_solver)│   (data_loader.py)                  │
├─────────────────────┴─────────────────────────────────────┤
│   OR-Tools CP-SAT 求解器                                   │
└─────────────────────────────────────────────────────────────┘
          │
┌─────────▼─────────────────────────────────────────────────┐
│                     输出层                                  │
├─────────────┬─────────────┬─────────────┬───────────────┤
│  甘特图HTML │  大屏JSON   │  利用率报告  │  CSV/Excel导出 │
│  (gantt)    │  (dashboard)│  (utilization│  (exporter)   │
└─────────────┴─────────────┴─────────────┴───────────────┘
```

### 数据流向

1. **数据加载**：从 CSV/JSON 文件读取手术数据和资源台账
2. **约束建模**：将手术室、护士、麻醉师、器械等资源建模为 CP-SAT 约束
3. **求解计算**：调用 OR-Tools CP-SAT 求解器计算最优排程
4. **结果输出**：生成甘特图、护士站大屏 JSON、利用率报告等

## 目录结构

```
or-schedule-optimizer/
├── data/                         # 示例数据和输出
│   ├── sample_surgeries.csv      # 手术排班表示例
│   ├── operating_rooms.json     # 手术室台账
│   ├── nurse_pool.json          # 护士台账
│   ├── anesthesiologist_pool.json # 麻醉师台账
│   ├── instrument_pool.json     # 器械包台账
│   ├── dashboard_output.json    # 护士站大屏输出
│   └── historical_schedules.json # 历史排程数据
├── src/                          # Python 源代码
│   ├── models.py                 # 数据模型
│   ├── data_loader.py            # 数据加载适配层
│   ├── constraint_solver.py      # CP-SAT 约束建模
│   ├── gantt_renderer.py         # 甘特图渲染
│   ├── dashboard_generator.py    # 护士站大屏生成
│   ├── conflict_detector.py      # 冲突检测
│   ├── utilization_report.py     # 资源利用率分析
│   ├── turnaround_analyzer.py    # 连台间隔分析
│   ├── historical_analyzer.py    # 历史排程对比
│   ├── sensitivity_analyzer.py   # 敏感性分析
│   ├── result_exporter.py        # CSV/Excel 导出
│   └── cli.py                    # CLI 入口
├── templates/                     # HTML 模板
│   └── schedule_gantt.html        # 甘特图模板
├── public/                        # Web 静态资源
│   └── index.html                # 甘特图页面
├── src/typescript/               # TypeScript 源代码
│   ├── cli.ts                    # TypeScript CLI
│   ├── server.ts                 # Express Web 服务器
│   └── models.ts                 # TypeScript 数据模型
├── tests/                         # 测试代码
│   ├── test_models.py            # 数据模型测试
│   ├── test_data_loader.py       # 数据加载测试
│   ├── test_constraint_solver.py # 约束求解测试
│   └── test_conflict_detector.py # 冲突检测测试
├── config/                        # 配置文件
│   └── default.yaml              # 默认配置
├── dist/                          # TypeScript 编译产物
├── package.json                   # Node.js 依赖
├── tsconfig.json                  # TypeScript 配置
└── requirements.txt               # Python 依赖
```

## 构建

```bash
npm run build
```

构建产物位于 `dist/` 目录：

| 文件 | 说明 |
|------|------|
| `dist/cli.js` | TypeScript CLI 编译产物（可通过 `npm run cli` 调用） |
| `dist/server.js` | Web 服务器编译产物（可通过 `npm run start` 启动） |
| `dist/models.js` | 数据模型编译产物 |
| `dist/*.d.ts` | TypeScript 类型声明文件 |
| `dist/*.js.map` | SourceMap 调试文件 |

完整构建日志保存在 `build.log`。

## 安装

### Python 依赖

```bash
pip install -r requirements.txt
```

依赖说明：
- `ortools>=9.0`：Google 约束规划求解器
- `pandas>=1.5`：数据处理
- `pyyaml>=6.0`：配置文件解析
- `pytest>=7.0`：单元测试
- `openpyxl>=3.0`：Excel 导出

### Node.js 依赖

```bash
npm install
```

## 数据格式说明

### 手术排班表 (CSV)

**字段说明：**
| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| id | string | 手术唯一标识（格式：S+序号） | S001 |
| patient_id | string | 患者ID（格式：P+序号） | P001 |
| procedure_name | string | 手术名称（支持中文） | 腹腔镜胆囊切除术 |
| estimated_duration | int | 预估时长（分钟），范围 15-600 | 90 |
| required_instruments | string | 所需器械包ID（逗号分隔） | INS001,INS002 |
| required_nurses | int | 所需护士数量，范围 1-4 | 2 |
| required_anesthesiologist_id | string | 麻醉师ID | A001 |
| priority | int | 优先级（1=最高急诊，2-5=常规，6=最低） | 3 |
| preferred_room_id | string | 偏好手术室ID（可选） | OR001 |
| emergency | bool | 是否为急诊手术（true/false） | false |
| early_start | string | 最早开始时间（HH:MM格式） | 08:00 |
| late_start | string | 最晚开始时间（HH:MM格式） | 17:00 |

**CSV 示例：**
```csv
id,patient_id,procedure_name,estimated_duration,required_instruments,required_nurses,required_anesthesiologist_id,priority,preferred_room_id,emergency,early_start,late_start
S001,P001,腹腔镜胆囊切除术,90,INS001,2,A001,3,OR001,false,08:00,17:00
S002,P002,甲状腺全切术,120,"INS002,INS003",2,A001,5,OR002,false,08:00,17:00
S003,P003,结肠癌根治术,180,"INS004,INS005",3,A002,2,OR001,false,08:00,17:00
S004,P004,阑尾炎切除术,60,INS006,1,A003,1,OR003,true,00:00,23:59
```

**字段取值约束：**
- `id`：必须唯一，不重复
- `estimated_duration`：建议 15-600 分钟，超出范围可能影响求解质量
- `priority`：1=急诊（最高优先），2-5=常规优先级，6=最低优先级
- `emergency`：true 时 priority 自动视为 1
- `early_start` / `late_start`：时间格式必须为 HH:MM，且 early_start <= late_start

### 手术室台账 (JSON)

```json
[
  {
    "id": "OR001",
    "name": "1号手术室",
    "available_start": "08:00",
    "available_end": "18:00",
    "is_active": true
  },
  {
    "id": "OR002",
    "name": "2号手术室",
    "available_start": "08:00",
    "available_end": "18:00",
    "is_active": true
  }
]
```

**字段说明：**
| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| id | string | 是 | 手术室唯一标识 |
| name | string | 是 | 手术室名称 |
| available_start | string | 是 | 可用开始时间（HH:MM） |
| available_end | string | 是 | 可用结束时间（HH:MM） |
| is_active | bool | 是 | 是否启用 |

### 护士台账 (JSON)

```json
[
  {
    "id": "N001",
    "name": "张丽华",
    "specialty": "普外科",
    "working_hours_start": "08:00",
    "working_hours_end": "18:00",
    "max_continuous_hours": 4.0,
    "rest_interval_minutes": 30,
    "preference_score": 0,
    "is_active": true
  }
]
```

**字段说明：**
| 字段 | 类型 | 必填 | 说明 | 取值范围 |
|------|------|------|------|----------|
| id | string | 是 | 护士唯一标识 | N+序号 |
| name | string | 是 | 护士姓名 | 中文或英文 |
| specialty | string | 否 | 专科特长 | 科室名称 |
| working_hours_start | string | 是 | 工作开始时间 | HH:MM 格式 |
| working_hours_end | string | 是 | 工作结束时间 | HH:MM 格式 |
| max_continuous_hours | float | 否 | 最大连续工作时长（小时） | 建议 2-6 |
| rest_interval_minutes | int | 否 | 休息间隔（分钟） | 建议 15-60 |
| preference_score | int | 否 | 手术室偏好得分 | 0=无偏好 |
| is_active | bool | 是 | 是否在岗 | true/false |

### 麻醉师台账 (JSON)

```json
[
  {
    "id": "A001",
    "name": "赵志刚",
    "available_days": [0, 1, 2, 3, 4],
    "max_continuous_hours": 3.0,
    "rest_interval_minutes": 20,
    "is_active": true
  }
]
```

**字段说明：**
| 字段 | 类型 | 必填 | 说明 | 取值范围 |
|------|------|------|------|----------|
| id | string | 是 | 麻醉师唯一标识 | A+序号 |
| name | string | 是 | 麻醉师姓名 | 中文或英文 |
| available_days | int[] | 是 | 可用工作日 | 0=周日，1=周一...6=周六 |
| max_continuous_hours | float | 否 | 最大连续工作时长 | 建议 2-4 |
| rest_interval_minutes | int | 否 | 休息间隔（分钟） | 建议 15-30 |
| is_active | bool | 是 | 是否在岗 | true/false |

### 器械包台账 (JSON)

```json
[
  {
    "id": "INS001",
    "name": "腹腔镜器械包A",
    "sterilization_duration": 30,
    "transport_time": 10,
    "available_count": 2,
    "is_available": true
  }
]
```

**字段说明：**
| 字段 | 类型 | 必填 | 说明 | 取值范围 |
|------|------|------|------|----------|
| id | string | 是 | 器械包唯一标识 | INS+序号 |
| name | string | 是 | 器械包名称 | 中文或英文 |
| sterilization_duration | int | 是 | 消毒时长（分钟） | 建议 20-60 |
| transport_time | int | 否 | 运输时间（分钟） | 建议 5-20 |
| available_count | int | 是 | 可用数量 | >=1 |
| is_available | bool | 是 | 是否可用 | true/false |

**消毒包循环时间计算：**
- 消毒包从手术完成到再次可用 = `sterilization_duration` + `transport_time`
- 例如：消毒时长30分钟 + 运输时间10分钟 = 40分钟后可再用

### 数据校验规则

系统会自动进行以下数据校验：

**必填字段校验：**
- 手术 CSV：id, patient_id, procedure_name, estimated_duration, required_nurses, required_anesthesiologist_id, priority
- 手术室台账：id, name, available_start, available_end, is_active
- 护士台账：id, name, working_hours_start, working_hours_end, is_active
- 麻醉师台账：id, name, available_days, is_active
- 器械包台账：id, name, sterilization_duration, available_count, is_available

**数值范围校验：**
- `estimated_duration`：建议 15-600 分钟
- `priority`：1-6（1=急诊最高优先级）
- `required_nurses`：1-4
- `available_count`：>=1
- `max_continuous_hours`：>0

**时间格式校验：**
- 所有时间字段格式必须为 `HH:MM`（24小时制）
- `early_start` <= `late_start`
- `working_hours_start` < `working_hours_end`

**关联引用校验：**
- `required_anesthesiologist_id` 必须存在于麻醉师台账
- `preferred_room_id`（如指定）必须存在于手术室台账
- `required_instruments` 中的每个ID必须存在于器械包台账

**冲突警告（不影响运行，但可能影响排程结果）：**
- 手术预估时长超过手术室可用时段
- 高优先级手术的 late_start 早于当前时间
- 器械包 available_count 少于同时需要的数量

## 使用方法

### CLI 模式

#### Python CLI（核心求解引擎）

```bash
# 基本用法：使用示例数据运行（输出到 ./output 目录）
python -m src.cli --input data/sample_surgeries.csv

# 生成甘特图 HTML 可视化
python -m src.cli --input data/sample_surgeries.csv --visualize

# 指定求解超时（秒）
python -m src.cli --input data/sample_surgeries.csv --timeout 120

# 指定输出目录
python -m src.cli --input data/sample_surgeries.csv --output ./results/

# 完整示例：生成甘特图 + 指定超时 + 输出到 results 目录
python -m src.cli --input data/sample_surgeries.csv --visualize --timeout 120 --output results/
```

#### Python CLI 高级选项

```bash
# 指定自定义资源台账文件（接入医院现有系统）
python -m src.cli --input data/sample_surgeries.csv \
    --nurses data/my_nurses.json \
    --anesthesiologists data/my_anesthesiologists.json \
    --instruments data/my_instruments.json \
    --rooms data/my_rooms.json

# 只生成护士站大屏 JSON（不生成甘特图，适合后台批量处理）
python -m src.cli --input data/sample_surgeries.csv --dashboard-only

# 不生成护士站大屏 JSON（仅需要排程结果 JSON 时使用）
python -m src.cli --input data/sample_surgeries.csv --no-dashboard

# 查看完整帮助信息
python -m src.cli --help
```

#### TypeScript CLI（交互式界面）

```bash
# 基本用法（需要先编译 TypeScript）
npm run cli -- --input data/sample_surgeries.csv

# 生成甘特图
npm run cli -- --input data/sample_surgeries.csv --visualize

# 指定求解超时
npm run cli -- --input data/sample_surgeries.csv --timeout 120

# 输出 JSON 结果（无彩色界面，适合管道处理）
npm run cli -- --input data/sample_surgeries.csv --json

# 禁用彩色输出（适合日志重定向）
npm run cli -- --input data/sample_surgeries.csv --no-color

# 查看帮助
npm run cli -- --help
```

### CLI 参数说明

| 参数 | Python CLI | TypeScript CLI | 说明 |
|------|------------|----------------|------|
| `-i, --input <file>` | 必填 | 必填 | 手术排班表文件路径（CSV 或 JSON） |
| `-o, --output <dir>` | 可选 | 可选 | 结果输出目录（默认 ./output） |
| `-t, --timeout <seconds>` | 可选 | 可选 | 求解超时时间（默认 60 秒） |
| `-v, --visualize` | 可选 | 可选 | 生成甘特图 HTML |
| `--nurses <file>` | 可选 | 可选 | 自定义护士台账 JSON |
| `--anesthesiologists <file>` | 可选 | 可选 | 自定义麻醉师台账 JSON |
| `--instruments <file>` | 可选 | 可选 | 自定义器械包台账 JSON |
| `--rooms <file>` | 可选 | 可选 | 自定义手术室台账 JSON |
| `--dashboard-only` | 可选 | 可选 | 只生成大屏 JSON |
| `--no-dashboard` | 可选 | 可选 | 不生成大屏 JSON |
| `--json` | N/A | 可选 | 只输出 JSON 结果 |
| `--no-color` | N/A | 可选 | 禁用彩色输出 |
| `--help` | 可用 | 可用 | 显示帮助信息 |
| `--version` | 可用 | 可用 | 显示版本号 |

### CLI 常见问题与解决方案

| 问题 | 原因 | 解决方案 |
|------|------|---------|
| `求解超时，未找到可行解` | 问题规模大或约束冲突 | 增加 `--timeout` 参数值，如 `--timeout 300` |
| `数据校验失败` | CSV/JSON 格式错误或缺少必填字段 | 检查文件格式，参考 README 数据格式说明 |
| `文件未找到` | 路径错误或文件不存在 | 使用绝对路径或检查当前目录 |
| `求解失败，未找到可行解` | 资源不足或约束冲突 | 检查资源台账，确保有足够护士/麻醉师/器械 |
| `甘特图空白` | 模板文件缺失或数据问题 | 确认 templates/schedule_gantt.html 存在 |
| `大屏 JSON 为空` | 排程结果有问题 | 检查 schedule_results.json 是否正常生成 |
| `TypeScript CLI 报错` | 未编译或依赖缺失 | 运行 `npm run build` 重新编译 |

### Web 服务模式

```bash
npm run start
# 访问 http://localhost:3000 查看甘特图
```

API 接口：
- `GET /`：甘特图页面
- `GET /api/schedule`：排程结果 JSON
- `GET /api/dashboard`：护士站大屏 JSON
- `GET /api/rooms`：手术室列表
- `GET /api/surgeries`：手术列表

## 输出文件说明

| 文件 | 说明 |
|------|------|
| `data/schedule_results.json` | 排程结果（含手术ID、开始/结束时间、分配资源） |
| `data/dashboard_output.json` | 护士站大屏 JSON（当前状态、预警、统计） |
| `templates/schedule_gantt.html` | 甘特图 HTML 文件 |
| `data/utilization_report.txt` | 资源利用率分析报告 |
| `data/conflicts_report.json` | 冲突检测报告 |

### 甘特图 HTML

- 手术室按行展示，每行一个手术室
- 手术条按优先级着色（1级=红色，2级=橙色，3级=黄色，4级=蓝色，5级=绿色，6级=灰色）
- 悬停显示：手术名称、患者ID、时长、分配资源
- 冲突标记：红色高亮表示冲突，橙色表示警告

### 护士站大屏 JSON

```json
{
  "timestamp": "2026-04-14T10:00:00",
  "operating_room_status": [...],
  "upcoming_surgeries": [...],
  "resource_conflicts": [...],
  "summary": {
    "total_surgeries": 10,
    "completed": 3,
    "in_progress": 1,
    "pending": 6,
    "makespan_minutes": 920
  }
}
```

## API 认证与限流

Web 服务器提供 API 认证和请求限流保护功能。

### API 密钥认证

**配置方式**（二选一）：

1. **环境变量方式**（推荐）：
   ```bash
   # Linux/macOS
   export API_KEY=your-secret-api-key

   # Windows PowerShell
   $env:API_KEY="your-secret-api-key"

   # 或创建 .env 文件（复制 .env.example）
   API_KEY=your-secret-api-key
   ```

2. **配置文件方式**：
   编辑 `config/api_keys.json`：
   ```json
   {
     "apiKey": "your-secret-api-key"
   }
   ```

**使用方式**：

请求 API 时需要在请求头或 URL 参数中携带密钥：

```bash
# 方式一：请求头
curl -H "X-API-Key: your-secret-api-key" http://localhost:3000/api/schedule

# 方式二：URL 参数
curl http://localhost:3000/api/schedule?api_key=your-secret-api-key
```

**认证错误响应**：

- 未提供密钥：`401 {"error": "缺少 API 密钥", "hint": "请在请求头中添加 X-API-Key 或在 URL 参数中添加 api_key"}`
- 密钥无效：`401 {"error": "无效的 API 密钥"}`

**注意**：不配置 API 密钥时，服务器以开发模式运行，不进行认证校验。

### 请求限流

服务器默认启用请求限流保护，防止恶意请求。

**默认配置**（`config/rate_limit.json`）：
```json
{
  "windowMs": 60000,
  "maxRequests": 100
}
```

- `windowMs`：时间窗口（毫秒），默认 60 秒
- `maxRequests`：每个时间窗口内的最大请求数，默认 100 次

**限流响应**：

超过限制时返回 `429` 状态码：
```json
{
  "error": "请求过于频繁，请稍后再试",
  "retryAfter": 30,
  "limit": 100,
  "windowMs": 60000
}
```

**提示**：使用 API 密钥认证的请求会以密钥作为限流标识（同一密钥共享配额），未认证请求以 IP 地址作为限流标识。

## 配置说明

配置文件：`config/default.yaml`

### 主要配置项

| 配置节 | 配置项 | 说明 | 默认值 |
|--------|--------|------|--------|
| time_window | default_start | 手术室默认开始时间 | 08:00 |
| time_window | default_end | 手术室默认结束时间 | 18:00 |
| time_window | max_workday_minutes | 最大工作时长 | 600 |
| resource_limits | max_nurses_per_surgery | 每台手术最大护士数 | 4 |
| resource_limits | nurse_max_continuous_minutes | 护士连续工作超时 | 240 |
| optimization_weights | makespan_weight | 最小化总时长权重 | 1.0 |
| optimization_weights | utilization_weight | 最大化利用率权重 | 0.5 |
| solver_params | time_limit_seconds | 求解超时（秒） | 120 |
| solver_params | num_workers | 并行工作线程数 | 4 |

### 多目标优化配置

支持 Pareto 前沿求解，可配置多组权重组合：
- 最快解：makespan=1.0
- 最高利用率解：utilization=1.0
- 最小加班解：overtime=1.0
- 最高优先级解：priority=1.0
- 平衡解：makespan=0.5, utilization=0.5

## 高级功能

### 急诊手术处理

急诊手术自动优先调度，插入排程时自动重排非急诊手术。

### 敏感性分析

评估移除某资源后对排程的影响：
```python
from src.sensitivity_analyzer import SensitivityAnalyzer
analyzer = SensitivityAnalyzer(solver, surgeries, resources)
report = analyzer.run_common_scenarios()
```

### 历史排程对比

导入历史排程数据进行对比分析：
```python
from src.historical_analyzer import HistoricalAnalyzer
analyzer = HistoricalAnalyzer(solver, historical_schedules)
comparison = analyzer.compare_schedules(current_schedule)
```

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
