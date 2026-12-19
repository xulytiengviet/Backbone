# Backbone Standalone BBMOD2 / ABI v2

Version 0.2.0. Research preview. The system library owns a reusable packed
tensor API, not a full TTS graph executor.

## Layout

BBMOD2 is one binary container: magic[8]="BBMOD2\0\0", little-endian
uint32 entry_count, uint32 entry_size=224, uint64 file_bytes, followed
by exactly entry_count 224-byte records, then contiguous payloads.
Each index record is little-endian:

| Field | Type |
|---|---|
| Section name, null terminated, zero padding | 96 bytes |
| kind (0 raw, 1 grouped T5, 2 F32), rank | 2 × u32 |
| Dimensions (unused fields zero) | 8 × u64 |
| Absolute offset, stored length, logical bytes | 3 × u64 |
| SHA-256 of stored payload | 32 bytes |

Rank 1–8 positive dimensions for numeric entries. Raw entries are rank 0.
Numeric logical length is elements × 4, and T5 stored length is
ceil(elements/100) × 24. Code format is unchanged from [T5/1](T5-FORMAT.md).
Names permit ASCII safe path segments; duplicate names, out-of-bounds,
noncontiguous spans and unsupported types are rejected. Size cap 2 GB,
10,000 entries. SHA-256 checks validate payload integrity, not publisher
identity. Obtain the outer SHA256SUMS from the authentic release.

manifest.json maps the original asset identity (pinned SHA-256, version
and tensor shapes) to the sections. Prefixes backbone/, heads/,
acoustic/, codec/ expose tensors. The 13 original assets can be
reconstructed without downloading or reading source models:
- Backbone external shared data: preserve layout, dedupe exact shared spans.
- Heads NPZ: typed arrays stored individually (text/audio embeddings,
  speaker projection); no pickle.
- MOSS decoder: external shared data + graph and metadata.
- Acoustic graph: skeleton plus T5 tensors. The pinned graph has 5 symmetric
  INT8 matrices, not FP32. T5 projects the integer codes; the original
  per-output-channel scale is stored separately and in the graph skeleton.
  Compatibility export rounds/clips to signed INT8. The native API returns
  the approximate unrounded integer-code weight; a future acoustic op
  must include the per-channel scale and expected activation quantization.
  Small original norms, scalars and non-weight constants are preserved.
- Header/config/tokenizer/license/graphs are retained; optional verified
  preset catalog included in releases. No encoder/denoiser/G2P binaries
  for voice cloning, and no independent text-to-wave graph runner yet.

Two release modes:
- Full-T5 (research): all four large components quantized, rank>=2 weights.
- Hybrid (research): only Backbone T5; other assets preserved byte-for-byte.
- Optional fp32 mode retains all assets byte-for-byte, not a smaller
  pack. Use it if quality preservation is more important than size.

## Native C/C++ ABI

native/backbone.h is ABI v2, exported from backbone.dll or libbackbone.so.
No Python, Rust, ONNX, network, or dynamic model downloads are required
for the native API. C++17 is implementation; C ABI is stable for this version.
Native library reads BBMOD2 with checked bounds and SHA-256 on every load.
bb_model_verify checks all section hashes. bb_tensor_load creates a
verified reusable packed handle; close with bb_tensor_close, even if the
model handle was closed. bb_tensor_matvec supports matrix and transpose,
bb_tensor_gather_row supports flattened leading dimensions (Heads),
bb_tensor_conv1d implements reference non-grouped Conv1D with zero pad,
stride/dilation (MOSS). These are scalar reference kernels, not complete
transformer, acoustic or codec graph inference. Do not equate individual
operator tests with end-to-end packed TTS. No acoustic quality certification.

C:
```c
#include "backbone.h"
bb_model *m = 0;
if (bb_model_open("Backbone-Full-T5.bbm", &m) == BB_OK) {
    if (bb_model_verify(m) == BB_OK) {
        uint32_t index;
        if (bb_model_find(m, "heads/text_emb", &index) == BB_OK) {
            bb_tensor *t = 0;
            if (bb_tensor_load(m, index, &t) == BB_OK) {
                float embedding[768];
                bb_tensor_gather_row(t, 0, embedding, 768);
                bb_tensor_close(t);
            }
        }
    }
    bb_model_close(m);
}
```

Rust: sdk/rust is zero external crates, RAII wrappers. Set
BACKBONE_LIB_DIR to the native import/shared-library directory at build
time and use the platform loader search path at run time. A Windows
application should use an explicit trusted full library path or load from
its trusted directory; do not search untrusted folders. The system
installer does not modify global PATH.

## Shared installation (Windows)

Download the native Windows archive and one BBMOD2 pack from the Backbone
release. Verify both external hashes. Extract the native ZIP; from that
folder run PowerShell:

```powershell
.\Install-Backbone.ps1 -ModelPath "D:\Downloads\Backbone-Full-T5.bbm" -ExpectedSha256 "<hash from SHA256SUMS.txt>"
```

Installer makes no network requests, no admin rights, verifies model SHA
and internal section hashes, installs once under
%LOCALAPPDATA%\CVNSS4.0\Backbone (or BACKBONE_HOME).
runtime.json points to the currently selected ABI2 library and model;
model-packs and DLL versions are content-addressed. Switching pack changes
the active pointer, not the immutable files. Applying the same pack again
does not duplicate it. Applications reading the descriptor must validate
its hashes/path and ABI; there is no automatic application integration yet.

## Conversion and compatibility

```sh
python -m pip install ".[convert]"
python -m backbone ensure --home cache
python -m backbone.bundle_cli build cache/models/vieneu-v3-turbo-coco-fp32-v1 full.bbm
python -m backbone.bundle_cli verify full.bbm
python -m backbone.bundle_cli export full.bbm exported-model
```

Only the producer/build machine fetches upstream models. A consumer with
the BBMOD2 file can verify/export offline, or read packed tensors directly
using the native library. Compatibility export requires Python/NumPy/ONNX
and sufficient disk for the reconstructed data, and TTS still requires the
compatible graph runner. This is not a full independent neural TTS
implementation, and the model derives from VieNeu/MOSS rather than a newly
trained model.

Full-T5 audio regression: waveform is finite but too short in the tested
sentence (1.04s vs 2.32s reference); do not deploy as a production voice.
Hybrid also requires CER/WER, MOS and voice validation. QAT and complete
native graph execution are future acceptance gates.
