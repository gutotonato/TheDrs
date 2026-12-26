Shader "TheDrs/CustomCharacter"
{
    Properties
    {
        _MainTex ("Albedo", 2D) = "white" {}
        _NormalTex ("Normal", 2D) = "bump" {}
        _SurfaceTex ("Metallic and roughness", 2D) = "white" {}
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
            #include "../Maps/Lighting.cginc"
            float4 _TheDrsSunDir, _TheDrsSunColor;

            float _DrsShowcase;
            sampler2D _MainTex;
            sampler2D _NormalTex;
            sampler2D _SurfaceTex;

            struct Surface
            {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
                half3 normal : TEXCOORD1;
                half3 tangent : TEXCOORD2;
                half3 bitangent : TEXCOORD3;
                float3 worldPosition : TEXCOORD4;
            };

            Surface vert(appdata_full input)
            {
                Surface output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.uv = input.texcoord;
                output.normal = UnityObjectToWorldNormal(input.normal);
                output.tangent = UnityObjectToWorldDir(input.tangent.xyz);
                output.bitangent = cross(output.normal, output.tangent) * input.tangent.w * unity_WorldTransformParams.w;
                output.worldPosition = mul(unity_ObjectToWorld, input.vertex).xyz;
                return output;
            }

            fixed4 frag(Surface input) : SV_Target
            {
                half3 albedo = tex2D(_MainTex, input.uv).rgb;
                half3 detail = tex2D(_NormalTex, input.uv).xyz * 2.0 - 1.0;
                half3 surface = tex2D(_SurfaceTex, input.uv).rgb;
                detail.xy *= 0.72;
                half3 normal = normalize(input.normal * detail.z + input.tangent * detail.x + input.bitangent * detail.y);
                half3 lightDir = normalize(half3(-0.5, 1.0, -0.65));
                half3 viewDir = normalize(_WorldSpaceCameraPos - input.worldPosition);
                lightDir = lerp(lightDir,_TheDrsSunDir.xyz,_DrsShadows);
                half visibility = 1.-.72*sunShadow(input.worldPosition+normal*.045);
                half3 rim = pow(saturate(1.-dot(normal,viewDir)),3.) *
                    saturate(.4+dot(normal,lightDir)) * _TheDrsSunColor.rgb * (.18*visibility*_DrsShadows);
                half key = saturate(dot(normal, lightDir));
                half fill = saturate(dot(normal, normalize(half3(0.7, 0.3, 0.4))));
                half3 light = half3(0.60, 0.66, 0.74) + visibility * key * half3(0.47, 0.43, 0.37) + fill * 0.18;

                half sheen = pow(saturate(dot(normal, normalize(lightDir + viewDir))), lerp(56.0, 7.0, surface.g));
                half3 specular = sheen * lerp(half3(0.035, 0.035, 0.035), albedo * 0.30, surface.b) * key;
                if (_DrsShowcase > .5)
                {
                    half edge = pow(1.-saturate(dot(viewDir,normal)),2.);
                    half keyLight = saturate(dot(normal,normalize(half3(.8,.75,.65))));
                    half kick = saturate(dot(normal,normalize(half3(-1.,.3,-.4))));
                    light = half3(.38,.46,.56)+keyLight*half3(.82,.75,.64);
                    rim = edge*(half3(.21,.31,.4)+half3(1.,.4,.14)*kick);
                }
                return fixed4(albedo * light + specular + rim, 1);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CAMERADEPTH"
    }
}
