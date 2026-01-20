import { useMemo, useState } from 'react';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import RetentionCurveChart from '@/components/RetentionCurveChart';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table';
import { fetchChurn, fetchChurnBreakdown, fetchRetention } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentRatio, formatPercentValue } from '@/utils/format';
import { cn } from '@/lib/utils';

export default function RetentionPage() {
  const [range, setRange] = useState(30);
  const [churnWindow, setChurnWindow] = useState(7);
  const sync = useAnalyticsSync();

  const retentionState = useAsyncResource(() => fetchRetention(range), [range, sync.syncKey]);
  const churnState = useAsyncResource(() => fetchChurn(churnWindow), [churnWindow, sync.syncKey]);
  const churnBreakdownState = useAsyncResource(
    () => fetchChurnBreakdown(churnWindow),
    [churnWindow, sync.syncKey]
  );

  const cohorts = useMemo(() => retentionState.data?.cohorts ?? [], [retentionState.data]);
  const churnedUsers = churnState.data?.churned_users ?? 0;
  const churnBreakdownRows = useMemo(
    () => churnBreakdownState.data?.breakdown ?? [],
    [churnBreakdownState.data]
  );

  const churnWindowOptions = [
    { label: '7d', value: 7 },
    { label: '14d', value: 14 },
  ];

  const avgD7 = useMemo(() => {
    if (!cohorts.length) return 0;
    const sum = cohorts.reduce((acc, row) => {
      if (!row.cohort_size) return acc;
      return acc + (row.d7 ?? 0) / row.cohort_size;
    }, 0);
    return (sum / cohorts.length) * 100;
  }, [cohorts]);

  const avgD30 = useMemo(() => {
    if (!cohorts.length) return 0;
    const sum = cohorts.reduce((acc, row) => {
      if (!row.cohort_size) return acc;
      return acc + (row.d30 ?? 0) / row.cohort_size;
    }, 0);
    return sum / cohorts.length;
  }, [cohorts]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Retention & Churn"
        subtitle="Are users coming back? Retention measures long-term stickiness, while churn identifies users who've gone silent."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Cohort window"
              value={range}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={setRange}
            />
            <RangeSelector
              label="Churn window"
              value={churnWindow}
              options={churnWindowOptions}
              onChange={setChurnWindow}
            />
          </>
        }
      />

      <InfoSection title="Retention Basics">
        A <strong>cohort</strong> is a group of users who joined on the same day. <strong>D7 retention</strong> means "percentage who returned 7 days later." <strong>Churn</strong> counts users who were active but haven't been seen in the selected window. Higher retention = stickier product.
      </InfoSection>

      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
        <MetricCard
          label="D7 Retention"
          value={formatPercentValue(avgD7)}
          meta="Return after 1 week"
          tone="green"
        />
        <MetricCard
          label="Churned Users"
          value={formatCompactNumber(churnedUsers)}
          meta={`Inactive ${churnWindow}+ days`}
          tone="red"
        />
        <MetricCard
          label="Cohorts"
          value={formatCompactNumber(cohorts.length)}
          meta="User groups tracked"
          tone="blue"
        />
        <MetricCard
          label="D30 Retention"
          value={formatPercentRatio(avgD30)}
          meta="Return after 1 month"
          tone="cyan"
        />
      </div>

      {churnState.error ? (
        <PanelMessage
          title="Churn unavailable"
          message={formatError(churnState.error)}
          tone="warn"
        />
      ) : null}
      {churnBreakdownState.error ? (
        <PanelMessage
          title="Churn breakdown unavailable"
          message={formatError(churnBreakdownState.error)}
          tone="warn"
        />
      ) : null}

      {retentionState.loading ? (
        <LoadingBlock />
      ) : retentionState.error ? (
        <PanelMessage
          title="Retention unavailable"
          message={formatError(retentionState.error)}
          tone="warn"
        />
      ) : cohorts.length ? (
        <>
          {/* Retention Curves - Full Width */}
          <Card>
            <CardHeader>
              <CardTitle>Retention Curves</CardTitle>
              <CardDescription>
                How retention evolves over time for each cohort. D1 shows next-day return (habit formation), D7 shows weekly engagement, D30 shows long-term value. Upward trends across cohorts indicate product improvements.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <RetentionCurveChart cohorts={cohorts} />
            </CardContent>
          </Card>

          {/* Cohort Table - Full Width Below */}
          <Card>
            <CardHeader>
              <CardTitle>Cohort Breakdown</CardTitle>
              <CardDescription>
                Each row is a group of users who joined on that day. Percentages show what fraction returned on Day 1, Day 7, and Day 30. Compare cohorts to spot trends.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="overflow-x-auto -mx-6 px-6">
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead>Cohort</TableHead>
                      <TableHead className="text-right">Size</TableHead>
                      <TableHead className="text-right">D1</TableHead>
                      <TableHead className="text-right">D7</TableHead>
                      <TableHead className="text-right">D30</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {cohorts.slice(0, 10).map((row) => {
                      const d1Rate = row.cohort_size ? (row.d1 / row.cohort_size) * 100 : 0;
                      const d7Rate = row.cohort_size ? (row.d7 / row.cohort_size) * 100 : 0;
                      const d30Rate = row.cohort_size ? (row.d30 / row.cohort_size) * 100 : 0;

                      return (
                        <TableRow key={row.cohort_day}>
                          <TableCell className="font-mono text-[13px]">
                            {row.cohort_day}
                          </TableCell>
                          <TableCell className="text-right font-mono text-[13px] tabular-nums">
                            {formatCompactNumber(row.cohort_size)}
                          </TableCell>
                          <TableCell className="text-right">
                            <span className={cn(
                              'font-mono text-[13px] tabular-nums',
                              d1Rate >= 50 ? 'text-green-600 dark:text-green-400 font-medium' : ''
                            )}>
                              {formatPercentRatio(row.cohort_size ? row.d1 / row.cohort_size : 0)}
                            </span>
                          </TableCell>
                          <TableCell className="text-right">
                            <span className={cn(
                              'font-mono text-[13px] tabular-nums',
                              d7Rate >= 30 ? 'text-blue-600 dark:text-blue-400 font-medium' : ''
                            )}>
                              {formatPercentRatio(row.cohort_size ? row.d7 / row.cohort_size : 0)}
                            </span>
                          </TableCell>
                          <TableCell className="text-right">
                            <span className={cn(
                              'font-mono text-[13px] tabular-nums',
                              d30Rate >= 20 ? 'text-purple-600 dark:text-purple-400 font-medium' : ''
                            )}>
                              {formatPercentRatio(row.cohort_size ? row.d30 / row.cohort_size : 0)}
                            </span>
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Churn Hotspots</CardTitle>
              <CardDescription>
                What were churned users doing right before they left? This shows the last event and page visited. Patterns here reveal friction points or dead ends in your product.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {churnBreakdownState.loading ? (
                <LoadingBlock />
              ) : churnBreakdownState.error ? (
                <PanelMessage
                  title="Churn breakdown unavailable"
                  message={formatError(churnBreakdownState.error)}
                  tone="warn"
                />
              ) : churnBreakdownRows.length ? (
                <div className="overflow-x-auto -mx-6 px-6">
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead>Last Event</TableHead>
                        <TableHead>Route</TableHead>
                        <TableHead className="text-right">Users</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {churnBreakdownRows.slice(0, 10).map((row, index) => (
                        <TableRow key={`${row.last_event_name}-${row.last_route}-${index}`}>
                          <TableCell>
                            <code className="text-[12px] bg-muted px-1.5 py-0.5 rounded">
                              {row.last_event_name}
                            </code>
                          </TableCell>
                          <TableCell className="font-mono text-[12px] text-muted-foreground">
                            {row.last_route || '--'}
                          </TableCell>
                          <TableCell className="text-right font-mono text-[13px] tabular-nums">
                            {formatCompactNumber(row.count_users)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground text-center py-6">
                  No churn patterns detected yet
                </p>
              )}
            </CardContent>
          </Card>
        </>
      ) : (
        <PanelMessage
          title="No cohorts yet"
          message="Retention cohorts will appear once users have multiple days of activity."
        />
      )}
    </div>
  );
}
