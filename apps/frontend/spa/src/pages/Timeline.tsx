/**
 * Timeline page - Chronological view of events.
 * Phase 2 will implement the full timeline functionality.
 */
function Timeline() {
  return (
    <div class="max-w-4xl mx-auto px-4 py-8">
      {/* Page header */}
      <div class="mb-8">
        <h1 class="text-3xl font-bold text-fg-primary mb-2">
          Timeline
        </h1>
        <p class="text-fg-secondary">
          View events chronologically
        </p>
      </div>
      
      {/* Timeline placeholder */}
      <div class="relative">
        {/* Timeline line */}
        <div class="absolute left-4 top-0 bottom-0 w-px bg-border" />
        
        {/* Timeline items */}
        <div class="space-y-8 pl-12">
          <TimelineItem date="Today" title="Upcoming Event" />
          <TimelineItem date="Tomorrow" title="Another Event" />
          <TimelineItem date="This Weekend" title="Weekend Festival" />
          <TimelineItem date="Next Week" title="Future Event" />
        </div>
      </div>
      
      {/* Implementation note */}
      <div class="mt-12 p-4 bg-bg-secondary border border-border">
        <p class="text-fg-tertiary text-sm font-mono text-center">
          [ Full timeline implementation in Phase 2 ]
        </p>
      </div>
    </div>
  );
}

function TimelineItem(props: { date: string; title: string }) {
  return (
    <div class="relative">
      {/* Dot */}
      <div class="absolute -left-12 top-1 w-2 h-2 bg-accent-primary rounded-full" />
      
      {/* Content */}
      <div class="bg-bg-secondary border border-border p-4">
        <p class="text-fg-tertiary text-xs font-mono mb-1">{props.date}</p>
        <h3 class="text-fg-primary font-semibold">{props.title}</h3>
        <p class="text-fg-secondary text-sm mt-2">
          Event details placeholder...
        </p>
      </div>
    </div>
  );
}

export default Timeline;
