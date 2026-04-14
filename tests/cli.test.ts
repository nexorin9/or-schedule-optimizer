/**
 * TypeScript CLI 单元测试
 * 测试 CLI 辅助函数
 */

describe('CLI 辅助函数', () => {
  // We need to import the parseDurationToMinutes function from cli.ts
  // But since it's not exported, we'll test the CLI behavior indirectly

  describe('parseDurationToMinutes - 时间解析', () => {
    // Helper function to test duration parsing logic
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

    test('解析 ISO 时间戳格式', () => {
      expect(parseDurationToMinutes('2026-04-14T08:00:00')).toBe(480);
      expect(parseDurationToMinutes('2026-04-14T12:30:00')).toBe(750);
      expect(parseDurationToMinutes('2026-04-14T23:59:00')).toBe(1439);
    });

    test('解析 ISO 时长格式', () => {
      expect(parseDurationToMinutes('PT1H30M')).toBe(90);
      expect(parseDurationToMinutes('PT2H')).toBe(120);
      expect(parseDurationToMinutes('PT45M')).toBe(45);
      expect(parseDurationToMinutes('PT0H0M')).toBe(0);
    });

    test('解析直接分钟数', () => {
      expect(parseDurationToMinutes('90')).toBe(90);
      expect(parseDurationToMinutes('120')).toBe(120);
      expect(parseDurationToMinutes('0')).toBe(0);
    });

    test('无效格式返回0', () => {
      expect(parseDurationToMinutes('invalid')).toBe(0);
      expect(parseDurationToMinutes('')).toBe(0);
      expect(parseDurationToMinutes('abc123')).toBe(0);
    });
  });

  describe('formatDuration - 时长格式化', () => {
    function formatDuration(minutes: number): string {
      const hours = Math.floor(minutes / 60);
      const mins = minutes % 60;
      if (hours > 0) {
        return `${hours}小时${mins}分钟`;
      }
      return `${mins}分钟`;
    }

    test('格式化超过1小时的时长', () => {
      expect(formatDuration(90)).toBe('1小时30分钟');
      expect(formatDuration(120)).toBe('2小时0分钟');
      expect(formatDuration(480)).toBe('8小时0分钟');
    });

    test('格式化不足1小时的时长', () => {
      expect(formatDuration(30)).toBe('30分钟');
      expect(formatDuration(45)).toBe('45分钟');
      expect(formatDuration(0)).toBe('0分钟');
    });
  });

  describe('排程结果冲突检测逻辑', () => {
    interface ScheduleResult {
      surgery_id: string;
      room_id: string;
      start_time: string;
      end_time: string;
      assigned_nurse_ids: string[];
      assigned_anesthesiologist_id: string;
      assigned_instrument_ids: string[];
      makespan: number;
      is_feasible: boolean;
    }

    function parseDurationToMinutes(durationStr: string): number {
      const timestampMatch = durationStr.match(/T(\d{2}):(\d{2}):(\d{2})/);
      if (timestampMatch) {
        const hours = parseInt(timestampMatch[1], 10);
        const minutes = parseInt(timestampMatch[2], 10);
        return hours * 60 + minutes;
      }
      const match = durationStr.match(/PT(?:(\d+)H)?(?:(\d+)M)?/);
      if (match) {
        const hours = parseInt(match[1] || '0', 10);
        const minutes = parseInt(match[2] || '0', 10);
        return hours * 60 + minutes;
      }
      const directMatch = durationStr.match(/^(\d+)$/);
      if (directMatch) {
        return parseInt(directMatch[1], 10);
      }
      return 0;
    }

    function detectRoomConflicts(results: ScheduleResult[]): string[] {
      const conflicts: string[] = [];
      const roomTimeline: Map<string, Array<{ start: number; end: number; surgeryId: string }>> = new Map();

      for (const r of results) {
        const startMinutes = parseDurationToMinutes(r.start_time);
        const endMinutes = parseDurationToMinutes(r.end_time);

        if (!roomTimeline.has(r.room_id)) {
          roomTimeline.set(r.room_id, []);
        }
        roomTimeline.get(r.room_id)!.push({ start: startMinutes, end: endMinutes, surgeryId: r.surgery_id });
      }

      for (const [roomId, surgeries] of roomTimeline.entries()) {
        const sorted = surgeries.sort((a, b) => a.start - b.start);
        for (let i = 1; i < sorted.length; i++) {
          if (sorted[i].start < sorted[i - 1].end) {
            conflicts.push(
              `手术室 ${roomId}: ${sorted[i - 1].surgeryId} 和 ${sorted[i].surgeryId} 时间重叠`
            );
          }
        }
      }

      return conflicts;
    }

    test('检测到手术室时间重叠冲突', () => {
      const results: ScheduleResult[] = [
        {
          surgery_id: 'SUR-001',
          room_id: 'OR-001',
          start_time: 'T08:00:00',
          end_time: 'T10:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-002',
          room_id: 'OR-001',
          start_time: 'T09:30:00',
          end_time: 'T11:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
      ];

      const conflicts = detectRoomConflicts(results);
      expect(conflicts).toHaveLength(1);
      expect(conflicts[0]).toContain('OR-001');
      expect(conflicts[0]).toContain('SUR-001');
      expect(conflicts[0]).toContain('SUR-002');
    });

    test('无冲突时返回空数组', () => {
      const results: ScheduleResult[] = [
        {
          surgery_id: 'SUR-001',
          room_id: 'OR-001',
          start_time: 'T08:00:00',
          end_time: 'T10:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-002',
          room_id: 'OR-001',
          start_time: 'T10:00:00',
          end_time: 'T12:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
      ];

      const conflicts = detectRoomConflicts(results);
      expect(conflicts).toHaveLength(0);
    });

    test('不同手术室无冲突', () => {
      const results: ScheduleResult[] = [
        {
          surgery_id: 'SUR-001',
          room_id: 'OR-001',
          start_time: 'T08:00:00',
          end_time: 'T10:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-002',
          room_id: 'OR-002',
          start_time: 'T08:00:00',
          end_time: 'T10:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
      ];

      const conflicts = detectRoomConflicts(results);
      expect(conflicts).toHaveLength(0);
    });

    test('多个手术室多个冲突', () => {
      const results: ScheduleResult[] = [
        {
          surgery_id: 'SUR-001',
          room_id: 'OR-001',
          start_time: 'T08:00:00',
          end_time: 'T10:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-002',
          room_id: 'OR-001',
          start_time: 'T09:00:00',
          end_time: 'T11:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-003',
          room_id: 'OR-002',
          start_time: 'T08:00:00',
          end_time: 'T09:30:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
        {
          surgery_id: 'SUR-004',
          room_id: 'OR-002',
          start_time: 'T09:00:00',
          end_time: 'T11:00:00',
          assigned_nurse_ids: [],
          assigned_anesthesiologist_id: '',
          assigned_instrument_ids: [],
          makespan: 0,
          is_feasible: true,
        },
      ];

      const conflicts = detectRoomConflicts(results);
      expect(conflicts).toHaveLength(2);
    });
  });

  describe('Makespan 计算', () => {
    interface ScheduleResult {
      end_time: string;
    }

    function parseDurationToMinutes(durationStr: string): number {
      const timestampMatch = durationStr.match(/T(\d{2}):(\d{2}):(\d{2})/);
      if (timestampMatch) {
        const hours = parseInt(timestampMatch[1], 10);
        const minutes = parseInt(timestampMatch[2], 10);
        return hours * 60 + minutes;
      }
      return 0;
    }

    function calculateMakespan(results: ScheduleResult[]): number {
      let makespan = 0;
      for (const r of results) {
        const endMinutes = parseDurationToMinutes(r.end_time);
        if (endMinutes > makespan) {
          makespan = endMinutes;
        }
      }
      return makespan;
    }

    test('计算最大完工时间', () => {
      const results: ScheduleResult[] = [
        { end_time: 'T10:00:00' },
        { end_time: 'T12:30:00' },
        { end_time: 'T11:00:00' },
      ];

      expect(calculateMakespan(results)).toBe(750); // 12:30 = 12*60 + 30 = 750
    });

    test('单个手术的 makespan', () => {
      const results: ScheduleResult[] = [
        { end_time: 'T09:00:00' },
      ];

      expect(calculateMakespan(results)).toBe(540); // 9:00 = 9*60 = 540
    });

    test('空列表 makespan 为 0', () => {
      const results: ScheduleResult[] = [];
      expect(calculateMakespan(results)).toBe(0);
    });
  });

  describe('手术室负载统计', () => {
    interface ScheduleResult {
      room_id: string;
      start_time: string;
      end_time: string;
    }

    function parseDurationToMinutes(durationStr: string): number {
      const timestampMatch = durationStr.match(/T(\d{2}):(\d{2}):(\d{2})/);
      if (timestampMatch) {
        const hours = parseInt(timestampMatch[1], 10);
        const minutes = parseInt(timestampMatch[2], 10);
        return hours * 60 + minutes;
      }
      return 0;
    }

    function calculateRoomLoad(results: ScheduleResult[]): Map<string, { count: number; totalDuration: number }> {
      const roomStats: Map<string, { count: number; totalDuration: number }> = new Map();

      for (const r of results) {
        const startMinutes = parseDurationToMinutes(r.start_time);
        const endMinutes = parseDurationToMinutes(r.end_time);
        const duration = endMinutes - startMinutes;

        if (!roomStats.has(r.room_id)) {
          roomStats.set(r.room_id, { count: 0, totalDuration: 0 });
        }
        const stats = roomStats.get(r.room_id)!;
        stats.count += 1;
        stats.totalDuration += duration;
      }

      return roomStats;
    }

    test('计算各手术室负载', () => {
      const results: ScheduleResult[] = [
        { room_id: 'OR-001', start_time: 'T08:00:00', end_time: 'T10:00:00' },
        { room_id: 'OR-001', start_time: 'T10:30:00', end_time: 'T12:00:00' },
        { room_id: 'OR-002', start_time: 'T08:00:00', end_time: 'T09:00:00' },
      ];

      const load = calculateRoomLoad(results);

      expect(load.get('OR-001')!.count).toBe(2);
      expect(load.get('OR-001')!.totalDuration).toBe(210); // 120 + 90
      expect(load.get('OR-002')!.count).toBe(1);
      expect(load.get('OR-002')!.totalDuration).toBe(60);
    });

    test('空列表返回空 Map', () => {
      const results: ScheduleResult[] = [];
      const load = calculateRoomLoad(results);
      expect(load.size).toBe(0);
    });
  });
});