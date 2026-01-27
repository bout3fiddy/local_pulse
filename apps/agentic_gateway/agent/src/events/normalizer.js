const TERMINAL_PI_EVENTS = new Set(['agent_end', 'turn_end']);

function normalizePiEvent(event) {
  if (!event || typeof event !== 'object') return null;
  const eventType = event.type;
  switch (eventType) {
    case 'session':
      return { type: 'run_started', sessionId: event.id ?? null, payload: event };
    case 'agent_start':
      return { type: 'agent_started', payload: event };
    case 'agent_end':
      return { type: 'run_finished', payload: event };
    case 'turn_start':
      return { type: 'turn_started', payload: event };
    case 'turn_end':
      return { type: 'turn_finished', payload: event };
    case 'message_start':
      return { type: 'llm_started', payload: event };
    case 'message_update':
    case 'message_end':
      return { type: 'llm_message', payload: event };
    case 'tool_execution_start':
      return { type: 'tool_started', payload: event };
    case 'tool_execution_update':
    case 'tool_execution_end':
      return { type: 'tool_finished', payload: event };
    case 'user_message':
      return { type: 'user_message', payload: event };
    case 'assistant_start':
      return { type: 'llm_started', payload: event };
    case 'assistant_message':
      return { type: 'llm_message', payload: event };
    case 'token_usage':
      return { type: 'token_usage', payload: event };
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
