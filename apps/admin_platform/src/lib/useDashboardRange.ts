import { useState } from 'react';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';

export function useDashboardRange(initial = 30) {
  const [range, setRange] = useState(initial);
  return {
    range,
    setRange,
    rangeOptions: DASHBOARD_RANGE_OPTIONS,
  };
}
