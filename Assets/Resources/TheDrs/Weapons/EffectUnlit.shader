Shader "TheDrs/EffectUnlit"
{
    Properties
    {
        _Color ("Color", Color) = (1, 1, 1, 1)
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

            fixed4 _Color;

            struct VOut { float4 pos : SV_POSITION; };

            VOut vert(appdata_base v)
            {
                VOut o;
                o.pos = UnityObjectToClipPos(v.vertex);
                return o;
            }

            fixed4 frag(VOut i) : SV_Target { return _Color; }
            ENDCG
        }
    }
}
