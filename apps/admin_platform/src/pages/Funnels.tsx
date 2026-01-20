import { useMemo, useState } from 'react';
import FunnelCard from '@/components/FunnelCard';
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
        subtitle="Step-by-step drop-off for the key product journeys."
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
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-4">
            <MetricCard
              label="Search -> Like"
              value={formatPercentValue(searchConversion)}
              meta="Overall conversion"
              tone="primary"
            />
            <MetricCard
              label="Upload Completion"
              value={formatPercentValue(uploadConversion)}
              meta="Started -> completed"
              tone="green"
            />
            <MetricCard
              label="Searches"
              value={formatCompactNumber(searchFunnel?.searched ?? 0)}
              meta={`Total ${range} days`}
              tone="blue"
            />
            <MetricCard
              label="Uploads Started"
              value={formatCompactNumber(uploadFunnel?.started ?? 0)}
              meta={`Total ${range} days`}
              tone="cyan"
            />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <FunnelCard
              title="Search -> View -> Like"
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
              title="Upload -> Completed"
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
