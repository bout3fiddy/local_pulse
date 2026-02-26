import type { Tokens } from 'marked';

export type InlineParser = (tokens: Tokens.Generic[]) => string;
export type BlockParser = (tokens: Tokens.Generic[]) => string;

type InlineRendererThis = { parser: { parseInline: InlineParser } };
type BlockRendererThis = { parser: { parse: BlockParser } };

function getInlineParserFromRendererContext(rendererContext: InlineRendererThis): InlineParser {
  return rendererContext.parser.parseInline.bind(rendererContext.parser);
}

function getBlockParserFromRendererContext(rendererContext: BlockRendererThis): BlockParser {
  return rendererContext.parser.parse.bind(rendererContext.parser);
}

export function withInlineParser<TToken>(
  renderToken: (token: TToken, parseInline: InlineParser) => string
): (this: InlineRendererThis, token: TToken) => string {
  return function inlineRenderer(this: InlineRendererThis, token: TToken): string {
    return renderToken(token, getInlineParserFromRendererContext(this));
  };
}

export function withInlineParserAndContext<TToken, TContext>(
  renderToken: (token: TToken, parseInline: InlineParser, context: TContext) => string,
  context: TContext
): (this: InlineRendererThis, token: TToken) => string {
  return function inlineContextRenderer(this: InlineRendererThis, token: TToken): string {
    return renderToken(token, getInlineParserFromRendererContext(this), context);
  };
}

export function withBlockParser<TToken>(
  renderToken: (token: TToken, parseBlock: BlockParser) => string
): (this: BlockRendererThis, token: TToken) => string {
  return function blockRenderer(this: BlockRendererThis, token: TToken): string {
    return renderToken(token, getBlockParserFromRendererContext(this));
  };
}
