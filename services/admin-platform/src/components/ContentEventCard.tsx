import { useMemo } from 'react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import type { ContentDailyPoint } from '@/lib/analytics';
import { formatCompactNumber, formatPercentValue } from '@/utils/format';
import { formatDateTime } from '@/utils/date';
import { EXTERNAL_LINK_REL } from '@/utils/url';

const POSTER_ID_SLICE = 8;
const TAG_LIMIT = 2;

interface ContentEventCardProps {
  item: ContentDailyPoint;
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

function buildPosterUrl(posterId: string): string {
  return `/posters/${posterId}`;
}

export default function ContentEventCard({ item }: ContentEventCardProps) {
  const title = item.title?.trim() || `Event ${item.poster_id.slice(0, POSTER_ID_SLICE)}`;
  const dateLine = formatEventDate(item);
  const location = item.location?.trim();
  const posterUrl = buildPosterUrl(item.poster_id);
  const tags = useMemo(() => {
    const values = [item.overall_theme, item.visual_style]
      .map((value) => value?.trim())
      .filter(Boolean) as string[];
    return values.slice(0, TAG_LIMIT);
  }, [item.overall_theme, item.visual_style]);

  const likeRate = item.views ? (item.likes / item.views) * 100 : 0;

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <CardTitle className="text-sm font-semibold leading-tight line-clamp-2">{title}</CardTitle>
            <CardDescription className="mt-1 text-xs">
              {dateLine ?? 'Date TBD'}
              {location ? ` · ${location}` : ''}
            </CardDescription>
          </div>
          <div className="flex flex-col items-end gap-1 shrink-0">
            {item.is_sold_out && <Badge variant="warning" className="text-[10px]">Sold out</Badge>}
            {item.is_cancelled && <Badge variant="destructive" className="text-[10px]">Cancelled</Badge>}
            {item.is_postponed && <Badge variant="warning" className="text-[10px]">Postponed</Badge>}
          </div>
        </div>
        {tags.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mt-2">
            {tags.map((tag) => (
              <Badge key={tag} variant="secondary" className="text-[10px] font-normal">
                {tag}
              </Badge>
            ))}
          </div>
        )}
      </CardHeader>
      <CardContent className="pt-0 flex flex-col gap-3">
        <div className="grid grid-cols-3 gap-2 text-xs">
          <div>
            <div className="text-muted-foreground">Views</div>
            <div className="font-mono font-medium">{formatCompactNumber(item.views)}</div>
          </div>
          <div>
            <div className="text-muted-foreground">Likes</div>
            <div className="font-mono font-medium">{formatCompactNumber(item.likes)}</div>
          </div>
          <div>
            <div className="text-muted-foreground">Like rate</div>
            <div className="font-mono font-medium">{formatPercentValue(likeRate)}</div>
          </div>
        </div>

        <Button variant="outline" size="sm" className="w-full mt-auto" asChild>
          <a href={posterUrl}>
            View poster
          </a>
        </Button>
      </CardContent>
    </Card>
  );
}
