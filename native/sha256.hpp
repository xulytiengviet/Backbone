#pragma once
#include <array>
#include <cstdint>
#include <cstddef>
#include <cstring>
/* Small portable SHA-256 implementation, FIPS 180-4. */
class BB_SHA256 {
    uint32_t s[8]={0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    uint8_t block[64]{};
    size_t used=0;uint64_t bytes=0;
    static uint32_t rot(uint32_t x,unsigned n){return (x>>n)|(x<<(32-n));}
    void compress(const uint8_t *p){
        static constexpr uint32_t k[64]={
         0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
         0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
         0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
         0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
         0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
         0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
         0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
         0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
        uint32_t w[64];
        for(unsigned i=0;i<16;i++)w[i]=(uint32_t(p[i*4])<<24)|(uint32_t(p[i*4+1])<<16)|(uint32_t(p[i*4+2])<<8)|p[i*4+3];
        for(unsigned i=16;i<64;i++){auto a=w[i-15],b=w[i-2];w[i]=(rot(a,7)^rot(a,18)^(a>>3))+w[i-16]+(rot(b,17)^rot(b,19)^(b>>10))+w[i-7];}
        uint32_t a=s[0],b=s[1],c=s[2],d=s[3],e=s[4],f=s[5],g=s[6],h=s[7];
        for(unsigned i=0;i<64;i++){uint32_t t1=h+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+k[i]+w[i];uint32_t t2=(rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c));h=g;g=f;f=e;e=d+t1;d=c;c=b;b=a;a=t1+t2;}
        s[0]+=a;s[1]+=b;s[2]+=c;s[3]+=d;s[4]+=e;s[5]+=f;s[6]+=g;s[7]+=h;
    }
public:
    void update(const uint8_t *p,size_t n){
        bytes+=n;
        while(n){size_t z=n<64-used?n:64-used;std::memcpy(block+used,p,z);used+=z;p+=z;n-=z;if(used==64){compress(block);used=0;}}
    }
    std::array<uint8_t,32> final(){
        uint64_t bits=bytes*8;block[used++]=128;
        if(used>56){std::memset(block+used,0,64-used);compress(block);used=0;}
        std::memset(block+used,0,56-used);
        for(unsigned i=0;i<8;i++)block[63-i]=uint8_t(bits>>(8*i));
        compress(block);std::array<uint8_t,32> result{};
        for(unsigned i=0;i<8;i++)for(unsigned j=0;j<4;j++)result[i*4+j]=uint8_t(s[i]>>(24-8*j));
        return result;
    }
};
