# Backbone • CVNSS4.0 shared AI model core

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
