Shader "TheDrs/MapSurface"
{
    Properties
    {
        _MainTex ("Albedo", 2D) = "white" {}
        _TileMeters ("Largura da textura em metros", Float) = 3
        _SurfaceEffect ("Acabamento de superfície", Float) = 0
        _SpecStrength ("Intensidade especular", Float) = 0.22
        _SpecPower ("Brilho especular", Float) = 28
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            float _TileMeters;
            float _SurfaceEffect;
            float _SpecStrength;
            float _SpecPower;

            // Global weather & golden-hour lighting uniforms driven by SandboxMatchView
            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float4 _TheDrsSkyColor;
            float4 _TheDrsGroundColor;
            float4 _TheDrsFogColor;
            float _TheDrsRain;

            struct Varyings
            {
                float4 position : SV_POSITION;
                float3 world : TEXCOORD0;
                float3 normal : TEXCOORD1;
                float depth : TEXCOORD2;
                float2 uv : TEXCOORD3;
                fixed4 color : COLOR;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                o.position = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.depth = -UnityObjectToViewPos(v.vertex).z;
                float3 normal = normalize(UnityObjectToWorldNormal(v.normal));
                o.normal = normal;
                float3 axis = abs(normal);
                if (axis.y >= max(axis.x, axis.z))
                    o.uv = o.world.xz / _TileMeters;
                else if (axis.x > axis.z)
                    o.uv = o.world.zy / _TileMeters;
                else
                    o.uv = o.world.xy / _TileMeters;
                o.color = v.color;
                return o;
            }

            fixed4 frag(Varyings i) : SV_Target
            {
                float3 sunDir = length(_TheDrsSunDir.xyz) > 0.1 ? normalize(_TheDrsSunDir.xyz) : normalize(float3(-0.58, 0.45, 0.68));
                float3 sunCol = length(_TheDrsSunColor.rgb) > 0.05 ? _TheDrsSunColor.rgb : float3(1.16, 0.98, 0.80);
                float3 skyCol = length(_TheDrsSkyColor.rgb) > 0.05 ? _TheDrsSkyColor.rgb : float3(0.46, 0.64, 0.88);
                float3 gndCol = length(_TheDrsGroundColor.rgb) > 0.05 ? _TheDrsGroundColor.rgb : float3(0.36, 0.34, 0.28);
                float3 fogCol = length(_TheDrsFogColor.rgb) > 0.05 ? _TheDrsFogColor.rgb : float3(0.75, 0.78, 0.85);
                float rain = saturate(_TheDrsRain);

                float3 N = normalize(i.normal);
                float3 V = normalize(_WorldSpaceCameraPos - i.world);
                float3 H = normalize(sunDir + V);

                // Emissive lights, fountain glow & bright koi accents
                if (_SurfaceEffect > 2.5)
                {
                    float pulse = 0.92 + 0.08 * sin(_Time.y * 3.0 + i.world.x * 0.5);
                    float3 em = i.color.rgb * (1.28 * pulse);
                    return fixed4(lerp(em, fogCol, smoothstep(95.0, 320.0, i.depth) * 0.5), 1.0);
                }

                // Fortnite-style stylized-realistic crystal water (crisp multi-octave ripples, fine cellular caustics, Fresnel sky reflection — NO blurry polka dots!)
                if (_SurfaceEffect > 0.5 && _SurfaceEffect < 1.5)
                {
                    float t = _Time.y;
                    float2 p = i.world.xz;
                    // 4 layered crisp directional wave octaves (fine world-scale ripples)
                    float r1 = sin(p.x * 2.6 + p.y * 1.4 + t * 2.3);
                    float r2 = cos(p.x * 1.8 - p.y * 2.9 - t * 1.9);
                    float r3 = sin(p.x * 5.2 - p.y * 4.1 + t * 3.4);
                    float r4 = cos(p.x * 7.8 + p.y * 6.5 - t * 4.1);
                    float nx = (r1 * 0.45 + r3 * 0.35 + r4 * 0.20) * 0.16;
                    float nz = (r2 * 0.45 - r3 * 0.30 + r4 * 0.25) * 0.16;
                    float3 wN = normalize(float3(nx, 1.0, nz));

                    // Fine shimmering lattice caustics (no big blobs!)
                    float c1 = abs(sin(p.x * 3.8 + t * 1.4 + sin(p.y * 2.5 - t * 0.9)));
                    float c2 = abs(cos(p.y * 4.1 - t * 1.3 + cos(p.x * 2.7 + t * 1.1)));
                    float caustic = pow(1.0 - saturate(min(c1, c2) * 1.65), 3.0);

                    float fresnel = pow(1.0 - saturate(dot(wN, V)), 3.0);
                    float spec = pow(saturate(dot(wN, H)), 140.0) * 2.2 + pow(saturate(dot(wN, H)), 28.0) * 0.25;

                    // Shallow crystal water tint + crisp sky/horizon reflection
                    float3 baseCol = i.color.rgb * (0.76 + 0.14 * (r1 * 0.5 + 0.5));
                    baseCol += float3(0.24, 0.38, 0.42) * caustic * 0.32;
                    float3 reflCol = lerp(skyCol * 1.18, fogCol * 1.08, 0.42);
                    float3 waterCol = lerp(baseCol, reflCol, saturate(0.22 + fresnel * 0.70));
                    waterCol += sunCol * spec;
                    return fixed4(lerp(waterCol, fogCol, smoothstep(75.0, 300.0, i.depth)), 1.0);
                }

                float3 tex = tex2D(_MainTex, i.uv).rgb;
                // Crisp realistic surface detail (pedra portuguesa, intertravado, bark, grass, skate concrete)
                float3 albedo = lerp(float3(1, 1, 1), tex * 1.18, 0.84) * i.color.rgb;
                // Subtle large-scale macro variation so lawns & stone don't look tiled
                float macro = 0.94 + 0.06 * sin(i.world.x * 0.075) * cos(i.world.z * 0.075);
                albedo *= macro;

                // Darken slightly when wet during tropical rain
                albedo *= lerp(1.0, 0.80, rain * saturate(N.y * 0.8 + 0.2));

                // Fortnite / Rob Run hemisphere + warm golden directional light
                float ndotl = dot(N, sunDir);
                float direct = smoothstep(-0.18, 0.88, ndotl);
                float3 hemi = lerp(gndCol, skyCol, N.y * 0.5 + 0.5);
                float3 lit = albedo * (hemi * 0.68 + sunCol * direct * 0.78);

                // Specular & Fresnel reflection (stronger on Glass, Metal, and Rain-wet surfaces!)
                float wetBoost = rain * saturate(N.y + 0.25);
                float specStr = _SpecStrength + wetBoost * 0.55;
                float specPow = lerp(_SpecPower, 64.0, wetBoost);
                float spec = pow(saturate(dot(N, H)), specPow) * specStr;
                float fresnel = pow(1.0 - saturate(dot(N, V)), 3.5);

                if (_SurfaceEffect > 1.5 && _SurfaceEffect < 2.5)
                {
                    // Architectural Glass (Towers & Heated Pool Casa Clube)
                    float pane = smoothstep(0.62, 0.94, frac(i.world.x * 0.35 + i.world.y * 0.22 + i.world.z * 0.35));
                    float3 glassRefl = lerp(skyCol * 1.12, sunCol, pane * 0.35);
                    lit = lerp(lit * 0.65, glassRefl, saturate(0.32 + fresnel * 0.55));
                    lit += sunCol * pow(saturate(dot(N, H)), 72.0) * 0.95;
                }
                else
                {
                    lit += sunCol * spec + skyCol * fresnel * (0.08 + wetBoost * 0.30);
                }

                // Atmospheric horizon fog matching golden-hour sky
                float fogFactor = smoothstep(75.0, 340.0, i.depth);
                return fixed4(lerp(lit, fogCol, fogFactor), 1.0);
            }
            ENDCG
        }
    }
}
