import type { BackendMode, DepthMode } from "./command-spec";
import type { ResolvedProfile } from "./profile";
import type { FreshnessInfo, SectionResult, Diagnostic } from "./result";
import type { CommandRunner } from "./runner";
import type { ResolvedWindow } from "./window";

export interface ProviderCommandOptions {
  profile: ResolvedProfile;
  timeoutSeconds: number;
  window: ResolvedWindow | null;
  compareWindow?: ResolvedWindow | null;
  depth: DepthMode;
  backend: BackendMode;
  posterId?: string | null;
  lineageId?: string | null;
  runner?: CommandRunner;
  fetchImpl?: typeof fetch;
  now?: Date;
}

export interface ProviderExecution {
  section: SectionResult;
  summary: string;
  data: Record<string, unknown>;
  warnings: Diagnostic[];
  freshness: FreshnessInfo;
}
