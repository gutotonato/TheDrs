using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;

internal struct SandboxAnimState
{
    public Vector3 LocalVelocity;
    public int Stance;            // 0 = Unarmed, 1 = Pistol, 2 = Rifle
    public float AimWeight;       // 0 = Hip, 1 = Aiming
    public float CrouchWeight;    // 0 = Stand, 1 = Crouch
    public float SprintWeight;    // 0..1
    public bool Grounded;
    public float VerticalVel;
    public float LandTimer;

    // Upper-body action overlay
    public bool Reloading;
    public string ReloadClip;
    public float ReloadNormalized; // 0..1
    public bool Swapping;
    public int SwapStance;
    public float SwapNormalized;   // 0..1
    public bool Meleeing;
    public int MeleeCombo;
    public float MeleeElapsed;
}

internal sealed class SandboxAnimGraph
{
    private const string AnimRoot = "TheDrs/Anims/";
    private static readonly string[] Dirs = { "F", "FR", "R", "BR", "B", "BL", "L", "FL" };

    // Slot layout inside Unarmed (30 clips)
    private const int U_Idle = 0;
    private const int U_Walk0 = 1;       // 1..8
    private const int U_Jog0 = 9;        // 9..16
    private const int U_Sprint = 17;
    private const int U_CrouchIdle = 18;
    private const int U_CrouchWalk0 = 19;// 19..26
    private const int U_Jump = 27;
    private const int U_Fall = 28;
    private const int U_Land = 29;
    private const int U_Count = 30;

    // Slot layout inside Pistol & Rifle (56 clips each)
    private const int A_Idle = 0;
    private const int A_Walk0 = 1;           // 1..8
    private const int A_Jog0 = 9;            // 9..16
    private const int A_Sprint = 17;
    private const int A_IdleAim = 18;
    private const int A_WalkAim0 = 19;       // 19..26
    private const int A_JogAim0 = 27;        // 27..34
    private const int A_CrouchIdle = 35;
    private const int A_CrouchWalk0 = 36;    // 36..43
    private const int A_CrouchIdleAim = 44;
    private const int A_CrouchWalkAim0 = 45; // 45..52
    private const int A_Jump = 53;
    private const int A_Fall = 54;
    private const int A_Land = 55;
    private const int A_Count = 56;

    private static readonly Dictionary<string, AnimationClip> ClipCache = new Dictionary<string, AnimationClip>();

    private static AnimationClip LoadClip(string relPath)
    {
        if (ClipCache.TryGetValue(relPath, out AnimationClip cached)) return cached;
        AnimationClip clip = Resources.Load<AnimationClip>(AnimRoot + relPath);
        ClipCache[relPath] = clip;
        return clip;
    }

    private sealed class StanceBank
    {
        public AnimationMixerPlayable Mixer;
        public AnimationClip[] Clips;
        public AnimationClipPlayable[] Playables;
        public bool HasAim;
        public float Weight;
    }

    private readonly PlayableGraph graph;
    private readonly AnimationLayerMixerPlayable layers;
    private readonly AnimationMixerPlayable stanceMixer;
    private readonly StanceBank[] stances = new StanceBank[3];
    private readonly AvatarMask upperBodyMask;

    // Upper-body action mixer
    private readonly AnimationMixerPlayable aimMixer;
    private readonly AnimationMixerPlayable actionMixer;
    private readonly Dictionary<string, int> actionSlotByKey = new Dictionary<string, int>();
    private readonly List<AnimationClip> actionClips = new List<AnimationClip>();
    private readonly List<AnimationClipPlayable> actionPlayables = new List<AnimationClipPlayable>();

    private float idleTime;
    private Vector2 gaitVelocity;
    private float gaitPhase;
    private float airTime;
    private float actionLayerWeight;
    private int currentActionSlot = -1;

    public SandboxAnimGraph(Animator animator, Transform driverTransform)
    {
        graph = PlayableGraph.Create("TheDrs Prototype Locomotion");
        graph.SetTimeUpdateMode(DirectorUpdateMode.Manual);

        stanceMixer = AnimationMixerPlayable.Create(graph, 3);
        stances[0] = BuildUnarmedBank();
        stances[1] = BuildArmedBank("Pistol");
        stances[2] = BuildArmedBank("Rifle");
        for (int i = 0; i < 3; i++) graph.Connect(stances[i].Mixer, 0, stanceMixer, i);
        stances[0].Weight = 1f;
        stanceMixer.SetInputWeight(0, 1f);

        // Build upper-body action clips (swaps, melees, all 17 weapon reloads)
        List<string> actionPaths = new List<string>
        {
            "Unarmed/Swap", "Pistol/Swap", "Rifle/Swap",
            "Unarmed/Punch1", "Unarmed/Punch1_Finish", "Unarmed/Punch2", "Unarmed/Punch2_Finish",
            "Pistol/Melee", "Pistol/Melee_Finish", "Rifle/Melee", "Rifle/Melee_Finish",
            "Reload/Man_Dp9_Reload", "Reload/Man_Cb45_Reload", "Reload/Man_Vulture50_Reload",
            "Reload/Magnum_Reload", "Reload/Man_Mc10_Reload", "Reload/Man_Jp7_Reload",
            "Reload/Man_ApScalar_Reload", "Reload/P90_Reload", "Reload/Man_Rc556_Reload",
            "Reload/Man_Kl545_Reload", "Reload/Man_StarH_Reload", "Reload/Man_Drm14_Reload",
            "Reload/Man_Harris500_Reload_Precast", "Reload/Man_Harris500_Reload_Cast", "Reload/Man_Harris500_Reload_Postcast",
            "Reload/Man_SPAS_Reload_Precast", "Reload/Man_SPAS_Reload_Cast", "Reload/Man_SPAS_Reload_Postcast",
            "Reload/Man_Tag12K_Reload", "Reload/Man_Lmg_Reload", "Reload/SrReaper_Reload",
        };

        actionMixer = AnimationMixerPlayable.Create(graph, actionPaths.Count);
        for (int i = 0; i < actionPaths.Count; i++)
        {
            AnimationClip c = LoadClip(actionPaths[i]);
            actionSlotByKey[actionPaths[i]] = i;
            actionClips.Add(c);
            AnimationClipPlayable p = c != null ? AnimationClipPlayable.Create(graph, c) : default;
            if (c != null)
            {
                p.SetSpeed(0d);
                graph.Connect(p, 0, actionMixer, i);
            }
            actionPlayables.Add(p);
        }

        // Playable masks use paths relative to the Animator, just like the imported clip bindings.
        // AddTransformPath would include the sandbox object and driver names in those paths.
        upperBodyMask = new AvatarMask();
        Transform[] bones = driverTransform.GetComponentsInChildren<Transform>(true);
        upperBodyMask.transformCount = bones.Length;
        var paths = new Dictionary<Transform, string>(bones.Length) { [driverTransform] = "" };
        const string upperSpinePath = "mainRigBody/M_spine_1_jnt/M_spine_2_jnt";
        for (int i = 0; i < bones.Length; i++)
        {
            Transform bone = bones[i];
            string path = "";
            if (bone != driverTransform)
            {
                string parentPath = paths[bone.parent];
                path = parentPath.Length == 0 ? bone.name : parentPath + "/" + bone.name;
                paths.Add(bone, path);
            }
            upperBodyMask.SetTransformPath(i, path);
            upperBodyMask.SetTransformActive(i, path == upperSpinePath || path.StartsWith(upperSpinePath + "/"));
        }

        // Airborne and sprint clips animate the legs independently of the firing pose.
        aimMixer = AnimationMixerPlayable.Create(graph, 2);
        for (int i = 0; i < 2; i++)
        {
            AnimationClip clip = stances[i + 1].Clips[A_IdleAim];
            if (clip == null) continue;
            var aim = AnimationClipPlayable.Create(graph, clip);
            aim.SetSpeed(0d);
            graph.Connect(aim, 0, aimMixer, i);
        }
        layers = AnimationLayerMixerPlayable.Create(graph, 3);
        graph.Connect(stanceMixer, 0, layers, 0);
        graph.Connect(aimMixer, 0, layers, 1);
        graph.Connect(actionMixer, 0, layers, 2);
        layers.SetInputWeight(0, 1f);
        layers.SetInputWeight(1, 0f);
        layers.SetInputWeight(2, 0f);
        layers.SetLayerMaskFromAvatarMask(1, upperBodyMask);
        layers.SetLayerMaskFromAvatarMask(2, upperBodyMask);

        var output = AnimationPlayableOutput.Create(graph, "Humanoide", animator);
        output.SetSourcePlayable(layers);
        graph.Play();
        graph.Evaluate(0f);
    }

    private StanceBank BuildUnarmedBank()
    {
        var bank = new StanceBank
        {
            Mixer = AnimationMixerPlayable.Create(graph, U_Count),
            Clips = new AnimationClip[U_Count],
            Playables = new AnimationClipPlayable[U_Count],
            HasAim = false
        };
        BindSlot(bank, U_Idle, "Unarmed/Idle");
        BindSlot(bank, U_Sprint, "Unarmed/Sprint");
        BindSlot(bank, U_CrouchIdle, "Unarmed/Crouch_Idle");
        BindSlot(bank, U_Jump, "Unarmed/Jump");
        BindSlot(bank, U_Fall, "Unarmed/Fall");
        BindSlot(bank, U_Land, "Unarmed/Land");
        for (int i = 0; i < 8; i++)
        {
            BindSlot(bank, U_Walk0 + i, "Unarmed/Walk_" + Dirs[i]);
            BindSlot(bank, U_Jog0 + i, "Unarmed/Jog_" + Dirs[i]);
            BindSlot(bank, U_CrouchWalk0 + i, "Unarmed/Crouch_Walk_" + Dirs[i]);
        }
        return bank;
    }

    private StanceBank BuildArmedBank(string prefix)
    {
        var bank = new StanceBank
        {
            Mixer = AnimationMixerPlayable.Create(graph, A_Count),
            Clips = new AnimationClip[A_Count],
            Playables = new AnimationClipPlayable[A_Count],
            HasAim = true
        };
        BindSlot(bank, A_Idle, prefix + "/Idle");
        BindSlot(bank, A_Sprint, prefix + "/Sprint");
        BindSlot(bank, A_IdleAim, prefix + "/Idle_Aim");
        BindSlot(bank, A_CrouchIdle, prefix + "/Crouch_Idle");
        BindSlot(bank, A_CrouchIdleAim, prefix + "/Crouch_Idle_Aim");
        BindSlot(bank, A_Jump, prefix + "/Jump");
        BindSlot(bank, A_Fall, prefix + "/Fall");
        BindSlot(bank, A_Land, prefix + "/Land");
        for (int i = 0; i < 8; i++)
        {
            BindSlot(bank, A_Walk0 + i, prefix + "/Walk_" + Dirs[i]);
            BindSlot(bank, A_Jog0 + i, prefix + "/Jog_" + Dirs[i]);
            BindSlot(bank, A_WalkAim0 + i, prefix + "/Walk_Aim_" + Dirs[i]);
            BindSlot(bank, A_JogAim0 + i, prefix + "/Jog_Aim_" + Dirs[i]);
            BindSlot(bank, A_CrouchWalk0 + i, prefix + "/Crouch_Walk_" + Dirs[i]);
            BindSlot(bank, A_CrouchWalkAim0 + i, prefix + "/Crouch_Walk_Aim_" + Dirs[i]);
        }
        return bank;
    }

    private void BindSlot(StanceBank bank, int slot, string path)
    {
        AnimationClip clip = LoadClip(path);
        bank.Clips[slot] = clip;
        if (clip == null) return;
        AnimationClipPlayable p = AnimationClipPlayable.Create(graph, clip);
        p.SetSpeed(0d);
        p.SetApplyFootIK(true);
        graph.Connect(p, 0, bank.Mixer, slot);
        bank.Playables[slot] = p;
    }

    public float GetMeleeDuration(int stance, int combo)
    {
        GetMeleeKeys(stance, combo, out string a, out string b);
        float la = GetClipLength(a, 0.35f);
        float lb = GetClipLength(b, 0.25f);
        return la + lb;
    }

    private float GetClipLength(string key, float fallback)
    {
        if (actionSlotByKey.TryGetValue(key, out int slot) && actionClips[slot] != null)
            return Mathf.Max(0.05f, actionClips[slot].length);
        return fallback;
    }

    private static void GetMeleeKeys(int stance, int combo, out string strike, out string finish)
    {
        if (stance == 1)
        {
            strike = "Pistol/Melee";
            finish = "Pistol/Melee_Finish";
        }
        else if (stance == 2)
        {
            strike = "Rifle/Melee";
            finish = "Rifle/Melee_Finish";
        }
        else if ((combo & 1) == 0)
        {
            strike = "Unarmed/Punch1";
            finish = "Unarmed/Punch1_Finish";
        }
        else
        {
            strike = "Unarmed/Punch2";
            finish = "Unarmed/Punch2_Finish";
        }
    }

    public void Evaluate(in SandboxAnimState state, float dt)
    {
        int targetStance = Mathf.Clamp(state.Stance, 0, 2);

        // Smooth stance crossfade (fast enough to feel crisp, smooth enough to never pop)
        float stanceSum = 0f;
        for (int i = 0; i < 3; i++)
        {
            float targetW = i == targetStance ? 1f : 0f;
            stances[i].Weight = Mathf.MoveTowards(stances[i].Weight, targetW, dt * 8.5f);
            stanceSum += stances[i].Weight;
        }
        if (stanceSum < 0.001f) { stances[targetStance].Weight = 1f; stanceSum = 1f; }
        for (int i = 0; i < 3; i++)
        {
            float w = stances[i].Weight / stanceSum;
            stanceMixer.SetInputWeight(i, w);
        }

        // Advance shared locomotion phase
        Vector2 desired = new Vector2(state.LocalVelocity.x, state.LocalVelocity.z);
        gaitVelocity = Vector2.Lerp(gaitVelocity, desired, 1f - Mathf.Exp(-23f * dt));
        float flatSpeed = gaitVelocity.magnitude;
        float walkSpd = 1.65f;
        float jogSpd = 3.35f;
        float crouchSpd = 1.35f;
        // Only use the straight sprint clip when the actual travel agrees with
        // the pelvis. Strafe and diagonal clips share the same footfall phase.
        float alignment = desired.y / Mathf.Max(.01f, desired.magnitude);
        float forward = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.72f, .99f, alignment));

        float effWalk = Mathf.Lerp(walkSpd, crouchSpd, state.CrouchWeight);
        float loco = Mathf.Clamp01(flatSpeed / (effWalk * 0.78f));
        float jog = Mathf.InverseLerp(walkSpd * 0.95f, jogSpd, flatSpeed) * (1f - state.CrouchWeight);
        float sprintW = forward * state.SprintWeight * (1f - state.CrouchWeight) * Mathf.InverseLerp(jogSpd * 0.8f, jogSpd + 0.8f, flatSpeed);

        float stride = Mathf.Lerp(1.52f, 2.35f, jog);
        stride = Mathf.Lerp(stride, 1.28f, state.CrouchWeight);
        stride = Mathf.Lerp(stride, 2.95f, sprintW);
        idleTime += dt;
        gaitPhase = Mathf.Repeat(gaitPhase + flatSpeed * dt / Mathf.Max(0.45f, stride), 1f);

        if (!state.Grounded) airTime += dt;
        else airTime = 0f;

        float angle = Mathf.Repeat(Mathf.Atan2(gaitVelocity.x, gaitVelocity.y) * Mathf.Rad2Deg, 360f) / 45f;
        int dir0 = Mathf.FloorToInt(angle) % 8;
        int dir1 = (dir0 + 1) % 8;
        float dirSplit = angle - Mathf.Floor(angle);

        for (int s = 0; s < 3; s++)
        {
            if (stances[s].Weight <= 0.001f) continue;
            UpdateStanceBank(stances[s], state, loco, jog, sprintW, dir0, dir1, dirSplit);
        }

        float overrideWeight = Mathf.Max(state.SprintWeight,
            state.Grounded ? Mathf.Clamp01(state.LandTimer / .18f) : 1f);
        aimMixer.SetInputWeight(0, targetStance == 1 ? 1f : 0f);
        aimMixer.SetInputWeight(1, targetStance == 2 ? 1f : 0f);
        bool armed = targetStance > 0 && stances[targetStance].Clips[A_IdleAim] != null;
        layers.SetInputWeight(1, armed ? overrideWeight * state.AimWeight : 0f);
        UpdateUpperBodyAction(state, dt);
        graph.Evaluate(dt);
    }

    private void UpdateStanceBank(
        StanceBank bank, in SandboxAnimState state,
        float loco, float jog, float sprintW, int dir0, int dir1, float dirSplit)
    {
        int count = bank.Clips.Length;
        for (int i = 0; i < count; i++) bank.Mixer.SetInputWeight(i, 0f);

        // Airborne override (Jump -> Fall -> Land)
        float airWeight = !state.Grounded ? Mathf.SmoothStep(0f, 1f, airTime / .09f) : Mathf.SmoothStep(0f, 1f, state.LandTimer / .18f);
        float groundWeight = 1f - airWeight;

        int jumpSlot = bank.HasAim ? A_Jump : U_Jump;
        int fallSlot = bank.HasAim ? A_Fall : U_Fall;
        int landSlot = bank.HasAim ? A_Land : U_Land;

        if (airWeight > 0.001f)
        {
            if (!state.Grounded)
            {
                float jumpLen = bank.Clips[jumpSlot] != null ? bank.Clips[jumpSlot].length : 0.35f;
                float jumpBlend = state.VerticalVel > 0.5f ? Mathf.Clamp01(1f - airTime / Mathf.Max(0.15f, jumpLen)) : 0f;
                SetSlot(bank, jumpSlot, airWeight * jumpBlend, Mathf.Min(airTime, jumpLen));
                SetSlot(bank, fallSlot, airWeight * (1f - jumpBlend), RepeatTime(bank.Clips[fallSlot], airTime));
            }
            else
            {
                float landLen = bank.Clips[landSlot] != null ? bank.Clips[landSlot].length : 0.25f;
                float lt = (1f - Mathf.Clamp01(state.LandTimer / 0.18f)) * landLen;
                SetSlot(bank, landSlot, airWeight, lt);
            }
        }

        if (groundWeight <= 0.001f) return;

        float crouchW = Mathf.Clamp01(state.CrouchWeight);
        float standW = 1f - crouchW;
        float aimW = bank.HasAim ? Mathf.Clamp01(state.AimWeight) * (1f - sprintW) : 0f;
        float hipW = 1f - aimW;

        float idleW = 1f - loco;
        float dirMove = loco * (1f - sprintW);
        float walkW = dirMove * (1f - jog);
        float jogW = dirMove * jog;

        // Standing Hip
        float sh = groundWeight * standW * hipW;
        if (sh > 0.001f)
        {
            SetSlot(bank, A_Idle, sh * idleW, RepeatTime(bank.Clips[A_Idle], idleTime));
            AddDirectional(bank, A_Walk0, sh * walkW, dir0, dir1, dirSplit);
            AddDirectional(bank, A_Jog0, sh * jogW, dir0, dir1, dirSplit);
            SetSlot(bank, A_Sprint, sh * loco * sprintW, PhaseTime(bank.Clips[A_Sprint], gaitPhase));
        }

        // Standing Aiming (Pistol & Rifle)
        if (bank.HasAim)
        {
            float sa = groundWeight * standW * aimW;
            if (sa > 0.001f)
            {
                SetSlot(bank, A_IdleAim, sa * idleW, RepeatTime(bank.Clips[A_IdleAim], idleTime));
                AddDirectional(bank, A_WalkAim0, sa * walkW, dir0, dir1, dirSplit);
                AddDirectional(bank, A_JogAim0, sa * jogW, dir0, dir1, dirSplit);
            }
        }

        // Crouching Hip
        int cIdle = bank.HasAim ? A_CrouchIdle : U_CrouchIdle;
        int cWalk0 = bank.HasAim ? A_CrouchWalk0 : U_CrouchWalk0;
        float ch = groundWeight * crouchW * hipW;
        if (ch > 0.001f)
        {
            SetSlot(bank, cIdle, ch * idleW, RepeatTime(bank.Clips[cIdle], idleTime));
            AddDirectional(bank, cWalk0, ch * loco, dir0, dir1, dirSplit);
        }

        // Crouching Aiming (Pistol & Rifle)
        if (bank.HasAim)
        {
            float ca = groundWeight * crouchW * aimW;
            if (ca > 0.001f)
            {
                SetSlot(bank, A_CrouchIdleAim, ca * idleW, RepeatTime(bank.Clips[A_CrouchIdleAim], idleTime));
                AddDirectional(bank, A_CrouchWalkAim0, ca * loco, dir0, dir1, dirSplit);
            }
        }
    }

    private void AddDirectional(StanceBank bank, int baseSlot, float weight, int dir0, int dir1, float split)
    {
        if (weight <= 0.001f) return;
        SetSlot(bank, baseSlot + dir0, weight * (1f - split), PhaseTime(bank.Clips[baseSlot + dir0], gaitPhase));
        SetSlot(bank, baseSlot + dir1, weight * split, PhaseTime(bank.Clips[baseSlot + dir1], gaitPhase));
    }

    private static void SetSlot(StanceBank bank, int slot, float weight, float time)
    {
        if (weight <= 0.0005f || bank.Clips[slot] == null) return;
        bank.Playables[slot].SetTime(time);
        bank.Mixer.SetInputWeight(slot, bank.Mixer.GetInputWeight(slot) + weight);
    }

    private void UpdateUpperBodyAction(in SandboxAnimState state, float dt)
    {
        int targetSlot = -1;
        float clipTime = 0f;

        if (state.Meleeing)
        {
            GetMeleeKeys(state.Stance, state.MeleeCombo, out string strike, out string finish);
            float strikeLen = GetClipLength(strike, 0.35f);
            string key = state.MeleeElapsed < strikeLen ? strike : finish;
            if (actionSlotByKey.TryGetValue(key, out int slot))
            {
                targetSlot = slot;
                clipTime = state.MeleeElapsed < strikeLen ? state.MeleeElapsed : state.MeleeElapsed - strikeLen;
            }
        }
        else if (state.Swapping)
        {
            string key = state.SwapStance == 1 ? "Pistol/Swap" : state.SwapStance == 2 ? "Rifle/Swap" : "Unarmed/Swap";
            if (actionSlotByKey.TryGetValue(key, out int slot) && actionClips[slot] != null)
            {
                targetSlot = slot;
                clipTime = Mathf.Clamp01(state.SwapNormalized) * actionClips[slot].length;
            }
        }
        else if (state.Reloading && !string.IsNullOrEmpty(state.ReloadClip))
        {
            string key = ResolveReloadKey(state.ReloadClip, state.ReloadNormalized, out float subNorm);
            if (actionSlotByKey.TryGetValue(key, out int slot) && actionClips[slot] != null)
            {
                targetSlot = slot;
                clipTime = Mathf.Clamp01(subNorm) * actionClips[slot].length;
            }
        }

        bool active = targetSlot >= 0;
        float blendSpeed = active ? 16f : 11f;
        actionLayerWeight = Mathf.MoveTowards(actionLayerWeight, active ? 1f : 0f, dt * blendSpeed);

        if (active)
        {
            currentActionSlot = targetSlot;
            actionPlayables[targetSlot].SetTime(clipTime);
        }

        if (currentActionSlot >= 0 && actionLayerWeight > 0.001f)
        {
            for (int i = 0; i < actionClips.Count; i++)
                actionMixer.SetInputWeight(i, i == currentActionSlot ? 1f : 0f);
        }
        layers.SetInputWeight(2, actionLayerWeight);
    }

    private string ResolveReloadKey(string baseName, float norm, out float subNorm)
    {
        // Shotguns Harris500 & Ordr12 (SPAS) have authentic 3-phase Precast -> Cast (shell insert) -> Postcast clips!
        if (baseName == "Man_Harris500_Reload" || baseName == "Man_SPAS_Reload")
        {
            if (norm < 0.22f)
            {
                subNorm = norm / 0.22f;
                return "Reload/" + baseName + "_Precast";
            }
            if (norm < 0.78f)
            {
                // Loop 2 shell insertions cleanly inside middle window
                float mid = (norm - 0.22f) / 0.56f;
                subNorm = Mathf.Repeat(mid * 2f, 1f);
                return "Reload/" + baseName + "_Cast";
            }
            subNorm = (norm - 0.78f) / 0.22f;
            return "Reload/" + baseName + "_Postcast";
        }
        subNorm = norm;
        string direct = "Reload/" + baseName;
        return actionSlotByKey.ContainsKey(direct) ? direct : "Reload/Man_Rc556_Reload";
    }

    private static float RepeatTime(AnimationClip clip, float t)
    {
        if (clip == null) return 0f;
        return Mathf.Repeat(t, Mathf.Max(0.05f, clip.length));
    }

    private static float PhaseTime(AnimationClip clip, float phase)
    {
        if (clip == null) return 0f;
        return phase * clip.length;
    }

    public void Dispose()
    {
        if (graph.IsValid()) graph.Destroy();
        if (upperBodyMask != null) Object.Destroy(upperBodyMask);
    }
}
