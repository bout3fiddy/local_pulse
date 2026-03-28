declare const __LP_BUILD_ID__: string;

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
