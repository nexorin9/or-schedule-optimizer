/**
 * 手术室排程优化系统 - TypeScript 数据模型
 * 与 Python 侧 models.py 对齐
 */

/**
 * 手术室
 */
export interface IOperatingRoom {
  id: string;
  name: string;
  availableStart: string;  // HH:mm 格式
  availableEnd: string;    // HH:mm 格式
  isActive: boolean;
}

/**
 * 器械包（消毒包）
 */
export interface IInstrumentSet {
  id: string;
  name: string;
  sterilizationDuration: number;  // 消毒时长（分钟）
  transportTime: number;         // 运输时间（分钟）
  availableCount: number;         // 可用数量
  isAvailable: boolean;          // 当前是否可用
}

/**
 * 护士
 */
export interface INurse {
  id: string;
  name: string;
  specialty?: string;             // 专业特长（如：心脏外科、普外科）
  workingHoursStart: string;      // HH:mm 格式
  workingHoursEnd: string;        // HH:mm 格式
  maxContinuousHours: number;      // 最大连续工作时长（小时）
  restIntervalMinutes: number;    // 间隔休息时长（分钟）
  preferenceScore: number;        // 手术室偏好得分（越低越稳定）
  isActive: boolean;
}

/**
 * 麻醉师
 */
export interface IAnesthesiologist {
  id: string;
  name: string;
  availableDays: number[];        // 可用天（0=周一...6=周日）
  maxContinuousHours: number;     // 最大连续工作时长（小时）
  restIntervalMinutes: number;    // 间隔休息时长（分钟）
  isActive: boolean;
}

/**
 * 手术记录
 */
export interface ISurgery {
  id: string;
  patientId: string;
  procedureName: string;                  // 手术名称
  estimatedDuration: number;                // 预估时长（分钟）
  requiredInstruments: string[];            // 所需器械包ID列表
  requiredNurses: number;                  // 所需护士人数
  requiredAnesthesiologistId?: string;
  priority: number;                        // 优先级（1=最高，10=最低），默认5
  preferredRoomId?: string;                 // 偏好手术室
  emergency: boolean;                      // 是否急诊
  earlyStart?: string;                      // HH:mm 最早开始时间
  lateStart?: string;                       // HH:mm 最晚开始时间
  scheduledStart?: string;                 // ISO datetime 实际排程开始时间
  scheduledEnd?: string;                   // ISO datetime 实际排程结束时间
  assignedRoomId?: string;
  assignedNurseIds: string[];
  assignedAnesthesiologistId?: string;
  assignedInstrumentIds: string[];
}

/**
 * 排程结果
 */
export interface IScheduleResult {
  surgeryId: string;
  roomId: string;
  startTime: string;                       // ISO datetime
  endTime: string;                         // ISO datetime
  assignedNurseIds: string[];
  assignedAnesthesiologistId?: string;
  assignedInstrumentIds: string[];
  makespan: number;                        // 总完成时间
  isFeasible: boolean;
  violations: string[];                    // 违反的约束清单
}

/**
 * 手术室状态
 */
export type RoomStatus = 'running' | 'waiting' | 'completed' | 'idle';

export interface IRoomStatus {
  roomId: string;
  roomName: string;
  status: RoomStatus;
  currentSurgery?: ISurgery;
  nextSurgery?: ISurgery;
}

/**
 * 资源预警
 */
export type AlertSeverity = 'info' | 'warning' | 'error';

export interface IResourceAlert {
  type: string;                            // 资源类型
  message: string;
  severity: AlertSeverity;
}

/**
 * 护士站大屏输出
 */
export interface IDashboardOutput {
  timestamp: string;                       // ISO datetime
  operatingRooms: IRoomStatus[];
  upcomingSurgeries: ISurgery[];
  resourceAlerts: IResourceAlert[];
  summary: {
    totalSurgeries: number;
    completed: number;
    inProgress: number;
    waiting: number;
    avgTurnaroundMin?: number;
  };
}

/**
 * 求解器配置
 */
export interface ISolverConfig {
  timeLimitSeconds: number;
  numWorkers: number;
  logSearch: boolean;
}

/**
 * 求解器返回结果
 */
export interface ISolverResult {
  success: boolean;
  results: IScheduleResult[];
  makespan: number;
  resourceUtilization?: Record<string, number>;
  error?: string;
}

// ==================== 数据验证函数 ====================

/**
 * 验证时间字符串格式 (HH:mm)
 */
export function isValidTimeFormat(time: string): boolean {
  const regex = /^([01]\d|2[0-3]):([0-5]\d)$/;
  return regex.test(time);
}

/**
 * 验证手术数据完整性
 */
export function validateSurgery(surgery: ISurgery): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!surgery.id) errors.push('手术ID不能为空');
  if (!surgery.patientId) errors.push('患者ID不能为空');
  if (!surgery.procedureName) errors.push('手术名称不能为空');
  if (!surgery.estimatedDuration || surgery.estimatedDuration <= 0) {
    errors.push('预估时长必须大于0');
  }
  if (surgery.priority < 1 || surgery.priority > 10) {
    errors.push('优先级必须在1-10之间');
  }
  if (surgery.emergency === undefined) {
    errors.push('急诊标志不能为空');
  }
  if (surgery.requiredNurses < 1) {
    errors.push('所需护士人数必须至少为1');
  }

  return { valid: errors.length === 0, errors };
}

/**
 * 验证护士数据完整性
 */
export function validateNurse(nurse: INurse): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!nurse.id) errors.push('护士ID不能为空');
  if (!nurse.name) errors.push('护士姓名不能为空');
  if (nurse.workingHoursStart && !isValidTimeFormat(nurse.workingHoursStart)) {
    errors.push('工作开始时间格式无效，应为 HH:mm');
  }
  if (nurse.workingHoursEnd && !isValidTimeFormat(nurse.workingHoursEnd)) {
    errors.push('工作结束时间格式无效，应为 HH:mm');
  }
  if (nurse.maxContinuousHours <= 0) {
    errors.push('最大连续工作时长必须大于0');
  }

  return { valid: errors.length === 0, errors };
}

/**
 * 验证麻醉师数据完整性
 */
export function validateAnesthesiologist(anesthesiologist: IAnesthesiologist): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!anesthesiologist.id) errors.push('麻醉师ID不能为空');
  if (!anesthesiologist.name) errors.push('麻醉师姓名不能为空');
  if (!Array.isArray(anesthesiologist.availableDays) || anesthesiologist.availableDays.length === 0) {
    errors.push('可用天不能为空');
  }
  if (anesthesiologist.maxContinuousHours <= 0) {
    errors.push('最大连续工作时长必须大于0');
  }

  return { valid: errors.length === 0, errors };
}

/**
 * 验证器械包数据完整性
 */
export function validateInstrumentSet(instrument: IInstrumentSet): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!instrument.id) errors.push('器械包ID不能为空');
  if (!instrument.name) errors.push('器械包名称不能为空');
  if (instrument.availableCount < 0) {
    errors.push('可用数量不能为负数');
  }
  if (instrument.sterilizationDuration < 0) {
    errors.push('消毒时长不能为负数');
  }
  if (instrument.transportTime < 0) {
    errors.push('运输时间不能为负数');
  }

  return { valid: errors.length === 0, errors };
}

/**
 * 验证手术室数据完整性
 */
export function validateOperatingRoom(room: IOperatingRoom): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!room.id) errors.push('手术室ID不能为空');
  if (!room.name) errors.push('手术室名称不能为空');
  if (room.availableStart && !isValidTimeFormat(room.availableStart)) {
    errors.push('可用开始时间格式无效，应为 HH:mm');
  }
  if (room.availableEnd && !isValidTimeFormat(room.availableEnd)) {
    errors.push('可用结束时间格式无效，应为 HH:mm');
  }

  return { valid: errors.length === 0, errors };
}

/**
 * 批量验证手术列表
 */
export function validateSurgeryList(surgeries: ISurgery[]): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!Array.isArray(surgeries) || surgeries.length === 0) {
    return { valid: false, errors: ['手术列表不能为空'] };
  }

  surgeries.forEach((surgery, index) => {
    const result = validateSurgery(surgery);
    if (!result.valid) {
      result.errors.forEach(err => errors.push(`手术[${index + 1}] ${surgery.id}: ${err}`));
    }
  });

  return { valid: errors.length === 0, errors };
}
