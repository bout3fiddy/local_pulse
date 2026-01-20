import { useState } from 'react';
import { Check, ChevronDown, Copy } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { SentryIssueTraceResponse } from '@/lib/analytics';
import StacktraceFrame from './StacktraceFrame';

export default function StacktraceDisplay({ trace }: { trace: SentryIssueTraceResponse }) {
  const [showLibraryFrames, setShowLibraryFrames] = useState(false);
  const [copied, setCopied] = useState(false);

  if (!trace.exceptions.length) {
    return (
      <div className="text-xs sm:text-sm text-muted-foreground py-6 text-center">
        No stacktrace available for this issue
      </div>
    );
  }

  const copyStacktrace = () => {
    const text = trace.exceptions.map(exc => {
      const frames = exc.frames
        .map(f => `  at ${f.function} (${f.filename}:${f.lineno || '?'})`)
        .join('\n');
      return `${exc.type}: ${exc.value}\n${frames}`;
    }).join('\n\n');

    navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-3 sm:space-y-4">
      {trace.exceptions.map((exc, excIndex) => {
        const inAppFrames = exc.frames.filter(f => f.in_app);
        const libraryFrames = exc.frames.filter(f => !f.in_app);
        const displayFrames = [...inAppFrames].reverse();

        return (
          <div key={excIndex} className="space-y-2 sm:space-y-3">
            <div className="flex items-start justify-between gap-2 sm:gap-4">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-semibold text-[13px] sm:text-[15px] text-red-600 dark:text-red-400">
                    {exc.type}
                  </span>
                </div>
                {exc.value && (
                  <p className="text-xs sm:text-sm text-muted-foreground leading-relaxed line-clamp-3 sm:line-clamp-none">
                    {exc.value}
                  </p>
                )}
              </div>

              <button
                onClick={copyStacktrace}
                className="shrink-0 p-1.5 sm:p-2 rounded-md hover:bg-muted transition-colors text-muted-foreground hover:text-foreground"
                title="Copy stacktrace"
              >
                {copied ? (
                  <Check className="h-3.5 w-3.5 sm:h-4 sm:w-4 text-green-500" />
                ) : (
                  <Copy className="h-3.5 w-3.5 sm:h-4 sm:w-4" />
                )}
              </button>
            </div>

            {displayFrames.length > 0 && (
              <div className="rounded-lg border overflow-hidden bg-background">
                <div className="px-2 sm:px-3 py-1.5 sm:py-2 bg-muted/50 border-b flex items-center justify-between">
                  <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">
                    Application Stack ({inAppFrames.length} frames)
                  </span>
                </div>

                <div className="divide-y divide-border">
                  {displayFrames.slice(0, 8).map((frame, j) => (
                    <StacktraceFrame
                      key={j}
                      frame={frame}
                      isErrorOrigin={j === 0}
                      frameNumber={j + 1}
                    />
                  ))}
                </div>

                {displayFrames.length > 8 && (
                  <div className="px-2 sm:px-3 py-1.5 sm:py-2 text-[10px] sm:text-xs text-muted-foreground bg-muted/30 border-t">
                    + {displayFrames.length - 8} more application frames
                  </div>
                )}
              </div>
            )}

            {libraryFrames.length > 0 && (
              <button
                onClick={() => setShowLibraryFrames(!showLibraryFrames)}
                className="flex items-center gap-1.5 sm:gap-2 text-[10px] sm:text-xs text-muted-foreground hover:text-foreground transition-colors"
              >
                <ChevronDown className={cn(
                  'h-2.5 w-2.5 sm:h-3 sm:w-3 transition-transform',
                  showLibraryFrames && 'rotate-180'
                )} />
                {showLibraryFrames ? 'Hide' : 'Show'} {libraryFrames.length} library frames
              </button>
            )}

            {showLibraryFrames && libraryFrames.length > 0 && (
              <div className="rounded-lg border overflow-hidden bg-muted/20">
                <div className="px-2 sm:px-3 py-1.5 sm:py-2 bg-muted/30 border-b">
                  <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">
                    Library Frames ({libraryFrames.length})
                  </span>
                </div>
                <div className="divide-y divide-border/50 max-h-48 sm:max-h-64 overflow-y-auto">
                  {[...libraryFrames].reverse().map((frame, j) => (
                    <div key={j} className="px-2 sm:px-3 py-1.5 sm:py-2 text-[10px] sm:text-xs font-mono text-muted-foreground">
                      <span className="text-foreground/60 break-all">{frame.function}</span>
                      <span className="mx-1 sm:mx-2 opacity-30">in</span>
                      <span className="opacity-50">{frame.filename.split('/').pop()}</span>
                      {frame.lineno && <span className="opacity-30">:{frame.lineno}</span>}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        );
      })}

      {Object.keys(trace.tags).length > 0 && (
        <div className="pt-2 sm:pt-3 border-t space-y-1.5 sm:space-y-2">
          <span className="text-[10px] sm:text-xs font-medium text-muted-foreground">Context</span>
          <div className="flex flex-wrap gap-1.5 sm:gap-2">
            {Object.entries(trace.tags).slice(0, 8).map(([key, value]) => (
              <div
                key={key}
                className="inline-flex items-center gap-1 sm:gap-1.5 text-[9px] sm:text-[11px] font-mono bg-muted/50 border rounded-md px-1.5 sm:px-2 py-0.5 sm:py-1"
              >
                <span className="text-muted-foreground">{key}</span>
                <span className="text-foreground truncate max-w-[100px] sm:max-w-none">{value}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
