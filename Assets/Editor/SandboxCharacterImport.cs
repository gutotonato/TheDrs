using System;
using UnityEditor;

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
