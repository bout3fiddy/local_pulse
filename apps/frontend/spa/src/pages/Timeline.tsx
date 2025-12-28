import { PageContainer, PageHeader, Section } from '@/components/layout';

function Timeline() {
  return (
    <PageContainer maxWidth="4xl">
      <PageHeader 
        title="Timeline" 
        description="View events chronologically" 
      />
      
      <div class="relative">
        <div class="absolute left-4 top-0 bottom-0 w-px bg-border" />
        
        <div class="space-y-8 pl-12">
          <TimelineItem date="Today" title="Upcoming Event" />
          <TimelineItem date="Tomorrow" title="Another Event" />
          <TimelineItem date="This Weekend" title="Weekend Festival" />
          <TimelineItem date="Next Week" title="Future Event" />
        </div>
      </div>
      
      <Section class="mt-12 p-4">
        <p class="text-fg-tertiary text-sm font-mono text-center">
          [ Full timeline implementation in Phase 2 ]
        </p>
      </Section>
    </PageContainer>
  );
}

function TimelineItem(props: { date: string; title: string }) {
  return (
    <div class="relative">
      <div class="absolute -left-12 top-1 w-2 h-2 bg-accent-primary rounded-full" />
      
      <Section class="p-4">
        <p class="text-fg-tertiary text-xs font-mono mb-1">{props.date}</p>
        <h3 class="text-fg-primary font-semibold">{props.title}</h3>
        <p class="text-fg-secondary text-sm mt-2">
          Event details placeholder...
        </p>
      </Section>
    </div>
  );
}

export default Timeline;
