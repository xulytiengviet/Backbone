# Backbone 1.0.0-rc.1 — Shared Voice Runtime

**Not an approved LTS release.** A release candidate for the 1.0 API and service;
existing 0.2.0 BBMOD2, ABI v2, model release hashes and provenance remain
unchanged. No new voice model, native TTS graph, cloud service or clone
implementation is claimed.

## Architecture and integration

One local compatibility provider per configured loopback endpoint, one loaded
inference instance and serial scheduler. All consumers use the same HTTP v1
contract, regardless of UI framework. A Python model conversion cache is still
required (approx. 550–600 MB additional disk plus dependencies). Native C/C++
and Rust are tensor-level SDKs, not alternate voice generators.

- JavaScript/ESM and TypeScript declarations: sdk/web
- Python stdlib HTTP client: sdk/python
- .NET 8 source SDK: sdk/dotnet
- REST specification: [openapi.json](openapi.json)
- Native C/C++ ABI and Rust FFI: native, sdk/rust
- Windows: Connect embeds Python, auto-pairs via one-use code. A new RC package requires CI real-model smoke; source fallback Start-Backbone.cmd requires Python 3.12 x64.
  Run once per session; reuse verified model and dependency environment.
- Local default: http://127.0.0.1:8765; allow a specific website origin only
  after deciding to trust its scripts. Origin cannot distinguish GitHub Pages
  applications under the same host. Connect uses an expiring one-use pairing code to obtain the shared token. The shared token is not a
  multi-tenant authorization mechanism. Never expose this service on LAN/cloud.

## Contract and operating limits

Synchronous /v1/tts remains available for 240 code points. /v1/jobs handles
4800 code points, splits at sentence/word boundaries, and assembles one
48 kHz PCM16 mono WAV. Splitting can change prosody and the model's 300-frame
per-segment generation limit can still truncate speech. No quality guarantee.
Queue capacity defaults to four (one running plus pending); overload returns
429. A separate bound limits HTTP handler threads. Job data is in RAM only,
and completed results expire after 300 seconds or earlier under retention
pressure. No durability or guaranteed result delivery across a restart.
Cancellation is cooperative between inference segments. It cannot preempt
an active model call. Job ID is unguessable and scoped by origin; local
HTTP clients sharing the same bearer token remain mutually trusted.
No persisted text, uploaded voice or public network binding.

Voice id remains the legacy preset name for old clients. stable_id is a
versioned deterministic hash of NFC-normalized preset name, not a claim about
identity across separately trained models. Audio metadata includes pack hash
via /v1/models and /v1/status. Model compatibility is the pinned BBMOD2
manifest. Preserve licenses and do not assume consent for voice cloning.

## LTS acceptance gates (each required, no weighted-average bypass)

| Gate | RC evidence | Required before LTS |
|---|---|---|
| Model pack / provenance | BBMOD2 ABI2 verified fixture, pinned Hybrid | Reproducible real pack & publisher signature verification, license audit |
| Shared resources | Single provider, queue, content-addressed reuse | Two real consumer processes; memory, duplication and recovery measurements |
| Native ABI | ABI2 unchanged; fixture and corruption test | Independent ABI/security audit, Windows x64 native hardware |
| Web SDK | JS HTTP synthetic integration | Browser matrix on real model (Chrome, Edge, Firefox) |
| Voice registry | stable ID alias and metadata | All presets validated for identity, license and real model quality |
| Multi-app runtime | Queue, jobs, timeout and cooperative cancellation | Load/soak tests (>=24h), resource budgets, shutdown and recovery |
| Consumer integration | Python, .NET, JS plus OpenAPI; native C/Rust | Actual Coco/TTS-Rust/ViVoice adapters, end-to-end |
| Install | Connect packaging + source fallback, verified pack hash | Fresh Windows 10/11 device installs; signed packages and deployed RC embedded Python |
| Voice quality | Historical smoke only, synthetic tests not quality | Blind MOS, CER/WER, SECS, human review, seeds/voices, truncation gate |
| Native full graph | Individual operators only | Packed transformer, KV cache, codec/acoustic execution + real QAT/quality |

All unverified gates remain open. No 90/100 score has been awarded. A future
release review must attach evidence for each gate, score each >=90/100 under
a published rubric, and explicitly approve the LTS label. Model validation
cannot be replaced with unit tests or scores based on LOC. Keep the proven
Hybrid pack as research default; Full-T5 must remain opt-in.

## Maintenance policy proposal (not an accepted support commitment)

Freeze API v1 shape at stable; additive changes only, version breaking changes
separately. Preserve old pack/ABI releases and content hashes; never mutate
installed model objects. Publish change logs, SBOM, signed release artifacts,
security contact, compatibility matrix and rollback procedure before stable.
