using System.Collections.Generic;
using UnityEngine;

internal sealed class SandboxWeaponView
{
    private sealed class TracerSlot
    {
        public LineRenderer Line;
        public float Until;
    }

    private sealed class ShellSlot
    {
        public Transform Transform;
        public Vector3 Velocity;
        public Vector3 Spin;
        public float Until;
    }

    private sealed class ImpactSlot
    {
        public Transform Transform;
        public Renderer Renderer;
        public float Until;
        public float Duration;
    }

    private const int TracerPoolSize = 12;
    private const int ShellPoolSize = 14;
    private const int ImpactPoolSize = 10;

    private readonly Transform owner;
    private readonly GameObject holder;
    private readonly GameObject holsterHolder;
    private readonly Shader pbrShader;
    private readonly Shader glassShader;
    private readonly Shader unlitShader;
    private readonly Material tracerMaterial;
    private readonly Material shellMaterial;
    private readonly Material sparkMaterial;
    private readonly Material bloodMaterial;
    private readonly Dictionary<string, Material> materialCache = new Dictionary<string, Material>();
    private readonly Dictionary<string, Texture2D> textureCache = new Dictionary<string, Texture2D>();

    private readonly TracerSlot[] tracers = new TracerSlot[TracerPoolSize];
    private readonly ShellSlot[] shells = new ShellSlot[ShellPoolSize];
    private readonly ImpactSlot[] impacts = new ImpactSlot[ImpactPoolSize];
    private int tracerCursor, shellCursor, impactCursor;

    private readonly SandboxMuzzleView muzzleEffects;

    private GameObject activeModel;
    private GameObject holsterModel;
    private int activeIndex;
    private int holsterIndex;
    private WeaponSpec activeSpec;

    private Transform muzzle;
    private Transform extractor;
    private Transform magazine;
    private Transform shutter;
    private Transform chargingHandle;
    private Transform forestock;
    private Transform drum;
    private Transform hammer;
    private Transform leftHandNode;

    private Vector3 magazineRestPos;
    private Quaternion magazineRestRot;
    private Vector3 shutterRestPos;
    private Vector3 chargingRestPos;
    private Vector3 forestockRestPos;
    private Quaternion hammerRestRot;
    private float drumAngle;

    // Reload magazine capture (rest offset of MagazineSubJoint at reload start)
    private bool magReloadTracked;
    private Vector3 magStartInWeapon;
    private Quaternion magStartRotInWeapon = Quaternion.identity;

    // Procedural recoil & mechanical timers
    private float stockLength;
    private float recoilKick;
    private float recoilVel;
    private float recoilRoll;
    private float shutterKick;
    private float pumpTimer;
    private float hammerTimer;
    private Vector2 swayOffset;

    public WeaponSpec ActiveSpec => activeSpec;
    public int ActiveWeaponIndex => activeIndex;
    public int HolsteredWeaponIndex => holsterIndex;
    public Transform Muzzle => muzzle;

    public SandboxWeaponView(Transform owner)
    {
        this.owner = owner;
        pbrShader = Resources.Load<Shader>("TheDrs/Weapons/Weapon");
        if (pbrShader == null) pbrShader = Resources.Load<Shader>("TheDrs/Sandbox/Humanoid");
        glassShader = Resources.Load<Shader>("TheDrs/Weapons/WeaponGlass");
        unlitShader = Resources.Load<Shader>("TheDrs/Weapons/EffectUnlit");
        if (unlitShader == null) unlitShader = Resources.Load<Shader>("TheDrs/Sandbox/Humanoid");

        holder = new GameObject("Arma ativa");
        holder.transform.SetParent(owner, false);

        holsterHolder = new GameObject("Arma guardada");
        holsterHolder.transform.SetParent(owner, false);
        holsterHolder.SetActive(false);

        tracerMaterial = new Material(unlitShader) { color = new Color(1f, 0.84f, 0.36f) };
        shellMaterial = new Material(pbrShader);
        shellMaterial.SetColor("_Tint", new Color(0.92f, 0.72f, 0.28f));
        shellMaterial.SetFloat("_HasNormal", 0f);
        shellMaterial.SetFloat("_HasMSA", 0f);
        sparkMaterial = new Material(unlitShader) { color = new Color(1f, 0.72f, 0.22f) };
        bloodMaterial = new Material(unlitShader) { color = new Color(0.86f, 0.12f, 0.10f) };

        muzzleEffects = new SandboxMuzzleView(owner);

        // Tracer pool
        for (int i = 0; i < TracerPoolSize; i++)
        {
            var go = new GameObject("Tracer_" + i);
            go.transform.SetParent(owner, false);
            var lr = go.AddComponent<LineRenderer>();
            lr.positionCount = 2;
            lr.startWidth = 0.022f;
            lr.endWidth = 0.006f;
            lr.useWorldSpace = true;
            lr.sharedMaterial = tracerMaterial;
            lr.enabled = false;
            tracers[i] = new TracerSlot { Line = lr };
        }

        // Brass shell pool
        for (int i = 0; i < ShellPoolSize; i++)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            Object.Destroy(go.GetComponent<Collider>());
            go.name = "Shell_" + i;
            go.transform.SetParent(owner, false);
            go.transform.localScale = new Vector3(0.011f, 0.022f, 0.011f);
            go.GetComponent<Renderer>().sharedMaterial = shellMaterial;
            go.SetActive(false);
            shells[i] = new ShellSlot { Transform = go.transform };
        }

        // Impact spark/blood pool
        for (int i = 0; i < ImpactPoolSize; i++)
        {
            var go = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            Object.Destroy(go.GetComponent<Collider>());
            go.name = "Impact_" + i;
            go.transform.SetParent(owner, false);
            go.transform.localScale = Vector3.one * 0.08f;
            var r = go.GetComponent<Renderer>();
            r.sharedMaterial = sparkMaterial;
            go.SetActive(false);
            impacts[i] = new ImpactSlot { Transform = go.transform, Renderer = r };
        }
    }

    public void SetActiveWeapon(int weaponIndex)
    {
        if (activeIndex == weaponIndex) return;
        ClearActive();
        ResetMotion();
        activeIndex = weaponIndex;
        activeSpec = SandboxWeaponCatalog.Get(weaponIndex);
        if (weaponIndex <= 0 || activeSpec == null || string.IsNullOrEmpty(activeSpec.folder)) return;

        activeModel = InstantiateWeapon(activeSpec, holder.transform);
        if (activeModel == null) return;

        stockLength = 0f;
        foreach (var part in activeModel.GetComponentsInChildren<Renderer>(true))
        {
            Bounds bounds = part.localBounds;
            Matrix4x4 toSocket = holder.transform.worldToLocalMatrix * part.localToWorldMatrix;
            for (int i = 0; i < 8; i++)
            {
                Vector3 corner = new Vector3((i&1)==0 ? bounds.min.x : bounds.max.x,
                    (i&2)==0 ? bounds.min.y : bounds.max.y, (i&4)==0 ? bounds.min.z : bounds.max.z);
                stockLength = Mathf.Max(stockLength, -toSocket.MultiplyPoint3x4(corner).z);
            }
        }

        muzzle = FindRelative(activeModel.transform, activeSpec.muzzlePath);
        extractor = FindRelative(activeModel.transform, activeSpec.extractorPath);
        magazine = FindRelative(activeModel.transform, activeSpec.magazinePath);
        leftHandNode = FindRelative(activeModel.transform, activeSpec.leftHandPath);

        if (magazine != null)
        {
            magazineRestPos = magazine.localPosition;
            magazineRestRot = magazine.localRotation;
        }

        if (activeSpec.animBonePaths != null)
        {
            for (int i = 0; i < activeSpec.animBonePaths.Length; i++)
            {
                string bp = activeSpec.animBonePaths[i];
                Transform t = FindRelative(activeModel.transform, bp);
                if (t == null) continue;
                string lower = t.name.ToLowerInvariant();
                if (lower.Contains("shutter")) { shutter = t; shutterRestPos = t.localPosition; }
                else if (lower.Contains("charging")) { chargingHandle = t; chargingRestPos = t.localPosition; }
                else if (lower.Contains("forestock")) { forestock = t; forestockRestPos = t.localPosition; }
                else if (lower.Contains("drum")) { drum = t; }
                else if (lower.Contains("hammer")) { hammer = t; hammerRestRot = t.localRotation; }
            }
        }
        drumAngle = 0f;
        magReloadTracked = false;
    }

    public void SetHolsteredWeapon(int weaponIndex)
    {
        if (holsterIndex == weaponIndex) return;
        if (holsterModel != null)
        {
            holsterModel.SetActive(false);
            Object.Destroy(holsterModel);
            holsterModel = null;
        }
        holsterIndex = weaponIndex;
        if (weaponIndex <= 0)
        {
            holsterHolder.SetActive(false);
            return;
        }
        WeaponSpec spec = SandboxWeaponCatalog.Get(weaponIndex);
        if (spec == null || string.IsNullOrEmpty(spec.folder)) return;
        holsterModel = InstantiateWeapon(spec, holsterHolder.transform);
    }

    private GameObject InstantiateWeapon(WeaponSpec spec, Transform parent)
    {
        var prefab = Resources.Load<GameObject>("TheDrs/Weapons/" + spec.folder + "/Model");
        if (prefab == null) return null;
        GameObject instance = Object.Instantiate(prefab, parent, false);
        instance.transform.localPosition = Vector3.zero;
        instance.transform.localRotation = Quaternion.identity;
        instance.transform.localScale = Vector3.one;

        // Bind exact per-renderer PBR materials from Catalog.json
        if (spec.renderers != null)
        {
            for (int i = 0; i < spec.renderers.Length; i++)
            {
                WeaponRendererBinding binding = spec.renderers[i];
                Transform target = FindRelative(instance.transform, binding.path);
                if (target == null) continue;
                var mr = target.GetComponent<MeshRenderer>();
                if (mr == null || binding.materials == null || binding.materials.Length == 0) continue;

                var mats = new Material[binding.materials.Length];
                for (int s = 0; s < binding.materials.Length; s++)
                {
                    mats[s] = GetOrBuildMaterial(binding.materials[s]);
                }
                mr.sharedMaterials = mats;
            }
        }

        // Safety fallback for any renderer without a bound material
        Material fallback = null;
        foreach (MeshRenderer mr in instance.GetComponentsInChildren<MeshRenderer>(true))
        {
            Material[] shared = mr.sharedMaterials;
            bool dirty = false;
            for (int s = 0; s < shared.Length; s++)
            {
                if (shared[s] == null)
                {
                    if (fallback == null) fallback = GetOrBuildMaterial(new WeaponMaterialSlot());
                    shared[s] = fallback;
                    dirty = true;
                }
            }
            if (dirty) mr.sharedMaterials = shared;
        }

        return instance;
    }

    private Material GetOrBuildMaterial(WeaponMaterialSlot slot)
    {
        if (slot != null && slot.glass && glassShader != null)
        {
            const string gkey = "__GLASS__";
            if (!materialCache.TryGetValue(gkey, out Material gmat))
            {
                gmat = new Material(glassShader);
                materialCache[gkey] = gmat;
            }
            return gmat;
        }

        string bm = slot?.baseMap ?? "";
        string nm = slot?.normalMap ?? "";
        string msa = slot?.msaMap ?? "";
        string key = bm + "|" + nm + "|" + msa;
        if (materialCache.TryGetValue(key, out Material existing)) return existing;

        var mat = new Material(pbrShader);
        Texture2D baseTex = LoadWeaponTex(bm);
        Texture2D normTex = LoadWeaponTex(nm);
        Texture2D msaTex = LoadWeaponTex(msa);
        if (baseTex != null) mat.mainTexture = baseTex;
        if (normTex != null)
        {
            mat.SetTexture("_NormalTex", normTex);
            mat.SetFloat("_HasNormal", 1f);
        }
        else
        {
            mat.SetFloat("_HasNormal", 0f);
        }
        if (msaTex != null)
        {
            mat.SetTexture("_MSATex", msaTex);
            mat.SetFloat("_HasMSA", 1f);
        }
        else
        {
            mat.SetFloat("_HasMSA", 0f);
        }
        materialCache[key] = mat;
        return mat;
    }

    private Texture2D LoadWeaponTex(string name)
    {
        if (string.IsNullOrEmpty(name)) return null;
        if (textureCache.TryGetValue(name, out Texture2D cached)) return cached;
        Texture2D tex = Resources.Load<Texture2D>("TheDrs/Weapons/Textures/" + name);
        textureCache[name] = tex;
        return tex;
    }

    private static Transform FindRelative(Transform root, string path)
    {
        if (root == null || string.IsNullOrEmpty(path)) return null;
        Transform direct = root.Find(path);
        if (direct != null) return direct;
        string leaf = path.Contains("/") ? path.Substring(path.LastIndexOf('/') + 1) : path;
        foreach (Transform t in root.GetComponentsInChildren<Transform>(true))
            if (t.name == leaf) return t;
        return null;
    }

    private void ClearActive()
    {
        if (activeModel != null)
        {
            activeModel.SetActive(false);
            Object.Destroy(activeModel);
            activeModel = null;
        }
        muzzle = extractor = magazine = shutter = chargingHandle = forestock = drum = hammer = leftHandNode = null;
        activeSpec = null;
        magReloadTracked = false;
        muzzleEffects.ClearFlash();
    }

    public void ResetMotion()
    {
        recoilVel = recoilKick = recoilRoll = 0f;
        swayOffset = Vector2.zero;
    }

    public void UpdatePlacement(
        SandboxRetargeter retargeter,
        bool visible,
        bool reloading,
        float reloadProgress,
        float aimWeight,
        Vector2 turnDelta,
        float carryWeight,
        float dt)
    {
        // Exact critically damped response, stable across long WebGL frames.
        float rate = activeSpec != null ? Mathf.Lerp(21f, 30f, activeSpec.recoilForce) : 25f;
        float decay = Mathf.Exp(-rate * dt);
        float slope = recoilVel + rate * recoilKick;
        recoilKick = Mathf.Clamp((recoilKick + slope * dt) * decay, 0f, .029f);
        recoilVel = (recoilVel - rate * slope * dt) * decay;
        recoilRoll = Mathf.Lerp(recoilRoll, 0f, 1f - Mathf.Exp(-14f * dt));
        shutterKick = Mathf.MoveTowards(shutterKick, 0f, dt * 11f);
        pumpTimer = Mathf.MoveTowards(pumpTimer, 0f, dt * 2.6f);
        hammerTimer = Mathf.MoveTowards(hammerTimer, 0f, dt * 9f);

        // Subtle WeaponInertiaData sway from camera rotation
        Vector2 targetSway = new Vector2(Mathf.Clamp(-turnDelta.x * 0.0022f, -0.025f, 0.025f), Mathf.Clamp(-turnDelta.y * 0.002f, -0.02f, 0.02f));
        targetSway *= Mathf.Lerp(1f, 0.32f, aimWeight);
        swayOffset = Vector2.Lerp(swayOffset, targetSway, 1f - Mathf.Exp(-9f * dt));

        bool showActive = visible && activeIndex > 0 && activeModel != null;
        holder.SetActive(showActive);
        if (showActive && retargeter != null && retargeter.TryGetWeaponSocket(out Vector3 wPos, out Quaternion wRot))
        {
            Vector3 animatedSocket = wPos;
            Quaternion animatedRotation = wRot;
            retargeter.LowReady(ref wPos, ref wRot, stockLength, aimWeight, carryWeight);
            Vector3 axis = wRot * Vector3.forward;
            float seat = retargeter.StockCorrection(wPos, axis, stockLength);
            Quaternion rotation = wRot * Quaternion.Euler(-recoilKick * 165f + swayOffset.y * 45f,
                swayOffset.x * 65f, recoilRoll);
            // Pivot at the butt instead of swinging the stock through the chest.
            Vector3 position = wPos + axis * (seat - recoilKick)
                + wRot * new Vector3(swayOffset.x, swayOffset.y, 0f)
                + (rotation * Vector3.forward - axis) * stockLength;
            holder.transform.SetPositionAndRotation(position, rotation);
            retargeter.FollowGrip(animatedSocket, position, rotation * Quaternion.Inverse(animatedRotation));

            AnimateMechanicalParts(retargeter, reloading, reloadProgress);
        }

        // Visible holstered weapon on back / right hip
        bool showHolster = visible && holsterIndex > 0 && holsterModel != null && holsterIndex != activeIndex;
        holsterHolder.SetActive(showHolster);
        if (showHolster && retargeter != null)
        {
            WeaponSpec hSpec = SandboxWeaponCatalog.Get(holsterIndex);
            if (retargeter.TryGetHolsterSocket(hSpec.stance, out Vector3 hPos, out Quaternion hRot))
            {
                holsterHolder.transform.SetPositionAndRotation(hPos, hRot);
            }
        }

        TickEffects(dt);
    }

    private void AnimateMechanicalParts(SandboxRetargeter retargeter, bool reloading, float reloadProgress)
    {
        // 1. Magazine synced directly to Rob Run's animated MagazineSubJoint during reload!
        if (magazine != null)
        {
            if (reloading && retargeter.TryGetMagazineInWeaponSpace(out Vector3 magPos, out Quaternion magRot))
            {
                if (!magReloadTracked)
                {
                    magReloadTracked = true;
                    magStartInWeapon = magPos;
                    magStartRotInWeapon = magRot;
                }
                Vector3 deltaPos = magPos - magStartInWeapon;
                Quaternion deltaRot = magRot * Quaternion.Inverse(magStartRotInWeapon);
                magazine.localPosition = magazineRestPos + deltaPos;
                magazine.localRotation = deltaRot * magazineRestRot;
            }
            else
            {
                magReloadTracked = false;
                magazine.localPosition = magazineRestPos;
                magazine.localRotation = magazineRestRot;
            }
        }

        // 2. Shutter / Bolt slide kick on shot (and rack at end of reload)
        if (shutter != null)
        {
            float rack = reloading && reloadProgress > 0.72f && reloadProgress < 0.92f
                ? Mathf.Sin(((reloadProgress - 0.72f) / 0.20f) * Mathf.PI) * 0.055f : 0f;
            float slide = Mathf.Max(shutterKick * 0.055f, rack);
            shutter.localPosition = shutterRestPos + new Vector3(0f, 0f, -slide);
        }

        // 3. Charging handle rack at end of reload
        if (chargingHandle != null)
        {
            float pull = reloading && reloadProgress > 0.74f && reloadProgress < 0.94f
                ? Mathf.Sin(((reloadProgress - 0.74f) / 0.20f) * Mathf.PI) * 0.065f : 0f;
            chargingHandle.localPosition = chargingRestPos + new Vector3(0f, 0f, -pull);
        }

        // 4. Shotgun pump forestock after shot (Harris500, Ordr12)
        if (forestock != null)
        {
            float pump = pumpTimer > 0f ? Mathf.Sin((1f - pumpTimer) * Mathf.PI) * 0.11f : 0f;
            forestock.localPosition = forestockRestPos + new Vector3(0f, 0f, -pump);
        }

        // 5. Revolver cylinder & hammer (Lbr44)
        if (drum != null) drum.localRotation = Quaternion.Euler(0f, 0f, drumAngle);
        if (hammer != null) hammer.localRotation = hammerRestRot * Quaternion.Euler(-38f * hammerTimer, 0f, 0f);
    }

    public void ApplySupportGrip(SandboxRetargeter rig, float aimWeight, float weight)
    {
        if (activeModel == null || activeSpec == null || weight < .005f) return;
        if (stockLength < .1f)
            weight *= Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.35f, .9f, aimWeight));
        if (weight < .005f) return;
        Transform frame = leftHandNode != null && leftHandNode.parent != null ? leftHandNode.parent : holder.transform;
        Vector3 grip = Vector3.Lerp(activeSpec.LeftHandHipPosition, activeSpec.LeftHandAimPosition, aimWeight);
        if (stockLength > .1f) grip.y = Mathf.Min(grip.y, .014f);
        rig.SupportGrip(frame.TransformPoint(grip), holder.transform.position, holder.transform.forward, weight);
    }

    public void TriggerShot(Vector3[] hitPoints, bool[] hitBodies)
    {
        if (activeSpec == null) return;

        // Recoil impulse from prefab RecoilAnimationData
        float amp = Mathf.Clamp(activeSpec.recoilAmp * 1.4f + activeSpec.recoilPitch * 0.011f, 0.025f, 0.12f);
        recoilVel = Mathf.Min(1.95f, Mathf.Max(0f, recoilVel) + .55f + amp * 11f);
        recoilRoll = Random.Range(-1.1f, 1.1f) * Mathf.Clamp(activeSpec.recoilPitch * 0.45f, 0.6f, 2.2f);
        shutterKick = 1f;
        hammerTimer = 1f;
        if (activeSpec.id == "harris500" || activeSpec.id == "ordr12") pumpTimer = 1f;
        if (activeSpec.id == "lbr44") drumAngle += 60f;

        Vector3 start = muzzle != null ? muzzle.position : holder.transform.position + holder.transform.forward * 0.45f;

        if (muzzle != null) muzzleEffects.Emit(muzzle, activeSpec);

        // Eject brass shell casing (skip revolver drum)
        if (extractor != null && activeSpec.id != "lbr44")
        {
            ShellSlot sh = shells[shellCursor++ % ShellPoolSize];
            sh.Transform.position = extractor.position;
            sh.Transform.rotation = extractor.rotation;
            Vector3 ejectDir = holder.transform.right * Random.Range(1.4f, 2.5f)
                + Vector3.up * Random.Range(1.2f, 2.1f)
                - holder.transform.forward * Random.Range(0.2f, 0.7f);
            sh.Velocity = ejectDir;
            sh.Spin = new Vector3(Random.Range(-720f, 720f), Random.Range(-720f, 720f), Random.Range(-720f, 720f));
            sh.Until = Time.unscaledTime + 1.35f;
            sh.Transform.gameObject.SetActive(true);
        }

        // Multi-pellet bullet tracers + impacts
        if (hitPoints != null)
        {
            for (int i = 0; i < hitPoints.Length; i++)
            {
                TracerSlot tr = tracers[tracerCursor++ % TracerPoolSize];
                tr.Line.SetPosition(0, start);
                tr.Line.SetPosition(1, hitPoints[i]);
                tr.Line.enabled = true;
                tr.Until = Time.unscaledTime + 0.065f;

                bool isBody = hitBodies != null && i < hitBodies.Length && hitBodies[i];
                SpawnImpact(hitPoints[i], isBody);
            }
        }
    }

    private void SpawnImpact(Vector3 point, bool blood)
    {
        ImpactSlot slot = impacts[impactCursor++ % ImpactPoolSize];
        slot.Transform.position = point;
        slot.Transform.localScale = Vector3.one * (blood ? 0.14f : 0.09f);
        slot.Renderer.sharedMaterial = blood ? bloodMaterial : sparkMaterial;
        slot.Duration = blood ? 0.18f : 0.12f;
        slot.Until = Time.unscaledTime + slot.Duration;
        slot.Transform.gameObject.SetActive(true);
    }

    private void TickEffects(float dt)
    {
        float now = Time.unscaledTime;
        muzzleEffects.Update(now);

        for (int i = 0; i < TracerPoolSize; i++)
        {
            if (tracers[i].Line.enabled && now >= tracers[i].Until)
                tracers[i].Line.enabled = false;
        }

        for (int i = 0; i < ShellPoolSize; i++)
        {
            ShellSlot sh = shells[i];
            if (!sh.Transform.gameObject.activeSelf) continue;
            if (now >= sh.Until)
            {
                sh.Transform.gameObject.SetActive(false);
                continue;
            }
            sh.Velocity.y -= 9.81f * dt;
            Vector3 p = sh.Transform.position + sh.Velocity * dt;
            if (p.y < 0.015f)
            {
                p.y = 0.015f;
                sh.Velocity.y = -sh.Velocity.y * 0.35f;
                sh.Velocity.x *= 0.65f;
                sh.Velocity.z *= 0.65f;
                sh.Spin *= 0.5f;
            }
            sh.Transform.position = p;
            sh.Transform.Rotate(sh.Spin * dt, Space.Self);
        }

        for (int i = 0; i < ImpactPoolSize; i++)
        {
            ImpactSlot imp = impacts[i];
            if (!imp.Transform.gameObject.activeSelf) continue;
            float remain = imp.Until - now;
            if (remain <= 0f)
            {
                imp.Transform.gameObject.SetActive(false);
                continue;
            }
            float t = remain / imp.Duration;
            imp.Transform.localScale = Vector3.one * (0.04f + 0.13f * t);
        }
    }

    public void Dispose()
    {
        ClearActive();
        if (holsterModel != null) Object.Destroy(holsterModel);
        foreach (Material m in materialCache.Values) if (m != null) Object.Destroy(m);
        materialCache.Clear();
        Object.Destroy(tracerMaterial);
        muzzleEffects.Dispose();
        Object.Destroy(shellMaterial);
        Object.Destroy(sparkMaterial);
        Object.Destroy(bloodMaterial);
    }
}
