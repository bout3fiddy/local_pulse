/**
 * Collapsible text/markdown block with copy and full-view modal.
 */

import { useState } from 'react';
import { Button } from '@/components/ui/button';
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog';
import { ScrollArea } from '@/components/ui/scroll-area';
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';

interface CollapsibleTextBlockProps {
  label: string;
  value: string | null | undefined;
  highlighted?: boolean;
  maxPreviewLines?: number;
}

export function CollapsibleTextBlock({
  label,
  value,
  highlighted = false,
  maxPreviewLines = 6,
}: CollapsibleTextBlockProps) {
  const [copied, setCopied] = useState(false);

  if (!value) {
    return (
      <div>
        <p className="text-xs font-medium text-muted-foreground mb-2">{label}</p>
        <div className="bg-muted/40 rounded-lg p-3 border border-border/30">
          <p className="text-sm text-muted-foreground">No content</p>
        </div>
      </div>
    );
  }

  const copyToClipboard = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard errors
    }
  };

  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <p className="text-xs font-medium text-muted-foreground">{label}</p>
        <div className="flex gap-1">
          <Tooltip>
            <TooltipTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                onClick={copyToClipboard}
                className="h-7 px-2 focus-visible:ring-2 focus-visible:ring-ring"
              >
                {copied ? (
                  <CheckIcon className="h-3 w-3" />
                ) : (
                  <CopyIcon className="h-3 w-3" />
                )}
              </Button>
            </TooltipTrigger>
            <TooltipContent>{copied ? 'Copied!' : 'Copy content'}</TooltipContent>
          </Tooltip>

          <Dialog>
            <DialogTrigger asChild>
              <Button variant="ghost" size="sm" className="h-7 px-2 focus-visible:ring-2 focus-visible:ring-ring">
                <ExpandIcon className="h-3 w-3 mr-1" />
                <span className="text-xs">Full view</span>
              </Button>
            </DialogTrigger>
            <DialogContent className="max-w-4xl h-[80vh] flex flex-col">
              <DialogHeader>
                <DialogTitle>{label}</DialogTitle>
              </DialogHeader>
              <ScrollArea className="flex-1 pr-4">
                <pre className="whitespace-pre-wrap text-sm font-mono">{value}</pre>
              </ScrollArea>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {/* Inline preview */}
      <div
        className={cn(
          'bg-muted/40 rounded-lg p-3 border border-border/30 font-mono text-xs',
          highlighted && 'border-l-4 border-l-primary'
        )}
      >
        <pre
          className="whitespace-pre-wrap"
          style={{
            display: '-webkit-box',
            WebkitLineClamp: maxPreviewLines,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
          }}
        >
          {value}
        </pre>
      </div>
    </div>
  );
}

function CopyIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <rect x="9" y="9" width="13" height="13" rx="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </svg>
  );
}

function CheckIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

function ExpandIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <polyline points="15 3 21 3 21 9" />
      <polyline points="9 21 3 21 3 15" />
      <line x1="21" y1="3" x2="14" y2="10" />
      <line x1="3" y1="21" x2="10" y2="14" />
    </svg>
  );
}
