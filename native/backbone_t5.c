#include "backbone_t5.h"
#include <float.h>
#include <math.h>
#include <string.h>
#if FLT_RADIX != 2 || FLT_MANT_DIG != 24 || FLT_MAX_EXP != 128
#error IEEE binary32 float required
#endif
_Static_assert(sizeof(float)==4,"IEEE binary32 required");
int bb_t5_dot_f32(const float *x, size_t n, const uint8_t *r, size_t len, float *out){
    if (!x || !r || !out || !n) return -1;
    size_t groups=n/BB_T5_GROUP+(n%BB_T5_GROUP!=0);
    if (groups>SIZE_MAX/BB_T5_RECORD || len!=groups*BB_T5_RECORD) return -1;
    double total=0.0; size_t index=0;
    for(size_t b=0;b<groups;b++,r+=BB_T5_RECORD){
        uint32_t bits=(uint32_t)r[0]|((uint32_t)r[1]<<8)|((uint32_t)r[2]<<16)|((uint32_t)r[3]<<24);
        float scale; memcpy(&scale,&bits,4);
        if(!isfinite(scale)||scale<0) return -2;
        double block=0.0;
        for(size_t j=4;j<BB_T5_RECORD;j++){
            unsigned v=r[j];
            if(v>242) return -2;
            for(unsigned p=81;p;p/=3){
                int d=(int)(v/p)-1; v%=p;
                if(index<n){
                    float z=x[index++];
                    if(!isfinite(z)) return -1;
                    if(d==1) block+=z;
                    else if(d==-1) block-=z;
                } else if(d!=0) return -2;
            }
        }
        total+=scale*block;
    }
    if(!isfinite(total)||fabs(total)>FLT_MAX) return -2;
    *out=(float)total; return 0;
}
