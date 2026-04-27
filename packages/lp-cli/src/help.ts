import { renderHelpById } from "./docs/render-help";
import { colorizeHelp, makeStyles } from "./lib/render";
import { getColorEnabled } from "./lib/runtime";

/**
 * CLI help strings are rendered from structured metadata in `src/docs/`. This
 * file is a thin pass-through — do not edit help text here. To change what a
 * command prints, edit `src/docs/commands.ts` (`helpText` field on the matching
 * COMMANDS entry). The render-help snapshot test (`src/docs/render-help.test.ts`)
 * locks output byte-for-byte: those tests run in non-TTY context, where
 * `getColorEnabled()` defaults to `false` and `colorizeHelp` is the identity,
 * so the byte-for-byte assertion still holds.
 */
const help = (id: string): string =>
  colorizeHelp(renderHelpById(id), makeStyles(getColorEnabled()));

export const rootHelp = (): string => help("root");

export const configHelp = (): string => help("config");

export const authHelp = (): string => help("auth");

export const authLoginHelp = (): string => help("auth.login");

export const eventsHelp = (): string => help("events");

export const publishHelp = (): string => help("events.publish");

export const searchHelp = (): string => help("events.search");

export const editHelp = (): string => help("events.edit");

export const draftsHelp = (): string => help("drafts");

export const draftsListHelp = (): string => help("drafts.list");

export const draftsCreateHelp = (): string => help("drafts.create");

export const draftsEditHelp = (): string => help("drafts.edit");

export const draftsGuideHelp = (): string => help("drafts.guide");

export const draftsLintHelp = (): string => help("drafts.lint");

export const draftsDeleteHelp = (): string => help("drafts.delete");
