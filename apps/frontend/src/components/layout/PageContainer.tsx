import type { JSX } from 'solid-js';

type MaxWidth = 'sm' | 'md' | 'lg' | 'xl' | '2xl' | '3xl' | '4xl' | '5xl' | '6xl' | '7xl';

interface PageContainerProps {
  maxWidth?: MaxWidth;
  children: JSX.Element;
  class?: string;
}

const maxWidthClasses: Record<MaxWidth, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
  '2xl': 'max-w-2xl',
  '3xl': 'max-w-3xl',
  '4xl': 'max-w-4xl',
  '5xl': 'max-w-5xl',
  '6xl': 'max-w-6xl',
  '7xl': 'max-w-7xl',
};

function PageContainer(props: PageContainerProps): JSX.Element {
  const maxWidth = () => props.maxWidth ?? '7xl';
  
  const classes = () => {
    const base = 'mx-auto px-4 py-8';
    const widthClass = maxWidthClasses[maxWidth()];
    const custom = props.class ?? '';
    return `${widthClass} ${base} ${custom}`.trim();
  };

  return <div class={classes()}>{props.children}</div>;
}

export default PageContainer;
