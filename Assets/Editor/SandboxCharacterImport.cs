using System;
using UnityEditor;
using UnityEngine;

public sealed class SandboxCharacterImport : AssetPostprocessor
{
    private const string CharacterFolder = "Assets/Resources/TheDrs/Characters/";
    private const string WeaponTextureFolder = "Assets/Resources/TheDrs/Weapons/Textures/";

    private void OnPreprocessModel()
    {
        if (!assetPath.StartsWith(CharacterFolder, StringComparison.Ordinal)) return;
        var model = (ModelImporter)assetImporter;
        model.animationType = ModelImporterAnimationType.Generic;
        model.importAnimation = false;
        model.optimizeGameObjects = false;
        model.materialImportMode = ModelImporterMaterialImportMode.None;
        model.importTangents = ModelImporterTangents.CalculateMikk;
        model.importCameras = false;
        model.importLights = false;
    }

    public override uint GetVersion() => 3;

    private void OnPostprocessModel(GameObject model)
    {
        if (!assetPath.StartsWith(CharacterFolder, StringComparison.Ordinal) ||
            !assetPath.EndsWith("/Character.fbx", StringComparison.OrdinalIgnoreCase)) return;

        // Remove limb motion from the shirt in bind space, before any pose or IK.
        foreach (var skin in model.GetComponentsInChildren<SkinnedMeshRenderer>(true))
        {
            var bones = skin.bones;
            int Find(string name) => Array.FindIndex(bones, b => b && b.name == name);
            int hips = Find("Hips"), spine = Find("Spine"), mid = Find("Spine1");
            int left = Find("LeftUpLeg"), right = Find("RightUpLeg");
            if (hips < 0 || spine < 0 || mid < 0 || left < 0 || right < 0) continue;
            Vector3 origin = bones[hips].position;
            Vector3 up = (bones[mid].position - origin).normalized;
            float thigh = Vector3.Dot((bones[left].position + bones[right].position)*.5f - origin, up);
            float waist = Vector3.Dot(bones[spine].position - origin, up);
            if (thigh >= 0 || waist <= 0) continue;
            int chest = Find("Spine2"), la = Find("LeftArm"), ra = Find("RightArm");
            int[] arms = { la, ra, Find("LeftShoulder"), Find("RightShoulder"),
                Find("LeftForeArm"), Find("RightForeArm") };
            bool hasArms = chest >= 0 && Array.TrueForAll(arms, index => index >= 0);
            float midHeight = (bones[mid].position - origin).magnitude;
            float chestHeight = hasArms ? Vector3.Dot(bones[chest].position - origin, up) : 0f;
            float shoulderHeight = hasArms ? Vector3.Dot(
                (bones[la].position + bones[ra].position) * .5f - origin, up) : 0f;
            var mesh = skin.sharedMesh;
            var vertices = mesh.vertices;
            var weights = mesh.boneWeights;
            var sums = new float[bones.Length];
            var best = new int[4];
            for (int i = 0; i < weights.Length; ++i)
            {
                float y = Vector3.Dot(skin.transform.TransformPoint(vertices[i]) - origin, up);
                float blend = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(2.2f*thigh, waist*.65f, y));
                if (blend <= 0) continue;
                BoneWeight w = weights[i];
                Array.Clear(sums, 0, sums.Length);
                sums[w.boneIndex0] += w.weight0;
                sums[w.boneIndex1] += w.weight1;
                sums[w.boneIndex2] += w.weight2;
                sums[w.boneIndex3] += w.weight3;
                float transfer = (sums[left] + sums[right])*blend;
                float torso = 0f;
                if (hasArms && y > 0f && y < shoulderHeight &&
                    sums[hips] + sums[spine] + sums[mid] + sums[chest] > 0f)
                {
                    // The underside of a sleeve and the ribs overlap in projection.
                    // Preserve arm-dominant vertices and fade out at the shoulder seam.
                    float limb = 0f;
                    foreach (int bone in arms) limb += sums[bone];
                    float sleeve = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(.58f, .98f, limb));
                    float seam = Mathf.SmoothStep(0f, 1f,
                        Mathf.InverseLerp(shoulderHeight * .61f, shoulderHeight, y));
                    float remove = (1f - sleeve) * (1f - seam);
                    torso = limb * remove;
                    foreach (int bone in arms) sums[bone] *= 1f - remove;
                }
                if (transfer + torso <= 0f) continue;
                if (torso > 0f)
                {
                    float toMid = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(waist, midHeight, y));
                    float toChest = Mathf.SmoothStep(0f, 1f, Mathf.InverseLerp(midHeight, chestHeight, y));
                    sums[spine] += torso * (1f - toMid);
                    sums[mid] += torso * toMid * (1f - toChest);
                    sums[chest] += torso * toChest;
                }
                sums[left] *= 1-blend;
                sums[right] *= 1-blend;
                float upper = Mathf.SmoothStep(0, 1, Mathf.InverseLerp(0, waist*1.3f, y));
                sums[hips] += transfer*(1-upper);
                sums[spine] += transfer*upper;
                // Preserve Unity's four strongest influences in descending order.
                Array.Fill(best, -1);
                for (int j = 0; j < sums.Length; j++)
                {
                    if (sums[j] <= 0) continue;
                    for (int k = 0; k < 4; k++)
                    {
                        if (best[k] >= 0 && sums[best[k]] >= sums[j]) continue;
                        for (int l = 3; l > k; l--) best[l] = best[l-1];
                        best[k] = j;
                        break;
                    }
                }
                float Weight(int k) => best[k] < 0 ? 0 : sums[best[k]];
                float total = Weight(0)+Weight(1)+Weight(2)+Weight(3);
                weights[i] = new BoneWeight {
                    boneIndex0 = best[0], boneIndex1 = Math.Max(0,best[1]),
                    boneIndex2 = Math.Max(0,best[2]), boneIndex3 = Math.Max(0,best[3]),
                    weight0 = Weight(0)/total, weight1 = Weight(1)/total,
                    weight2 = Weight(2)/total, weight3 = Weight(3)/total
                };
            }
            mesh.boneWeights = weights;
        }
    }

    private void OnPreprocessTexture()
    {
        if (assetPath.StartsWith(CharacterFolder, StringComparison.Ordinal))
        {
            var texture = (TextureImporter)assetImporter;
            texture.sRGBTexture = assetPath.EndsWith("/Albedo.jpg", StringComparison.Ordinal);
            texture.maxTextureSize = 2048;
            return;
        }

        if (assetPath.StartsWith(WeaponTextureFolder, StringComparison.Ordinal))
        {
            var texture = (TextureImporter)assetImporter;
            string lower = assetPath.ToLowerInvariant();
            bool isColor = lower.Contains("basemap") || lower.Contains("albedo") || lower.Contains("diffuse");
            texture.textureType = TextureImporterType.Default;
            texture.sRGBTexture = isColor;
            texture.maxTextureSize = isColor ? 1024 : 512;
            texture.textureCompression = TextureImporterCompression.Compressed;
            texture.mipmapEnabled = true;
        }
    }
}
