const TERMINAL_PI_EVENTS = new Set(['agent_end', 'turn_end']);

function redactUserMessage(message) {
  if (!message || message.role !== 'user') return message;
  return {
    ...message,
    content: [{ type: 'text', text: '[redacted user inputs]' }],
  };
}

function sanitizeMessage(message) {
  if (!message) return message;
  const redacted = redactUserMessage(message);
  return redacted;
}

function sanitizeEventPayload(event) {
  if (!event || typeof event !== 'object') return event;
  const cloned = { ...event };
  if (cloned.message?.content) {
    cloned.message = sanitizeMessage(cloned.message);
  }
  if (Array.isArray(cloned.messages)) {
    cloned.messages = cloned.messages.map(sanitizeMessage);
  }
  return cloned;
}

function normalizePiEvent(event) {
  if (!event || typeof event !== 'object') return null;
  const sanitized = sanitizeEventPayload(event);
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

function parsePiJsonl(input) {
  const lines = input.split(/\r?\n/).filter(Boolean);
  const events = [];
  let sessionId = null;

  for (const line of lines) {
    let payload = null;
    try {
      payload = JSON.parse(line);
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
