Shader "TheDrs/ClubGlass"
{
    SubShader
    {
        Tags { "Queue"="Transparent+1" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            float4 _TheDrsSkyColor, _TheDrsSunDir, _TheDrsSunColor;
            float _TheDrsRain;
            struct Output
            {
                float4 pos : SV_POSITION;
                float3 world : TEXCOORD0;
                float3 normal : TEXCOORD1;
            };
            Output vert(appdata_base v)
            {
                Output o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld,v.vertex).xyz;
                o.normal = UnityObjectToWorldNormal(v.normal);
                return o;
            }
            fixed4 frag(Output i) : SV_Target
            {
                float3 n = normalize(i.normal);
                float3 v = normalize(_WorldSpaceCameraPos - i.world);
                float3 r = reflect(-v,n);
                float grazing = pow(1.-saturate(dot(n,v)),3.);
                float horizon = smoothstep(-.09,.16,r.y);
                float3 reflection = lerp(float3(.082,.14,.104),_TheDrsSkyColor.rgb,horizon);
                float sun = pow(saturate(dot(r,_TheDrsSunDir.xyz)),120.);
                float trees = smoothstep(.08,.14,r.y + .025*sin(r.x*43.)+.017*cos(r.z*91.));
                reflection *= lerp(float3(.42,.52,.45),float3(.94,.97,1.),trees);
                float3 col = lerp(float3(.078,.12,.132),reflection,.39+.55*grazing);
                return fixed4(col+sun*_TheDrsSunColor.rgb,.61+.30*grazing+.08*_TheDrsRain);
            }
            ENDCG
        }
    }
}
