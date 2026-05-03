import { renderHelpById } from "./docs/render-help";
import { colorizeHelp, currentStyles } from "./lib/render";

// Pass-through renderer. Help text lives in src/docs/commands.ts;
// snapshot tests run non-TTY so `colorizeHelp` is the identity there.
const help = (id: string): string =>
  colorizeHelp(renderHelpById(id), currentStyles());

export const rootHelp = (): string => help("root");

export const configHelp = (): string => help("config");

export const authHelp = (): string => help("auth");

export const authLoginHelp = (): string => help("auth.login");

export const eventsHelp = (): string => help("events");

export const publishHelp = (): string => help("events.publish");

export const searchHelp = (): string => help("events.search");

export const showHelp = (): string => help("events.show");

export const editHelp = (): string => help("events.edit");

export const draftsHelp = (): string => help("drafts");

export const draftsListHelp = (): string => help("drafts.list");

export const draftsCreateHelp = (): string => help("drafts.create");

export const draftsEditHelp = (): string => help("drafts.edit");

export const draftsSchemaHelp = (): string => help("drafts.schema");

export const draftsLintHelp = (): string => help("drafts.lint");

export const draftsDeleteHelp = (): string => help("drafts.delete");

export const draftsPublishHelp = (): string => help("drafts.publish");
