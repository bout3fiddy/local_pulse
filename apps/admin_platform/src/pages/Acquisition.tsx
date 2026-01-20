import { useMemo, useState } from 'react';
import LineChart from '@/components/LineChart';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { fetchAcquisition } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatDayLabel, formatFullDate } from '@/utils/date';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentRatio } from '@/utils/format';

export default function AcquisitionPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const acquisitionState = useAsyncResource(() => fetchAcquisition(range), [range, sync.syncKey]);

  const series = useMemo(() => acquisitionState.data?.series ?? [], [acquisitionState.data]);
  const topChannels = useMemo(
    () => acquisitionState.data?.top_channels ?? [],
    [acquisitionState.data]
  );
  const geoDevice = useMemo(
    () => acquisitionState.data?.geo_device ?? [],
    [acquisitionState.data]
  );

  const sessionPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.sessions ?? 0,
      })),
    [series]
  );
  const engagementPoints = useMemo(
    () =>
      series.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.sessions ? (point.engaged_sessions ?? 0) / point.sessions : 0,
      })),
    [series]
  );

  const latest = useMemo(() => {
    return series.length ? series[series.length - 1] : null;
  }, [series]);
  const latestDay = useMemo(() => {
    return series.length ? formatFullDate(series[series.length - 1].day) : 'No data';
  }, [series]);
  const latestEngagementRate = useMemo(() => {
    if (!latest || !latest.sessions) return 0;
    return (latest.engaged_sessions ?? 0) / latest.sessions;
  }, [latest]);
  const avgSessionMinutes = useMemo(() => {
    const duration = latest?.avg_session_duration ?? 0;
    return duration / 60;
  }, [latest]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Acquisition"
        subtitle="Track channel performance and engagement quality from GA4."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
              label="Window"
              value={range}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={setRange}
            />
          </>
        }
      />

      {acquisitionState.loading ? (
        <LoadingBlock />
      ) : acquisitionState.error ? (
        <PanelMessage
          title="Acquisition unavailable"
          message={formatError(acquisitionState.error)}
          tone="warn"
        />
      ) : series.length ? (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-4">
            <MetricCard
              label="Sessions"
              value={formatCompactNumber(latest?.sessions ?? 0)}
              meta={latestDay}
              tone="blue"
            />
            <MetricCard
              label="Active Users"
              value={formatCompactNumber(latest?.active_users ?? 0)}
              meta="Latest day"
              tone="primary"
            />
            <MetricCard
              label="New Users"
              value={formatCompactNumber(latest?.new_users ?? 0)}
              meta="Latest day"
              tone="green"
            />
            <MetricCard
              label="Engagement Rate"
              value={formatPercentRatio(latestEngagementRate)}
              meta="Latest day"
              tone="cyan"
            />
            <MetricCard
              label="Avg Session"
              value={`${avgSessionMinutes.toFixed(1)} min`}
              meta="Latest day"
              tone="blue"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Sessions by Day</CardTitle>
                <CardDescription>Rolling {range} days</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={sessionPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Engagement Rate</CardTitle>
                <CardDescription>Engaged sessions / sessions</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={engagementPoints} tone="green" />
              </CardContent>
            </Card>
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Top Channels</CardTitle>
                <CardDescription>Latest day</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Source</TableHead>
                      <TableHead>Medium</TableHead>
                      <TableHead>Campaign</TableHead>
                      <TableHead className="text-right">Sessions</TableHead>
                      <TableHead className="text-right">Engagement</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {topChannels.map((row, index) => (
                      <TableRow key={`${row.source}-${row.medium}-${row.campaign}-${index}`}>
                        <TableCell className="font-mono text-xs">{row.source}</TableCell>
                        <TableCell>{row.medium}</TableCell>
                        <TableCell>{row.campaign}</TableCell>
                        <TableCell className="text-right font-mono">{formatCompactNumber(row.sessions)}</TableCell>
                        <TableCell className="text-right font-mono">
                          {formatPercentRatio(
                            row.sessions ? row.engaged_sessions / row.sessions : 0
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Geo + Device</CardTitle>
                <CardDescription>Latest day</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Country</TableHead>
                      <TableHead>Region</TableHead>
                      <TableHead>Device</TableHead>
                      <TableHead className="text-right">Sessions</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {geoDevice.map((row, index) => (
                      <TableRow key={`${row.country}-${row.region}-${row.device_category}-${index}`}>
                        <TableCell className="font-mono text-xs">{row.country}</TableCell>
                        <TableCell>{row.region}</TableCell>
                        <TableCell>{row.device_category}</TableCell>
                        <TableCell className="text-right font-mono">{formatCompactNumber(row.sessions)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <PanelMessage title="No GA4 data yet" message="Run sync to populate acquisition metrics." />
      )}
    </div>
  );
}
