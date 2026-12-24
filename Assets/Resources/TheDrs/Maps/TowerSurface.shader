Shader "TheDrs/TowerSurface"
{
    Properties
    {
        _MainTex ("Albedo", 2D) = "white" {}
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"

            sampler2D _MainTex;

            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float4 _TheDrsSkyColor;
            float4 _TheDrsGroundColor;
            float4 _TheDrsFogColor;
            float _TheDrsRain;

            struct Varyings
            {
                float4 pos : SV_POSITION;
                float2 uv : TEXCOORD0;
                float3 world : TEXCOORD1;
                float3 normal : TEXCOORD2;
                float depth : TEXCOORD3;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.normal = normalize(UnityObjectToWorldNormal(v.normal));
                o.uv = v.texcoord.xy;
                o.depth = -UnityObjectToViewPos(v.vertex).z;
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

                float3 albedo = tex2D(_MainTex, i.uv).rgb;
                // Clean architectural lift & crisp facade readability
                albedo = saturate(albedo * 1.16 + 0.025);
                albedo *= lerp(1.0, 0.85, rain);

                float3 N = normalize(i.normal);
                // Architectural cardinal-wall normal stabilization so flat concrete walls never show diagonal decimation streaks!
                float3 absN = abs(N);
                float3 cardN = absN.y >= max(absN.x, absN.z)
                    ? float3(0, sign(N.y), 0)
                    : (absN.x > absN.z ? float3(sign(N.x), 0, 0) : float3(0, 0, sign(N.z)));
                float flatness = smoothstep(0.62, 0.92, max(absN.x, max(absN.y, absN.z)));
                N = normalize(lerp(N, cardN, flatness * 0.72));

                float3 V = normalize(_WorldSpaceCameraPos - i.world);
                float3 H = normalize(sunDir + V);

                float ndotl = dot(N, sunDir);
                float direct = smoothstep(-0.30, 0.90, ndotl);
                float3 hemi = lerp(gndCol, skyCol, N.y * 0.5 + 0.5);
                float3 lit = albedo * (hemi * 0.76 + sunCol * direct * .68*(1.-sunShadow(i.world+N*.06)*.65));

                // Subtle glass specular ONLY on dark window panes (not chalky concrete walls!)
                float luma = dot(albedo, float3(0.299, 0.587, 0.114));
                float isGlass = smoothstep(0.42, 0.18, luma);
                float spec = pow(saturate(dot(N, H)), 48.0) * (0.38 * isGlass + rain * 0.22);
                lit += sunCol * spec;

                float fog = smoothstep(85.,360.,i.depth)*(1.-_DrsPost*(1.-_DrsReflecting));
                return fixed4(lerp(lit, fogCol, fog), 1.0);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CAMERADEPTH"
    }
}
