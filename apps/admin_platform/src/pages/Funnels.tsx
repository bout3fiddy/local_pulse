import { createMemo, createResource, createSignal, Show } from 'solid-js';
import FunnelCard from '@/components/FunnelCard';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import RangeSelector from '@/components/RangeSelector';
import LoadingBlock from '@/components/LoadingBlock';
import { fetchFunnels } from '@/lib/analytics';
import { formatError } from '@/utils/errors';
import { formatCompactNumber, formatPercentValue } from '@/utils/format';

const RANGE_OPTIONS = [
  { label: '7D', value: 7 },
  { label: '30D', value: 30 },
  { label: '90D', value: 90 },
];

export default function FunnelsPage() {
  const [range, setRange] = createSignal(30);
  const [funnels] = createResource(range, fetchFunnels);

  const searchFunnel = createMemo(() => funnels()?.search_view_like ?? null);
  const uploadFunnel = createMemo(() => funnels()?.upload ?? null);

  const searchConversion = createMemo(() => {
    const funnel = searchFunnel();
    if (!funnel || !funnel.searched) return 0;
    return (funnel.liked / funnel.searched) * 100;
  });

  const uploadConversion = createMemo(() => {
    const funnel = uploadFunnel();
    if (!funnel || !funnel.started) return 0;
    return (funnel.completed / funnel.started) * 100;
  });

  return (
    <div class="admin-grid">
      <PageHeader
        title="Funnels"
        subtitle="Step-by-step drop-off for the key product journeys."
        actions={
          <RangeSelector
            label="Window"
            value={range()}
            options={RANGE_OPTIONS}
            onChange={(value) => setRange(value)}
          />
        }
      />

      <Show when={!funnels.loading} fallback={<LoadingBlock />}>
        <Show
          when={!funnels.error}
          fallback={
            <PanelMessage
              title="Funnels unavailable"
              message={formatError(funnels.error)}
              tone="warn"
            />
          }
        >
          <Show
            when={funnels()}
            fallback={
              <PanelMessage
                title="No funnel data yet"
                message="Funnels will populate once searches, views, likes, and uploads are recorded."
              />
            }
          >
            <>
              <div class="admin-kpi-grid">
                <MetricCard
                  label="Search -> Like"
                  value={formatPercentValue(searchConversion())}
                  meta="Overall conversion"
                />
                <MetricCard
                  label="Upload Completion"
                  value={formatPercentValue(uploadConversion())}
                  meta="Started -> completed"
                />
                <MetricCard
                  label="Searches"
                  value={formatCompactNumber(searchFunnel()?.searched ?? 0)}
                  meta={`Total ${range()} days`}
                />
                <MetricCard
                  label="Uploads Started"
                  value={formatCompactNumber(uploadFunnel()?.started ?? 0)}
                  meta={`Total ${range()} days`}
                />
              </div>

              <div class="admin-panel-grid">
                <FunnelCard
                  title="Search -> View -> Like"
                  steps={[
                    {
                      label: 'Searches',
                      value: searchFunnel()?.searched ?? 0,
                    },
                    {
                      label: 'Views',
                      value: searchFunnel()?.viewed ?? 0,
                      rate: formatPercentValue(
                        searchFunnel()?.searched
                          ? (searchFunnel()?.viewed ?? 0) / (searchFunnel()?.searched ?? 1) * 100
                          : 0
                      ),
                    },
                    {
                      label: 'Likes',
                      value: searchFunnel()?.liked ?? 0,
                      rate: formatPercentValue(
                        searchFunnel()?.viewed
                          ? (searchFunnel()?.liked ?? 0) / (searchFunnel()?.viewed ?? 1) * 100
                          : 0
                      ),
                    },
                  ]}
                />
                <FunnelCard
                  title="Upload -> Completed"
                  steps={[
                    {
                      label: 'Uploads Started',
                      value: uploadFunnel()?.started ?? 0,
                    },
                    {
                      label: 'Uploads Completed',
                      value: uploadFunnel()?.completed ?? 0,
                      rate: formatPercentValue(
                        uploadFunnel()?.started
                          ? (uploadFunnel()?.completed ?? 0) / (uploadFunnel()?.started ?? 1) * 100
                          : 0
                      ),
                    },
                  ]}
                />
              </div>
            </>
          </Show>
        </Show>
      </Show>
    </div>
  );
}
