#include "backbone.h"
#include "sha256.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_set>
#include <vector>

static_assert(sizeof(float)==4 && std::numeric_limits<float>::is_iec559,"binary32 required");
namespace {
constexpr uint64_t LIMIT=2000000000;
constexpr size_t HEAD=24, ESIZE=224, GROUP=100, REC=24;
uint32_t u32(const uint8_t *p){return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24);}
uint64_t u64(const uint8_t *p){return uint64_t(u32(p))|(uint64_t(u32(p+4))<<32);}
float f32(const uint8_t *p){uint32_t b=u32(p);float f;std::memcpy(&f,&b,4);return f;}
struct Entry { bb_entry_info info{};uint64_t offset=0;std::array<uint8_t,32> sha{}; };
bool safe_name(const std::string &s){
    if(s.empty()||s.size()>=BB_NAME_MAX)return false;
    size_t start=0;
    for(size_t i=0;i<=s.size();i++){
        if(i==s.size()||s[i]=='/'){
            auto x=s.substr(start,i-start);if(x.empty()||x=="."||x=="..")return false;start=i+1;
        }else{char c=s[i];if(!((c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='_'||c=='-'||c=='.'))return false;}
    }
    return true;
}
bool read_exact(std::ifstream &f,uint8_t *p,size_t n){
    if(!n)return true;
    return !!f.read(reinterpret_cast<char*>(p),static_cast<std::streamsize>(n));
}
int check_t5(const uint8_t *p,size_t count){
    size_t blocks=(count+99)/100;
    for(size_t i=0;i<blocks;i++,p+=REC){
        float a=f32(p);if(!std::isfinite(a)||a<0)return BB_FORMAT;
        for(size_t j=4;j<REC;j++)if(p[j]>242)return BB_FORMAT;
        if(i+1==blocks&&count%100){
            for(size_t k=count%100;k<100;k++){
                static constexpr unsigned pow3[]={81,27,9,3,1};
                if((p[4+k/5]/pow3[k%5])%3!=1)return BB_FORMAT;
            }
        }
    }
    return BB_OK;
}
template<class F> int for_weights(const Entry &e,const std::vector<uint8_t> &p,F fn){
    const size_t count=static_cast<size_t>(e.info.logical_bytes/4);
    if(e.info.kind==BB_F32){
        for(size_t i=0;i<count;i++){float w=f32(p.data()+4*i);if(!std::isfinite(w))return BB_FORMAT;fn(i,w);}
    }else if(e.info.kind==BB_T5){
        int status=check_t5(p.data(),count);if(status)return status;
        size_t i=0;
        for(size_t base=0;i<count;base+=REC){
            float scale=f32(p.data()+base);
            for(size_t j=4;j<REC&&i<count;j++){
                unsigned v=p[base+j];
                for(unsigned pow=81;pow&&i<count;pow/=3){
                    int q=int(v/pow)-1;v%=pow;
                    fn(i++,q==0?0.0f:q>0?scale:-scale);
                }
            }
        }
    }else return BB_INVALID;
    return BB_OK;
}
}
struct bb_model {
    std::ifstream f;
    std::vector<Entry> entries;
    std::mutex lock;
};
namespace {
int read_entry(bb_model *m,uint32_t index,std::vector<uint8_t> &v){
    if(!m||index>=m->entries.size())return BB_INVALID;
    const Entry &e=m->entries[index];
    v.resize(static_cast<size_t>(e.info.stored_bytes));
    std::lock_guard<std::mutex> guard(m->lock);
    m->f.clear();m->f.seekg(static_cast<std::streamoff>(e.offset));
    if(!m->f||!read_exact(m->f,v.data(),v.size()))return BB_IO;
    BB_SHA256 h;h.update(v.data(),v.size());if(h.final()!=e.sha)return BB_INTEGRITY;
    return BB_OK;
}
int verify_entry(bb_model *m,const Entry &e){
    std::array<uint8_t,65536> b{};
    std::lock_guard<std::mutex> guard(m->lock);
    m->f.clear();m->f.seekg(static_cast<std::streamoff>(e.offset));
    if(!m->f)return BB_IO;
    BB_SHA256 h;
    uint64_t left=e.info.stored_bytes;
    while(left){size_t n=static_cast<size_t>(std::min<uint64_t>(left,b.size()));if(!read_exact(m->f,b.data(),n))return BB_IO;h.update(b.data(),n);left-=n;}
    return h.final()==e.sha?BB_OK:BB_INTEGRITY;
}
}
extern "C" {
uint32_t BB_CALL bb_abi_version(void){return BB_ABI_VERSION;}
int BB_CALL bb_model_open(const char *path,bb_model **out){
    if(!path||!out)return BB_INVALID;
    *out=nullptr;
    try{
        auto m=std::make_unique<bb_model>();
        m->f.open(std::filesystem::u8path(path),std::ios::binary|std::ios::ate);
        if(!m->f)return BB_IO;
        auto end=m->f.tellg();
        if(end<static_cast<std::streamoff>(HEAD)||end>static_cast<std::streamoff>(LIMIT))return BB_FORMAT;
        uint64_t size=static_cast<uint64_t>(end);m->f.seekg(0);
        std::array<uint8_t,HEAD> b{};if(!read_exact(m->f,b.data(),b.size()))return BB_IO;
        const uint8_t magic[]={ 'B','B','M','O','D','2',0,0 };
        uint32_t n=u32(b.data()+8);
        uint64_t cursor=HEAD+uint64_t(n)*ESIZE;
        if(std::memcmp(b.data(),magic,8)||!n||n>10000||u32(b.data()+12)!=ESIZE||u64(b.data()+16)!=size||cursor>size)return BB_FORMAT;
        std::unordered_set<std::string> names;
        m->entries.reserve(n);
        for(uint32_t i=0;i<n;i++){
            std::array<uint8_t,ESIZE> row{};if(!read_exact(m->f,row.data(),row.size()))return BB_IO;
            auto nul=std::find(row.begin(),row.begin()+96,0);
            if(nul==row.begin()+96||std::any_of(nul,row.begin()+96,[](uint8_t c){return c!=0;}))return BB_FORMAT;
            std::string name(reinterpret_cast<char*>(row.data()),static_cast<size_t>(nul-row.begin()));if(!safe_name(name)||!names.insert(name).second)return BB_FORMAT;
            Entry e;
            std::memcpy(e.info.name,name.data(),name.size());e.info.kind=u32(row.data()+96);e.info.rank=u32(row.data()+100);
            if(e.info.rank>8)return BB_FORMAT;
            uint64_t count=1;
            for(unsigned j=0;j<8;j++){uint64_t d=u64(row.data()+104+8*j);e.info.dims[j]=d;
                if(j<e.info.rank){if(!d||count>LIMIT/4/d)return BB_FORMAT;count*=d;}else if(d)return BB_FORMAT;}
            e.offset=u64(row.data()+168);e.info.stored_bytes=u64(row.data()+176);e.info.logical_bytes=u64(row.data()+184);
            std::copy_n(row.data()+192,32,e.sha.begin());
            if(e.offset!=cursor||e.info.stored_bytes>size-cursor)return BB_FORMAT;
            if(e.info.kind==BB_RAW){if(e.info.rank||e.info.stored_bytes!=e.info.logical_bytes)return BB_FORMAT;}
            else if(e.info.kind==BB_T5||e.info.kind==BB_F32){
                uint64_t expect=e.info.kind==BB_T5?((count+99)/100)*24:count*4;
                if(!e.info.rank||e.info.logical_bytes!=count*4||e.info.stored_bytes!=expect)return BB_FORMAT;
            }else return BB_FORMAT;
            cursor+=e.info.stored_bytes;m->entries.push_back(e);
        }
        if(cursor!=size)return BB_FORMAT;
        *out=m.release();return BB_OK;
    }catch(...){return BB_IO;}
}
void BB_CALL bb_model_close(bb_model *m){delete m;}
int BB_CALL bb_model_verify(bb_model *m){
    if(!m)return BB_INVALID;
    try{for(const auto &e:m->entries){int s=verify_entry(m,e);if(s)return s;}return BB_OK;}catch(...){return BB_IO;}
}
int BB_CALL bb_model_count(const bb_model *m,uint32_t *count){if(!m||!count)return BB_INVALID;*count=static_cast<uint32_t>(m->entries.size());return BB_OK;}
int BB_CALL bb_model_entry(const bb_model *m,uint32_t index,bb_entry_info *out){if(!m||!out||index>=m->entries.size())return BB_INVALID;*out=m->entries[index].info;return BB_OK;}
int BB_CALL bb_model_find(const bb_model *m,const char *name,uint32_t *index){
    if(!m||!name||!index)return BB_INVALID;
    for(uint32_t i=0;i<m->entries.size();i++)if(std::strcmp(m->entries[i].info.name,name)==0){*index=i;return BB_OK;}
    return BB_INVALID;
}
int BB_CALL bb_read_payload(bb_model *m,uint32_t index,uint8_t *out,size_t cap){
    if(!m||!out||index>=m->entries.size())return BB_INVALID;
    if(cap<m->entries[index].info.stored_bytes)return BB_CAPACITY;
    try{std::vector<uint8_t> b;int s=read_entry(m,index,b);if(s)return s;if(!b.empty())std::memcpy(out,b.data(),b.size());return BB_OK;}catch(...){return BB_IO;}
}
int BB_CALL bb_read_f32(bb_model *m,uint32_t index,float *out,size_t count){
    if(!m||!out||index>=m->entries.size())return BB_INVALID;
    const auto &e=m->entries[index];if(e.info.kind==BB_RAW)return BB_INVALID;
    if(count<e.info.logical_bytes/4)return BB_CAPACITY;
    try{std::vector<uint8_t> b;int s=read_entry(m,index,b);if(s)return s;return for_weights(e,b,[&](size_t i,float w){out[i]=w;});}catch(...){return BB_IO;}
}
int BB_CALL bb_matvec_f32(bb_model *m,uint32_t index,int transpose,const float *x,size_t nx,float *y,size_t ny){
    bb_tensor *t=nullptr;int status=bb_tensor_load(m,index,&t);
    if(status)return status;
    status=bb_tensor_matvec(t,transpose,x,nx,y,ny);
    bb_tensor_close(t);return status;
}
}
struct bb_tensor { Entry entry; std::vector<uint8_t> data; };
namespace {
float weight_at(const bb_tensor *t,size_t i){
    if(t->entry.info.kind==BB_F32)return f32(t->data.data()+4*i);
    static constexpr unsigned powers[]={81,27,9,3,1};
    auto p=t->data.data()+(i/100)*24;
    unsigned k=static_cast<unsigned>(i%100);
    int q=int((p[4+k/5]/powers[k%5])%3)-1;
    float a=f32(p);return q==0?0.0f:q>0?a:-a;
}
bool finite_result(double v){return std::isfinite(v)&&std::abs(v)<=std::numeric_limits<float>::max();}
}
extern "C" {
int BB_CALL bb_tensor_load(bb_model *m,uint32_t index,bb_tensor **out){
    if(!m||!out||index>=m->entries.size())return BB_INVALID;
    *out=nullptr;const auto &e=m->entries[index];if(e.info.kind==BB_RAW)return BB_INVALID;
    try{
        auto t=std::make_unique<bb_tensor>();t->entry=e;
        int s=read_entry(m,index,t->data);if(s)return s;
        if(e.info.kind==BB_T5)s=check_t5(t->data.data(),static_cast<size_t>(e.info.logical_bytes/4));
        else s=for_weights(e,t->data,[](size_t,float){});
        if(s)return s;
        *out=t.release();return BB_OK;
    }catch(...){return BB_IO;}
}
void BB_CALL bb_tensor_close(bb_tensor *t){delete t;}
int BB_CALL bb_tensor_info(const bb_tensor *t,bb_entry_info *out){if(!t||!out)return BB_INVALID;*out=t->entry.info;return BB_OK;}
int BB_CALL bb_tensor_matvec(const bb_tensor *t,int transpose,const float *x,size_t nx,float *y,size_t ny){
    if(!t||!x||!y||(transpose!=0&&transpose!=1))return BB_INVALID;
    const auto &e=t->entry;if(e.info.rank!=2)return BB_INVALID;
    size_t rows=static_cast<size_t>(e.info.dims[0]),cols=static_cast<size_t>(e.info.dims[1]);
    if(nx!=(transpose?rows:cols)||ny!=(transpose?cols:rows))return BB_CAPACITY;
    for(size_t i=0;i<nx;i++)if(!std::isfinite(x[i]))return BB_INVALID;
    try{
        std::vector<double> acc(ny,0);
        int s=for_weights(e,t->data,[&](size_t i,float w){size_t r=i/cols,c=i%cols;if(transpose)acc[c]+=double(w)*x[r];else acc[r]+=double(w)*x[c];});
        if(s)return s;
        for(size_t i=0;i<ny;i++)if(!finite_result(acc[i]))return BB_FORMAT;
        for(size_t i=0;i<ny;i++)y[i]=static_cast<float>(acc[i]);
        return BB_OK;
    }catch(...){return BB_IO;}
}
int BB_CALL bb_tensor_gather_row(const bb_tensor *t,uint64_t row,float *out,size_t count){
    if(!t||!out||t->entry.info.rank<2)return BB_INVALID;
    const auto &e=t->entry.info;
    uint64_t cols=e.dims[e.rank-1],rows=(e.logical_bytes/4)/cols;
    if(row>=rows||count<cols)return BB_CAPACITY;
    for(size_t i=0;i<cols;i++)out[i]=weight_at(t,static_cast<size_t>(row*cols+i));
    return BB_OK;
}
int BB_CALL bb_tensor_conv1d(const bb_tensor *t,const float *x,size_t nx,size_t frames,size_t stride,size_t dilation,size_t pad,float *y,size_t ny){
    if(!t||!x||!y||!frames||!stride||!dilation||t->entry.info.rank!=3)return BB_INVALID;
    const auto &e=t->entry.info;
    size_t out=static_cast<size_t>(e.dims[0]),in=static_cast<size_t>(e.dims[1]),k=static_cast<size_t>(e.dims[2]);
    if(frames>LIMIT||pad>LIMIT||stride>LIMIT||dilation>LIMIT||in>SIZE_MAX/frames||nx!=in*frames)return BB_CAPACITY;
    if(k-1>(SIZE_MAX-1)/dilation||pad>(SIZE_MAX-frames)/2)return BB_CAPACITY;
    size_t receptive=(k-1)*dilation+1,padded=frames+2*pad;
    if(receptive>padded)return BB_CAPACITY;
    size_t n=(padded-receptive)/stride+1;
    if(out>SIZE_MAX/n||ny!=out*n)return BB_CAPACITY;
    for(size_t i=0;i<nx;i++)if(!std::isfinite(x[i]))return BB_INVALID;
    try{
        std::vector<float> temp(ny);
        for(size_t o=0;o<out;o++)for(size_t f=0;f<n;f++){
            double acc=0;
            for(size_t c=0;c<in;c++)for(size_t j=0;j<k;j++){
                size_t pos=f*stride+j*dilation;
                if(pos>=pad&&pos-pad<frames)acc+=double(weight_at(t,(o*in+c)*k+j))*x[c*frames+pos-pad];
            }
            if(!finite_result(acc))return BB_FORMAT;
            temp[o*n+f]=static_cast<float>(acc);
        }
        std::copy(temp.begin(),temp.end(),y);return BB_OK;
    }catch(...){return BB_IO;}
}
}
