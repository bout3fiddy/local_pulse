import { Accessor, createSignal } from 'solid-js';

interface UseCityInputOptions {
  maxCities: number;
  onFocusInput?: () => void;
  initialCities?: string[];
}

interface UseCityInputReturn {
  cities: Accessor<string[]>;
  cityInput: Accessor<string>;
  setCityInput: (value: string) => void;
  setCities: (value: string[]) => void;
  addCity: (value?: string) => void;
  removeCity: (value: string) => void;
  handleCityKeyDown: (event: KeyboardEvent) => void;
}

function normalizeCityValue(value: string): string {
  return value.trim();
}

function isDuplicateCity(cities: string[], next: string): boolean {
  const target = next.toLowerCase();
  return cities.some((city) => city.toLowerCase() === target);
}

export function useCityInput(options: UseCityInputOptions): UseCityInputReturn {
  const maxCities = options.maxCities;
  const [cities, setCities] = createSignal<string[]>(options.initialCities ?? []);
  const [cityInput, setCityInputSignal] = createSignal('');

  const focusInput = () => {
    options.onFocusInput?.();
  };

  const setCityInput = (value: string) => {
    setCityInputSignal(value);
  };

  const addCity = (value?: string) => {
    const rawValue = value ?? cityInput();
    const trimmed = normalizeCityValue(rawValue);
    if (!trimmed) return;
    if (cities().length >= maxCities) return;
    if (isDuplicateCity(cities(), trimmed)) return;

    setCities((prev) => [...prev, trimmed]);
    setCityInputSignal('');
    focusInput();
  };

  const removeCity = (value: string) => {
    setCities((prev) => prev.filter((city) => city !== value));
    focusInput();
  };

  const handleCityKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault();
      addCity();
      return;
    }

    if (event.key === 'Backspace' && !cityInput() && cities().length > 0) {
      const currentCities = cities();
      removeCity(currentCities[currentCities.length - 1]);
    }
  };

  return {
    cities,
    cityInput,
    setCityInput,
    setCities,
    addCity,
    removeCity,
    handleCityKeyDown,
  };
}
