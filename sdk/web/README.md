# Backbone Web SDK v1.0.0-rc.1
Vietnamese TTS SDK for HTML, classic JS or ES modules. Uses one local
Backbone v0.2.0 BBMOD2 pack and a shared compatibility provider; **this
is not browser-native WASM TTS**. JavaScript does not download any weights.
No online TTS API or fallback to browser speech synthesis.

## Once per PC

1. Install Python 3.12 x64. Download the
   [Backbone Hybrid pack](https://github.com/xulytiengviet/Backbone/releases/download/standalone-v0.2.0-2/Backbone-Hybrid.bbm)
   if not already installed. SHA-256:
   `0f71eae8995a940f2ec7173d1ca94767d4a41c3dfda94b1e4a4b7fa3bef543fb`.
   Prefer Hybrid for research; Full-T5 has documented quality regression.
2. From the root of the extracted Backbone Web release or cloned repo:
   ```powershell
   python -m pip install -r sdk/web/requirements.txt
   python sdk/web/serve.py --model "D:\Downloads\Backbone-Hybrid.bbm"
   ```
   Or omit `--model` for installed runtime.json in BACKBONE_HOME /
   %LOCALAPPDATA%\CVNSS4.0\Backbone. Only pinned release hashes are accepted
   automatically; explicit custom pack requires trusted --sha256.
3. Open http://127.0.0.1:8765/ and paste the private session token printed
   by the service. Keep the terminal running. Each restart generates a
   fresh token unless BACKBONE_WEB_TOKEN is set (32+ URL-safe characters).

First start reconstructs **one** ONNX-compatible cache in
`<BACKBONE_HOME>/compat-cache/<model_sha256>/`. Allow roughly 550–600 MB
extra disk for this cache and Python dependencies separately. The cache
is verified on restart and reused by all web pages; no Coco, Hugging Face,
or original assets need to be downloaded at inference time. The service
uses the vendored preset-only VieNeu/MOSS compatibility runner, not the
native DLL, and requires ONNX Runtime, NumPy, tokenizer and sea-g2p.
Installation of Python packages needs network unless supplied offline.

## Embed in any trusted HTML application

Copy **backbone.js** next to the HTML and self-host it. Don't put the
token in public HTML or source control. User supplies the token.
Serve HTML over HTTP loopback or HTTPS (not file://). For a different
website origin, start the service with e.g.
`--allow-origin https://your-domain.example` (exact origin, repeatable).
Browser local-network access policies may require permission, and
some browsers/hosts may block localhost access. Use the local demo if so.

```html
<script src="./backbone.js"></script>
<input id="token" type="password" placeholder="Local runtime token">
<button id="read">Đọc</button>
<audio id="audio" controls></audio>
<script>
let previous;
document.getElementById("read").onclick = async () => {
  try {
    const sdk = BackboneTTS.create({
      endpoint: "http://127.0.0.1:8765",
      token: document.getElementById("token").value
    });
    await sdk.ready();
    const wav = await sdk.synthesize("Xin chào Việt Nam!", {
      voice: "Hải Đăng"
    });
    if (previous) URL.revokeObjectURL(previous);
    previous = URL.createObjectURL(wav);
    document.getElementById("audio").src = previous;
  } catch (error) { alert(error.message); }
};
</script>
```

For modules copy both `backbone.js` and `backbone.mjs`:
`import {create} from "./backbone.mjs";`

| Function | Returns |
|---|---|
| create({endpoint,token,timeoutMs}) | client |
| ready() | runtime/version/model/quality metadata |
| voices() | [{id,name,language,default}] |
| synthesize(text,{voice,signal,timeoutMs}) | WAV Blob (48 kHz mono PCM16) |
| speak(text,{voice,signal}) | playing HTMLAudioElement (autoplay rules apply) |
| stop() | cancel pending speak and stop managed audio |
 
For cancellation of synthesize use AbortController; it stops waiting on the
client, not the CPU computation. Text limit: 240 Unicode characters per
request; split at sentence boundaries for longer documents. Runtime 1.0 RC uses one inference worker and a bounded queue; BUSY (HTTP 429) means retry later. Old servers still run one request. No clone, streaming, voice
quality certification, or full native end-to-end TTS yet.

## HTTP API v1

- GET /v1/status
- GET /v1/voices
- POST /v1/tts: JSON {"text":"Xin chào","voice":"Hải Đăng"} → audio/wav.

All API requests require Authorization: Bearer SESSION_TOKEN. No wildcard
CORS; service binds 127.0.0.1 only, checks Host, Origin, token, body and
text limits. Only allow trusted sites: an authorized site's scripts can
use the supplied token. Never publicly expose this research service
without an independently secured production gateway.

## License
Apache-2.0 SDK. See vendor/SOURCE.md and upstream notices.
Model provenance and quality limits: ../../docs/BBMOD2.md.


## 1.0 RC additions (require the 1.0 RC runtime)

- capabilities(), models(): discovery, independent of engine implementation.
- submit(text, options), jobStatus(id), jobAudio(id), cancelJob(id):
  queued jobs with up to 4800 Unicode code points.
- synthesizeDocument(text, {voice,signal,onProgress}): submit + poll + WAV.
  Abort requests cancel between segments, not during an active ONNX call.
- Voice entries expose stable_id alongside legacy id (both accepted).
- backbone.d.ts provides TypeScript declarations.
- REST definitions: ../../docs/openapi.json.
- Completed jobs are transient (up to 300 s, bounded retention).
- Start-Backbone.cmd handles shared setup on Windows with Python installed.
  For the Pages origin, use Start-Backbone.cmd -AllowWebsite.

No streaming, voice cloning, signed self-contained installer, cloud backend or
native TTS graph is claimed. See ../../docs/LTS.md for required real-model evidence.
