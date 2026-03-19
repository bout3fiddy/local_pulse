import type { Setter } from 'solid-js';

export function storeSignalValue<T>(setter: Setter<T>, value: T): void {
  setter(() => value);
}
