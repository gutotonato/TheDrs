Shader "TheDrs/GrassSurface"
{
    Properties
    {
        _BaseColor ("Cor da Raiz", Color) = (0.16, 0.34, 0.12, 1)
        _TipColor ("Cor da Ponta", Color) = (0.48, 0.72, 0.28, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            float4 _BaseColor;
            float4 _TipColor;
            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float4 _TheDrsFogColor;
            float _TheDrsRain;

            struct Varyings
            {
                float4 pos : SV_POSITION;
                float tip : TEXCOORD0;
                float depth : TEXCOORD1;
                float tint : TEXCOORD2;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                float3 w = mul(unity_ObjectToWorld, v.vertex).xyz;
                float tip = saturate(v.texcoord.y);
                float windStrength = lerp(0.16, 0.34, saturate(_TheDrsRain));
                float gust = sin(_Time.y * 2.2 + w.x * 0.15 + w.z * 0.12)
                           + 0.45 * sin(_Time.y * 3.9 + w.x * 0.31 - w.z * 0.25);
                w.x += gust * windStrength * tip * tip;
                w.z += cos(_Time.y * 1.8 + w.z * 0.17) * windStrength * 0.65 * tip * tip;

                o.pos = mul(UNITY_MATRIX_VP, float4(w, 1.0));
                o.tip = tip;
                o.depth = -UnityObjectToViewPos(v.vertex).z;
                o.tint = v.color.r;
                return o;
            }

            fixed4 frag(Varyings i) : SV_Target
            {
                float3 sunCol = length(_TheDrsSunColor.rgb) > 0.05 ? _TheDrsSunColor.rgb : float3(1.16, 0.98, 0.80);
                float3 fogCol = length(_TheDrsFogColor.rgb) > 0.05 ? _TheDrsFogColor.rgb : float3(0.75, 0.78, 0.85);
                float rain = saturate(_TheDrsRain);

                float3 col = lerp(_BaseColor.rgb, _TipColor.rgb, i.tip);
                col *= lerp(0.86, 1.14, i.tint);
                // Sunlit translucent grass tips
                col *= (0.72 + 0.38 * i.tip) * lerp(sunCol, float3(0.74, 0.80, 0.84), rain * 0.65);

                float fog = smoothstep(55.0, 210.0, i.depth);
                return fixed4(lerp(col, fogCol, fog), 1.0);
            }
            ENDCG
        }
    }
}
