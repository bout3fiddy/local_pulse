import { canonicalContentType } from "@localpulse/api-contracts";
import {
  buildDraftImageDerivatives,
  buildDraftImagePreview,
  buildDraftVideoPreview,
  type DraftDerivative,
  type DraftPreview,
} from "../media-preview";
import { transcodeVideo } from "../../../shared/video-transcoder";
import type { MediaType } from "../media-limits";

export interface TranscodedOutput {
  readonly bytes: Uint8Array;
  readonly ext: string;
  readonly contentType: string;
}

export interface MediaArtifacts {
  readonly transcoded: TranscodedOutput | null;
  readonly preview: DraftPreview | null;
  readonly derivatives: readonly DraftDerivative[];
  readonly uploadBytes: Uint8Array;
  readonly uploadExt: string;
  /** Derived from the validated extension — we never trust the client
   * multipart `Content-Type` header. */
  readonly uploadContentType: string;
}

interface BuildArgs {
  readonly bytes: Uint8Array;
  readonly ext: string;
  readonly mediaType: MediaType;
  readonly file: File;
  readonly settings: {
    readonly ffmpegPath: string;
    readonly videoTranscodeMaxWidth: number;
    readonly videoTranscodeMaxHeight: number;
    readonly videoTranscodeCrf: number;
    readonly videoTranscodePreset: string;
    readonly videoTranscodeAudioBitrate: string;
    readonly maxVideoUploadBytes: number;
    readonly videoPosterFrameOffsetSeconds: number;
  };
}

/**
 * Run transcode (video only) + preview encoding + responsive derivatives
 * in parallel. Preview always uses the original bytes, not the transcoded
 * copy, so the poster frame matches what the uploader saw.
 */
export async function buildMediaArtifacts(args: BuildArgs): Promise<MediaArtifacts> {
  const transcodePromise = args.mediaType === "video"
    ? buildVideoTranscode(args)
    : Promise.resolve(null);

  const previewPromise = args.mediaType === "image"
    ? buildDraftImagePreview(args.bytes)
    : args.mediaType === "video"
      ? buildDraftVideoPreview(args.bytes, args.settings.videoPosterFrameOffsetSeconds)
      : Promise.resolve(null);

  const derivativesPromise = args.mediaType === "image"
    ? buildDraftImageDerivatives(args.bytes)
    : Promise.resolve([] as const);

  const [transcoded, preview, derivatives] = await Promise.all([
    transcodePromise,
    previewPromise,
    derivativesPromise,
  ]);

  const uploadBytes = transcoded?.bytes ?? args.bytes;
  const uploadExt = transcoded?.ext ?? args.ext;
  const uploadContentType = transcoded?.contentType ?? safeCanonicalContentType(uploadExt);

  return {
    transcoded,
    preview,
    derivatives: derivatives as readonly DraftDerivative[],
    uploadBytes,
    uploadExt,
    uploadContentType,
  };
}

async function buildVideoTranscode(args: BuildArgs): Promise<TranscodedOutput | null> {
  const result = await transcodeVideo(args.bytes, {
    ffmpegPath: args.settings.ffmpegPath,
    maxWidth: args.settings.videoTranscodeMaxWidth,
    maxHeight: args.settings.videoTranscodeMaxHeight,
    crf: args.settings.videoTranscodeCrf,
    preset: args.settings.videoTranscodePreset,
    audioBitrate: args.settings.videoTranscodeAudioBitrate,
    maxOutputBytes: args.settings.maxVideoUploadBytes,
    inputContentType: args.file.type || null,
  });
  if (result.skipped) return null;
  return {
    bytes: new Uint8Array(
      result.output.buffer,
      result.output.byteOffset,
      result.output.byteLength,
    ),
    ext: ".mp4",
    contentType: "video/mp4",
  };
}

/**
 * `canonicalContentType` throws on unknown extensions. The validators
 * already reject unknown exts before we get here, but an unexpected
 * `transcodeVideo` ext should not crash the upload path — fall back to
 * `application/octet-stream` to preserve legacy behaviour.
 */
function safeCanonicalContentType(ext: string): string {
  try {
    return canonicalContentType(ext);
  } catch {
    return "application/octet-stream";
  }
}
