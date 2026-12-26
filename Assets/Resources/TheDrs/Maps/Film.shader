Shader "TheDrs/Film"
{
    Properties { _MainTex ("Scene",2D) = "white" {} }
    SubShader
    {
        ZTest Always ZWrite Off Cull Off
        CGINCLUDE
        float _AOIntensity;
        #include "UnityCG.cginc"
        #include "Lighting.cginc"
        sampler2D _MainTex, _Glow;
        UNITY_DECLARE_DEPTH_TEXTURE(_CameraDepthTexture);
        float4 _MainTex_TexelSize, _StepUV, _RayScale;
        float4x4 _ViewToWorld;
        float _Threshold, _TheDrsRain;
        float4 _TheDrsSunDir, _TheDrsSunColor, _TheDrsFogColor;

        float4 highlights(v2f_img i):SV_Target
        {
            float3 c = tex2D(_MainTex,i.uv).rgb;
            float peak = max(c.r,max(c.g,c.b));
            return float4(c*saturate((peak-_Threshold)/max(peak,.001)),1.);
        }

        float4 blur(v2f_img i):SV_Target
        {
            float2 d = _StepUV.xy;
            return tex2D(_MainTex,i.uv)*.227028
                + (tex2D(_MainTex,i.uv+d*1.3846)+tex2D(_MainTex,i.uv-d*1.3846))*.316216
                + (tex2D(_MainTex,i.uv+d*3.2308)+tex2D(_MainTex,i.uv-d*3.2308))*.070270;
        }

        float depthAt(float2 uv)
        {
            return LinearEyeDepth(SAMPLE_DEPTH_TEXTURE(_CameraDepthTexture,saturate(uv)));
        }

        float occlusion(float2 uv,float2 delta,float z)
        {
            float2 difference = z-float2(depthAt(uv+delta),depthAt(uv-delta));
            float2 valid = 1.-smoothstep(.22,.85,abs(difference));
            return saturate(dot(difference,valid)*5.-.045);
        }

        float3 air(float3 scene,float2 uv,float z)
        {
            float3 ray = mul((float3x3)_ViewToWorld,float3((uv*2.-1.)*_RayScale.xy,-1.));
            float3 origin = _ViewToWorld._m03_m13_m23;
            float dist = min(length(ray)*z,320.);
            ray = normalize(ray);
            float jitter = frac(52.982*frac(dot(floor(uv*_ScreenParams.xy),float2(.06711,.00584))));
            float density = 0., sunlight = 0.;
            [unroll] for(int k=0;k<5;k++)
            {
                float3 pointWS = origin+ray*(dist*(k+jitter)*.2);
                float layer = exp2(-max(0.,pointWS.y)*.075);
                float3 q = mul(_DrsLightVP,float4(pointWS,1.)).xyz*.5+.5;
                float visible = 1.-_DrsShadows*shadowTap(q.xy,q.z)*
                    (1.-smoothstep(.4,.5,max(abs(q.x-.5),abs(q.y-.5))));
                density += layer;
                sunlight += visible*layer;
            }
            float forwardScatter = pow(saturate(dot(ray,_TheDrsSunDir.xyz)),12.);
            float extinction = lerp(.0032,.009,_TheDrsRain);
            float trans = exp(-dist*extinction*(.28+.2*density));
            float3 scatter = _TheDrsFogColor.rgb+_TheDrsSunColor.rgb*forwardScatter*
                             sunlight*.078*(1.-_TheDrsRain);
            return lerp(scatter,scene,trans);
        }

        float4 composite(v2f_img i):SV_Target
        {
            float2 uv = i.uv;
            float3 color = tex2D(_MainTex,uv).rgb;
            float3 bloom = tex2D(_Glow,uv).rgb;
            #if UNITY_UV_STARTS_AT_TOP
            if (_MainTex_TexelSize.y<0.) uv.y = 1.-uv.y;
            #endif
            if (_DrsPost>.5)
            {
                float z = depthAt(uv);
                if (z<_ProjectionParams.z*.998)
                {
                    float2 d = abs(_MainTex_TexelSize.xy)*clamp(46./max(z,1.),1.,12.);
                    float ao = occlusion(uv,float2(d.x,0),z)+occlusion(uv,float2(0,d.y),z)
                        +occlusion(uv,d*.53,z)+occlusion(uv,d*float2(-.53,.53),z);
                    color *= 1.-.074*_AOIntensity*ao*(1.-smoothstep(18.,50.,z));
                    color = air(color,uv,z);
                }
            }
            color = max(0.,color+bloom*.43);
            // ACES filmic fit in linear light. The project currently renders in gamma.
            #if defined(UNITY_COLORSPACE_GAMMA)
            color = pow(color,2.2);
            #endif
            float3 x = color*.79;
            color = saturate((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14));
            #if defined(UNITY_COLORSPACE_GAMMA)
            color = pow(color,1./2.2);
            #endif
            return float4(color,1.);
        }
        ENDCG
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert_img
            #pragma fragment highlights
            ENDCG
        }
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert_img
            #pragma fragment blur
            ENDCG
        }
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert_img
            #pragma fragment composite
            ENDCG
        }
    }
}
