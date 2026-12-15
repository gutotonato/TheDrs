Shader "TheDrs/WeaponPBR"
{
    Properties
    {
        _MainTex ("BaseMap", 2D) = "white" {}
        _NormalTex ("NormalMap", 2D) = "bump" {}
        _MSATex ("Metallic Smoothness AO", 2D) = "white" {}
        _HasNormal ("Has Normal", Float) = 1
        _HasMSA ("Has MSA", Float) = 1
        _Tint ("Tint", Color) = (1, 1, 1, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Cull Back
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            sampler2D _NormalTex;
            sampler2D _MSATex;
            float _HasNormal;
            float _HasMSA;
            fixed4 _Tint;

            struct Surface
            {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
                half3 normal : TEXCOORD1;
                half3 tangent : TEXCOORD2;
                half3 bitangent : TEXCOORD3;
                float3 worldPos : TEXCOORD4;
            };

            Surface vert(appdata_full input)
            {
                Surface o;
                o.position = UnityObjectToClipPos(input.vertex);
                o.uv = input.texcoord;
                o.normal = UnityObjectToWorldNormal(input.normal);
                float3 tw = UnityObjectToWorldDir(input.tangent.xyz);
                o.tangent = tw;
                o.bitangent = cross(o.normal, tw) * input.tangent.w * unity_WorldTransformParams.w;
                o.worldPos = mul(unity_ObjectToWorld, input.vertex).xyz;
                return o;
            }

            fixed4 frag(Surface i) : SV_Target
            {
                half3 albedo = tex2D(_MainTex, i.uv).rgb * _Tint.rgb;
                half3 baseN = normalize(i.normal);
                half3 normal = baseN;

                if (_HasNormal > 0.5 && dot(i.tangent, i.tangent) > 0.0001)
                {
                    half3 detail = tex2D(_NormalTex, i.uv).xyz * 2.0 - 1.0;
                    detail.xy *= 0.85;
                    normal = normalize(baseN * detail.z + normalize(i.tangent) * detail.x + normalize(i.bitangent) * detail.y);
                }

                half metallic = 0.25;
                half smoothness = 0.45;
                half ao = 1.0;
                if (_HasMSA > 0.5)
                {
                    half3 msa = tex2D(_MSATex, i.uv).rgb;
                    metallic = saturate(msa.r);
                    smoothness = saturate(msa.g);
                    ao = lerp(0.35, 1.0, saturate(msa.b));
                }

                half3 viewDir = normalize(_WorldSpaceCameraPos - i.worldPos);
                half3 keyDir = normalize(half3(-0.48, 0.92, -0.58));
                half3 fillDir = normalize(half3(0.68, 0.36, 0.48));
                half3 rimDir = normalize(half3(0.15, 0.45, 0.88));

                half nDotL = saturate(dot(normal, keyDir));
                half fill = saturate(dot(normal, fillDir));
                half nDotV = saturate(dot(normal, viewDir));

                // Hemisphere ambient (sky + ground bounce)
                half upMix = normal.y * 0.5 + 0.5;
                half3 envDiffuse = lerp(half3(0.24, 0.27, 0.31), half3(0.62, 0.69, 0.78), upMix);

                // Diffuse energy conservation for metals
                half3 diffColor = albedo * (1.0 - metallic * 0.88);
                half3 directDiffuse = diffColor * (nDotL * half3(1.12, 1.06, 0.98) + fill * half3(0.30, 0.34, 0.40));
                half3 ambientDiffuse = diffColor * envDiffuse * 0.72 * ao;

                // Specular (Blinn-Phong with metallic F0 & smoothness roughness curve)
                half3 F0 = lerp(half3(0.04, 0.04, 0.04), albedo, metallic);
                half fresnel = pow(1.0 - nDotV, 4.0);
                half3 specColor = F0 + (1.0 - F0) * fresnel * smoothness;

                half specPower = lerp(8.0, 140.0, smoothness * smoothness);
                half3 halfKey = normalize(keyDir + viewDir);
                half3 halfFill = normalize(fillDir + viewDir);
                half3 halfRim = normalize(rimDir + viewDir);

                half specKey = pow(saturate(dot(normal, halfKey)), specPower) * (0.35 + smoothness * 1.65) * nDotL;
                half specFill = pow(saturate(dot(normal, halfFill)), specPower * 0.5) * 0.28 * fill;
                half specRim = pow(saturate(dot(normal, halfRim)), specPower * 0.4) * 0.22;

                // Environment reflection lobe for shiny gunmetal
                half3 reflDir = reflect(-viewDir, normal);
                half reflUp = saturate(reflDir.y * 0.5 + 0.5);
                half3 envSpec = lerp(half3(0.16, 0.19, 0.22), half3(0.82, 0.88, 0.96), reflUp);
                half3 iblSpec = envSpec * specColor * lerp(0.18, 0.95, smoothness) * ao;

                half3 totalSpec = specColor * (specKey * half3(1.15, 1.10, 1.02) + specFill + specRim) + iblSpec;
                half3 finalCol = directDiffuse + ambientDiffuse + totalSpec;
                return fixed4(finalCol, 1.0);
            }
            ENDCG
        }
    }
}
