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

        Dictionary<string, Bind> target = ReadBind(root, visual);
        hips = target["Hips"].Bone;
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

    /// <summary>
    /// Analytical 2-bone Limb IK locking LeftArm -> LeftForeArm -> LeftHand onto the weapon's LeftHandTarget.
    /// </summary>
    public void SolveLeftHandIK(Vector3 targetPosition, float weight)
    {
        if (weight <= 0.001f || leftArm == null || leftForeArm == null || leftHand == null) return;
        weight = Mathf.Clamp01(weight);

        Quaternion originalArm = leftArm.localRotation;
        Quaternion originalForearm = leftForeArm.localRotation;

        Vector3 a = leftArm.position;
        Vector3 b = leftForeArm.position;
        Vector3 c = leftHand.position;

        float len1 = Vector3.Distance(a, b);
        float len2 = Vector3.Distance(b, c);
        if (len1 < 0.05f || len2 < 0.05f) return;

        Vector3 toTarget = targetPosition - a;
        float maxReach = (len1 + len2) * 0.992f;
        float minReach = Mathf.Abs(len1 - len2) + 0.02f;
        float reach = toTarget.magnitude;
        // Release the grip before forcing a short arm across the chest or into full extension.
        weight *= 1f - Mathf.InverseLerp(maxReach * 0.92f, maxReach + 0.13f, reach);
        weight *= Mathf.InverseLerp(-0.13f, 0.03f, Vector3.Dot(toTarget, root.forward));
        if (weight <= 0.001f) return;
        float dist = Mathf.Clamp(reach, minReach, maxReach);
        Vector3 dir = toTarget.sqrMagnitude > 1e-6f ? toTarget.normalized : root.forward;
        Vector3 clampedTarget = a + dir * dist;

        Vector3 poleDir = Vector3.ProjectOnPlane(b - a, dir);
        if (poleDir.sqrMagnitude < 0.0025f)
            poleDir = Vector3.ProjectOnPlane(-root.right - root.up, dir);
        poleDir.Normalize();

        float cosAngle = Mathf.Clamp((len1 * len1 + dist * dist - len2 * len2) / (2f * len1 * dist), -1f, 1f);
        float sinAngle = Mathf.Sqrt(Mathf.Max(0f, 1f - cosAngle * cosAngle));
        Vector3 desiredElbow = a + (dir * cosAngle + poleDir * sinAngle) * len1;

        // Solve upper arm
        Vector3 curUpper = (b - a).normalized;
        Vector3 dstUpper = (desiredElbow - a).normalized;
        Quaternion upperDelta = Quaternion.FromToRotation(curUpper, dstUpper);
        leftArm.rotation = upperDelta * leftArm.rotation;

        // Solve forearm
        Vector3 newB = leftForeArm.position;
        Vector3 newC = leftHand.position;
        Vector3 curLower = (newC - newB).normalized;
        Vector3 dstLower = (clampedTarget - newB).normalized;
        Quaternion lowerDelta = Quaternion.FromToRotation(curLower, dstLower);
        leftForeArm.rotation = lowerDelta * leftForeArm.rotation;

        // Blend in parent space so the elbow and the wrist follow the corrected shoulder.
        leftArm.localRotation = Quaternion.Slerp(originalArm, leftArm.localRotation, weight);
        leftForeArm.localRotation = Quaternion.Slerp(originalForearm, leftForeArm.localRotation, weight);
        leftArmLimit.Apply(leftArm);
        leftForearmLimit.Apply(leftForeArm);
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
