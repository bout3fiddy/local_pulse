import { createSignal } from 'solid-js';
import Header from './components/Header';
import Hero from './components/Hero';
import FeaturedEvent from './components/FeaturedEvent';
import PosterGrid from './components/PosterGrid';
import FilterPills from './components/FilterPills';
import Footer from './components/Footer';
import { events, featuredEvent, filterOptions } from './data';

export default function App() {
  const [selectedFilter, setSelectedFilter] = createSignal('All');

  const scrollToEvents = () => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  const handlePublish = () => {
    alert('Publish modal would open here');
  };

  return (
    <div class="min-h-screen pt-16">
      <Header onPublish={handlePublish} />
      <Hero onExplore={scrollToEvents} onPublish={handlePublish} />

      <main id="events" class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-12 pb-12">
        <div class="flex flex-col gap-12">
          <section class="w-full">
            <FeaturedEvent event={featuredEvent} />
          </section>

          <section class="w-full">
            <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-8">
              <h2 class="font-display text-xl font-bold uppercase tracking-wide text-text-light">Upcoming Events</h2>
              <FilterPills
                options={filterOptions}
                selected={selectedFilter()}
                onSelect={setSelectedFilter}
              />
            </div>

            <PosterGrid events={events} />
          </section>
        </div>
      </main>

      <Footer />
    </div>
  );
}
