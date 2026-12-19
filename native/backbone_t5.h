#ifndef BACKBONE_T5_H
#define BACKBONE_T5_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
#define BB_T5_GROUP 100u
#define BB_T5_RECORD 24u
/* Grouped T5 record: little-endian binary32 scale + 20 CDCABI T5 bytes.
 * Inputs are float32 activations; output is scaled dot; no full weight expansion.
 * Returns 0 on success, -1 on invalid arguments, -2 on malformed data. */
int bb_t5_dot_f32(const float *x, size_t n, const uint8_t *records,
                  size_t length, float *out);
#ifdef __cplusplus
}
#endif
#endif
