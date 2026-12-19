# Backbone T5/1 wire format

## T5 compatibility with CDCABI

For signed trits `t_i ∈ {-1,0,+1}`, byte `b=Σ (t_i+1)·3^(4-i)` for i=0..4.
Valid octets are 0..242; 243..255 are rejected. A generic last partial byte uses
zero *digits* on the right (CDCABI rule, i.e. logical -1 padding). For the
fixed 100-element quantization groups, padding beyond the tensor is instead
explicit **zero trits** in the group; the recorded tensor length masks the
padding. This avoids introducing nonzero weights.

Each 24-byte block holds one little-endian IEEE754 binary32 nonnegative scale
followed by 20 CDCABI T5 bytes (100 trits, most significant trit first).
The effective density for a full block is 1.92 bits per weight inclusive of
scale. At the theoretical entropy limit, 100 uniform trits require 158.496
bits; T5 uses 160 plus 32 scale bits. It is not a Base27 textual encoding.

Given each vector x in the group, sort absolute values descending a_i,
choose k maximizing (Σ_{i<=k} a_i)^2/k, assign signs of those weights to
q, assign 0 to the rest, scale = mean of selected magnitudes. This minimizes
squared error with one nonnegative scale and ternary values. On all-zero
blocks, scale and trits become zero. No retraining, activation calibration
or loss-aware layer selection is performed.

## Container

A directory/ZIP includes `manifest.json`, `payload.bin`, and upstream LICENSE
and NOTICE for the real model. The manifest records exact source identity,
graph SHA-256s, restored file SHA-256, payload SHA-256, byte counts, error metrics
and nonoverlapping contiguous segments. T5 segments have original byte offset
and length, payload offset/length, original ONNX dtype, dimensions and graph
aliases; raw segments preserve unquantized bytes. Shared tensors are deduped
by exact external offset/length. Non-identical overlapping spans fail closed.
No graph executable is represented by the payload alone.

Restore validates payload hash, bounds and canonical codes, reconstructs the
original external layout as FP32 and verifies the reconstructed digest. The
result is lossy, not a restoration of exact original weights.
The experimental manifest is not an authenticated signature; validate the
release SHA256SUMS from an authentic GitHub release before trusting it.

## Native scalar dot

`bb_t5_dot_f32` computes sum(x_i * alpha_g * q_i) directly from packed records
without allocating a dense matrix. It is a C11 reference kernel, not a
complete graph runtime, not an exported upstream CDCABI ABI, and not an ONNX
custom operator. The byte order matches CDCABI T5; grouped floating scales
are Backbone-specific. SIMD, matmul, KV cache and graph integration are
future work. Python is needed for conversion but not the scalar C kernel.
