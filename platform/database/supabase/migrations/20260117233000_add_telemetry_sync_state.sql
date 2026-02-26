create table if not exists telemetry_sync_state (
  id integer primary key default 1,
  status text not null default 'idle',
  started_at timestamptz,
  finished_at timestamptz,
  last_success_at timestamptz,
  requested_by text,
  error_message text,
  rollup_result jsonb,
  parquet_result jsonb,
  updated_at timestamptz not null default now(),
  constraint telemetry_sync_state_singleton check (id = 1),
  constraint telemetry_sync_state_status check (status in ('idle', 'running', 'success', 'failed'))
);

alter table telemetry_sync_state enable row level security;
