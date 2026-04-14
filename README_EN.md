# OR Schedule Optimizer - Operating Room Sequencing and Scheduling System

## Project Overview

The Operating Room Schedule Optimizer (OR Schedule Optimizer) models operating room resources (sterilization packs, instruments, nurses, anesthesiologists) as constraints and uses OR-Tools CP-SAT algorithm to compute the optimal surgery sequence. It outputs scheduling tables and pushes them to nurse station displays, reducing turnaround intervals and improving operating room efficiency.

## Features

- **Intelligent Scheduling Engine**: Based on OR-Tools CP-SAT constraint programming algorithm for optimal OR scheduling
- **Resource Constraint Modeling**: Supports multi-dimensional constraints including sterilization pack cycle times, instrument capacity, nurse/anesthesiologist scheduling
- **Gantt Chart Visualization**: HTML Gantt chart displays surgery schedules with color-coded operating rooms and hover details
- **Nurse Station Display Output**: Generates JSON format nurse station display data for system integration
- **CLI Management Tools**: Command-line tools support data loading, schedule solving, and result export
- **Multi-Objective Optimization**: Supports minimizing total duration, maximizing resource utilization, minimizing overtime
- **Conflict Detection and Warning**: Automatically detects resource conflicts, time window violations, priority violations
- **Historical Schedule Playback**: Supports historical schedule comparison analysis
- **Sensitivity Analysis**: Evaluates the impact of key resource changes on scheduling

## Tech Stack

- **Python**: Core constraint solving engine + data models + CLI
- **TypeScript/Node.js**: CLI tools + Web visualization + API server
- **OR-Tools**: Google CP-SAT constraint programming solver
- **Chart.js / D3.js**: Gantt chart visualization

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      User Interaction Layer                 │
├─────────────────────┬─────────────────────────────────────┤
│   Python CLI        │   TypeScript CLI + Web Server        │
│   (src/cli.py)     │   (src/typescript/cli.ts, server.ts)│
└─────────┬───────────┴──────────────┬──────────────────────┘
          │                          │
┌─────────▼──────────────────────────▼──────────────────────┐
│                     Core Solver Engine                     │
├─────────────────────┬─────────────────────────────────────┤
│   Constraint Engine │   Data Loading Adapter Layer         │
│   (constraint_solver)│   (data_loader.py)                 │
├─────────────────────┴─────────────────────────────────────┤
│   OR-Tools CP-SAT Solver                                  │
└─────────────────────────────────────────────────────────────┘
          │
┌─────────▼─────────────────────────────────────────────────┐
│                     Output Layer                           │
├─────────────┬─────────────┬─────────────┬───────────────┤
│  Gantt HTML │  Dashboard  │ Utilization │  CSV/Excel    │
│  (gantt)    │  JSON       │ Report      │  Exporter     │
└─────────────┴─────────────┴─────────────┴───────────────┘
```

### Data Flow

1. **Data Loading**: Read surgery data and resource ledgers from CSV/JSON files
2. **Constraint Modeling**: Model operating rooms, nurses, anesthesiologists, instruments as CP-SAT constraints
3. **Solving**: Call OR-Tools CP-SAT solver to compute optimal schedule
4. **Output**: Generate Gantt charts, nurse station dashboard JSON, utilization reports, etc.

## Directory Structure

```
or-schedule-optimizer/
├── data/                         # Sample data and outputs
│   ├── sample_surgeries.csv      # Surgery schedule sample
│   ├── operating_rooms.json      # Operating room ledger
│   ├── nurse_pool.json           # Nurse ledger
│   ├── anesthesiologist_pool.json # Anesthesiologist ledger
│   ├── instrument_pool.json      # Instrument pack ledger
│   ├── dashboard_output.json     # Nurse station display output
│   └── historical_schedules.json # Historical schedule data
├── src/                          # Python source code
│   ├── models.py                 # Data models
│   ├── data_loader.py            # Data loading adapter
│   ├── constraint_solver.py      # CP-SAT constraint modeling
│   ├── gantt_renderer.py         # Gantt chart renderer
│   ├── dashboard_generator.py   # Nurse station display generator
│   ├── conflict_detector.py     # Conflict detection
│   ├── utilization_report.py     # Resource utilization analysis
│   ├── turnaround_analyzer.py   # Turnaround interval analysis
│   ├── historical_analyzer.py    # Historical schedule comparison
│   ├── sensitivity_analyzer.py   # Sensitivity analysis
│   ├── result_exporter.py       # CSV/Excel export
│   └── cli.py                    # CLI entry point
├── templates/                     # HTML templates
│   └── schedule_gantt.html        # Gantt chart template
├── public/                        # Web static resources
│   └── index.html                # Gantt chart page
├── src/typescript/               # TypeScript source code
│   ├── cli.ts                    # TypeScript CLI
│   ├── server.ts                 # Express Web server
│   └── models.ts                 # TypeScript data models
├── tests/                         # Test code
│   ├── test_models.py            # Data model tests
│   ├── test_data_loader.py      # Data loading tests
│   ├── test_constraint_solver.py # Constraint solver tests
│   └── test_conflict_detector.py # Conflict detection tests
├── config/                        # Configuration files
│   └── default.yaml              # Default configuration
├── dist/                          # TypeScript build output
├── package.json                   # Node.js dependencies
├── tsconfig.json                  # TypeScript configuration
└── requirements.txt               # Python dependencies
```

## Build

```bash
npm run build
```

Build output is located in `dist/`:

| File | Description |
|------|-------------|
| `dist/cli.js` | TypeScript CLI build output (callable via `npm run cli`) |
| `dist/server.js` | Web server build output (callable via `npm run start`) |
| `dist/models.js` | Data models build output |
| `dist/*.d.ts` | TypeScript type declaration files |
| `dist/*.js.map` | SourceMap debug files |

Full build log is saved in `build.log`.

## Installation

### Python Dependencies

```bash
pip install -r requirements.txt
```

Dependencies:
- `ortools>=9.0`: Google constraint programming solver
- `pandas>=1.5`: Data processing
- `pyyaml>=6.0`: Configuration file parsing
- `pytest>=7.0`: Unit testing
- `openpyxl>=3.0`: Excel export

### Node.js Dependencies

```bash
npm install
```

## Data Format Reference

### Surgery Schedule (CSV)

**Field Reference:**
| Field | Type | Description | Example |
|-------|------|-------------|---------|
| id | string | Unique surgery identifier (format: S+number) | S001 |
| patient_id | string | Patient ID (format: P+number) | P001 |
| procedure_name | string | Surgery name (supports Chinese) | Laparoscopic cholecystectomy |
| estimated_duration | int | Estimated duration (minutes), range 15-600 | 90 |
| required_instruments | string | Required instrument pack IDs (comma-separated) | INS001,INS002 |
| required_nurses | int | Required number of nurses, range 1-4 | 2 |
| required_anesthesiologist_id | string | Anesthesiologist ID | A001 |
| priority | int | Priority (1=highest emergency, 2-5=routine, 6=lowest) | 3 |
| preferred_room_id | string | Preferred OR ID (optional) | OR001 |
| emergency | bool | Is emergency surgery (true/false) | false |
| early_start | string | Earliest start time (HH:MM format) | 08:00 |
| late_start | string | Latest start time (HH:MM format) | 17:00 |

**CSV Example:**
```csv
id,patient_id,procedure_name,estimated_duration,required_instruments,required_nurses,required_anesthesiologist_id,priority,preferred_room_id,emergency,early_start,late_start
S001,P001,Laparoscopic cholecystectomy,90,INS001,2,A001,3,OR001,false,08:00,17:00
S002,P002,Total thyroidectomy,120,"INS002,INS003",2,A001,5,OR002,false,08:00,17:00
S003,P003,Radical colectomy for colon cancer,180,"INS004,INS005",3,A002,2,OR001,false,08:00,17:00
S004,P004,Appendectomy,60,INS006,1,A003,1,OR003,true,00:00,23:59
```

**Field Value Constraints:**
- `id`: Must be unique, no duplicates
- `estimated_duration`: Recommended 15-600 minutes, out-of-range values may affect solution quality
- `priority`: 1=emergency (highest priority), 2-5=routine priority, 6=lowest priority
- `emergency`: When true, priority is automatically treated as 1
- `early_start` / `late_start`: Time format must be HH:MM, and early_start <= late_start

### Operating Room Ledger (JSON)

```json
[
  {
    "id": "OR001",
    "name": "Operating Room 1",
    "available_start": "08:00",
    "available_end": "18:00",
    "is_active": true
  },
  {
    "id": "OR002",
    "name": "Operating Room 2",
    "available_start": "08:00",
    "available_end": "18:00",
    "is_active": true
  }
]
```

**Field Reference:**
| Field | Type | Required | Description | Value Range |
|-------|------|----------|-------------|-------------|
| id | string | Yes | Unique operating room identifier | - |
| name | string | Yes | Operating room name | - |
| available_start | string | Yes | Available start time | HH:MM format |
| available_end | string | Yes | Available end time | HH:MM format |
| is_active | bool | Yes | Whether active | true/false |

### Nurse Ledger (JSON)

```json
[
  {
    "id": "N001",
    "name": "Zhang Lihua",
    "specialty": "General Surgery",
    "working_hours_start": "08:00",
    "working_hours_end": "18:00",
    "max_continuous_hours": 4.0,
    "rest_interval_minutes": 30,
    "preference_score": 0,
    "is_active": true
  }
]
```

**Field Reference:**
| Field | Type | Required | Description | Value Range |
|-------|------|----------|-------------|-------------|
| id | string | Yes | Unique nurse identifier | N+number |
| name | string | Yes | Nurse name | Chinese or English |
| specialty | string | No | Specialty area | Department name |
| working_hours_start | string | Yes | Work start time | HH:MM format |
| working_hours_end | string | Yes | Work end time | HH:MM format |
| max_continuous_hours | float | No | Max continuous work hours | Recommended 2-6 |
| rest_interval_minutes | int | No | Rest interval (minutes) | Recommended 15-60 |
| preference_score | int | No | OR preference score | 0=no preference |
| is_active | bool | Yes | Whether on duty | true/false |

### Anesthesiologist Ledger (JSON)

```json
[
  {
    "id": "A001",
    "name": "Zhao Zhigang",
    "available_days": [0, 1, 2, 3, 4],
    "max_continuous_hours": 3.0,
    "rest_interval_minutes": 20,
    "is_active": true
  }
]
```

**Field Reference:**
| Field | Type | Required | Description | Value Range |
|-------|------|----------|-------------|-------------|
| id | string | Yes | Unique anesthesiologist identifier | A+number |
| name | string | Yes | Anesthesiologist name | Chinese or English |
| available_days | int[] | Yes | Available work days | 0=Sunday, 1=Monday...6=Saturday |
| max_continuous_hours | float | No | Max continuous work hours | Recommended 2-4 |
| rest_interval_minutes | int | No | Rest interval (minutes) | Recommended 15-30 |
| is_active | bool | Yes | Whether on duty | true/false |

### Instrument Pack Ledger (JSON)

```json
[
  {
    "id": "INS001",
    "name": "Laparoscopic Instrument Pack A",
    "sterilization_duration": 30,
    "transport_time": 10,
    "available_count": 2,
    "is_available": true
  }
]
```

**Field Reference:**
| Field | Type | Required | Description | Value Range |
|-------|------|----------|-------------|-------------|
| id | string | Yes | Unique instrument pack identifier | INS+number |
| name | string | Yes | Instrument pack name | Chinese or English |
| sterilization_duration | int | Yes | Sterilization duration (minutes) | Recommended 20-60 |
| transport_time | int | No | Transport time (minutes) | Recommended 5-20 |
| available_count | int | Yes | Available quantity | >=1 |
| is_available | bool | Yes | Whether available | true/false |

**Sterilization Pack Cycle Time Calculation:**
- Sterilization pack from surgery completion to next available = `sterilization_duration` + `transport_time`
- Example: 30 minutes sterilization + 10 minutes transport = 40 minutes before reuse

### Data Validation Rules

The system automatically performs the following data validations:

**Required Field Validation:**
- Surgery CSV: id, patient_id, procedure_name, estimated_duration, required_nurses, required_anesthesiologist_id, priority
- OR ledger: id, name, available_start, available_end, is_active
- Nurse ledger: id, name, working_hours_start, working_hours_end, is_active
- Anesthesiologist ledger: id, name, available_days, is_active
- Instrument pack ledger: id, name, sterilization_duration, available_count, is_available

**Value Range Validation:**
- `estimated_duration`: Recommended 15-600 minutes
- `priority`: 1-6 (1=emergency highest priority)
- `required_nurses`: 1-4
- `available_count`: >=1
- `max_continuous_hours`: >0

**Time Format Validation:**
- All time fields must be in `HH:MM` (24-hour format)
- `early_start` <= `late_start`
- `working_hours_start` < `working_hours_end`

**Reference Validation:**
- `required_anesthesiologist_id` must exist in anesthesiologist ledger
- `preferred_room_id` (if specified) must exist in OR ledger
- Each ID in `required_instruments` must exist in instrument pack ledger

**Conflict Warnings (do not affect execution but may affect scheduling results):**
- Surgery estimated duration exceeds OR available time slot
- High priority surgery late_start is earlier than current time
- Instrument pack available_count is less than simultaneously required quantity

## Usage

### CLI Mode

#### Python CLI (Core Solver Engine)

```bash
# Basic usage: run with sample data (output to ./output directory)
python -m src.cli --input data/sample_surgeries.csv

# Generate Gantt chart HTML visualization
python -m src.cli --input data/sample_surgeries.csv --visualize

# Specify solver timeout (seconds)
python -m src.cli --input data/sample_surgeries.csv --timeout 120

# Specify output directory
python -m src.cli --input data/sample_surgeries.csv --output ./results/

# Full example: generate Gantt chart + timeout + output to results directory
python -m src.cli --input data/sample_surgeries.csv --visualize --timeout 120 --output results/
```

#### Python CLI Advanced Options

```bash
# Specify custom resource ledger files (for integration with existing hospital systems)
python -m src.cli --input data/sample_surgeries.csv \
    --nurses data/my_nurses.json \
    --anesthesiologists data/my_anesthesiologists.json \
    --instruments data/my_instruments.json \
    --rooms data/my_rooms.json

# Generate nurse station dashboard JSON only (no Gantt chart, suitable for batch processing)
python -m src.cli --input data/sample_surgeries.csv --dashboard-only

# Do not generate nurse station dashboard JSON (use when only schedule result JSON is needed)
python -m src.cli --input data/sample_surgeries.csv --no-dashboard

# View full help information
python -m src.cli --help
```

#### TypeScript CLI (Interactive Interface)

```bash
# Basic usage (requires TypeScript compilation first)
npm run cli -- --input data/sample_surgeries.csv

# Generate Gantt chart
npm run cli -- --input data/sample_surgeries.csv --visualize

# Specify solver timeout
npm run cli -- --input data/sample_surgeries.csv --timeout 120

# Output JSON result (no color output, suitable for pipeline processing)
npm run cli -- --input data/sample_surgeries.csv --json

# Disable color output (suitable for log redirection)
npm run cli -- --input data/sample_surgeries.csv --no-color

# View help
npm run cli -- --help
```

### CLI Parameter Reference

| Parameter | Python CLI | TypeScript CLI | Description |
|-----------|------------|----------------|-------------|
| `-i, --input <file>` | Required | Required | Surgery schedule file path (CSV or JSON) |
| `-o, --output <dir>` | Optional | Optional | Result output directory (default ./output) |
| `-t, --timeout <seconds>` | Optional | Optional | Solver timeout (default 60 seconds) |
| `-v, --visualize` | Optional | Optional | Generate Gantt chart HTML |
| `--nurses <file>` | Optional | Optional | Custom nurse ledger JSON |
| `--anesthesiologists <file>` | Optional | Optional | Custom anesthesiologist ledger JSON |
| `--instruments <file>` | Optional | Optional | Custom instrument pack ledger JSON |
| `--rooms <file>` | Optional | Optional | Custom OR ledger JSON |
| `--dashboard-only` | Optional | Optional | Generate dashboard JSON only |
| `--no-dashboard` | Optional | Optional | Do not generate dashboard JSON |
| `--json` | N/A | Optional | Output JSON result only |
| `--no-color` | N/A | Optional | Disable color output |
| `--help` | Available | Available | Show help information |
| `--version` | Available | Available | Show version number |

### CLI Common Issues and Solutions

| Issue | Cause | Solution |
|-------|-------|----------|
| `Solver timeout, no feasible solution found` | Large problem scale or constraint conflicts | Increase `--timeout` parameter, e.g., `--timeout 300` |
| `Data validation failed` | CSV/JSON format error or missing required fields | Check file format, refer to README data format reference |
| `File not found` | Wrong path or file does not exist | Use absolute path or check current directory |
| `Solving failed, no feasible solution found` | Insufficient resources or constraint conflicts | Check resource ledgers, ensure sufficient nurses/anesthesiologists/instruments |
| `Gantt chart blank` | Missing template file or data issue | Confirm templates/schedule_gantt.html exists |
| `Dashboard JSON empty` | Scheduling result issue | Check if schedule_results.json was generated normally |
| `TypeScript CLI error` | Not compiled or missing dependencies | Run `npm run build` to recompile |

### Web Server Mode

```bash
npm run start
# Visit http://localhost:3000 to view Gantt chart
```

API Endpoints:
- `GET /`: Gantt chart page
- `GET /api/schedule`: Schedule result JSON
- `GET /api/dashboard`: Nurse station dashboard JSON
- `GET /api/rooms`: Operating room list
- `GET /api/surgeries`: Surgery list

## Output File Reference

| File | Description |
|------|-------------|
| `data/schedule_results.json` | Schedule results (including surgery ID, start/end time, assigned resources) |
| `data/dashboard_output.json` | Nurse station dashboard JSON (current status, warnings, statistics) |
| `templates/schedule_gantt.html` | Gantt chart HTML file |
| `data/utilization_report.txt` | Resource utilization analysis report |
| `data/conflicts_report.json` | Conflict detection report |

### Gantt Chart HTML

- Operating rooms displayed by row, one OR per row
- Surgery bars color-coded by priority (Level 1=red, Level 2=orange, Level 3=yellow, Level 4=blue, Level 5=green, Level 6=gray)
- Hover display: surgery name, patient ID, duration, assigned resources
- Conflict markers: red highlight indicates conflict, orange indicates warning

### Nurse Station Dashboard JSON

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

## API Authentication and Rate Limiting

The web server provides API authentication and request rate limiting protection.

### API Key Authentication

**Configuration Methods** (choose one):

1. **Environment Variable** (recommended):
   ```bash
   # Linux/macOS
   export API_KEY=your-secret-api-key

   # Windows PowerShell
   $env:API_KEY="your-secret-api-key"

   # Or create .env file (copy from .env.example)
   API_KEY=your-secret-api-key
   ```

2. **Configuration File**:
   Edit `config/api_keys.json`:
   ```json
   {
     "apiKey": "your-secret-api-key"
   }
   ```

**Usage**:

Include the key in the request header or URL parameter when calling the API:

```bash
# Method 1: Request header
curl -H "X-API-Key: your-secret-api-key" http://localhost:3000/api/schedule

# Method 2: URL parameter
curl http://localhost:3000/api/schedule?api_key=your-secret-api-key
```

**Authentication Error Responses**:

- No key provided: `401 {"error": "API key missing", "hint": "Please add X-API-Key in request header or api_key in URL parameter"}`
- Invalid key: `401 {"error": "Invalid API key"}`

**Note**: When API key is not configured, the server runs in development mode without authentication.

### Rate Limiting

The server enables request rate limiting by default to prevent malicious requests.

**Default Configuration** (`config/rate_limit.json`):
```json
{
  "windowMs": 60000,
  "maxRequests": 100
}
```

- `windowMs`: Time window (milliseconds), default 60 seconds
- `maxRequests`: Maximum requests per time window, default 100

**Rate Limit Response**:

Returns `429` status when limit is exceeded:
```json
{
  "error": "Too many requests, please try again later",
  "retryAfter": 30,
  "limit": 100,
  "windowMs": 60000
}
```

**Tip**: Requests using API key authentication are rate-limited by key (same quota shared per key), unauthenticated requests are rate-limited by IP address.

## Configuration Reference

Configuration file: `config/default.yaml`

### Main Configuration Items

| Section | Config Item | Description | Default |
|---------|-------------|-------------|---------|
| time_window | default_start | Default OR start time | 08:00 |
| time_window | default_end | Default OR end time | 18:00 |
| time_window | max_workday_minutes | Maximum workday duration | 600 |
| resource_limits | max_nurses_per_surgery | Max nurses per surgery | 4 |
| resource_limits | nurse_max_continuous_minutes | Nurse continuous work timeout | 240 |
| optimization_weights | makespan_weight | Minimize total duration weight | 1.0 |
| optimization_weights | utilization_weight | Maximize utilization weight | 0.5 |
| solver_params | time_limit_seconds | Solver timeout (seconds) | 120 |
| solver_params | num_workers | Parallel worker threads | 4 |

### Multi-Objective Optimization Configuration

Supports Pareto frontier solving with configurable weight combinations:
- Fastest solution: makespan=1.0
- Highest utilization solution: utilization=1.0
- Minimum overtime solution: overtime=1.0
- Highest priority solution: priority=1.0
- Balanced solution: makespan=0.5, utilization=0.5

## Advanced Features

### Emergency Surgery Handling

Emergency surgeries are automatically prioritized and non-emergency surgeries are rescheduled when emergencies are inserted.

### Sensitivity Analysis

Evaluate the impact of removing certain resources on scheduling:
```python
from src.sensitivity_analyzer import SensitivityAnalyzer
analyzer = SensitivityAnalyzer(solver, surgeries, resources)
report = analyzer.run_common_scenarios()
```

### Historical Schedule Comparison

Import historical schedule data for comparative analysis:
```python
from src.historical_analyzer import HistoricalAnalyzer
analyzer = HistoricalAnalyzer(solver, historical_schedules)
comparison = analyzer.compare_schedules(current_schedule)
```

## License

MIT License

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
