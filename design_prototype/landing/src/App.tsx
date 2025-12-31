import { createSignal, createMemo } from 'solid-js';
import Header from './components/Header';
import Hero from './components/Hero';
import FeaturedCarousel from './components/FeaturedCarousel';
import HowItWorks from './components/HowItWorks';
import PaginatedGrid from './components/PaginatedGrid';
import FilterSection from './components/FilterSection';
import PulseScriptShowcase from './components/PulseScriptShowcase';
import Newsletter from './components/Newsletter';
import Footer from './components/Footer';
import EventModal from './components/EventModal';
import { events, featuredEvents, typeFilters, cityFilters, type EventData } from './data';

export default function App() {
  const [selectedType, setSelectedType] = createSignal('All Types');
  const [selectedCity, setSelectedCity] = createSignal('All Cities');
  const [selectedEvent, setSelectedEvent] = createSignal<EventData | null>(null);

  const filteredEvents = createMemo(() => {
    return events.filter(event => {
      const typeMatch = selectedType() === 'All Types' || event.type === selectedType();
      const cityMatch = selectedCity() === 'All Cities' || event.city === selectedCity();
      return typeMatch && cityMatch;
    });
  });

  const scrollToEvents = () => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  const handlePublish = () => {
    alert('Publish modal would open here');
  };

  const handleEventClick = (event: EventData) => {
    setSelectedEvent(event);
  };

  const handleCloseModal = () => {
    setSelectedEvent(null);
  };

  return (
    <div class="min-h-screen pt-16">
      <Header onPublish={handlePublish} />
      <Hero onExplore={scrollToEvents} onPublish={handlePublish} />

      <HowItWorks />

      <section class="py-16">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <FeaturedCarousel events={featuredEvents} onClick={handleEventClick} />
        </div>
      </section>

      <main id="events" class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4 pb-12">
        <div class="flex flex-col gap-12">

          <section class="w-full">
            <div class="flex flex-col gap-4 mb-8">
              <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <h2 class="section-header">Upcoming Events</h2>
                <span class="text-sm text-text-muted">
                  {filteredEvents().length} event{filteredEvents().length !== 1 ? 's' : ''}
                </span>
              </div>
              <FilterSection
                typeFilters={typeFilters}
                cityFilters={cityFilters}
                selectedType={selectedType()}
                selectedCity={selectedCity()}
                onTypeSelect={setSelectedType}
                onCitySelect={setSelectedCity}
              />
            </div>

            <PaginatedGrid
              events={filteredEvents()}
              onEventClick={handleEventClick}
              itemsPerPage={6}
            />
          </section>
        </div>
      </main>

      <PulseScriptShowcase />
      <Newsletter />
      <Footer />

      <EventModal event={selectedEvent()} onClose={handleCloseModal} />
    </div>
  );
}
