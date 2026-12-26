using UnityEngine;

public sealed partial class HumanoidSandbox : MonoBehaviour
{
    private const string ResourcePath = "TheDrs/Sandbox/";
    private const string CharacterPath = "TheDrs/Characters/";
    private static readonly string[] CharacterFolders = { "Maruan", "Kinho", "Lucao" };
    private static readonly string[] CharacterNames = { "Maruan", "Kinho", "Lucão" };
    private static readonly Color Ink = new Color32(16, 24, 34, 232);
    private static readonly Color Mint = new Color32(126, 238, 198, 255);
    private static readonly Color Paper = new Color32(238, 245, 252, 255);
    private static readonly Color Sky = new Color32(181, 196, 209, 255);

    private SandboxAnimGraph animGraph;
    private SandboxRetargeter retargeter;
    private SandboxCombat combat;
    private SandboxWeaponView weaponView;
    private SandboxCombatant remoteState;

    private Transform characterRoot;
    private GameObject character;
    private Camera followCamera;
    private Mesh groundMesh;
    private GameObject trainingFloor;
    private CharacterController worldController;
    private Material groundMaterial;
    private Shader characterShader;
    private Material characterMaterial;

    private GUIStyle label;
    private GUIStyle button;

    // Movement & posture state
    private Vector3 velocity;
    private float verticalVel;
    private bool grounded = true;
    private bool wasInWater;
    private float waterStepTimer;
    private float landTimer;
    private bool crouchToggle;
    private bool crouching;
    private float crouchWeight;
    private float aimWeight;
    private float raiseWeaponUntil;
    private float shotAimWeight;
    private Vector3[] pendingShotPoints;
    private bool[] pendingShotBodies;
    private float sprintWeight;
    private float leftHandIKWeight;

    // Prototype over-the-shoulder camera + recoil kick
    private float cameraYaw;
    private float cameraPitch = 9f;
    private float cameraDistance = 3.15f;
    private float shoulderSide = 1f;       // +1 right shoulder, -1 left shoulder
    private float shoulderBlend = 1f;
    private float camRecoilPitch;
    private float camRecoilYaw;
    private float camFovKick;
    private float camRollKick;
    private Vector2 frameTurnDelta;

    // Remote avatar action timers
    private float remoteMeleeAt = -10f;
    private float remoteReloadTotal = 2.1f;

    private int selected;
    private bool ready;
    private bool remote;

    internal Transform ActorRoot => characterRoot;
    internal Camera AimCamera => followCamera;
    internal int ActorIndex => selected;
    internal bool IsCrouching => crouching;
    internal bool IsGrounded => grounded;
    internal float AimPitch => cameraPitch;
    internal Vector3 WorldMovementInput => Cursor.lockState == CursorLockMode.Locked && combat != null && !combat.IsArsenalOpen
        ? Quaternion.Euler(0f, cameraYaw, 0f) * Vector3.ClampMagnitude(
            new Vector3(MoveAxis(true), 0f, MoveAxis(false)), 1f)
        : Vector3.zero;

    internal static HumanoidSandbox CreateRemote(SandboxCombatant state)
    {
        var instance = new GameObject("Jogador remoto");
        instance.SetActive(false);
        HumanoidSandbox avatar = instance.AddComponent<HumanoidSandbox>();
        avatar.remote = true;
        avatar.selected = Mathf.Clamp(state.character, 0, CharacterFolders.Length - 1);
        instance.SetActive(true);
        avatar.Spawn(state);
        avatar.ApplyRemoteCombatant(state, false, false);
        return avatar;
    }

    private void Awake()
    {
        characterShader = Resources.Load<Shader>(CharacterPath + "Character");
        characterRoot = new GameObject("Humanoide controlável").transform;
        characterRoot.SetParent(transform, false);
        weaponView = new SandboxWeaponView(transform);
        if (!remote) CreateView();
        SetUpAnimationDriver();
        SelectCharacter(selected);
        if (!remote)
        {
            if (DrsMenuActive()!=0) { OpenMenu(); return; }
            PlaceCamera(1f);
            combat = gameObject.AddComponent<SandboxCombat>();
            combat.Initialize(this);
        }
    }

    private void CreateView()
    {
        Application.targetFrameRate = 60;
        groundMaterial = new Material(Resources.Load<Shader>(ResourcePath + "Ground"));
        var floor = new GameObject("Piso de teste", typeof(MeshFilter), typeof(MeshRenderer));
        trainingFloor = floor;
        floor.transform.SetParent(transform, false);
        groundMesh = new Mesh
        {
            vertices = new[]
            {
                new Vector3(-250f, 0f, -250f), new Vector3(-250f, 0f, 250f),
                new Vector3(250f, 0f, 250f), new Vector3(250f, 0f, -250f),
            },
            triangles = new[] { 0, 1, 2, 0, 2, 3 },
        };
        floor.GetComponent<MeshFilter>().sharedMesh = groundMesh;
        floor.GetComponent<MeshRenderer>().sharedMaterial = groundMaterial;

        var view = new GameObject("Câmera", typeof(Camera), typeof(AudioListener));
        view.tag = "MainCamera";
        view.transform.SetParent(transform, false);
        followCamera = view.GetComponent<Camera>();
        followCamera.clearFlags = CameraClearFlags.SolidColor;
        followCamera.backgroundColor = Sky;
        followCamera.fieldOfView = 58f;
        followCamera.nearClipPlane = 0.08f;
        followCamera.farClipPlane = 950f;
    }

    internal void SetWorldCollision(bool active)
    {
        trainingFloor.SetActive(!active);
        if (active && worldController == null)
        {
            characterRoot.gameObject.layer = 2;
            worldController = characterRoot.gameObject.AddComponent<CharacterController>();
            worldController.center = Vector3.up * 0.92f;
            worldController.height = 1.84f;
            worldController.radius = 0.30f;
            worldController.skinWidth = 0.035f;
            worldController.stepOffset = 0.32f;
            worldController.minMoveDistance = 0f;
            worldController.slopeLimit = 53f;
        }
        if (worldController != null) worldController.enabled = active;
    }

    private void SetUpAnimationDriver()
    {
        const string profile = ResourcePath + "Man/";
        GameObject driver = Instantiate(Resources.Load<GameObject>(profile + "Rig"), characterRoot, false);
        driver.name = "Rig de locomoção";
        foreach (Renderer r in driver.GetComponentsInChildren<Renderer>(true)) r.enabled = false;
        var animator = driver.GetComponent<Animator>();
        animator.applyRootMotion = false;
        animator.cullingMode = AnimatorCullingMode.AlwaysAnimate;
        animator.stabilizeFeet = true;

        retargeter = new SandboxRetargeter(characterRoot, driver.transform);
        animGraph = new SandboxAnimGraph(animator, driver.transform);
    }

    private void SelectCharacter(int index)
    {
        index = Mathf.Clamp(index, 0, CharacterFolders.Length - 1);
        if (ready && index == selected) return;
        if (character != null)
        {
            character.SetActive(false);
            Destroy(character);
            Destroy(characterMaterial);
        }

        selected = index;
        string profile = CharacterPath + CharacterFolders[index] + "/";
        character = new GameObject(CharacterNames[index]);
        character.transform.SetParent(characterRoot, false);
        var model = Instantiate(Resources.Load<GameObject>(profile + "Character"), character.transform, false);
        var renderer = model.GetComponentInChildren<SkinnedMeshRenderer>(true);
        characterMaterial = new Material(characterShader)
        {
            mainTexture = Resources.Load<Texture2D>(profile + "Albedo"),
        };
        characterMaterial.SetTexture("_NormalTex", Resources.Load<Texture2D>(profile + "Normal"));
        characterMaterial.SetTexture("_SurfaceTex", Resources.Load<Texture2D>(profile + "Surface"));
        renderer.sharedMaterial = characterMaterial;
        renderer.updateWhenOffscreen = true;
        retargeter.SetModel(character.transform, renderer);
        retargeter.Apply(0.045f);
        ready = true;
    }

    internal float GetMeleeDuration(int stance, int combo)
    {
        return animGraph != null ? animGraph.GetMeleeDuration(stance, combo) : 0.52f;
    }

    internal void SyncWeapons(int activeIdx, int holsterIdx)
    {
        weaponView?.SetActiveWeapon(activeIdx);
        weaponView?.SetHolsteredWeapon(holsterIdx);
    }

    internal void ApplySelfVitality(int hp)
    {
        if (character != null) character.SetActive(hp > 0);
    }

    internal void OnLocalShot(WeaponSpec spec, Vector3[] hitPoints, bool[] hitBodies)
    {
        if (spec == null) return;
        QueueShotEffects(spec, hitPoints, hitBodies);

        // Prototype-grade camera kick (pitch rise + slight yaw + FOV kick + subtle roll kick)
        float aimScale = combat != null && combat.IsAiming ? 0.62f : 1f;
        float crouchScale = crouching ? 0.78f : 1f;
        float mult = aimScale * crouchScale;

        float pitchKick = spec.recoilPitch * mult;
        float yawKick = Random.Range(-spec.recoilYaw, spec.recoilYaw) * mult;
        cameraPitch = Mathf.Clamp(cameraPitch - pitchKick * 0.42f, -55f, 60f);
        cameraYaw += yawKick * 0.45f;
        camRecoilPitch = Mathf.Min(camRecoilPitch + pitchKick * 0.65f, 7.5f);
        camRecoilYaw = Mathf.Clamp(camRecoilYaw + yawKick * 0.6f, -3.5f, 3.5f);
        camFovKick = Mathf.Min(camFovKick + Mathf.Clamp(spec.recoilPitch * 0.55f, 0.6f, 2.8f), 4.5f);
        camRollKick = Mathf.Clamp(camRollKick + Random.Range(-1.1f, 1.1f) * Mathf.Clamp(spec.recoilPitch * 0.35f, 0.4f, 1.6f), -3f, 3f);
    }

    private void QueueShotEffects(WeaponSpec spec, Vector3[] hitPoints, bool[] hitBodies)
    {
        raiseWeaponUntil = Time.unscaledTime + Mathf.Clamp(spec.ShotInterval + 0.13f, 0.24f, 0.45f);
        pendingShotPoints = hitPoints;
        pendingShotBodies = hitBodies;
    }

    private float UpdateWeaponPose(float frame, bool interrupted)
    {
        if (interrupted)
        {
            raiseWeaponUntil = 0f;
            shotAimWeight = 0f;
            return 0f;
        }

        bool raised = Time.unscaledTime < raiseWeaponUntil;
        // The very first muzzle flash must already use the firing pose.
        shotAimWeight = raised ? 1f : Mathf.MoveTowards(shotAimWeight, 0f, frame * 4.6f);
        return Mathf.Max(aimWeight, shotAimWeight);
    }

    private void PlayShotEffects(bool visible)
    {
        if (pendingShotPoints == null) return;
        if (visible) weaponView.TriggerShot(pendingShotPoints, pendingShotBodies);
        pendingShotPoints = null;
        pendingShotBodies = null;
    }

    private void Update()
    {
        if (!ready || remote) return;
        float frame = Mathf.Min(Time.deltaTime, 0.045f);

        if (showingMenu) { PreviewFrame(frame); return; }
        if (combat?.CustomMatch!=true && Key(DrsKey.One,Input.GetKeyDown(KeyCode.Alpha1))) SelectCharacter(0);
        if (combat?.CustomMatch!=true && Key(DrsKey.Two,Input.GetKeyDown(KeyCode.Alpha2))) SelectCharacter(1);
        if (combat?.CustomMatch!=true && Key(DrsKey.Three,Input.GetKeyDown(KeyCode.Alpha3))) SelectCharacter(2);
        if (Input.GetKeyDown(KeyCode.Escape)) Cursor.lockState = CursorLockMode.None;

        // Shoulder switch (T or Middle Click — prototype OnSwitchAimShoulder)
        if (Key(DrsKey.Shoulder,Input.GetKeyDown(KeyCode.T) || Input.GetMouseButtonDown(2)))
            shoulderSide = -shoulderSide;

        // Camera look
        frameTurnDelta = Vector2.zero;
        bool arsenalOpen = combat != null && combat.IsArsenalOpen;
        if (!arsenalOpen && (Cursor.lockState == CursorLockMode.Locked || Key(DrsKey.Aim,Input.GetMouseButton(1),false)))
        {
            float aimSens = combat != null && combat.IsAiming ? 0.62f : 1f;
            Vector2 look = LookInput(aimSens);
            float mx=look.x, my=look.y;
            cameraYaw += mx;
            cameraPitch = Mathf.Clamp(cameraPitch - my, -52f, 58f);
            frameTurnDelta = new Vector2(mx, my);
        }

        // Smooth camera recoil & kick recovery
        float recDecay = 1f - Mathf.Exp(-14f * frame);
        camRecoilPitch = Mathf.Lerp(camRecoilPitch, 0f, recDecay);
        camRecoilYaw = Mathf.Lerp(camRecoilYaw, 0f, recDecay);
        camFovKick = Mathf.Lerp(camFovKick, 0f, 1f - Mathf.Exp(-16f * frame));
        camRollKick = Mathf.Lerp(camRollKick, 0f, 1f - Mathf.Exp(-12f * frame));

        if (combat == null || !combat.IsDead) Move(frame);
        else velocity = Vector3.zero;

        EvaluateLocalPose(frame);
        groundMaterial.SetVector("_Actor", characterRoot.position);
    }

    private void Move(float frame)
    {
        bool arsenalOpen = combat != null && combat.IsArsenalOpen;
        bool drivingCar = combat != null && combat.DrivingCar;
        Vector2 input = arsenalOpen || drivingCar
            ? Vector2.zero
            : Vector2.ClampMagnitude(new Vector2(MoveAxis(true), MoveAxis(false)), 1f);

        // Crouch: C toggles, LeftControl holds
        if (!arsenalOpen && Key(DrsKey.DuckToggle,Input.GetKeyDown(KeyCode.C))) crouchToggle = !crouchToggle;
        bool holdCrouch = !arsenalOpen && Key(DrsKey.Duck,Input.GetKey(KeyCode.LeftControl),false);
        bool aiming = combat != null && combat.IsAiming;
        bool walking = !arsenalOpen && (Key(DrsKey.Walk,Input.GetKey(KeyCode.LeftAlt) || Input.GetKey(KeyCode.RightAlt),false));
        bool wantSprint = !arsenalOpen && !walking && !aiming && grounded && input.y > 0.55f &&
            (Key(DrsKey.Sprint,Input.GetKey(KeyCode.LeftShift) || Input.GetKey(KeyCode.RightShift),false));
        if (wantSprint) crouchToggle = false;
        crouching = (crouchToggle || holdCrouch) && !wantSprint;

        // Jump (Space)
        if (!arsenalOpen && !drivingCar && grounded && Key(DrsKey.Jump,Input.GetKeyDown(KeyCode.Space)))
        {
            crouchToggle = false;
            crouching = false;
            grounded = false;
            verticalVel = 5.45f;
        }

        // Target speeds calibrated to Rob Run animation strides
        float speed;
        if (crouching) speed = aiming ? 1.25f : 1.55f;
        else if (wantSprint) speed = 5.35f;
        else if (walking) speed = 1.65f;
        else if (aiming) speed = 2.25f;
        else speed = 3.45f;
        if (combat != null) speed *= combat.MovementScale;
        float waterDepth = 0f, waterY = 0f;
        bool inWater = combat != null && combat.SampleWater(characterRoot.position, out waterDepth, out waterY);
        if (inWater)
        {
            // Shallow ankle-deep water (Koi Pond / Riacho <= 0.25m) stays brisk with crisp splashes; deep pool slows wading
            speed *= Mathf.Lerp(1f, 0.72f, Mathf.Clamp01((waterDepth - 0.14f) * 1.15f));
            if (!wasInWater)
            {
                combat.TriggerWaterSplash(new Vector3(characterRoot.position.x, waterY, characterRoot.position.z), waterDepth > 0.35f);
                waterStepTimer = 0.24f;
            }
            else if (velocity.sqrMagnitude > 0.55f)
            {
                waterStepTimer -= frame;
                if (waterStepTimer <= 0f)
                {
                    waterStepTimer = 0.20f;
                    combat.TriggerWaterSplash(new Vector3(characterRoot.position.x, waterY, characterRoot.position.z), false);
                }
            }
        }
        wasInWater = inWater;

        Quaternion camHeading = Quaternion.Euler(0f, cameraYaw, 0f);
        Vector3 targetVel = camHeading * new Vector3(input.x, 0f, input.y) * speed;
        float accel = input.sqrMagnitude > 0.001f ? (grounded ? 16f : 5.5f) : (grounded ? 21f : 2.5f);
        if (wantSprint && grounded && velocity.sqrMagnitude > .01f)
        {
            // Redirect momentum with the planted stride instead of drifting
            // sideways while the avatar has already turned.
            float angle = Vector3.SignedAngle(velocity, targetVel, Vector3.up);
            float turn = Mathf.Clamp(angle, -485f * frame, 485f * frame);
            float pace = Mathf.MoveTowards(velocity.magnitude, speed, accel * frame);
            velocity = Quaternion.AngleAxis(turn, Vector3.up) * velocity.normalized * pace;
        }
        else velocity = Vector3.MoveTowards(velocity, targetVel, accel * frame);
        if (drivingCar) velocity = Vector3.zero;

        // Character rotation: faces camera aim when armed/aiming/moving; faces run direction when sprinting!
        bool armed = combat != null && combat.ActiveWeaponIndex > 0;
        if (aiming || input.sqrMagnitude > 0.001f || (armed && Cursor.lockState == CursorLockMode.Locked))
        {
            Quaternion targetRot = camHeading;
            if (wantSprint && velocity.sqrMagnitude > .01f && Time.unscaledTime >= raiseWeaponUntil)
                targetRot = Quaternion.LookRotation(velocity);
            float turnSpeed = aiming ? 820f : 580f;
            characterRoot.rotation = Quaternion.RotateTowards(characterRoot.rotation, targetRot, turnSpeed * frame);
        }

        if (worldController != null && worldController.enabled)
        {
            if (combat != null && combat.TryGetPayloadCarry(characterRoot.position, worldController.radius, out Vector3 carry))
                worldController.Move(carry);
            bool wasGrounded = grounded;
            float capsuleHeight = crouching ? 1.34f : 1.84f;
            if (capsuleHeight < worldController.height || !Physics.SphereCast(
                characterRoot.position + Vector3.up * 1.04f, worldController.radius * 0.88f, Vector3.up, out _, 0.5f))
            {
                worldController.height = capsuleHeight;
                worldController.center = Vector3.up * (capsuleHeight * 0.5f);
            }
            float gravity = inWater ? 8.5f : 15.5f;
            verticalVel = grounded ? -3.3f : verticalVel - gravity * frame;
            Vector3 was = characterRoot.position;
            CollisionFlags flags = worldController.Move((velocity + Vector3.up * verticalVel) * frame);
            grounded = (flags & CollisionFlags.Below) != 0;
            if ((flags & CollisionFlags.Above) != 0 && verticalVel > 0f) verticalVel = 0f;
            if (grounded && !wasGrounded) landTimer = 0.18f;
            else landTimer = Mathf.Max(0f, landTimer - frame);
            if ((flags & CollisionFlags.Sides) != 0 && frame > 0f)
            {
                Vector3 motion = (characterRoot.position - was) / frame;
                velocity = new Vector3(motion.x, 0f, motion.z);
            }
        }
        else MoveInTraining(frame);

        crouchWeight = Mathf.MoveTowards(crouchWeight, crouching ? 1f : 0f, frame / 0.18f);
        aimWeight = Mathf.MoveTowards(aimWeight, aiming ? 1f : 0f, frame / 0.18f);
        sprintWeight = Mathf.MoveTowards(sprintWeight, wantSprint ? 1f : 0f, frame * 6f);
    }

    private void MoveInTraining(float frame)
    {
        Vector3 pos = characterRoot.position + velocity * frame;
        if (!grounded)
        {
            verticalVel -= 15.5f * frame;
            pos.y += verticalVel * frame;
            if (pos.y <= 0f)
            {
                pos.y = 0f;
                verticalVel = 0f;
                grounded = true;
                landTimer = 0.18f;
            }
        }
        else if (landTimer > 0f)
        {
            landTimer = Mathf.Max(0f, landTimer - frame);
        }

        pos.x = Mathf.Clamp(pos.x, -235f, 235f);
        pos.z = Mathf.Clamp(pos.z, -235f, 235f);
        characterRoot.position = pos;

    }

    private void EvaluateLocalPose(float frame)
    {
        SandboxCombatant state = combat != null ? combat.LocalState : null;
        WeaponSpec spec = combat != null ? combat.ActiveSpec : SandboxWeaponCatalog.Get(0);
        int stance = spec != null ? spec.stance : 0;
        bool reloading = combat != null && combat.IsReloading;
        bool swapping = combat != null && combat.IsSwapping;
        bool meleeing = combat != null && combat.IsMeleeing;
        float weaponAim = UpdateWeaponPose(frame, reloading || swapping || meleeing);

        var animState = new SandboxAnimState
        {
            LocalVelocity = characterRoot.InverseTransformDirection(velocity),
            Stance = stance,
            AimWeight = weaponAim,
            CrouchWeight = crouchWeight,
            SprintWeight = sprintWeight,
            Grounded = grounded,
            VerticalVel = verticalVel,
            LandTimer = landTimer,
            Reloading = reloading,
            ReloadClip = spec != null ? spec.reloadClip : null,
            ReloadNormalized = combat != null ? combat.ReloadNormalized : 0f,
            Swapping = swapping,
            SwapStance = combat != null ? combat.SwapVisualStance : stance,
            SwapNormalized = combat != null ? combat.SwapNormalized : 0f,
            Meleeing = meleeing,
            MeleeCombo = combat != null ? combat.MeleeCombo : 0,
            MeleeElapsed = combat != null ? combat.MeleeElapsed : 0f,
        };

        animGraph.Evaluate(animState, frame);

        // Spine & Head vertical pitch tracking (Rob Run ApplySpineDeformations + HeadManualControl)
        float spineWeight = 0f;
        if (stance > 0 && !swapping && !meleeing)
        {
            float baseTrack = reloading ? 0f : Mathf.Lerp(0.20f, 1f, weaponAim);
            spineWeight = baseTrack * (1f - sprintWeight * (1f - weaponAim));
        }
        retargeter.Apply(frame, cameraPitch, spineWeight, grounded);
        FinishPose(state, animState, combat == null || !combat.IsDead, frameTurnDelta, frame);
    }

    internal void Spawn(SandboxCombatant state)
    {
        velocity = Vector3.zero;
        retargeter.ResetActions();
        weaponView.ResetMotion();
        leftHandIKWeight = landTimer = 0f;
        raiseWeaponUntil = shotAimWeight = 0f;
        pendingShotPoints = null;
        pendingShotBodies = null;
        verticalVel = 0f;
        grounded = true;
        crouchToggle = crouching = false;
        bool hadController = worldController != null && worldController.enabled;
        if (hadController) worldController.enabled = false;
        characterRoot.SetPositionAndRotation(new Vector3(state.x, state.y, state.z), Quaternion.Euler(0f, state.yaw, 0f));
        if (hadController) worldController.enabled = true;
        if (!remote)
        {
            cameraYaw = state.yaw;
            cameraPitch = 8f;
            camRecoilPitch = camRecoilYaw = camFovKick = camRollKick = 0f;
            PlaceCamera(1f);
        }
    }

    internal void ApplyAuthoritativeMotion(SandboxCombatant state)
    {
        velocity = Vector3.zero;
        bool hadController = worldController != null && worldController.enabled;
        if (hadController) worldController.enabled = false;
        characterRoot.position = new Vector3(state.x, state.y, state.z);
        if (hadController) worldController.enabled = true;
    }

    internal void ApplyRemoteCombatant(SandboxCombatant state, bool fired, bool swung)
    {
        remoteState = state;
        SelectCharacter(state.character);
        bool visible = state.hp > 0;
        if (character != null) character.SetActive(visible);
        weaponView.SetActiveWeapon(state.weapon);
        weaponView.SetHolsteredWeapon(state.holster);

        WeaponSpec spec = SandboxWeaponCatalog.Get(state.weapon);
        if (state.reload > 0f && spec != null) remoteReloadTotal = Mathf.Max(0.8f, spec.reloadSeconds);
        if (fired && spec != null)
        {
            Quaternion aimRot = Quaternion.Euler(state.pitch, state.yaw, 0f);
            Vector3 origin = characterRoot.position + Vector3.up * (state.crouching ? 1.0f : 1.42f);
            Vector3 end = origin + (aimRot * Vector3.forward) * Mathf.Clamp(state.range > 0.5f ? state.range : spec.range, 1.5f, 90f);
            QueueShotEffects(spec, new[] { end }, new[] { false });
        }
        if (swung) remoteMeleeAt = Time.unscaledTime;
    }

    internal void TickRemote(SandboxCombatant state, float dt)
    {
        if (state == null || !ready) return;
        remoteState = state;
        float frame = Mathf.Min(dt, 0.045f);

        Vector3 target = new Vector3(state.x, state.y, state.z);
        Vector3 old = characterRoot.position;
        characterRoot.position = Vector3.Lerp(old, target, 1f - Mathf.Exp(-14f * frame));
        Vector3 observed = (characterRoot.position - old) / Mathf.Max(frame, 0.001f);
        Vector3 flatObs = new Vector3(observed.x, 0f, observed.z);
        velocity = Vector3.Lerp(velocity, Vector3.ClampMagnitude(flatObs, 6f), 1f - Mathf.Exp(-17f * frame));
        characterRoot.rotation = Quaternion.Slerp(characterRoot.rotation, Quaternion.Euler(0f, state.yaw, 0f), Mathf.Clamp01(14f * frame));

        crouchWeight = Mathf.MoveTowards(crouchWeight, state.crouching ? 1f : 0f, frame / 0.18f);
        aimWeight = Mathf.MoveTowards(aimWeight, state.aiming ? 1f : 0f, frame / 0.18f);
        sprintWeight = Mathf.InverseLerp(3.6f, 5.1f, velocity.magnitude);
        landTimer = state.grounded && !grounded ? .18f : Mathf.Max(0f, landTimer-frame);
        grounded = state.grounded;

        WeaponSpec spec = SandboxWeaponCatalog.Get(state.weapon);
        int stance = spec != null ? spec.stance : 0;
        bool reloading = state.reload > 0.01f && state.weapon > 0;
        float reloadNorm = reloading ? Mathf.Clamp01(1f - state.reload / Mathf.Max(0.5f, remoteReloadTotal)) : 0f;
        float meleeElapsed = Time.unscaledTime - remoteMeleeAt;
        bool meleeing = meleeElapsed >= 0f && meleeElapsed < 0.58f;
        float weaponAim = UpdateWeaponPose(frame, reloading || meleeing);

        var animState = new SandboxAnimState
        {
            LocalVelocity = characterRoot.InverseTransformDirection(velocity),
            Stance = stance,
            AimWeight = weaponAim,
            CrouchWeight = crouchWeight,
            SprintWeight = sprintWeight,
            Grounded = grounded,
            VerticalVel = observed.y,
            LandTimer = landTimer,
            Reloading = reloading,
            ReloadClip = spec != null ? spec.reloadClip : null,
            ReloadNormalized = reloadNorm,
            Meleeing = meleeing,
            MeleeElapsed = meleeElapsed,
        };

        animGraph.Evaluate(animState, frame);
        float spineW = stance > 0 && !meleeing && !reloading ? Mathf.Lerp(0.20f, 1f, weaponAim) * (1f - sprintWeight * (1f - weaponAim)) : 0f;
        retargeter.Apply(frame, state.pitch, spineW, grounded);
        FinishPose(state, animState, state.hp > 0, Vector2.zero, frame);
    }

    private void FinishPose(SandboxCombatant state, in SandboxAnimState pose, bool visible, Vector2 turn, float frame)
    {
        bool busy = pose.Reloading || pose.Swapping || pose.Meleeing;
        float gesture = retargeter.ApplyActions(state, frame, busy);
        if (!busy && pose.Stance > 0 && !retargeter.Rolling && pose.AimWeight > .001f)
        {
            Quaternion aim = remote ? Quaternion.Euler(state.pitch, state.yaw, 0f)
                : Quaternion.Euler(cameraPitch, cameraYaw, 0f);
            retargeter.AlignBarrel(aim * Vector3.forward, pose.AimWeight);
        }
        float grip = visible && pose.Stance > 0 && !busy
            ? 1f - Mathf.SmoothStep(0f, 1f, sprintWeight) * (1f - pose.AimWeight) : 0f;
        leftHandIKWeight = pose.Reloading ? 0f : Mathf.MoveTowards(leftHandIKWeight, grip, frame * 12f);
        if (!busy && shotAimWeight >= .99f) leftHandIKWeight = grip;
        weaponView.UpdatePlacement(retargeter, visible, pose.Reloading, pose.ReloadNormalized,
            pose.AimWeight, turn, leftHandIKWeight, frame);
        weaponView.ApplySupportGrip(retargeter, pose.AimWeight, leftHandIKWeight * (1f - gesture));
        PlayShotEffects(visible);
    }

    private void LateUpdate()
    {
        UpdateOverlay();
        if (remote || showingMenu) return;
        PlaceCamera(1f - Mathf.Exp(-15f * Time.deltaTime));
        combat?.SyncCameraAtmosphere(followCamera.transform.position);
    }

    private void PlaceCamera(float blend)
    {
        // Smooth shoulder switch (Rob Run ShoulderSwitchCurve ~0.2s)
        shoulderBlend = Mathf.MoveTowards(shoulderBlend, shoulderSide, Time.deltaTime * 10f);

        float effPitch = Mathf.Clamp(cameraPitch - camRecoilPitch, -58f, 62f);
        float effYaw = cameraYaw + camRecoilYaw;
        Quaternion orbit = Quaternion.Euler(effPitch, effYaw, camRollKick * Pref.shake/100f);

        // Prototype camera heights: PlayerCameraRoot=1.55m standing, CloseToGround=0.98m crouching
        float pivotHeight = Mathf.Lerp(1.54f, 1.02f, crouchWeight);
        Vector3 pivot = characterRoot.position + Vector3.up * pivotHeight;

        WeaponSpec spec = combat != null ? combat.ActiveSpec : SandboxWeaponCatalog.Get(0);
        float aimFov = spec != null && spec.fovAim > 10f ? spec.fovAim : 46f;
        float baseFov = Pref.fov + 5f * sprintWeight * Pref.shake/100f;
        float targetFov = Mathf.Lerp(baseFov, aimFov, aimWeight) + camFovKick * Pref.shake/100f;

        float sideOffset = Mathf.Lerp(0.54f, 0.46f, aimWeight) * shoulderBlend;
        float backDist = Mathf.Lerp(cameraDistance, 1.85f, aimWeight);
        Vector3 desiredPos = pivot + orbit * new Vector3(sideOffset, 0.04f, -backDist);
        if (combat != null && combat.TryGetCar(out Transform car))
        {
            pivot = car.position + Vector3.up * 0.53f;
            desiredPos = pivot + orbit * new Vector3(0f, 0.8f, -3.75f);
        }
        if (combat != null && combat.HasMap)
        {
            Vector3 boom = desiredPos - pivot;
            if (Physics.SphereCast(pivot, 0.17f, boom.normalized, out RaycastHit wall, boom.magnitude))
                desiredPos = pivot + boom.normalized * Mathf.Max(0.12f, wall.distance - 0.08f);
        }
        else if (desiredPos.y < 0.24f) desiredPos.y = 0.24f;

        followCamera.transform.position = Vector3.Lerp(followCamera.transform.position, desiredPos, blend);
        followCamera.transform.rotation = Quaternion.Slerp(followCamera.transform.rotation, orbit, blend);
        followCamera.fieldOfView = Mathf.Lerp(followCamera.fieldOfView, targetFov, blend);
    }

    private void OnApplicationFocus(bool focused)
    {
        if (!remote && !focused) Cursor.lockState = CursorLockMode.None;
    }

    private void OnDestroy()
    {
        if (!remote) Cursor.lockState = CursorLockMode.None;
        animGraph?.Dispose();
        weaponView?.Dispose();
        Destroy(characterMaterial);
        Destroy(groundMesh);
        Destroy(groundMaterial);
    }

    private void OnGUI()
    {
        if (remote || showingMenu) return;
        if (label == null)
        {
            label = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleLeft };
            button = new GUIStyle(label)
            {
                alignment = TextAnchor.MiddleCenter,
                fontStyle = FontStyle.Bold,
                fontSize = 13,
                normal = { textColor = Ink },
                hover = { textColor = Ink },
                active = { textColor = Ink }
            };
        }

        float scale = Mathf.Min(Screen.width/850f, Screen.height/475f, Screen.width/960f * Pref.hud/100f);
        var oldColor=GUI.color;
        if(Cursor.lockState==CursorLockMode.Locked) GUI.color=new Color(1,1,1,Pref.opacity/100f);
        Matrix4x4 previous = GUI.matrix;
        GUI.matrix = Matrix4x4.Scale(new Vector3(scale, scale, 1f));
        float height = Screen.height / scale;
        float width = Screen.width / scale;

        // Top-left identity card
        Fill(new Rect(20f, 18f, 196f, 58f), Ink);
        Text(new Rect(32f, 21f, 174f, 26f), "TheDrs", 22, Paper);
        string posture = crouching ? "Agachado" : sprintWeight > 0.5f ? "Corrida" : (combat != null && combat.IsAiming ? "Mirando" : "Em pé");
        Text(new Rect(32f, 48f, 174f, 20f), $"{CharacterNames[selected]}  ·  {posture}", 12, Mint);

        if(Pref.tips)
        {
        Fill(new Rect(20f, height - 54f, width - 40f, 38f), Ink);
        Text(new Rect(30f, height - 53f, width - 56f, 18f),
            Pref.moveHint ?? "WASD mover  ·  Shift correr  ·  C/Ctrl agachar  ·  Espaço pular  ·  1/2/3 personagem  ·  T trocar ombro", 12, Paper);
        Text(new Rect(30f, height - 35f, width - 56f, 18f),
            Pref.fireHint ?? "LMB atirar  ·  RMB mirar  ·  R recarregar  ·  G trocar arma  ·  M modo de tiro  ·  H guardar  ·  Tab arsenal  ·  V golpe", 12, Mint);

        }
        combat?.Draw(width, height);

        // Top-right quick buttons when cursor unlocked
        if (Cursor.lockState != CursorLockMode.Locked)
        {
            if (Action(new Rect(width - 196f, 18f, 176f, 34f), "Ativar câmera"))
                Cursor.lockState = CursorLockMode.Locked;
            if (Action(new Rect(width - 196f, 58f, 176f, 30f), "Arsenal (17 armas)"))
                combat?.ToggleArsenalFromButton();
            if (Action(new Rect(width - 196f, 94f, 176f, 30f), combat != null && combat.ActiveWeaponIndex > 0 ? "Guardar arma (H)" : "Sacar arma (H)"))
                combat?.ToggleHolster();
            if (combat?.CustomMatch!=true && Action(new Rect(width - 196f, 130f, 176f, 30f), "Trocar personagem"))
                SelectCharacter((selected + 1) % CharacterNames.Length);
#if UNITY_WEBGL && !UNITY_EDITOR
            if (combat?.CustomMatch==true)
            {
                if(Action(new Rect(width-196f,130f,176f,30f),"Sala da partida")) DrsMenuEvent("room");
            }
            else if (!leaving && Action(new Rect(width - 196f,166f,176f,30f),"Menu principal"))
                StartCoroutine(ReturnToMenu());
            if(CustomInput && Action(new Rect(width-196f,202f,176f,30f),"Configurações")) DrsMenuEvent("settings");
#endif
        }

        GUI.color=oldColor;
        GUI.matrix = previous;
    }

    private bool Action(Rect area, string copy)
    {
        Fill(area, area.Contains(Event.current.mousePosition) ? Paper : Mint);
        return GUI.Button(area, copy, button);
    }

    private void Text(Rect area, string copy, int size, Color color)
    {
        label.fontSize = size;
        label.normal.textColor = color;
        GUI.Label(area, copy, label);
    }

    private static void Fill(Rect area, Color color)
    {
        Color old = GUI.color;
        GUI.color = color;
        GUI.DrawTexture(area, Texture2D.whiteTexture);
        GUI.color = old;
    }
}
