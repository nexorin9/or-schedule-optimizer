#!/usr/bin/env node
/**
 * 手术室排程优化系统 TypeScript CLI
 * 调用 Python 求解器并格式化输出
 */

import { Command } from 'commander';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

// ANSI color codes for colored output
const colors = {
  reset: '\x1b[0m',
  bright: '\x1b[1m',
  dim: '\x1b[2m',
  red: '\x1b[31m',
  green: '\x1b[32m',
  yellow: '\x1b[33m',
  blue: '\x1b[34m',
  magenta: '\x1b[35m',
  cyan: '\x1b[36m',
  white: '\x1b[37m',
  gray: '\x1b[90m',
};

interface ScheduleResult {
  surgery_id: string;
  patient_id?: string;
  procedure_name?: string;
  room_id: string;
  start_time: string;
  end_time: string;
  assigned_nurse_ids: string[];
  assigned_anesthesiologist_id: string;
  assigned_instrument_ids: string[];
  makespan: number;
  is_feasible: boolean;
  priority?: number;
}

interface DashboardOutput {
  operating_rooms: Array<{
    room_id: string;
    room_name: string;
    status: string;
  }>;
  resource_alerts: Array<{
    type: string;
    severity: string;
    message: string;
    nurse_id?: string;
    nurse_name?: string;
    room_id?: string;
  }>;
  summary: {
    total_surgeries: number;
  };
}

interface CliOptions {
  input: string;
  output?: string;
  timeout?: number;
  visualize?: boolean;
  nurses?: string;
  anesthesiologists?: string;
  instruments?: string;
  rooms?: string;
  dashboardOnly?: boolean;
  noDashboard?: boolean;
}

function colorize(text: string, color: keyof typeof colors): string {
  return `${colors[color]}${text}${colors.reset}`;
}

function printHeader(): void {
  const width = 60;
  console.log(colorize('='.repeat(width), 'cyan'));
  console.log(colorize('  手术室连台排程优化系统 CLI', 'bright'));
  console.log(colorize('  基于 OR-Tools CP-SAT 约束规划算法', 'dim'));
  console.log(colorize('='.repeat(width), 'cyan'));
  console.log();
}

function printSection(title: string): void {
  const width = 60;
  console.log(colorize('-'.repeat(width), 'gray'));
  console.log(colorize(`  ${title}`, 'yellow'));
  console.log(colorize('-'.repeat(width), 'gray'));
}

function printProgressBar(current: number, total: number, label: string = ''): void {
  const barWidth = 30;
  const filled = Math.round((current / total) * barWidth);
  const empty = barWidth - filled;
  const bar = '█'.repeat(filled) + '░'.repeat(empty);
  const percentage = Math.round((current / total) * 100);
  process.stdout.write(`\r${colorize(bar, 'cyan')} ${percentage}% ${label}`);
  if (current === total) {
    process.stdout.write('\n');
  }
}

function formatDuration(minutes: number): string {
  const hours = Math.floor(minutes / 60);
  const mins = minutes % 60;
  if (hours > 0) {
    return `${hours}小时${mins}分钟`;
  }
  return `${mins}分钟`;
}

function parseDurationToMinutes(durationStr: string): number {
  // Handle ISO timestamp format (e.g., "2026-04-14T08:00:00")
  const timestampMatch = durationStr.match(/T(\d{2}):(\d{2}):(\d{2})/);
  if (timestampMatch) {
    const hours = parseInt(timestampMatch[1], 10);
    const minutes = parseInt(timestampMatch[2], 10);
    return hours * 60 + minutes;
  }
  // Handle ISO duration string to minutes (e.g., "PT1H30M")
  const match = durationStr.match(/PT(?:(\d+)H)?(?:(\d+)M)?/);
  if (match) {
    const hours = parseInt(match[1] || '0', 10);
    const minutes = parseInt(match[2] || '0', 10);
    return hours * 60 + minutes;
  }
  // Also handle direct minutes
  const directMatch = durationStr.match(/^(\d+)$/);
  if (directMatch) {
    return parseInt(directMatch[1], 10);
  }
  return 0;
}

function printScheduleSummary(results: ScheduleResult[], makespan: number): void {
  const totalSurgeries = results.length;

  console.log();
  console.log(colorize('  ╔═══════════════════════════════════════════════════════════╗', 'cyan'));
  console.log(colorize('  ║             排程结果摘要  SUMMARY                         ║', 'bright'));
  console.log(colorize('  ╠═══════════════════════════════════════════════════════════╣', 'cyan'));

  // Summary stats row
  const uniqueRooms = new Set(results.map(r => r.room_id)).size;
  const summaryLine = `  ║  ${colorize('总手术数', 'dim')} ${colorize(totalSurgeries.toString(), 'green')}  ·  ${colorize('预计完工', 'dim')} ${colorize(formatDuration(makespan), 'green')} (${makespan}min)  ·  ${colorize('手术室', 'dim')} ${colorize(uniqueRooms.toString(), 'cyan')}               ║`;
  console.log(summaryLine);
  console.log(colorize('  ╚═══════════════════════════════════════════════════════════╝', 'cyan'));

  // Group by operating room
  const roomStats: Map<string, { count: number; totalDuration: number; surgeries: string[] }> = new Map();
  for (const r of results) {
    const startMinutes = parseDurationToMinutes(r.start_time);
    const endMinutes = parseDurationToMinutes(r.end_time);
    const duration = endMinutes - startMinutes;

    if (!roomStats.has(r.room_id)) {
      roomStats.set(r.room_id, { count: 0, totalDuration: 0, surgeries: [] });
    }
    const stats = roomStats.get(r.room_id)!;
    stats.count += 1;
    stats.totalDuration += duration;
    stats.surgeries.push(r.surgery_id);
  }

  console.log();
  console.log(colorize('  ┌───────────────────────────────────────┐', 'gray'));
  console.log(colorize('  │           手术室负载  OR LOAD          │', 'yellow'));
  console.log(colorize('  ├───────────────────────────────────────┤', 'gray'));

  const sortedRooms = Array.from(roomStats.entries()).sort((a, b) => a[0].localeCompare(b[0]));
  for (const [roomId, stats] of sortedRooms) {
    const roomBarWidth = 10;
    const fillWidth = Math.round((stats.totalDuration / makespan) * roomBarWidth);
    const avgUtil = makespan > 0 ? Math.round((stats.totalDuration / makespan) * 100) : 0;
    const barColor: keyof typeof colors = avgUtil >= 80 ? 'green' : avgUtil >= 50 ? 'yellow' : 'red';
    const bar = '█'.repeat(fillWidth) + '░'.repeat(roomBarWidth - fillWidth);
    const line = `  │ ${colorize(roomId, 'cyan')} ${colorize(bar, barColor)} ${colorize(stats.count.toString(), 'green')}台 ${colorize(stats.totalDuration + 'min', 'yellow')} (${avgUtil}%) │`;
    console.log(line);
  }
  console.log(colorize('  └───────────────────────────────────────┘', 'gray'));
  console.log();
}

function printResultTable(results: ScheduleResult[]): void {
  printSection('排程详情');

  // Header
  const header = `  ${colorize('手术ID', 'dim').padEnd(10)} ${colorize('手术室', 'dim').padEnd(8)} ` +
                 `${colorize('开始时间', 'dim').padEnd(10)} ${colorize('结束时间', 'dim').padEnd(10)} ` +
                 `${colorize('持续', 'dim').padEnd(6)} ${colorize('护士', 'dim').padEnd(8)} ` +
                 `${colorize('麻醉师', 'dim').padEnd(10)}`;
  console.log(header);
  console.log(colorize('  ' + '-'.repeat(58), 'gray'));

  // Rows
  for (const r of results) {
    const startMinutes = parseDurationToMinutes(r.start_time);
    const endMinutes = parseDurationToMinutes(r.end_time);
    const duration = endMinutes - startMinutes;
    const hours = Math.floor(startMinutes / 60);
    const mins = startMinutes % 60;
    const startStr = `${hours.toString().padStart(2, '0')}:${mins.toString().padStart(2, '0')}`;
    const endHours = Math.floor(endMinutes / 60);
    const endMins = endMinutes % 60;
    const endStr = `${endHours.toString().padStart(2, '0')}:${endMins.toString().padStart(2, '0')}`;

    const nurses = r.assigned_nurse_ids.length > 0 ? r.assigned_nurse_ids.join(',') : '-';
    const anes = r.assigned_anesthesiologist_id || '-';

    const row = `  ${r.surgery_id.padEnd(10)} ${r.room_id.padEnd(8)} ${startStr.padEnd(10)} ` +
                `${endStr.padEnd(10)} ${duration.toString().padEnd(6)} ${nurses.padEnd(8)} ${anes.padEnd(10)}`;
    console.log(row);
  }
  console.log();
}

function printJsonResult(results: ScheduleResult[]): void {
  printSection('JSON 结果');

  // Determine color based on feasibility
  const allFeasible = results.every(r => r.is_feasible);
  const color = allFeasible ? 'green' : 'yellow';

  // Pretty print JSON with syntax highlighting
  const json = JSON.stringify(results, null, 2);
  const lines = json.split('\n');

  for (const line of lines) {
    // Color braces and brackets
    let coloredLine = line
      .replace(/\{/g, colorize('{', 'cyan'))
      .replace(/\}/g, colorize('}', 'cyan'))
      .replace(/\[/g, colorize('[', 'cyan'))
      .replace(/\]/g, colorize(']', 'cyan'));

    // Color keys (strings followed by colon)
    coloredLine = coloredLine.replace(/"([^"]+)":/g, (_, key) =>
      colorize(`"${key}"`, 'magenta') + ':'
    );

    // Color string values
    coloredLine = coloredLine.replace(/: "([^"]*)"/g, (_, value) =>
      `: ${colorize(`"${value}"`, 'green')}`
    );

    // Color numbers
    coloredLine = coloredLine.replace(/: (\d+\.?\d*)/g, (_, num) =>
      `: ${colorize(num, 'yellow')}`
    );

    // Color booleans
    coloredLine = coloredLine.replace(/: (true|false)/g, (_, bool) =>
      `: ${colorize(bool, bool === 'true' ? 'green' : 'red')}`
    );

    console.log(coloredLine);
  }
  console.log();
}

function loadDashboard(outputDir: string): DashboardOutput | undefined {
  const dashboardPath = path.join(outputDir, 'dashboard_output.json');
  if (fs.existsSync(dashboardPath)) {
    try {
      const data = fs.readFileSync(dashboardPath, 'utf-8');
      return JSON.parse(data) as DashboardOutput;
    } catch {
      // ignore parse errors
    }
  }
  return undefined;
}

function printResourceUtilization(results: ScheduleResult[]): void {
  printSection('资源利用率分析');

  // Calculate room utilization
  const roomTimeline: Map<string, Array<{ start: number; end: number }>> = new Map();
  const nurseTimeline: Map<string, Array<{ start: number; end: number }>> = new Map();
  const anesTimeline: Map<string, Array<{ start: number; end: number }>> = new Map();

  let maxEnd = 0;

  for (const r of results) {
    const startMinutes = parseDurationToMinutes(r.start_time);
    const endMinutes = parseDurationToMinutes(r.end_time);
    if (endMinutes > maxEnd) maxEnd = endMinutes;

    if (!roomTimeline.has(r.room_id)) roomTimeline.set(r.room_id, []);
    roomTimeline.get(r.room_id)!.push({ start: startMinutes, end: endMinutes });

    for (const nurseId of r.assigned_nurse_ids) {
      if (!nurseTimeline.has(nurseId)) nurseTimeline.set(nurseId, []);
      nurseTimeline.get(nurseId)!.push({ start: startMinutes, end: endMinutes });
    }

    if (r.assigned_anesthesiologist_id) {
      if (!anesTimeline.has(r.assigned_anesthesiologist_id)) anesTimeline.set(r.assigned_anesthesiologist_id, []);
      anesTimeline.get(r.assigned_anesthesiologist_id)!.push({ start: startMinutes, end: endMinutes });
    }
  }

  // Calculate total busy time for each resource
  function calcBusyTime(intervals: Array<{ start: number; end: number }>): number {
    if (intervals.length === 0) return 0;
    const sorted = intervals.slice().sort((a, b) => a.start - b.start);
    let total = 0;
    let curStart = sorted[0].start;
    let curEnd = sorted[0].end;
    for (let i = 1; i < sorted.length; i++) {
      if (sorted[i].start <= curEnd) {
        curEnd = Math.max(curEnd, sorted[i].end);
      } else {
        total += curEnd - curStart;
        curStart = sorted[i].start;
        curEnd = sorted[i].end;
      }
    }
    total += curEnd - curStart;
    return total;
  }

  const barWidth = 24;

  function renderBar(utilization: number, color: keyof typeof colors): string {
    const filled = Math.round((utilization / 100) * barWidth);
    const empty = barWidth - filled;
    return colorize('█'.repeat(filled) + '░'.repeat(empty), color) +
      ` ${utilization.toString().padStart(3)}%`;
  }

  // Room utilization
  console.log(colorize('  手术室利用率', 'dim'));
  for (const [roomId, intervals] of Array.from(roomTimeline.entries()).sort()) {
    const busyTime = calcBusyTime(intervals);
    const utilization = maxEnd > 0 ? Math.round((busyTime / maxEnd) * 100) : 0;
    const color: keyof typeof colors = utilization >= 80 ? 'green' : utilization >= 50 ? 'yellow' : 'red';
    console.log(`    ${colorize(roomId.padEnd(6), 'cyan')} ${renderBar(utilization, color)}`);
  }

  // Nurse utilization
  console.log();
  console.log(colorize('  护士工作率', 'dim'));
  for (const [nurseId, intervals] of Array.from(nurseTimeline.entries()).sort()) {
    const busyTime = calcBusyTime(intervals);
    const utilization = maxEnd > 0 ? Math.round((busyTime / maxEnd) * 100) : 0;
    const color: keyof typeof colors = utilization >= 80 ? 'green' : utilization >= 50 ? 'yellow' : 'red';
    console.log(`    ${colorize(nurseId.padEnd(6), 'cyan')} ${renderBar(utilization, color)}`);
  }

  // Anesthesiologist utilization
  console.log();
  console.log(colorize('  麻醉师工作率', 'dim'));
  for (const [anesId, intervals] of Array.from(anesTimeline.entries()).sort()) {
    const busyTime = calcBusyTime(intervals);
    const utilization = maxEnd > 0 ? Math.round((busyTime / maxEnd) * 100) : 0;
    const color: keyof typeof colors = utilization >= 80 ? 'green' : utilization >= 50 ? 'yellow' : 'red';
    console.log(`    ${colorize(anesId.padEnd(10), 'cyan')} ${renderBar(utilization, color)}`);
  }

  console.log();
}

function printConflicts(results: ScheduleResult[], dashboardData?: DashboardOutput): void {
  const conflicts: string[] = [];
  const warnings: string[] = [];

  // Check for resource conflicts from schedule
  const roomTimeline: Map<string, Array<{ start: number; end: number; surgeryId: string }>> = new Map();

  for (const r of results) {
    const startMinutes = parseDurationToMinutes(r.start_time);
    const endMinutes = parseDurationToMinutes(r.end_time);

    if (!roomTimeline.has(r.room_id)) {
      roomTimeline.set(r.room_id, []);
    }
    roomTimeline.get(r.room_id)!.push({ start: startMinutes, end: endMinutes, surgeryId: r.surgery_id });
  }

  // Check for overlapping surgeries in same room
  for (const [roomId, surgeries] of roomTimeline.entries()) {
    const sorted = surgeries.sort((a, b) => a.start - b.start);
    for (let i = 1; i < sorted.length; i++) {
      if (sorted[i].start < sorted[i - 1].end) {
        conflicts.push(
          `手术室 ${colorize(roomId, 'cyan')}: ${sorted[i - 1].surgeryId} 和 ${sorted[i].surgeryId} 时间重叠`
        );
      }
    }
  }

  // Add dashboard alerts
  if (dashboardData && dashboardData.resource_alerts) {
    for (const alert of dashboardData.resource_alerts) {
      const msg = `  ${alert.nurse_name || alert.nurse_id || '?'} (${alert.room_id || '-'}): ${alert.message}`;
      if (alert.severity === 'error') {
        conflicts.push(msg);
      } else {
        warnings.push(msg);
      }
    }
  }

  if (conflicts.length > 0) {
    console.log();
    console.log(colorize('  ┌─────────────────────────────────────────────────────┐', 'red'));
    console.log(colorize('  │  ✖ 资源冲突 (error)                                  │', 'red'));
    console.log(colorize('  └─────────────────────────────────────────────────────┘', 'red'));
    for (const conflict of conflicts) {
      console.log(colorize(`  [!] ${conflict}`, 'red'));
    }
  }

  if (warnings.length > 0) {
    console.log();
    console.log(colorize('  ┌─────────────────────────────────────────────────────┐', 'yellow'));
    console.log(colorize('  │  ⚠ 资源预警 (warning)                                │', 'yellow'));
    console.log(colorize('  └─────────────────────────────────────────────────────┘', 'yellow'));
    for (const warning of warnings) {
      console.log(colorize(`  [~] ${warning}`, 'yellow'));
    }
  }

  if (conflicts.length > 0 || warnings.length > 0) {
    console.log();
  }
}

async function runPythonSolver(
  inputFile: string,
  outputDir: string,
  options: CliOptions
): Promise<ScheduleResult[]> {
  return new Promise((resolve, reject) => {
    // Determine Python executable
    const pythonCmd = process.platform === 'win32' ? 'python' : 'python3';

    // Build arguments for Python CLI
    const pythonArgs = [
      '-m', 'src.cli',
      '--input', inputFile,
      '--output', outputDir,
      '--timeout', (options.timeout || 60).toString(),
    ];

    if (options.visualize) {
      pythonArgs.push('--visualize');
    }
    if (options.nurses) {
      pythonArgs.push('--nurses', options.nurses);
    }
    if (options.anesthesiologists) {
      pythonArgs.push('--anesthesiologists', options.anesthesiologists);
    }
    if (options.instruments) {
      pythonArgs.push('--instruments', options.instruments);
    }
    if (options.rooms) {
      pythonArgs.push('--rooms', options.rooms);
    }
    if (options.dashboardOnly) {
      pythonArgs.push('--dashboard-only');
    }
    if (options.noDashboard) {
      pythonArgs.push('--no-dashboard');
    }

    // Find the project root (where src/cli.py exists)
    const projectRoot = findProjectRoot();

    console.log(colorize(`[*] 调用 Python 求解器...`, 'dim'));
    console.log(colorize(`    ${pythonCmd} ${pythonArgs.join(' ')}`, 'gray'));
    console.log();

    const child = spawn(pythonCmd, pythonArgs, {
      cwd: projectRoot,
      stdio: ['pipe', 'pipe', 'pipe'],
    });

    let stdout = '';
    let stderr = '';

    child.stdout.on('data', (data) => {
      const text = data.toString();
      stdout += text;
      // Show progress for solver start
      if (text.includes('开始求解')) {
        process.stdout.write(colorize('    求解中... ', 'cyan'));
      }
      if (text.includes('求解成功')) {
        process.stdout.write(colorize('完成\n', 'green'));
      }
    });

    child.stderr.on('data', (data) => {
      stderr += data.toString();
    });

    child.on('close', (code) => {
      if (code !== 0 && stderr) {
        console.error(colorize(`[!] Python 求解器错误:\n${stderr}`, 'red'));
        reject(new Error(`Python solver failed with code ${code}`));
        return;
      }

      // Try to read the schedule results JSON
      const scheduleFile = path.join(outputDir, 'schedule_results.json');
      if (fs.existsSync(scheduleFile)) {
        try {
          const data = fs.readFileSync(scheduleFile, 'utf-8');
          const results = JSON.parse(data) as ScheduleResult[];
          resolve(results);
        } catch (e) {
          reject(new Error(`Failed to parse schedule results: ${e}`));
        }
      } else {
        reject(new Error('Schedule results file not found'));
      }
    });

    child.on('error', (err) => {
      reject(new Error(`Failed to spawn Python process: ${err.message}`));
    });
  });
}

function findProjectRoot(): string {
  // Start from the directory of this CLI script
  let currentDir = __dirname;

  // Go up until we find src/cli.py
  while (currentDir !== path.dirname(currentDir)) {
    if (fs.existsSync(path.join(currentDir, 'src', 'cli.py'))) {
      return currentDir;
    }
    currentDir = path.dirname(currentDir);
  }

  // Fallback: return current working directory
  return process.cwd();
}

async function main() {
  const program = new Command();

  program
    .name('or-schedule')
    .description(`
手术室连台排程优化系统 CLI — 调用 OR-Tools CP-SAT 算法优化手术室资源分配

【基本用法】
  npx ts-node src/typescript/cli.ts --input data/sample_surgeries.csv
  npx ts-node src/typescript/cli.ts --input data/sample_surgeries.csv --visualize
  npx ts-node src/typescript/cli.ts --input data/sample_surgeries.csv --timeout 120

【高级用法】
  npx ts-node src/typescript/cli.ts --input data/sample_surgeries.csv \\
    --nurses data/my_nurses.json \\
    --anesthesiologists data/my_anesthesiologists.json \\
    --instruments data/my_instruments.json \\
    --rooms data/my_rooms.json

【常见问题】
  Q: 求解超时怎么办？A: 增加 --timeout 参数值，如 --timeout 300
  Q: 如何只生成大屏 JSON？A: 使用 --dashboard-only 参数
  Q: 如何禁用彩色输出？A: 使用 --no-color 参数
    `)
    .version('1.0.0')
    .requiredOption('-i, --input <file>', '手术排班表文件路径（支持 CSV 或 JSON 格式）')
    .option('-o, --output <dir>', '结果输出目录（默认: ./output）', './output')
    .option('-t, --timeout <seconds>', '求解超时时间，单位秒（默认: 60）', '60')
    .option('-v, --visualize', '生成甘特图 HTML（需要 templates/ 目录）')
    .option('--nurses <file>', '护士台账 JSON 文件路径（默认使用 data/nurse_pool.json）')
    .option('--anesthesiologists <file>', '麻醉师台账 JSON 文件路径（默认使用 data/anesthesiologist_pool.json）')
    .option('--instruments <file>', '器械包台账 JSON 文件路径（默认使用 data/instrument_pool.json）')
    .option('--rooms <file>', '手术室台账 JSON 文件路径（默认使用 data/operating_rooms.json）')
    .option('--dashboard-only', '只生成护士站大屏 JSON，不生成甘特图')
    .option('--no-dashboard', '不生成护士站大屏 JSON')
    .option('--json', '只输出 JSON 结果，不显示彩色摘要')
    .option('--no-color', '禁用彩色输出（适合日志重定向）');

  program.parse(process.argv);

  const options = program.opts();

  // Disable colors if --no-color is specified
  if (options.noColor) {
    Object.keys(colors).forEach(key => {
      (colors as any)[key] = '';
    });
  }

  const cliOptions: CliOptions = {
    input: options.input,
    output: options.output,
    timeout: parseInt(options.timeout, 10),
    visualize: options.visualize,
    nurses: options.nurses,
    anesthesiologists: options.anesthesiologists,
    instruments: options.instruments,
    rooms: options.rooms,
    dashboardOnly: options.dashboardOnly,
    noDashboard: options.noDashboard,
  };

  printHeader();

  // Ensure output directory exists
  if (!fs.existsSync(cliOptions.output!)) {
    fs.mkdirSync(cliOptions.output!, { recursive: true });
  }

  try {
    console.log(colorize(`[*] 输入文件: ${cliOptions.input}`, 'dim'));
    console.log(colorize(`[*] 输出目录: ${cliOptions.output}`, 'dim'));
    console.log();

    // Simulate progress for UX
    let progress = 0;
    const progressInterval = setInterval(() => {
      progress += Math.random() * 15;
      if (progress > 90) progress = 90;
      printProgressBar(Math.floor(progress), 100, '初始化');
    }, 200);

    const results = await runPythonSolver(
      cliOptions.input,
      cliOptions.output!,
      cliOptions
    );

    clearInterval(progressInterval);
    printProgressBar(100, 100, '完成');

    console.log();

    // Calculate makespan
    let makespan = 0;
    for (const r of results) {
      const endMinutes = parseDurationToMinutes(r.end_time);
      if (endMinutes > makespan) makespan = endMinutes;
    }

    // Load dashboard data for enhanced conflict display
    const dashboardData = loadDashboard(cliOptions.output!);

    if (options.json) {
      printJsonResult(results);
    } else {
      printScheduleSummary(results, makespan);
      printResourceUtilization(results);
      printResultTable(results);
      printConflicts(results, dashboardData);

      if (cliOptions.visualize) {
        const ganttPath = path.join(cliOptions.output!, 'schedule_gantt.html');
        if (fs.existsSync(ganttPath)) {
          console.log(colorize(`[+] 甘特图已生成: ${ganttPath}`, 'green'));
        }
      }

      const dashboardPath = path.join(cliOptions.output!, 'dashboard_output.json');
      if (fs.existsSync(dashboardPath)) {
        console.log(colorize(`[+] 护士站大屏 JSON 已生成: ${dashboardPath}`, 'green'));
      }
    }

    console.log();
    console.log(colorize(`[+] 完成！结果已保存到: ${cliOptions.output}`, 'green'));
    process.exit(0);
  } catch (error) {
    console.error();
    console.error(colorize(`[!] 错误: ${(error as Error).message}`, 'red'));
    process.exit(1);
  }
}

main().catch((error) => {
  console.error(colorize(`[!] 未捕获的错误: ${error.message}`, 'red'));
  process.exit(1);
});
