import { useMemo, useState } from 'react';
import FunnelCard from '@/components/FunnelCard';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import SyncStatus from '@/components/SyncStatus';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchFunnels } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { useAnalyticsSync } from '@/stores/analyticsSync';
import { DASHBOARD_RANGE_OPTIONS } from '@/constants/ranges';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentValue } from '@/utils/format';

export default function FunnelsPage() {
  const [range, setRange] = useState(30);
  const sync = useAnalyticsSync();
  const funnelsState = useAsyncResource(() => fetchFunnels(range), [range, sync.syncKey]);

  const searchFunnel = funnelsState.data?.search_view_like ?? null;
  const uploadFunnel = funnelsState.data?.upload ?? null;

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
            <RangeSelector
              value={range}
              options={DASHBOARD_RANGE_OPTIONS}
              onChange={setRange}
            />
          </>
        }
      />

      {funnelsState.loading ? (
        <LoadingBlock />
      ) : funnelsState.error ? (
        <PanelMessage
          title="Funnels unavailable"
          message={formatError(funnelsState.error)}
          tone="warn"
        />
      ) : !funnelsState.data ? (
        <PanelMessage
          title="No funnel data yet"
          message="Funnels will populate once searches, views, likes, and uploads are recorded."
        />
      ) : (
        <>
          <InfoSection title="Understanding Funnels">
            Funnels show the percentage of users completing each step in a journey. Big drop-offs between steps indicate friction points. The <strong>Search funnel</strong> tracks discovery-to-engagement. The <strong>Upload funnel</strong> measures content creation completion.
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
      )}
    </div>
  );
}
