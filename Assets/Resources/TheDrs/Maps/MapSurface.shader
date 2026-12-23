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

                // Cobalt mosaic pools with soft sky reflections and fine ripples.
                if (_SurfaceEffect > .5 && _SurfaceEffect < 1.5)
                {
                    float t = _Time.y;
                    float2 p = i.world.xz;
                    float2 wave = sin(p.xy*8.4 + p.yx*3.1 + float2(t,-t)*1.64);
                    wave += .48*cos(p.yx*19.2 + wave + t*2.1);
                    float3 waterN = normalize(float3(wave.x*.038,1.,wave.y*.038));
                    float incidence = saturate(dot(waterN,V));
                    float fresnel = pow(1.-incidence,3.);
                    float3 reflection = reflect(-V,waterN);
                    float3 sky = lerp(fogCol,skyCol,saturate(reflection.y*2.1));
                    float cloud = smoothstep(.52,.91,sin(reflection.x*9.)*cos(reflection.z*6.));
                    float3 pool = lerp(float3(.026,.145,.39),float3(.065,.34,.65),incidence);
                    pool *= .95 + .045*wave.y;
                    float3 water = lerp(pool,sky+cloud*.14,.08+.63*fresnel);
                    water += sunCol*pow(saturate(dot(waterN,H)),155.)*1.3;
                    return fixed4(lerp(water,fogCol,smoothstep(80.,320.,i.depth)),1.);
                }

                float3 tex = tex2D(_MainTex, i.uv).rgb;
                // Crisp realistic surface detail (pedra portuguesa, intertravado, bark, grass, skate concrete)
                float3 albedo = lerp(float3(1, 1, 1), tex * 1.18, 0.84) * i.color.rgb;
                // Subtle large-scale macro variation so lawns & stone don't look tiled
                float macro = 0.94 + 0.06 * sin(i.world.x * 0.075) * cos(i.world.z * 0.075);
                albedo *= macro;
                if (_SurfaceEffect < -2.5)
                {
                    // Clay barrel tiles in the clubhouse roof frame.
                    float2 q = i.world.xz - float2(-30.5,27.);
                    float2 local = float2(dot(q,float2(.78801,-.61566)),dot(q,float2(.61566,.78801)));
                    float2 uv = local / float2(.195,.355);
                    float2 tile = floor(uv);
                    float variation = frac(52.982 * frac(dot(tile,float2(.06711,.00584))));
                    float flute = cos(uv.x*6.283185);
                    float joint = smoothstep(.0,.095,frac(uv.y));
                    float detail = 1.-smoothstep(18.,85.,i.depth);
                    albedo = i.color.rgb * (.86+.18*tex.r) *
                             lerp(1., (.94+.15*flute+.11*variation)*(.68+.32*joint), detail);
                }
                else if (_SurfaceEffect < -1.5)
                {
                    // Paint inherits the same joints and wear as adjacent pavers.
                    float grain = frac(52.982 * frac(dot(floor(i.world.xz*138.), float2(.06711,.00584))));
                    float wear = smoothstep(.24, .47, tex.g + grain*.12);
                    albedo = lerp(albedo, float3(.98,.74,.17) * (.58 + tex.g*.68), wear*.92);
                }
                else if (_SurfaceEffect < -.5)
                {
                    float2 p = i.world.xz;
                    float3 detail = tex2D(_MainTex, float2(p.x+p.y,p.x-p.y)*.19).rgb;
                    float patch = sin(p.x*.83 + sin(p.y*.65)*2.) * sin(p.y*1.18+p.x*.35);
                    albedo *= (.64 + detail.g*.58 + .14*patch);
                    albedo += (tex - detail) * .42;
                    albedo = max(albedo, .02);
                }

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
