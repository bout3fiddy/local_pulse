type AgentStatus = 'queued' | 'processing' | 'compiling' | 'compiled' | 'failed';

type EventLike = {
  type?: string;
};

const STATUS_ORDER: AgentStatus[] = ['queued', 'processing', 'compiling', 'compiled', 'failed'];

function normalizeStatus(value: string | null | undefined): AgentStatus {
  if (!value) return 'queued';
  const lowered = String(value).toLowerCase();
  return STATUS_ORDER.includes(lowered as AgentStatus) ? (lowered as AgentStatus) : 'queued';
}

function applyEventToStatus(
  currentStatus: string | null | undefined,
  event: EventLike | null | undefined
): AgentStatus {
  const status = normalizeStatus(currentStatus || 'queued');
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
export type { AgentStatus };
