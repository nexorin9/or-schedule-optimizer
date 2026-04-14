/**
 * TypeScript 数据模型单元测试
 */

import {
  isValidTimeFormat,
  validateSurgery,
  validateNurse,
  validateAnesthesiologist,
  validateInstrumentSet,
  validateOperatingRoom,
  validateSurgeryList,
  ISurgery,
  INurse,
  IAnesthesiologist,
  IInstrumentSet,
  IOperatingRoom,
} from '../src/typescript/models';

describe('时间格式验证', () => {
  test('isValidTimeFormat - 合法时间格式', () => {
    expect(isValidTimeFormat('08:00')).toBe(true);
    expect(isValidTimeFormat('23:59')).toBe(true);
    expect(isValidTimeFormat('00:00')).toBe(true);
    expect(isValidTimeFormat('12:30')).toBe(true);
  });

  test('isValidTimeFormat - 非法时间格式', () => {
    expect(isValidTimeFormat('8:00')).toBe(false);
    expect(isValidTimeFormat('24:00')).toBe(false);
    expect(isValidTimeFormat('08:60')).toBe(false);
    expect(isValidTimeFormat('abc')).toBe(false);
    expect(isValidTimeFormat('')).toBe(false);
  });
});

describe('手术数据验证', () => {
  const validSurgery: ISurgery = {
    id: 'SUR-001',
    patientId: 'PAT-001',
    procedureName: '阑尾切除术',
    estimatedDuration: 90,
    requiredInstruments: ['INS-001', 'INS-002'],
    requiredNurses: 2,
    priority: 3,
    emergency: false,
    assignedNurseIds: [],
    assignedInstrumentIds: [],
  };

  test('validateSurgery - 合法手术数据', () => {
    const result = validateSurgery(validSurgery);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateSurgery - 缺少手术ID', () => {
    const surgery = { ...validSurgery, id: '' };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术ID不能为空');
  });

  test('validateSurgery - 缺少患者ID', () => {
    const surgery = { ...validSurgery, patientId: '' };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('患者ID不能为空');
  });

  test('validateSurgery - 缺少手术名称', () => {
    const surgery = { ...validSurgery, procedureName: '' };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术名称不能为空');
  });

  test('validateSurgery - 时长为0', () => {
    const surgery = { ...validSurgery, estimatedDuration: 0 };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('预估时长必须大于0');
  });

  test('validateSurgery - 时长为负数', () => {
    const surgery = { ...validSurgery, estimatedDuration: -10 };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('预估时长必须大于0');
  });

  test('validateSurgery - 优先级过低', () => {
    const surgery = { ...validSurgery, priority: 0 };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('优先级必须在1-10之间');
  });

  test('validateSurgery - 优先级过高', () => {
    const surgery = { ...validSurgery, priority: 11 };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('优先级必须在1-10之间');
  });

  test('validateSurgery - 所需护士人数不足', () => {
    const surgery = { ...validSurgery, requiredNurses: 0 };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('所需护士人数必须至少为1');
  });

  test('validateSurgery - 缺少急诊标志', () => {
    const surgery = { ...validSurgery, emergency: undefined as any };
    const result = validateSurgery(surgery);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('急诊标志不能为空');
  });
});

describe('护士数据验证', () => {
  const validNurse: INurse = {
    id: 'NUR-001',
    name: '张三',
    workingHoursStart: '08:00',
    workingHoursEnd: '18:00',
    maxContinuousHours: 4,
    restIntervalMinutes: 30,
    preferenceScore: 1.0,
    isActive: true,
  };

  test('validateNurse - 合法护士数据', () => {
    const result = validateNurse(validNurse);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateNurse - 缺少护士ID', () => {
    const nurse = { ...validNurse, id: '' };
    const result = validateNurse(nurse);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('护士ID不能为空');
  });

  test('validateNurse - 缺少护士姓名', () => {
    const nurse = { ...validNurse, name: '' };
    const result = validateNurse(nurse);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('护士姓名不能为空');
  });

  test('validateNurse - 工作开始时间格式无效', () => {
    const nurse = { ...validNurse, workingHoursStart: '8:00' };
    const result = validateNurse(nurse);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('工作开始时间格式无效，应为 HH:mm');
  });

  test('validateNurse - 工作结束时间格式无效', () => {
    const nurse = { ...validNurse, workingHoursEnd: '25:00' };
    const result = validateNurse(nurse);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('工作结束时间格式无效，应为 HH:mm');
  });

  test('validateNurse - 最大连续工作时长为0', () => {
    const nurse = { ...validNurse, maxContinuousHours: 0 };
    const result = validateNurse(nurse);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('最大连续工作时长必须大于0');
  });
});

describe('麻醉师数据验证', () => {
  const validAnesthesiologist: IAnesthesiologist = {
    id: 'ANE-001',
    name: '李四',
    availableDays: [1, 2, 3, 4, 5],
    maxContinuousHours: 6,
    restIntervalMinutes: 30,
    isActive: true,
  };

  test('validateAnesthesiologist - 合法麻醉师数据', () => {
    const result = validateAnesthesiologist(validAnesthesiologist);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateAnesthesiologist - 缺少麻醉师ID', () => {
    const anesthesiologist = { ...validAnesthesiologist, id: '' };
    const result = validateAnesthesiologist(anesthesiologist);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('麻醉师ID不能为空');
  });

  test('validateAnesthesiologist - 缺少麻醉师姓名', () => {
    const anesthesiologist = { ...validAnesthesiologist, name: '' };
    const result = validateAnesthesiologist(anesthesiologist);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('麻醉师姓名不能为空');
  });

  test('validateAnesthesiologist - 可用天为空', () => {
    const anesthesiologist = { ...validAnesthesiologist, availableDays: [] };
    const result = validateAnesthesiologist(anesthesiologist);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('可用天不能为空');
  });

  test('validateAnesthesiologist - 可用天不是数组', () => {
    const anesthesiologist = { ...validAnesthesiologist, availableDays: '1' as any };
    const result = validateAnesthesiologist(anesthesiologist);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('可用天不能为空');
  });

  test('validateAnesthesiologist - 最大连续工作时长为0', () => {
    const anesthesiologist = { ...validAnesthesiologist, maxContinuousHours: 0 };
    const result = validateAnesthesiologist(anesthesiologist);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('最大连续工作时长必须大于0');
  });
});

describe('器械包数据验证', () => {
  const validInstrument: IInstrumentSet = {
    id: 'INS-001',
    name: '普外科器械包',
    sterilizationDuration: 30,
    transportTime: 10,
    availableCount: 5,
    isAvailable: true,
  };

  test('validateInstrumentSet - 合法器械包数据', () => {
    const result = validateInstrumentSet(validInstrument);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateInstrumentSet - 缺少器械包ID', () => {
    const instrument = { ...validInstrument, id: '' };
    const result = validateInstrumentSet(instrument);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('器械包ID不能为空');
  });

  test('validateInstrumentSet - 缺少器械包名称', () => {
    const instrument = { ...validInstrument, name: '' };
    const result = validateInstrumentSet(instrument);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('器械包名称不能为空');
  });

  test('validateInstrumentSet - 可用数量为负数', () => {
    const instrument = { ...validInstrument, availableCount: -1 };
    const result = validateInstrumentSet(instrument);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('可用数量不能为负数');
  });

  test('validateInstrumentSet - 消毒时长为负数', () => {
    const instrument = { ...validInstrument, sterilizationDuration: -5 };
    const result = validateInstrumentSet(instrument);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('消毒时长不能为负数');
  });

  test('validateInstrumentSet - 运输时间为负数', () => {
    const instrument = { ...validInstrument, transportTime: -5 };
    const result = validateInstrumentSet(instrument);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('运输时间不能为负数');
  });
});

describe('手术室数据验证', () => {
  const validRoom: IOperatingRoom = {
    id: 'OR-001',
    name: '1号手术室',
    availableStart: '08:00',
    availableEnd: '20:00',
    isActive: true,
  };

  test('validateOperatingRoom - 合法手术室数据', () => {
    const result = validateOperatingRoom(validRoom);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateOperatingRoom - 缺少手术室ID', () => {
    const room = { ...validRoom, id: '' };
    const result = validateOperatingRoom(room);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术室ID不能为空');
  });

  test('validateOperatingRoom - 缺少手术室名称', () => {
    const room = { ...validRoom, name: '' };
    const result = validateOperatingRoom(room);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术室名称不能为空');
  });

  test('validateOperatingRoom - 可用开始时间格式无效', () => {
    const room = { ...validRoom, availableStart: '8:00' };
    const result = validateOperatingRoom(room);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('可用开始时间格式无效，应为 HH:mm');
  });

  test('validateOperatingRoom - 可用结束时间格式无效', () => {
    const room = { ...validRoom, availableEnd: '20:0' };
    const result = validateOperatingRoom(room);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('可用结束时间格式无效，应为 HH:mm');
  });
});

describe('手术列表批量验证', () => {
  const validSurgery: ISurgery = {
    id: 'SUR-001',
    patientId: 'PAT-001',
    procedureName: '阑尾切除术',
    estimatedDuration: 90,
    requiredInstruments: ['INS-001'],
    requiredNurses: 2,
    priority: 3,
    emergency: false,
    assignedNurseIds: [],
    assignedInstrumentIds: [],
  };

  test('validateSurgeryList - 合法手术列表', () => {
    const surgeries = [validSurgery, { ...validSurgery, id: 'SUR-002' }];
    const result = validateSurgeryList(surgeries);
    expect(result.valid).toBe(true);
    expect(result.errors).toHaveLength(0);
  });

  test('validateSurgeryList - 空列表', () => {
    const result = validateSurgeryList([]);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术列表不能为空');
  });

  test('validateSurgeryList - 非数组', () => {
    const result = validateSurgeryList(null as any);
    expect(result.valid).toBe(false);
    expect(result.errors).toContain('手术列表不能为空');
  });

  test('validateSurgeryList - 包含无效手术', () => {
    const surgeries = [validSurgery, { ...validSurgery, id: '', patientId: '' }];
    const result = validateSurgeryList(surgeries);
    expect(result.valid).toBe(false);
    expect(result.errors.length).toBeGreaterThan(0);
  });
});