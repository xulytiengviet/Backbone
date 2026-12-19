#include "backbone.h"
#include <cstdio>
#include <filesystem>
#include <string>
#if defined(_WIN32)
int wmain(int argc,wchar_t **argv){
#else
int main(int argc,char **argv){
#endif
    if(argc!=2){std::fprintf(stderr,"usage: bbinspect model.bbm\n");return 2;}
    std::string utf8=std::filesystem::path(argv[1]).u8string();
    bb_model *m=nullptr;int s=bb_model_open(utf8.c_str(),&m);
    if(s){std::fprintf(stderr,"open: %d\n",s);return 1;}
    s=bb_model_verify(m);if(s){std::fprintf(stderr,"verify: %d\n",s);bb_model_close(m);return 1;}
    uint32_t count=0;bb_model_count(m,&count);
    std::printf("ABI %08x; %u verified sections\n",bb_abi_version(),count);
    for(uint32_t i=0;i<count;i++){
        bb_entry_info e{};bb_model_entry(m,i,&e);
        std::printf("%s type=%u shape=",e.name,e.kind);
        for(uint32_t j=0;j<e.rank;j++)std::printf("%s%llu",j?"x":"",static_cast<unsigned long long>(e.dims[j]));
        std::printf(" stored=%llu\n",static_cast<unsigned long long>(e.stored_bytes));
    }
    bb_model_close(m);return 0;
}
