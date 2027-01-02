#pragma once
#include <zlib.h>

// Common v1 encoding for model imports and baked animation poses.
namespace mote::exchange {
struct PackedArrays {
    size_t remaining=512ull*1024*1024,encoded=0;
    template<class T> NSDictionary *pack(const std::vector<T> &v,uint width,bool delta=false) {
        size_t bytes=v.size()*sizeof(T),count=v.size()/width;
        check(bytes && bytes<=remaining,"Model exceeds the 512 MiB decoded array budget");
        remaining-=bytes;
        uLongf size=compressBound(bytes);
        NSMutableData *data=[NSMutableData dataWithLength:size];
        check(compress2((Bytef *)data.mutableBytes,&size,(const Bytef *)v.data(),bytes,1)==Z_OK,"Cannot pack mesh data");
        data.length=size;
        encoded+=4*((size+2)/3);
        check(encoded<=snapshotBytes,"Model exceeds the snapshot budget");
        NSString *z=[data base64EncodedStringWithOptions:0];
        if (delta) return @{@"count":@(count),@"zlib":z,@"delta":@YES};
        return @{@"count":@(count),@"zlib":z};
    }
};
}
