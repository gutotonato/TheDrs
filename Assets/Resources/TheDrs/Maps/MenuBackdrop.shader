Shader "TheDrs/MenuBackdrop"
{
    Properties { _MainTex ("Skyline", 2D) = "black" {} }
    SubShader
    {
        Tags { "Queue"="Background" }
        ZWrite Off Cull Off ZTest Always
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            sampler2D _MainTex;
            float4 _MainTex_TexelSize;
            struct Output { float4 pos:SV_POSITION; float2 uv:TEXCOORD0; };
            Output vert(appdata_base v)
            {
                Output o;
                o.pos = float4(v.vertex.xy*2.,0.,1.);
                float ratio = (_ScreenParams.x/_ScreenParams.y)*(_MainTex_TexelSize.w/_MainTex_TexelSize.z);
                o.uv = .5 + v.vertex.xy*min(float2(ratio,1./ratio),1.)*.98;
                return o;
            }
            half4 frag(Output i):SV_Target
            {
                float2 uv = i.uv+float2(.005*sin(_Time.y*.1),.003*cos(_Time.y*.09));
                return half4(tex2D(_MainTex,uv).rgb,1.);
            }
            ENDCG
        }
    }
}
