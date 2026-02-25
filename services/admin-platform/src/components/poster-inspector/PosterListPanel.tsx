/**
 * Left panel showing paginated list of posters.
 */

import type { PosterListItem as PosterListItemType } from '@/lib/poster-inspector';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationLink,
  PaginationNext,
  PaginationPrevious,
  PaginationEllipsis,
} from '@/components/ui/pagination';
import { PosterListItem } from './PosterListItem';
import { ListSkeleton } from './DetailSkeleton';

interface PosterListPanelProps {
  posters: PosterListItemType[];
  total: number;
  page: number;
  totalPages: number;
  selectedId: string | null;
  isLoading: boolean;
  onSelect: (posterId: string) => void;
  onPageChange: (page: number) => void;
}

export function PosterListPanel({
  posters,
  total,
  page,
  totalPages,
  selectedId,
  isLoading,
  onSelect,
  onPageChange,
}: PosterListPanelProps) {
  const getPageNumbers = () => {
    const pages: (number | 'ellipsis')[] = [];
    const maxVisible = 5;

    if (totalPages <= maxVisible) {
      for (let i = 1; i <= totalPages; i++) pages.push(i);
    } else {
      pages.push(1);
      if (page > 3) pages.push('ellipsis');
      const start = Math.max(2, page - 1);
      const end = Math.min(totalPages - 1, page + 1);
      for (let i = start; i <= end; i++) {
        if (!pages.includes(i)) pages.push(i);
      }
      if (page < totalPages - 2) pages.push('ellipsis');
      if (!pages.includes(totalPages)) pages.push(totalPages);
    }
    return pages;
  };

  return (
    <Card className="flex flex-col h-[600px] lg:h-[calc(100vh-280px)]">
      <CardHeader className="py-3 px-4 border-b shrink-0">
        <div className="flex items-center justify-between">
          <CardTitle className="text-sm font-medium">Posters</CardTitle>
          <Badge variant="secondary">{total}</Badge>
        </div>
      </CardHeader>

      <CardContent className="flex-1 p-0 overflow-hidden">
        <ScrollArea className="h-full">
          {isLoading ? (
            <ListSkeleton />
          ) : posters.length === 0 ? (
            <div className="p-6 text-center">
              <div className="mx-auto mb-3 w-10 h-10 rounded-full bg-muted flex items-center justify-center">
                <SearchIcon className="h-4 w-4 text-muted-foreground" />
              </div>
              <p className="text-sm font-medium text-muted-foreground">No posters found</p>
              <p className="text-xs text-muted-foreground mt-1">Try adjusting your filters</p>
            </div>
          ) : (
            <div className="p-2 space-y-1" role="listbox" aria-label="Poster list">
              {posters.map((poster) => (
                <PosterListItem
                  key={poster.poster_id}
                  poster={poster}
                  isSelected={selectedId === poster.poster_id}
                  onClick={() => onSelect(poster.poster_id)}
                />
              ))}
            </div>
          )}
        </ScrollArea>
      </CardContent>

      {totalPages > 1 && (
        <div className="border-t p-2 shrink-0">
          <Pagination>
            <PaginationContent className="gap-0">
              <PaginationItem>
                <PaginationPrevious
                  onClick={() => page > 1 && onPageChange(page - 1)}
                  className={page === 1 ? 'pointer-events-none opacity-50' : 'cursor-pointer'}
                  aria-disabled={page === 1}
                />
              </PaginationItem>
              {getPageNumbers().map((pageNum, idx) =>
                pageNum === 'ellipsis' ? (
                  <PaginationItem key={`ellipsis-${idx}`}>
                    <PaginationEllipsis />
                  </PaginationItem>
                ) : (
                  <PaginationItem key={pageNum}>
                    <PaginationLink
                      onClick={() => onPageChange(pageNum)}
                      isActive={page === pageNum}
                      className="cursor-pointer"
                    >
                      {pageNum}
                    </PaginationLink>
                  </PaginationItem>
                )
              )}
              <PaginationItem>
                <PaginationNext
                  onClick={() => page < totalPages && onPageChange(page + 1)}
                  className={page === totalPages ? 'pointer-events-none opacity-50' : 'cursor-pointer'}
                  aria-disabled={page === totalPages}
                />
              </PaginationItem>
            </PaginationContent>
          </Pagination>
        </div>
      )}
    </Card>
  );
}

function SearchIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  );
}
