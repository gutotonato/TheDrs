using System;
using UnityEngine;

[Serializable]
internal sealed class WeaponMaterialSlot
{
    public string baseMap;
    public string normalMap;
    public string msaMap;
    public bool glass;
}

[Serializable]
internal sealed class WeaponRendererBinding
{
    public string path;
    public WeaponMaterialSlot[] materials;
}

[Serializable]
internal sealed class WeaponSpec
{
    public string folder;
    public string id;
    public string label;
    public string category;
    public int stance; // 0 = Unarmed, 1 = Pistol, 2 = Rifle
    public bool automatic;
    public int magazineSize;
    public int reserveSize;
    public float rpm;
    public int damage;
    public float headshotMultiplier;
    public int pellets;
    public float hipSpread;
    public float aimSpread;
    public float range;
    public string reloadClip;
    public float reloadSeconds;
    public float recoilPitch;
    public float recoilYaw;
    public float recoilAmp;
    public float recoilForce;
    public float recoilGive;
    public float fovAim;
    public string muzzlePath;
    public string extractorPath;
    public string magazinePath;
    public string leftHandPath;
    public float[] leftHandHipPos;
    public float[] leftHandHipRot;
    public float[] leftHandAimPos;
    public float[] leftHandAimRot;
    public string[] animBonePaths;
    public WeaponRendererBinding[] renderers;

    public float ShotInterval => rpm > 1f ? 60f / rpm : 0.25f;

    public Vector3 LeftHandHipPosition => ToVec3(leftHandHipPos);
    public Quaternion LeftHandHipRotation => Quaternion.Euler(ToVec3(leftHandHipRot));
    public Vector3 LeftHandAimPosition => ToVec3(leftHandAimPos);
    public Quaternion LeftHandAimRotation => Quaternion.Euler(ToVec3(leftHandAimRot));

    private static Vector3 ToVec3(float[] a)
    {
        return a != null && a.Length >= 3 ? new Vector3(a[0], a[1], a[2]) : Vector3.zero;
    }
}

[Serializable]
internal sealed class WeaponCatalogData
{
    public WeaponSpec[] weapons;
}

internal static class SandboxWeaponCatalog
{
    private static WeaponSpec[] entries;

    // Index 0 = Unarmed ("Mãos livres"), Indices 1..17 = all 17 prototype weapons
    public static WeaponSpec[] All
    {
        get
        {
            if (entries != null) return entries;
            var unarmed = new WeaponSpec
            {
                folder = "",
                id = "unarmed",
                label = "Mãos livres",
                category = "Corpo a corpo",
                stance = 0,
                automatic = false,
                magazineSize = 0,
                reserveSize = 0,
                rpm = 120f,
                damage = 38,
                headshotMultiplier = 1.25f,
                pellets = 1,
                range = 2.2f,
                fovAim = 54f,
                reloadSeconds = 0f,
            };

            TextAsset json = Resources.Load<TextAsset>("TheDrs/Weapons/Catalog");
            if (json == null)
            {
                entries = new[] { unarmed };
                return entries;
            }

            WeaponCatalogData parsed = JsonUtility.FromJson<WeaponCatalogData>(json.text);
            int count = parsed?.weapons?.Length ?? 0;
            entries = new WeaponSpec[count + 1];
            entries[0] = unarmed;
            for (int i = 0; i < count; i++) entries[i + 1] = parsed.weapons[i];
            return entries;
        }
    }

    public static int Count => All.Length;

    public static WeaponSpec Get(int index)
    {
        WeaponSpec[] list = All;
        if (index < 0 || index >= list.Length) return list[0];
        return list[index];
    }
}

internal sealed class SandboxAudioBank : IDisposable
{
    public readonly AudioClip PistolShot;
    public readonly AudioClip HeavyPistolShot;
    public readonly AudioClip SmgShot;
    public readonly AudioClip RifleShot;
    public readonly AudioClip ShotgunShot;
    public readonly AudioClip SniperShot;
    public readonly AudioClip DryClick;
    public readonly AudioClip ReloadOut;
    public readonly AudioClip ReloadIn;
    public readonly AudioClip BoltRack;
    public readonly AudioClip SwapCloth;
    public readonly AudioClip MeleeWhoosh;
    public readonly AudioClip HitConfirm;
    public readonly AudioClip HeadshotConfirm;

    public SandboxAudioBank()
    {
        PistolShot = BuildGunshot("Shot_Pistol", 0.19f, 155f, 1900f, 18f, 0.85f);
        HeavyPistolShot = BuildGunshot("Shot_HeavyPistol", 0.28f, 92f, 1350f, 11f, 1.0f);
        SmgShot = BuildGunshot("Shot_SMG", 0.14f, 195f, 2400f, 24f, 0.72f);
        RifleShot = BuildGunshot("Shot_Rifle", 0.23f, 115f, 1750f, 14f, 0.92f);
        ShotgunShot = BuildGunshot("Shot_Shotgun", 0.36f, 68f, 980f, 8.5f, 1.0f);
        SniperShot = BuildGunshot("Shot_Sniper", 0.42f, 74f, 1450f, 7.5f, 1.0f);
        DryClick = BuildClick("DryClick", 0.045f, 2100f, 45f);
        ReloadOut = BuildMechanical("ReloadOut", 0.13f, 620f, 1350f);
        ReloadIn = BuildMechanical("ReloadIn", 0.14f, 480f, 1800f);
        BoltRack = BuildSlide("BoltRack", 0.18f, 1400f, 2900f);
        SwapCloth = BuildCloth("SwapCloth", 0.18f);
        MeleeWhoosh = BuildWhoosh("MeleeWhoosh", 0.20f);
        HitConfirm = BuildTick("HitConfirm", 0.055f, 1850f, 2400f);
        HeadshotConfirm = BuildTick("HeadshotConfirm", 0.11f, 2600f, 3900f);
    }

    public AudioClip ShotFor(WeaponSpec spec)
    {
        if (spec == null) return PistolShot;
        switch (spec.id)
        {
            case "vulture50":
            case "lbr44":
                return HeavyPistolShot;
            case "dp9":
                return PistolShot;
            case "mc10":
            case "cb45":
            case "jp7":
            case "apscalar":
            case "pdw90":
                return SmgShot;
            case "harris500":
            case "ordr12":
            case "tag12k":
                return ShotgunShot;
            case "srreaper":
            case "drm14":
                return SniperShot;
            default:
                return RifleShot;
        }
    }

    private static AudioClip BuildGunshot(string name, float duration, float punchHz, float crackHz, float decay, float gain)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = (uint)name.GetHashCode() ^ 0x9E3779B9u;
        float lp = 0f;
        float lpAlpha = Mathf.Clamp01(crackHz / (sr * 0.5f));
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)sr;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            lp += (white - lp) * lpAlpha;
            float attack = Mathf.Clamp01(t / 0.0022f);
            float env = attack * Mathf.Exp(-t * decay);
            float punchEnv = Mathf.Exp(-t * (decay * 1.45f));
            float freq = punchHz * Mathf.Exp(-t * 14f) + 38f;
            float body = Mathf.Sin(2f * Mathf.PI * freq * t) * punchEnv * 0.72f;
            float crack = (white * 0.55f + lp * 0.75f) * env;
            float tail = lp * Mathf.Exp(-t * (decay * 0.52f)) * 0.34f;
            data[i] = Mathf.Clamp((body + crack + tail) * gain, -0.96f, 0.96f);
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildClick(string name, float duration, float hz, float decay)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = 0x51A7F31u;
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)sr;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            float env = Mathf.Exp(-t * decay);
            data[i] = Mathf.Clamp((Mathf.Sin(2f * Mathf.PI * hz * t) * 0.6f + white * 0.35f) * env * 0.7f, -0.9f, 0.9f);
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildMechanical(string name, float duration, float hz1, float hz2)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = (uint)name.GetHashCode() ^ 0xA24B1u;
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)sr;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            float c1 = Mathf.Exp(-t * 36f) * Mathf.Sin(2f * Mathf.PI * hz1 * t);
            float t2 = Mathf.Max(0f, t - 0.045f);
            float c2 = (t > 0.045f ? Mathf.Exp(-t2 * 42f) : 0f) * (Mathf.Sin(2f * Mathf.PI * hz2 * t2) * 0.7f + white * 0.4f);
            data[i] = Mathf.Clamp((c1 * 0.5f + c2 * 0.6f) * 0.65f, -0.9f, 0.9f);
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildSlide(string name, float duration, float hz1, float hz2)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = 0x73B2D1u;
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)sr;
            float p = t / duration;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            float clack1 = Mathf.Exp(-Mathf.Abs(p - 0.25f) * 32f);
            float clack2 = Mathf.Exp(-Mathf.Abs(p - 0.78f) * 38f);
            float tone = Mathf.Sin(2f * Mathf.PI * Mathf.Lerp(hz1, hz2, p) * t);
            data[i] = Mathf.Clamp((clack1 * 0.55f + clack2 * 0.85f) * (tone * 0.45f + white * 0.55f) * 0.65f, -0.9f, 0.9f);
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildCloth(string name, float duration)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = 0x19C4A7u;
        float lp = 0f;
        for (int i = 0; i < n; i++)
        {
            float p = i / (float)n;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            lp += (white - lp) * 0.14f;
            float env = Mathf.Sin(p * Mathf.PI);
            data[i] = lp * env * 0.42f;
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildWhoosh(string name, float duration)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        uint seed = 0x84F1E2u;
        float lp = 0f;
        for (int i = 0; i < n; i++)
        {
            float p = i / (float)n;
            seed = seed * 1664525u + 1013904223u;
            float white = ((seed >> 9) / 4194304f) - 1f;
            float cutoff = Mathf.Lerp(0.06f, 0.32f, Mathf.Sin(p * Mathf.PI));
            lp += (white - lp) * cutoff;
            float env = Mathf.Pow(Mathf.Sin(p * Mathf.PI), 1.4f);
            data[i] = lp * env * 0.72f;
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip BuildTick(string name, float duration, float hz1, float hz2)
    {
        const int sr = 22050;
        int n = Mathf.RoundToInt(sr * duration);
        float[] data = new float[n];
        for (int i = 0; i < n; i++)
        {
            float t = i / (float)sr;
            float p = t / duration;
            float env = Mathf.Exp(-t * (duration < 0.08f ? 52f : 24f));
            float s = Mathf.Sin(2f * Mathf.PI * Mathf.Lerp(hz1, hz2, p) * t);
            data[i] = s * env * 0.58f;
        }
        return MakeClip(name, data, sr);
    }

    private static AudioClip MakeClip(string name, float[] data, int sr)
    {
        AudioClip clip = AudioClip.Create(name, data.Length, 1, sr, false);
        clip.SetData(data, 0);
        return clip;
    }

    public void Dispose()
    {
        AudioClip[] all =
        {
            PistolShot, HeavyPistolShot, SmgShot, RifleShot, ShotgunShot, SniperShot,
            DryClick, ReloadOut, ReloadIn, BoltRack, SwapCloth, MeleeWhoosh, HitConfirm, HeadshotConfirm
        };
        foreach (AudioClip c in all) if (c != null) UnityEngine.Object.Destroy(c);
    }
}
