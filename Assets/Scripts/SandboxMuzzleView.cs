using UnityEngine;
using UnityEngine.Rendering;

internal sealed class SandboxMuzzleView
{
    private const string Folder = "TheDrs/Weapons/MuzzleEffects/";
    private const float FlashDuration = 0.10f;
    private const float SmokeDuration = 0.32f;
    private static readonly int Tint = Shader.PropertyToID("_Tint");
    private static readonly int TextureTransform = Shader.PropertyToID("_MainTex_ST");

    private sealed class SmokePuff
    {
        public MeshRenderer Renderer;
        public float Start;
        public Vector3 Position;
        public Vector3 Direction;
        public float Size;
    }

    private readonly MaterialPropertyBlock properties = new MaterialPropertyBlock();
    private readonly SmokePuff[] smoke = new SmokePuff[4];
    private readonly MeshRenderer[] flash = new MeshRenderer[4];
    private readonly Transform root;
    private readonly Transform flashRoot;
    private readonly Mesh quad;
    private readonly Material[] materials;
    private int smokeCursor;
    private float flashStart;
    private Vector4 frontFrame;
    private Vector4 sideFrame;

    public SandboxMuzzleView(Transform owner)
    {
        root = new GameObject("Efeitos da boca do cano").transform;
        root.SetParent(owner, false);
        flashRoot = new GameObject("Clarão").transform;
        flashRoot.SetParent(root, false);
        quad = new Mesh { name = "Plano de efeito" };
        quad.vertices = new[] { new Vector3(-0.5f, -0.5f), new Vector3(0.5f, -0.5f),
            new Vector3(-0.5f, 0.5f), new Vector3(0.5f, 0.5f) };
        quad.uv = new[] { Vector2.zero, Vector2.right, Vector2.up, Vector2.one };
        quad.triangles = new[] { 0, 2, 1, 1, 2, 3 };

        Shader shader = Resources.Load<Shader>(Folder + "Muzzle");
        materials = new[]
        {
            MakeMaterial(shader, "FlashFire_Front_1", BlendMode.One),
            MakeMaterial(shader, "CrossFire_Front_01", BlendMode.One),
            MakeMaterial(shader, "MainFire_Side", BlendMode.One),
            MakeMaterial(shader, "BurstSmoke_Single", BlendMode.OneMinusSrcAlpha)
        };

        flash[0] = CreatePlane("Frente", flashRoot, materials[0]);
        flash[0].transform.localPosition = Vector3.forward * 0.035f;
        flash[0].transform.localScale = Vector3.one * 0.27f;
        flash[1] = CreatePlane("Cruz", flashRoot, materials[1]);
        flash[1].transform.localPosition = Vector3.forward * 0.055f;
        flash[1].transform.localScale = Vector3.one * 0.39f;
        for (int i = 2; i < flash.Length; i++)
        {
            flash[i] = CreatePlane("Chama lateral", flashRoot, materials[2]);
            flash[i].transform.localPosition = Vector3.forward * 0.13f;
            flash[i].transform.localRotation = Quaternion.AngleAxis((i - 2) * 90f, Vector3.forward)
                * Quaternion.Euler(0f, 90f, 0f);
            flash[i].transform.localScale = new Vector3(0.43f, 0.25f, 1f);
        }

        for (int i = 0; i < smoke.Length; i++)
        {
            MeshRenderer plane = CreatePlane("Fumaça", root, materials[3]);
            plane.enabled = false;
            smoke[i] = new SmokePuff { Renderer = plane };
        }
        ClearFlash();
    }

    private static Material MakeMaterial(Shader shader, string texture, BlendMode destination)
    {
        var material = new Material(shader) { mainTexture = Resources.Load<Texture2D>(Folder + texture) };
        material.SetFloat("_Destination", (float)destination);
        return material;
    }

    private MeshRenderer CreatePlane(string name, Transform parent, Material material)
    {
        var plane = new GameObject(name);
        plane.transform.SetParent(parent, false);
        plane.AddComponent<MeshFilter>().sharedMesh = quad;
        var renderer = plane.AddComponent<MeshRenderer>();
        renderer.sharedMaterial = material;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        renderer.receiveShadows = false;
        return renderer;
    }

    public void Emit(Transform muzzle, WeaponSpec spec)
    {
        float size = spec.pellets > 1 ? 1.4f : spec.stance == 1 ? 0.75f : 1f;
        flashStart = Time.unscaledTime;
        flashRoot.SetPositionAndRotation(muzzle.position,
            muzzle.rotation * Quaternion.AngleAxis(Random.Range(0f, 360f), Vector3.forward));
        flashRoot.localScale = Vector3.one * (size * Random.Range(0.85f, 1.12f));
        int frame = Random.Range(0, 4);
        frontFrame = new Vector4(0.5f, 0.5f, (frame % 2) * 0.5f, (frame / 2) * 0.5f);
        sideFrame = new Vector4(1f, 0.5f, 0f, Random.Range(0, 2) * 0.5f);
        flashRoot.gameObject.SetActive(!DrsPreferences.Current.flashes);
        ApplyFlashTint(1f);

        SmokePuff puff = smoke[smokeCursor++ % smoke.Length];
        puff.Start = flashStart;
        puff.Position = muzzle.position + muzzle.forward * 0.12f;
        puff.Direction = muzzle.forward;
        puff.Size = size;
    }

    private void ApplyFlashTint(float opacity)
    {
        properties.Clear();
        properties.SetColor(Tint, new Color(2.25f, 1.42f, 0.78f, opacity));
        properties.SetVector(TextureTransform, frontFrame);
        flash[0].SetPropertyBlock(properties);
        properties.SetVector(TextureTransform, new Vector4(1f, 1f, 0f, 0f));
        flash[1].SetPropertyBlock(properties);
        properties.SetVector(TextureTransform, sideFrame);
        for (int i = 2; i < flash.Length; i++) flash[i].SetPropertyBlock(properties);
    }

    public void Update(float now)
    {
        if (flashRoot.gameObject.activeSelf)
        {
            float elapsed = (now - flashStart) / FlashDuration;
            if (elapsed >= 1f) ClearFlash();
            else ApplyFlashTint((1f - elapsed) * (1f - elapsed));
        }

        Camera camera = Camera.main;
        foreach (SmokePuff puff in smoke)
        {
            float elapsed = (now - puff.Start) / SmokeDuration;
            bool visible = puff.Size > 0f && elapsed < 1f && camera != null;
            puff.Renderer.enabled = visible;
            if (!visible) continue;

            Transform plane = puff.Renderer.transform;
            plane.SetPositionAndRotation(puff.Position + puff.Direction * (0.30f * elapsed)
                + Vector3.up * (0.16f * elapsed), camera.transform.rotation);
            plane.localScale = Vector3.one * (Mathf.Lerp(0.20f, 0.57f, elapsed) * puff.Size);
            properties.Clear();
            properties.SetColor(Tint, new Color(0.74f, 0.72f, 0.66f, 0.28f * (1f - elapsed)));
            int frame = Mathf.Min(7, (int)(elapsed * 8f));
            properties.SetVector(TextureTransform, new Vector4(0.125f, 1f, frame * 0.125f, 0f));
            puff.Renderer.SetPropertyBlock(properties);
        }
    }

    public void ClearFlash() => flashRoot.gameObject.SetActive(false);

    public void Dispose()
    {
        Object.Destroy(root.gameObject);
        Object.Destroy(quad);
        foreach (Material material in materials) Object.Destroy(material);
    }
}
