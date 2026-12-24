#ifndef THEDRS_LIGHTING
#define THEDRS_LIGHTING
sampler2D _DrsShadow, _DrsMirror;
float4x4 _DrsLightVP, _DrsMirrorVP;
float _DrsShadows, _DrsMirrorStrength, _DrsMirrorHeight, _DrsReflecting;
float _DrsPost;

float shadowTap(float2 uv, float z)
{
    float2 moments = tex2D(_DrsShadow,uv).rg;
    return smoothstep(.00009,.00056,z-dot(moments,float2(1.,1./255.)));
}

// Both matrices use Unity's CPU clip convention, with -1 at the near plane.
float sunShadow(float3 world)
{
    if (_DrsShadows < .5) return 0.;
    float3 q = mul(_DrsLightVP,float4(world,1.)).xyz*.5+.5;
    float border = max(abs(q.x-.5),abs(q.y-.5));
    float2 t = float2(.42,1.12)/1024.;
    float s = shadowTap(q.xy+t,q.z)+shadowTap(q.xy-t,q.z)
            + shadowTap(q.xy+float2(-t.y,t.x),q.z)+shadowTap(q.xy+float2(t.y,-t.x),q.z);
    return s*.25*(1.-smoothstep(.4,.495,border));
}

float3 planar(float3 world, float2 distortion, float3 fallback)
{
    if (_DrsMirrorStrength <= 0. || abs(world.y-_DrsMirrorHeight)>.06) return fallback;
    float4 clipPos = mul(_DrsMirrorVP,float4(world,1.));
    float2 uv = clipPos.xy/max(.001,clipPos.w)*.5+.5+distortion;
    float border = max(abs(uv.x-.5),abs(uv.y-.5));
    return lerp(fallback,tex2D(_DrsMirror,saturate(uv)).rgb,
                _DrsMirrorStrength*(1.-smoothstep(.43,.5,border)));
}
// Use the same silhouette in the depth and colour passes.
float3 leafWind(float3 w, float flexibility, float wetness)
{
    float sway = flexibility;
    float rain = saturate(wetness);
    float windAmp = lerp(0.14, 0.30, rain) * sway;
    float gust = sin(_Time.y * 1.9 + w.x * 0.16 + w.z * 0.14)
               + 0.45 * sin(_Time.y * 3.4 + w.x * 0.35 - w.z * 0.27);
    w.x += gust * windAmp;
    w.z += cos(_Time.y * 1.6 + w.z * 0.19 - w.x * 0.11) * windAmp * 0.7;
    w.y += sin(_Time.y * 2.5 + w.x * 0.22) * windAmp * 0.22;

    return w;
}
#endif
