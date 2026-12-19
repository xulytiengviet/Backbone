# Provenance and compatibility

- Manifest source: [Coco studio/turbo-assets.json at 7495899](https://github.com/xulytiengviet/coco/blob/7495899a31db08d5d8d94410de5a3ef47b5d75d3/studio/turbo-assets.json).
- Original VieNeu: pnnbao-ump/VieNeu-TTS-v3-Turbo, revision
  b5daee790bf7f94da74232259b4d8388dd2b80a7 (Apache-2.0).
- MOSS codec: OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX, revision
  ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae.
- Byte representation: [CDCABI](https://github.com/xulytiengviet/CDCABI) T5
  signed trit mapping, kept separate from the CVNSS4.0 text encoding.
- Model pack is a lossy derivative of the original Backbone file. Original
  weights and graph hashes are pinned. Original VieNeu LICENSE/NOTICE accompany
  generated packs; no copied large weights are committed to git.
- The remaining 12 Coco assets total 105,342,728 bytes, including MOSS decode
  codec, heads and graphs. They retain their original formats; they can be
  pulled/imported independently via `ensure --support-only`.
- Coco's current flat `Coco/turbo` layout is supported. TTS-Rust's nested model
  layout and clone-only encoder/denoiser/SEA-G2P assets require adapters and
  their own pinned manifests. No changes to either consumer repo were made.
- The shared cache is per user (Windows LocalAppData by default), keyed by
  SHA-256. Hard links are used when supported; a file copy is the fallback.
  Treat both object files and materialized views as immutable. Verify before
  use and never edit them in place; changes to a hard link affect the object.

## Standalone v0.2

BBMOD2 includes the same pinned 13 assets as the original Coco manifest,
transformed locally for research. The released preset catalog has SHA-256
16c4fb501f6ce07a3a39f6a95cc745c76879c163f1470b7ef579ffac2cef8832,
from the pinned Coco commit listed above. VieNeu and MOSS model identities
remain in the manifest and original VieNeu LICENSE/NOTICE are embedded.
MOSS source: https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX.
The model pack is derivative data; no claim of newly trained weights or
exclusive model rights. Preserve upstream license/notice and provenance
when redistributing. Native C++/Rust code in this repo is Apache-2.0.
