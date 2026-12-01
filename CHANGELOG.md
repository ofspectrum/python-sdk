# Changelog

## 1.6.0 - 2026-11-30

- Image watermarking: `client.image.encode(image, token_id=...)` returns an
  `ImageEncodeResult` with the watermarked JPEG/PNG (same format and displayed
  size; EXIF-rotated photos come back upright). `client.image.decode(image,
  public_key=None)` returns a `DecodeResult` with the same token rules as audio
  decode. Inputs are at most 50 MiB and 50 megapixels. Camera photos and
  screenshots can be decoded directly. On `AsyncOfSpectrum` both methods are
  coroutines on the async HTTP client (`AsyncImageResource`).
  Omit `token_id` to use the same account default as audio encode.
  `ImageEncodeResult.request_id` is the server's ID of the call.

- Leaving `async with AsyncOfSpectrum(...)` no longer fails on Python 3.8 (it
  used `asyncio.to_thread`, which is only available from Python 3.9).

- Token names are limited to 100 characters after trimming. `tokens.create()`
  and `tokens.update(name=...)` with a longer name fail with a validation error
  (HTTP 422); nothing is created or charged.

- `notebooks.create(text_content=...)` no longer fails with
  `NotebookAtomicCommitRequired` (HTTP 409) while immutable notebook writes are
  enabled. Current servers accept the text in the create request; against an
  older server the SDK creates the empty notebook, commits the text as its first
  version, and deletes the empty notebook again if that commit fails.

- Document server-side Token policy for positive input checks: the server may
  reject or continue within the same operation, with at most one encoding charge.
  Check is currently free; SDK defaults and call signatures are unchanged.

## 1.5.1 - 2026-10-29

### Input watermark inspection

- `audio.encode(check_watermark=None)` now omits the parameter. With the updated
  service, API-key requests default to no input inspection. Pass explicit
  `True` to reject already-watermarked input, or `False` to skip inspection.
- An older SDK sends explicit `True` by default and continues to request the
  check. On older service versions, omission retains that service's prior
  default; this release does not silently override an explicit caller choice.
- Output verification, streaming behavior, prices, `save_file=False`, binary
  downloads, and one-hour temporary JSON download links remain unchanged.

## 1.5.0 - 2026-10-23

### Migration notes

This release changes file-encode storage defaults and removes self-service token
type changes. Callers that need persistent user files must explicitly pass
`save_file=True`; callers that need a download URL must explicitly request
`response_format="json"`. Both response formats still return `EncodeResult`:
binary responses populate `audio_bytes`, while JSON populates `download_url`.
Local `output_path` does not opt into server persistence or JSON output.
Existing tokens, their assigned capabilities, Decode defaults, and normal token
metadata updates remain unchanged.

### Changes

- Removed token type changes from `tokens.update()` and `TokenUpdateParams`.
  Token creation, renaming, verification settings, AI authorization, and notebook
  overrides remain available.
  Settings after `public_key` in `tokens.update()` are keyword-only to reject
  removed positional arguments rather than reinterpret them as flags. Update
  parameter models strictly validate optional boolean flags.
- File `audio.encode()` now defaults to `save_file=False` and
  `response_format="stream"`, independent of `output_path`. The path saves only
  locally. Explicit `None` also resolves to the binary response.
- `keep_original=True` remains the compatibility default but is ignored when
  `save_file=False`. Explicit `save_file=True` preserves source-storage behavior.
  With `save_file=False`, explicit `response_format="json"` returns a temporary
  download URL valid for one hour without creating a persistent user file.
  Expired temporary data is cleaned up asynchronously, with retries as needed.
  Decode and streaming defaults are unchanged.

## 1.4.1 - 2026-10-16

### Audio options and compatibility

- Added the canonical `interval_seconds` option to file encode, streaming
  encode, persistent stream pools, and TTS watermark controllers. The deprecated
  `interval` alias remains accepted. Conflicting aliases are rejected, and
  omitted placement remains distinct from an explicit `0.0`.
- TTS wrappers preserve omitted placement instead of forcing zero. Compatible
  complete-audio calls keep reusing the stream pool; nonzero placement and
  file-only options retain the OneFile path.
- Stream encode and stream pools now default `verify_and_reencode` to `False`,
  matching realtime service behavior. Explicit legacy `True` values remain
  accepted but do not guarantee synchronous verification. OneFile verification
  remains enabled by default.
- `smooth=True` remains the default for both file and streaming encode. File
  encode still defaults `save_file` and `keep_original` to `True`; streaming
  helpers remain non-persisting by default.

### Results and validation

- `EncodeResult.audio_duration` now preserves fractional seconds as a float
  instead of truncating or rounding short clips to zero. Applications that
  require an integer display value should round explicitly. Actual encode
  eligibility remains server-side and depends on the assigned token; acceptance
  of a short clip does not guarantee a recoverable watermark.
- Added the exported `DecodeMatch` model and `DecodeResult.results` for
  server-authorized watermark matches. Existing primary `watermarked` and
  `token_id` fields remain available. Missing multi-result data produces an
  empty list, preserving compatibility with older responses.
- Decode models include authorized access, verification-key, retired-token,
  and AI-authorization details without exposing internal watermark data.
- Token creation keeps its existing behavior. The reserved `encoding_profile`
  compatibility argument accepts only `quality`; it does not enable additional
  encoding modes or change existing tokens.
- Raw PCM streaming rejects empty input and incomplete float32 frames. Added
  regression coverage for short stream-pool flushes, existing pool constructor
  calls, canonical options, and TTS wrapper compatibility.

## 1.4.0 - 2026-10-02

- Async TTS calls consume synchronous complete-audio iterators and perform
  blocking completion work outside the caller's event loop.
- Replacing controller-owned watermark clients preserves in-flight encode
  snapshots and retires old clients only after their last active encode.
  Caller-owned clients remain caller-owned; explicit close still aborts active
  owned clients.
- Concurrent readers of one Azure synthesis future share one watermark encode
  and a cached terminal outcome. Separate synthesis futures remain concurrent.

- Added `TTS(provider, client).synthesize(...)` and `synthesize_async(...)` as a
  provider-neutral completed-audio interface for ElevenLabs, Gemini, Google
  Cloud Text-to-Speech, OpenAI, Azure OpenAI-compatible deployments, and Azure
  AI Speech. `TTSResult` returns encoded bytes plus normalized format metadata
  and retains the native provider response. Advanced provider arguments remain
  available through `provider_options`.
- Added transparent ElevenLabs, Gemini, Google Cloud Text-to-Speech, OpenAI,
  and Azure Speech wrappers; Azure OpenAI Speech uses the OpenAI wrapper.
  Azure Speech covers completed text, SSML, and audio-config synthesis. The
  wrappers include async Gemini/OpenAI clients and OpenAI Chat Completions
  audio from models such as `gpt-audio-1.5`. Completed provider audio uses the
  existing persistent stream pool by default, so repeated calls on one wrapper reuse
  connections automatically. Raw PCM is returned in its original shape after
  encoding, and file-only options retain the OneFile path.
- Added a cross-provider latency benchmark mode that compares the normal file
  encoder with a prewarmed persistent stream pool on identical TTS output.
- Permanent token storage entitlement is 100 MiB for Standard, Pro, and Enterprise. Paid whole-GiB overage blocks are unchanged.

## 1.3.1 - 2026-08-24

- `open_stream_pool(..., keepalive_interval_seconds=120)` heartbeats every pooled connection so idle Neo model sessions are not retired.
- `StreamEncodePool.heartbeat()` sends `{"type": "heartbeat"}` on all slots, silently replaces dead connections, and never raises into the encode path.
- Opening a stream connection through `admitted` / `ready` is the warmup. Do not send dummy audio just to keep a session hot.
- Neo-to-model sessions stay warm from real encode/decode work. Heartbeats only refresh idle tracking; they do not bill quota.

## 1.3.0 - 2026-08-23

- `audio.stream_encode()` reuses a process-local persistent stream pool when `interval` is 0, so repeated TTS-style calls do not open a new WebSocket each time.
- Streaming encode now sends and receives on one thread so live first-window output cannot race the upload.
- Added `audio.open_stream_pool()` for thread-safe persistent streaming encode connections.
- Stream pools use stable opaque connection slots, reuse connections across operations, and close with `pool.close()` or `client.close()`.
- Before an operation sends input, the pool probes and replaces stale connections. Operations are never replayed automatically after input starts.

## 1.2.1 - 2026-08-18

- Exposed OneFile encode persistence and preflight flags that the product API already accepts: `save_file`, `keep_original`, `check_watermark`, `response_format`, and `original_filename`.
- Exposed decode `save_file` instead of hard-coding it.
- Defaults stay compatible with previous SDK behavior (`save_file=True`, `check_watermark=True`).
- `smooth` is the same product option on file encode and streaming encode.
- Added `audio.stream_encode()` for low-latency file encode. Media decode and rebuild libraries install with the SDK.
- `stream_encode()` accepts the previous no-storage flags (`save_file`, `keep_original`, `check_watermark`, `response_format`) and only allows the non-persisting values.

## 1.2.0 - 2026-07-31

- Standard tokens no longer allow new private notebooks; existing private notebooks remain grandfathered.
- Limited Pro tokens to five private notebooks and Enterprise tokens to ten.
- Pro token creation now requires an explicit `public_key`.
- Added permanent account capacity from acquired tokens: 1 GiB for Standard, 6 GiB for Pro, and 11 GiB for Enterprise.
- Added token-level version-control and storage auto-expansion overrides, effective-setting fields, and permanent-capacity fields.
- Preserved omitted, `None`, `False`, and `True` distinctly when creating or updating token settings: omission leaves an update unchanged, `None` selects inheritance, and booleans explicitly disable or enable a setting.
- Documented whole-GiB allocation, immediate first-allocation charging, monthly renewal, successful-charge non-refund, payment-required restrictions, and the 24-hour unpaid reduction window.
- Updated `notebooks.get()` to return the current notebook revision and ordered media projection.
- Added revision-safe notebook save sessions: begin one session, stage multiple files with its `save_session_id`, inspect session or upload status, then cancel or commit the session.
- Changed existing-notebook `update`, `upload_media`, and `delete_media` helpers to read the authoritative complete projection and commit through one atomic save session; `delete_media` now requires the owning `note_id` so only the selected attachment is removed.
- Added UUID `save_batch_id` support for grouping independent notebook commits.
- Added typed save-session, staged-upload, cancellation, and commit results, plus typed notebook conflict, payment, validation, rate-limit, and availability exceptions.
- Raised notebook current media capacity to 500 files while preserving the 100 MiB per-file and 10 MiB UTF-8 text limits.
- Notebook media now accepts detected image, audio, and video content; SVG and unsupported bytes are rejected.
- Added stable notebook error codes for media validation, revision, save-session and idempotency conflicts, payment-required capacity, version-rate limits, and temporary unavailability.
- Documented full-snapshot version behavior and the 60-version-per-notebook rolling-hour and 500-version-per-account UTC-day limits.
- Owner history remains Web-only; SDK `1.2.0` does not provide history list, download, restore, or delete methods.
- Clarified that version history is not an independent file-backup service.

## 1.1.6

- Documented the notebook media upload constraints available in that release.
- Added SDK methods to list and create reusable AI authorization tags.
- Normalized legacy private notebook-limit responses in public SDK token models.

## 1.1.4

- Updated token documentation for Standard, Pro, and eligible Enterprise workflows.
- Clarified the recommended encode save workflow using `result.save()`.
- Clarified quota and notebook documentation with account-level wording.
- Removed default verification-key examples and internal implementation wording from public docs.

## 1.1.3

- Previous public SDK release.
