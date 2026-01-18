interface LoadingBlockProps {
  label?: string;
}

export default function LoadingBlock(props: LoadingBlockProps) {
  return (
    <div class="loading-block">
      <div class="loading-block__dot" />
      <span>{props.label ?? 'Loading telemetry...'}</span>
    </div>
  );
}
