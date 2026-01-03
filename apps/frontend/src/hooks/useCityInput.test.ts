import { createRoot } from 'solid-js';
import { describe, expect, it } from 'vitest';
import { useCityInput } from './useCityInput';


describe('useCityInput', () => {
  it('adds unique cities and enforces max limit', () => {
    createRoot((dispose) => {
      const hook = useCityInput({ maxCities: 2 });

      hook.setCityInput('Amsterdam');
      hook.addCity();

      hook.setCityInput('Amsterdam');
      hook.addCity();

      hook.setCityInput('Berlin');
      hook.addCity();
      expect(hook.cityInput()).toBe('');

      hook.setCityInput('Paris');
      hook.addCity();

      expect(hook.cities()).toEqual(['Amsterdam', 'Berlin']);

      dispose();
    });
  });

  it('removes cities', () => {
    createRoot((dispose) => {
      const hook = useCityInput({ maxCities: 5 });

      hook.setCities(['Amsterdam', 'Berlin']);
      hook.removeCity('Amsterdam');

      expect(hook.cities()).toEqual(['Berlin']);

      dispose();
    });
  });
});
