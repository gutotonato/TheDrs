Shader "TheDrs/SkyDome"
{
    Properties
    {
        _ZenithColor ("Cor do Zênite", Color) = (0.22, 0.48, 0.84, 1)
        _HorizonColor ("Cor do Horizonte", Color) = (0.94, 0.79, 0.68, 1)
        _CloudColor ("Cor das Nuvens", Color) = (1.0, 0.94, 0.88, 1)
    }
    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" }
        Cull Front
        ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            float4 _ZenithColor;
            float4 _HorizonColor;
            float4 _CloudColor;
            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float _TheDrsRain;

            struct Varyings
            {
                float4 pos : SV_POSITION;
                float3 dir : TEXCOORD0;
            };

            Varyings vert(appdata_base v)
            {
                Varyings o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.dir = normalize(v.vertex.xyz);
                return o;
            }

            float cloudNoise(float2 p)
            {
                float v = 0.0;
                v += sin(p.x * 1.1 + sin(p.y * 0.9)) * 0.5 + 0.5;
                v += (sin(p.x * 2.3 - p.y * 1.9 + 1.4) * 0.5 + 0.5) * 0.5;
                v += (cos(p.x * 4.7 + p.y * 3.8) * 0.5 + 0.5) * 0.25;
                return v / 1.75;
            }

            fixed4 frag(Varyings i) : SV_Target
            {
                float3 d = normalize(i.dir);
                float3 sunDir = length(_TheDrsSunDir.xyz) > 0.1 ? normalize(_TheDrsSunDir.xyz) : normalize(float3(-0.58, 0.45, 0.68));
                float3 sunCol = length(_TheDrsSunColor.rgb) > 0.05 ? _TheDrsSunColor.rgb : float3(1.15, 0.95, 0.76);
                float rain = saturate(_TheDrsRain);

                float h = saturate(d.y);
                float3 sky = lerp(_HorizonColor.rgb, _ZenithColor.rgb, pow(h, 0.55));

                // Warm golden-hour glow around the sun
                float sunDot = saturate(dot(d, sunDir));
                sky += sunCol * (pow(sunDot, 10.0) * 0.34 + pow(sunDot, 220.0) * 1.45) * (1.0 - rain * 0.85);

                // Soft stylized-realistic drifting clouds (Fortnite/São Paulo late-afternoon sky)
                if (d.y > 0.03)
                {
                    float2 uv = d.xz / (d.y + 0.18) * 1.55 + float2(_Time.y * 0.012, _Time.y * 0.006);
                    float n = cloudNoise(uv);
                    float cov = lerp(0.56, 0.34, rain);
                    float cloud = smoothstep(cov, cov + 0.24, n) * smoothstep(0.03, 0.26, d.y);
                    float3 cCol = lerp(_CloudColor.rgb, _CloudColor.rgb * sunCol, pow(sunDot, 3.0) * 0.45);
                    sky = lerp(sky, cCol, cloud * lerp(0.68, 0.88, rain));
                }

                // Ground skirt below horizon
                if (d.y < 0.0)
                    sky = lerp(_HorizonColor.rgb, _HorizonColor.rgb * 0.55, saturate(-d.y * 3.0));

                return fixed4(sky, 1.0);
            }
            ENDCG
        }
    }
}
