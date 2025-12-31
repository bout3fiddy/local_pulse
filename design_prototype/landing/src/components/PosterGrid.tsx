import { For } from 'solid-js';
import type { EventData } from '../data';
import PosterCard from './PosterCard';

interface PosterGridProps {
  events: EventData[];
}

export default function PosterGrid(props: PosterGridProps) {
  return (
    <div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-8">
      <For each={props.events}>
        {(event) => <PosterCard event={event} />}
      </For>
    </div>
  );
}
