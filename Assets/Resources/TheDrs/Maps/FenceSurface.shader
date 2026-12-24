Shader "TheDrs/FenceSurface"
{
    Properties
    {
        _MainTex ("Alambrado", 2D) = "white" {}
        _TileMeters ("Largura da tela em metros", Float) = 0.48
        _Cutoff ("Alpha Cutoff", Range(0.1, 0.9)) = 0.32
    }
    SubShader
    {
        Tags { "Queue" = "AlphaTest" "RenderType" = "TransparentCutout" }
        Cull Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"

            sampler2D _MainTex;
            float _TileMeters;
            float _Cutoff;

            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float4 _TheDrsSkyColor;
            float4 _TheDrsFogColor;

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
                o.pos = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.normal = normalize(UnityObjectToWorldNormal(v.normal));
                o.depth = -UnityObjectToViewPos(v.vertex).z;
                // Continuous horizontal wrap coordinate along rotated fence planes!
                float horiz = abs(o.normal.x) > abs(o.normal.z) ? o.world.z : o.world.x;
                o.uv = float2(horiz, o.world.y) / max(_TileMeters, 0.1);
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
                float3 fogCol = length(_TheDrsFogColor.rgb) > 0.05 ? _TheDrsFogColor.rgb : float3(0.75, 0.78, 0.85);

                float3 N = normalize(i.normal);
                float3 V = normalize(_WorldSpaceCameraPos - i.world);
                float3 H = normalize(sunDir + V);
                float spec = pow(saturate(abs(dot(N, H))), 36.0) * 0.45;

                float3 wireCol = tex.rgb * i.color.rgb * (skyCol * 0.55 + sunCol * 0.65) + sunCol * spec;
                wireCol *= 1.-.38*sunShadow(i.world);
                float fog = smoothstep(70.0, 300.0, i.depth);
                fog *= 1.-_DrsPost*(1.-_DrsReflecting);
                return fixed4(lerp(wireCol, fogCol, fog), 1.0);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CUTOUTDEPTH"
    }
}
