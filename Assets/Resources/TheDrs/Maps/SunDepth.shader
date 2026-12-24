Shader "TheDrs/SunDepth"
{
    Properties
    {
        _MainTex ("Cutout", 2D) = "white" {}
        _TileMeters ("Fence repeat", Float) = 0
        _Cutoff ("Threshold", Float) = 0
        _SurfaceEffect ("Effect", Float) = 0
    }
    CGINCLUDE
    #include "UnityCG.cginc"
    #include "Lighting.cginc"
    float _TileMeters, _TheDrsRain;
    sampler2D _MainTex;
    float _Cutoff, _SurfaceEffect;
    struct Output { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; float depth:TEXCOORD1; };
    Output vert(appdata_base v)
    {
        Output o;
        o.pos=UnityObjectToClipPos(v.vertex);
        o.uv=v.texcoord.xy;
        o.depth=mul(_DrsLightVP,mul(unity_ObjectToWorld,v.vertex)).z*.5+.5;
        return o;
    }
    Output cutoutVert(appdata_full v)
    {
        Output o;
        float3 w = mul(unity_ObjectToWorld,v.vertex).xyz;
        if (_TileMeters>.01)
        {
            float3 n = UnityObjectToWorldNormal(v.normal);
            o.uv = float2(abs(n.x)>abs(n.z) ? w.z : w.x,w.y)/_TileMeters;
        }
        else
        {
            w = leafWind(w,v.color.a,_TheDrsRain);
            o.uv = v.texcoord.xy;
        }
        o.pos = mul(UNITY_MATRIX_VP,float4(w,1.));
        o.depth = mul(_DrsLightVP,float4(w,1.)).z*.5+.5;
        return o;
    }
    float4 solid(Output i):SV_Target
    {
        clip(abs(_SurfaceEffect-1.)-.1);
        return float4(EncodeFloatRG(saturate(i.depth)*.99999),0.,1.);
    }
    float4 leaves(Output i):SV_Target
    {
        clip(tex2D(_MainTex,i.uv).a-_Cutoff);
        return solid(i);
    }
    ENDCG
    SubShader
    {
        Tags { "RenderType"="Opaque" }
        Pass
        {
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment solid
            ENDCG
        }
        Pass
        {
            Name "CUTOUTDEPTH"
            Tags { "LightMode"="ShadowCaster" }
            Cull Off
            CGPROGRAM
            #pragma vertex cutoutVert
            #pragma fragment alphaOnly
            float4 alphaOnly(Output i):SV_Target
            {
                clip(tex2D(_MainTex,i.uv).a-_Cutoff);
                return 0.;
            }
            ENDCG
        }
        Pass
        {
            Name "CAMERADEPTH"
            Tags { "LightMode"="ShadowCaster" }
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment depthOnly
            float4 depthOnly(Output i):SV_Target { return 0.; }
            ENDCG
        }
    }
    SubShader
    {
        Tags { "RenderType"="TransparentCutout" }
        Pass
        {
            Cull Off
            CGPROGRAM
            #pragma vertex cutoutVert
            #pragma fragment leaves
            ENDCG
        }
    }
}
