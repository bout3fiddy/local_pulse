import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it } from 'vitest';
import type { ExpansionState } from './expansion';
import type { EventSummary } from './event';

/**
 * Type-level and behavioral tests for the ExpansionState data clump interface.
 *
 * These tests verify that the interface correctly groups the four expansion
 * state accessors and that concrete values satisfy the contract.
 */

const buildEvent = (posterId: string): EventSummary => ({
  poster_id: posterId,
  title: `Event ${posterId}`,
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: `/api/posters/${posterId}.jpg`,
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

describe('ExpansionState interface', () => {
  it('accepts SolidJS signals as accessor fields', () => {
    createRoot((dispose) => {
      const [expandedEvent] = createSignal<EventSummary | null>(null);
      const [expansionSource] = createSignal<'grid' | 'featured' | null>(null);
      const [expansionAnchor] = createSignal(null);
      const [closing] = createSignal(false);

      const state: ExpansionState = {
        expandedEvent,
        expansionSource,
        expansionAnchor,
        closing,
      };

      expect(state.expandedEvent()).toBeNull();
      expect(state.expansionSource()).toBeNull();
      expect(state.expansionAnchor()).toBeNull();
      expect(state.closing()).toBe(false);

      dispose();
    });
  });

  it('correctly reflects signal updates through accessors', () => {
    createRoot((dispose) => {
      const event = buildEvent('test-1');
      const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
      const [expansionSource, setExpansionSource] = createSignal<'grid' | 'featured' | null>(null);
      const [expansionAnchor] = createSignal(null);
      const [closing, setClosing] = createSignal(false);

      const state: ExpansionState = {
        expandedEvent,
        expansionSource,
        expansionAnchor,
        closing,
      };

      setExpandedEvent(event);
      setExpansionSource('grid');
      setClosing(true);

      expect(state.expandedEvent()).toEqual(event);
      expect(state.expansionSource()).toBe('grid');
      expect(state.closing()).toBe(true);

      dispose();
    });
  });

  it('supports featured expansion source', () => {
    createRoot((dispose) => {
      const [expandedEvent] = createSignal<EventSummary | null>(null);
      const [expansionSource] = createSignal<'grid' | 'featured' | null>('featured');
      const [expansionAnchor] = createSignal(null);
      const [closing] = createSignal(false);

      const state: ExpansionState = {
        expandedEvent,
        expansionSource,
        expansionAnchor,
        closing,
      };

      expect(state.expansionSource()).toBe('featured');

      dispose();
    });
  });
});
