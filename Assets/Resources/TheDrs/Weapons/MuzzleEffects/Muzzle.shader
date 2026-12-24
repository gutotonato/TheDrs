Shader "TheDrs/Muzzle" {
    Properties {
        _MainTex ("Texture", 2D) = "black" {}
        _Tint ("Tint", Color) = (1,1,1,1)
        _Destination ("Destination Blend", Float) = 1
    }
    SubShader {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" }
        Cull Off
        ZWrite Off
        Blend One [_Destination]
        Pass {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            float4 _MainTex_ST;
            half4 _Tint;

            struct Interpolators {
                float4 position : SV_POSITION;
                float2 uv : TEXCOORD0;
            };

            Interpolators vert(appdata_base vertex) {
                Interpolators output;
                output.position = UnityObjectToClipPos(vertex.vertex);
                output.uv = TRANSFORM_TEX(vertex.texcoord, _MainTex);
                return output;
            }

            half4 frag(Interpolators input) : SV_Target {
                half4 sample = tex2D(_MainTex, input.uv);
                half alpha = sample.a * _Tint.a;
                return half4(sample.rgb * _Tint.rgb * alpha * 1.65, alpha);
            }
            ENDCG
        }
    }
}
