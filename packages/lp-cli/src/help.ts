import { renderHelpById } from "./docs/render-help";
import { colorizeHelp, currentStyles } from "./lib/render";

const help = (id: string): string =>
  colorizeHelp(renderHelpById(id), currentStyles());

export const rootHelp = (): string => help("root");
export const citiesHelp = (): string => help("cities");
export const eventsHelp = (): string => help("events");
export const eventsListHelp = (): string => help("events.list");
export const showHelp = (): string => help("events.show");
export const configHelp = (): string => help("config");
