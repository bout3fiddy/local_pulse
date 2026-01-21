/**
 * Collapsible JSON block with copy functionality.
 */

import { useState } from 'react';
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from '@/components/ui/collapsible';
import { Button } from '@/components/ui/button';
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip';

interface CollapsibleJsonBlockProps {
  label: string;
  data: Record<string, unknown> | null | undefined;
}

export function CollapsibleJsonBlock({ label, data }: CollapsibleJsonBlockProps) {
  const [isOpen, setIsOpen] = useState(false);
  const [copied, setCopied] = useState(false);

  if (!data || Object.keys(data).length === 0) {
    return (
      <div>
        <p className="text-xs font-medium text-muted-foreground mb-2">{label}</p>
        <div className="bg-muted/40 rounded-lg p-3 border border-border/30">
          <p className="text-sm text-muted-foreground">No data</p>
        </div>
      </div>
    );
  }

  const jsonString = JSON.stringify(data, null, 2);
  const preview = jsonString.length > 200 ? `${jsonString.slice(0, 200)}...` : jsonString;

  const copyToClipboard = async () => {
    try {
      await navigator.clipboard.writeText(jsonString);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Ignore clipboard errors
    }
  };

  return (
    <Collapsible open={isOpen} onOpenChange={setIsOpen}>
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
            <TooltipContent>{copied ? 'Copied!' : 'Copy JSON'}</TooltipContent>
          </Tooltip>
          <CollapsibleTrigger asChild>
            <Button variant="ghost" size="sm" className="h-7 px-2 focus-visible:ring-2 focus-visible:ring-ring">
              {isOpen ? (
                <ChevronUpIcon className="h-4 w-4" />
              ) : (
                <ChevronDownIcon className="h-4 w-4" />
              )}
              <span className="ml-1 text-xs">{isOpen ? 'Collapse' : 'Expand'}</span>
            </Button>
          </CollapsibleTrigger>
        </div>
      </div>

      {/* Preview (always visible when collapsed) */}
      {!isOpen && (
        <div className="bg-muted/40 rounded-lg p-3 border border-border/30 font-mono text-xs overflow-hidden">
          <pre className="truncate whitespace-pre-wrap text-muted-foreground">{preview}</pre>
        </div>
      )}

      {/* Full content (collapsible) */}
      <CollapsibleContent>
        <div className="bg-muted/40 rounded-lg p-3 border border-border/30 font-mono text-xs max-h-[400px] overflow-auto">
          <pre className="whitespace-pre-wrap">{jsonString}</pre>
        </div>
      </CollapsibleContent>
    </Collapsible>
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

function ChevronDownIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <polyline points="6 9 12 15 18 9" />
    </svg>
  );
}

function ChevronUpIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden="true">
      <polyline points="18 15 12 9 6 15" />
    </svg>
  );
}
