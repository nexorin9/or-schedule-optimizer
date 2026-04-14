/**
 * 手术室排程优化系统 - Express Web 服务器
 * 提供排程结果 API 和甘特图页面
 */

import express, { Request, Response, NextFunction } from 'express';
import * as path from 'path';
import * as fs from 'fs';
import * as crypto from 'crypto';

const app = express();
const PORT = process.env.PORT || 3000;

// ==================== Helper Functions ====================

// Determine project root (parent of src/typescript/)
function findProjectRoot(): string {
  let currentDir = __dirname;
  // Go up from src/typescript to project root
  while (currentDir !== path.dirname(currentDir)) {
    const parentDir = path.dirname(currentDir);
    if (fs.existsSync(path.join(parentDir, 'package.json'))) {
      return parentDir;
    }
    currentDir = parentDir;
  }
  return process.cwd();
}

const projectRoot = findProjectRoot();
const outputDir = path.join(projectRoot, 'output');
const templatesDir = path.join(projectRoot, 'templates');
const publicDir = path.join(projectRoot, 'public');

// ==================== API Key Authentication ====================

const API_KEY_HEADER = 'X-API-Key';
const API_KEY_QUERY_PARAM = 'api_key';

// Load API key from environment or config file
function loadApiKey(): string | undefined {
  // Check environment variable first
  if (process.env.API_KEY) {
    return process.env.API_KEY;
  }
  // Check config file
  const configPath = path.join(projectRoot, 'config', 'api_keys.json');
  if (fs.existsSync(configPath)) {
    try {
      const config = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
      return config.apiKey;
    } catch {
      // Config exists but invalid, continue without auth
    }
  }
  return undefined;
}

const apiKey = loadApiKey();

// Rate limiting configuration
interface RateLimitConfig {
  windowMs: number;  // Time window in milliseconds
  maxRequests: number;  // Max requests per minute
}

const defaultRateLimit: RateLimitConfig = {
  windowMs: 60 * 1000,  // 1 minute
  maxRequests: 100,  // 100 requests per minute
};

function parseRateLimitConfig(): RateLimitConfig {
  const configPath = path.join(projectRoot, 'config', 'rate_limit.json');
  if (fs.existsSync(configPath)) {
    try {
      const config = JSON.parse(fs.readFileSync(configPath, 'utf-8'));
      return {
        windowMs: config.windowMs || defaultRateLimit.windowMs,
        maxRequests: config.maxRequests || defaultRateLimit.maxRequests,
      };
    } catch {
      // Invalid config, use defaults
    }
  }
  return defaultRateLimit;
}

const rateLimitConfig = parseRateLimitConfig();

// In-memory rate limit storage (simple implementation)
interface RateLimitEntry {
  count: number;
  resetTime: number;
}

const rateLimitStore = new Map<string, RateLimitEntry>();

// API key authentication middleware
function apiAuthMiddleware(req: Request, res: Response, next: NextFunction): void {
  // Skip auth if no API key is configured (development mode)
  if (!apiKey) {
    next();
    return;
  }

  // For API routes, require authentication
  if (req.path.startsWith('/api/')) {
    const providedKey = req.headers[API_KEY_HEADER.toLowerCase()] as string ||
                        req.query[API_KEY_QUERY_PARAM] as string;

    if (!providedKey) {
      res.status(401).json({
        error: '缺少 API 密钥',
        hint: `请在请求头中添加 ${API_KEY_HEADER} 或在 URL 参数中添加 ${API_KEY_QUERY_PARAM}`,
      });
      return;
    }

    // Use timing-safe comparison to prevent timing attacks
    const keyBuffer = Buffer.from(apiKey);
    const providedBuffer = Buffer.from(providedKey);
    if (keyBuffer.length !== providedBuffer.length ||
        !crypto.timingSafeEqual(keyBuffer, providedBuffer)) {
      res.status(401).json({
        error: '无效的 API 密钥',
      });
      return;
    }
  }

  next();
}

// Rate limiting middleware
function rateLimitMiddleware(req: Request, res: Response, next: NextFunction): void {
  // Get client identifier (IP or API key)
  const apiKeyValue = req.headers[API_KEY_HEADER.toLowerCase()] as string ||
                      req.query[API_KEY_QUERY_PARAM] as string;
  const clientId = apiKeyValue || req.ip || 'unknown';

  const now = Date.now();
  const entry = rateLimitStore.get(clientId);

  if (!entry || now >= entry.resetTime) {
    // New window
    rateLimitStore.set(clientId, {
      count: 1,
      resetTime: now + rateLimitConfig.windowMs,
    });
    next();
    return;
  }

  if (entry.count >= rateLimitConfig.maxRequests) {
    res.status(429).json({
      error: '请求过于频繁，请稍后再试',
      retryAfter: Math.ceil((entry.resetTime - now) / 1000),
      limit: rateLimitConfig.maxRequests,
      windowMs: rateLimitConfig.windowMs,
    });
    return;
  }

  entry.count++;
  next();
}

// ==================== Middleware Registration ====================

// Middleware
app.use(express.json());

// Apply authentication and rate limiting
app.use(rateLimitMiddleware);
app.use(apiAuthMiddleware);

// Ensure directories exist
[outputDir, templatesDir, publicDir].forEach(dir => {
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
});

// ==================== API Routes ====================

/**
 * GET /api/schedule
 * 返回排程结果 JSON
 */
app.get('/api/schedule', (req: Request, res: Response) => {
  const scheduleFile = path.join(outputDir, 'schedule_results.json');

  if (!fs.existsSync(scheduleFile)) {
    res.status(404).json({
      error: '排程结果不存在，请先运行求解器',
      hint: '运行 CLI: npm run cli -- --input data/sample_surgeries.csv',
    });
    return;
  }

  try {
    const data = fs.readFileSync(scheduleFile, 'utf-8');
    const results = JSON.parse(data);
    res.json({
      success: true,
      count: Array.isArray(results) ? results.length : 0,
      data: results,
    });
  } catch (err) {
    res.status(500).json({ error: '读取排程结果失败' });
  }
});

/**
 * GET /api/dashboard
 * 返回护士站大屏 JSON
 */
app.get('/api/dashboard', (req: Request, res: Response) => {
  const dashboardFile = path.join(outputDir, 'dashboard_output.json');

  if (!fs.existsSync(dashboardFile)) {
    res.status(404).json({
      error: '护士站大屏数据不存在，请先运行求解器',
      hint: '运行 CLI: npm run cli -- --input data/sample_surgeries.csv',
    });
    return;
  }

  try {
    const data = fs.readFileSync(dashboardFile, 'utf-8');
    const results = JSON.parse(data);
    res.json({
      success: true,
      data: results,
    });
  } catch (err) {
    res.status(500).json({ error: '读取护士站大屏数据失败' });
  }
});

/**
 * GET /api/rooms
 * 返回手术室列表
 */
app.get('/api/rooms', (req: Request, res: Response) => {
  const roomsFile = path.join(projectRoot, 'data', 'operating_rooms.json');

  if (!fs.existsSync(roomsFile)) {
    res.status(404).json({ error: '手术室数据不存在' });
    return;
  }

  try {
    const data = fs.readFileSync(roomsFile, 'utf-8');
    res.json(JSON.parse(data));
  } catch (err) {
    res.status(500).json({ error: '读取手术室数据失败' });
  }
});

/**
 * GET /api/surgeries
 * 返回手术列表（未排程）
 */
app.get('/api/surgeries', (req: Request, res: Response) => {
  const surgeriesFile = path.join(projectRoot, 'data', 'sample_surgeries.csv');

  if (!fs.existsSync(surgeriesFile)) {
    res.status(404).json({ error: '手术数据不存在' });
    return;
  }

  // Read CSV and parse (simple parser for demo)
  try {
    const content = fs.readFileSync(surgeriesFile, 'utf-8');
    const lines = content.trim().split('\n');
    const headers = lines[0].split(',').map(h => h.trim());

    const surgeries = lines.slice(1).map(line => {
      const values = line.split(',').map(v => v.trim());
      const obj: Record<string, string> = {};
      headers.forEach((h, i) => {
        obj[h] = values[i] || '';
      });
      return obj;
    });

    res.json({
      success: true,
      count: surgeries.length,
      data: surgeries,
    });
  } catch (err) {
    res.status(500).json({ error: '读取手术数据失败' });
  }
});

// ==================== Page Routes ====================

/**
 * GET /
 * 返回甘特图页面
 */
app.get('/', (req: Request, res: Response) => {
  // Prefer public/index.html (D3.js gantt), then output/schedule_gantt.html (Chart.js fallback), then templates/
  const publicIndex = path.join(publicDir, 'index.html');
  const ganttPath = path.join(outputDir, 'schedule_gantt.html');
  const templatePath = path.join(templatesDir, 'schedule_gantt.html');

  let targetPath: string;
  if (fs.existsSync(publicIndex)) {
    targetPath = publicIndex;
  } else if (fs.existsSync(ganttPath)) {
    targetPath = ganttPath;
  } else if (fs.existsSync(templatePath)) {
    targetPath = templatePath;
  } else {
    // No gantt found, send a placeholder page
    res.send(getNoDataPlaceholder());
    return;
  }

  res.sendFile(targetPath);
});

/**
 * GET /gantt
 * 显式甘特图页面路由
 */
app.get('/gantt', (req: Request, res: Response) => {
  const ganttPath = path.join(outputDir, 'schedule_gantt.html');
  const templatePath = path.join(templatesDir, 'schedule_gantt.html');

  if (fs.existsSync(ganttPath)) {
    res.sendFile(ganttPath);
  } else if (fs.existsSync(templatePath)) {
    res.sendFile(templatePath);
  } else {
    res.status(404).send(getNoDataPlaceholder());
  }
});

// ==================== Static Files ====================

// Serve static files from public directory
app.use('/static', express.static(publicDir));

// Serve output files (for JSON API responses visualization)
app.use('/output', express.static(outputDir));

// ==================== Error Handling ====================

// 404 handler
app.use((req: Request, res: Response) => {
  res.status(404).json({
    error: 'API 不存在',
    availableEndpoints: [
      'GET /',
      'GET /gantt',
      'GET /api/schedule',
      'GET /api/dashboard',
      'GET /api/rooms',
      'GET /api/surgeries',
    ],
  });
});

// Error handler
app.use((err: Error, req: Request, res: Response, next: NextFunction) => {
  console.error('Server error:', err);
  res.status(500).json({ error: '服务器内部错误' });
});

// ==================== Start Server ====================

app.listen(PORT, () => {
  console.log('='.repeat(60));
  console.log('  手术室连台排程优化系统 Web 服务器');
  console.log('='.repeat(60));
  console.log(`  服务器地址: http://localhost:${PORT}`);
  console.log(`  项目目录: ${projectRoot}`);
  console.log(`  输出目录: ${outputDir}`);
  if (apiKey) {
    console.log('  API 认证: 已启用（需要 X-API-Key）');
  } else {
    console.log('  API 认证: 未启用（开发模式）');
  }
  console.log(`  限流配置: ${rateLimitConfig.maxRequests} 请求/${rateLimitConfig.windowMs / 1000}秒`);
  console.log('='.repeat(60));
  console.log();
  console.log('可用页面:');
  console.log(`  - 甘特图: http://localhost:${PORT}/`);
  console.log();
  console.log('可用 API:');
  console.log(`  - GET /api/schedule  - 排程结果 JSON`);
  console.log(`  - GET /api/dashboard - 护士站大屏 JSON`);
  console.log(`  - GET /api/rooms     - 手术室列表 JSON`);
  console.log(`  - GET /api/surgeries - 手术列表 JSON`);
  console.log();
  console.log('按 Ctrl+C 停止服务器');
});

function getNoDataPlaceholder(): string {
  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>手术室排程 - 无数据</title>
  <style>
    body {
      font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      display: flex;
      justify-content: center;
      align-items: center;
      min-height: 100vh;
      margin: 0;
      background: #f5f5f5;
    }
    .container {
      text-align: center;
      padding: 40px;
      background: white;
      border-radius: 8px;
      box-shadow: 0 2px 8px rgba(0,0,0,0.1);
    }
    h1 { color: #333; margin-bottom: 20px; }
    p { color: #666; margin-bottom: 20px; }
    code {
      background: #f0f0f0;
      padding: 2px 8px;
      border-radius: 4px;
      font-family: monospace;
    }
    .cmd {
      background: #1a1a1a;
      color: #0f0;
      padding: 15px 25px;
      border-radius: 6px;
      font-family: monospace;
      display: inline-block;
      margin-top: 15px;
    }
  </style>
</head>
<body>
  <div class="container">
    <h1>暂无排程数据</h1>
    <p>请先运行 CLI 求解器生成排程结果：</p>
    <div class="cmd">npm run cli -- --input data/sample_surgeries.csv</div>
    <p style="margin-top: 20px; font-size: 14px;">
      或使用 Python 直接运行：<br>
      <code>python -m src.cli --input data/sample_surgeries.csv</code>
    </p>
  </div>
</body>
</html>`;
}

export default app;