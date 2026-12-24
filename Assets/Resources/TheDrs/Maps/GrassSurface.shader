Shader "TheDrs/GrassSurface"
{
    Properties
    {
        _BaseColor ("Cor da Raiz", Color) = (0.15, 0.285, 0.09, 1)
        _TipColor ("Cor da Ponta", Color) = (0.365, 0.57, 0.209, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"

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
                float3 world : TEXCOORD3;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                float3 w = mul(unity_ObjectToWorld, v.vertex).xyz;
                float tip = v.color.g;
                float d = distance(w, _WorldSpaceCameraPos);
                float reach = v.color.b * 255.;
                float fade = smoothstep(reach * (.66 + .12*v.color.r), reach, d);
                // Broaden the surviving blades gradually as they become subpixel.
                float middle = smoothstep(12., 23., d);
                float distant = smoothstep(28., 46., d);
                w.xz += v.texcoord.xy * (1.55*middle + 2.85*distant);
                w.y += .022 + (.04+.06*middle+.07*distant)*tip - fade*.62;
                float windStrength = lerp(.029, .067, saturate(_TheDrsRain));
                float gust = sin(_Time.y*2.2 + w.x*.55 + w.z*.36)
                           + .38*sin(_Time.y*3.9 + w.x*1.4 - w.z*.75);
                w.x += gust * windStrength * tip * tip;
                w.z += cos(_Time.y * 1.8 + w.z * 0.17) * windStrength * 0.65 * tip * tip;

                o.pos = mul(UNITY_MATRIX_VP, float4(w, 1.0));
                o.world = w;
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
                col *= lerp(.79,1.21,i.tint);
                // Sunlit translucent grass tips
                col *= (0.72 + 0.38 * i.tip) * lerp(sunCol, float3(0.74, 0.80, 0.84), rain * 0.65);

                float farBlend = smoothstep(14., 52., i.depth);
                col = lerp(col, float3(.235,.405,.128) * (.85+.24*i.tint) * (1.-.26*rain), farBlend*.57);
                float transmission = pow(saturate(dot(normalize(i.world-_WorldSpaceCameraPos),_TheDrsSunDir.xyz)),4.);
                col *= (1.+.24*transmission*i.tip)*(1.-.46*sunShadow(i.world)*(1.-.8*rain));
                float fog = smoothstep(55.0, 210.0, i.depth);
                return fixed4(lerp(col, fogCol, fog), 1.0);
            }
            ENDCG
        }
    }
}
