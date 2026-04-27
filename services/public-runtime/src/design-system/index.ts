// Public API surface. Add new primitives/hooks/utils here in the same commit
// that adds the source. Unlisted exports are private to the folder.

// App-level primitives (used across features).
export { default as DateBadge } from './primitives/DateBadge';
export { default as ErrorMessage } from './primitives/ErrorMessage';
export { FilterChipButton, FilterChipLink } from './primitives/FilterChip';
export { default as LogoMark } from './primitives/LogoMark';
export { default as Skeleton } from './primitives/Skeleton';
export { default as Spinner } from './primitives/Spinner';
export { default as TodayBadge } from './primitives/TodayBadge';

// Modal stack.
export { default as ModalShell } from './primitives/ModalShell';
export * from './primitives/modalPrimitives';

// Shadcn-style primitives — only used on `/dev`. For features, reach for
// `@/components/ui/*` domain wrappers instead.
export { Button, buttonVariants, type ButtonProps } from './primitives/Button';
export { Callout, CalloutTitle, CalloutContent } from './primitives/Callout';
export { Input, type InputProps } from './primitives/Input';
export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableHead,
  TableRow,
  TableCell,
  TableCaption,
} from './primitives/Table';
export {
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
  TabsIndicator,
} from './primitives/Tabs';
export { Toaster, showToast } from './primitives/Toast';

export { useMobile, MOBILE_BREAKPOINT } from './hooks/useMobile';
export { cn } from './lib/cn';
export { toSolidToastVariant, type ToastVariant } from './lib/toast/variants';
