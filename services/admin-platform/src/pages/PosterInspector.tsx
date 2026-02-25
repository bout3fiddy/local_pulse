/**
 * Poster Inspector page - browse and inspect poster processing data.
 */

import { useCallback, useEffect, useState } from 'react';
import PageHeader from '@/components/PageHeader';
import InfoSection from '@/components/InfoSection';
import { TooltipProvider } from '@/components/ui/tooltip';
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
} from '@/components/ui/sheet';
import { SearchFilterBar, PosterListPanel, PosterDetailPanel } from '@/components/poster-inspector';
import {
  fetchPosters,
  fetchPosterDetail,
  type PosterListItem,
  type PosterDetailResponse,
} from '@/lib/poster-inspector';

const PAGE_SIZE = 20;
const DEBOUNCE_MS = 300;
const MOBILE_BREAKPOINT = 1024; // lg breakpoint

export default function PosterInspectorPage() {
  const [posters, setPosters] = useState<PosterListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [debouncedSearch, setDebouncedSearch] = useState('');
  const [status, setStatus] = useState('all');

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [posterDetail, setPosterDetail] = useState<PosterDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);

  // Debounce search
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
      setPage(1);
    }, DEBOUNCE_MS);
    return () => clearTimeout(timer);
  }, [search]);

  // Fetch poster list
  useEffect(() => {
    let cancelled = false;
    setListLoading(true);
    setListError(null);

    fetchPosters({
      page,
      page_size: PAGE_SIZE,
      status: status !== 'all' ? status : null,
      search: debouncedSearch || null,
      sort_by: 'created_at',
      sort_order: 'desc',
    })
      .then((response) => {
        if (cancelled) return;
        setPosters(response.items);
        setTotal(response.total);
        setTotalPages(response.total_pages);
        setListLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setListError(err instanceof Error ? err.message : 'Failed to load posters');
        setListLoading(false);
      });

    return () => { cancelled = true; };
  }, [page, status, debouncedSearch, refreshKey]);

  // Fetch poster detail
  useEffect(() => {
    if (!selectedId) {
      setPosterDetail(null);
      return;
    }

    let cancelled = false;
    setDetailLoading(true);

    fetchPosterDetail(selectedId)
      .then((response) => {
        if (cancelled) return;
        setPosterDetail(response);
        setDetailLoading(false);
      })
      .catch(() => {
        if (cancelled) return;
        setPosterDetail(null);
        setDetailLoading(false);
      });

    return () => { cancelled = true; };
  }, [selectedId]);

  const handleStatusChange = useCallback((newStatus: string) => {
    setStatus(newStatus);
    setPage(1);
  }, []);

  const handleRefresh = useCallback(() => {
    setRefreshKey((k) => k + 1);
  }, []);

  const handlePageChange = useCallback((newPage: number) => {
    if (newPage >= 1 && newPage <= totalPages) {
      setPage(newPage);
    }
  }, [totalPages]);

  const handleSelect = useCallback((posterId: string) => {
    setSelectedId(posterId);
    // Only open drawer on mobile (below lg breakpoint)
    if (window.innerWidth < MOBILE_BREAKPOINT) {
      setIsDrawerOpen(true);
    }
  }, []);

  return (
    <TooltipProvider>
      <div className="space-y-6">
        <PageHeader
          title="Poster Inspector"
          subtitle="Browse and inspect the complete data lifecycle of posters - user inputs, vision analysis, and compiled output."
        />

        <InfoSection title="About Poster Inspector">
          View internal processing data for any poster: <strong>User Inputs</strong> shows what users provided when uploading.{' '}
          <strong>Context Document</strong> displays vision AI analysis. <strong>Pulse Script</strong> shows the final compiled output and enrichment data.
        </InfoSection>

        <SearchFilterBar
          search={search}
          onSearchChange={setSearch}
          status={status}
          onStatusChange={handleStatusChange}
          onRefresh={handleRefresh}
        />

        {listError && (
          <div className="bg-destructive/10 border border-destructive/20 rounded-lg p-4 text-sm text-destructive" role="alert">
            {listError}
          </div>
        )}

        {/* Two-column layout on desktop, single column on mobile */}
        <div className="flex flex-col lg:flex-row gap-4">
          {/* List panel - full width on mobile, fixed width on desktop */}
          <div className="w-full lg:w-80 lg:shrink-0">
            <PosterListPanel
              posters={posters}
              total={total}
              page={page}
              totalPages={totalPages}
              selectedId={selectedId}
              isLoading={listLoading}
              onSelect={handleSelect}
              onPageChange={handlePageChange}
            />
          </div>

          {/* Detail panel - hidden on mobile, visible on desktop */}
          <div className="hidden lg:block flex-1 min-w-0">
            <PosterDetailPanel poster={posterDetail} isLoading={detailLoading} />
          </div>
        </div>

        {/* Mobile drawer - only used on small screens */}
        <Sheet open={isDrawerOpen} onOpenChange={setIsDrawerOpen}>
          <SheetContent side="right" className="w-full sm:max-w-lg p-0">
            <SheetHeader className="p-4 border-b">
              <SheetTitle>Poster Details</SheetTitle>
            </SheetHeader>
            <div className="overflow-y-auto h-[calc(100vh-65px)]">
              <PosterDetailPanel
                poster={posterDetail}
                isLoading={detailLoading}
                isInDrawer
              />
            </div>
          </SheetContent>
        </Sheet>
      </div>
    </TooltipProvider>
  );
}
