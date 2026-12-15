Shader "TheDrs/Street"
{
    Properties
    {
        _MainTex ("Texture", 2D) = "white" {}
        _Color ("Tint", Color) = (1, 1, 1, 1)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Pass
        {
            Cull Off
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            float4 _MainTex_ST;
            fixed4 _Color;

            struct Surface
            {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
                float2 lightAndDepth : TEXCOORD1;
            };

            Surface vert(appdata_base input)
            {
                Surface output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.uv = TRANSFORM_TEX(input.texcoord, _MainTex);
                float3 normal = UnityObjectToWorldNormal(input.normal);
                output.lightAndDepth.x = 0.48 + 0.52 * saturate(dot(normal, normalize(float3(0.4, 1.0, -0.6))));
                output.lightAndDepth.y = -UnityObjectToViewPos(input.vertex).z;
                return output;
            }

            fixed4 frag(Surface input) : SV_Target
            {
                fixed3 baseColor = tex2D(_MainTex, input.uv).rgb * _Color.rgb * input.lightAndDepth.x;
                float fog = smoothstep(16.0, 96.0, input.lightAndDepth.y);
                return fixed4(lerp(baseColor, fixed3(0.15, 0.20, 0.28), fog), 1);
            }
            ENDCG
        }
    }
}
