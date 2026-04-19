/**
 * R2-backed {@link AvatarStorageClient}. Thin adapter over the shared R2
 * client for the avatar upload + signed-read path.
 */

import { GetObjectCommand, PutObjectCommand } from "@aws-sdk/client-s3";
import { getSignedUrl } from "@aws-sdk/s3-request-presigner";

import type { AvatarStorageClient } from "../services/users/avatar";
import { getR2Client } from "./r2-shared";

export const r2AvatarClient: AvatarStorageClient = {
  async putObject({ bucket, key, body, contentType }) {
    await getR2Client().send(
      new PutObjectCommand({
        Bucket: bucket,
        Key: key,
        Body: body,
        ContentType: contentType,
      }),
    );
  },
  async signedGetUrl({ bucket, key, ttlSeconds }) {
    return getSignedUrl(
      getR2Client(),
      new GetObjectCommand({ Bucket: bucket, Key: key }),
      { expiresIn: ttlSeconds },
    );
  },
};
