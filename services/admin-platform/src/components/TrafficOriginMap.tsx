import { useMemo } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { WORLD_MAP_VIEWBOX, getCountryCoordinate } from '@/constants/geo';
import { formatCompactNumber, formatPercentRatio } from '@/utils/format';
import { formatFullDate } from '@/utils/date';

const MARKER_MIN_SIZE = 4;
const MARKER_MAX_SIZE = 14;
const TOP_ORIGINS_LIMIT = 8;

export interface TrafficOrigin {
  country: string;
  region?: string | null;
  sessions: number;
}

interface TrafficOriginMapProps {
  title?: string;
  description?: string;
  latestDay?: string | null;
  locations: TrafficOrigin[];
}

function getMarkerSize(value: number, max: number): number {
  if (max <= 0) return MARKER_MIN_SIZE;
  const ratio = Math.min(1, value / max);
  return MARKER_MIN_SIZE + ratio * (MARKER_MAX_SIZE - MARKER_MIN_SIZE);
}

export default function TrafficOriginMap({
  title = 'Traffic Origins',
  description = 'Approximate locations of engaged sessions based on GA4 geo signals.',
  latestDay,
  locations,
}: TrafficOriginMapProps) {
  const ranked = useMemo(() => {
    return [...locations].sort((a, b) => b.sessions - a.sessions);
  }, [locations]);

  const topLocations = useMemo(() => ranked.slice(0, TOP_ORIGINS_LIMIT), [ranked]);
  const totalSessions = useMemo(
    () => ranked.reduce((sum, row) => sum + row.sessions, 0),
    [ranked]
  );
  const maxSessions = useMemo(
    () => (ranked.length ? ranked[0].sessions : 0),
    [ranked]
  );

  const markers = useMemo(() => {
    return topLocations
      .map((location) => {
        const coordinate = getCountryCoordinate(location.country);
        return coordinate
          ? {
              ...location,
              coordinate,
            }
          : null;
      })
      .filter(Boolean);
  }, [topLocations]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="relative overflow-hidden rounded-xl border border-border bg-muted/20">
            <svg
              viewBox={`0 0 ${WORLD_MAP_VIEWBOX.width} ${WORLD_MAP_VIEWBOX.height}`}
              className="h-[240px] w-full"
              role="img"
              aria-label="World map with traffic origin markers"
            >
              <rect width="100%" height="100%" rx="24" fill="hsl(var(--background))" />
              <g fill="hsl(var(--muted))" opacity="0.55">
                <ellipse cx="200" cy="190" rx="150" ry="90" />
                <ellipse cx="260" cy="330" rx="120" ry="150" />
                <ellipse cx="520" cy="190" rx="90" ry="70" />
                <ellipse cx="585" cy="310" rx="125" ry="165" />
                <ellipse cx="760" cy="200" rx="180" ry="100" />
                <ellipse cx="860" cy="380" rx="150" ry="90" />
              </g>
              <g fill="none" stroke="hsl(var(--border))" opacity="0.4">
                <rect x="24" y="24" width="952" height="472" rx="20" />
              </g>
              <g>
                {markers.map((marker) => {
                  if (!marker) return null;
                  const size = getMarkerSize(marker.sessions, maxSessions);
                  return (
                    <Tooltip key={`${marker.country}-${marker.region ?? 'all'}`}>
                      <TooltipTrigger asChild>
                        <circle
                          cx={marker.coordinate.x}
                          cy={marker.coordinate.y}
                          r={size}
                          fill="hsl(var(--chart-1))"
                          opacity={0.9}
                          tabIndex={0}
                          aria-label={`${marker.country} ${formatCompactNumber(marker.sessions)} sessions`}
                        />
                      </TooltipTrigger>
                      <TooltipContent>
                        <div className="text-xs">
                          <div className="font-medium">{marker.country}</div>
                          {marker.region ? (
                            <div className="text-muted-foreground">{marker.region}</div>
                          ) : null}
                          <div className="font-mono">{formatCompactNumber(marker.sessions)} sessions</div>
                        </div>
                      </TooltipContent>
                    </Tooltip>
                  );
                })}
              </g>
            </svg>
            <div className="absolute bottom-3 left-3 flex flex-wrap gap-2">
              {latestDay ? (
                <Badge variant="secondary" className="text-[10px]">
                  Latest day: {formatFullDate(latestDay)}
                </Badge>
              ) : null}
              <Badge variant="secondary" className="text-[10px]">
                {formatCompactNumber(totalSessions)} sessions
              </Badge>
            </div>
          </div>

          <div className="space-y-3">
            {topLocations.length ? (
              topLocations.map((location, index) => {
                const share = totalSessions ? location.sessions / totalSessions : 0;
                return (
                  <div
                    key={`${location.country}-${location.region ?? index}`}
                    className="flex items-center justify-between gap-3 rounded-lg border border-border/60 bg-background px-3 py-2"
                  >
                    <div>
                      <div className="text-sm font-medium text-foreground">{location.country}</div>
                      {location.region ? (
                        <div className="text-xs text-muted-foreground">{location.region}</div>
                      ) : null}
                    </div>
                    <div className="text-right">
                      <div className="font-mono text-sm">{formatCompactNumber(location.sessions)}</div>
                      <div className="text-xs text-muted-foreground">
                        {formatPercentRatio(share)} of sessions
                      </div>
                    </div>
                  </div>
                );
              })
            ) : (
              <div className="rounded-lg border border-border p-4 text-sm text-muted-foreground">
                No location data yet.
              </div>
            )}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
