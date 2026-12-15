Shader "TheDrs/WeaponGlass"
{
    Properties
    {
        _Color ("Glass Tint", Color) = (0.35, 0.65, 0.78, 0.28)
    }
    SubShader
    {
        Tags { "Queue" = "Transparent" "RenderType" = "Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            fixed4 _Color;

            struct VOut
            {
                float4 pos : SV_POSITION;
                half3 normal : TEXCOORD0;
                float3 worldPos : TEXCOORD1;
            };

            VOut vert(appdata_base v)
            {
                VOut o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.normal = UnityObjectToWorldNormal(v.normal);
                o.worldPos = mul(unity_ObjectToWorld, v.vertex).xyz;
                return o;
            }

            fixed4 frag(VOut i) : SV_Target
            {
                half3 v = normalize(_WorldSpaceCameraPos - i.worldPos);
                half fres = pow(1.0 - abs(dot(normalize(i.normal), v)), 2.5);
                fixed3 col = _Color.rgb + fres * half3(0.45, 0.55, 0.65);
                return fixed4(col, saturate(_Color.a + fres * 0.4));
            }
            ENDCG
        }
    }
}
