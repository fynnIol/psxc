// Windows x64 desktop duplication and batched grayscale template proposals.
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>

#include <wrl/client.h>
#include <cstring>
#include <memory>
#include <algorithm>
using Microsoft::WRL::ComPtr;
#define API extern "C" __declspec(dllexport)
#define CHECK(x) do { HRESULT status_=(x); if(FAILED(status_)) throw status_; } while(0)

struct Device {
    ComPtr<ID3D11Device> dev;
    ComPtr<ID3D11DeviceContext> ctx;
    void init(IDXGIAdapter* adapter) {
        D3D_FEATURE_LEVEL level = D3D_FEATURE_LEVEL_11_0;
        CHECK(D3D11CreateDevice(adapter,D3D_DRIVER_TYPE_UNKNOWN,nullptr,0,&level,1,
              D3D11_SDK_VERSION,&dev,nullptr,&ctx));
    }
};

struct Desktop : Device {
    ComPtr<IDXGIOutputDuplication> stream;
    ComPtr<ID3D11Texture2D> staging;
    D3D11_BOX crop{};
    Desktop(UINT x,UINT y,UINT w,UINT h) {
        ComPtr<IDXGIFactory1> factory;
        CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        for(UINT i=0;;i++) {
            ComPtr<IDXGIAdapter1> adapter;
            CHECK(factory->EnumAdapters1(i,&adapter));
            for(UINT j=0;;j++) {
                ComPtr<IDXGIOutput> output;
                if(FAILED(adapter->EnumOutputs(j,&output))) break;
                DXGI_OUTPUT_DESC d{};
                CHECK(output->GetDesc(&d));
                auto r=d.DesktopCoordinates;
                if(!d.AttachedToDesktop || r.left || r.top) continue;
                if(d.Rotation!=DXGI_MODE_ROTATION_IDENTITY || x+w>UINT(r.right) || y+h>UINT(r.bottom))
                    throw E_INVALIDARG;
                init(adapter.Get());
                ComPtr<IDXGIOutput1> out;
                CHECK(output.As(&out));
                CHECK(out->DuplicateOutput(dev.Get(),&stream));
                crop={x,y,0,x+w,y+h,1};
                D3D11_TEXTURE2D_DESC tex{};
                tex.Width=w; tex.Height=h; tex.MipLevels=tex.ArraySize=tex.SampleDesc.Count=1;
                tex.Format=DXGI_FORMAT_B8G8R8A8_UNORM;
                tex.Usage=D3D11_USAGE_STAGING;
                tex.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
                CHECK(dev->CreateTexture2D(&tex,nullptr,&staging));
                return;
            }
        }
    }
    int grab(unsigned char* dest) {
        DXGI_OUTDUPL_FRAME_INFO info{};
        ComPtr<IDXGIResource> data;
        HRESULT hr=stream->AcquireNextFrame(25,&info,&data);
        if(hr==DXGI_ERROR_WAIT_TIMEOUT) return 0;
        CHECK(hr);
        ComPtr<ID3D11Texture2D> frame;
        hr=data.As(&frame);
        if(SUCCEEDED(hr))
            ctx->CopySubresourceRegion(staging.Get(),0,0,0,0,frame.Get(),0,&crop);
        CHECK(stream->ReleaseFrame());
        CHECK(hr);
        D3D11_MAPPED_SUBRESOURCE map{};
        CHECK(ctx->Map(staging.Get(),0,D3D11_MAP_READ,0,&map));
        size_t bytes=(crop.right-crop.left)*4;
        for(UINT y=0;y<crop.bottom-crop.top;y++)
            std::memcpy(dest+y*bytes,static_cast<unsigned char*>(map.pData)+size_t(y)*map.RowPitch,bytes);
        ctx->Unmap(staging.Get(),0);
        return 1;
    }
};

API Desktop* open_screen(UINT x,UINT y,UINT w,UINT h) {
    try {return new Desktop(x,y,w,h);} catch(...) {return nullptr;}
}
API int next_frame(Desktop* d,unsigned char* dest) {
    try {return d->grab(dest);} catch(...) {return -1;}
}
API void close_screen(Desktop* d){delete d;}

// Each group keeps the best candidate in a 16x16 cell. Only these candidates
// leave the GPU. The CPU checks full-resolution templates and colors afterwards.
#include "match.h"

struct Matcher : Device {
    ComPtr<ID3D11Buffer> input, constants, results, readback;
    ComPtr<ID3D11ShaderResourceView> view;
    ComPtr<ID3D11UnorderedAccessView> target;
    ComPtr<ID3D11ComputeShader> kernel;
    UINT width,height,gx,gy,adapterIndex=0;
    Matcher(UINT w,UINT h):width(w),height(h),gx((w+15)/16),gy((h+15)/16) {
        ComPtr<IDXGIFactory1> factory;
        CHECK(CreateDXGIFactory1(IID_PPV_ARGS(&factory)));
        ComPtr<IDXGIAdapter1> selected;
        SIZE_T most=0;
        for(UINT i=0;;i++) {
            ComPtr<IDXGIAdapter1> candidate;
            if(FAILED(factory->EnumAdapters1(i,&candidate))) break;
            DXGI_ADAPTER_DESC1 d{};
            CHECK(candidate->GetDesc1(&d));
            if(d.Flags&DXGI_ADAPTER_FLAG_SOFTWARE) continue;
            if(!selected || d.DedicatedVideoMemory>most) {
                selected=candidate; most=d.DedicatedVideoMemory; adapterIndex=i;
            }
        }
        if(!selected) throw E_FAIL;
        init(selected.Get());
        CHECK(dev->CreateComputeShader(shader,sizeof(shader),nullptr,&kernel));
        D3D11_BUFFER_DESC b{};
        b.ByteWidth=(w*h+3)&~3u;
        b.BindFlags=D3D11_BIND_SHADER_RESOURCE;
        b.Usage=D3D11_USAGE_DYNAMIC;
        b.CPUAccessFlags=D3D11_CPU_ACCESS_WRITE;
        CHECK(dev->CreateBuffer(&b,nullptr,&input));
        D3D11_SHADER_RESOURCE_VIEW_DESC v{};
        v.Format=DXGI_FORMAT_R8_UINT; v.ViewDimension=D3D11_SRV_DIMENSION_BUFFER;
        v.Buffer.NumElements=w*h;
        CHECK(dev->CreateShaderResourceView(input.Get(),&v,&view));
        b.ByteWidth=16*(1+24*65); b.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
        CHECK(dev->CreateBuffer(&b,nullptr,&constants));
        b={}; b.ByteWidth=4*gx*gy*24;
        b.BindFlags=D3D11_BIND_UNORDERED_ACCESS;
        CHECK(dev->CreateBuffer(&b,nullptr,&results));
        D3D11_UNORDERED_ACCESS_VIEW_DESC u{};
        u.ViewDimension=D3D11_UAV_DIMENSION_BUFFER; u.Format=DXGI_FORMAT_R32_UINT;
        u.Buffer.NumElements=gx*gy*24;
        CHECK(dev->CreateUnorderedAccessView(results.Get(),&u,&target));
        b.BindFlags=0; b.Usage=D3D11_USAGE_STAGING; b.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        CHECK(dev->CreateBuffer(&b,nullptr,&readback));
    }
    void run(const void* pixels,const void* samples,UINT n,void* out) {
        if(n<1 || n>24) throw E_INVALIDARG;
        D3D11_MAPPED_SUBRESOURCE map{};
        CHECK(ctx->Map(input.Get(),0,D3D11_MAP_WRITE_DISCARD,0,&map));
        std::memcpy(map.pData,pixels,width*height);
        ctx->Unmap(input.Get(),0);
        CHECK(ctx->Map(constants.Get(),0,D3D11_MAP_WRITE_DISCARD,0,&map));
        UINT info[]={width,height,gx,gy};
        std::memcpy(map.pData,info,16);
        std::memcpy(static_cast<char*>(map.pData)+16,samples,n*65*16);
        ctx->Unmap(constants.Get(),0);
        ctx->CSSetShader(kernel.Get(),nullptr,0);
        ctx->CSSetShaderResources(0,1,view.GetAddressOf());
        ctx->CSSetConstantBuffers(0,1,constants.GetAddressOf());
        ctx->CSSetUnorderedAccessViews(0,1,target.GetAddressOf(),nullptr);
        ctx->Dispatch(gx,gy,n);
        UINT bytes=4*gx*gy*n;
        D3D11_BOX region{0,0,0,bytes,1,1};
        ctx->CopySubresourceRegion(readback.Get(),0,0,0,0,results.Get(),0,&region);
        CHECK(ctx->Map(readback.Get(),0,D3D11_MAP_READ,0,&map));
        std::memcpy(out,map.pData,bytes);
        ctx->Unmap(readback.Get(),0);
    }
};
API Matcher* open_matcher(UINT w,UINT h) {
    try {return new Matcher(w,h);} catch(...) {return nullptr;}
}
API int match_frame(Matcher* m,const void* pixels,const void* samples,UINT n,void* out) {
    try {m->run(pixels,samples,n,out);return 1;} catch(...) {return 0;}
}
API void close_matcher(Matcher* m){delete m;}



// GPU path: crop into a shader-readable DXGI texture. CUDA maps the output
// buffer directly as TensorRT input, with no staging readback or host upload.
#include "preprocess.h"
#include <cmath>
struct NeuralDesktop : Desktop {
    ComPtr<ID3D11ShaderResourceView> source;
    ComPtr<ID3D11ComputeShader> prepare;
    ComPtr<ID3D11SamplerState> sample;
    ComPtr<ID3D11Buffer> geometry, planes[3];
    ComPtr<ID3D11UnorderedAccessView> targets[3];
    NeuralDesktop(UINT x,UINT y,UINT w,UINT h):Desktop(x,y,w,h){
        D3D11_TEXTURE2D_DESC t{};
        staging->GetDesc(&t);
        staging.Reset();
        t.Usage=D3D11_USAGE_DEFAULT; t.CPUAccessFlags=0;
        t.BindFlags=D3D11_BIND_SHADER_RESOURCE;
        CHECK(dev->CreateTexture2D(&t,nullptr,&staging));
        CHECK(dev->CreateShaderResourceView(staging.Get(),nullptr,&source));
        CHECK(dev->CreateComputeShader(preprocess,sizeof(preprocess),nullptr,&prepare));
        D3D11_SAMPLER_DESC s{};
        s.Filter=D3D11_FILTER_MIN_MAG_LINEAR_MIP_POINT;
        s.AddressU=s.AddressV=s.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;
        s.ComparisonFunc=D3D11_COMPARISON_NEVER;
        s.MaxAnisotropy=1;
        CHECK(dev->CreateSamplerState(&s,&sample));
        double scale=640.0/std::max(w,h);
        UINT tw=std::max(1u,UINT(std::round(w*scale))),th=std::max(1u,UINT(std::round(h*scale)));
        UINT dims[4]={(640-tw)/2,(640-th)/2,tw,th};
        D3D11_BUFFER_DESC b{};
        b.ByteWidth=16; b.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
        D3D11_SUBRESOURCE_DATA initData{dims,0,0};
        CHECK(dev->CreateBuffer(&b,&initData,&geometry));
        b.ByteWidth=3*640*640*4; b.BindFlags=D3D11_BIND_UNORDERED_ACCESS;
        D3D11_UNORDERED_ACCESS_VIEW_DESC u{};
        u.Format=DXGI_FORMAT_R32_FLOAT; u.ViewDimension=D3D11_UAV_DIMENSION_BUFFER;
        u.Buffer.NumElements=3*640*640;
        for(int i=0;i<3;++i){
            CHECK(dev->CreateBuffer(&b,nullptr,&planes[i]));
            CHECK(dev->CreateUnorderedAccessView(planes[i].Get(),&u,&targets[i]));
        }
        ctx->CSSetShader(prepare.Get(),nullptr,0);
        ctx->CSSetConstantBuffers(0,1,geometry.GetAddressOf());
        ctx->CSSetSamplers(0,1,sample.GetAddressOf());
    }
    int capture(UINT slot){
        DXGI_OUTDUPL_FRAME_INFO info{};
        ComPtr<IDXGIResource> resource;
        HRESULT hr=stream->AcquireNextFrame(20,&info,&resource);
        if(hr==DXGI_ERROR_WAIT_TIMEOUT) return 0;
        CHECK(hr);
        ComPtr<ID3D11Texture2D> frame;
        hr=resource.As(&frame);
        if(SUCCEEDED(hr) && info.LastPresentTime.QuadPart)
            ctx->CopySubresourceRegion(staging.Get(),0,0,0,0,frame.Get(),0,&crop);
        CHECK(stream->ReleaseFrame());
        CHECK(hr);
        if(!info.LastPresentTime.QuadPart) return 0;
        ctx->CSSetShaderResources(0,1,source.GetAddressOf());
        ctx->CSSetUnorderedAccessViews(0,1,targets[slot].GetAddressOf(),nullptr);
        ctx->Dispatch(40,40,1);
        ID3D11UnorderedAccessView* off=nullptr;
        ID3D11ShaderResourceView* empty=nullptr;
        ctx->CSSetUnorderedAccessViews(0,1,&off,nullptr);
        ctx->CSSetShaderResources(0,1,&empty);
        ctx->Flush();
        return 1;
    }
};
API NeuralDesktop* open_neural(UINT x,UINT y,UINT w,UINT h){
    try{return new NeuralDesktop(x,y,w,h);}catch(...){return nullptr;}
}
API ID3D11Buffer* neural_buffer(NeuralDesktop* d,UINT slot){
    return slot<3?d->planes[slot].Get():nullptr;
}
API int neural_frame(NeuralDesktop* d,UINT slot){
    try{return slot<3?d->capture(slot):-1;}catch(...){return -1;}
}
API void close_neural(NeuralDesktop* d){delete d;}
