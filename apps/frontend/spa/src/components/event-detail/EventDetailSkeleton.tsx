function EventDetailSkeleton() {
  return (
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-8 animate-pulse">
      <div class="lg:col-span-2 space-y-8">
        <div>
          <div class="h-6 w-24 bg-bg-tertiary rounded mb-3" />
          <div class="h-10 w-3/4 bg-bg-tertiary rounded mb-4" />
          <div class="h-5 w-1/2 bg-bg-tertiary rounded" />
        </div>
        
        <div class="bg-bg-secondary border border-border rounded-md p-6">
          <div class="h-6 w-20 bg-bg-tertiary rounded mb-4" />
          <div class="h-6 w-48 bg-bg-tertiary rounded mb-2" />
          <div class="h-4 w-full bg-bg-tertiary rounded" />
        </div>

        <div>
          <div class="h-6 w-32 bg-bg-tertiary rounded mb-4" />
          <div class="space-y-4">
            <div class="bg-bg-secondary border border-border rounded-md p-4 h-24" />
            <div class="bg-bg-secondary border border-border rounded-md p-4 h-24" />
          </div>
        </div>
      </div>

      <div class="lg:col-span-1">
        <div class="aspect-poster bg-bg-tertiary rounded-md" />
      </div>
    </div>
  );
}

export default EventDetailSkeleton;
