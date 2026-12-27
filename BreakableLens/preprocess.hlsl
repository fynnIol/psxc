Texture2D<float4> screen : register(t0);
SamplerState linearClamp : register(s0);
RWBuffer<float> planar : register(u0);
cbuffer Geometry : register(b0) { uint2 offset; uint2 extent; };
[numthreads(16,16,1)]
void main(uint3 tid : SV_DispatchThreadID) {
    uint2 p = tid.xy;
    float3 rgb = 114.0/255.0;
    if (all(p >= offset) && all(p < offset + extent))
        rgb = screen.SampleLevel(linearClamp, (float2(p-offset)+0.5)/float2(extent),0).rgb;
    uint i = p.y*640+p.x;
    planar[i] = rgb.r;
    planar[i+409600] = rgb.g;
    planar[i+819200] = rgb.b;
}
