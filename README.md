# Backbone 1.0.0-rc.1 — Shared AI Voice Runtime

**Release candidate, not LTS-approved.** One model store and shared inference
service, many independently designed applications. The compatibility runtime
loads one verified Hybrid BBMOD2, exposes a bounded job queue and document
TTS, and keeps API v1 compatible with existing clients. Native model storage
ABI remains v2; the provider still uses ONNX, not native packed end-to-end TTS.

- [1.0 RC architecture and LTS gates](docs/LTS.md) · [REST API](docs/openapi.json)
- [Web/JS/TS](sdk/web/) · [Python HTTP SDK](sdk/python/) · [.NET 8 SDK](sdk/dotnet/)
- [C/C++ ABI](native/backbone.h) · [Rust native SDK](sdk/rust/)
- [Voice Studio](https://xulytiengviet.github.io/Backbone/)

Windows: prefer Backbone Connect (one-click, embedded Python and one-use pairing). New RC Connect artifacts require the packaging and real-model smoke CI to pass. The v0.1 Connect binaries remain compatible with legacy API. As a source-based fallback, download source ZIP, extract and launch `Start-Backbone.cmd` (Python
3.12 x64 prerequisite). Run with `-AllowWebsite` to authorize the Pages
origin after reviewing its scripts; then copy the private token to the demo.
The launcher installs dependencies once in a shared user environment, reuses
verified Hybrid pack, and starts the service. A signed installer and actual Windows hardware verification remain acceptance gates.

```sh
python -m unittest discover -s tests -p test_runtime_rc.py -v
```

The test provider is synthetic. Previous model experiment details are
preserved below; they are not a 1.0 production quality certificate.

---

# Backbone v0.2.0 — Standalone Native AI System Library

**Research preview** · [Releases](https://github.com/xulytiengviet/Backbone/releases) · [CI](https://github.com/xulytiengviet/Backbone/actions)

Một thư viện C++17 có ABI C v2, Rust SDK và kho model BBMOD2 độc lập.
Các ứng dụng có thể dùng chung một DLL và một tệp model, cài theo người dùng.
Không phải tải lại bốn tệp trọng số gốc khi đã có gói BBMOD2.

## Kết quả thực nghiệm trên chính VieNeu/MOSS

| Thành phần | Nguồn (byte) | Full-T5 payload (byte) |
|---|---:|---:|
| Backbone | 415,319,040 | 24,998,112 |
| Heads | 52,219,622 | 3,141,772 |
| MOSS decoder | 44,198,912 | 2,755,928 |
| Acoustic ONNX | 7,207,223 | 1,810,702 |
| **Toàn bộ 13 tài nguyên + index + preset** | **520,661,768** | **34,788,819** |

Full-T5 lượng tử hóa 134,974,464 giá trị trọng số (ma trận FP32 và
mã INT8 acoustic), giảm khoảng 93.32% so với tổng 13 tài nguyên gốc.
Hybrid BBMOD2 (chỉ Backbone T5) là 130,600,042 byte.
Bản Full-T5 có 341 section, kiểm tra SHA-256 qua C++ bản địa.
Số dung lượng cuối cùng bao gồm catalog giọng sẵn 25 preset đã xác minh
và phần metadata; không gồm runtime cài đặt.

**Giới hạn chất lượng**: smoke test FP32 2.32s, Hybrid 2.56s, Full-T5
1.04s cho cùng một câu. Full-T5 có dấu hiệu cắt ngắn lời, không dùng
production; Hybrid chưa đạt kiểm định CER/WER/MOS/SECS. Native chứng minh
các toán tử trên tensor thật; chưa thực hiện toàn bộ graph TTS trên trit.

## Tách bạch công nghệ

- Một file BBMOD2 chứa đồ thị/cấu hình, ma trận Backbone T5, 
  Heads (text/audio embeddings), MOSS decoder và acoustic matrix.
- Native C++17: SHA-256, nạp model, tra cứu tensor, reusable packed handle,
  matvec/transpose, gather embedding, Conv1D trực tiếp trên packed data.
- Rust SDK: RAII/FFI không crate ngoài; sử dụng C ABI chung.
- Cài offline trên Windows: Install-Backbone.ps1 xác minh hash, không admin,
  không sửa PATH, lưu DLL và model theo SHA-256; runtime.json là điểm khám phá.
- Các app chưa được sửa. Coco/TTS-Rust cần adapter gọi ABI/descriptor.
- TTS end-to-end vẫn phải export gần đúng về layout ONNX và chạy graph
  tương thích. Native không phụ thuộc ONNX/Python cho các toán tử riêng.
  Không tự nhận là mô hình độc lập với VieNeu/MOSS về đào tạo. Clone riêng
  chưa có encoder, denoiser hoặc SEA-G2P trong bundle.

## Hướng dẫn

[Đặc tả BBMOD2 + C ABI + cài đặt](docs/BBMOD2.md) ·
[Rust SDK](sdk/rust/) · [Native ABI header](native/backbone.h) ·
[Báo cáo thực nghiệm v0.2](docs/evidence/v0.2/)

Windows tải archive native và một pack BBMOD2 từ cùng release. Xác minh
SHA256SUMS, giải nén native, chạy Install-Backbone.ps1 với đường dẫn pack
và SHA-256 chính thức. Không tải lại model gốc hoặc các file 415 MB.
Các ứng dụng đọc %LOCALAPPDATA%/CVNSS4.0/Backbone/runtime.json.
Không thay đổi mô hình hoặc DLL tại chỗ, mỗi bản cập nhật dùng content hash mới.

## Nghiệm thu tiếp theo

- [x] Định dạng model độc lập, không cần tải lại nguồn khi đã có pack.
- [x] Kernel native trực tiếp trên tensor thực của bốn thành phần.
- [x] Bộ cài dùng chung theo người dùng, Rust FFI; CI Windows/Linux.
- [ ] Graph executor native hoàn chỉnh: transformer/KV/attention,
  dynamic acoustic quantization, MOSS decoder đầy đủ.
- [ ] QAT và đánh giá chất lượng TTS/clone trước khi công bố stable.
- [ ] Tích hợp consumer Coco và TTS-Rust, test Windows vật lý.

---

# v0.1.0 — Previous T5 Backbone-only experiment

**v0.1.0 — Research preview** | [Releases](https://github.com/xulytiengviet/Backbone/releases) | [CI](https://github.com/xulytiengviet/Backbone/actions)

Kho tài nguyên AI dùng chung, bắt đầu từ mô hình VieNeu-TTS v3 Turbo mà
Coco Studio sử dụng. Mục tiêu: một bản trọng số được xác thực, nhiều ứng
dụng local, không tải trùng. Lõi lượng tử hóa tam phân tương thích cách
đóng gói T5 của CDCABI. **Không phải BitNet, không tuyên bố chất lượng bằng FP32.**

## Kết quả đã đo trên mô hình thật (Linux CPU, 2026-12-19)

| Biến thể | Trọng số được lượng tử hóa | Payload (byte) | ZIP thực đo (byte) | WAV smoke |
|---|---:|---:|---:|---|
| FP32 gốc | — | 415,319,040 | — | 2.32 s |
| T5-Hybrid (ma trận) | 103,809,024 | 24,998,112 | 24,019,854 | 2.56 s |
| T5-Strict (mọi FLOAT) | 103,829,760 | 24,920,544 | 23,989,893 | 7.36 s |

Strict đã lượng tử hóa 100% giá trị FP32 trong **riêng tệp Backbone**, giảm
94.00% payload; Hybrid giữ 82,944 byte vector FP32 (99.98% byte nguồn được
lượng tử hóa) và có tín hiệu thời lượng gần baseline hơn trong phép thử một câu.
Cả hai tạo WAV 48 kHz không rỗng/không im lặng qua Coco CPU ONNX bằng cách
**tái tạo trọng số FP32 gần đúng**. Strict phát kéo dài bất thường, không nên
thay preset production. Đây là smoke test, chưa có ASR/CER/WER, MOS, SECS,
độ ổn định nhiều giọng hay clone. Không dùng tỷ lệ giảm dung lượng để tuyên
bố tốc độ nhanh hơn. Xem [evidence](docs/evidence/), [đặc tả](docs/T5-FORMAT.md).

## Kiến trúc

```text
Coco/TTS-Rust/app future
          |
          v
%LOCALAPPDATA%/CVNSS4.0/Backbone (BACKBONE_HOME override)
  objects/<SHA256>               verified content-addressed assets
  models/vieneu-v3-turbo-coco-fp32-v1/     immutable flat compatible view
  models/vieneu-v3-turbo-coco-fp32-v1-support/  no large FP32 Backbone

Source ONNX external tensor maps -> grouped T5 converter -> 24-byte blocks
                                        |                      |
                        compatible lossy FP32 restore    native C packed dot
                        existing Coco ONNX runtime       reference kernel only
```

## Cài đặt và tái dùng

Python 3.11+; CLI quản lý cache chỉ dùng thư viện chuẩn. Conversion & test
cần NumPy/ONNX. Native C kernel có thể build độc lập bằng CMake.

```sh
git clone https://github.com/xulytiengviet/Backbone.git
cd Backbone
python -m pip install ".[convert]"
python -m backbone ensure
```

Kiểm tra lại bằng `python -m backbone verify PATH`, trong đó PATH là đường dẫn **được in ra từ ensure**.
Nếu đã có Coco, tái dùng ngay và kiểm tra hash, không cần Internet:

```powershell
python -m backbone ensure --import-coco "D:\\Coco\\turbo" --offline
```

Chỉ các file còn thiếu mới được tải nếu bỏ `--offline`. Cache gốc nhiều
ứng dụng không tự động được phát hiện; chỉ định thư mục Coco rõ ràng.
Không xóa/thay đổi mô hình nguồn khi tạo bản thí nghiệm.

## Tạo pack tam phân

```sh
python -m backbone quantize /path/to/verified/model pack-hybrid
python -m backbone quantize /path/to/verified/model pack-strict --all-f32
python -m backbone inspect pack-strict
python -m backbone materialize pack-hybrid /path/to/verified/model trit-view
```

Hoặc dùng ZIP thí nghiệm trong Releases, giải nén thành thư mục pack rồi
chỉ tải phần hỗ trợ (~105.34 MB), **không tải lại Backbone gốc 415 MB**:

```sh
python -m backbone ensure --support-only
python -m backbone materialize /path/to/unzipped/pack /path/to/support trit-view
```

Chỉ định `trit-view` cho runtime hỗ trợ layout Coco. Không ghi đè thư mục
`Coco/turbo`, vì hash trọng số khôi phục không còn trùng bộ original.
ONNX hiện vẫn cần khôi phục khoảng 415 MB trên đĩa và chạy FLOAT; chưa
có graph executor T5 end-to-end. Pack strict không chứa bản gốc hoặc các file
MOSS/Heads, nên 24.92 MB không phải toàn bộ TTS AI. Chỉ riêng 12 asset còn lại
+ T5-Strict tương đương khoảng 130.26 MB chưa nén, chưa tính runtime và bản
FP32 được tái tạo. Clone cần thêm mô hình khác.

## Nghiệm thu và hướng phát triển

- [x] Manifest chính thức Coco, ghim revision, SHA256 và kích thước (13 tệp).
- [x] Cache theo hash, import file offline, không sửa mô hình nguồn.
- [x] T5 codec, tensor-aware projection và C11 packed-dot reference.
- [x] Chuyển đổi thực trên 415 MB, khôi phục/đối chiếu checksum.
- [x] Unit test, fixture ONNX và smoke WAV từ mô hình thật CPU.
- [ ] Kiểm định nghe mù, CER/WER, MOS/SECS, voice clone, nhiều seed/giọng.
- [ ] Native graph executor (C/Rust), matmul SIMD, KV cache, RAM/latency.
- [ ] Adapter Coco và TTS-Rust, kiểm thử Windows 10/11 trên máy vật lý.
- [ ] QAT/teacher distillation để nâng chất lượng Strict; không trộn bản Base/INT8.

[Provenance & giấy phép](docs/PROVENANCE.md) · [T5/1 wire format](docs/T5-FORMAT.md)
· [Apache-2.0](LICENSE)

## HTML / JavaScript TTS SDK

[Backbone Web SDK v0.1.0](sdk/web/README.md): embed a small JavaScript
client in HTML and use one local BBMOD2 model via a shared loopback
speech compatibility service. Includes example page, WAV API, preset
voices and token/CORS controls. Requires Python/ONNX compatibility
runtime once on the PC; no per-page model downloads. Research only.

## Backbone Connect — one-click Windows x64

[Voice Studio](https://xulytiengviet.github.io/Backbone/) ·
[Download Backbone-Connect.exe](https://github.com/xulytiengviet/Backbone/releases/download/connect-v0.1.0-2/Backbone-Connect.exe) (26 KB launcher) ·
[Offline complete kit](https://github.com/xulytiengviet/Backbone/releases/download/connect-v0.1.0-2/Backbone-Connect-Offline-Windows-x64.zip) (223 MB).
Launch automatically prepares and verifies the shared runtime/model and opens
the browser with one-use pairing, no manual token. Read [Connect documentation](sdk/connect/README.md).
Embedded Windows inference and pairing smoke passed:
[CI](https://github.com/xulytiengviet/Backbone/actions/runs/50712164294).
Still experimental ONNX compatibility, not full browser-native TTS.
