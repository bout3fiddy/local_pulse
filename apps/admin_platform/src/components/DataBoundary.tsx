import type { ReactNode } from 'react';
import LoadingBlock from '@/components/LoadingBlock';
import PanelMessage from '@/components/PanelMessage';
import type { ResourceState } from '@/lib/useAsyncResource';
import { formatError } from '@/utils/errors';

interface DataBoundaryProps<T> {
  state: ResourceState<T>;
  loading?: ReactNode;
  errorTitle?: string;
  errorTone?: 'info' | 'warn' | 'error';
  empty?: boolean;
  emptyTitle?: string;
  emptyMessage?: string;
  emptyAction?: ReactNode;
  children: ReactNode;
}

export default function DataBoundary<T>(props: DataBoundaryProps<T>) {
  const {
    state,
    loading,
    errorTitle = 'Data unavailable',
    errorTone = 'warn',
    empty = false,
    emptyTitle = 'No data yet',
    emptyMessage = 'Data will appear once available.',
    emptyAction,
    children,
  } = props;

  if (state.loading) {
    return <>{loading ?? <LoadingBlock />}</>;
  }

  if (state.error) {
    return (
      <PanelMessage
        title={errorTitle}
        message={formatError(state.error)}
        tone={errorTone}
      />
    );
  }

  if (empty) {
    return <PanelMessage title={emptyTitle} message={emptyMessage} action={emptyAction} />;
  }

  return <>{children}</>;
}
