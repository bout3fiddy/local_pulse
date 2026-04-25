import { renderHelpById } from "./docs/render-help";

/**
 * CLI help strings are rendered from structured metadata in `src/docs/`. This
 * file is a thin pass-through — do not edit help text here. To change what a
 * command prints, edit `src/docs/commands.ts` (`helpText` field on the matching
 * COMMANDS entry). The render-help snapshot test (`src/docs/render-help.test.ts`)
 * locks output byte-for-byte.
 */

export const rootHelp = (): string => renderHelpById("root");

export const configHelp = (): string => renderHelpById("config");

export const authHelp = (): string => renderHelpById("auth");

export const authLoginHelp = (): string => renderHelpById("auth.login");

export const eventsHelp = (): string => renderHelpById("events");

export const publishHelp = (): string => renderHelpById("events.publish");

export const searchHelp = (): string => renderHelpById("events.search");

export const editHelp = (): string => renderHelpById("events.edit");

export const draftsHelp = (): string => renderHelpById("drafts");

export const draftsListHelp = (): string => renderHelpById("drafts.list");

export const draftsCreateHelp = (): string => renderHelpById("drafts.create");

export const draftsEditHelp = (): string => renderHelpById("drafts.edit");

export const draftsGuideHelp = (): string => renderHelpById("drafts.guide");

export const draftsLintHelp = (): string => renderHelpById("drafts.lint");

export const draftsDeleteHelp = (): string => renderHelpById("drafts.delete");
