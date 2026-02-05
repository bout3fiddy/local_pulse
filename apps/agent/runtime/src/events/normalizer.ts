type PiMessageContent = {
  type?: string;
  text?: string;
  [key: string]: unknown;
};

type PiMessage = {
  role?: string;
  content?: PiMessageContent[];
  [key: string]: unknown;
};

type PiEvent = {
  type?: string;
  id?: string;
  message?: PiMessage;
  messages?: PiMessage[];
  [key: string]: unknown;
};

type NormalizedEvent = {
  type: string;
  sessionId?: string | null;
  payload: PiEvent;
};

const TERMINAL_PI_EVENTS = new Set<string>(['agent_end', 'turn_end']);

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null;
}

function redactUserMessage(message: PiMessage | null | undefined): PiMessage | null | undefined {
  if (!message || message.role !== 'user') return message;
  return {
    ...message,
    content: [{ type: 'text', text: '[redacted user inputs]' }],
  };
}

function sanitizeMessage(message: PiMessage | null | undefined): PiMessage | null | undefined {
  if (!message) return message;
  return redactUserMessage(message);
}

function sanitizeEventPayload(event: unknown): PiEvent | null {
  if (!isRecord(event)) return null;
  const cloned = { ...event } as PiEvent;
  if (cloned.message?.content) {
    cloned.message = sanitizeMessage(cloned.message);
  }
  if (Array.isArray(cloned.messages)) {
    cloned.messages = cloned.messages.map((entry) => sanitizeMessage(entry));
  }
  return cloned;
}

function normalizePiEvent(event: unknown): NormalizedEvent | null {
  const sanitized = sanitizeEventPayload(event);
  if (!sanitized) return null;
  const eventType = sanitized.type;
  switch (eventType) {
    case 'session':
      return { type: 'run_started', sessionId: sanitized.id ?? null, payload: sanitized };
    case 'agent_start':
      return { type: 'agent_started', payload: sanitized };
    case 'agent_end':
      return { type: 'run_finished', payload: sanitized };
    case 'turn_start':
      return { type: 'turn_started', payload: sanitized };
    case 'turn_end':
      return { type: 'turn_finished', payload: sanitized };
    case 'message_start':
      return { type: 'llm_started', payload: sanitized };
    case 'message_update':
    case 'message_end':
      return { type: 'llm_message', payload: sanitized };
    case 'tool_execution_start':
      return { type: 'tool_started', payload: sanitized };
    case 'tool_execution_update':
    case 'tool_execution_end':
      return { type: 'tool_finished', payload: sanitized };
    case 'user_message':
      return { type: 'user_message', payload: sanitized };
    case 'assistant_start':
      return { type: 'llm_started', payload: sanitized };
    case 'assistant_message':
      return { type: 'llm_message', payload: sanitized };
    case 'token_usage':
      return { type: 'token_usage', payload: sanitized };
    default:
      return null;
  }
}

function parsePiJsonl(input: string): { sessionId: string | null; events: NormalizedEvent[] } {
  const lines = input.split(/\r?\n/).filter(Boolean);
  const events: NormalizedEvent[] = [];
  let sessionId: string | null = null;

  for (const line of lines) {
    let payload: PiEvent | null = null;
    try {
      payload = JSON.parse(line) as PiEvent;
    } catch {
      continue;
    }
    if (payload?.type === 'session' && payload.id) {
      sessionId = payload.id;
    }
    const normalized = normalizePiEvent(payload);
    if (normalized) {
      events.push(normalized);
    }
  }

  return { sessionId, events };
}

export { normalizePiEvent, parsePiJsonl, TERMINAL_PI_EVENTS };
