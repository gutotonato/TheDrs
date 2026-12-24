Shader "TheDrs/Humanoid"
{
    Properties
    {
        _MainTex ("Albedo", 2D) = "white" {}
        _Color ("Tint", Color) = (1, 1, 1, 1)
        _Cutoff ("Alpha cutoff", Range(0, 1)) = 0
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
            #include "../Maps/Lighting.cginc"
            float4 _TheDrsSunDir, _TheDrsSunColor;

            sampler2D _MainTex;
            fixed4 _Color;
            half _Cutoff;

            struct Surface
            {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
                half3 normal : TEXCOORD1;
                float3 worldPosition : TEXCOORD2;
            };

            Surface vert(appdata_base input)
            {
                Surface output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.uv = input.texcoord;
                output.worldPosition = mul(unity_ObjectToWorld,input.vertex).xyz;
                output.normal = UnityObjectToWorldNormal(input.normal);
                return output;
            }

            fixed4 frag(Surface input) : SV_Target
            {
                fixed4 albedo = tex2D(_MainTex, input.uv) * _Color;
                clip(albedo.a - _Cutoff);
                half3 normal = normalize(input.normal);
                half3 lightDir = normalize(half3(-0.5, 1.0, -0.65));
                half3 viewDir = normalize(_WorldSpaceCameraPos-input.worldPosition);
                lightDir = lerp(lightDir,_TheDrsSunDir.xyz,_DrsShadows);
                half visibility = 1.-.72*sunShadow(input.worldPosition+normal*.045);
                half3 rim = pow(saturate(1.-dot(normal,viewDir)),3.) *
                    saturate(.4+dot(normal,lightDir)) * _TheDrsSunColor.rgb * (.18*visibility*_DrsShadows);
                half key = saturate(dot(normal,lightDir));
                half fill = saturate(dot(normal, normalize(half3(0.7, 0.3, 0.4))));
                half3 light = half3(0.60, 0.66, 0.74) + visibility * key * half3(0.47, 0.43, 0.37) + fill * 0.18;
                return fixed4(albedo.rgb * light + rim, 1);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CAMERADEPTH"
    }
}
