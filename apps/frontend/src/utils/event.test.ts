import { describe, it, expect } from 'vitest';
import {
  getDisplayLocation,
  getEventType,
  createSlug,
  stripTitleFromMarkdown,
  getAccentColor,
  createEventSlug,
  findEventBySlug,
} from './event';
import type { EventSummary } from '@/types/event';

describe('event utils', () => {
  describe('createSlug', () => {
    it('converts text to lowercase slug', () => {
      expect(createSlug('Hello World')).toBe('hello-world');
    });

    it('removes special characters', () => {
      expect(createSlug('Event @ The Club!')).toBe('event-the-club');
    });

    it('normalizes accented characters', () => {
      expect(createSlug('Café München')).toBe('cafe-munchen');
    });

    it('respects max length', () => {
      const longText = 'This is a very long event title that should be truncated';
      const result = createSlug(longText, 20);
      
      expect(result.length).toBeLessThanOrEqual(20);
    });

    it('removes leading and trailing hyphens', () => {
      expect(createSlug('---Hello---')).toBe('hello');
    });

    it('returns empty string for empty input', () => {
      expect(createSlug('')).toBe('');
    });
  });

  describe('getDisplayLocation', () => {
    it('returns venue_city in uppercase when available', () => {
      const event = { venue_city: 'amsterdam' } as EventSummary;
      expect(getDisplayLocation(event)).toBe('AMSTERDAM');
    });

    it('falls back to venue_name when no city', () => {
      const event = { venue_name: 'De School' } as EventSummary;
      expect(getDisplayLocation(event)).toBe('DE SCHOOL');
    });

    it('extracts city from location string', () => {
      const event = { location: 'Street 123, Amsterdam' } as EventSummary;
      expect(getDisplayLocation(event)).toBe('AMSTERDAM');
    });

    it('returns null when no location data', () => {
      const event = {} as EventSummary;
      expect(getDisplayLocation(event)).toBeNull();
    });
  });

  describe('getEventType', () => {
    it('returns event_type from vision_context', () => {
      const event = { 
        vision_context: { event_type: 'Concert' } 
      } as EventSummary;
      
      expect(getEventType(event)).toBe('Concert');
    });

    it('falls back to overall_theme', () => {
      const event = { overall_theme: 'Electronic Music' } as EventSummary;
      expect(getEventType(event)).toBe('Electronic Music');
    });

    it('returns null when no type available', () => {
      const event = {} as EventSummary;
      expect(getEventType(event)).toBeNull();
    });
  });

  describe('stripTitleFromMarkdown', () => {
    it('removes H1 title from markdown', () => {
      const markdown = '# Event Title\n\nSome content here.';
      const result = stripTitleFromMarkdown(markdown);
      
      expect(result).not.toContain('# Event Title');
      expect(result).toContain('Some content here.');
    });

    it('preserves content when no title', () => {
      const markdown = 'Just some content.';
      expect(stripTitleFromMarkdown(markdown)).toBe('Just some content.');
    });
  });

  describe('getAccentColor', () => {
    it('returns default color for null event type', () => {
      expect(getAccentColor(null)).toBe('var(--color-accent-cyan)');
    });

    it('returns consistent color for same event type', () => {
      const color1 = getAccentColor('Electronic');
      const color2 = getAccentColor('Electronic');
      
      expect(color1).toBe(color2);
    });

    it('returns different colors for different event types', () => {
      const color1 = getAccentColor('Electronic');
      const color2 = getAccentColor('Jazz');
      
      expect(color1).not.toBe(color2);
    });

    it('is case insensitive', () => {
      const color1 = getAccentColor('ELECTRONIC');
      const color2 = getAccentColor('electronic');
      
      expect(color1).toBe(color2);
    });
  });

  describe('createEventSlug', () => {
    it('creates slug from title', () => {
      const event = { 
        poster_id: 'abc123',
        title: 'Summer Festival' 
      } as EventSummary;
      
      expect(createEventSlug(event)).toBe('summer-festival');
    });

    it('includes city when available', () => {
      const event = { 
        poster_id: 'abc123',
        title: 'Summer Festival',
        venue_city: 'Amsterdam'
      } as EventSummary;
      
      expect(createEventSlug(event)).toBe('amsterdam-summer-festival');
    });

    it('falls back to poster_id when no title', () => {
      const event = { 
        poster_id: 'abc123',
        title: '' 
      } as EventSummary;
      
      expect(createEventSlug(event)).toBe('abc123');
    });
  });

  describe('findEventBySlug', () => {
    const events: EventSummary[] = [
      { poster_id: '1', title: 'Event One', venue_city: 'Amsterdam' },
      { poster_id: '2', title: 'Event Two', venue_city: 'Rotterdam' },
    ] as EventSummary[];

    it('finds event by matching slug', () => {
      const result = findEventBySlug(events, 'amsterdam-event-one');
      
      expect(result?.poster_id).toBe('1');
    });

    it('returns null for non-matching slug', () => {
      expect(findEventBySlug(events, 'unknown-event')).toBeNull();
    });

    it('returns null for empty slug', () => {
      expect(findEventBySlug(events, '')).toBeNull();
    });
  });
});
