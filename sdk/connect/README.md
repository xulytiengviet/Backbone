# Backbone Connect — 1.0 RC integration

The Connect runtime now shares the bounded job scheduler and API v1 contracts. Existing one-use pairing, verified embedded Python and Hybrid pack remain. New release artifacts require packaging and real-model smoke CI. Historical v0.1 instructions and artifacts follow.

# Backbone Connect v0.1.0 · Windows x64

One click: download and run Backbone-Connect.exe, then the public Voice
Studio opens with automatic one-time pairing. Keep Connect open.
Windows 10/11 x64 with .NET Framework 4.5+ (4.8 normally present on
Windows 10). No administrator, Python installation, pip, Terminal, PATH
change, firewall change, or manually copied token. The launcher is not
code-signed, so Windows reputation warnings remain possible.

- Online first start: the small EXE downloads the pinned shared runtime
  ZIP and reuses a verified Hybrid pack if already installed. If absent,
  it downloads the official 130.6 MB BBMOD2 Hybrid pack once. The runtime
  contains embedded Python 3.12, ONNX Runtime, conversion and G2P.
- Offline: extract Backbone-Connect-Offline-Windows-x64.zip, then run
  Backbone-Connect.exe. The archive includes the runtime ZIP and Hybrid
  pack. This avoids first-start downloads and opens the identical local Studio. Use “Mở website” to open the public site. Do not run directly inside ZIP.
- Later starts reuse all files in %LOCALAPPDATA%\CVNSS4.0\Backbone
  (or BACKBONE_HOME). Prepare roughly 1.5–2 GB free disk for runtime,
  pack, reconstructed ONNX cache, and temporary extraction. Actual disk
  use depends on packaging and existing caches. Does not use the lower
  quality Full-T5 by default.

The public page is https://xulytiengviet.github.io/Backbone/. Approve
local network access if the browser asks. If blocked or offline, click
"Mở bản nội bộ" in Connect; the same UI is served from 127.0.0.1:8765
and opens with a fresh one-time pairing code. Closing Connect stops
the service. "Mở website" reopens the online Studio with a fresh code.

Safety: runtime archive and every installed file are SHA-256 checked
against release-pinned manifest. Model SHA is pinned. Local service
binds 127.0.0.1 only and validates Host, exact Origin and bearer token.
A 3-minute single-use pairing code is passed in URL fragment, stripped
by the page and exchanged on localhost. Token stays in browser memory;
not logged, sent to GitHub, or stored in the website. The allowed GitHub
Pages origin is shared by other repositories under the same owner:
only run trusted pages. Do not expose the experimental service remotely.
No full native or WASM speech graph, no cloning or quality certification.
