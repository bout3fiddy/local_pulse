-- Seed data for Local Pulse local development
-- This runs after migrations when using `supabase db reset`

-- Insert common event types
INSERT INTO event_types_registry (event_type, display_name, description, category) VALUES
    ('concert', 'Concert', 'Live music performance', 'music'),
    ('dj_set', 'DJ Set', 'Electronic music performance', 'music'),
    ('club_night', 'Club Night', 'Nightclub event', 'music'),
    ('festival', 'Festival', 'Multi-day music or cultural event', 'music'),
    ('exhibition', 'Exhibition', 'Art or cultural exhibition', 'art'),
    ('theater', 'Theater', 'Theatrical performance', 'performing_arts'),
    ('comedy', 'Comedy', 'Stand-up or comedy show', 'performing_arts'),
    ('workshop', 'Workshop', 'Educational or creative workshop', 'education'),
    ('lecture', 'Lecture', 'Educational talk or presentation', 'education'),
    ('market', 'Market', 'Pop-up market or fair', 'community'),
    ('meetup', 'Meetup', 'Community gathering', 'community'),
    ('party', 'Party', 'Social gathering or celebration', 'social')
ON CONFLICT (event_type) DO NOTHING;
