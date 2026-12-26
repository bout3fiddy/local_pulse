import InkIcon from '@/components/ui/InkIcon';

export default function ChevronDownIcon(props: { rotated?: boolean }) {
  return <InkIcon name="chevron" class={`catalog-chevron ${props.rotated ? 'catalog-chevron--up' : ''}`} />;
}
