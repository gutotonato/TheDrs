Shader "TheDrs/FoliageSurface"
{
    Properties
    {
        _MainTex ("Vegetacao Atlas", 2D) = "white" {}
        _Cutoff ("Alpha Cutoff", Range(0.1, 0.9)) = 0.42
    }
    SubShader
    {
        Tags { "Queue" = "AlphaTest" "RenderType" = "TransparentCutout" }
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"

            sampler2D _MainTex;
            float _Cutoff;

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
                fixed4 color : COLOR;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                float3 w = mul(unity_ObjectToWorld, v.vertex).xyz;
                w = leafWind(w,v.color.a,_TheDrsRain);
                o.pos = mul(UNITY_MATRIX_VP, float4(w, 1.0));
                o.world = w;
                o.uv = v.texcoord.xy;
                o.normal = normalize(UnityObjectToWorldNormal(v.normal));
                o.depth = -UnityObjectToViewPos(v.vertex).z;
                o.color = v.color;
                return o;
            }

            fixed4 frag(Varyings i) : SV_Target
            {
                fixed4 tex = tex2D(_MainTex, i.uv);
                clip(tex.a - _Cutoff);

                float3 sunDir = length(_TheDrsSunDir.xyz) > 0.1 ? normalize(_TheDrsSunDir.xyz) : normalize(float3(-0.58, 0.45, 0.68));
                float3 sunCol = length(_TheDrsSunColor.rgb) > 0.05 ? _TheDrsSunColor.rgb : float3(1.16, 0.98, 0.80);
                float3 skyCol = length(_TheDrsSkyColor.rgb) > 0.05 ? _TheDrsSkyColor.rgb : float3(0.46, 0.64, 0.88);
                float3 gndCol = length(_TheDrsGroundColor.rgb) > 0.05 ? _TheDrsGroundColor.rgb : float3(0.36, 0.34, 0.28);
                float3 fogCol = length(_TheDrsFogColor.rgb) > 0.05 ? _TheDrsFogColor.rgb : float3(0.75, 0.78, 0.85);
                float rain = saturate(_TheDrsRain);

                float3 N = normalize(i.normal);
                float3 V = normalize(_WorldSpaceCameraPos - i.world);

                // Soft wrap diffuse + upward bias so foliage looks full & sunlit like Fortnite!
                float ndotl = dot(N, sunDir) * 0.5 + 0.5;
                float direct = smoothstep(0.10, 0.92, ndotl);
                float3 hemi = lerp(gndCol, skyCol, saturate(N.y * 0.45 + 0.55));

                // Warm backlit sun translucency through leaves
                float backLight = pow(saturate(dot(-V, sunDir)), 2.4) * (0.35 + 0.35 * i.color.a);
                float3 albedo = tex.rgb * i.color.rgb;
                albedo *= lerp(1.0, 0.82, rain);

                // Thin-leaf scattering approximation, with greater absorption in blue.
                float thickness = lerp(.34,1.,saturate(tex.g));
                float3 through = exp(-float3(.85,.38,1.65)*thickness);
                float visibility = 1.-sunShadow(i.world+sunDir*.12)*(.69-.5*rain);
                float3 lit = albedo*(hemi*.72+sunCol*visibility*
                    (direct*.72+through*backLight*.98*(1.-.65*rain)));

                float fog = smoothstep(75.0, 320.0, i.depth);
                fog *= 1.-_DrsPost*(1.-_DrsReflecting);
                return fixed4(lerp(lit, fogCol, fog), 1.0);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CUTOUTDEPTH"
    }
}
