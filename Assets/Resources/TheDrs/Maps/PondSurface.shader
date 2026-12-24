Shader "TheDrs/PondSurface"
{
    Properties { _Source ("Fountain", Vector) = (0,0,0,1) }
    SubShader
    {
        Tags { "Queue"="Transparent" "RenderType"="Transparent" }
        Blend SrcAlpha OneMinusSrcAlpha
        Cull Off ZWrite Off
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"
            #include "Lighting.cginc"
            float4 _Source, _TheDrsSunDir, _TheDrsSunColor, _TheDrsSkyColor;
            float _TheDrsRain;
            struct Output { float4 pos : SV_POSITION; float3 world : TEXCOORD0; };
            Output vert(appdata_base v)
            {
                Output o;
                o.pos = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld,v.vertex).xyz;
                return o;
            }
            fixed4 frag(Output i) : SV_Target
            {
                float2 p = i.world.xz - _Source.xz;
                float r = max(length(p), .01);
                float t = _Time.y;
                float2 slope = float2(sin(dot(p,float2(8,13))+t*2.4),cos(dot(p,float2(-14,6))-t*2.1));
                slope += .52 * sin(p.yx*32. + slope.yx + t*3.);
                slope *= .044 + .041*_TheDrsRain;
                slope += p/r * sin(r*19.-t*6.+slope.x*3.) * .19/(1.+r);
                float3 n = normalize(float3(slope.x,1,slope.y));
                float3 view = normalize(_WorldSpaceCameraPos-i.world);
                float fresnel = pow(1.-saturate(dot(n,view)),3.);
                clip(.5-_DrsReflecting);
                float3 sky = planar(i.world,slope*.086,_TheDrsSkyColor.rgb);
                float3 water = lerp(float3(.045,.245,.205), sky, .09+.53*fresnel);
                float glint = pow(saturate(dot(n,normalize(view+_TheDrsSunDir.xyz))),180.);
                float foam = (1.-smoothstep(.48,1.24,r)) * saturate(.43+slope.y*5.);
                water += _TheDrsSunColor.rgb * (glint*.58+foam*.68);
                water *= 1.-.32*sunShadow(i.world);
                return fixed4(water, saturate(.32+.32*fresnel+foam+glint*.64));
            }
            ENDCG
        }
    }
}
