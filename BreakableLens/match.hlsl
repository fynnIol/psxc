
Buffer<uint> scene : register(t0);
cbuffer Templates : register(b0) {
    uint width, height, gridWidth, gridHeight;
    float4 params[1560];
};
RWBuffer<uint> peaks : register(u0);
groupshared uint winner;
[numthreads(16,16,1)]
void main(uint3 p:SV_DispatchThreadID,uint3 g:SV_GroupID,uint tid:SV_GroupIndex) {
    if(tid==0) winner=0;
    GroupMemoryBarrierWithGroupSync();
    uint baseIndex=g.z*65;
    float4 meta=params[baseIndex];
    if(p.x+(uint)meta.x<=width && p.y+(uint)meta.y<=height) {
        uint origin=p.y*width+p.x;
        float sum=0, energy=0, corr=0;
        [unroll] for(uint i=1;i<=64;i++) {
            float4 s=params[baseIndex+i];
            float v=(float)scene[origin+(uint)s.x];
            sum+=v; energy+=v*v; corr+=v*s.y;
        }
        float variance=energy-sum*sum*(1.0/64);
        float score=corr*rsqrt(max(variance,1.0));
        if(variance>64 && score>=meta.z) {
            uint packed=((uint)round(saturate(score)*65535.0)<<8)|tid;
            InterlockedMax(winner,packed);
        }
    }
    GroupMemoryBarrierWithGroupSync();
    if(tid==0) peaks[(g.z*gridHeight+g.y)*gridWidth+g.x]=winner;
}

