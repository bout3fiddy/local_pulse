// Makes this file a module so `declare module` below is a module
// augmentation (merges with solid-js types) rather than an ambient
// module declaration (which would replace them entirely).
export {};

declare global {
  const __LP_BUILD_ID__: string;
}

// Hanko web component JSX declarations for SolidJS
declare module 'solid-js' {
  namespace JSX {
    interface IntrinsicElements {
      'hanko-auth': Record<string, unknown>;
      'hanko-profile': Record<string, unknown>;
      'hanko-events': Record<string, unknown>;
    }
  }
}
