Shader "TheDrs/MapSurface"
{
    Properties
    {
        _ClubShade ("Club lighting", 2D) = "black" {}
        _ClubProbe ("Pool reflection", 2D) = "black" {}
        _DetailData ("Normal RG, roughness B, cavity A", 2D) = "gray" {}
        _MainTex ("Albedo", 2D) = "white" {}
        _TileMeters ("Largura da textura em metros", Float) = 3
        _SurfaceEffect ("Acabamento de superfície", Float) = 0
        _SpecStrength ("Intensidade especular", Float) = 0.22
        _SpecPower ("Brilho especular", Float) = 28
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
            #include "Lighting.cginc"
            sampler2D _DetailData;

            sampler2D _MainTex, _ClubShade, _ClubProbe;
            float _TileMeters;
            float _SurfaceEffect;
            float _SpecStrength;
            float _SpecPower;

            // Global weather & golden-hour lighting uniforms driven by SandboxMatchView
            float4 _TheDrsSunDir;
            float4 _TheDrsSunColor;
            float4 _TheDrsSkyColor;
            float4 _TheDrsGroundColor;
            float4 _TheDrsFogColor;
            float _TheDrsRain;

            struct Varyings
            {
                float4 position : SV_POSITION;
                float3 world : TEXCOORD0;
                float3 normal : TEXCOORD1;
                float depth : TEXCOORD2;
                float2 uv : TEXCOORD3;
                fixed4 color : COLOR;
            };

            Varyings vert(appdata_full v)
            {
                Varyings o;
                o.position = UnityObjectToClipPos(v.vertex);
                o.world = mul(unity_ObjectToWorld, v.vertex).xyz;
                o.depth = -UnityObjectToViewPos(v.vertex).z;
                float3 normal = normalize(UnityObjectToWorldNormal(v.normal));
                o.normal = normal;
                float3 axis = abs(normal);
                if (axis.y >= max(axis.x, axis.z))
                    o.uv = o.world.xz / _TileMeters;
                else if (axis.x > axis.z)
                    o.uv = o.world.zy / _TileMeters;
                else
                    o.uv = o.world.xy / _TileMeters;
                o.color = v.color;
                return o;
            }

            float grain(float2 p)
            {
                float3 q = frac(p.xyx * float3(.1031,.103,.0973));
                q += dot(q, q.yzx + 33.33);
                return frac((q.x + q.y) * q.z);
            }
            float noise2(float2 p)
            {
                float2 a = floor(p), f = frac(p);
                f = f*f*(3.-2.*f);
                return lerp(lerp(grain(a),grain(a+float2(1,0)),f.x),
                            lerp(grain(a+float2(0,1)),grain(a+1.),f.x),f.y);
            }
            float joints(float2 p, float thickness)
            {
                float2 edge = .5-abs(frac(p)-.5);
                float2 aa = max(fwidth(p),.0001);
                float2 lines = 1.-smoothstep(thickness-aa*.5,thickness+aa*.5,edge);
                return max(lines.x,lines.y)*(1.-smoothstep(.18,.6,max(aa.x,aa.y)));
            }

            half4 frag(Varyings i) : SV_Target
            {
                float3 sunDir = length(_TheDrsSunDir.xyz) > 0.1 ? normalize(_TheDrsSunDir.xyz) : normalize(float3(-0.58, 0.45, 0.68));
                float3 sunCol = length(_TheDrsSunColor.rgb) > 0.05 ? _TheDrsSunColor.rgb : float3(1.16, 0.98, 0.80);
                float3 skyCol = length(_TheDrsSkyColor.rgb) > 0.05 ? _TheDrsSkyColor.rgb : float3(0.46, 0.64, 0.88);
                float3 gndCol = length(_TheDrsGroundColor.rgb) > 0.05 ? _TheDrsGroundColor.rgb : float3(0.36, 0.34, 0.28);
                float3 fogCol = length(_TheDrsFogColor.rgb) > 0.05 ? _TheDrsFogColor.rgb : float3(0.75, 0.78, 0.85);
                float rain = saturate(_TheDrsRain);

                float3 N = normalize(i.normal);
                float3 V = normalize(_WorldSpaceCameraPos - i.world);
                float3 H = normalize(sunDir + V);

                // Emissive lights, fountain glow & bright koi accents
                if (_SurfaceEffect > 2.5)
                {
                    float pulse = 0.92 + 0.08 * sin(_Time.y * 3.0 + i.world.x * 0.5);
                    float3 em = i.color.rgb * (1.86 * pulse);
                    return half4(lerp(em, fogCol, smoothstep(95.0, 320.0, i.depth) * 0.5), 1.0);
                }

                float2 clubUV = (i.world.xz + float2(84.,10.)) / 80.;
                float3 atlas = tex2D(_ClubShade, saturate(clubUV)).rgb;
                float inside = 1.-smoothstep(.44,.5,max(abs(clubUV.x-.5),abs(clubUV.y-.5)));
                float shadow = lerp(atlas.r,atlas.g,smoothstep(.45,.85,sunDir.y))*inside*(1.-.75*rain);
                float dynamicShadow = sunShadow(i.world + N*.045)*(1.-.78*rain);
                float2 p = i.world.xz;
                if (_SurfaceEffect > .5 && _SurfaceEffect < 1.5)
                {
                    clip(.5-_DrsReflecting);
                    shadow = max(shadow,dynamicShadow);
                    float t = _Time.y;
                    float2 adv = float2(.26,-.17)*t;
                    float2 ripple = float2(noise2(p*3.1+adv),noise2(p.yx*4.3-adv))-.5;
                    ripple += .55*(float2(noise2(p*9.-adv*3.),noise2(p.yx*12.+adv*2.))-.5);
                    ripple += .22*sin(p*float2(3.,4.5)+p.yx*1.6+t*1.24);
                    float3 wn = normalize(float3(ripple.x*(.076+rain*.08),1.,ripple.y*.069));
                    float incidence = saturate(dot(wn,V));
                    float fr = pow(1.-incidence,3.);
                    float3 r = reflect(-V,wn);
                    float2 radial = p-float2(-62.,20.)+r.xz*22.;
                    float2 probeUV = float2(atan2(radial.y,radial.x)*.159155+.5,
                        clamp(r.y*22./max(1.,length(radial)),.005,.99));
                    float3 scenery = tex2D(_ClubProbe,probeUV).rgb;
                    float3 sky = lerp(fogCol,skyCol,saturate(r.y*2.));
                    float3 reflection = lerp(sky,scenery*.83+float3(.055,.123,.172),
                        smoothstep(.055,.24,length(scenery))*
                        (1.-smoothstep(19.,32.,length(p-float2(-62.,20.)))));
                    reflection = planar(i.world,ripple*.018,reflection);
                    float bank = smoothstep(.03,.95,atlas.b);
                    float2 q = p-float2(-30.5,27.);
                    float2 site = float2(dot(q,float2(.78801,-.61566)),dot(q,float2(.61566,.78801)));
                    float kids = smoothstep(-6.,-3.,site.x)*smoothstep(-27.,-22.,site.y);
                    float shelf = smoothstep(-11.,-9.5,site.y);
                    float shallow = max(bank,max(shelf,.7*kids));
                    float2 bed = p - V.xz*(1.08-.66*shallow) + ripple*.084;
                    float2 cells = bed*12.;
                    float grout = joints(cells,.033);
                    float2 flow = bed*4.2+1.9*ripple;
                    float3 waves = float3(flow.x, dot(flow,float2(-.5,.866)),dot(flow,float2(-.5,-.866)));
                    waves += sin(waves.yzx*1.3+t*.73)+t*float3(.74,-.56,.35);
                    float caustic = abs(dot(sin(waves),float3(.7,.8,.65)));
                    float light = pow(saturate(1.-caustic),5.)*(1.-smoothstep(12.,35.,i.depth))*
                                  (1.-rain)*(1.-shadow);
                    float3 pool = lerp(float3(.048,.32,.568),float3(.22,.71,.751),shallow);
                    pool *= (.76+.38*incidence)*(.92+.15*grain(floor(cells))-.17*grout);
                    pool += float3(.45,.87,1.)*light*(.13+.28*shallow);
                    pool *= (1.-.43*shadow)*(.86+.17*sunCol);
                    float3 water = lerp(pool,reflection,.105+.68*fr);
                    water += sunCol*pow(saturate(dot(wn,H)),285.)*1.65*(1.-shadow);
                    return half4(lerp(water,fogCol,smoothstep(80.,320.,i.depth)*(1.-_DrsPost)),1.);
                }

                float3 tex = tex2D(_MainTex, i.uv).rgb;
                // Crisp realistic surface detail (pedra portuguesa, intertravado, bark, grass, skate concrete)
                float3 albedo = lerp(float3(1, 1, 1), tex * 1.18, 0.84) * i.color.rgb;
                // Subtle large-scale macro variation so lawns & stone don't look tiled
                float macro = .89+.15*noise2(p*.135)+.062*noise2(p*.62);
                albedo *= macro;
                if (_SurfaceEffect < -6.5)
                {
                    float2 d = p-float2(-55.099,17.739);
                    float2 straw = float2(atan2(d.y,d.x)*105.,length(d)*2.);
                    float fibers = noise2(straw)*.44+noise2(straw*3.)*.21;
                    albedo = i.color.rgb*(.68+fibers-.12*frac(straw.y*2.));
                }
                else if (_SurfaceEffect < -5.5)
                {
                    float2 slab = float2(dot(p,float2(.78801,-.61566)),dot(p,float2(.61566,.78801)));
                    slab /= float2(.91,.49);
                    slab.x += .5*fmod(abs(floor(slab.y)),2.);
                    float tone = .835+.11*grain(floor(slab))+.075*noise2(p*5.)+.064*noise2(p*55.);
                    tone -= .045*noise2(p*14.+noise2(p*3.));
                    albedo = i.color.rgb * (tone-.24*joints(slab,.006));
                }
                else if (_SurfaceEffect < -4.5)
                {
                    float2 mosaic = i.uv*16.;
                    albedo = i.color.rgb*(.76+.33*grain(floor(mosaic)))+.18*joints(mosaic,.042);
                }
                else if (_SurfaceEffect < -3.5)
                {
                    // Fine cast aggregate, air pores and horizontal formwork reveals.
                    float2 wall = i.uv;
                    float aggregate = noise2(wall*42.)-.5;
                    float pore = smoothstep(.84,.98,noise2(wall*126.))*(1.-smoothstep(3.,10.,i.depth));
                    float reveal = (1.-smoothstep(.002,.006+fwidth(i.world.y),abs(frac(i.world.y*1.64)-.5)))
                                   * (1.-abs(N.y))*(1.-smoothstep(5.,19.,i.depth));
                    albedo = i.color.rgb*(.846+.084*aggregate+.059*(noise2(wall*2.)-.5)-.27*pore-.135*reveal);
                }
                else if (_SurfaceEffect < -2.5)
                {
                    // Clay barrel tiles in the clubhouse roof frame.
                    float2 q = i.world.xz - float2(-30.5,27.);
                    float2 local = float2(dot(q,float2(.78801,-.61566)),dot(q,float2(.61566,.78801)));
                    float2 uv = local / float2(.195,.355);
                    float2 tile = floor(uv);
                    float variation = frac(52.982 * frac(dot(tile,float2(.06711,.00584))));
                    float flute = cos(uv.x*6.283185);
                    float joint = smoothstep(.0,.095,frac(uv.y));
                    float detail = 1.-smoothstep(18.,85.,i.depth);
                    albedo = i.color.rgb * (.86+.18*tex.r) *
                             lerp(1., (.94+.15*flute+.11*variation)*(.68+.32*joint), detail);
                }
                else if (_SurfaceEffect < -1.5)
                {
                    // Paint inherits the same joints and wear as adjacent pavers.
                    float grain = frac(52.982 * frac(dot(floor(i.world.xz*138.), float2(.06711,.00584))));
                    float wear = smoothstep(.24, .47, tex.g + grain*.12);
                    albedo = lerp(albedo, float3(.98,.74,.17) * (.58 + tex.g*.68), wear*.92);
                }
                else if (_SurfaceEffect < -.5)
                {
                    float3 detail = tex2D(_MainTex, float2(p.x+p.y,p.x-p.y)*.19).rgb;
                    float patch = sin(p.x*.83 + sin(p.y*.65)*2.) * sin(p.y*1.18+p.x*.35);
                    albedo *= (.64 + detail.g*.58 + .14*patch);
                    albedo += (tex - detail) * .42;
                    albedo = max(albedo, .02);
                }

                // Align deck boards with the clubhouse, with staggered end joints.
                float2 localDeck = p-float2(-30.5,27.);
                localDeck = float2(dot(localDeck,float2(.78801,-.61566)),dot(localDeck,float2(.61566,.78801)));
                bool timber = _SurfaceEffect == .25 && abs(i.world.y-1.07)<.12 && N.y>.9;
                if (timber && inside>.9 && (length(p-float2(-53.65,14.45))<3.73 ||
                    (localDeck.x > -29.1 && localDeck.x < 17. && localDeck.y > -39. && localDeck.y < 6.6)))
                {
                    float2 board = localDeck / float2(2.4,.235);
                    board.x += grain(float2(floor(board.y),.18));
                    float fiber = noise2(board*float2(4.,17.)+noise2(board*2.));
                    albedo = i.color.rgb*(.61+.16*grain(floor(board))+.17*fiber-.22*joints(board,.009));
                }

                // Darken slightly when wet during tropical rain
                albedo *= lerp(1.0, 0.80, rain * saturate(N.y * 0.8 + 0.2));

                // Match the dominant-axis projection in vert without mesh tangents.
                float4 material = tex2D(_DetailData,i.uv);
                float3 axis = abs(N);
                float3 slope = axis.y>=max(axis.x,axis.z) ? float3(material.r-.5,0.,material.g-.5) :
                              (axis.x>axis.z ? float3(0.,material.g-.5,material.r-.5) :
                                              float3(material.rg-.5,0.));
                N = normalize(N+(slope-N*dot(N,slope))*1.32);
                float receiver = (1.-smoothstep(.14,.47,abs(i.world.y-1.03)))*saturate(N.y);
                float shade = max(shadow*receiver,dynamicShadow);
                float rough = clamp(material.b-.37*rain*saturate(N.y),.14,.98);
                float ndotl = dot(N, sunDir);
                float direct = smoothstep(-0.18, 0.88, ndotl);
                float3 hemi = lerp(gndCol, skyCol, N.y * 0.5 + 0.5);
                float3 lit = albedo * (hemi * .72 * material.a + sunCol * direct * .78*(1.-shade*.78));

                // Specular & Fresnel reflection (stronger on Glass, Metal, and Rain-wet surfaces!)
                float wetBoost = rain * saturate(N.y + 0.25);
                float specStr = _SpecStrength + wetBoost * 0.55;
                float specPow = lerp(_SpecPower,lerp(135.,6.,rough*rough),.72);
                float spec = pow(saturate(dot(N, H)), specPow) * specStr*(1.-rough*.74)*(1.-shade);
                float fresnel = pow(1.0 - saturate(dot(N, V)), 3.5);

                if (_SurfaceEffect > 1.5 && _SurfaceEffect < 2.5)
                {
                    // Architectural Glass (Towers & Heated Pool Casa Clube)
                    float pane = smoothstep(0.62, 0.94, frac(i.world.x * 0.35 + i.world.y * 0.22 + i.world.z * 0.35));
                    float3 glassRefl = lerp(skyCol * 1.12, sunCol, pane * 0.35);
                    lit = lerp(lit * 0.65, glassRefl, saturate(0.32 + fresnel * 0.55));
                    lit += sunCol * pow(saturate(dot(N, H)), 72.0) * 0.95;
                }
                else
                {
                    lit += sunCol * spec + skyCol * fresnel * (0.08 + wetBoost * 0.30);
                }


                // Atmospheric horizon fog matching golden-hour sky
                float fogFactor = smoothstep(75.,340.,i.depth)*(1.-_DrsPost*(1.-_DrsReflecting));
                return half4(lerp(lit, fogCol, fogFactor), 1.0);
            }
            ENDCG
        }
        UsePass "TheDrs/SunDepth/CAMERADEPTH"
    }
}
