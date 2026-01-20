import { useMemo, useState } from 'react';
import InfoSection from '@/components/InfoSection';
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
  const useMockData = useMemo(() => {
    return import.meta.env.DEV && !acquisitionState.loading && !acquisitionState.error && !series.length;
  }, [acquisitionState.error, acquisitionState.loading, series.length]);
  const mockData = useMemo(
    () => (useMockData ? buildMockAcquisition(range) : null),
    [useMockData, range]
  );
  const displaySeries = useMemo(() => mockData?.series ?? series, [mockData, series]);
  const displayTopChannels = useMemo(
    () => mockData?.top_channels ?? topChannels,
    [mockData, topChannels]
  );
  const displayGeoDevice = useMemo(
    () => mockData?.geo_device ?? geoDevice,
    [mockData, geoDevice]
  );
  const hasData = displaySeries.length > 0;
  const showCampaigns = useMemo(() => {
    return displayTopChannels.some((row) => {
      const campaign = (row.campaign ?? '').trim().toLowerCase();
      return campaign && campaign !== '(not set)' && campaign !== '(not provided)';
    });
  }, [displayTopChannels]);

  const sessionPoints = useMemo(
    () =>
      displaySeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.sessions ?? 0,
      })),
    [displaySeries]
  );
  const engagementPoints = useMemo(
    () =>
      displaySeries.map((point) => ({
        label: formatDayLabel(point.day),
        value: point.sessions ? (point.engaged_sessions ?? 0) / point.sessions : 0,
      })),
    [displaySeries]
  );

  const latest = useMemo(() => {
    return displaySeries.length ? displaySeries[displaySeries.length - 1] : null;
  }, [displaySeries]);
  const latestDay = useMemo(() => {
    return displaySeries.length ? formatFullDate(displaySeries[displaySeries.length - 1].day) : 'No data';
  }, [displaySeries]);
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
        subtitle="Where do your users come from? Track traffic sources, geographic distribution, and channel performance from Google Analytics."
        actions={
          <>
            <SyncStatus />
            <RangeSelector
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
      ) : hasData ? (
        <>
          {useMockData ? (
            <PanelMessage
              title="Previewing GA4 mock data"
              message="Local dev fallback to illustrate the GA4 acquisition layout until real data arrives."
            />
          ) : null}
          <InfoSection title="Acquisition Metrics">
            <strong>Sessions</strong> count visits (one user can have multiple). <strong>New Users</strong> are first-time visitors. <strong>Engagement Rate</strong> shows what percentage of sessions were "engaged" (spent 10+ seconds, had 2+ page views, or converted). Higher engagement = better traffic quality.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-5 gap-4">
            <MetricCard
              label="Sessions"
              value={formatCompactNumber(latest?.sessions ?? 0)}
              meta="Total visits"
              tone="blue"
            />
            <MetricCard
              label="Active Users"
              value={formatCompactNumber(latest?.active_users ?? 0)}
              meta="Unique visitors"
              tone="primary"
            />
            <MetricCard
              label="New Users"
              value={formatCompactNumber(latest?.new_users ?? 0)}
              meta="First-time visitors"
              tone="green"
            />
            <MetricCard
              label="Engagement Rate"
              value={formatPercentRatio(latestEngagementRate)}
              meta="Quality traffic %"
              tone="cyan"
            />
            <MetricCard
              label="Avg Session"
              value={`${avgSessionMinutes.toFixed(1)} min`}
              meta="Time per visit"
              tone="blue"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Sessions by Day</CardTitle>
                <CardDescription>Total visits over time. Spikes may correlate with marketing campaigns or viral content.</CardDescription>
              </CardHeader>
              <CardContent>
                <LineChart points={sessionPoints} tone="blue" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Engagement Rate</CardTitle>
                <CardDescription>Percentage of sessions with meaningful interaction. Low rates from a channel suggest poor targeting or mismatched expectations.</CardDescription>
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
                <CardDescription>Where traffic comes from. Source is the origin (google, facebook), medium is the type (organic, paid, referral). Compare engagement rates to find your best channels.</CardDescription>
              </CardHeader>
              <CardContent>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Source</TableHead>
                      <TableHead>Medium</TableHead>
                      {showCampaigns ? <TableHead>Campaign</TableHead> : null}
                      <TableHead className="text-right">Sessions</TableHead>
                      <TableHead className="text-right">Engagement</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {displayTopChannels.map((row, index) => (
                      <TableRow key={`${row.source}-${row.medium}-${index}`}>
                        <TableCell className="font-mono text-xs">{row.source}</TableCell>
                        <TableCell>{row.medium}</TableCell>
                        {showCampaigns ? <TableCell>{row.campaign}</TableCell> : null}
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
                <CardDescription>Geographic and device breakdown of your traffic. Use this to prioritize localization, mobile optimization, or regional marketing.</CardDescription>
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
                    {displayGeoDevice.map((row, index) => (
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

function buildMockAcquisition(range: number) {
  const today = new Date();
  const series = Array.from({ length: range }, (_, idx) => {
    const dayIndex = range - 1 - idx;
    const date = new Date(today);
    date.setDate(today.getDate() - dayIndex);
    const wave = Math.sin(idx / 4);
    const season = Math.cos(idx / 6);
    const sessions = Math.max(12, Math.round(140 + wave * 55 + season * 30));
    const activeUsers = Math.max(5, Math.round(sessions * 0.72));
    const newUsers = Math.max(2, Math.round(activeUsers * (0.35 + (idx % 5) * 0.04)));
    const engagedSessions = Math.max(3, Math.round(sessions * (0.58 + wave * 0.08)));
    const avgSessionDuration = Math.round(90 + (idx % 7) * 11 + season * 6);
    return {
      day: date.toISOString().slice(0, 10),
      sessions,
      active_users: activeUsers,
      new_users: newUsers,
      engaged_sessions: Math.min(engagedSessions, sessions),
      avg_session_duration: avgSessionDuration,
    };
  });

  const top_channels = [
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      source: 'google',
      medium: 'organic',
      campaign: '',
      sessions: 420,
      active_users: 310,
      new_users: 130,
      engaged_sessions: 255,
      avg_session_duration: 122,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      source: 'instagram',
      medium: 'paid',
      campaign: '',
      sessions: 210,
      active_users: 165,
      new_users: 84,
      engaged_sessions: 140,
      avg_session_duration: 98,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      source: 'newsletter',
      medium: 'email',
      campaign: '',
      sessions: 165,
      active_users: 120,
      new_users: 28,
      engaged_sessions: 95,
      avg_session_duration: 154,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      source: 'direct',
      medium: '(none)',
      campaign: '',
      sessions: 120,
      active_users: 98,
      new_users: 22,
      engaged_sessions: 70,
      avg_session_duration: 110,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      source: 'partner',
      medium: 'referral',
      campaign: '',
      sessions: 92,
      active_users: 66,
      new_users: 18,
      engaged_sessions: 55,
      avg_session_duration: 88,
    },
  ];

  const geo_device = [
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      country: 'Netherlands',
      region: 'North Holland',
      device_category: 'mobile',
      sessions: 320,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      country: 'Netherlands',
      region: 'South Holland',
      device_category: 'desktop',
      sessions: 210,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      country: 'Belgium',
      region: 'Flanders',
      device_category: 'mobile',
      sessions: 140,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      country: 'Germany',
      region: 'North Rhine-Westphalia',
      device_category: 'tablet',
      sessions: 75,
    },
    {
      day: series[series.length - 1]?.day ?? today.toISOString().slice(0, 10),
      country: 'United Kingdom',
      region: 'Greater London',
      device_category: 'desktop',
      sessions: 60,
    },
  ];

  return { series, top_channels, geo_device };
}
