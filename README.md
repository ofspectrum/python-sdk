# OfSpectrum Python SDK

Official Python SDK for the OfSpectrum audio and image watermarking API. This guide
describes the SDK `1.6.0` contract. See the
[changelog](https://github.com/ofspectrum/python-sdk/blob/main/CHANGELOG.md)
for release notes and upgrade compatibility details.

## Installation

```bash
pip install "ofspectrum==1.6.0"
```

Or install from source:

```bash
pip install -e /path/to/neo/sdk
```

## Quick Start

```python
from ofspectrum import OfSpectrum

client = OfSpectrum(api_key="your_api_key")

# Create a Standard token.
token = client.tokens.create(name="Production Token")
print(f"Created token: {token.id}")

# Encode and save watermarked audio.
result = client.audio.encode(
    audio="input.mp3",
    token_id=token.id,
)
result.save("watermarked.mp3")
print(f"Encoded {result.audio_duration}s of audio")

# Decode watermark from audio.
decode = client.audio.decode("suspect.mp3")
if decode.watermarked:
    print(f"Watermark detected. Token ID: {decode.token_id}")
else:
    print("No watermark detected")

# Check your quota.
quota = client.quotas.get_encode_quota()
print(f"Remaining encode quota: {quota.remaining}/{quota.limit} seconds")
```

## Building With AI Coding Agents

If you are building an app or internal tool with this SDK, see [AGENT_GUIDE.md](./AGENT_GUIDE.md). It explains token modeling patterns, notebook/provenance guidance, security notes, test flows, and includes a copyable prompt for AI coding agents such as Codex.

## Test Audio

Synthetic WAV files for encode/decode smoke tests are available in [`examples/audio`](./examples/audio). They contain no third-party audio and are intended for local SDK verification.

## Token Management

Standard tokens are the simplest option. Pro tokens support workflow-specific verification-key configuration.

Each acquired token also adds permanent notebook media capacity to its owner's
account:

| Token Type | Notebook Contract | Permanent Account Capacity |
|------------|-------------------|----------------------------|
| Standard | One public notebook; no new private notebooks (zero) | 100 MiB default |
| Pro | One public notebook; five private notebooks | 100 MiB default |
| Enterprise | One public notebook; ten private notebooks | 100 MiB default |

Included storage follows the applicable account policy and may be zero. Read
`storage_entitlement_bytes` for the actual grant. New tokens and copies snapshot
that policy; publication alone does not change existing grants. Grant adjustments
are administrator-managed and may include decreases; callers cannot set them.
Retirement preserves the last grant. Capacity is account-shared, not
a per-token hard limit; reducing it does not delete files.

Public SDK callers can create Standard and Pro tokens. Enterprise creation is
Admin-managed. Retiring a token does not remove its permanent capacity.

```python
import os

# List all tokens.
tokens = client.tokens.list()

# Get a specific token.
token = client.tokens.get("token-uuid")

# Create a Pro token when your workflow requires a configurable verification key.
verification_key = int(os.environ["OFSPECTRUM_PUBLIC_KEY"])
token = client.tokens.create(
    name="Pro Token",
    token_type="pro",
    public_key=verification_key,
)

# Update a token name.
token = client.tokens.update(
    token_id="token-uuid",
    name="New Name",
)

# Update a Pro token verification key.
token = client.tokens.update(
    token_id="token-uuid",
    public_key=verification_key,
)

# Configure how the token may be used by AI systems.
token = client.tokens.update(
    token_id="token-uuid",
    ai_auth_enabled=True,
    ai_auth_access_type="direct_use",  # or "premium_track"
    ai_auth_price=5,
    ai_auth_other_instructions="Attribution required",
    ai_auth_tags=["voice", "licensed"],
)
```

Passing `ai_auth_price=None` clears the price. Passing `ai_auth_tags=[]` removes all AI authorization tags from the token.

Reusable AI authorization tags can be listed or created separately:

```python
tags = client.tokens.list_ai_auth_tags()
voice_tag = client.tokens.create_ai_auth_tag("Voice Clone")

client.tokens.update(
    token_id="token-uuid",
    ai_auth_tags=[voice_tag.tag],
)
```

Creating a tag does not attach it to a token. Pass the selected tag names to
`tokens.create()` or `tokens.update()` to associate them with a token.

Token deletion is not available via API. Tokens are consumable resources.


### Notebook Settings

SDK `1.2.0` token responses expose configured overrides, effective settings,
and permanent capacity:

```python
token = client.tokens.get("token-uuid")

print(token.version_control_override)      # None, True, or False
print(token.version_control_enabled)       # Effective boolean
print(token.storage_auto_expand_override)  # None, True, or False
print(token.storage_auto_expand_enabled)   # Effective boolean
print(token.storage_entitlement_bytes)     # Permanent capacity in bytes
```

Both `version_control_override` and `storage_auto_expand_override` preserve all
four call states:

| Value passed | `tokens.create()` | `tokens.update()` |
|--------------|-------------------|-------------------|
| Omitted | Make no token-level selection; account behavior applies. | Leave the current override unchanged. |
| `None` | Explicitly inherit the account default. | Clear the current override and inherit the account default. |
| `False` | Explicitly disable the setting for this token. | Explicitly disable the setting for this token. |
| `True` | Explicitly enable the setting for this token. | Explicitly enable the setting for this token. |

```python
# Explicitly enable version control for this token.
token = client.tokens.update(
    token_id="token-uuid",
    version_control_override=True,
)

# Return version control to the account default.
token = client.tokens.update(
    token_id="token-uuid",
    version_control_override=None,
)

# Explicitly disable both settings for this token.
token = client.tokens.update(
    token_id="token-uuid",
    version_control_override=False,
    storage_auto_expand_override=False,
)
```

You configure account defaults and authorize storage auto-expansion in the
OfSpectrum Web Console with a verified browser session. An API key cannot authorize
a transition that enables storage charges, including a transition to `None`
when the account default is enabled. Both account defaults are off until the
owner changes them.

When authorized auto-expansion is needed, capacity is allocated in whole 1 GiB
blocks and charged when a block is first allocated. Required blocks renew
monthly while the data needs them, even if auto-expansion is later disabled. A
successful charge is not refunded after media deletion. If renewal fails, data
remains available for read and deletion, but writes that add new media data are
blocked. Deleting media during the 24-hour unpaid reduction window can reduce
the unpaid requirement.

## Audio Watermarking

See [TTS Encode](TTS_ENCODE.md) for the standalone guide to the unified TTS
interface, provider adapters, watermark connection pooling, and latency tests.

### Unified text-to-speech interface

Use `TTS` when application code should call every provider through one method.
The native provider client still owns authentication and network behavior. The
adapter maps the common request to the provider SDK, reuses the existing
provider wrapper for watermark encoding, and returns a `TTSResult` containing
the encoded bytes:

```python
from openai import OpenAI
from ofspectrum import TTS

with TTS("openai", OpenAI()) as tts:
    result = tts.synthesize(
        "Hello from one common interface",
        model="gpt-4o-mini-tts",
        voice="alloy",
        output_format="mp3",
    )
    result.save("watermarked.mp3")

encoded_audio = result.audio
native_response = result.provider_response
```

The constructor accepts these provider IDs:

| Provider ID | Native client | Common mapping |
|-------------|---------------|----------------|
| `elevenlabs` | `ElevenLabs` | `synthesize()` → `text_to_speech.convert`; `voice` is required |
| `gemini` | `google.genai.Client` | Gemini 3.1 defaults to `interactions.create`; Gemini 2.5 defaults to `models.generate_content` |
| `google-cloud-tts` | `TextToSpeechClient` | Builds input, voice, and audio configuration for `synthesize_speech` |
| `openai` | `OpenAI` or `AsyncOpenAI` | Uses `audio.speech.create`, or Chat Completions for `gpt-audio-*` models |
| `azure-openai` | `AzureOpenAI` | Uses a named Azure deployment that exposes a compatible Speech endpoint; live Azure availability remains deployment-dependent |
| `azure-speech` | `SpeechSynthesizer` | Uses text synthesis, or SSML when a per-call `voice` is supplied |

All providers use the same call shape and result type:

```python
result = tts.synthesize(
    text,
    model=None,
    voice=None,
    output_format=None,
    language_code=None,
    endpoint=None,
    provider_options=None,
)
```

`provider_options` is the escape hatch for native endpoint parameters such as
OpenAI `speed` or a custom Gemini generation configuration. Explicit common
arguments supply defaults; values present in `provider_options` are retained.
`result.audio` is always completed, watermarked audio. `result.output_format`,
`result.mime_type`, `result.model`, and `result.voice` describe the normalized
result, while `result.provider_response` preserves the provider response.
Providers do not expose identical models or codecs. The adapter validates a
requested format where the native API provides that control; Gemini reports
the MIME type it actually returned, and Azure AI Speech output format remains
configured on `SpeechConfig` before constructing its synthesizer.

Use `await tts.synthesize_async(...)` with asynchronous provider clients. Keep
one `TTS` instance for repeated calls so its default `transport="pool"`
connection is reused, and close it with a sync or async context manager.

The unified interface covers the common completed-audio workflow. Use the
transparent wrappers below when an application needs the full native provider
surface or a provider operation outside `synthesize()`.

### Text-to-speech provider wrappers

Install the provider you use, copy `.env.example` to `.env`, fill in its API key
and `OFSPECTRUM_API_KEY` / `OFSPECTRUM_TOKEN_ID`, then load the environment before
constructing the native provider client. The wrappers accept native synchronous
or asynchronous clients and preserve their call arguments and completed response
shape:

```python
from dotenv import load_dotenv
load_dotenv()

# ElevenLabs: pip install "ofspectrum[elevenlabs]"
from elevenlabs.client import ElevenLabs
from ofspectrum import Ofspectrum
elevenlabs = Ofspectrum(ElevenLabs())
audio_chunks = elevenlabs.text_to_speech.convert(
    text="Hello", voice_id="JBFqnCBsd6RMkjVDRZzb", model_id="eleven_multilingual_v2"
)

# Gemini: pip install "ofspectrum[gemini]"
from google import genai
from ofspectrum import Gemini
gemini = Gemini(genai.Client())  # GEMINI_API_KEY
response = gemini.interactions.create(
    model="gemini-3.1-flash-tts-preview",
    input="Say cheerfully: Hello!",
    response_format={"type": "audio"},
    generation_config={"speech_config": [{"voice": "Kore"}]},
)
pcm_base64 = response.output_audio.data

# Google Cloud TTS: pip install "ofspectrum[google-cloud-tts]"
from google.cloud import texttospeech
from ofspectrum import GoogleCloudTTS
cloud = GoogleCloudTTS(texttospeech.TextToSpeechClient())  # Application Default Credentials
response = cloud.synthesize_speech(
    input=texttospeech.SynthesisInput(text="Hello"),
    voice=texttospeech.VoiceSelectionParams(language_code="en-US"),
    audio_config=texttospeech.AudioConfig(audio_encoding=texttospeech.AudioEncoding.MP3),
)
mp3 = response.audio_content

# OpenAI: pip install "ofspectrum[openai-tts]"
from openai import OpenAI
from ofspectrum import OpenAITTS
openai = OpenAITTS(OpenAI())  # OPENAI_API_KEY
speech = openai.audio.speech.create(model="gpt-4o-mini-tts", voice="alloy", input="Hello")
speech.write_to_file("hello.mp3")

# OpenAI Chat Completions audio: gpt-audio-1.5
completion = openai.chat.completions.create(
    model="gpt-audio-1.5",
    messages=[{"role": "user", "content": "Say hello"}],
    modalities=["text", "audio"],
    audio={"voice": "alloy", "format": "wav"},
)
wav_base64 = completion.choices[0].message.audio.data

# Azure AI Speech: pip install "ofspectrum[azure-speech]"
import os
import azure.cognitiveservices.speech as speechsdk
from ofspectrum import AzureSpeechTTS

speech_config = speechsdk.SpeechConfig(
    subscription=os.environ["AZURE_SPEECH_KEY"],
    region=os.environ["AZURE_SPEECH_REGION"],
)
speech_config.speech_synthesis_voice_name = "en-US-AvaNeural"
speech_config.set_speech_synthesis_output_format(
    speechsdk.SpeechSynthesisOutputFormat.Audio24Khz96KBitRateMonoMp3
)
azure = AzureSpeechTTS(
    speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=None)
)
azure_mp3 = azure.speak_text_async("Hello").get().audio_data

# Azure OpenAI Speech: pip install "ofspectrum[openai-tts]"
from openai import AzureOpenAI
azure_openai = OpenAITTS(AzureOpenAI(
    api_key=os.environ["AZURE_OPENAI_API_KEY"],
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
))
azure_speech = azure_openai.audio.speech.create(
    model=os.environ["AZURE_OPENAI_TTS_DEPLOYMENT"], voice="alloy", input="Hello"
)
azure_speech.write_to_file("azure-openai-hello.mp3")
```

Gemini also wraps the legacy `models.generate_content` audio response, including
Gemini 2.5 Flash/Pro TTS, and the corresponding `client.aio` methods. Returned
Gemini MIME metadata controls encoding for L16/PCM, MP3, OGG Opus, WAV, A-law,
μ-law, and other inline audio containers. Cloud TTS supports complete
`synthesize_speech` outputs in LINEAR16, MP3, OGG_OPUS, MULAW, ALAW, M4A, and
headerless PCM (with an explicit `sample_rate_hertz`). OpenAI
supports `gpt-4o-mini-tts`, its dated snapshots, `tts-1`, and `tts-1-hd` through
the Speech endpoint. Chat Completions audio supports MP3, Opus, AAC, FLAC, WAV,
and PCM16. Raw PCM is temporarily wrapped as WAV for watermark encoding and
returned as raw PCM. Native streaming methods remain unchanged.
Azure Speech wraps completed `speak_text`, `speak_ssml`, and `speak` calls and
their `*_async(...).get()` forms, including its neural and OpenAI voices.
Returned `SpeechSynthesisResult.audio_data` holds the encoded bytes; use
`audio_config=None` for in-memory results. A configured Azure output sink may
receive unencoded audio before the wrapper sees the result. Azure's
`AudioDataStream(result)` also reads its native synthesis handle, so read or
save `result.audio_data` when you need the watermarked audio. Azure OpenAI Speech
uses the existing `OpenAITTS` wrapper with an `AzureOpenAI` client and the name
of your deployed TTS model. Azure Speech streaming `start_speaking*` methods
remain native.
If your Speech resource requires its own endpoint, set
`AZURE_SPEECH_ENDPOINT` to the URL from Azure's “Keys and Endpoint” page; the
benchmark uses that URL in place of `AZURE_SPEECH_REGION`.

The same wrapper works with asynchronous clients. Encoding runs outside the
event loop after the provider response completes:

```python
from openai import AsyncOpenAI
from ofspectrum import OpenAITTS

async with OpenAITTS(AsyncOpenAI()) as openai:
    completion = await openai.chat.completions.create(
        model="gpt-audio-1.5",
        messages=[{"role": "user", "content": "Say hello"}],
        modalities=["text", "audio"],
        audio={"voice": "alloy", "format": "mp3"},
    )
```

`GOOGLE_CLOUD_TTS_API_KEY` is an optional placeholder for Cloud TTS clients
constructed with `client_options={"api_key": ...}`; Google recommends
Application Default Credentials for its Python client. Each wrapper exposes
`client.watermark.config(...)` and `client.watermark.register_audio_method(...)`
like the ElevenLabs integration. Completed audio uses the SDK's persistent
stream pool by default. The first completed-audio call opens a connection
lazily; later calls on the same wrapper reuse the matching connection pool.
Pools are keyed by token, channel count, strength, smoothness, and verification
settings, are safe for concurrent calls, and close with the wrapper's internally
owned OfSpectrum client.

No provider call changes are required. Use a context manager or call `close()`
when the wrapper is no longer needed:

```python
with OpenAITTS(OpenAI()) as openai:
    first = openai.audio.speech.create(
        model="gpt-4o-mini-tts", voice="alloy", input="First message"
    )
    second = openai.audio.speech.create(
        model="gpt-4o-mini-tts", voice="alloy", input="Second message"
    )  # reuses the persistent pool connection
```

Set `transport="file"` on the wrapper, or call
`client.watermark.config(transport="file")`, to force the OneFile endpoint.
An explicit nonzero `interval_seconds`, `check_watermark=True`, and raw A-law/μ-law
outputs also use the file endpoint because those options do not fit the pooled
stream protocol. Both transports remain non-persisting inside provider wrappers.

To compare latency from this SDK checkout, run the shared benchmark after
filling `.env` and installing the relevant provider extra:

```bash
python -m benchmarks.tts_latency --provider elevenlabs --iterations 20
python -m benchmarks.tts_latency --provider gemini --model gemini-3.1-flash-tts-preview --iterations 20
python -m benchmarks.tts_latency --provider gemini --model gemini-2.5-flash-preview-tts --iterations 20
python -m benchmarks.tts_latency --provider gemini --gemini-endpoint interactions --iterations 20
python -m benchmarks.tts_latency --provider google-cloud-tts --iterations 20
python -m benchmarks.tts_latency --provider openai --model gpt-4o-mini-tts --iterations 20
python -m benchmarks.tts_latency --provider openai --openai-endpoint chat --model gpt-audio-1.5 --iterations 20
python -m benchmarks.tts_latency --provider azure-speech --iterations 20
python -m benchmarks.tts_latency --provider azure-openai --iterations 20
```

The benchmark reports native TTS, OneFile encode-only time on those exact native
audio bytes, their paired total, and a separately measured wrapped end-to-end
call using the wrapper's default pool transport.
It alternates native/wrapped order and uses two provider calls plus two watermark
encodes per iteration, so it consumes live quota. Cloud TTS uses Application
Default Credentials unless `GOOGLE_CLOUD_TTS_API_KEY` is set.

For the paired 5-, 10-, and 30-second text tiers, add `--duration-tiers`:

```bash
python -m benchmarks.tts_latency --provider elevenlabs --duration-tiers
python -m benchmarks.tts_latency --provider gemini --model gemini-3.1-flash-tts-preview --duration-tiers
python -m benchmarks.tts_latency --provider google-cloud-tts --duration-tiers
python -m benchmarks.tts_latency --provider openai --model gpt-4o-mini-tts --duration-tiers
python -m benchmarks.tts_latency --provider openai --openai-endpoint chat --model gpt-audio-1.5 --duration-tiers
python -m benchmarks.tts_latency --provider azure-speech --duration-tiers
python -m benchmarks.tts_latency --provider azure-openai --duration-tiers
```

Tier mode defaults to three consecutive paired runs per tier. Each run makes
one native TTS call, encodes the exact returned audio, and reports native,
encode-only, and combined latency plus actual audio duration. The target tiers
are approximate because providers control speaking rate. Use `--iterations`
and `--warmups` to override the tier defaults of 3 and 0.

Use `--compare-pool` to compare the normal file encode endpoint with the SDK's
persistent stream pool on identical provider audio:

```bash
python -m benchmarks.tts_latency --provider gemini --model gemini-3.1-flash-tts-preview --compare-pool
python -m benchmarks.tts_latency --provider openai --model gpt-4o-mini-tts --compare-pool
python -m benchmarks.tts_latency --provider azure-speech --compare-pool
python -m benchmarks.tts_latency --provider azure-openai --compare-pool
```

This mode opens one pool connection and prewarms it with `heartbeat()` before
timing. Connection warmup is reported separately and excluded from encode
latency. Every run generates one native TTS result, then alternates the order
of normal file encode and pooled encode using that exact source audio. It
reports both encode times, native-plus-encode totals, and pool savings. The
default is three runs at each 5-, 10-, and 30-second target tier.

`client.audio.encode()` is the default OneFile integration: it sends one audio
file to `POST /audio/watermark/encode` and returns one encoded audio file. Omit
`interval_seconds` to leave placement unset, or pass `0.0` explicitly for continuous
placement. When the upload file does not carry a content type, the service
infers it from the filename when possible.

`response_format=stream` remains the backward-compatible binary audio-file
response and the default, even when `output_path` is set. It is not the advanced
streaming PCM integration. `output_path` only writes the result locally.
OneFile defaults to `save_file=False`: no persistent user file is created.
`keep_original=True` remains the compatibility default but is ignored unless
`save_file=True` explicitly opts into persistent storage. Set `keep_original=False`
with `save_file=True` to save only the encoded result, not the uploaded source.
Explicit `response_format="json"` with `save_file=False` returns a temporary
download URL valid for one hour, not a persistent file in My Tokens. Expired
temporary data is cleaned up asynchronously; physical deletion need not happen
at the exact expiry instant. `check_watermark` and `verify_and_reencode` remain
available for preflight and verification control. Input inspection is opt-in:
`check_watermark=None` omits the parameter (API-key default `False`); explicit
`True` enables it and explicit `False` skips it. Older SDK versions that send
`True` continue requesting inspection. A positive inspection is resolved by the
server's Token policy: it may reject with `WatermarkExistsError` or continue
encoding. Clients must not automatically resend with inspection disabled after
a rejection. Check is currently free; successful encoding uses normal charges.
Input inspection failures do not produce
an encoded file; they must not be treated as an inspection pass.
OneFile verification remains enabled by default. Realtime methods and stream
pools default it to disabled; an explicit legacy `verify_and_reencode=True`
request remains compatible but does not promise synchronous verification.

`smooth` is the same product option on file encode and streaming encode.

```python
result = client.audio.encode(
    audio="input.mp3",
    token_id=token.id,
    strength=1.0,
    smooth=True,
)
result.save("output.mp3")
if result.quality_warning:
    print("The output is ready, but watermark quality could not be fully verified.")

decode = client.audio.decode("suspect.mp3")
if decode.watermarked:
    print(f"Token: {decode.token_id}")
```

Use `decode(..., public_key=verification_key)` only when your workflow requires an explicit verification key.

## Advanced Streaming PCM Encode

Use `stream_encode()` for low-latency file encode. Installing the SDK includes
the media libraries, so a separate FFmpeg install is not required. Use
`stream_encode_pcm()` only when the application already has raw PCM.

```python
result = client.audio.stream_encode(
    audio=tts_wav_bytes,
    token_id=token.id,
    strength=1.0,
    smooth=True,
    interval_seconds=0.0,
    timeout=120.0,
)
encoded_file = result.audio_bytes

def chunk_pcm(pcm_bytes: bytes, chunk_seconds: float = 0.5):
    sample_rate = 48000
    channels = 1
    bytes_per_second = sample_rate * channels * 4
    chunk_size = int(bytes_per_second * chunk_seconds)
    for offset in range(0, len(pcm_bytes), chunk_size):
        yield pcm_bytes[offset:offset + chunk_size]

result = client.audio.stream_encode_pcm(
    pcm_chunks=chunk_pcm(pcm_f32le_bytes),
    token_id=token.id,
    sample_rate=48000,
    channels=1,
    smooth=True,
    timeout=900.0,
)

encoded_pcm = result.encoded_pcm
if result.quality_warning:
    print("The output is ready, but watermark quality could not be fully verified.")
print(f"Encoded {result.audio_duration:.2f}s of PCM")
```

`timeout` bounds the complete streaming session and defaults to 900 seconds.
`encoded_pcm` is raw PCM float32 little-endian, not WAV or MP3. Wrap it in a WAV container or encode it to your desired output format before playback or download.

### Persistent Stream Pool

For repeated mono 48 kHz file encodes, keep a small pool of persistent
connections open. The pool is synchronous and thread-safe: each connection
processes one encode at a time, while different callers can use different
connections concurrently. It reuses a stable opaque connection slot for each
connection and closes every created connection when either the pool or client
is closed.

```python
with client.audio.open_stream_pool(
    token_id=token.id,
    connections=2,
    sample_rate=48000,
    channels=1,
    strength=1.0,
    smooth=True,
    keepalive_interval_seconds=120,
) as pool:
    result = pool.encode(tts_wav_bytes, timeout=120.0)
    result.save("watermarked.wav")
```

Pool configuration is fixed when it is opened. `pool.encode()` accepts a file
path, file object, or bytes and returns the same `EncodeResult` as
`stream_encode()`. The input channel count must match `channels`; use the
default mono configuration for EthoVox output. Set
`keepalive_interval_seconds` below Neo's idle window (300 seconds by default)
so every pooled connection stays warm without dummy audio. Completing
`admitted` / `ready` is the warmup. Before sending an operation, the SDK
probes an existing pooled connection and replaces it if it is stale. Once
operation input starts, the SDK never replays that operation automatically;
retry at the application level only when the workflow has an idempotency
boundary.

Real encode and decode traffic keeps Neo-to-model sessions alive. Heartbeats
only refresh idle tracking and do not consume encode quota. They cannot skip
hourly connection max-age rotation (`AUDIO_ENCODE_V2_CONNECTION_MAX_AGE_SECONDS`,
default 3600s) or the 40-minute persistent WebSocket rotation. For a long-lived
TTS worker, raise max-age (for example 86400) or accept a reconnect about once
an hour.

## Image Watermarking

Embed a token into a JPEG or PNG image and read it back from a copy, a
screenshot or a camera photo. Images are at most 50 MiB and 50 megapixels and at
least 64x64 pixels. The watermarked image keeps the input's format and displayed
size; a photo with an EXIF rotation comes back upright. The same tokens and
account default work for audio and images. Results identify a token only by its UUID.

```python
# Encode with your account default; pass token_id to override it.
result = client.image.encode("photo.jpg", output_path="photo_marked.jpg")
print(result.token_id, result.content_type, len(result.image_bytes))

# Decode a copy, a screenshot or a camera frame. The service finds a tilted or
# partly framed picture by itself, so frames can be sent as they are.
found = client.image.decode("camera_frame.jpg")
if found.watermarked:
    print("Token:", found.token_id)
else:
    print("No watermark")
```

Decode follows the audio visibility rules. A token you do not own is shown only
when the request carries its `public_key`, and API-key requests always check
the key (default 258). A hidden or unknown token decodes as
`watermarked == False`. Each `encode` or `decode` call is one billed call, and
that includes every camera frame you send. The price is set aside when the call
starts and charged once the result is ready, when the server records it for
delivery just before sending the response; a call that fails before that is not
charged. A connection that drops while the result is being sent can still be
charged. When the service is at capacity, a call fails with HTTP 503 and
`Retry-After` before anything is set aside; retry after that delay.

With `AsyncOfSpectrum`, `client.image.encode(...)` and `client.image.decode(...)`
are coroutines that run on the async HTTP client:

```python
async with AsyncOfSpectrum(api_key="your_api_key") as client:
    found = await client.image.decode("camera_frame.jpg")
```

The REST endpoints are `POST /api/v1/image/watermark/encode` (multipart `image`
and optional `token_id`) and `POST /api/v1/image/watermark/decode` (multipart `image`,
optional `public_key`). Encode answers the image bytes with `X-Token-ID`; decode
answers the same JSON envelope as audio decode. Every response carries
`X-Request-ID`, the server's ID of that call as shown in usage records, and
`X-Trace-ID`, which echoes the request's own `X-Trace-ID` or `X-Request-ID`. Both
endpoints accept browser requests from any origin when they are authenticated
only by an API key (`Authorization: Bearer <key>`, no cookies).

## Notebook Management

Attach notes and media files to tokens. Private notebooks require a credential, and limits depend on your account and token configuration.

Standard tokens cannot create new private notebooks. Existing Standard private notebooks are grandfathered and remain editable or deletable, but cannot be replaced after deletion. If a limit is reached, the SDK raises a `ValidationError` with a customer-facing message.

```python
notebook = client.notebooks.create(
    token_id=token.id,
    note_name="Release Notes",
    text_content="## Version 1.0\n\nRelease notes.",
    is_public=True,
)

# Private notebook creation requires a Pro or Enterprise token.
private_notebook = client.notebooks.create(
    token_id=token.id,
    note_name="Private Notes",
    text_content="Confidential content",
    is_public=False,
    credential_val="choose-a-secure-credential",
)

notebooks = client.notebooks.list(token_id=token.id)
```

Each notebook accepts up to 500 current media files, and each file may be up to
100 MiB. Notebook text may contain up to 10 MiB of UTF-8 data. Media uses the
account's available capacity from permanent token entitlements, legacy credit,
and any paid storage blocks. The server detects supported image, audio, and video
content from file bytes; SVG and unsupported bytes are rejected. Filenames and
submitted MIME values are hints only.

Keep original copies of important files. Notebook version history is not an
independent file-backup service.

For existing notebooks, `notebooks.update()`, `notebooks.upload_media()`, and
`notebooks.delete_media()` are atomic convenience methods. Each reads the
authoritative current revision and complete ordered media projection before it
writes. Unchanged name, text, visibility, and credential fields are retained;
an upload is staged once in one save session; and a media delete removes only
the selected ID. Pass the owning notebook ID when deleting media:

```python
client.notebooks.delete_media(
    media_id="media-uuid",
    note_id=notebook.id,
)
```

Do not build a desired state from `notebooks.list()` or a partial local cache.
Use `notebooks.get()` when constructing a manual commit. Notebook creation and
whole-notebook deletion continue to use `notebooks.create()` and
`notebooks.delete()` respectively.

### Revision-Safe Staged Saves

Use `client.notebook_commits` when one save changes text and media together.
First call `notebooks.get()`; unlike a list summary, it returns the current
revision and ordered media needed to build the complete desired state.
Current media exposes the API field names `media_type`, `file_size_bytes`, and
`display_order`; the legacy `content_type` and `file_size` aliases remain
available for compatibility.

The save-session methods return typed models:

| Method | Return type |
|--------|-------------|
| `begin(note_id, idempotency_key=...)` | `NotebookSaveSession` |
| `stage(note_id, save_session_id, file, idempotency_key=...)` | `NotebookStagedUpload` |
| `status(note_id, save_session_id)` | `NotebookSaveSessionStatus` |
| `upload_status(upload_id)` | `NotebookStagedUpload` |
| `cancel(note_id, save_session_id, idempotency_key=...)` | `NotebookSaveSessionCancellation` |
| `commit(note_id, ..., save_session_id=..., save_batch_id=...)` | `NotebookCommitResponse` |

Begin one session and reuse its `save_session_id` for every file in that logical
save:

```python
from uuid import uuid4

from ofspectrum import NotebookDesiredMedia, NotebookDesiredState

current = client.notebooks.get(notebook.id)
if current.revision is None or current.media is None:
    raise RuntimeError("The current notebook response is incomplete")

session = client.notebook_commits.begin(
    current.id,
    idempotency_key=str(uuid4()),
)

cover = client.notebook_commits.stage(
    current.id,
    session.save_session_id,
    file="cover.jpg",
    idempotency_key=str(uuid4()),
)
preview = client.notebook_commits.stage(
    current.id,
    session.save_session_id,
    file="preview.mp3",
    idempotency_key=str(uuid4()),
)

status = client.notebook_commits.status(
    current.id,
    session.save_session_id,
)
for upload in status.uploads:
    print(upload.filename, upload.state)

retained_media = tuple(
    NotebookDesiredMedia(
        media_id=media.id,
        filename=media.filename,
        display_order=index,
    )
    for index, media in enumerate(current.media)
)

desired_state = NotebookDesiredState(
    note_name=current.note_name,
    text_content="## Version 1.1\n\nUpdated release notes.",
    is_public=current.is_public,
    credential_val=current.credential_val,
    media=retained_media + (
        NotebookDesiredMedia(
            upload_id=cover.upload_id,
            filename="cover.jpg",
            display_order=len(retained_media),
        ),
        NotebookDesiredMedia(
            upload_id=preview.upload_id,
            filename="preview.mp3",
            display_order=len(retained_media) + 1,
        ),
    ),
)

save_batch_id = uuid4()
committed = client.notebook_commits.commit(
    note_id=current.id,
    desired_state=desired_state,
    expected_revision=current.revision,
    idempotency_key=str(uuid4()),
    save_session_id=session.save_session_id,
    save_batch_id=save_batch_id,
)
print(committed.resulting_revision)
for media in committed.media:
    print(media.display_order, media.filename)
```

Use `media_id` instead of `upload_id` in `NotebookDesiredMedia` to retain an
existing current file. Each entry requires exactly one of those IDs.

If the user abandons the save before commit, cancel that same session instead:

```python
cancelled = client.notebook_commits.cancel(
    current.id,
    session.save_session_id,
    idempotency_key=str(uuid4()),
)
print(cancelled.state, cancelled.released_bytes)
```

Cancel and commit are alternative terminal actions; do not cancel a session you
intend to commit.

A staged save follows this sequence:

1. Read the notebook with `notebooks.get()` and retain its current revision and
   ordered media.
2. Begin one save session.
3. Stage every new image, audio, or video with that session ID and a distinct
   idempotency key.
4. Check session status when you need to inspect all staged files.
5. Commit the complete desired notebook state with the same session ID, the
   revision from step 1, and a UUID `save_batch_id`; or cancel the session.
6. Reuse an operation's idempotency key only when retrying that exact operation.

Staging reserves capacity but does not allocate or charge a paid block. Commit
rechecks the complete desired state and applies any required charge atomically
with the notebook change.

The commit is atomic: it either applies the complete current state and returns a
new revision, or applies none of it. For a multi-notebook save, generate one UUID
`save_batch_id` and pass it to each independent notebook commit so one failed
notebook does not block the others.

### Version Control

When a token's effective version-control setting is enabled, a changed commit
creates a full notebook snapshot. Canonical no-op saves create no version and do
not consume a rate-limit unit.

Version rate limits are:

- 60 effective versions per notebook in a rolling hour.
- 500 effective versions per account per UTC day.
- There is no total historical version-count limit.
- API keys cannot access owner history. Owner history is available only in the
  Web Console; SDK `1.2.0` does not provide history list, download, restore, or
  delete methods.
- In the Web Console, restore creates a new version from the selected snapshot
  while preserving current visibility and credentials.
- You may delete individual versions in the Web Console, but at least one live
  version must remain for a versioned notebook.
- Disabling version control preserves existing history for viewing and download,
  but restore remains unavailable until version control is re-enabled.

## Quota Checking

```python
quota = client.quotas.get_encode_quota()
print(f"Remaining encode quota: {quota.remaining}/{quota.limit}")

decode_quota = client.quotas.get_decode_quota()
print(f"Remaining decode quota: {decode_quota.remaining}/{decode_quota.limit}")

if client.quotas.check_encode_available(duration_seconds=300):
    result = client.audio.encode(audio="input.mp3", token_id=token.id)
```

## Error Handling

```python
from ofspectrum import (
    OfSpectrumError,
    AuthenticationError,
    RateLimitError,
    QuotaExceededError,
    WatermarkExistsError,
    ResourceNotFoundError,
)

try:
    result = client.audio.encode(audio="input.mp3", token_id="...")
except RateLimitError as e:
    print(f"Rate limited. Retry after {e.retry_after} seconds")
except QuotaExceededError as e:
    print(e.message)
except WatermarkExistsError:
    print("Audio already has a watermark")
except AuthenticationError:
    print("Invalid API key")
except OfSpectrumError as e:
    print(f"API error: {e.code} - {e.message}")
```

For notebook saves, branch on `e.code`; do not parse `e.message`. Stable notebook
codes map to typed SDK exceptions:

```python
from uuid import uuid4

from ofspectrum import (
    ConflictError,
    PaymentRequiredError,
    RateLimitError,
    ServiceUnavailableError,
    ValidationError,
)

try:
    committed = client.notebook_commits.commit(
        note_id=current.id,
        desired_state=desired_state,
        expected_revision=current.revision,
        idempotency_key=str(uuid4()),
        save_session_id=session.save_session_id,
        save_batch_id=uuid4(),
    )
except ConflictError as e:
    if e.code == "NotebookRevisionConflict":
        print("Reload the notebook before saving again")
    else:
        print(f"Save conflict: {e.code}")
except PaymentRequiredError as e:
    print(f"Storage action required: {e.code}")
except ValidationError as e:
    print(f"Invalid notebook save: {e.code}")
except RateLimitError as e:
    print(f"Save rate limited: {e.code}")
except ServiceUnavailableError as e:
    print(f"Save temporarily unavailable: {e.code}")
```

Key mappings include:

| Exception | Example stable codes |
|-----------|----------------------|
| `ConflictError` | `NotebookRevisionConflict`, `NotebookCommitIdempotencyConflict`, `NotebookStagedReferenceConflict`, `NotebookCommitConflict`, `NotebookSaveSessionConflict`, `NotebookSaveSessionRequired` |
| `PaymentRequiredError` | `NotebookStorageAutoExpandDisabled`, `NotebookStoragePaymentRequired`, `StorageChargeAuthorizationRequired` |
| `ValidationError` | `NotebookMediaTooLarge`, `NotebookMediaFileLimitExceeded`, `NotebookTextTooLarge`, `UnsupportedNotebookMedia`, `NotebookMediaHashMismatch`, `NotebookCommitValidationError`, `NotebookCommitPayloadTooLarge` |
| `RateLimitError` | `NotebookVersionRateLimitExceeded` |
| `ServiceUnavailableError` | `NotebookStorageUnavailable`, `NotebookCommitUnavailable` |

Local staged-commit argument validation raises `ValidationError` with
`code="InvalidNotebookCommitRequest"`. OfSpectrum still validates media,
capacity, revision, and rate limits when it processes the request.

## Context Manager

```python
with OfSpectrum(api_key="your_api_key") as client:
    tokens = client.tokens.list()
```
