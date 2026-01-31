const STATUS_ORDER = ['queued', 'processing', 'compiling', 'compiled', 'failed'];

function normalizeStatus(value) {
  if (!value) return 'queued';
  const lowered = String(value).toLowerCase();
  return STATUS_ORDER.includes(lowered) ? lowered : 'queued';
}

function applyEventToStatus(currentStatus, event) {
  const status = normalizeStatus(currentStatus);
  if (!event || !event.type) return status;

  switch (event.type) {
    case 'run_started':
      return 'queued';
    case 'agent_started':
    case 'turn_started':
    case 'tool_started':
    case 'tool_finished':
    case 'llm_message':
      return status === 'queued' ? 'processing' : status;
    case 'run_finished':
      return status === 'failed' ? status : 'compiling';
    default:
      return status;
  }
}

export { applyEventToStatus, normalizeStatus, STATUS_ORDER };
