using System;
using System.Collections;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
using UnityEngine.Networking;

[Serializable]
internal sealed class SandboxCombatant
{
    public string id;
    public int character, weapon, holster, hp, spawn, shots, swings, hits, hurt, dry, kills, deaths, damage, headshot, ammo, reserve;
    public int maxHp, shield, team, ammoRevision, motionRevision;
    public float x, y, z, yaw, pitch, range, reload, respawn, charge, cooldownE, cooldownF, speed, dodge, dodgeYaw;
    public bool aiming, crouching, automatic, marked, goat, drink, rapid, reflux, grounded;
    public string carId;
}

public sealed class SandboxCombat : MonoBehaviour
{
    [Serializable]
    private sealed class Command
    {
        public string id, ticket, round;
        public int sequence;
        public int character, weapon, holster, abilities;
        public float x, y, z, yaw, pitch, ox, oy, oz, dx, dy, dz;
        public float moveX, moveZ;
        public bool aiming, crouching, automatic, fire, melee, reload, jump, grounded, leave, switchTeam;
    }

    [Serializable]
    private sealed class Snapshot
    {
        public SandboxCombatant self;
        public SandboxCombatant[] others;
        public int online;
        public SandboxObjective objective;
        public SandboxAbilityObject[] objects;
    }

    private sealed class Peer
    {
        public HumanoidSandbox Avatar;
        public SandboxCombatant State;
        public int Revision;
        public int LastShots;
        public int LastSwings;
    }

    private readonly Dictionary<string, Peer> peers = new Dictionary<string, Peer>();
    private readonly List<string> missing = new List<string>();
    private readonly Command command = new Command();

    private HumanoidSandbox local;
    private SandboxCombatant self;
    private SandboxAudioBank audioBank;
    private AudioSource voice;
    private string endpoint;
    private string baseEndpoint;
    private string gameMode;
    private string mapId = "alpha";
    private SandboxMatchView matchView;
    private SandboxObjective objective;
    private int pendingAbilities;
    private bool pendingCarJump;
    private bool pendingSwitchTeam;
    private int lastCheckpoints;
    private string bannerText;
    private float bannerUntil;

    // Local weapon loadout & state (instant response!)
    private int[] mags;
    private int[] reserves;
    private int activeWeapon = 9;     // Start with RC-556 (index 9) ready!
    private int secondaryWeapon = 1;  // DP9 pistol holstered on hip (index 1)
    private int holsteredBackup = 9;  // Remember weapon when pressing H to holster
    private bool automatic = true;
    private bool arsenalOpen;

    // Timers & action state
    private float nextShotAt;
    private float reloadStartAt;
    private float reloadEndAt;
    private bool reloading;
    private bool playedMagOut, playedMagIn, playedBoltRack;

    private bool swapping;
    private float swapStartAt;
    private float swapDuration;
    private int swapFromWeapon;
    private int swapToWeapon;
    private bool swapSwitchedModel;

    private bool meleeing;
    private float meleeStartAt;
    private float meleeDuration;
    private int meleeCombo;

    // Dynamic spread & feedback
    private float bloom;
    private float hitUntil, hurtUntil, dryUntil, retryUntil;
    private int lastHitDamage;
    private bool lastHitHeadshot;
    private bool pendingFire, pendingMelee, pendingReload;
    private Vector3 pendingShotOrigin, pendingShotDir;
    private bool connected, loggedError;
    private int online;

    // HUD styles
    private GUIStyle hudLabel;
    private GUIStyle hudSmall;
    private GUIStyle hudBold;
    private GUIStyle hudCenter;
    private GUIStyle hudBtn;
    private GUIStyle hudBtnActive;
    private Vector2 arsenalScroll;

    private static readonly Color Ink = new Color32(16, 24, 34, 232);
    private static readonly Color InkSoft = new Color32(22, 33, 46, 210);
    private static readonly Color Mint = new Color32(126, 238, 198, 255);
    private static readonly Color Gold = new Color32(252, 206, 98, 255);
    private static readonly Color Crimson = new Color32(246, 74, 70, 255);
    private static readonly Color Paper = new Color32(238, 245, 252, 255);
    private static readonly Color Muted = new Color32(154, 174, 194, 255);

    float killUntil;
    internal float ShotSpread => bloom;
    static DrsPreferences Pref => DrsPreferences.Current;
    internal int ActiveWeaponIndex => activeWeapon;
    internal int HolsteredWeaponIndex => activeWeapon == 0 ? holsteredBackup : secondaryWeapon;
    internal WeaponSpec ActiveSpec => SandboxWeaponCatalog.Get(self != null && self.goat ? 0 : activeWeapon);
    internal bool IsDead => self != null && self.hp <= 0;
    internal bool IsArsenalOpen => arsenalOpen;
    internal bool IsReloading => reloading;
    internal bool IsSwapping => swapping;
    internal bool IsMeleeing => meleeing;
    internal bool DrivingCar => !string.IsNullOrEmpty(self?.carId);
    internal bool BlocksWeapons => DrivingCar || (self != null && (self.goat || self.drink || self.reflux || self.dodge > 0f));
    internal bool HasMap => matchView != null && matchView.HasMap;
    internal float MovementScale => self != null && objective != null ? self.speed : 1f;
    internal SandboxCombatant LocalState => self;
    internal bool IsAiming => !IsDead && !BlocksWeapons && !reloading && !swapping && !meleeing && !arsenalOpen
        && activeWeapon > 0 && Cursor.lockState == CursorLockMode.Locked && local.Key(DrsKey.Aim,Input.GetMouseButton(1),false);
    internal float ReloadNormalized => reloading && reloadEndAt > reloadStartAt
        ? Mathf.Clamp01((Time.unscaledTime - reloadStartAt) / (reloadEndAt - reloadStartAt)) : 0f;
    internal float SwapNormalized => swapping && swapDuration > 0.01f
        ? Mathf.Clamp01((Time.unscaledTime - swapStartAt) / swapDuration) : 0f;
    internal int SwapVisualStance
    {
        get
        {
            WeaponSpec to = SandboxWeaponCatalog.Get(swapToWeapon);
            if (to.stance > 0) return to.stance;
            WeaponSpec from = SandboxWeaponCatalog.Get(swapFromWeapon);
            return from.stance;
        }
    }
    internal int MeleeCombo => meleeCombo;
    internal float MeleeElapsed => meleeing ? Time.unscaledTime - meleeStartAt : 0f;
    internal float CurrentBloom => bloom;

    internal bool CustomMatch => !string.IsNullOrEmpty(command.ticket);

    internal void Initialize(HumanoidSandbox owner, string menuMode = null, string menuMap = null, int menuGun = 0,
        string ticket = null, string round = null)
    {
        local = owner;
        command.ticket = ticket;
        command.round = round;
        baseEndpoint = Uri.TryCreate(Application.absoluteURL, UriKind.Absolute, out Uri page)
            ? new Uri(page, "/pvp/tick").AbsoluteUri : "http://127.0.0.1:8767/pvp/tick";
        matchView = new SandboxMatchView(transform);
        string mode = "treino";
        string map = "alpha";
        if (page != null)
        {
            foreach (string param in page.Query.TrimStart('?').Split('&'))
            {
                if (param == "modo=escolta") mode = "escolta";
                else if (param == "modo=controle") mode = "controle";
                else if (param == "modo=treino") mode = "treino";
                else if (param == "mapa=alpha") map = "alpha";
                else if (param == "mapa=padrao") map = "padrao";
            }
        }
        SelectMode(menuMode ?? mode, menuMap ?? map);

        audioBank = new SandboxAudioBank();
        voice = gameObject.AddComponent<AudioSource>();
        voice.playOnAwake = false;
        voice.spatialBlend = 0f;

        int count = SandboxWeaponCatalog.Count;
        mags = new int[count];
        reserves = new int[count];
        RefillAllAmmo();

        // Clamp default loadout safely to available catalog
        activeWeapon = count > 9 ? 9 : (count > 1 ? 1 : 0);
        secondaryWeapon = count > 1 ? 1 : 0;
        if (menuGun > 0 && menuGun < count)
        {
            if (menuGun == secondaryWeapon) secondaryWeapon = activeWeapon;
            activeWeapon = menuGun;
        }
        holsteredBackup = activeWeapon;
        automatic = ActiveSpec.automatic;
        local.SyncWeapons(activeWeapon, HolsteredWeaponIndex);
        StartCoroutine(Poll());
    }

    internal void SelectMode(string mode, string nextMap = null)
    {
        string targetMap = string.IsNullOrEmpty(nextMap) ? mapId : nextMap;
        if (gameMode == mode && mapId == targetMap) return;
        if (self != null) StartCoroutine(LeaveMode(endpoint, self.id));
        gameMode = mode;
        mapId = targetMap;
        self = null;
        objective = null;
        connected = false;
        retryUntil = 0f;
        pendingAbilities = 0;
        pendingFire = pendingMelee = pendingReload = pendingCarJump = pendingSwitchTeam = false;
        reloading = swapping = meleeing = false;
        lastCheckpoints = 0;
        bannerUntil = 0f;
        foreach (Peer peer in peers.Values) Destroy(peer.Avatar.gameObject);
        peers.Clear();
        endpoint = baseEndpoint + "?modo=" + mode + (mode != "treino" ? "&mapa=" + mapId : "");
        matchView.Load(mode, mapId);
        var lighting = local.AimCamera.GetComponent<SandboxLighting>();
        bool useLighting = matchView.HasMap && mapId == "alpha";
        if (!lighting && useLighting) lighting = local.AimCamera.gameObject.AddComponent<SandboxLighting>();
        if (lighting) lighting.enabled = useLighting;
        local.SetWorldCollision(matchView.HasMap);
        if (mags != null) local.SyncWeapons(activeWeapon, HolsteredWeaponIndex);
    }

    internal bool TryGetPayloadCarry(Vector3 playerPos, float playerRadius, out Vector3 displacement)
    {
        if (matchView != null) return matchView.TryGetPayloadCarry(playerPos, playerRadius, out displacement);
        displacement = Vector3.zero;
        return false;
    }

    internal bool SampleWater(Vector3 playerPos, out float submergeDepth, out float surfaceY)
    {
        if (matchView != null) return matchView.SampleWater(playerPos, out submergeDepth, out surfaceY);
        submergeDepth = 0f;
        surfaceY = 0f;
        return false;
    }

    internal void TriggerWaterSplash(Vector3 pos, bool bigSplash)
    {
        matchView?.TriggerWaterSplash(pos, bigSplash);
    }

    internal void SyncCameraAtmosphere(Vector3 camPos)
    {
        matchView?.SyncCameraAtmosphere(camPos);
    }

    internal IEnumerator Disconnect()
    {
        StopAllCoroutines();
        enabled = false;
        if (!CustomMatch && self != null) yield return LeaveMode(endpoint,self.id);
    }

    private static IEnumerator LeaveMode(string endpoint, string id)
    {
        var leave = new Command { id = id, leave = true };
        using var request = new UnityWebRequest(endpoint, UnityWebRequest.kHttpVerbPOST);
        request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(leave)));
        request.downloadHandler = new DownloadHandlerBuffer();
        request.SetRequestHeader("Content-Type", "application/json");
        request.timeout = 2;
        yield return request.SendWebRequest();
    }

    internal bool TryGetCar(out Transform car) => matchView.TryGetEffect(self?.carId, out car);

    private void RefillAllAmmo()
    {
        WeaponSpec[] all = SandboxWeaponCatalog.All;
        for (int i = 0; i < all.Length; i++)
        {
            mags[i] = all[i].magazineSize;
            reserves[i] = all[i].reserveSize;
        }
    }

    private void Update()
    {
        if (local == null) return;
        float dt = Mathf.Min(Time.deltaTime, 0.05f);
        float now = Time.unscaledTime;
        matchView.Tick(dt);

        // Arsenal drawer toggle (Tab or B)
        if (local.Key(DrsKey.Arsenal,Input.GetKeyDown(KeyCode.Tab) || Input.GetKeyDown(KeyCode.B)))
        {
            arsenalOpen = !arsenalOpen;
            Cursor.lockState = arsenalOpen ? CursorLockMode.None : CursorLockMode.Locked;
        }

        // Weather / Time-of-day toggle (L)
        if (!arsenalOpen && HasMap && local.Key(DrsKey.Weather,Input.GetKeyDown(KeyCode.L)))
            matchView?.CycleWeather();

        // Decay dynamic bloom
        bloom = Mathf.MoveTowards(bloom, 0f, dt * 4.8f);

        if (!IsDead)
        {
            if (!arsenalOpen && (objective == null || (objective.winner < 0 && objective.interval <= 0f)))
            {
                if (local.Key(DrsKey.Q,Input.GetKeyDown(KeyCode.Q))) pendingAbilities |= 1;
                if (local.Key(DrsKey.E,Input.GetKeyDown(KeyCode.E))) pendingAbilities |= 2;
                if (local.Key(DrsKey.F,Input.GetKeyDown(KeyCode.F))) pendingAbilities |= 4;
            }
            TickSwap(now);
            TickReload(now);
            TickMelee(now);
            if(!local.SettingsOpen) HandleWeaponControls(now);
        }
        else
        {
            reloading = swapping = meleeing = false;
        }

        foreach (Peer peer in peers.Values)
            peer.Avatar.TickRemote(peer.State, dt);
    }

    private void HandleWeaponControls(float now)
    {
        if (objective != null && (objective.winner >= 0 || objective.interval > 0f)) return;
        if (BlocksWeapons)
        {
            if (DrivingCar)
            {
                pendingCarJump |= local.Key(DrsKey.Jump,Input.GetKeyDown(KeyCode.Space));
                pendingFire |= Cursor.lockState == CursorLockMode.Locked && local.Key(DrsKey.Fire,Input.GetMouseButtonDown(0));
            }
            else if (self.goat && (local.Key(DrsKey.Melee,Input.GetKeyDown(KeyCode.V)) ||
                (Cursor.lockState == CursorLockMode.Locked && local.Key(DrsKey.Fire,Input.GetMouseButtonDown(0)))))
            {
                TryMelee(now);
            }
            return;
        }

        // G swaps the active and secondary weapons.
        if (local.Key(DrsKey.Swap,Input.GetKeyDown(KeyCode.G)))
        {
            if (activeWeapon == 0)
            {
                BeginSwap(holsteredBackup > 0 ? holsteredBackup : 1);
            }
            else if (secondaryWeapon > 0 && secondaryWeapon != activeWeapon)
            {
                int next = secondaryWeapon;
                secondaryWeapon = activeWeapon;
                BeginSwap(next);
            }
            else
            {
                CycleArsenal(+1);
            }
        }

        // Holster / Unholster ("guardar / sacar arma": H or X)
        if (local.Key(DrsKey.Store,Input.GetKeyDown(KeyCode.H) || Input.GetKeyDown(KeyCode.X)))
        {
            ToggleHolster();
        }

        // Cycle all 17 weapons smoothly (Mouse Wheel or [ / ])
        if (!arsenalOpen)
        {
            float scroll = Input.mouseScrollDelta.y;
            if (local.Key(DrsKey.Next,scroll > 0.1f || Input.GetKeyDown(KeyCode.RightBracket))) CycleArsenal(+1);
            else if (local.Key(DrsKey.Previous,scroll < -0.1f || Input.GetKeyDown(KeyCode.LeftBracket))) CycleArsenal(-1);
        }

        if (local.Key(DrsKey.Mode,Input.GetKeyDown(KeyCode.M)) && activeWeapon > 0 && ActiveSpec.automatic)
        {
            automatic = !automatic;
            Play(audioBank.DryClick, 0.42f);
        }

        // Reload (R)
        if (local.Key(DrsKey.Reload,Input.GetKeyDown(KeyCode.R)) && activeWeapon > 0)
        {
            TryStartReload(now);
        }

        // Melee (V)
        if (local.Key(DrsKey.Melee,Input.GetKeyDown(KeyCode.V)))
        {
            TryMelee(now);
        }

        // Fire / Unarmed punch (Left Click when cursor is locked)
        if (!arsenalOpen && Cursor.lockState == CursorLockMode.Locked)
        {
            bool pressed = local.Key(DrsKey.Fire,Input.GetMouseButtonDown(0));
            bool held = local.Key(DrsKey.Fire,Input.GetMouseButton(0),false);

            if (activeWeapon == 0)
            {
                if (pressed) TryMelee(now);
            }
            else if (pressed || (held && automatic && ActiveSpec.automatic))
            {
                TryFire(now, pressed);
            }
        }
    }

    internal void ToggleHolster()
    {
        if (activeWeapon > 0)
        {
            holsteredBackup = activeWeapon;
            BeginSwap(0);
        }
        else if (holsteredBackup > 0)
        {
            BeginSwap(holsteredBackup);
        }
    }

    internal void EquipWeaponFromUI(int index)
    {
        index = Mathf.Clamp(index, 0, SandboxWeaponCatalog.Count - 1);
        if (index == activeWeapon && !swapping) return;
        if (index > 0 && activeWeapon > 0 && index != activeWeapon)
            secondaryWeapon = activeWeapon;
        if (index > 0) holsteredBackup = index;
        BeginSwap(index);
    }

    private void CycleArsenal(int step)
    {
        int total = SandboxWeaponCatalog.Count - 1; // 1..17
        if (total <= 0) return;
        int cur = activeWeapon > 0 ? activeWeapon : (holsteredBackup > 0 ? holsteredBackup : 1);
        int next = ((cur - 1 + step) % total + total) % total + 1;
        if (activeWeapon > 0 && activeWeapon != next) secondaryWeapon = activeWeapon;
        holsteredBackup = next;
        BeginSwap(next);
    }

    private void BeginSwap(int targetWeapon)
    {
        targetWeapon = Mathf.Clamp(targetWeapon, 0, SandboxWeaponCatalog.Count - 1);
        if (swapping && swapToWeapon == targetWeapon) return;
        reloading = false;
        meleeing = false;
        swapping = true;
        swapStartAt = Time.unscaledTime;
        swapFromWeapon = activeWeapon;
        swapToWeapon = targetWeapon;
        swapSwitchedModel = false;

        WeaponSpec toSpec = SandboxWeaponCatalog.Get(targetWeapon);
        WeaponSpec fromSpec = SandboxWeaponCatalog.Get(activeWeapon);
        int heavyStance = Mathf.Max(toSpec.stance, fromSpec.stance);
        swapDuration = heavyStance == 2 ? 0.56f : heavyStance == 1 ? 0.40f : 0.28f;
        Play(audioBank.SwapCloth, 0.55f);
    }

    private void TickSwap(float now)
    {
        if (!swapping) return;
        float progress = (now - swapStartAt) / Mathf.Max(0.05f, swapDuration);
        if (!swapSwitchedModel && progress >= 0.44f)
        {
            swapSwitchedModel = true;
            activeWeapon = swapToWeapon;
            automatic = ActiveSpec.automatic;
            local.SyncWeapons(activeWeapon, HolsteredWeaponIndex);
            if (activeWeapon > 0) Play(audioBank.ReloadIn, 0.35f);
        }
        if (progress >= 1f)
        {
            swapping = false;
            if (!swapSwitchedModel)
            {
                activeWeapon = swapToWeapon;
                automatic = ActiveSpec.automatic;
                local.SyncWeapons(activeWeapon, HolsteredWeaponIndex);
            }
            nextShotAt = Mathf.Max(nextShotAt, now + 0.08f);
        }
    }

    private void TryStartReload(float now)
    {
        if (reloading || swapping || meleeing || activeWeapon <= 0) return;
        WeaponSpec spec = ActiveSpec;
        if (mags[activeWeapon] >= spec.magazineSize) return;
        if (reserves[activeWeapon] <= 0)
        {
            // Infinite ammo top-up in sandbox so player never gets permanently stuck testing 17 weapons!
            reserves[activeWeapon] = spec.reserveSize;
        }
        reloading = true;
        reloadStartAt = now;
        reloadEndAt = now + Mathf.Max(0.8f, spec.reloadSeconds);
        playedMagOut = playedMagIn = playedBoltRack = false;
        pendingReload = true;
    }

    private void TickReload(float now)
    {
        if (!reloading) return;
        float norm = ReloadNormalized;
        if (!playedMagOut && norm >= 0.18f) { playedMagOut = true; Play(audioBank.ReloadOut, 0.62f); }
        if (!playedMagIn && norm >= 0.60f) { playedMagIn = true; Play(audioBank.ReloadIn, 0.72f); }
        if (!playedBoltRack && norm >= 0.80f) { playedBoltRack = true; Play(audioBank.BoltRack, 0.62f); }
        if (now >= reloadEndAt)
        {
            reloading = false;
            WeaponSpec spec = ActiveSpec;
            int need = Mathf.Max(0, spec.magazineSize - mags[activeWeapon]);
            int take = Mathf.Min(need, reserves[activeWeapon]);
            mags[activeWeapon] += take;
            reserves[activeWeapon] -= take;
        }
    }

    private void TryMelee(float now)
    {
        if (meleeing || swapping || now < nextShotAt) return;
        reloading = false;
        meleeing = true;
        meleeStartAt = now;
        meleeCombo++;
        meleeDuration = Mathf.Clamp(local.GetMeleeDuration(ActiveSpec.stance, meleeCombo), 0.42f, 0.72f);
        nextShotAt = now + meleeDuration * 0.85f;
        pendingMelee = true;
        Play(audioBank.MeleeWhoosh, 0.68f);

        // Local hit feedback on training/peer targets within melee cone
        Vector3 origin = local.ActorRoot.position + Vector3.up * 1.25f;
        Vector3 fwd = local.AimCamera.transform.forward;
        fwd.y = 0f;
        if (fwd.sqrMagnitude > 1e-4f) fwd.Normalize();
        foreach (Peer p in peers.Values)
        {
            if (p.State == null || p.State.hp <= 0) continue;
            if (gameMode != "treino" && self != null && p.State.team == self.team) continue;
            Vector3 to = p.Avatar.ActorRoot.position - local.ActorRoot.position;
            if (HasMap && Physics.Linecast(origin, p.Avatar.ActorRoot.position + Vector3.up, out _)) continue;
            to.y = 0f;
            float dist = to.magnitude;
            bool goat = self != null && self.goat;
            if (dist < (goat ? 1.29f : 2.25f) && Vector3.Dot(to / Mathf.Max(0.01f, dist), fwd) > 0.35f)
            {
                TriggerHitFeedback(goat ? 45 : 38, false);
                break;
            }
        }
    }

    private void TickMelee(float now)
    {
        if (meleeing && now - meleeStartAt >= meleeDuration)
            meleeing = false;
    }

    private void TryFire(float now, bool initialClick)
    {
        if (reloading || swapping || meleeing || now < nextShotAt) return;
        WeaponSpec spec = ActiveSpec;
        if (mags[activeWeapon] <= 0)
        {
            if (initialClick)
            {
                dryUntil = now + 0.35f;
                Play(audioBank.DryClick, 0.65f);
                if(Pref.autoSwap && secondaryWeapon>0 && mags[secondaryWeapon]>0)
                {
                    int other=secondaryWeapon;
                    secondaryWeapon=activeWeapon;
                    BeginSwap(other);
                }
                else if(Pref.autoReload) TryStartReload(now);
            }
            return;
        }

        // Instant local shot execution (zero network lag!)
        mags[activeWeapon]--;
        float interval = spec.ShotInterval;
        if (self != null && self.rapid) interval = Mathf.Min(interval, Mathf.Max(interval / 1.5f, 1f / 12f));
        nextShotAt = now + interval;

        Transform cam = local.AimCamera.transform;
        Vector3 eye = cam.position;
        Vector3 aimDir = cam.forward;

        float baseSpread = IsAiming ? spec.aimSpread : spec.hipSpread;
        if (local.IsCrouching) baseSpread *= 0.68f;
        baseSpread += bloom * (IsAiming ? 0.35f : 0.85f);

        int pellets = Mathf.Max(1, spec.pellets);
        var hitPoints = new Vector3[pellets];
        var hitBodies = new bool[pellets];
        int totalLocalDmg = 0;
        bool anyHead = false;

        for (int p = 0; p < pellets; p++)
        {
            Vector3 dir = ApplySpread(aimDir, baseSpread);
            float dist = ResolveLocalBallistic(eye, dir, spec.range, out bool hitBody, out bool isHead);
            hitPoints[p] = eye + dir * dist;
            hitBodies[p] = hitBody;
            if (hitBody)
            {
                totalLocalDmg += Mathf.RoundToInt(spec.damage * (isHead ? spec.headshotMultiplier : 1f));
                anyHead |= isHead;
            }
        }

        // Trigger weapon mechanical animation, muzzle flash, brass shell, tracers, impacts, camera kick & audio!
        local.OnLocalShot(spec, hitPoints, hitBodies);
        Play(audioBank.ShotFor(spec), 0.78f*Pref.shots/100f);
        if (spec.id == "harris500" || spec.id == "ordr12") StartCoroutine(DelayedPumpSound());
        bloom = Mathf.Min(bloom + Mathf.Clamp(spec.recoilPitch * 0.45f, 0.35f, 2.2f), 5.5f);

        if (totalLocalDmg > 0) TriggerHitFeedback(totalLocalDmg, anyHead);

        // Queue authoritative shot packet to PvP server
        pendingFire = true;
        pendingShotOrigin = eye;
        pendingShotDir = aimDir;
    }

    private IEnumerator DelayedPumpSound()
    {
        yield return new WaitForSecondsRealtime(0.24f);
        if (audioBank != null) Play(audioBank.BoltRack, 0.50f);
    }

    private Vector3 ApplySpread(Vector3 forward, float spreadDegrees)
    {
        if (spreadDegrees <= 0.01f) return forward;
        Vector2 rnd = UnityEngine.Random.insideUnitCircle * (spreadDegrees * Mathf.Deg2Rad);
        Vector3 right = Vector3.Cross(Vector3.up, forward);
        if (right.sqrMagnitude < 1e-4f) right = Vector3.right;
        right.Normalize();
        Vector3 up = Vector3.Cross(forward, right);
        return (forward + right * rnd.x + up * rnd.y).normalized;
    }

    private float ResolveLocalBallistic(Vector3 origin, Vector3 dir, float maxRange, out bool hitBody, out bool isHead)
    {
        hitBody = false;
        isHead = false;
        float bestDist = maxRange;
        if (HasMap && Physics.Raycast(origin, dir, out RaycastHit wall, maxRange))
            bestDist = wall.distance;

        // Ground plane intersection
        if (!HasMap && dir.y < -0.001f && origin.y > 0f)
        {
            float gt = -origin.y / dir.y;
            if (gt > 0.2f && gt < bestDist) bestDist = gt;
        }

        // Start ray past local player
        Vector3 rootPos = local.ActorRoot.position;
        float start = Mathf.Max(0f, (rootPos.x - origin.x) * dir.x + (rootPos.z - origin.z) * dir.z - 0.5f);

        // Match server's 4 anatomical hit spheres (legs, pelvis, torso, head)
        float[] heights = { 0.38f, 0.81f, 1.21f, 1.60f };
        float[] radii = { 0.28f, 0.32f, 0.35f, 0.235f };

        foreach (Peer peer in peers.Values)
        {
            if (peer.State == null || peer.State.hp <= 0) continue;
            if (gameMode != "treino" && self != null && peer.State.team == self.team) continue;
            Vector3 tp = peer.Avatar.ActorRoot.position;
            float crouchScale = peer.State.crouching ? 0.68f : 1f;
            for (int v = 0; v < 4; v++)
            {
                Vector3 c = new Vector3(tp.x, tp.y + heights[v] * crouchScale, tp.z);
                Vector3 rel = c - origin;
                float proj = Vector3.Dot(rel, dir);
                float rem = radii[v] * radii[v] - (rel.sqrMagnitude - proj * proj);
                if (rem < 0f) continue;
                float entry = proj - Mathf.Sqrt(rem);
                if (entry < start || entry >= bestDist) continue;
                bestDist = entry;
                hitBody = true;
                isHead = v == 3;
            }
        }
        return bestDist;
    }

    private void TriggerHitFeedback(int dmg, bool headshot)
    {
        hitUntil = Time.unscaledTime + 0.26f;
        lastHitDamage = dmg;
        lastHitHeadshot = headshot;
        Play(headshot ? audioBank.HeadshotConfirm : audioBank.HitConfirm, headshot ? 0.85f : 0.62f);
    }

    private IEnumerator Poll()
    {
        var cadence = new WaitForSecondsRealtime(0.045f);
        while (true)
        {
            if (Time.unscaledTime >= retryUntil)
            {
                CaptureCommand();
                string requestedEndpoint = endpoint;
                using (var request = new UnityWebRequest(requestedEndpoint, UnityWebRequest.kHttpVerbPOST))
                {
                    request.uploadHandler = new UploadHandlerRaw(Encoding.UTF8.GetBytes(JsonUtility.ToJson(command)));
                    request.downloadHandler = new DownloadHandlerBuffer();
                    request.SetRequestHeader("Content-Type", "application/json");
                    request.timeout = 3;
                    yield return request.SendWebRequest();
                    if (requestedEndpoint != endpoint) continue;
                    if (request.result == UnityWebRequest.Result.Success)
                    {
                        Snapshot snapshot = JsonUtility.FromJson<Snapshot>(request.downloadHandler.text);
                        if (snapshot?.self != null && snapshot.others != null) Receive(snapshot);
                    }
                    else
                    {
                        connected = false;
                        retryUntil = Time.unscaledTime + 1.5f;
                        if (!loggedError)
                        {
                            loggedError = true;
                            Debug.LogWarning($"[SandboxCombat] Servidor PvP indisponível ({endpoint}): {request.error}");
                        }
                    }
                }
            }
            yield return cadence;
        }
    }

    private void CaptureCommand()
    {
        Transform root = local.ActorRoot;
        Transform cam = local.AimCamera.transform;
        Vector3 eye = pendingFire ? pendingShotOrigin : cam.position;
        Vector3 dir = pendingFire ? pendingShotDir : cam.forward;

        command.id = self?.id;
        command.sequence++;
        command.character = local.ActorIndex;
        command.weapon = activeWeapon;
        command.holster = HolsteredWeaponIndex;
        command.x = root.position.x;
        command.y = root.position.y;
        command.z = root.position.z;
        command.yaw = Mathf.DeltaAngle(0f, root.eulerAngles.y);
        command.pitch = local.AimPitch;
        command.ox = eye.x;
        command.oy = eye.y;
        command.oz = eye.z;
        command.dx = dir.x;
        command.dy = dir.y;
        command.dz = dir.z;
        command.fire = pendingFire;
        command.melee = pendingMelee;
        command.reload = pendingReload;
        command.automatic = automatic;
        command.aiming = IsAiming;
        command.crouching = local.IsCrouching;
        command.grounded = local.IsGrounded;
        command.abilities = pendingAbilities;
        command.jump = pendingCarJump;
        command.switchTeam = pendingSwitchTeam;
        Vector3 move = local.WorldMovementInput;
        command.moveX = move.x;
        command.moveZ = move.z;

        pendingFire = pendingMelee = pendingReload = false;
        pendingAbilities = 0;
        pendingCarJump = false;
        pendingSwitchTeam = false;
    }

    private void Receive(Snapshot snapshot)
    {
        SandboxCombatant next = snapshot.self;
        bool first = self == null || next.id != self.id;
        if (first || next.spawn != self.spawn)
        {
            local.Spawn(next);
            RefillAllAmmo();
            reloading = swapping = meleeing = false;
            local.SyncWeapons(next.goat ? 0 : activeWeapon, next.goat ? activeWeapon : HolsteredWeaponIndex);
        }
        if (!first)
        {
            if(next.kills>self.kills)killUntil=Time.unscaledTime+1.35f;
            if (next.hits != self.hits) TriggerHitFeedback(next.damage, next.headshot > 0);
            if (next.hurt != self.hurt) hurtUntil = Time.unscaledTime + 0.28f;
            if (next.motionRevision != self.motionRevision) local.ApplyAuthoritativeMotion(next);
            if (next.ammoRevision != self.ammoRevision && next.weapon == activeWeapon)
            {
                reloading = false;
                mags[activeWeapon] = next.ammo;
                reserves[activeWeapon] = next.reserve;
            }
            if (next.goat != self.goat)
                local.SyncWeapons(next.goat ? 0 : activeWeapon, next.goat ? activeWeapon : HolsteredWeaponIndex);
            if ((!self.drink && next.drink) || (!self.reflux && next.reflux) || next.carId != self.carId)
                reloading = swapping = false;
        }
        self = next;
        SandboxObjective prevObj = objective;
        objective = snapshot.objective;
        if (gameMode == "escolta" && objective != null)
        {
            if (prevObj != null && objective.checkpoints > lastCheckpoints)
            {
                bannerText = objective.checkpoints >= 3
                    ? "CARGA ENTREGUE! VITÓRIA DO TIME AZUL"
                    : objective.checkpoints == 2
                        ? "CHECKPOINT 2 CAPTURADO!  +2:30"
                        : "CHECKPOINT 1 CAPTURADO!  +3:00";
                bannerUntil = Time.unscaledTime + 3.8f;
                if (audioBank != null) Play(audioBank.HeadshotConfirm, 0.9f);
            }
            lastCheckpoints = objective.checkpoints;
        }
        matchView.Receive(objective, snapshot.objects);
        local.ApplySelfVitality(next.hp);
        connected = true;
        loggedError = false;
        online = snapshot.online;

        missing.Clear();
        foreach (string id in peers.Keys) missing.Add(id);
        foreach (SandboxCombatant other in snapshot.others)
        {
            if (!peers.TryGetValue(other.id, out Peer peer))
            {
                peer = new Peer
                {
                    Avatar = HumanoidSandbox.CreateRemote(other),
                    Revision = other.spawn,
                    LastShots = other.shots,
                    LastSwings = other.swings
                };
                peers.Add(other.id, peer);
            }
            if (peer.Revision != other.spawn)
            {
                peer.Revision = other.spawn;
                peer.Avatar.Spawn(other);
            }
            bool remoteShot = other.shots != peer.LastShots;
            bool remoteSwing = other.swings != peer.LastSwings;
            peer.LastShots = other.shots;
            peer.LastSwings = other.swings;
            peer.State = other;
            peer.Avatar.ApplyRemoteCombatant(other, remoteShot, remoteSwing);
            missing.Remove(other.id);
        }
        foreach (string id in missing)
        {
            Destroy(peers[id].Avatar.gameObject);
            peers.Remove(id);
        }
    }

    private void Play(AudioClip clip, float volume)
    {
        if (clip != null && voice != null) voice.PlayOneShot(clip, volume*Pref.effects/100f);
    }

    private void OnDestroy()
    {
        audioBank?.Dispose();
        matchView?.Dispose();
    }

    // ---------------------------------------------------------
    // CLEAN TACTICAL HUD + DYNAMIC RETICLE + 17-WEAPON ARSENAL
    // ---------------------------------------------------------
    private void EnsureStyles()
    {
        if (hudLabel != null) return;
        hudLabel = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleLeft, fontSize = 14, wordWrap = false, normal = { textColor = Paper } };
        hudSmall = new GUIStyle(hudLabel) { fontSize = 11, normal = { textColor = Muted } };
        hudBold = new GUIStyle(hudLabel) { fontSize = 16, fontStyle = FontStyle.Bold, normal = { textColor = Paper } };
        hudCenter = new GUIStyle(hudBold) { alignment = TextAnchor.MiddleCenter, fontSize = 14 };
        hudBtn = new GUIStyle(GUI.skin.label)
        {
            alignment = TextAnchor.MiddleLeft,
            fontSize = 12,
            padding = new RectOffset(8, 8, 4, 4),
            normal = { textColor = Paper }
        };
        hudBtnActive = new GUIStyle(hudBtn) { fontStyle = FontStyle.Bold, normal = { textColor = Ink } };
    }

    internal void Draw(float width, float height)
    {
        EnsureStyles();
        float now = Time.unscaledTime;
        if(Pref.objectives || Cursor.lockState!=CursorLockMode.Locked) DrawObjectives(width, height);
        var baseMatrix=GUI.matrix;
        void MoveCard(float x,float y,float oldX,float oldY,float w,float h)
        {
            GUI.matrix=baseMatrix*Matrix4x4.Translate(new Vector3(20+(width-w-40)*x/100-oldX,
                84+(height-h-146)*y/100-oldY,0));
        }
        MoveCard(Pref.skillX,Pref.skillY,20,height-106,434,44);
        if(Pref.abilities) DrawAbilities(height);
        MoveCard(Pref.lifeX,Pref.lifeY,20,84,250,58);

        // Top-left status & HP card (below title card)
        Box(new Rect(20f, 84f, 250f, 58f), Ink);
        string mode = !connected ? "Conectando ao servidor"
            : gameMode != "treino" ? $"{TeamName(self.team)}  ·  {online} jogadores"
            : CustomMatch ? $"Treino livre  ·  {online} jogadores" : online > 1 ? $"PvP local  ·  {online} jogadores" : "Estande de treino  ·  3 alvos";
        GUI.Label(new Rect(30f, 88f, 232f, 20f), mode, hudSmall);
        int hp = self?.hp ?? 100;
        int kills = self?.kills ?? 0;
        int deaths = self?.deaths ?? 0;
        GUI.Label(new Rect(30f, 106f, 130f, 20f), $"HP {hp}", hudBold);
        GUI.Label(new Rect(118f, 108f, 145f, 18f), $"{kills} abates  ·  {deaths} mortes", hudSmall);
        Box(new Rect(30f, 130f, 230f, 4f), InkSoft);
        float hpFraction = Mathf.Clamp01(hp / (float)Mathf.Max(1, self?.maxHp ?? 100));
        Box(new Rect(30f, 130f, 230f * hpFraction, 4f), self?.shield > 0 ? Gold : hpFraction > 0.35f ? Mint : Crimson);

        MoveCard(Pref.ammoX,Pref.ammoY,width-252,height-134,232,72);
        // Bottom-right weapon & ammo card
        WeaponSpec spec = ActiveSpec;
        Box(new Rect(width - 252f, height - 134f, 232f, 72f), Ink);
        string weaponTitle = spec.label + (activeWeapon > 0 ? $"  ({spec.category})" : "");
        GUI.Label(new Rect(width - 242f, height - 130f, 214f, 22f), weaponTitle, hudBold);

        if (self != null && self.goat)
        {
            GUI.Label(new Rect(width - 242f, height - 106f, 214f, 20f), "Xeque Cabra · Clique para socar", hudSmall);
        }
        else if (activeWeapon == 0)
        {
            string hName = holsteredBackup > 0 ? $"Guardada: {SandboxWeaponCatalog.Get(holsteredBackup).label} (H)" : "Golpe corpo a corpo (LMB / V)";
            GUI.Label(new Rect(width - 242f, height - 106f, 214f, 20f), hName, hudSmall);
            GUI.Label(new Rect(width - 242f, height - 86f, 214f, 20f), "Soco direto / cruzado", hudLabel);
        }
        else
        {
            string modeTag = spec.automatic ? (automatic ? "AUTO" : "SEMI") : "SEMI";
            string stateLine = reloading
                ? $"Recarregando... {Mathf.RoundToInt(ReloadNormalized * 100f)}%"
                : swapping
                    ? "Trocando arma..."
                    : dryUntil > now
                        ? "Sem munição!"
                        : $"{mags[activeWeapon]} / {reserves[activeWeapon]}   ·   {modeTag}";
            GUI.Label(new Rect(width - 242f, height - 106f, 214f, 22f), stateLine, hudLabel);
            string subLine = secondaryWeapon > 0 && secondaryWeapon != activeWeapon
                ? $"Secundária (G): {SandboxWeaponCatalog.Get(secondaryWeapon).label}  ·  H guardar"
                : "R recarregar  ·  H guardar  ·  Tab arsenal";
            GUI.Label(new Rect(width - 242f, height - 84f, 214f, 18f), subLine, hudSmall);
            if (reloading)
            {
                Box(new Rect(width - 242f, height - 68f, 212f, 3f), InkSoft);
                Box(new Rect(width - 242f, height - 68f, 212f * ReloadNormalized, 3f), Gold);
            }
        }

        GUI.matrix=baseMatrix;
        if(Pref.kill && now<killUntil) GUI.Label(new Rect(width*.5f-100,height*.5f+45,200,28),"ELIMINAÇÃO",hudCenter);
        // Respawn banner
        if (IsDead)
        {
            Box(new Rect(width * 0.5f - 130f, height * 0.5f - 28f, 260f, 56f), Ink);
            GUI.Label(new Rect(width * 0.5f - 120f, height * 0.5f - 14f, 240f, 28f), $"Renascendo em {self.respawn:0.0}s", hudCenter);
        }

        // Dynamic Crosshair (spread-responsive + sniper reticle on SR Reaper ADS!)
        if (!IsDead && !arsenalOpen && Cursor.lockState == CursorLockMode.Locked)
        {
            if(!local.CustomInput) DrawDynamicReticle(width * 0.5f, height * 0.5f);
        }

        // Hitmarker + floating damage (Gold for Headshot, Mint for Body)
        if (hitUntil > now)
        {
            float cx = width * 0.5f, cy = height * 0.5f;
            Color hc = lastHitHeadshot ? Gold : Mint;
            if(Pref.hit) for (int i = 0; i < 4; i++)
            {
                Matrix4x4 m = GUI.matrix;
                GUI.matrix = m * Matrix4x4.TRS(new Vector3(cx, cy, 0f), Quaternion.Euler(0, 0, 45 + i * 90), Vector3.one);
                Box(new Rect(9f, -1.2f, 9f, 2.4f), hc);
                GUI.matrix = m;
            }
            hudBold.normal.textColor = hc;
            if(Pref.damage) GUI.Label(new Rect(cx + 22f, cy - 26f, 90f, 22f), lastHitHeadshot ? $"-{lastHitDamage} HS" : $"-{lastHitDamage}", hudBold);
            hudBold.normal.textColor = Paper;
        }

        // Hurt screen border pulse
        if (Pref.hurt && hurtUntil > now)
        {
            Color danger = new Color(0.96f, 0.22f, 0.20f, 0.65f);
            Box(new Rect(0, 0, width, 5f), danger);
            Box(new Rect(0, height - 5f, width, 5f), danger);
            Box(new Rect(0, 0, 5f, height), danger);
            Box(new Rect(width - 5f, 0, 5f, height), danger);
        }

        // Peer / Training target health bars
        foreach (Peer peer in peers.Values)
        {
            if (peer.State == null || peer.State.hp <= 0) continue;
            float headY = peer.State.crouching ? 1.42f : 1.96f;
            Vector3 marker = peer.Avatar.ActorRoot.position + Vector3.up * headY;
            if (HasMap && !peer.State.marked && Physics.Linecast(local.AimCamera.transform.position, marker, out _)) continue;
            Vector3 sp = local.AimCamera.WorldToViewportPoint(marker);
            if (sp.z <= 0f || sp.z > 85f || sp.x < 0f || sp.x > 1f || sp.y < 0f || sp.y > 1f) continue;
            float bx = sp.x * width - 22f, by = (1f - sp.y) * height;
            if(Pref.bars) Box(new Rect(bx - 1f, by - 1f, 46f, 6f), Ink);
            Color teamColor = peer.State.marked ? Gold : local.CustomInput && self!=null ? (peer.State.team==self.team ? local.AllyColor : local.EnemyColor) : peer.State.team == 1 ? Crimson : Mint;
            if(Pref.bars) Box(new Rect(bx, by, 44f * Mathf.Clamp01(peer.State.hp / (float)Mathf.Max(1, peer.State.maxHp)), 4f), teamColor);
            if (peer.State.marked) GUI.Label(new Rect(bx - 12f, by - 19f, 92f, 19f), "FOTOGRAFADO", hudSmall);
        }

        // 17-Weapon Arsenal Selector Drawer (Tab / B)
        if (arsenalOpen) DrawArsenalDrawer(width, height);
    }

    private static string TeamName(int team) => team == 0 ? "Time Azul" : "Time Vermelho";

    private static string PayloadStateLabel(SandboxObjective obj)
    {
        if (obj.objectiveState == "avancando")
            return obj.speedLevel > 1 ? $"Avançando x{obj.speedLevel}" : "Avançando";
        if (obj.objectiveState == "contestado") return "Contestado!";
        if (obj.objectiveState == "recuando") return "Recuando";
        return "Parada";
    }

    private void DrawObjectives(float width, float height)
    {
        float x = width * 0.5f - 210f;
        float w = 420f;
        bool unlocked = Cursor.lockState != CursorLockMode.Locked && !arsenalOpen;
        if (unlocked && !CustomMatch)
        {
            if (GUI.Button(new Rect(x, 18f, 95f, 27f), "Treino")) SelectMode("treino");
            if (GUI.Button(new Rect(x + 101f, 18f, 152f, 27f), "Mover o Payload")) SelectMode("escolta");
            if (GUI.Button(new Rect(x + 259f, 18f, 161f, 27f), "Zona de Conflito")) SelectMode("controle");

            if (gameMode != "treino")
            {
                string mapBtn = mapId == "alpha" ? "Mapa: Forte do Golf [AAA]" : "Mapa: Clássico (Forte do Golf)";
                if (GUI.Button(new Rect(x, 49f, 195f, 25f), mapBtn))
                    SelectMode(gameMode, mapId == "alpha" ? "padrao" : "alpha");
                string weatherBtn = $"Clima (L): {matchView?.WeatherLabel ?? "Fim de Tarde"}";
                if (GUI.Button(new Rect(x + 200f, 49f, 134f, 25f), weatherBtn))
                    matchView?.CycleWeather();
                string teamBtn = self != null && self.team == 0 ? "Azul · Trocar" : "Verm. · Trocar";
                if (GUI.Button(new Rect(x + 339f, 49f, 81f, 25f), teamBtn))
                    pendingSwitchTeam = true;
            }
        }
        if (objective == null || gameMode == "treino") return;

        float cardY = unlocked ? 80f : 18f;
        string mapTag = mapId == "alpha" ? " · Forte do Golf" : "";
        string clock = TimeSpan.FromSeconds(Mathf.Ceil(Mathf.Max(0f, objective.clock))).ToString(@"m\:ss");
        string line1;
        string line2;
        if (gameMode == "escolta")
        {
            line1 = (self != null && self.team == 0 ? "Carga" + mapTag + " · Empurre até o destino" : "Carga" + mapTag + " · Defenda a rota");
            string healTag = self != null && self.team == 0 && objective.blue > 0 ? "  ·  Cura +5/s" : "";
            line2 = $"{clock}  ·  CP {objective.checkpoints}/3  ·  {objective.distance:P0}  ·  {PayloadStateLabel(objective)}{healTag}";
        }
        else
        {
            line1 = $"Zona de Conflito{mapTag} · R{objective.round}  ·  Azul {objective.scoreBlue}–{objective.scoreRed} Vermelho";
            line2 = objective.clock > 0 ? $"Ponto libera em {clock}"
                : $"Azul {objective.progressBlue:0}%  ·  Vermelho {objective.progressRed:0}%  ·  " +
                  (objective.contested ? "Contestado" : objective.capture > 0 ? $"Capturando {objective.capture:P0}"
                      : objective.owner < 0 ? "Ponto neutro" : TeamName(objective.owner));
        }
        if (objective.interval > 0) line2 = $"Próxima rodada em {objective.interval:0}s";
        if (objective.overtime) line2 = $"Prorrogação  ·  {objective.fuse:P0}" + (objective.contested ? "  ·  Contestado" : "");
        if (objective.winner >= 0) line2 = $"{TeamName(objective.winner)} venceu  ·  {(CustomMatch ? "retornando à sala" : "nova partida em instantes")}";

        Box(new Rect(x, cardY, w, 64f), Ink);
        GUI.Label(new Rect(x + 8f, cardY + 3f, w - 16f, 22f), line1, hudCenter);

        // Visual progress bar for Payload / Control
        float barX = x + 16f;
        float barY = cardY + 28f;
        float barW = w - 32f;
        Box(new Rect(barX, barY, barW, 8f), InkSoft);
        if (gameMode == "escolta")
        {
            Color fillCol = objective.objectiveState == "avancando" ? Mint
                : objective.objectiveState == "contestado" ? Crimson
                : objective.objectiveState == "recuando" ? Gold
                : new Color(0.32f, 0.68f, 0.96f, 1f);
            Box(new Rect(barX, barY, barW * Mathf.Clamp01(objective.distance), 8f), fillCol);
            for (int cp = 1; cp <= 3; cp++)
            {
                float tx = barX + barW * (cp / 3f) - 1.5f;
                Box(new Rect(tx, barY - 2f, 3f, 12f), objective.checkpoints >= cp ? Mint : Gold);
            }
        }
        else
        {
            float halfW = barW * 0.5f - 2f;
            Box(new Rect(barX, barY, halfW * Mathf.Clamp01(objective.progressBlue / 100f), 8f), new Color(0.24f, 0.66f, 0.98f, 1f));
            Box(new Rect(barX + halfW + 4f, barY, halfW * Mathf.Clamp01(objective.progressRed / 100f), 8f), Crimson);
        }

        GUI.Label(new Rect(x + 12f, cardY + 41f, w - 24f, 19f), line2, hudSmall);

        // Event banner (checkpoint capture / victory)
        if (bannerUntil > Time.unscaledTime && !string.IsNullOrEmpty(bannerText))
        {
            float bw = 360f;
            Box(new Rect(width * 0.5f - bw * 0.5f, cardY + 72f, bw, 32f), Ink);
            hudCenter.normal.textColor = Mint;
            GUI.Label(new Rect(width * 0.5f - bw * 0.5f, cardY + 74f, bw, 28f), bannerText, hudCenter);
            hudCenter.normal.textColor = Paper;
        }

        Vector3 markerWorld = objective.position + Vector3.up * 3.1f;
        Vector3 p = local.AimCamera.WorldToViewportPoint(markerWorld);
        if (p.z > 0.2f && p.x > 0.04f && p.x < 0.96f && p.y > 0.12f && p.y < 0.86f)
        {
            float distMeters = Vector3.Distance(local.ActorRoot.position, objective.position);
            string tag = gameMode == "escolta" ? $"CARGA · {distMeters:0}m" : $"ZONA · {distMeters:0}m";
            var marker = new Rect(p.x * width - 62f, (1f - p.y) * height, 124f, 22f);
            Box(marker, Ink);
            GUI.Label(marker, tag, hudCenter);
        }
    }

    private static readonly string[,] HeroAbilities =
    {
        { "Fotógrafo", "Neosoro", "Refluxo Nojento" },
        { "Rolas Bugado", "Dedo Nervoso", "BM Bomba" },
        { "Mansão Bombada", "Brahmeira", "Xeque Cabra" },
    };

    private void DrawAbilities(float height)
    {
        int hero = Mathf.Clamp(local.ActorIndex, 0, 2);
        float y = height - 106f;
        Box(new Rect(20f, y, 429f, 44f), Ink);
        string e = self != null && self.cooldownE > 0f ? $"{self.cooldownE:0.0}s" : "Pronta";
        string f = self != null && self.cooldownF > 0f ? $"{self.cooldownF:0.0}s" : "Pronta";
        string q = DrivingCar ? "Espaço pula · clique detona" : self != null && (self.goat || self.reflux) ? "Ativa"
            : $"{self?.charge ?? 0f:P0}";
        GUI.Label(new Rect(30f, y + 2f, 130f, 20f), "E · " + HeroAbilities[hero, 0], hudLabel);
        GUI.Label(new Rect(166f, y + 2f, 130f, 20f), "F · " + HeroAbilities[hero, 1], hudLabel);
        GUI.Label(new Rect(302f, y + 2f, 147f, 20f), "Q · " + HeroAbilities[hero, 2], hudLabel);
        GUI.Label(new Rect(30f, y + 22f, 130f, 18f), e, hudSmall);
        GUI.Label(new Rect(166f, y + 22f, 130f, 18f), f, hudSmall);
        GUI.Label(new Rect(302f, y + 22f, 147f, 18f), q, hudSmall);
    }

    private void DrawDynamicReticle(float cx, float cy)
    {
        if (activeWeapon == 0)
        {
            Box(new Rect(cx - 2f, cy - 2f, 4f, 4f), new Color(1f, 1f, 1f, 0.85f));
            return;
        }
        WeaponSpec spec = ActiveSpec;
        float spread = IsAiming ? spec.aimSpread : spec.hipSpread;
        if (local.IsCrouching) spread *= 0.7f;
        spread += bloom * (IsAiming ? 0.4f : 0.9f);
        float gap = Mathf.Clamp(4f + spread * 4.2f, 3f, 28f);
        float len = IsAiming ? 7f : 9f;
        Color col = IsAiming ? Mint : Color.white;

        Box(new Rect(cx - gap - len, cy - 1f, len, 2f), col);
        Box(new Rect(cx + gap, cy - 1f, len, 2f), col);
        Box(new Rect(cx - 1f, cy - gap - len, 2f, len), col);
        Box(new Rect(cx - 1f, cy + gap, 2f, len), col);
        if (IsAiming) Box(new Rect(cx - 1f, cy - 1f, 2f, 2f), Gold);
    }

    private void DrawArsenalDrawer(float width, float height)
    {
        float pw = Mathf.Min(560f, width - 60f);
        float ph = Mathf.Min(430f, height - 130f);
        float px = (width - pw) * 0.5f;
        float py = (height - ph) * 0.5f - 10f;

        Box(new Rect(px, py, pw, ph), Ink);
        Box(new Rect(px, py, pw, 34f), InkSoft);
        GUI.Label(new Rect(px + 12f, py + 6f, pw - 120f, 22f), "ARSENAL COMPLETO  ·  17 ARMAS DO PROTÓTIPO", hudBold);

        Rect closeRect = new Rect(px + pw - 96f, py + 5f, 86f, 24f);
        Box(closeRect, Mint);
        if (GUI.Button(closeRect, "Fechar (Tab)", hudBtnActive))
        {
            arsenalOpen = false;
            Cursor.lockState = CursorLockMode.Locked;
        }

        WeaponSpec[] all = SandboxWeaponCatalog.All;
        int cols = 3;
        float pad = 8f;
        float cellW = (pw - 28f - pad * (cols - 1)) / cols;
        float cellH = 48f;
        int rows = Mathf.CeilToInt(all.Length / (float)cols);
        float contentH = rows * (cellH + pad) + 12f;

        Rect viewRect = new Rect(px + 10f, py + 42f, pw - 20f, ph - 52f);
        arsenalScroll = GUI.BeginScrollView(viewRect, arsenalScroll, new Rect(0, 0, pw - 38f, contentH));
        for (int i = 0; i < all.Length; i++)
        {
            int col = i % cols;
            int row = i / cols;
            Rect r = new Rect(col * (cellW + pad), row * (cellH + pad), cellW, cellH);
            bool selected = i == activeWeapon;
            bool hovered = r.Contains(Event.current.mousePosition);
            Box(r, selected ? Mint : hovered ? new Color32(42, 64, 86, 240) : InkSoft);
            WeaponSpec w = all[i];
            GUIStyle titleSt = selected ? hudBtnActive : hudBtn;
            GUI.Label(new Rect(r.x + 8f, r.y + 4f, r.width - 14f, 20f), $"{i:00}. {w.label}", titleSt);
            string meta = i == 0
                ? "Guardar arma / Soco"
                : $"{w.category}  ·  {w.magazineSize}m  ·  {(w.pellets > 1 ? $"{w.damage}x{w.pellets}" : $"{w.damage}")} dmg";
            hudSmall.normal.textColor = selected ? Ink : Muted;
            GUI.Label(new Rect(r.x + 8f, r.y + 24f, r.width - 14f, 18f), meta, hudSmall);
            hudSmall.normal.textColor = Muted;
            if (GUI.Button(r, GUIContent.none, GUIStyle.none))
            {
                EquipWeaponFromUI(i);
                arsenalOpen = false;
                Cursor.lockState = CursorLockMode.Locked;
            }
        }
        GUI.EndScrollView();
    }

    internal void ToggleArsenalFromButton()
    {
        arsenalOpen = !arsenalOpen;
        if (!arsenalOpen) Cursor.lockState = CursorLockMode.Locked;
    }

    private static void Box(Rect area, Color color)
    {
        Color old = GUI.color;
        GUI.color = color;
        GUI.DrawTexture(area, Texture2D.whiteTexture);
        GUI.color = old;
    }
}
