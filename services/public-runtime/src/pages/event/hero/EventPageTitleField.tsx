import type { Accessor } from 'solid-js';

interface EventPageTitleFieldProps {
  title: Accessor<string>;
}

export default function EventPageTitleField(props: EventPageTitleFieldProps) {
  return <h1 class="event-page-title">{props.title()}</h1>;
}
