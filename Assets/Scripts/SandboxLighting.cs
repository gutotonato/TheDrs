using UnityEngine;

// Built-in renderer, local gameplay camera only. HUD is drawn later by OnGUI.
[RequireComponent(typeof(Camera)), DisallowMultipleComponent]
internal sealed class SandboxLighting : MonoBehaviour
{
    Camera eye, sun, mirror;
    Shader depthShader;
    Material finish;
    RenderTexture shadow, reflection;
    readonly Plane[] planes = new Plane[6];
    float nextShadow, nextMirror, lastHeight;
    bool previousHDR, depthSupported;
    DepthTextureMode previousDepth;
    Matrix4x4 mirrorVP;

    void OnEnable()
    {
        eye = GetComponent<Camera>();
        previousHDR = eye.allowHDR;
        previousDepth = eye.depthTextureMode;
        depthShader = Resources.Load<Shader>("TheDrs/Maps/SunDepth");
        Shader post = Resources.Load<Shader>("TheDrs/Maps/Film");
        if (post && post.isSupported)
        {
            finish = new Material(post);
            eye.allowHDR = SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf);
            depthSupported = SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.Depth);
            if (depthSupported) eye.depthTextureMode |= DepthTextureMode.Depth;
        }
        nextMirror = nextShadow = 0;
    }

    Camera Auxiliary(string label, int w, int h, out RenderTexture target)
    {
        var go = new GameObject(label) { hideFlags = HideFlags.HideAndDontSave };
        var cam = go.AddComponent<Camera>();
        cam.enabled = false;
        cam.allowMSAA = cam.allowHDR = false;
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.cullingMask = eye.cullingMask & ~(1 << GrassLayer);
        target = new RenderTexture(w,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.Linear)
            { wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Bilinear };
        cam.targetTexture = target;
        return cam;
    }

    // Grass receives shadows but never enters either extra geometry pass.
    internal const int GrassLayer = 30;

    void OnPreCull()
    {
        Shader.SetGlobalFloat("_DrsPost", finish && depthSupported ? 1 : 0);
        Shader.SetGlobalFloat("_DrsMirrorStrength",0);
        var p=DrsPreferences.Current;
        if(p.shadows==0) Shader.SetGlobalFloat("_DrsShadows",0);
        else if (depthShader && depthShader.isSupported && Time.unscaledTime >= nextShadow)
        {
            if (!sun)
            {
                sun = Auxiliary("TheDrs Sun",1024,1024,out shadow);
                sun.backgroundColor = Color.white;
                sun.orthographic = true;
                sun.orthographicSize = 28;
                sun.nearClipPlane = .1f;
                sun.farClipPlane = 170;
            }
            Vector3 dir = Shader.GetGlobalVector("_TheDrsSunDir");
            var rotation = Quaternion.LookRotation(-dir.normalized);
            Vector3 center = Quaternion.Inverse(rotation) * (eye.transform.position + eye.transform.forward*10);
            const float texel = 56f/1024;
            center.x = Mathf.Round(center.x/texel)*texel;
            center.y = Mathf.Round(center.y/texel)*texel;
            sun.transform.SetPositionAndRotation(rotation*(center-Vector3.forward*115),rotation);
            Shader.SetGlobalMatrix("_DrsLightVP",sun.projectionMatrix * sun.worldToCameraMatrix);
            sun.RenderWithShader(depthShader,"RenderType");
            Shader.SetGlobalTexture("_DrsShadow",shadow);
            Shader.SetGlobalFloat("_DrsShadows",1);
            nextShadow = Time.unscaledTime + 1f/p.shadows;
        }
        if(!p.mirror)return;
        GeometryUtility.CalculateFrustumPlanes(eye,planes);
        // Only one reflector per frame. The stream uses the pond elevation.
        if (!Reflect(new Bounds(new Vector3(-51,.70f,21),new Vector3(46,.2f,48))))
            Reflect(new Bounds(new Vector3(-31.5f,1.58f,-35.5f),new Vector3(16,.2f,12)));
    }

    bool Reflect(Bounds water)
    {
        float height = water.center.y;
        Vector3 position = eye.transform.position;
        float distance = water.SqrDistance(position);
        if (position.y < height+.08f || distance >= 625 || !GeometryUtility.TestPlanesAABB(planes,water))
            return false;
        if (!mirror) mirror = Auxiliary("TheDrs Reflection",512,288,out reflection);
        if (lastHeight != height || Time.unscaledTime >= nextMirror)
        {
            Matrix4x4 flip = Matrix4x4.Scale(new Vector3(1,-1,1));
            flip.m13 = 2*height;
            mirror.transform.position = flip.MultiplyPoint3x4(position);
            mirror.worldToCameraMatrix = eye.worldToCameraMatrix*flip;
            mirror.projectionMatrix = eye.projectionMatrix;
            Vector4 plane = mirror.cameraToWorldMatrix.transpose * new Vector4(0,1,0,-height-.035f);
            mirror.projectionMatrix = mirror.CalculateObliqueMatrix(plane);
            mirrorVP = mirror.projectionMatrix * mirror.worldToCameraMatrix;
            mirror.backgroundColor = (Color)Shader.GetGlobalVector("_TheDrsFogColor");
            bool culling = GL.invertCulling;
            try
            {
                GL.invertCulling = !culling;
                Shader.SetGlobalFloat("_DrsReflecting",1);
                Shader.SetGlobalTexture("_DrsMirror",Texture2D.blackTexture);
                mirror.Render();
            }
            finally
            {
                GL.invertCulling = culling;
                Shader.SetGlobalFloat("_DrsReflecting",0);
            }
            nextMirror = Time.unscaledTime+1f/15;
            lastHeight = height;
        }
        Shader.SetGlobalMatrix("_DrsMirrorVP",mirrorVP);
        Shader.SetGlobalTexture("_DrsMirror",reflection);
        Shader.SetGlobalFloat("_DrsMirrorHeight",height);
        Shader.SetGlobalFloat("_DrsMirrorStrength",1-Mathf.SmoothStep(0,1,Mathf.Sqrt(distance)/25));
        return true;
    }

    void OnRenderImage(RenderTexture source, RenderTexture destination)
    {
        if (!finish) { Graphics.Blit(source,destination); return; }
        var p=DrsPreferences.Current;
        finish.SetFloat("_AOIntensity",p.ao?1:0);
        if(!p.bloom || p.flashes){
            finish.SetTexture("_Glow",Texture2D.blackTexture);
            Composite(source,destination);
            return;
        }
        int w = Mathf.Max(1,source.width/4), h = Mathf.Max(1,source.height/4);
        var glow = RenderTexture.GetTemporary(w,h,0,source.format);
        var temp = RenderTexture.GetTemporary(w,h,0,source.format);
        try
        {
            glow.filterMode = temp.filterMode = FilterMode.Bilinear;
            glow.wrapMode = temp.wrapMode = TextureWrapMode.Clamp;
            finish.SetFloat("_Threshold",eye.allowHDR ? 1.02f : .88f);
            Graphics.Blit(source,glow,finish,0);
            finish.SetVector("_StepUV",new Vector4(1f/w,0,0,0));
            Graphics.Blit(glow,temp,finish,1);
            finish.SetVector("_StepUV",new Vector4(0,1f/h,0,0));
            Graphics.Blit(temp,glow,finish,1);
            finish.SetTexture("_Glow",glow);
            Composite(source,destination);
        }
        finally
        {
            RenderTexture.ReleaseTemporary(temp);
            RenderTexture.ReleaseTemporary(glow);
        }
    }

    void Composite(RenderTexture source, RenderTexture destination)
    {
        finish.SetMatrix("_ViewToWorld",eye.cameraToWorldMatrix);
        finish.SetVector("_RayScale",new Vector4(1/eye.projectionMatrix.m00,1/eye.projectionMatrix.m11,0,0));
        Graphics.Blit(source,destination,finish,2);
    }

    void OnDisable()
    {
        eye.allowHDR = previousHDR;
        eye.depthTextureMode = previousDepth;
        Shader.SetGlobalFloat("_DrsPost",0);
        Shader.SetGlobalFloat("_DrsShadows",0);
        Shader.SetGlobalFloat("_DrsMirrorStrength",0);
        if (sun) Destroy(sun.gameObject);
        if (mirror) Destroy(mirror.gameObject);
        if (shadow) Destroy(shadow);
        if (reflection) Destroy(reflection);
        if (finish) Destroy(finish);
        sun = mirror = null;
        shadow = reflection = null;
        finish = null;
        Shader.SetGlobalTexture("_DrsShadow",Texture2D.whiteTexture);
        Shader.SetGlobalTexture("_DrsMirror",Texture2D.blackTexture);
    }
}
