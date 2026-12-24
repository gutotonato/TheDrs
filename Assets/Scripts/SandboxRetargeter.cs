using System.Collections.Generic;
using UnityEngine;

internal sealed class SandboxRetargeter
{
    private readonly struct Joint
    {
        public readonly Transform Source;
        public readonly Transform Target;
        public readonly Quaternion Offset;
        public readonly JointLimit Limit;

        public Joint(Transform source, Transform target, Quaternion offset, JointLimit limit)
        {
            Source = source;
            Target = target;
            Offset = offset;
            Limit = limit;
        }
    }

    private readonly struct JointLimit
    {
        private readonly Quaternion rest;
        private readonly Vector3 axis;
        private readonly float twistLimit;
        private readonly float swingLimit;

        public JointLimit(Transform bone, Vector3 direction, float twistLimit, float swingLimit)
        {
            rest = bone.localRotation;
            axis = bone.InverseTransformDirection(direction).normalized;
            this.twistLimit = twistLimit;
            this.swingLimit = swingLimit;
        }

        public void Apply(Transform bone)
        {
            if (twistLimit <= 0f || axis == Vector3.zero) return;
            Quaternion delta = Quaternion.Inverse(rest) * bone.localRotation;
            float alongAxis = Vector3.Dot(new Vector3(delta.x, delta.y, delta.z), axis);
            float twist = Mathf.DeltaAngle(0f, 2f * Mathf.Atan2(alongAxis, delta.w) * Mathf.Rad2Deg);
            Quaternion swing = delta * Quaternion.Inverse(Quaternion.AngleAxis(twist, axis));
            if (swingLimit < 180f) swing = Quaternion.RotateTowards(Quaternion.identity, swing, swingLimit);
            bone.localRotation = rest * swing * Quaternion.AngleAxis(Mathf.Clamp(twist, -twistLimit, twistLimit), axis);
        }
    }

    private readonly struct Bind
    {
        public readonly Transform Bone;
        public readonly Vector3 Position;
        public readonly Quaternion Rotation;

        public Bind(Transform root, Transform bone)
        {
            Bone = bone;
            Position = root.InverseTransformPoint(bone.position);
            Rotation = Quaternion.Inverse(root.rotation) * bone.rotation;
        }
    }

    private static readonly string[] SourceFingers = { "thumb", "index", "middle", "ring", "pinky" };
    private static readonly string[] ModelFingers = { "Thumb", "Index", "Middle", "Ring", "Pinky" };
    private static readonly string[] ContactBones = { "LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase" };
    // Exact Maya-to-Unity weapon & magazine joint basis from Player_Man.prefab
    private static readonly Quaternion SubJointBasis = new Quaternion(0.5f, -0.5f, 0.5f, 0.5f);

    private readonly Transform root;
    private readonly Dictionary<string, Bind> source;
    private readonly List<Joint> joints = new List<Joint>();
    private readonly Vector3[] restContacts = new Vector3[ContactBones.Length];
    private readonly Transform driverRightHand;
    private readonly Transform weaponSubJoint;
    private readonly Transform magazineSubJoint;
    private readonly float driverForearmLen;

    private Transform[] contacts;
    private Transform visualRoot;
    private Transform hips;
    private Transform spine;
    private Transform spine1;
    private Quaternion spine1Rest;
    private Transform spine2;
    private Transform neck;
    private Transform head;
    private Quaternion visualRotation;
    private Transform rightArm, rightForeArm;
    private Transform rightShoulder, leftShoulder;
    private Quaternion rollRotation = Quaternion.identity;
    private Transform leftThigh, rightThigh, leftShin, rightShin;
    private Transform rightHand;
    private Transform leftArm;
    private Transform leftForeArm;
    private Transform leftHand;
    private JointLimit leftArmLimit;
    private JointLimit leftForearmLimit;

    private Quaternion rightHandOffset = Quaternion.identity;
    private Quaternion hipsRestInv = Quaternion.identity;
    private Quaternion spine2RestInv = Quaternion.identity;
    private Vector3 hipRest;
    private Vector3 visualRest;
    private float grounding;
    private float hipScale;
    private float armScale = 1f;

    public Transform RightHandBone => rightHand;
    public Transform HeadBone => head;

    public SandboxRetargeter(Transform root, Transform driver)
    {
        this.root = root;
        source = ReadBind(root, driver);

        if (source.TryGetValue("R_arm_3_jnt", out Bind rHand)) driverRightHand = rHand.Bone;
        if (source.TryGetValue("R_arm_2_jnt", out Bind rFore) && driverRightHand != null)
            driverForearmLen = Mathf.Max(0.15f, Vector3.Distance(rFore.Position, rHand.Position));
        else
            driverForearmLen = 0.285f;

        if (source.TryGetValue("Weapone1_jnt", out Bind wJoint))
        {
            var sub = new GameObject("WeaponSubJoint").transform;
            sub.SetParent(wJoint.Bone, false);
            sub.localPosition = Vector3.zero;
            sub.localRotation = SubJointBasis;
            weaponSubJoint = sub;
        }
        if (source.TryGetValue("Magazine1_jnt", out Bind mJoint))
        {
            var sub = new GameObject("MagazineSubJoint").transform;
            sub.SetParent(mJoint.Bone, false);
            sub.localPosition = Vector3.zero;
            sub.localRotation = SubJointBasis;
            magazineSubJoint = sub;
        }
    }

    public void SetModel(Transform visual, SkinnedMeshRenderer renderer)
    {
        ResetActions();
        visualRoot = visual;
        Dictionary<string, Bind> initial = ReadBind(root, visual);
        Vector3 toes = (initial["LeftToeBase"].Position - initial["LeftFoot"].Position)
            + (initial["RightToeBase"].Position - initial["RightFoot"].Position);
        float facing = Mathf.Atan2(toes.x, toes.z) * Mathf.Rad2Deg;
        visual.localRotation = Quaternion.Euler(0f, -facing, 0f);

        Bounds surface = renderer.bounds;
        const float referenceHeight = 1.78f;
        float scale = referenceHeight / Mathf.Max(0.001f, surface.size.y);
        visual.localScale = Vector3.one * scale;
        Vector3 pelvis = root.InverseTransformPoint(initial["Hips"].Bone.position);
        float floor = root.InverseTransformPoint(surface.min).y;
        visual.localPosition = new Vector3(-pelvis.x, -floor * scale, -pelvis.z);
        visualRest = visual.localPosition;
        visualRotation = visual.localRotation;

        Dictionary<string, Bind> target = ReadBind(root, visual);
        hips = target["Hips"].Bone;
        rightShoulder = target["RightShoulder"].Bone;
        leftShoulder = target["LeftShoulder"].Bone;
        rightArm = target["RightArm"].Bone;
        rightForeArm = target["RightForeArm"].Bone;
        leftThigh = target["LeftUpLeg"].Bone;
        rightThigh = target["RightUpLeg"].Bone;
        leftShin = target["LeftLeg"].Bone;
        rightShin = target["RightLeg"].Bone;
        hipRest = target["Hips"].Position;
        hipsRestInv = Quaternion.Inverse(target["Hips"].Rotation);
        hipScale = Mathf.Clamp(hipRest.y / source["M_spine_1_jnt"].Position.y, 0.6f, 1.4f);

        target.TryGetValue("Spine", out Bind sp0); spine = sp0.Bone;
        target.TryGetValue("Spine1", out Bind sp1); spine1 = sp1.Bone;
        spine1Rest = spine1 != null ? spine1.localRotation : Quaternion.identity;
        if (target.TryGetValue("Spine2", out Bind sp2))
        {
            spine2 = sp2.Bone;
            spine2RestInv = Quaternion.Inverse(sp2.Rotation);
        }
        target.TryGetValue("Neck", out Bind nk); neck = nk.Bone;
        target.TryGetValue("Head", out Bind hd); head = hd.Bone;
        target.TryGetValue("RightHand", out Bind rh); rightHand = rh.Bone;
        target.TryGetValue("LeftArm", out Bind la); leftArm = la.Bone;
        target.TryGetValue("LeftForeArm", out Bind lf); leftForeArm = lf.Bone;
        target.TryGetValue("LeftHand", out Bind lh); leftHand = lh.Bone;

        if (target.TryGetValue("RightForeArm", out Bind rf) && rightHand != null)
            armScale = Mathf.Clamp(Vector3.Distance(rf.Position, rh.Position) / driverForearmLen, 0.85f, 1.18f);
        else
            armScale = 1f;

        contacts = new Transform[ContactBones.Length];
        for (int i = 0; i < contacts.Length; i++)
        {
            contacts[i] = target[ContactBones[i]].Bone;
            restContacts[i] = target[ContactBones[i]].Position;
        }

        joints.Clear();
        grounding = 0f;
        rightHandOffset = Quaternion.identity;
        leftArmLimit = leftForearmLimit = default;
        Add(target, "M_spine_1_jnt", "Hips", "M_spine_2_jnt", "Spine");
        Add(target, "M_spine_2_jnt", "Spine", "M_spine_3_jnt", "Spine1");
        Add(target, "M_spine_3_jnt", "Spine2", "M_neck_jnt", "Neck");
        Add(target, "M_neck_jnt", "Neck", "M_head_1_jnt", "Head");
        Add(target, "M_head_1_jnt", "Head", "M_head_2_jnt", "HeadTop_End");
        AddSide(target, "L", "Left");
        AddSide(target, "R", "Right");
    }

    public void Apply(float frame, float aimPitchDeg = 0f, float spineAimWeight = 0f, bool grounded = true)
    {
        if (visualRoot == null) return;
        rollRotation = Quaternion.identity;
        visualRoot.localRotation = visualRotation;
        visualRoot.localPosition = visualRest;
        // Spine1 has no donor joint of its own. Aim must start from its bind rotation each frame.
        if (spine1 != null) spine1.localRotation = spine1Rest;
        Bind sourceHips = source["M_spine_1_jnt"];
        Vector3 shift = root.InverseTransformPoint(sourceHips.Bone.position) - sourceHips.Position;
        hips.position = root.TransformPoint(hipRest + shift * hipScale);
        for (int i = 0; i < joints.Count; i++)
        {
            Joint pair = joints[i];
            pair.Target.rotation = pair.Source.rotation * pair.Offset;
            pair.Limit.Apply(pair.Target);
        }

        if (grounded)
        {
            float lowestContact = float.PositiveInfinity;
            for (int i = 0; i < contacts.Length; i++)
            {
                float contact = root.InverseTransformPoint(contacts[i].position).y - restContacts[i].y;
                lowestContact = Mathf.Min(lowestContact, contact);
            }
            float floorOffset = Mathf.Clamp(-lowestContact, -0.23f, 0.23f);
            grounding = Mathf.Lerp(grounding, floorOffset, 1f - Mathf.Exp(-24f * frame));
        }
        else
        {
            grounding = Mathf.Lerp(grounding, 0f, 1f - Mathf.Exp(-12f * frame));
        }
        visualRoot.localPosition = visualRest + Vector3.up * grounding;

        // Prototype-style vertical spine & head aiming deformation (Player_Man TorsoDeformation + HeadManualControl)
        if (spineAimWeight > 0.001f && Mathf.Abs(aimPitchDeg) > 0.01f)
        {
            Vector3 pitchAxis = root.right;
            float total = Mathf.Clamp(aimPitchDeg, -52f, 52f) * Mathf.Clamp01(spineAimWeight);
            RotateAroundAxis(spine, pitchAxis, total * 0.20f);
            RotateAroundAxis(spine1, pitchAxis, total * 0.26f);
            RotateAroundAxis(spine2, pitchAxis, total * 0.32f);
            RotateAroundAxis(neck, pitchAxis, total * 0.11f);
            RotateAroundAxis(head, pitchAxis, total * 0.11f);
        }
    }

    private static void RotateAroundAxis(Transform bone, Vector3 worldAxis, float degrees)
    {
        if (bone == null || Mathf.Abs(degrees) < 0.001f) return;
        bone.rotation = Quaternion.AngleAxis(degrees, worldAxis) * bone.rotation;
    }

    /// <summary>
    /// Transfers Rob Run's animated WeaponSubJoint pose onto the custom character's post-spine-pitch RightHand.
    /// </summary>
    public bool TryGetWeaponSocket(out Vector3 position, out Quaternion rotation)
    {
        if (rightHand == null || driverRightHand == null || weaponSubJoint == null)
        {
            position = rightHand != null ? rightHand.position : root.position + Vector3.up * 1.25f;
            rotation = root.rotation;
            return false;
        }

        // Exact world rotation delta between animated driver hand and retargeted (+ spine-pitched) custom hand
        Quaternion handDelta = rightHand.rotation * Quaternion.Inverse(rightHandOffset) * Quaternion.Inverse(driverRightHand.rotation);
        Vector3 offsetInDriver = weaponSubJoint.position - driverRightHand.position;
        position = rightHand.position + handDelta * (offsetInDriver * armScale);
        rotation = handDelta * weaponSubJoint.rotation;
        return true;
    }

    /// <summary>
    /// Returns MagazineSubJoint pose relative to WeaponSubJoint (exact Rob Run reload magazine motion).
    /// </summary>
    public bool TryGetMagazineInWeaponSpace(out Vector3 localPos, out Quaternion localRot)
    {
        if (weaponSubJoint == null || magazineSubJoint == null)
        {
            localPos = Vector3.zero;
            localRot = Quaternion.identity;
            return false;
        }
        localPos = weaponSubJoint.InverseTransformPoint(magazineSubJoint.position);
        localRot = Quaternion.Inverse(weaponSubJoint.rotation) * magazineSubJoint.rotation;
        return true;
    }

    /// <summary>
    /// Computes tactical holster socket on back (Spine2) for rifles/SMGs/shotguns or right hip (Hips) for pistols.
    /// </summary>
    public bool TryGetHolsterSocket(int stance, out Vector3 position, out Quaternion rotation)
    {
        if (stance == 1 && hips != null)
        {
            Quaternion hipFrame = hips.rotation * hipsRestInv;
            position = hips.position + hipFrame * new Vector3(0.205f, -0.045f, 0.015f);
            rotation = hipFrame * Quaternion.Euler(86f, 8f, -6f);
            return true;
        }

        if (spine2 != null)
        {
            Quaternion chestFrame = spine2.rotation * spine2RestInv;
            position = spine2.position + chestFrame * new Vector3(-0.07f, 0.04f, -0.205f);
            rotation = chestFrame * Quaternion.Euler(138f, -88f, -12f);
            return true;
        }

        position = root.position + Vector3.up * 1.2f - root.forward * 0.2f;
        rotation = root.rotation;
        return false;
    }

    private float drink, brace, reflux, charge, gestureTime, previousE, previousF;
    private float rollTime, lastDodge, rollYaw;
    private int gesture;
    private bool initialized;
    public bool Rolling => rollTime > 0f;

    public void ResetActions()
    {
        initialized = false;
        drink = brace = reflux = charge = gestureTime = rollTime = lastDodge = 0f;
    }

    // The server owns ability timing. Interpolate the pose between snapshots.
    public float ApplyActions(SandboxCombatant state, float dt, bool busy)
    {
        if (state == null || state.hp <= 0) { ResetActions(); return 0f; }
        if (state.dodge > lastDodge + .05f)
        {
            rollTime = .4f * state.dodge;
            rollYaw = state.dodgeYaw;
        }
        else rollTime = Mathf.Max(0f, rollTime - dt);
        lastDodge = state.dodge;
        if (Rolling)
        {
            Roll(1f - rollTime / .4f, rollYaw);
            return 1f;
        }

        if (initialized && state.character == 0 && state.cooldownE > previousE + 1f)
        {
            gesture = 1; // Camera to eye
            gestureTime = .55f;
        }
        if (initialized && state.character != 1 && state.cooldownF > previousF + 1f)
        {
            gesture = state.character == 0 ? 2 : 3; // Neosoro or can throw
            gestureTime = .55f;
        }
        initialized = true;
        previousE = state.cooldownE;
        previousF = state.cooldownF;
        gestureTime = busy ? 0f : Mathf.Max(0f, gestureTime - dt);
        float phase = 1f - gestureTime / .55f;
        float pulse = Mathf.SmoothStep(0, 1, phase/.28f) * Mathf.SmoothStep(0, 1, (1f-phase)/.45f);
        drink = Mathf.MoveTowards(drink, state.drink && !busy ? 1f : 0f, dt*4f);
        brace = Mathf.MoveTowards(brace, state.rapid ? 1f : 0f, dt*6f);
        reflux = Mathf.MoveTowards(reflux, state.reflux ? 1f : 0f, dt*4f);
        charge = Mathf.MoveTowards(charge, state.goat ? 1f : 0f, dt*4f);
        float sip = Mathf.SmoothStep(0, 1, drink);
        float throwBlend = gesture == 3 ? pulse : 0f;
        float swing = Mathf.SmoothStep(0, 1, (phase-.18f)/.32f);
        RotateAroundAxis(spine, root.right, 5f*brace + 12f*charge + 16f*reflux - 5f*sip);
        RotateAroundAxis(spine2, root.up, throwBlend * Mathf.Lerp(-18f, 22f, swing));
        RotateAroundAxis(neck, root.right, -15f*sip - 8f*reflux - 4f*brace + 6f*charge);
        float hand = Mathf.Max(sip, pulse);
        if (hand > .001f)
        {
            Vector3 offset = new Vector3(-.09f, -.035f, .17f);
            if (pulse > sip && gesture == 1) offset = new Vector3(-.115f, .045f, .18f);
            Vector3 target = head.position + root.rotation * offset;
            if (throwBlend > sip)
                target = leftArm.position + root.rotation * Vector3.Lerp(
                    new Vector3(-.17f,.22f,-.13f), new Vector3(.12f,.08f,.49f), swing);
            SolveLeftHandIK(target, hand);
        }
        return hand;
    }

    private void Roll(float t, float yaw)
    {
        float tuck = Mathf.SmoothStep(0f, 1f, t/.24f) * Mathf.SmoothStep(0f, 1f, (1f-t)/.27f);
        RotateAroundAxis(spine, root.right, 26f*tuck);
        RotateAroundAxis(spine1, root.right, 22f*tuck);
        RotateAroundAxis(neck, root.right, 32f*tuck);
        void Fold(Transform bone, Transform child, Vector3 direction)
        {
            Quaternion delta = Quaternion.FromToRotation(child.position-bone.position, root.rotation*direction);
            bone.rotation = Quaternion.Slerp(Quaternion.identity, delta, tuck) * bone.rotation;
        }
        Fold(leftThigh, leftShin, new Vector3(-.24f,.26f,1f));
        Fold(rightThigh, rightShin, new Vector3(.24f,-.18f,1f));
        Fold(leftShin, contacts[0], new Vector3(0,-.65f,-1f));
        Fold(rightShin, contacts[1], new Vector3(0,-1f,-.76f));
        SolveLeftHandIK(spine2.position + root.rotation * new Vector3(-.22f,.08f,.16f), tuck);
        SolveArm(rightArm, rightForeArm, rightHand,
            spine2.position + root.rotation * new Vector3(.22f,.06f,.2f), tuck, 1f);

        Vector3 axis = Quaternion.Euler(0f, yaw, 0f) * Vector3.right;
        Quaternion turn = Quaternion.AngleAxis(360f * Mathf.SmoothStep(0, 1, t), axis);
        rollRotation = turn;
        Vector3 pivot = hips.position + root.forward * (.19f*tuck);
        visualRoot.SetPositionAndRotation(pivot + turn * (visualRoot.position-pivot), turn * visualRoot.rotation);
        float floor = Mathf.Min(head.position.y-.17f, hips.position.y-.14f);
        floor = Mathf.Min(floor, Mathf.Min(leftShin.position.y, rightShin.position.y)-.09f);
        floor = Mathf.Min(floor, Mathf.Min(leftArm.position.y, rightArm.position.y)-.1f);
        foreach (var foot in contacts) floor = Mathf.Min(floor, foot.position.y-.055f);
        visualRoot.position += root.up * ((root.position.y-floor)*tuck);
    }

    public void AlignBarrel(Vector3 direction, float aim)
    {
        if (!spine || !spine2 || !TryGetWeaponSocket(out _, out Quaternion rotation)) return;
        // Cancel residual pelvic twist and banking from the locomotion clip.
        Quaternion delta = Quaternion.FromToRotation(rotation * Vector3.forward, direction);
        float blend = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.45f, 1f, aim));
        Quaternion correction = Quaternion.RotateTowards(Quaternion.identity, delta, 65f);
        spine.rotation = Quaternion.Slerp(Quaternion.identity, correction, .45f * blend) * spine.rotation;
        spine2.rotation = Quaternion.Slerp(Quaternion.identity, correction, .55f * blend) * spine2.rotation;
    }

    // Seat a lowered long gun against the shoulder rather than swinging its
    // butt outwards around the trigger hand. Keep the animated ADS and pitch.
    public void LowReady(ref Vector3 socket, ref Quaternion rotation, float length, float aim, float weight)
    {
        if (weight <= .001f || Rolling || spine2 == null) return;
        float lowered = 1f - Mathf.SmoothStep(0f, 1f, aim);
        if (length < .1f)
        {
            // Lead with the muzzle as the pistol rises from the side.
            float lift = 4f * aim * (1f - aim) * weight;
            Vector3 ready = spine2.position + root.rotation * new Vector3(.13f, -.095f, .35f);
            socket = Vector3.Lerp(socket, ready, lift);
            rotation = Quaternion.Slerp(rotation, root.rotation * Quaternion.Euler(28f, 0f, 2f), lift);
            return;
        }
        float longStock = Mathf.InverseLerp(.34f, .41f, length);
        float blend = weight * Mathf.Lerp(lowered, 1f - Mathf.SmoothStep(0f, 1f,
            Mathf.InverseLerp(.5f, 1f, aim)), longStock);
        Quaternion readyRotation = root.rotation * Quaternion.Euler(24f - 6f * longStock, -24f, -4f);
        rotation = Quaternion.Slerp(rotation, readyRotation, blend * Mathf.Lerp(.89f, 1f, longStock));
        // Very long folding stocks rest just outside the shoulder.
        Vector3 rest = spine2.position + root.rotation * Vector3.Lerp(
            new Vector3(.155f, .085f, .085f), new Vector3(.31f, .11f, .015f), longStock);
        socket = Vector3.Lerp(socket, rest + rotation * Vector3.forward * length, blend);
    }

    // Slide back on the handguard before straightening the support elbow.
    public void SupportGrip(Vector3 target, Vector3 socket, Vector3 axis, float weight)
    {
        Vector3 offset = target - leftArm.position;
        float reach = .96f * (Vector3.Distance(leftArm.position, leftForeArm.position)
            + Vector3.Distance(leftForeArm.position, leftHand.position));
        float along = Vector3.Dot(offset, axis);
        float radialSq = Mathf.Max(0f, offset.sqrMagnitude - along * along);
        float limit = Mathf.Sqrt(Mathf.Max(0f, reach * reach - radialSq));
        float slide = Mathf.Max(0f, Vector3.Dot(target - socket, axis) - .045f);
        SolveLeftHandIK(target - axis * Mathf.Clamp(along - limit, 0f, slide), weight);
    }

    // Keep the rear of the model ahead of the shoulder, even on short rigs.
    public float StockCorrection(Vector3 socket, Vector3 axis, float length)
    {
        if (length < .1f || spine2 == null) return 0f;
        float forward = Mathf.InverseLerp(.05f, .6f, Vector3.Dot(rollRotation * root.forward, axis));
        Vector3 rear = socket - axis * length;
        // A diagonal stock sits beside the rib cage. Measure its depth in the
        // front plane of the body as the rifle lowers across the chest.
        Vector3 normal = Vector3.Slerp(axis, rollRotation * root.forward,
            Mathf.InverseLerp(.995f, .84f, Vector3.Dot(rollRotation * root.forward, axis)));
        float lateral = Vector3.Dot(rear - rightArm.position, rollRotation * root.right);
        float outside = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.02f, .095f, lateral));
        float chest = Mathf.Lerp(.085f, .015f, outside) + Vector3.Dot(spine2.position - rear, normal);
        float shoulder = Mathf.Lerp(.09f, .025f, outside) + Vector3.Dot(rightArm.position - rear, normal);
        return forward * Mathf.Max(0f, Mathf.Max(chest, shoulder)) / Mathf.Max(.6f, Vector3.Dot(normal, axis));
    }

    public void FollowGrip(Vector3 socket, Vector3 moved, Quaternion delta)
    {
        Vector3 grip = moved + delta * (rightHand.position - socket);
        SolveArm(rightArm, rightForeArm, rightHand, grip, 1f, 1f);
        rightHand.rotation = delta * rightHand.rotation;
    }

    public void SolveLeftHandIK(Vector3 target, float weight)
    {
        SolveArm(leftArm, leftForeArm, leftHand, target, weight, -1f);
    }

    private void SolveArm(Transform arm, Transform elbow, Transform wrist, Vector3 target, float weight, float side)
    {
        if (weight < .001f || !arm || !elbow || !wrist) return;
        Vector3 a = arm.position, b = elbow.position, c = wrist.position;
        float upper = (b-a).magnitude, lower = (c-b).magnitude;
        if (upper < .05f || lower < .05f || (target-a).sqrMagnitude < .00001f) return;
        Quaternion handRotation = wrist.rotation;
        // Let the clavicle reach forward before the elbow locks. Keep both
        // segments at bind length and preserve the animated wrist orientation.
        Transform shoulder = side > 0 ? rightShoulder : leftShoulder;
        float extra = (target-a).magnitude - (upper+lower)*.965f;
        if (extra > 0f && shoulder)
        {
            Vector3 lever = a-shoulder.position;
            Vector3 reach = Vector3.ProjectOnPlane(target-a, lever).normalized;
            Quaternion extend = Quaternion.FromToRotation(lever, lever + reach * (extra * weight));
            shoulder.rotation = Quaternion.RotateTowards(Quaternion.identity, extend, 24f * weight) * shoulder.rotation;
            a = arm.position;
            b = elbow.position;
        }
        Quaternion armLocal = arm.localRotation, elbowLocal = elbow.localRotation;
        Vector3 dir = (target-a).normalized;
        float d = Mathf.Clamp((target-a).magnitude, Mathf.Abs(upper-lower)+.02f, (upper+lower)*.986f);
        float axial = (upper*upper + d*d - lower*lower)/(2f*d);
        // Bias the elbow outward and down to avoid pole flips at full extension.
        Vector3 pole = Vector3.ProjectOnPlane(b-a + rollRotation * (side*.52f*root.right-root.up)*.16f, dir);
        if (pole.sqrMagnitude < .0001f) pole = Vector3.ProjectOnPlane(rollRotation * root.forward, dir);
        Vector3 bend = dir*axial + pole.normalized*Mathf.Sqrt(Mathf.Max(0f, upper*upper-axial*axial));
        arm.rotation = Quaternion.FromToRotation(b-a, bend) * arm.rotation;
        if (arm == leftArm) leftArmLimit.Apply(arm);
        elbow.rotation = Quaternion.FromToRotation(wrist.position-elbow.position, a+dir*d-elbow.position) * elbow.rotation;
        if (arm == leftArm) leftForearmLimit.Apply(elbow);
        arm.localRotation = Quaternion.Slerp(armLocal, arm.localRotation, weight);
        elbow.localRotation = Quaternion.Slerp(elbowLocal, elbow.localRotation, weight);
        wrist.rotation = handRotation;
    }

    private void AddSide(Dictionary<string, Bind> target, string side, string prefix)
    {
        Add(target, side + "_arm_0_jnt", prefix + "Shoulder", side + "_arm_1_jnt", prefix + "Arm", twistLimit: 19f, swingLimit: 16f);
        Add(target, side + "_arm_1_jnt", prefix + "Arm", side + "_arm_2_jnt", prefix + "ForeArm", twistLimit: 46f);
        Add(target, side + "_arm_2_jnt", prefix + "ForeArm", side + "_arm_3_jnt", prefix + "Hand", twistLimit: 68f);
        Quaternion handOff = Add(target, side + "_arm_3_jnt", prefix + "Hand", side + "_middle_1_jnt", prefix + "HandMiddle1", twistLimit: 52f);
        if (side == "R") rightHandOffset = handOff;

        for (int finger = 0; finger < SourceFingers.Length; finger++)
        {
            for (int segment = 1; segment <= 3; segment++)
            {
                string sourceJoint = side + "_" + SourceFingers[finger] + "_" + segment + "_jnt";
                string targetJoint = prefix + "Hand" + ModelFingers[finger] + segment;
                int adjacent = segment == 3 ? 2 : segment + 1;
                Add(target, sourceJoint, targetJoint,
                    side + "_" + SourceFingers[finger] + "_" + adjacent + "_jnt",
                    prefix + "Hand" + ModelFingers[finger] + adjacent, segment == 3);
            }
        }

        Add(target, side + "_leg_1_jnt", prefix + "UpLeg", side + "_leg_2_jnt", prefix + "Leg");
        Add(target, side + "_leg_2_jnt", prefix + "Leg", side + "_leg_3_jnt", prefix + "Foot");
        Add(target, side + "_leg_3_jnt", prefix + "Foot", side + "_foot_1_jnt", prefix + "ToeBase");
        Add(target, side + "_foot_1_jnt", prefix + "ToeBase", side + "_foot_2_jnt", prefix + "Toe_End");
    }

    private Quaternion Add(Dictionary<string, Bind> target, string original, string adapted,
        string originalAim, string adaptedAim, bool reverse = false, float twistLimit = 0f, float swingLimit = 180f)
    {
        if (!source.TryGetValue(original, out Bind from) || !target.TryGetValue(adapted, out Bind to))
            return Quaternion.identity;
        Quaternion offset = Quaternion.Inverse(from.Rotation) * to.Rotation;
        JointLimit limit = default;
        if (source.TryGetValue(originalAim, out Bind fromAim) && target.TryGetValue(adaptedAim, out Bind toAim))
        {
            Vector3 fromAxis = fromAim.Position - from.Position;
            Vector3 toAxis = toAim.Position - to.Position;
            if (reverse)
            {
                fromAxis = -fromAxis;
                toAxis = -toAxis;
            }
            Vector3 pole = Mathf.Abs(Vector3.Dot(fromAxis.normalized, Vector3.forward)) > 0.78f ||
                Mathf.Abs(Vector3.Dot(toAxis.normalized, Vector3.forward)) > 0.78f ? Vector3.up : Vector3.forward;
            if (fromAxis.sqrMagnitude > 0.0000001f && toAxis.sqrMagnitude > 0.0000001f)
            {
                offset = Quaternion.Inverse(from.Rotation) * Quaternion.LookRotation(fromAxis, pole)
                    * Quaternion.Inverse(Quaternion.LookRotation(toAxis, pole)) * to.Rotation;
                if (twistLimit > 0f)
                    limit = new JointLimit(to.Bone, root.TransformDirection(toAxis), twistLimit, swingLimit);
            }
        }
        joints.Add(new Joint(from.Bone, to.Bone, offset, limit));
        if (to.Bone == leftArm) leftArmLimit = limit;
        if (to.Bone == leftForeArm) leftForearmLimit = limit;
        return offset;
    }

    private static Dictionary<string, Bind> ReadBind(Transform root, Transform rig)
    {
        var bones = new Dictionary<string, Bind>();
        foreach (Transform bone in rig.GetComponentsInChildren<Transform>(true))
        {
            bones[bone.name] = new Bind(root, bone);
        }
        return bones;
    }
}
