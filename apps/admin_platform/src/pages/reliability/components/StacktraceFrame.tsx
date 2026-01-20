import { useState } from 'react';
import { ChevronDown, FileCode } from 'lucide-react';
import { cn } from '@/lib/utils';
import type { SentryIssueTraceResponse } from '@/lib/analytics';

type StackFrame = SentryIssueTraceResponse['exceptions'][0]['frames'][0];

export default function StacktraceFrame({
  frame,
  isErrorOrigin,
  frameNumber,
}: {
  frame: StackFrame;
  isErrorOrigin: boolean;
  frameNumber: number;
}) {
  const [showContext, setShowContext] = useState(isErrorOrigin);
  const hasContext = frame.context_line || frame.pre_context.length > 0 || frame.post_context.length > 0;

  const shortFilename = frame.filename.split('/').pop() || frame.filename;

  return (
    <div
      className={cn(
        'group',
        isErrorOrigin && 'bg-red-500/5 dark:bg-red-500/10'
      )}
    >
      <button
        onClick={() => hasContext && setShowContext(!showContext)}
        disabled={!hasContext}
        className={cn(
          'w-full flex items-start gap-2 sm:gap-3 px-2 sm:px-3 py-2 sm:py-2.5 text-left transition-colors',
          hasContext && 'hover:bg-muted/50 cursor-pointer',
          !hasContext && 'cursor-default'
        )}
      >
        <span className="shrink-0 w-4 sm:w-5 text-[9px] sm:text-[10px] font-mono text-muted-foreground/50 pt-0.5">
          {frameNumber}
        </span>

        <div className="flex-1 min-w-0 space-y-0.5">
          <div className="flex items-center gap-1.5 sm:gap-2 flex-wrap">
            <span className={cn(
              'font-mono text-[12px] sm:text-[13px] font-medium break-all',
              isErrorOrigin ? 'text-red-600 dark:text-red-400' : 'text-foreground'
            )}>
              {frame.function}
            </span>
            {isErrorOrigin && (
              <span className="text-[8px] sm:text-[9px] uppercase tracking-wider font-semibold text-red-600 dark:text-red-400 bg-red-500/10 px-1 sm:px-1.5 py-0.5 rounded">
                Error
              </span>
            )}
          </div>

          <div className="flex items-center gap-1 sm:gap-1.5 text-[10px] sm:text-[11px] text-muted-foreground font-mono">
            <FileCode className="h-2.5 w-2.5 sm:h-3 sm:w-3 shrink-0 opacity-50" />
            <span className="truncate opacity-70">{shortFilename}</span>
            {frame.lineno && (
              <>
                <span className="opacity-30">:</span>
                <span className="text-foreground/70">{frame.lineno}</span>
              </>
            )}
          </div>
        </div>

        {hasContext && (
          <ChevronDown className={cn(
            'h-3.5 w-3.5 sm:h-4 sm:w-4 text-muted-foreground/40 transition-transform shrink-0',
            showContext && 'rotate-180'
          )} />
        )}
      </button>

      {showContext && hasContext && (
        <div className="mx-2 sm:mx-3 mb-2 sm:mb-3 rounded-md overflow-hidden border bg-zinc-950 dark:bg-zinc-900">
          <div className="overflow-x-auto">
            <table className="w-full text-[10px] sm:text-[11px] font-mono">
              <tbody>
                {frame.pre_context.map((line, i) => {
                  const lineNum = (frame.lineno || 0) - frame.pre_context.length + i;
                  return (
                    <tr key={`pre-${i}`} className="text-zinc-500">
                      <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-zinc-600 select-none border-r border-zinc-800">
                        {lineNum}
                      </td>
                      <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{line}</td>
                    </tr>
                  );
                })}

                {frame.context_line && (
                  <tr className="bg-red-500/20 text-red-200">
                    <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-red-400 select-none border-r border-red-500/30 font-medium">
                      {frame.lineno}
                    </td>
                    <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{frame.context_line}</td>
                  </tr>
                )}

                {frame.post_context.map((line, i) => {
                  const lineNum = (frame.lineno || 0) + 1 + i;
                  return (
                    <tr key={`post-${i}`} className="text-zinc-500">
                      <td className="w-8 sm:w-12 px-2 sm:px-3 py-0.5 text-right text-zinc-600 select-none border-r border-zinc-800">
                        {lineNum}
                      </td>
                      <td className="px-2 sm:px-3 py-0.5 whitespace-pre">{line}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
