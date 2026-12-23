Shader "TheDrs/Spray"
{
    Properties
    {
        _Color ("Tint", Color) = (1,1,1,1)
        _Leaf ("Leaf silhouette", Float) = 0
    }
    SubShader
    {
        Tags { "Queue"="Transparent+10" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        Cull Off ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            fixed4 _Color;
            float _Leaf;
            struct Output { float4 pos : SV_POSITION; float2 uv : TEXCOORD0; };
            Output vert(appdata_base v)
            {
                Output o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.uv = v.texcoord.xy * 2. - 1.;
                return o;
            }
            fixed4 frag(Output i) : SV_Target
            {
                if (_Leaf > .5)
                {
                    float mid = i.uv.y + .16*(1.-i.uv.x*i.uv.x);
                    float width = .39*(1.-abs(i.uv.x));
                    float coverage = smoothstep(-.055,.055,width-abs(mid));
                    return fixed4(_Color.rgb*(.84+.16*sign(mid)),_Color.a*coverage);
                }
                return fixed4(_Color.rgb, _Color.a * saturate(1.-dot(i.uv,i.uv)));
            }
            ENDCG
        }
    }
}
