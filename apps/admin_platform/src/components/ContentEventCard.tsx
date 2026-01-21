import { useMemo } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import type { ContentDailyPoint } from '@/lib/analytics';
import { formatCompactNumber, formatPercentValue } from '@/utils/format';
import { formatDateTime } from '@/utils/date';
import { EXTERNAL_LINK_REL, sanitizeUrl } from '@/utils/url';

const PREVIEW_LIMIT = 160;
const POSTER_ID_SLICE = 8;
const TAG_LIMIT = 3;

interface ContentEventCardProps {
  item: ContentDailyPoint;
}

function truncateText(value: string, limit: number): string {
  if (value.length <= limit) return value;
  return `${value.slice(0, Math.max(0, limit - 1)).trim()}…`;
}

function formatEventDate(item: ContentDailyPoint): string | null {
  if (item.event_datetime) {
    return formatDateTime(item.event_datetime);
  }
  if (item.event_datetimes && item.event_datetimes.length > 0) {
    const sorted = [...item.event_datetimes].sort();
    return formatDateTime(sorted[0]);
  }
  return null;
}

function buildLinks(item: ContentDailyPoint): Array<{ label: string; url: string }> {
  const primaryWebsite = item.website_url ?? item.user_provided_url ?? null;
  const candidates = [
    { label: 'Event Page', url: item.event_page_url ?? null },
    { label: 'Tickets', url: item.ticketing_url ?? null },
    { label: 'Website', url: primaryWebsite },
  ].filter((link): link is { label: string; url: string } => Boolean(link.url));

  const seen = new Set<string>();
  const results: Array<{ label: string; url: string }> = [];
  for (const link of candidates) {
    const safeUrl = sanitizeUrl(link.url);
    if (!safeUrl) continue;
    if (seen.has(safeUrl)) continue;
    seen.add(safeUrl);
    results.push({ label: link.label, url: safeUrl });
  }
  return results;
}

export default function ContentEventCard({ item }: ContentEventCardProps) {
  const title = item.title?.trim() || `Event ${item.poster_id.slice(0, POSTER_ID_SLICE)}`;
  const dateLine = formatEventDate(item);
  const location = item.location?.trim();
  const previewSource = item.description?.trim() || item.poster_text?.trim() || '';
  const preview = previewSource ? truncateText(previewSource, PREVIEW_LIMIT) : 'No summary available yet.';
  const links = useMemo(() => buildLinks(item), [item]);
  const statusTag = item.poster_status && item.poster_status !== 'compiled' ? item.poster_status : null;
  const tags = useMemo(() => {
    const values = [item.overall_theme, item.visual_style, item.atmosphere]
      .map((value) => value?.trim())
      .filter(Boolean) as string[];
    return values.slice(0, TAG_LIMIT);
  }, [item.atmosphere, item.overall_theme, item.visual_style]);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="space-y-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <CardTitle className="text-base leading-tight">{title}</CardTitle>
            <CardDescription className="text-xs">
              {dateLine ? dateLine : 'Date TBD'}
              {location ? ` • ${location}` : ''}
            </CardDescription>
          </div>
          <Badge variant="secondary" className="text-[10px] font-mono">
            {formatCompactNumber(item.views)} views
          </Badge>
        </div>

        <div className="flex flex-wrap gap-2">
          {item.is_cancelled ? <Badge variant="destructive">Cancelled</Badge> : null}
          {item.is_sold_out ? <Badge variant="warning">Sold out</Badge> : null}
          {item.is_postponed ? <Badge variant="warning">Postponed</Badge> : null}
          {statusTag ? <Badge variant="info">{statusTag}</Badge> : null}
          {tags.map((tag) => (
            <Badge key={tag} variant="default">
              {tag}
            </Badge>
          ))}
        </div>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-4">
        <p className="text-sm text-muted-foreground leading-relaxed line-clamp-3">{preview}</p>

        <div className="grid grid-cols-2 gap-3 text-xs text-muted-foreground">
          <div className="space-y-1">
            <div className="font-medium text-foreground">Likes</div>
            <div className="font-mono">{formatCompactNumber(item.likes)}</div>
          </div>
          <div className="space-y-1">
            <div className="font-medium text-foreground">Like rate</div>
            <div className="font-mono">{formatPercentValue(item.views ? (item.likes / item.views) * 100 : 0)}</div>
          </div>
          <div className="space-y-1">
            <div className="font-medium text-foreground">Unique viewers</div>
            <div className="font-mono">{formatCompactNumber(item.unique_viewers)}</div>
          </div>
          <div className="space-y-1">
            <div className="font-medium text-foreground">Poster ID</div>
            <div className="font-mono">{item.poster_id.slice(0, POSTER_ID_SLICE)}</div>
          </div>
        </div>

        <div className="mt-auto flex flex-wrap gap-2">
          {links.length ? (
            links.map((link) => (
              <Button key={link.url} variant="outline" size="sm" asChild>
                <a href={link.url} target="_blank" rel={EXTERNAL_LINK_REL}>
                  {link.label}
                </a>
              </Button>
            ))
          ) : (
            <Badge variant="secondary" className="text-[10px]">
              No links captured
            </Badge>
          )}
        </div>
      </CardContent>
    </Card>
  );
}
