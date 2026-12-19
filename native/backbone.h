#ifndef BACKBONE_CORE_H
#define BACKBONE_CORE_H
#include <stdint.h>
#include <stddef.h>
#if defined(_WIN32)
# if defined(BACKBONE_BUILD_SHARED)
#  define BB_API __declspec(dllexport)
# else
#  define BB_API __declspec(dllimport)
# endif
# define BB_CALL __cdecl
#else
# define BB_API __attribute__((visibility("default")))
# define BB_CALL
#endif
#ifdef __cplusplus
extern "C" {
#endif
#define BB_ABI_VERSION UINT32_C(0x00020000)
#define BB_NAME_MAX 96
enum { BB_OK=0, BB_INVALID=-1, BB_IO=-2, BB_FORMAT=-3, BB_INTEGRITY=-4, BB_CAPACITY=-5 };
enum { BB_RAW=0, BB_T5=1, BB_F32=2 };
typedef struct bb_model bb_model;
typedef struct bb_tensor bb_tensor;
typedef struct bb_entry_info {
    uint32_t kind;
    uint32_t rank;
    uint64_t dims[8];
    uint64_t stored_bytes;
    uint64_t logical_bytes;
    char name[BB_NAME_MAX];
} bb_entry_info;
/* C ABI. Model handles are immutable. Calls on one handle are serialized;
 * caller must not close a handle concurrently with another operation. */
BB_API uint32_t BB_CALL bb_abi_version(void);
BB_API int BB_CALL bb_model_open(const char *utf8_path, bb_model **out);
BB_API void BB_CALL bb_model_close(bb_model *model);
BB_API int BB_CALL bb_model_verify(bb_model *model);
BB_API int BB_CALL bb_model_count(const bb_model *model, uint32_t *count);
BB_API int BB_CALL bb_model_entry(const bb_model *model,uint32_t index,bb_entry_info *out);
BB_API int BB_CALL bb_model_find(const bb_model *model,const char *name,uint32_t *index);
/* Every read verifies the entry SHA-256; caller supplies output capacity. */
BB_API int BB_CALL bb_read_payload(bb_model *model,uint32_t index,uint8_t *out,size_t cap);
BB_API int BB_CALL bb_read_f32(bb_model *model,uint32_t index,float *out,size_t count);
/* y = W*x (transpose=0) or y = W^T*x (transpose=1). W row-major.
 * Uses packed ternary records directly, no dense reconstruction. */
BB_API int BB_CALL bb_matvec_f32(bb_model *model,uint32_t index,int transpose,
                                const float *x,size_t nx,float *y,size_t ny);
/* Reusable packed handle: verify and load once, then execute repeatedly. */
BB_API int BB_CALL bb_tensor_load(bb_model *model,uint32_t index,bb_tensor **out);
BB_API void BB_CALL bb_tensor_close(bb_tensor *tensor);
BB_API int BB_CALL bb_tensor_info(const bb_tensor *tensor,bb_entry_info *out);
BB_API int BB_CALL bb_tensor_matvec(const bb_tensor *tensor,int transpose,
                                    const float *x,size_t nx,float *y,size_t ny);
/* Flatten all leading dimensions into rows, useful for text/audio embeddings. */
BB_API int BB_CALL bb_tensor_gather_row(const bb_tensor *tensor,uint64_t row,float *out,size_t count);
/* Reference non-grouped Conv1D, weights [out,in,k], channel-first activations.
 * Input/output lengths explicit; zero padding, stride and dilation. No bias. */
BB_API int BB_CALL bb_tensor_conv1d(const bb_tensor *tensor,
                                    const float *x,size_t nx,size_t input_frames,
                                    size_t stride,size_t dilation,size_t pad,
                                    float *y,size_t ny);
#ifdef __cplusplus
}
#endif
#endif
