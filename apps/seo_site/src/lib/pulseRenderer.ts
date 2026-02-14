import { marked } from "marked";
import sanitizeHtml from "sanitize-html";

const PULSE_ALLOWED_TAGS = [
  ...(sanitizeHtml.defaults.allowedTags ?? []),
  "img",
  "h1",
  "h2",
  "h3",
  "span",
  "section",
  "time",
];

const PULSE_ALLOWED_ATTRIBUTES: sanitizeHtml.IOptions["allowedAttributes"] = {
  ...sanitizeHtml.defaults.allowedAttributes,
  "*": ["class", "id", "data-field", "data-entity-type", "data-entity-name", "data-origin"],
  a: ["href", "name", "target", "rel", "title", "class"],
  img: ["src", "alt", "loading", "decoding", "class", "width", "height"],
  div: ["class", "id", "data-field", "data-origin", "data-event-type"],
  span: ["class", "id", "data-field"],
  time: ["datetime", "class"],
};

marked.setOptions({
  gfm: true,
  breaks: false,
});

export function renderPulseScript(markdown: string | null | undefined): string {
  if (!markdown || !markdown.trim()) {
    return "";
  }

  const rendered = marked.parse(markdown) as string;
  return sanitizeHtml(rendered, {
    allowedTags: PULSE_ALLOWED_TAGS,
    allowedAttributes: PULSE_ALLOWED_ATTRIBUTES,
    allowedSchemes: ["http", "https", "mailto", "tel"],
    allowProtocolRelative: false,
  });
}
