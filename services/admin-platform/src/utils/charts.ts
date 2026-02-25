import { formatDayLabel } from '@/utils/date';

export interface LinePoint {
  label: string;
  value: number;
}

export function toDayLinePoints<T extends { day: string }>(
  series: T[],
  value: (point: T) => number
): LinePoint[] {
  return series.map((point) => ({
    label: formatDayLabel(point.day),
    value: value(point),
  }));
}
