/**
 * About page - Information about Local Pulse.
 */
function About() {
  return (
    <div class="max-w-3xl mx-auto px-4 py-8">
      {/* Page header */}
      <div class="mb-8">
        <h1 class="text-3xl font-bold text-fg-primary mb-2">
          About Local Pulse
        </h1>
        <p class="text-fg-secondary">
          Discover what's happening in your city
        </p>
      </div>
      
      {/* Content */}
      <div class="space-y-8">
        <section class="bg-bg-secondary border border-border p-6">
          <h2 class="text-xl font-bold text-fg-primary mb-4">
            What is Local Pulse?
          </h2>
          <p class="text-fg-secondary leading-relaxed">
            Local Pulse is a platform for discovering events in your city. 
            We aggregate event posters and provide detailed information about 
            upcoming concerts, festivals, exhibitions, and more.
          </p>
        </section>
        
        <section class="bg-bg-secondary border border-border p-6">
          <h2 class="text-xl font-bold text-fg-primary mb-4">
            Features
          </h2>
          <ul class="space-y-3 text-fg-secondary">
            <FeatureItem>Browse events by city, type, and genre</FeatureItem>
            <FeatureItem>View detailed event information</FeatureItem>
            <FeatureItem>Save your favorite events</FeatureItem>
            <FeatureItem>Upload and share event posters</FeatureItem>
          </ul>
        </section>
        
        <section class="bg-bg-secondary border border-border p-6">
          <h2 class="text-xl font-bold text-fg-primary mb-4">
            Technology
          </h2>
          <p class="text-fg-secondary leading-relaxed mb-4">
            Built with modern web technologies for optimal performance:
          </p>
          <div class="flex flex-wrap gap-2">
            <TechBadge>Solid.js</TechBadge>
            <TechBadge>Tailwind CSS v4</TechBadge>
            <TechBadge>Vite</TechBadge>
            <TechBadge>TypeScript</TechBadge>
            <TechBadge>FastAPI</TechBadge>
            <TechBadge>PostgreSQL</TechBadge>
          </div>
        </section>
      </div>
    </div>
  );
}

function FeatureItem(props: { children: string }) {
  return (
    <li class="flex items-center gap-3">
      <span class="text-accent-primary">→</span>
      {props.children}
    </li>
  );
}

function TechBadge(props: { children: string }) {
  return (
    <span class="tag">
      {props.children}
    </span>
  );
}

export default About;
