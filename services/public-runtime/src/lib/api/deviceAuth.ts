/**
 * Device-code approval — `/api/auth/device/approve` client.
 *
 * Used exclusively by the `DeviceApprovalCard` on `/dev?user_code=...`.
 * The actual `lp_cli_*` token is minted server-side and handed back to
 * the polling CLI; the SPA never sees the token, only confirms approval.
 */

import { DEVICE_CODE_PATHS, normalizeUserCode } from "@localpulse/api-contracts";

import { api } from "./client";
import { requireAuthHeadersFromToken } from "./session";

export interface ApproveDeviceCodeResponse {
  ok: true;
  user_code: string;
}

export async function approveDeviceCode(
  userCode: string,
  accessToken: string,
): Promise<ApproveDeviceCodeResponse> {
  return api.post<ApproveDeviceCodeResponse>(
    DEVICE_CODE_PATHS.APPROVE,
    { user_code: normalizeUserCode(userCode) },
    { headers: requireAuthHeadersFromToken(accessToken) },
  );
}
