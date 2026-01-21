import { useEffect, useState, type ReactNode } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import { signOut } from '@/stores/adminAuth';
import { initAnalyticsSync, useAnalyticsSync } from '@/stores/analyticsSync';
import { useThemeStore, applyTheme, initTheme } from '@/stores/theme';
import { cn } from '@/lib/utils';

interface AdminShellProps {
  children?: ReactNode;
  userEmail: string;
}

interface NavItem {
  href: string;
  label: string;
  exact?: boolean;
}

interface NavCategory {
  title: string;
  items: NavItem[];
}

const NAV_CATEGORIES: NavCategory[] = [
  {
    title: 'Overview',
    items: [{ href: '/', label: 'Dashboard', exact: true }],
  },
  {
    title: 'Content',
    items: [
      { href: '/content', label: 'Content Performance', exact: true },
      { href: '/content/inspector', label: 'Poster Inspector' },
    ],
  },
  {
    title: 'User Metrics',
    items: [
      { href: '/engagement', label: 'Engagement' },
      { href: '/search-quality', label: 'Search Quality' },
      { href: '/funnels', label: 'Funnels' },
      { href: '/retention', label: 'Retention & Churn' },
      { href: '/acquisition', label: 'Acquisition' },
    ],
  },
  {
    title: 'Platform',
    items: [
      { href: '/reliability', label: 'Reliability' },
      { href: '/costs', label: 'Costs' },
      { href: '/database', label: 'Database' },
    ],
  },
];

function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const location = useLocation();

  const isActive = (item: NavItem) =>
    item.exact ? location.pathname === item.href : location.pathname.startsWith(item.href);

  return (
    <nav className="flex flex-col gap-6">
      {NAV_CATEGORIES.map((category) => (
        <div key={category.title}>
          <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-2 px-2">
            {category.title}
          </div>
          <div className="flex flex-col gap-0.5">
            {category.items.map((item) => {
              const active = isActive(item);
              return (
                <NavLink
                  key={item.href}
                  to={item.href}
                  end={item.exact}
                  onClick={onNavigate}
                  className={cn(
                    'flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm transition-all duration-150',
                    active
                      ? 'bg-[var(--foreground)] text-[var(--background)] font-medium shadow-sm'
                      : 'text-muted-foreground hover:text-foreground hover:bg-muted hover:translate-x-1 active:scale-[0.98]'
                  )}
                >
                  {item.label}
                </NavLink>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );
}

const THEME_LABELS = {
  light: 'Light',
  dark: 'Dark',
  system: 'System',
} as const;

function ThemeToggle() {
  const { theme, setTheme } = useThemeStore();

  const cycleTheme = () => {
    const next = theme === 'light' ? 'dark' : theme === 'dark' ? 'system' : 'light';
    setTheme(next);
    applyTheme(next);
  };

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          onClick={cycleTheme}
          className="flex items-center justify-center rounded-md p-2 transition-all duration-150 hover:bg-muted active:scale-95"
          aria-label={`Theme: ${THEME_LABELS[theme]}`}
        >
          {theme === 'light' ? (
            <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <circle cx="12" cy="12" r="4" />
              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
            </svg>
          ) : theme === 'dark' ? (
            <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
            </svg>
          ) : (
            <svg className="size-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}>
              <rect x="2" y="3" width="20" height="14" rx="2" />
              <path d="M8 21h8M12 17v4" />
            </svg>
          )}
        </button>
      </TooltipTrigger>
      <TooltipContent>
        <p>Theme: {THEME_LABELS[theme]}</p>
      </TooltipContent>
    </Tooltip>
  );
}

export default function AdminShell(props: AdminShellProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const sync = useAnalyticsSync();
  const syncStatus = sync.status;

  useEffect(() => {
    initTheme();
    void initAnalyticsSync();
  }, []);

  const toggleMenu = () => setMenuOpen((open) => !open);
  const closeMenu = () => setMenuOpen(false);

  return (
    <TooltipProvider>
    <div className="min-h-screen bg-background text-foreground">
      {/* Top Header Bar */}
      <header className="sticky top-0 z-40 border-b border-border bg-background">
        <div className="flex h-14 items-center justify-between px-4 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="text-sm font-semibold text-foreground">Analytics</span>
            <Badge className="border-border text-muted-foreground bg-transparent text-[10px]">
              v1.0
            </Badge>
          </div>
          <div className="flex items-center gap-2">
            {sync.syncing ? (
              <span className="text-xs text-muted-foreground">Syncing...</span>
            ) : syncStatus?.status === 'failed' ? (
              <span className="text-xs text-red-500">Sync failed</span>
            ) : null}
            <ThemeToggle />
            <button
              type="button"
              className="flex items-center justify-center rounded-md p-2 transition-all duration-150 lg:hidden hover:bg-muted active:scale-95"
              onClick={toggleMenu}
              aria-label="Toggle menu"
              aria-expanded={menuOpen}
            >
              <svg
                className="size-5 text-foreground"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={2}
                strokeLinecap="round"
                strokeLinejoin="round"
              >
                {menuOpen ? (
                  <path d="M18 6 6 18M6 6l12 12" />
                ) : (
                  <path d="M4 6h16M4 12h16M4 18h16" />
                )}
              </svg>
            </button>
            <div className="hidden lg:flex items-center gap-2 text-xs text-muted-foreground">
              <span className="font-mono truncate max-w-[160px]">{props.userEmail}</span>
              <Button variant="ghost" size="sm" type="button" onClick={() => void signOut()}>
                Sign out
              </Button>
            </div>
          </div>
        </div>
      </header>

      {/* Mobile Menu */}
      {menuOpen ? (
        <div className="fixed inset-x-0 top-14 bottom-0 z-30 overflow-y-auto lg:hidden" style={{ backgroundColor: 'var(--background, #ffffff)' }}>
          <div className="p-4">
            <SidebarNav onNavigate={closeMenu} />
          </div>
          <div className="p-4 border-t border-border mt-4">
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-1">
              Signed in as
            </div>
            <div className="font-mono text-sm text-foreground truncate mb-3">{props.userEmail}</div>
            <Button
              variant="ghost"
              size="sm"
              type="button"
              onClick={() => {
                closeMenu();
                void signOut();
              }}
            >
              Sign out
            </Button>
          </div>
        </div>
      ) : null}

      {/* Main Layout */}
      <div className="flex min-w-0">
        {/* Sidebar - Desktop only */}
        <aside className="hidden lg:flex w-56 shrink-0 flex-col border-r border-border bg-card/50 min-h-[calc(100vh-3.5rem)]">
          <div className="sticky top-14 p-4">
            <SidebarNav />
          </div>
        </aside>

        {/* Main Content */}
        <main className="flex-1 min-w-0 p-4 sm:p-6 overflow-x-hidden">
          <div className="max-w-full min-w-0">
            {props.children}
          </div>
        </main>
      </div>
    </div>
    </TooltipProvider>
  );
}
