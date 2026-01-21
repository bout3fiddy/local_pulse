import { useMemo, useState } from 'react';
import DataBoundary from '@/components/DataBoundary';
import InfoSection from '@/components/InfoSection';
import MetricCard from '@/components/MetricCard';
import PageHeader from '@/components/PageHeader';
import PanelMessage from '@/components/PanelMessage';
import UsageBar from '@/components/UsageBar';
import { Button } from '@/components/ui/button';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table';
import { fetchDatabaseSummary } from '@/lib/analytics';
import { useAsyncResource } from '@/lib/useAsyncResource';
import { formatDateTime } from '@/utils/date';
import { formatCompactNumber, formatNumber, formatPercentRatio } from '@/utils/format';

const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB', 'PB'];

function formatBytes(value?: number | null): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return '--';
  }
  if (value === 0) return '0 B';
  let unitIndex = 0;
  let current = value;
  while (current >= 1024 && unitIndex < BYTE_UNITS.length - 1) {
    current /= 1024;
    unitIndex += 1;
  }
  const digits = current >= 10 || unitIndex === 0 ? 0 : 1;
  return `${current.toFixed(digits)} ${BYTE_UNITS[unitIndex]}`;
}

function usageTone(percent?: number | null): 'default' | 'warn' | 'critical' {
  if (percent === null || percent === undefined) return 'default';
  if (percent >= 0.9) return 'critical';
  if (percent >= 0.8) return 'warn';
  return 'default';
}

export default function DatabasePage() {
  const [refreshKey, setRefreshKey] = useState(0);
  const dataState = useAsyncResource(
    () => fetchDatabaseSummary(refreshKey > 0),
    [refreshKey]
  );

  const data = dataState.data;
  const database = data?.database;
  const limits = data?.limits;
  const categories = data?.categories ?? [];
  const largestTables = data?.largest_tables ?? [];
  const emptyTables = data?.empty_tables ?? [];
  const buckets = data?.storage_buckets ?? [];

  const storageTotal = useMemo(
    () => buckets.reduce((sum, bucket) => sum + (bucket.size_bytes ?? 0), 0),
    [buckets]
  );

  const diskUsageBytes = useMemo(() => {
    if (!database) return null;
    if (database.disk_usage_bytes !== null && database.disk_usage_bytes !== undefined) {
      return database.disk_usage_bytes;
    }
    return (database.size_bytes ?? 0) + (database.wal_size_bytes ?? 0);
  }, [database]);

  const dbLimitBytes = limits?.database_limit_bytes ?? null;
  const storageLimitBytes = limits?.storage_limit_bytes ?? null;
  const dbUsageRatio = dbLimitBytes ? (diskUsageBytes ?? 0) / dbLimitBytes : null;
  const storageUsageRatio = storageLimitBytes ? storageTotal / storageLimitBytes : null;

  const warnMessages = useMemo(() => {
    const alerts: { tone: 'warn' | 'error'; message: string }[] = [];
    if (dbUsageRatio !== null && dbUsageRatio >= 0.9) {
      alerts.push({ tone: 'error', message: 'Database disk usage is above 90% of plan limits.' });
    } else if (dbUsageRatio !== null && dbUsageRatio >= 0.8) {
      alerts.push({ tone: 'warn', message: 'Database disk usage is above 80% of plan limits.' });
    }

    if (storageUsageRatio !== null && storageUsageRatio >= 0.9) {
      alerts.push({ tone: 'error', message: 'Storage usage is above 90% of plan limits.' });
    } else if (storageUsageRatio !== null && storageUsageRatio >= 0.8) {
      alerts.push({ tone: 'warn', message: 'Storage usage is above 80% of plan limits.' });
    }
    return alerts;
  }, [dbUsageRatio, storageUsageRatio]);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Database"
        subtitle={
          data?.generated_at
            ? `Supabase metadata snapshot · Last refreshed ${formatDateTime(data.generated_at)}`
            : 'Supabase metadata snapshot of tables, buckets, and limits.'
        }
        actions={
          <Button
            variant="outline"
            size="sm"
            type="button"
            onClick={() => setRefreshKey((value) => value + 1)}
          >
            Refresh
          </Button>
        }
      />

      <DataBoundary
        state={dataState}
        errorTitle="Database metrics unavailable"
        errorTone="warn"
        empty={!dataState.data}
        emptyTitle="No database stats yet"
        emptyMessage="Connect Supabase to surface database usage details."
      >
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="flex flex-col gap-6 min-w-0">
            <InfoSection title="Monitoring">
              Row counts are estimates based on PostgreSQL statistics. Storage usage is derived
              from Supabase Storage metadata.
            </InfoSection>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <MetricCard
                label="DB Size"
                value={formatBytes(database?.size_bytes)}
                meta="Data + indexes"
                tone="primary"
              />
              <MetricCard
                label="WAL Size"
                value={formatBytes(database?.wal_size_bytes)}
                meta="Write-ahead logs"
                tone="blue"
              />
              <MetricCard
                label="Storage"
                value={formatBytes(storageTotal)}
                meta="Supabase buckets"
                tone="cyan"
              />
              <MetricCard
                label="Tables"
                value={formatNumber(database?.table_count ?? 0)}
                meta="Tracked relations"
                tone="green"
              />
            </div>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Category breakdown</CardTitle>
                  <CardDescription>Grouped by schema and table prefix.</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {categories.length ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Category</TableHead>
                        <TableHead>Tables</TableHead>
                        <TableHead>Rows (est.)</TableHead>
                        <TableHead className="text-right">Size</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {categories.map((category) => (
                        <TableRow key={category.name}>
                          <TableCell className="font-medium">{category.name}</TableCell>
                          <TableCell>{formatNumber(category.table_count)}</TableCell>
                          <TableCell>{formatCompactNumber(category.row_estimate)}</TableCell>
                          <TableCell className="text-right font-mono">
                            {formatBytes(category.size_bytes)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <PanelMessage
                    title="No categories yet"
                    message="Database categories will appear once tables are detected."
                  />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Largest tables</CardTitle>
                  <CardDescription>Top tables by total size.</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {largestTables.length ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Schema</TableHead>
                        <TableHead>Table</TableHead>
                        <TableHead>Rows (est.)</TableHead>
                        <TableHead className="text-right">Size</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {largestTables.map((table) => (
                        <TableRow key={`${table.schema}.${table.table}`}>
                          <TableCell>{table.schema}</TableCell>
                          <TableCell className="font-medium">{table.table}</TableCell>
                          <TableCell>{formatCompactNumber(table.row_estimate)}</TableCell>
                          <TableCell className="text-right font-mono">
                            {formatBytes(table.size_bytes)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <PanelMessage
                    title="No table stats yet"
                    message="Largest table metrics will populate once stats are collected."
                  />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Empty tables</CardTitle>
                  <CardDescription>Tables with zero estimated rows.</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {emptyTables.length ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Schema</TableHead>
                        <TableHead>Table</TableHead>
                        <TableHead className="text-right">Size</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {emptyTables.map((table) => (
                        <TableRow key={`${table.schema}.${table.table}`}>
                          <TableCell>{table.schema}</TableCell>
                          <TableCell className="font-medium">{table.table}</TableCell>
                          <TableCell className="text-right font-mono">
                            {formatBytes(table.size_bytes)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <PanelMessage
                    title="No empty tables"
                    message="Every tracked table contains data."
                  />
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Storage buckets</CardTitle>
                  <CardDescription>Size and object counts per bucket.</CardDescription>
                </div>
              </CardHeader>
              <CardContent>
                {buckets.length ? (
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead>Bucket</TableHead>
                        <TableHead>Objects</TableHead>
                        <TableHead className="text-right">Size</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {buckets.map((bucket) => (
                        <TableRow key={bucket.bucket_id}>
                          <TableCell className="font-medium">{bucket.bucket_id}</TableCell>
                          <TableCell>{formatNumber(bucket.object_count)}</TableCell>
                          <TableCell className="text-right font-mono">
                            {formatBytes(bucket.size_bytes)}
                          </TableCell>
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                ) : (
                  <PanelMessage
                    title="No storage buckets detected"
                    message="Storage usage will appear once buckets have objects."
                  />
                )}
              </CardContent>
            </Card>
          </div>

          <aside className="flex flex-col gap-4">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Limits</CardTitle>
                  <CardDescription>
                    Plan: {limits?.plan ? limits.plan.toUpperCase() : 'Unknown'} · Source:{' '}
                    {limits?.source ?? 'default'}
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="flex flex-col gap-5">
                <UsageBar
                  label="DB disk usage"
                  valueLabel={formatBytes(diskUsageBytes)}
                  limitLabel={dbLimitBytes ? formatBytes(dbLimitBytes) : undefined}
                  percent={dbUsageRatio}
                  tone={usageTone(dbUsageRatio)}
                />
                <UsageBar
                  label="Storage usage"
                  valueLabel={formatBytes(storageTotal)}
                  limitLabel={storageLimitBytes ? formatBytes(storageLimitBytes) : undefined}
                  percent={storageUsageRatio}
                  tone={usageTone(storageUsageRatio)}
                />
                <div className="rounded-lg border border-border/50 bg-muted/20 p-3 text-xs text-muted-foreground">
                  <div className="flex items-center justify-between">
                    <span>DB usage %</span>
                    <span className="font-mono text-foreground">
                      {dbUsageRatio === null ? '--' : formatPercentRatio(dbUsageRatio)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between mt-2">
                    <span>Storage usage %</span>
                    <span className="font-mono text-foreground">
                      {storageUsageRatio === null ? '--' : formatPercentRatio(storageUsageRatio)}
                    </span>
                  </div>
                </div>
              </CardContent>
            </Card>

            {warnMessages.map((alert, index) => (
              <PanelMessage
                key={`${alert.message}-${index}`}
                title={alert.tone === 'error' ? 'Urgent' : 'Warning'}
                message={alert.message}
                tone={alert.tone === 'error' ? 'error' : 'warn'}
              />
            ))}
          </aside>
        </div>
      </DataBoundary>
    </div>
  );
}
