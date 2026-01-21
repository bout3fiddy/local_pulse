import { useMemo } from 'react';
import DataBoundary from '@/components/DataBoundary';
import FunnelCard from '@/components/FunnelCard';
import InfoSection from '@/components/InfoSection';
import LoadingBlock from '@/components/LoadingBlock';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import TrafficOriginMap from '@/components/TrafficOriginMap';
import { fetchAcquisition, fetchFunnels } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useDashboardRange } from '@/lib/useDashboardRange';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { formatCompactNumber, formatPercentValue } from '@/utils/format';

const MAX_ORIGIN_ROWS = 12;

export default function FunnelsPage() {
  const { range, setRange, rangeOptions } = useDashboardRange();
  const sync = useAnalyticsSync();
  const funnelsState = useAsyncResource(() => fetchFunnels(range), [range, sync.syncKey]);
  const acquisitionState = useAsyncResource(() => fetchAcquisition(range), [range, sync.syncKey]);

  const searchFunnel = funnelsState.data?.search_view_like ?? null;
  const uploadFunnel = funnelsState.data?.upload ?? null;
  const geoRows = useMemo(() => acquisitionState.data?.geo_device ?? [], [acquisitionState.data]);
  const latestOriginDay = acquisitionState.data?.latest_day ?? null;

  const trafficOrigins = useMemo(() => {
    const byCountry = new Map<
      string,
      { country: string; region: string | null; sessions: number; regionSessions: number }
    >();
    geoRows.forEach((row) => {
      const country = row.country || 'Unknown';
      const region = row.region ?? null;
      const sessions = row.sessions ?? 0;
      const existing = byCountry.get(country);
      if (existing) {
        const nextSessions = existing.sessions + sessions;
        const hasStrongerRegion = region && sessions >= existing.regionSessions;
        byCountry.set(country, {
          country,
          region: hasStrongerRegion ? region : existing.region,
          sessions: nextSessions,
          regionSessions: hasStrongerRegion ? sessions : existing.regionSessions,
        });
      } else {
        byCountry.set(country, {
          country,
          region,
          sessions,
          regionSessions: sessions,
        });
      }
    });
    return Array.from(byCountry.values())
      .map(({ regionSessions, ...rest }) => rest)
      .sort((a, b) => b.sessions - a.sessions)
      .slice(0, MAX_ORIGIN_ROWS);
  }, [geoRows]);

  const searchConversion = useMemo(() => {
    if (!searchFunnel || !searchFunnel.searched) return 0;
    return (searchFunnel.liked / searchFunnel.searched) * 100;
  }, [searchFunnel]);

  const uploadConversion = useMemo(() => {
    if (!uploadFunnel || !uploadFunnel.started) return 0;
    return (uploadFunnel.completed / uploadFunnel.started) * 100;
  }, [uploadFunnel]);

  const searchViewRate = searchFunnel?.searched
    ? ((searchFunnel.viewed ?? 0) / (searchFunnel.searched ?? 1)) * 100
    : 0;
  const viewLikeRate = searchFunnel?.viewed
    ? ((searchFunnel.liked ?? 0) / (searchFunnel.viewed ?? 1)) * 100
    : 0;
  const uploadCompleteRate = uploadFunnel?.started
    ? ((uploadFunnel.completed ?? 0) / (uploadFunnel.started ?? 1)) * 100
    : 0;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Funnels"
        subtitle="Track how users progress through key journeys. Each step shows where users drop off, helping identify friction points."
        actions={
          <>
            <SyncStatus />
            <RangeSelector value={range} options={rangeOptions} onChange={setRange} />
          </>
        }
      />

      <DataBoundary
        state={funnelsState}
        errorTitle="Funnels unavailable"
        errorTone="warn"
        empty={!funnelsState.data}
        emptyTitle="No funnel data yet"
        emptyMessage="Funnels will populate once searches, views, likes, and uploads are recorded."
      >
        <>
          <InfoSection title="Understanding Funnels">
            Funnels show the percentage of users completing each step in a journey. Big drop-offs between steps indicate friction points. The <strong>Search funnel</strong> tracks discovery-to-engagement. The <strong>Upload funnel</strong> measures content creation completion. Pair this with the traffic map to see which regions drive the most funnel entries.
          </InfoSection>

          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Search to Like"
              value={formatPercentValue(searchConversion)}
              meta="End-to-end conversion"
              tone="primary"
            />
            <MetricCard
              label="Upload Completion"
              value={formatPercentValue(uploadConversion)}
              meta="Started to finished"
              tone="green"
            />
            <MetricCard
              label="Searches"
              value={formatCompactNumber(searchFunnel?.searched ?? 0)}
              meta="Funnel entries"
              tone="blue"
            />
            <MetricCard
              label="Uploads Started"
              value={formatCompactNumber(uploadFunnel?.started ?? 0)}
              meta="Creation attempts"
              tone="cyan"
            />
          </div>

          <DataBoundary
            state={acquisitionState}
            loading={<LoadingBlock />}
            errorTitle="Traffic origins unavailable"
            errorTone="warn"
            empty={!trafficOrigins.length}
            emptyTitle="No location data yet"
            emptyMessage="GA4 location data will appear after acquisition syncs."
          >
            <TrafficOriginMap
              locations={trafficOrigins}
              latestDay={latestOriginDay}
              description="Approximate locations where funnel traffic originates."
            />
          </DataBoundary>

          <div className="grid gap-4 md:grid-cols-2">
            <FunnelCard
              title="Search to View to Like"
              description="The content discovery journey: from searching, to viewing results, to expressing approval. Low view rates suggest poor search relevance. Low like rates suggest content quality issues."
              steps={[
                {
                  label: 'Searches',
                  value: searchFunnel?.searched ?? 0,
                },
                {
                  label: 'Views',
                  value: searchFunnel?.viewed ?? 0,
                  rate: formatPercentValue(searchViewRate),
                },
                {
                  label: 'Likes',
                  value: searchFunnel?.liked ?? 0,
                  rate: formatPercentValue(viewLikeRate),
                },
              ]}
            />
            <FunnelCard
              title="Upload Completion"
              description="Content creation flow: from starting an upload to successfully publishing. High abandonment may indicate UX issues, slow uploads, or confusing forms."
              steps={[
                {
                  label: 'Uploads Started',
                  value: uploadFunnel?.started ?? 0,
                },
                {
                  label: 'Uploads Completed',
                  value: uploadFunnel?.completed ?? 0,
                  rate: formatPercentValue(uploadCompleteRate),
                },
              ]}
            />
          </div>
        </>
      </DataBoundary>
    </div>
  );
}
