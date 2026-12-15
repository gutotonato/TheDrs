Shader "TheDrs/SandboxGround"
{
    Properties
    {
        _Actor ("Actor position", Vector) = (0, 0, 0, 0)
    }
    SubShader
    {
        Tags { "RenderType" = "Opaque" }
        Pass
        {
            CGPROGRAM
            #pragma target 3.0
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            float4 _Actor;

            struct Surface
            {
                float4 position : SV_POSITION;
                float2 ground : TEXCOORD0;
                float depth : TEXCOORD1;
            };

            Surface vert(appdata_base input)
            {
                Surface output;
                output.position = UnityObjectToClipPos(input.vertex);
                output.ground = mul(unity_ObjectToWorld, input.vertex).xz;
                output.depth = -UnityObjectToViewPos(input.vertex).z;
                return output;
            }

            float grid(float2 p)
            {
                float2 edgeDistance = abs(frac(p + 0.5) - 0.5) / max(fwidth(p), 0.001);
                return 1.0 - saturate(min(edgeDistance.x, edgeDistance.y));
            }

            fixed4 frag(Surface input) : SV_Target
            {
                float blocks = fmod(abs(floor(input.ground.x) + floor(input.ground.y)), 2.0);
                float fade = 1.0 - smoothstep(11.0, 40.0, input.depth);
                float3 color = float3(0.47, 0.53, 0.58);
                color -= 0.022 * blocks * fade;
                color += (grid(input.ground) * 0.055 + grid(input.ground / 5.0) * 0.065) * fade;
                float2 delta = (input.ground - _Actor.xz - float2(0.18, 0.18)) / float2(0.45, 0.57);
                color *= 1.0 - 0.34 * exp(-dot(delta, delta) * 1.6);
                return fixed4(lerp(color, float3(0.71, 0.77, 0.82), smoothstep(14.0, 65.0, input.depth)), 1);
            }
            ENDCG
        }
    }
}
