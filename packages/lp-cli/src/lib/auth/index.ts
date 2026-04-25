export {
  buildPairingAwareAuthEnvelope,
  buildPairingRequiredEnvelope,
  pendingIsValid,
} from "./auth-remedy";

export type { StoredCredentials } from "./credentials";
export {
  deleteCredentials,
  getCredentialsPath,
  isMissingFileError,
  loadStoredCredentials,
  resolveApiUrl,
  resolveToken,
  saveCredentials,
} from "./credentials";

export type {
  DeviceFlowOptions,
  DeviceFlowResult,
  PollOutcome,
} from "./device-flow";
export {
  issueDeviceCode,
  loginWithDeviceFlow,
  pollDeviceToken,
} from "./device-flow";

export type { EnsureAuthOptions } from "./ensure-auth";
export {
  LOCAL_BYPASS_TOKEN,
  ensureAuthenticatedToken,
} from "./ensure-auth";

export type { LoginResult } from "./login";
export { loginWithToken } from "./login";

export type { PendingDevice } from "./pending-device";
export {
  deletePendingDevice,
  getPendingDevicePath,
  loadPendingDevice,
  savePendingDevice,
} from "./pending-device";

export { isLikelyCliToken } from "./token";
