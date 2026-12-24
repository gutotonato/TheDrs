using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

[Serializable]
internal sealed class SandboxObjective
{
    public string mode, objectiveState, mapId;
    public Vector3 position, forward;
    public bool overtime, contested, alpha;
    public int winner, owner, checkpoints, round, scoreBlue, scoreRed, blue, red, speedLevel;
    public float fuse, clock, distance, capture, progressBlue, progressRed, interval, totalLength, traveled, zoneRadius;
}

[Serializable]
internal sealed class SandboxAbilityObject
{
    public string id, type;
    public float x, y, z, yaw, size;
    public int team, hp;
    public Vector3 Position => new Vector3(x, y, z);
}

internal sealed class SandboxMatchView
{
    private enum Surface
    {
        Wall, Floor, Wood, Metal, Bricks, Tiles, Terrain, Water, Glass, Emissive,
        PedraPortuguesa, Intertravado, Bark, PalmBark, Leaf, SkateConcrete, Soil, FenceMesh
    }

    [Serializable]
    private sealed class WaterZoneData
    {
        public string name;
        public float x, y, z, rx, rz, depth;
        public float[] outline;

        public bool Contains(Vector3 point)
        {
            float dx = (point.x - x) / Mathf.Max(.5f, rx);
            float dz = (point.z - z) / Mathf.Max(.5f, rz);
            if (dx * dx + dz * dz > 1f) return false;
            if (outline == null || outline.Length < 6) return true;
            bool inside = false;
            for (int i = 0, j = outline.Length - 2; i < outline.Length; j = i, i += 2)
            {
                float a = outline[i + 1], b = outline[j + 1];
                if ((a > point.z) != (b > point.z) &&
                    point.x < outline[i] + (point.z - a) * (outline[j] - outline[i]) / (b - a))
                    inside = !inside;
            }
            return inside;
        }
    }

    [Serializable]
    private sealed class MapData
    {
        public string source;
        public bool alpha;
        public string[] tiles;
        public int[] tileSurfaces;
        public int[] tileColors;
        public float[] vertices;
        public int[] colors;
        public float[] positions;
        public int[] visIndices;
        public int[] visTiles;
        public int[] colIndices;
        public float[] grassTufts;
        public float[] treeCrowns;
        public float[] palms;
        public float[] shrubs;
        public float[] towers;
        public WaterZoneData[] waterZones;
        public Vector3 fountain;
        public Vector3 zone;
        public float zoneRadius;
        public Vector3[] route;
        public float[] checkpoints;
    }

    private sealed class Effect
    {
        public GameObject Body;
        public string Type;
        public Vector3 Target;
        public float Yaw;
    }

    private sealed class CheckpointVisual
    {
        public Renderer[] Renderers;
        public bool Captured;
    }

    private static readonly string[] WeatherNames = { "Fim de Tarde", "Dia Ensolarado", "Chuva Tropical" };

    private readonly Transform parent;
    private readonly Material[] mapMaterials;
    private readonly Material skyMaterial;
    private readonly Material grassMaterial;
    private readonly Material foliageMaterial;
    private readonly Material towerMaterial;
    private readonly Material blueMaterial;
    private readonly Material redMaterial;
    private readonly Material neutralMaterial;
    private readonly Material abilityMaterial;
    private readonly Material trackMaterial;
    private readonly Material mintMaterial;
    private readonly Material splashMaterial;
    private readonly Material rainMaterial;
    private readonly Material leafMaterial;
    private readonly Dictionary<string, Effect> effects = new Dictionary<string, Effect>();
    private readonly List<string> missing = new List<string>();
    private readonly List<CheckpointVisual> checkpointGates = new List<CheckpointVisual>();
    private readonly List<Renderer> zonePosts = new List<Renderer>();
    private readonly List<WaterZoneData> waterZones = new List<WaterZoneData>();

    private GameObject level;
    private GameObject cart;
    private GameObject skyDome;
    private LineRenderer zone;
    private LineRenderer payloadRing;
    private ParticleSystem fountainVfx;
    private ParticleSystem splashVfx;
    private ParticleSystem rainVfx;
    private ParticleSystem leafVfx;
    private Mesh visibleMesh;
    private Mesh collisionMesh;
    private const int GrassCellSize = 8;
    // Nested sets of blades. Vertex colors carry the last visible metre
    // of each layer, so changing the mesh never removes visible leaves.
    private const int GrassReach = 76;
    private const int GrassPadding = 8; // half diagonal, root jitter and camera step
    private const int GrassRadius = (GrassReach + GrassPadding + GrassCellSize - 1) / GrassCellSize;
    private readonly List<Vector2> bladeEdges = new List<Vector2>();
    private readonly Dictionary<Vector2Int, List<Vector3>> grassRoots = new Dictionary<Vector2Int, List<Vector3>>();
    private readonly Dictionary<Vector2Int, (MeshFilter filter, int count)> grassCells =
        new Dictionary<Vector2Int, (MeshFilter filter, int count)>();
    private readonly Stack<MeshFilter> spareGrass = new Stack<MeshFilter>();
    private readonly List<Vector2Int> retiredGrass = new List<Vector2Int>();
    private readonly List<Vector3> bladeVertices = new List<Vector3>();
    private readonly List<Color32> bladeColors = new List<Color32>();
    private readonly List<int> bladeIndices = new List<int>();
    private Vector2 lastGrassCenter = Vector2.positiveInfinity;
    private readonly List<Transform> koi = new List<Transform>();
    private readonly List<Mesh> koiMeshes = new List<Mesh>();
    private Mesh foliageMesh;
    private Vector3 cartTarget;
    private Quaternion cartRotation;
    private Vector3 lastCartPosition;
    private Vector3 cartFrameDelta;
    private float payloadRingRefresh;
    private int weatherMode;

    public bool HasMap => level != null;
    public string WeatherLabel => WeatherNames[weatherMode % WeatherNames.Length];

    public SandboxMatchView(Transform parent)
    {
        this.parent = parent;
        Shader surface = Resources.Load<Shader>("TheDrs/Maps/MapSurface");
        Shader fenceShader = Resources.Load<Shader>("TheDrs/Maps/FenceSurface");
        mapMaterials = new[]
        {
            MapMaterial(surface, "ConcreteWall", 3.6f, 0f, 0.12f, 18f),
            MapMaterial(surface, "PisoPlaca", 2.8f, 0f, 0.22f, 32f),
            MapMaterial(surface, "Wood", 1.5f, .25f, 0.20f, 26f),
            MapMaterial(surface, "Metal", 2.2f, 0f, 0.55f, 56f),
            MapMaterial(surface, "Bricks", 2.4f, 0f, 0.14f, 18f),
            MapMaterial(surface, "Tiles", 2.0f, 0f, 0.28f, 38f),
            MapMaterial(surface, "Gramado", 1.7f, -1f, 0.06f, 12f),
            MapMaterial(surface, null, 1f, 1f, 0.90f, 96f),
            MapMaterial(surface, "ConcreteWall", 2.5f, 2f, 0.80f, 72f),
            MapMaterial(surface, null, 1f, 3f, 0f, 8f),
            MapMaterial(surface, "PedraPortuguesa", 2.0f, 0f, 0.14f, 20f),
            MapMaterial(surface, "Intertravado", 2.2f, 0f, 0.18f, 24f),
            MapMaterial(surface, "Casca", 1.3f, 0f, 0.08f, 14f),
            MapMaterial(surface, "CascaPalmeira", 1.1f, 0f, 0.10f, 16f),
            MapMaterial(surface, "Sebe", 1.2f, 0f, 0.08f, 14f),
            MapMaterial(surface, "ConcretoLiso", 2.6f, 0f, 0.24f, 34f),
            MapMaterial(surface, "Terra", 2.0f, 0f, 0.06f, 10f),
            MapMaterial(fenceShader != null ? fenceShader : surface, "Alambrado", 0.48f, 0f, 0.40f, 36f),
            MapMaterial(surface, "Intertravado", 2.2f, -2f, 0.14f, 22f),
            MapMaterial(Resources.Load<Shader>("TheDrs/Maps/PondSurface"), null, 1f, 0f, 0f, 1f),
            MapMaterial(Resources.Load<Shader>("TheDrs/Maps/ClubGlass"), null, 1f, 0f, 0f, 1f),
            MapMaterial(surface, "ConcretoLiso", 1.6f, -3f, .09f, 12f),
            MapMaterial(surface, null, 1f, -4f, .026f, 9f), // cast concrete
            MapMaterial(surface, null, 1f, -5f, .22f, 38f), // pool mosaic
            MapMaterial(surface, null, 1f, -6f, .065f, 21f), // terrace
            MapMaterial(surface, null, 1f, -7f, .025f, 9f), // thatch
        };

        Texture2D shade = Resources.Load<Texture2D>("TheDrs/Maps/Textures/ClubShade");
        foreach (Material mat in mapMaterials)
            if (mat.shader == surface) mat.SetTexture("_ClubShade", shade);
        mapMaterials[(int)Surface.Water].SetTexture("_ClubProbe",
            Resources.Load<Texture2D>("TheDrs/Maps/Textures/ClubProbe"));

        Shader skyShader = Resources.Load<Shader>("TheDrs/Maps/SkyDome");
        skyMaterial = skyShader != null ? new Material(skyShader) : null;
        Shader grassShader = Resources.Load<Shader>("TheDrs/Maps/GrassSurface");
        grassMaterial = grassShader != null ? new Material(grassShader) : null;
        Shader foliageShader = Resources.Load<Shader>("TheDrs/Maps/FoliageSurface");
        if (foliageShader != null)
        {
            foliageMaterial = new Material(foliageShader);
            foliageMaterial.mainTexture = Resources.Load<Texture2D>("TheDrs/Maps/Textures/VegetacaoAtlas");
            foliageMaterial.SetFloat("_Cutoff", 0.40f);
        }
        Shader towerShader = Resources.Load<Shader>("TheDrs/Maps/TowerSurface");
        if (towerShader != null)
        {
            towerMaterial = new Material(towerShader);
            towerMaterial.mainTexture = Resources.Load<Texture2D>("TheDrs/Maps/Textures/ForteDoGolfTower_Albedo");
        }

        Shader unlit = Resources.Load<Shader>("TheDrs/Weapons/EffectUnlit");
        blueMaterial = new Material(unlit) { color = new Color(0.22f, 0.63f, 0.96f) };
        redMaterial = new Material(unlit) { color = new Color(0.96f, 0.32f, 0.36f) };
        neutralMaterial = new Material(unlit) { color = new Color(0.95f, 0.79f, 0.36f) };
        abilityMaterial = new Material(unlit) { color = new Color(0.95f, 0.52f, 0.16f) };
        trackMaterial = new Material(unlit) { color = new Color(0.24f, 0.31f, 0.38f) };
        mintMaterial = new Material(unlit) { color = new Color(0.42f, 0.93f, 0.74f) };
        splashMaterial = new Material(Resources.Load<Shader>("TheDrs/Maps/Spray")) { color = new Color(0.84f, 0.96f, 1.0f, 0.9f) };
        rainMaterial = new Material(splashMaterial) { color = new Color(.79f, .87f, .98f, .43f) };
        rainMaterial.SetFloat("_RainStreak",1f);
        leafMaterial = new Material(splashMaterial) { color = new Color(.44f, .56f, .21f, .85f) };
        leafMaterial.SetFloat("_Leaf", 1f);

        ApplyWeather(0);
    }

    private static Material MapMaterial(Shader shader, string texture, float meters, float effect, float specStrength, float specPower)
    {
        var material = new Material(shader);
        if (texture != null)
            material.mainTexture = Resources.Load<Texture2D>("TheDrs/Maps/Textures/" + texture);
        if (material.HasProperty("_DetailData"))
        {
            string detail = texture ?? (effect == -6f ? "PisoPlaca" : effect == -7f ? "Wood" : "ConcretoLiso");
            var data = Resources.Load<Texture2D>("TheDrs/Maps/Textures/" + detail + "Detail");
            if (data) material.SetTexture("_DetailData",data);
        }
        material.SetFloat("_TileMeters", meters);
        material.SetFloat("_SurfaceEffect", effect);
        material.SetFloat("_SpecStrength", specStrength);
        material.SetFloat("_SpecPower", specPower);
        return material;
    }

    public void CycleWeather()
    {
        ApplyWeather((weatherMode + 1) % WeatherNames.Length);
    }

    public void ApplyWeather(int mode)
    {
        weatherMode = ((mode % WeatherNames.Length) + WeatherNames.Length) % WeatherNames.Length;
        if (weatherMode == 0) // Fim de Tarde (Golden Hour — matches Forte do Golf photos!)
        {
            Shader.SetGlobalVector("_TheDrsSunDir", new Vector4(-0.62f, 0.42f, 0.66f, 0f));
            Shader.SetGlobalVector("_TheDrsSunColor", new Vector4(1.20f, 0.98f, 0.78f, 1f));
            Shader.SetGlobalVector("_TheDrsSkyColor", new Vector4(0.48f, 0.66f, 0.90f, 1f));
            Shader.SetGlobalVector("_TheDrsGroundColor", new Vector4(0.38f, 0.34f, 0.28f, 1f));
            Shader.SetGlobalVector("_TheDrsFogColor", new Vector4(0.82f, 0.78f, 0.80f, 1f));
            Shader.SetGlobalFloat("_TheDrsRain", 0f);
            if (skyMaterial != null)
            {
                skyMaterial.SetColor("_ZenithColor", new Color(0.22f, 0.47f, 0.84f));
                skyMaterial.SetColor("_HorizonColor", new Color(0.95f, 0.80f, 0.69f));
                skyMaterial.SetColor("_CloudColor", new Color(1.0f, 0.94f, 0.88f));
            }
        }
        else if (weatherMode == 1) // Dia Ensolarado (Bright tropical midday)
        {
            Shader.SetGlobalVector("_TheDrsSunDir", new Vector4(-0.32f, 0.86f, 0.40f, 0f));
            Shader.SetGlobalVector("_TheDrsSunColor", new Vector4(1.18f, 1.14f, 1.04f, 1f));
            Shader.SetGlobalVector("_TheDrsSkyColor", new Vector4(0.46f, 0.72f, 0.98f, 1f));
            Shader.SetGlobalVector("_TheDrsGroundColor", new Vector4(0.36f, 0.40f, 0.30f, 1f));
            Shader.SetGlobalVector("_TheDrsFogColor", new Vector4(0.74f, 0.85f, 0.96f, 1f));
            Shader.SetGlobalFloat("_TheDrsRain", 0f);
            if (skyMaterial != null)
            {
                skyMaterial.SetColor("_ZenithColor", new Color(0.14f, 0.50f, 0.92f));
                skyMaterial.SetColor("_HorizonColor", new Color(0.76f, 0.89f, 0.98f));
                skyMaterial.SetColor("_CloudColor", new Color(1.0f, 1.0f, 1.0f));
            }
        }
        else // Chuva Tropical (Overcast sky, wet glistening PBR reflections & falling rain!)
        {
            Shader.SetGlobalVector("_TheDrsSunDir", new Vector4(-0.45f, 0.65f, 0.60f, 0f));
            Shader.SetGlobalVector("_TheDrsSunColor", new Vector4(0.70f, 0.78f, 0.86f, 1f));
            Shader.SetGlobalVector("_TheDrsSkyColor", new Vector4(0.48f, 0.56f, 0.64f, 1f));
            Shader.SetGlobalVector("_TheDrsGroundColor", new Vector4(0.24f, 0.27f, 0.26f, 1f));
            Shader.SetGlobalVector("_TheDrsFogColor", new Vector4(0.56f, 0.62f, 0.68f, 1f));
            Shader.SetGlobalFloat("_TheDrsRain", 1f);
            if (skyMaterial != null)
            {
                skyMaterial.SetColor("_ZenithColor", new Color(0.32f, 0.39f, 0.46f));
                skyMaterial.SetColor("_HorizonColor", new Color(0.58f, 0.63f, 0.69f));
                skyMaterial.SetColor("_CloudColor", new Color(0.68f, 0.72f, 0.76f));
            }
        }

        if (rainVfx != null)
        {
            if (weatherMode == 2) rainVfx.Play();
            else rainVfx.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        }
    }

    public void Load(string mode, string mapId = "padrao")
    {
        Clear();
        if (mode == "treino") return;
        string asset = mapId == "alpha" ? "reconstruido" : mode;
        TextAsset file = Resources.Load<TextAsset>("TheDrs/Maps/" + asset);
        if (file == null) return;
        MapData map = JsonUtility.FromJson<MapData>(file.text);
        level = new GameObject(string.IsNullOrEmpty(map.source) ? asset : map.source);
        level.transform.SetParent(parent, false);

        if (map.positions != null && map.positions.Length > 0 && map.visIndices != null && map.visIndices.Length > 0)
            BuildIndexedGeometry(map);
        else
            BuildBrushGeometry(map, mode == "escolta");

        BuildSkyDome();
        if (map.grassTufts != null && map.grassTufts.Length >= 3)
            BuildTrueGrass(map.grassTufts);
        if ((map.treeCrowns != null && map.treeCrowns.Length >= 5) ||
            (map.palms != null && map.palms.Length >= 4) ||
            (map.shrubs != null && map.shrubs.Length >= 5))
            BuildRealisticFoliage(map);
        if (map.towers != null && map.towers.Length >= 7)
            BuildRealisticTowers(map.towers);

        waterZones.Clear();
        if (map.waterZones != null)
            waterZones.AddRange(map.waterZones);

        if (map.fountain.sqrMagnitude > 0.1f)
            BuildFountainVfx(map.fountain);
        BuildAtmosphereVfx();
        ApplyWeather(weatherMode);

        if (mode == "escolta")
        {
            BuildPayload();
            if (map.route != null && map.route.Length > 1)
            {
                if (mapId != "alpha")
                {
                    LineRenderer track = CreateLine("Rota da carga", trackMaterial, 0.22f);
                    track.positionCount = map.route.Length;
                    for (int i = 0; i < map.route.Length; i++) track.SetPosition(i, map.route[i] + Vector3.up * 0.08f);
                }
                cartTarget = map.route[0];
                cart.transform.position = cartTarget;
                lastCartPosition = cartTarget;
                cartFrameDelta = Vector3.zero;
                Vector3 initialDir = (map.route[1] - map.route[0]).normalized;
                cartRotation = initialDir.sqrMagnitude > 0.001f ? Quaternion.LookRotation(initialDir, Vector3.up) : Quaternion.identity;
                cart.transform.rotation = cartRotation;

                BuildCheckpoints(map.route, map.checkpoints);
                payloadRing = CreateLine("Raio da carga", neutralMaterial, 0.11f);
                payloadRing.loop = true;
                payloadRing.positionCount = 48;
                UpdateGroundRing(payloadRing, cartTarget, 6f);
            }
        }
        else
        {
            float radius = map.zoneRadius > 0.5f ? map.zoneRadius : 6f;
            zone = CreateLine("Zona de conflito", neutralMaterial, 0.14f);
            zone.loop = true;
            zone.positionCount = 80;
            UpdateGroundRing(zone, map.zone, radius);
            BuildZonePosts(map.zone, radius);
        }
    }

    private void BuildSkyDome()
    {
        if (skyMaterial == null) return;
        skyDome = GameObject.CreatePrimitive(PrimitiveType.Sphere);
        skyDome.name = "Céu Atmosférico";
        skyDome.transform.SetParent(level.transform, false);
        skyDome.transform.localScale = Vector3.one * 820f;
        Collider col = skyDome.GetComponent<Collider>();
        if (col != null) col.enabled = false;
        Renderer r = skyDome.GetComponent<Renderer>();
        r.sharedMaterial = skyMaterial;
        r.shadowCastingMode = ShadowCastingMode.Off;
        r.receiveShadows = false;
    }

    private static Vector2Int GrassCell(Vector3 p)
    {
        return new Vector2Int(Mathf.FloorToInt(p.x / GrassCellSize), Mathf.FloorToInt(p.z / GrassCellSize));
    }

    private void BuildTrueGrass(float[] tufts)
    {
        if (grassMaterial == null) return;
        for (int i = 0; i + 2 < tufts.Length; i += 3)
        {
            var p = new Vector3(tufts[i], tufts[i+1], tufts[i+2]);
            var key = GrassCell(p);
            if (!grassRoots.TryGetValue(key, out var roots))
                grassRoots[key] = roots = new List<Vector3>();
            roots.Add(p);
        }
    }

    private MeshFilter NewGrassCell()
    {
        var go = new GameObject("Gramado") { layer = SandboxLighting.GrassLayer };
        go.transform.SetParent(level.transform, false);
        var filter = go.AddComponent<MeshFilter>();
        filter.sharedMesh = new Mesh();
        filter.sharedMesh.MarkDynamic();
        var renderer = go.AddComponent<MeshRenderer>();
        renderer.sharedMaterial = grassMaterial;
        renderer.shadowCastingMode = ShadowCastingMode.Off;
        return filter;
    }

    private void FillGrassCell(Mesh mesh, Vector2Int key, List<Vector3> roots, int count)
    {
        // One triangle per blade, with independent position, width and lean.
        // The same cell always regrows identically when revisited.
        uint seed = unchecked((uint)(key.x * 73856093 ^ key.y * 19349663));
        uint state = 0;
        float Next()
        {
            state = unchecked(state * 1664525u + 1013904223u);
            return (state >> 8) * (1f / 16777216f);
        }
        bladeVertices.Clear();
        bladeColors.Clear();
        bladeEdges.Clear();
        foreach (Vector3 center in roots)
        {
            // Reset per root so a lower count preserves the common blades.
            seed = unchecked(seed + 0x9E3779B9u);
            state = seed;
            float length = .14f + .10f * Next();
            for (int b = 0; b < count; b++)
            {
                float angle = Next() * 6.2831853f;
                float radius = .32f * Mathf.Sqrt(Next());
                var direction = new Vector3(Mathf.Cos(angle), 0, Mathf.Sin(angle));
                var root = center + direction * radius - Vector3.up * .048f;
                float width = .013f + .016f * Next();
                var edge = new Vector3(-direction.z, 0, direction.x) * width;
                float height = length * (.7f + .6f * Next());
                var lean = direction * (.034f + .13f * Next());
                bladeVertices.Add(root-edge);
                bladeVertices.Add(root+edge);
                bladeVertices.Add(root + Vector3.up * height + lean);
                var halfWidth = new Vector2(edge.x, edge.z);
                bladeEdges.Add(-halfWidth);
                bladeEdges.Add(halfWidth);
                bladeEdges.Add(Vector2.zero);
                byte tint = (byte)(Next()*256);
                byte reach = (byte)(b < 3 ? GrassReach : b < 10 ? 40 : 20);
                bladeColors.Add(new Color32(tint,0,reach,255));
                bladeColors.Add(new Color32(tint,0,reach,255));
                bladeColors.Add(new Color32(tint,255,reach,255));
            }
        }
        while (bladeIndices.Count < bladeVertices.Count) bladeIndices.Add(bladeIndices.Count);
        mesh.Clear();
        mesh.SetVertices(bladeVertices);
        mesh.SetColors(bladeColors);
        mesh.SetUVs(0, bladeEdges);
        mesh.SetTriangles(bladeIndices, 0, bladeVertices.Count, 0);
    }

    private void UpdateGrass(Vector3 cameraPosition)
    {
        if (grassRoots.Count == 0) return;
        Vector3 p = level.transform.InverseTransformPoint(cameraPosition);
        var center = new Vector2(p.x, p.z);
        if ((center-lastGrassCenter).sqrMagnitude < 2.25f) return;
        lastGrassCenter = center;
        var cell = GrassCell(p);
        const int outer = GrassReach + GrassPadding;
        const int mid = 40 + GrassPadding;
        const int near = 20 + GrassPadding;
        float DistanceSquared(Vector2Int key)
        {
            var midpoint = new Vector2(key.x+.5f,key.y+.5f) * GrassCellSize;
            return (midpoint-center).sqrMagnitude;
        }
        retiredGrass.Clear();
        foreach (var pair in grassCells)
            if (DistanceSquared(pair.Key) > (outer+3)*(outer+3)) retiredGrass.Add(pair.Key);
        foreach (var key in retiredGrass)
        {
            var old = grassCells[key].filter;
            old.gameObject.SetActive(false);
            spareGrass.Push(old);
            grassCells.Remove(key);
        }
        for (int x = -GrassRadius; x <= GrassRadius; x++)
        for (int y = -GrassRadius; y <= GrassRadius; y++)
        {
            var key = cell + new Vector2Int(x,y);
            float d2 = DistanceSquared(key);
            if (d2 > outer*outer || !grassRoots.TryGetValue(key, out var roots)) continue;
            bool active = grassCells.TryGetValue(key, out var current);
            int count = d2 <= near*near ? 40 : d2 <= mid*mid ? 10 : 3;
            if (active)
            {
                if (current.count == count) continue;
                // Hysteresis prevents repeated rebuilds when strafing at a boundary.
                if (current.count == 40 && d2 < (near+3)*(near+3)) continue;
                if (current.count == 10 && count == 3 && d2 < (mid+3)*(mid+3)) continue;
            }
            var patch = active ? current.filter : spareGrass.Count == 0 ? NewGrassCell() : spareGrass.Pop();
            FillGrassCell(patch.sharedMesh, key, roots, count);
            if (!active) patch.gameObject.SetActive(true);
            grassCells[key] = (patch, count);
        }
    }

    private void BuildRealisticFoliage(MapData map)
    {
        if (foliageMaterial == null || foliageMaterial.mainTexture == null) return;
        var verts = new List<Vector3>(36000);
        var norms = new List<Vector3>(36000);
        var uvs = new List<Vector2>(36000);
        var cols = new List<Color32>(36000);
        var tris = new List<int>(54000);

        void AddQuad(Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 n, Vector2 uvA, Vector2 uvB, Vector2 uvC, Vector2 uvD, Color32 colBot, Color32 colTop)
        {
            int idx = verts.Count;
            verts.Add(a); verts.Add(b); verts.Add(c); verts.Add(d);
            norms.Add(n); norms.Add(n); norms.Add(n); norms.Add(n);
            uvs.Add(uvA); uvs.Add(uvB); uvs.Add(uvC); uvs.Add(uvD);
            cols.Add(colBot); cols.Add(colBot); cols.Add(colTop); cols.Add(colTop);
            tris.Add(idx); tris.Add(idx + 1); tris.Add(idx + 2);
            tris.Add(idx); tris.Add(idx + 2); tris.Add(idx + 3);
        }

        // 1. Broadleaf Tree Crowns (6 lush crossed/layered 3D leaf-cluster cards per crown!)
        if (map.treeCrowns != null)
        {
            Color32[] crownTints =
            {
                new Color32(214, 238, 198, 255),
                new Color32(230, 246, 206, 255),
                new Color32(198, 228, 186, 255),
                new Color32(240, 244, 196, 255),
                new Color32(184, 218, 176, 255),
                new Color32(210, 236, 196, 255),
            };
            int count = map.treeCrowns.Length / 5;
            for (int i = 0; i < count; i++)
            {
                Vector3 center = new Vector3(map.treeCrowns[i * 5], map.treeCrowns[i * 5 + 1], map.treeCrowns[i * 5 + 2]);
                float radius = map.treeCrowns[i * 5 + 3];
                int tintIdx = Mathf.Abs((int)map.treeCrowns[i * 5 + 4]) % crownTints.Length;
                Color32 baseTint = crownTints[tintIdx];

                uint h = (uint)(i * 2654435761u + 97u);
                float baseYaw = (h & 1023) * (Mathf.PI * 2f / 1024f);
                // 6 layered cards: 4 around perimeter angled outward + 2 crossing top cap
                for (int k = 0; k < 6; k++)
                {
                    float ang = baseYaw + k * (Mathf.PI * 2f / 6f);
                    bool topCap = k >= 4;
                    float cardR = radius * (topCap ? 0.92f : 0.88f);
                    Vector3 offset = topCap
                        ? new Vector3(Mathf.Cos(ang) * radius * 0.22f, radius * 0.34f, Mathf.Sin(ang) * radius * 0.22f)
                        : new Vector3(Mathf.Cos(ang) * radius * 0.38f, (k % 2 == 0 ? 0.08f : -0.14f) * radius, Mathf.Sin(ang) * radius * 0.38f);
                    Vector3 p = center + offset;
                    Vector3 right = new Vector3(-Mathf.Sin(ang), 0f, Mathf.Cos(ang)) * cardR;
                    Vector3 upDir = topCap
                        ? (new Vector3(Mathf.Cos(ang) * 0.65f, 0.76f, Mathf.Sin(ang) * 0.65f)).normalized * cardR
                        : (new Vector3(Mathf.Cos(ang) * 0.34f, 0.94f, Mathf.Sin(ang) * 0.34f)).normalized * cardR;
                    Vector3 n = (offset + Vector3.up * (radius * 0.55f)).normalized;
                    float aoBot = topCap ? 0.82f : 0.64f;
                    float aoTop = topCap ? 1.06f : 0.96f;
                    var cBot = new Color32(
                        (byte)Mathf.Clamp(baseTint.r * aoBot, 0, 255),
                        (byte)Mathf.Clamp(baseTint.g * aoBot, 0, 255),
                        (byte)Mathf.Clamp(baseTint.b * aoBot, 0, 255),
                        115);
                    var cTop = new Color32(
                        (byte)Mathf.Clamp(baseTint.r * aoTop, 0, 255),
                        (byte)Mathf.Clamp(baseTint.g * aoTop, 0, 255),
                        (byte)Mathf.Clamp(baseTint.b * aoTop, 0, 255),
                        235);
                    AddQuad(
                        p - right - upDir, p + right - upDir, p + right + upDir, p - right + upDir,
                        n,
                        new Vector2(0.004f, 0.004f), new Vector2(0.496f, 0.004f),
                        new Vector2(0.496f, 0.496f), new Vector2(0.004f, 0.496f),
                        cBot, cTop);
                }
            }
        }

        // 2. Tropical Palms (12 graceful 3-segment arching feathery palm fronds per palm!)
        if (map.palms != null)
        {
            int pCount = map.palms.Length / 4;
            for (int i = 0; i < pCount; i++)
            {
                Vector3 crown = new Vector3(map.palms[i * 4], map.palms[i * 4 + 1], map.palms[i * 4 + 2]);
                float sc = Mathf.Clamp(map.palms[i * 4 + 3], 0.85f, 1.35f);
                float frondLen = 3.55f * sc;
                float halfW = 0.72f * sc;
                uint h = (uint)(i * 1597334677u + 31u);
                float baseYaw = (h & 1023) * (Mathf.PI * 2f / 1024f);

                for (int f = 0; f < 12; f++)
                {
                    bool upperTier = f >= 6;
                    float ang = baseYaw + (f % 6) * (Mathf.PI * 2f / 6f) + (upperTier ? 0.52f : 0f);
                    Vector3 fwd = new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang));
                    Vector3 side = new Vector3(-Mathf.Sin(ang), 0f, Mathf.Cos(ang));
                    float lift = upperTier ? 0.82f : 0.25f;
                    float droop = upperTier ? 1.05f : 1.75f;

                    Vector3 prevP = crown + fwd * 0.12f + Vector3.up * (upperTier ? 0.18f : -0.05f);
                    for (int seg = 0; seg < 3; seg++)
                    {
                        float t0 = seg / 3f;
                        float t1 = (seg + 1) / 3f;
                        Vector3 p1 = crown + fwd * (0.12f + frondLen * t1)
                                   + Vector3.up * ((upperTier ? 0.18f : -0.05f) + lift * t1 - droop * t1 * t1);
                        float w0 = halfW * (0.75f + 0.35f * Mathf.Sin(t0 * Mathf.PI));
                        float w1 = halfW * (0.75f + 0.35f * Mathf.Sin(t1 * Mathf.PI));
                        Vector3 n = (Vector3.up + fwd * 0.35f).normalized;
                        byte sw0 = (byte)(t0 * 240f);
                        byte sw1 = (byte)(t1 * 240f);
                        byte bright = (byte)(upperTier ? 245 : 215);
                        var c0 = new Color32(bright, (byte)Mathf.Min(255, bright + 8), (byte)(bright - 18), sw0);
                        var c1 = new Color32(bright, (byte)Mathf.Min(255, bright + 10), (byte)(bright - 15), sw1);
                        // Palm frond UV occupies u: 0..1, v: 0.50..0.75 (rachis along u!)
                        AddQuad(
                            prevP - side * w0, prevP + side * w0, p1 + side * w1, p1 - side * w1,
                            n,
                            new Vector2(t0, 0.504f), new Vector2(t0, 0.746f),
                            new Vector2(t1, 0.746f), new Vector2(t1, 0.504f),
                            c0, c1);
                        prevP = p1;
                    }
                }
            }
        }

        // 3. Curated Garden Plants (flowering shrubs, variegated strappy clumps, Agaves & Bromeliads!)
        if (map.shrubs != null)
        {
            int sCount = map.shrubs.Length / 5;
            for (int i = 0; i < sCount; i++)
            {
                Vector3 root = new Vector3(map.shrubs[i * 5], map.shrubs[i * 5 + 1], map.shrubs[i * 5 + 2]);
                float sc = map.shrubs[i * 5 + 3];
                int ptype = (int)map.shrubs[i * 5 + 4];
                uint h = (uint)(i * 747796405u + 17u);
                float baseYaw = (h & 1023) * (Mathf.PI * 2f / 1024f);

                if (ptype == 0) // Flowering tropical shrub (pink blossoms)
                {
                    float r = 0.78f * sc;
                    float ht = 1.15f * sc;
                    var cB = new Color32(175, 195, 165, 25);
                    var cT = new Color32(242, 248, 232, 165);
                    for (int k = 0; k < 3; k++)
                    {
                        float ang = baseYaw + k * (Mathf.PI / 3f);
                        Vector3 side = new Vector3(Mathf.Cos(ang) * r, 0f, Mathf.Sin(ang) * r);
                        AddQuad(
                            root - side, root + side, root + side + Vector3.up * ht, root - side + Vector3.up * ht,
                            Vector3.up,
                            new Vector2(0.504f, 0.004f), new Vector2(0.996f, 0.004f),
                            new Vector2(0.996f, 0.496f), new Vector2(0.504f, 0.496f),
                            cB, cT);
                    }
                }
                else if (ptype == 1) // Variegated strappy walkway clump
                {
                    float r = 0.62f * sc;
                    float ht = 0.88f * sc;
                    var cB = new Color32(180, 196, 170, 0);
                    var cT = new Color32(246, 252, 236, 195);
                    for (int k = 0; k < 3; k++)
                    {
                        float ang = baseYaw + k * (Mathf.PI / 3f);
                        Vector3 side = new Vector3(Mathf.Cos(ang) * r, 0f, Mathf.Sin(ang) * r);
                        AddQuad(
                            root - side, root + side, root + side + Vector3.up * ht, root - side + Vector3.up * ht,
                            Vector3.up,
                            new Vector2(0.004f, 0.754f), new Vector2(0.246f, 0.754f),
                            new Vector2(0.246f, 0.996f), new Vector2(0.004f, 0.996f),
                            cB, cT);
                    }
                }
                else // Sculptural Agave (2) or Bromeliad (3) 3D blade rosette!
                {
                    bool isAgave = ptype == 2;
                    int blades = isAgave ? 10 : 8;
                    float bLen = (isAgave ? 1.18f : 0.72f) * sc;
                    float bW = (isAgave ? 0.16f : 0.14f) * sc;
                    float u0 = isAgave ? 0.504f : 0.754f;
                    float u1 = isAgave ? 0.746f : 0.996f;
                    var cB = new Color32(185, 195, 185, 0);
                    var cT = new Color32(248, 250, 245, 95);
                    for (int b = 0; b < blades; b++)
                    {
                        bool inner = b >= blades / 2;
                        float ang = baseYaw + (b % (blades / 2)) * (Mathf.PI * 2f / (blades / 2)) + (inner ? 0.35f : 0f);
                        float pitch = inner ? 0.72f : 0.38f;
                        Vector3 fwd = new Vector3(Mathf.Cos(ang), 0f, Mathf.Sin(ang));
                        Vector3 side = new Vector3(-Mathf.Sin(ang), 0f, Mathf.Cos(ang));
                        Vector3 tip = root + fwd * (bLen * Mathf.Cos(pitch)) + Vector3.up * (bLen * Mathf.Sin(pitch) + 0.15f);
                        Vector3 n = (Vector3.up + fwd * 0.4f).normalized;
                        AddQuad(
                            root - side * bW, root + side * bW, tip + side * (bW * 0.14f), tip - side * (bW * 0.14f),
                            n,
                            new Vector2(u0, 0.754f), new Vector2(u1, 0.754f),
                            new Vector2(u1, 0.996f), new Vector2(u0, 0.996f),
                            cB, cT);
                    }
                }
            }
        }

        if (verts.Count == 0) return;
        foliageMesh = new Mesh { indexFormat = verts.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        foliageMesh.SetVertices(verts);
        foliageMesh.SetNormals(norms);
        foliageMesh.SetUVs(0, uvs);
        foliageMesh.SetColors(cols);
        foliageMesh.SetTriangles(tris, 0);
        foliageMesh.RecalculateBounds();

        var foliageObj = new GameObject("Vegetação Realista 3D");
        foliageObj.transform.SetParent(level.transform, false);
        foliageObj.AddComponent<MeshFilter>().sharedMesh = foliageMesh;
        MeshRenderer mr = foliageObj.AddComponent<MeshRenderer>();
        mr.sharedMaterial = foliageMaterial;
        mr.shadowCastingMode = ShadowCastingMode.Off;
        mr.receiveShadows = false;
    }

    private void BuildRealisticTowers(float[] towers)
    {
        GameObject prefab = Resources.Load<GameObject>("TheDrs/Maps/ForteDoGolfTower");
        if (prefab == null) return;
        int count = towers.Length / 7;
        for (int i = 0; i < count; i++)
        {
            int b = i * 7;
            // Parent wrapper preserves the FBX root's internal (-90 X rotation & 100x unit scale) untouched!
            var holder = new GameObject("Torre Forte do Golf " + (char)('A' + i));
            holder.transform.SetParent(level.transform, false);
            holder.transform.localPosition = new Vector3(towers[b], towers[b + 1], towers[b + 2]);
            holder.transform.localRotation = Quaternion.Euler(0f, towers[b + 3] + 180f, 0f);
            holder.transform.localScale = new Vector3(towers[b + 4], towers[b + 5], towers[b + 6]);

            GameObject inst = Object.Instantiate(prefab, holder.transform, false);
            if (towerMaterial != null)
            {
                foreach (MeshRenderer mr in inst.GetComponentsInChildren<MeshRenderer>(true))
                {
                    mr.sharedMaterial = towerMaterial;
                    mr.shadowCastingMode = ShadowCastingMode.Off;
                    mr.receiveShadows = false;
                }
            }
            foreach (Collider col in inst.GetComponentsInChildren<Collider>(true))
                col.enabled = false;
        }
    }

    private ParticleSystem CreateVfx(string name, Material mat, Vector3 localPos)
    {
        var go = new GameObject(name);
        go.transform.SetParent(level.transform, false);
        go.transform.localPosition = localPos;
        ParticleSystem ps = go.AddComponent<ParticleSystem>();
        ParticleSystemRenderer pr = go.GetComponent<ParticleSystemRenderer>();
        pr.sharedMaterial = mat;
        pr.renderMode = ParticleSystemRenderMode.Billboard;
        pr.shadowCastingMode = ShadowCastingMode.Off;
        pr.receiveShadows = false;
        return ps;
    }

    private void BuildFountainVfx(Vector3 pos)
    {
        mapMaterials[19].SetVector("_Source", pos);
        for (int i = 0; i < 7; i++) BuildKoi(i);
        fountainVfx = CreateVfx("Fonte do Lago VFX", splashMaterial, pos);
        var main = fountainVfx.main;
        fountainVfx.Stop(true, ParticleSystemStopBehavior.StopEmittingAndClear);
        main.loop = true;
        main.startLifetime = new ParticleSystem.MinMaxCurve(.85f, 1.18f);
        main.startSpeed = new ParticleSystem.MinMaxCurve(4.4f, 5.8f);
        main.startSize = new ParticleSystem.MinMaxCurve(0.018f, 0.052f);
        main.gravityModifier = 0.92f;
        main.maxParticles = 1500;
        var em = fountainVfx.emission;
        em.rateOverTime = 1150f;
        var sh = fountainVfx.shape;
        sh.shapeType = ParticleSystemShapeType.Cone;
        sh.angle = 9f;
        sh.radius = 0.09f;
        sh.rotation = new Vector3(-90f, 0f, 0f);
        fountainVfx.Play();
    }

    private void BuildKoi(int index)
    {
        // Elliptical cross sections taper from nose to tail.
        float[] widths = { .013f, .067f, .084f, .064f, .022f, .075f };
        var vertices = new Vector3[48];
        var colors = new Color32[48];
        var triangles = new int[240];
        int t = 0;
        for (int j = 0; j < 48; j++)
        {
            int ring = j / 8;
            float a = j * Mathf.PI / 4;
            vertices[j] = new Vector3(Mathf.Cos(a) * widths[ring],
                Mathf.Sin(a) * widths[ring] * .72f, .29f - .116f * ring);
            colors[j] = index == 2 ? new Color32(48, 55, 49, 255) :
                (index % 2 == 0 && ring != 2 && ring != 4) ? new Color32(235, 223, 192, 255) :
                new Color32(244, (byte)(84 + index * 10), 24, 255);
            if (ring == 5) continue;
            int next = ring * 8 + (j+1) % 8;
            triangles[t++] = j; triangles[t++] = j+8; triangles[t++] = next;
            triangles[t++] = next; triangles[t++] = j+8; triangles[t++] = next+8;
        }
        var mesh = new Mesh { vertices = vertices, colors32 = colors, triangles = triangles };
        mesh.RecalculateNormals();
        var fish = new GameObject("Carpa");
        fish.transform.SetParent(level.transform, false);
        fish.AddComponent<MeshFilter>().sharedMesh = mesh;
        fish.AddComponent<MeshRenderer>().sharedMaterial = mapMaterials[15];
        koi.Add(fish.transform);
        koiMeshes.Add(mesh);
    }

    private void Swim()
    {
        for (int i = 0; i < koi.Count; i++)
        {
            float a = Time.time * (.14f + .011f*i) + i*2.4f;
            float r = 1.7f + .26f*i;
            Vector3 offset = new Vector3(r*1.25f*Mathf.Cos(a), -.31f, r*.84f*Mathf.Sin(a));
            koi[i].localPosition = fountainVfx.transform.localPosition + offset;
            Vector3 tangent = new Vector3(-1.25f*Mathf.Sin(a), 0, .84f*Mathf.Cos(a));
            koi[i].localRotation = Quaternion.LookRotation(tangent) * Quaternion.Euler(0, 6*Mathf.Sin(8*a), 0);
        }
    }

    private void BuildAtmosphereVfx()
    {
        // Water splash burst VFX (triggered by wading / jumping in Pools & Koi Lake!)
        splashVfx = CreateVfx("Respingos de Água VFX", splashMaterial, Vector3.zero);
        var sm = splashVfx.main;
        sm.loop = false;
        sm.playOnAwake = false;
        sm.simulationSpace = ParticleSystemSimulationSpace.World;
        sm.startLifetime = new ParticleSystem.MinMaxCurve(0.35f, 0.72f);
        sm.startSpeed = new ParticleSystem.MinMaxCurve(2.2f, 4.6f);
        sm.startSize = new ParticleSystem.MinMaxCurve(0.10f, 0.24f);
        sm.gravityModifier = 1.15f;
        sm.maxParticles = 160;
        var sem = splashVfx.emission;
        sem.rateOverTime = 0f;
        var ssh = splashVfx.shape;
        ssh.shapeType = ParticleSystemShapeType.Hemisphere;
        ssh.radius = 0.35f;
        ssh.rotation = new Vector3(-90f, 0f, 0f);

        // Tropical Rain VFX (follows camera, enabled in Chuva Tropical weather!)
        rainVfx = CreateVfx("Chuva Tropical VFX", rainMaterial, Vector3.zero);
        var rm = rainVfx.main;
        rm.loop = true;
        rm.playOnAwake = false;
        rm.simulationSpace = ParticleSystemSimulationSpace.World;
        rm.startLifetime = 0.85f;
        rm.startSpeed = 24f;
        rm.startSize = new ParticleSystem.MinMaxCurve(.012f,.026f);
        rm.maxParticles = 1350;
        var rem = rainVfx.emission;
        rem.rateOverTime = 1450f;
        var rsh = rainVfx.shape;
        rsh.shapeType = ParticleSystemShapeType.Box;
        rsh.scale = new Vector3(38f, 1f, 38f);
        rsh.rotation = new Vector3(96f, 0f, 0f);
        ParticleSystemRenderer rpr = rainVfx.GetComponent<ParticleSystemRenderer>();
        rpr.renderMode = ParticleSystemRenderMode.Stretch;
        rpr.velocityScale = 0.018f;
        rpr.lengthScale = 3.2f;

        // Ambient Drifting Leaves / Sunlit Motes VFX
        leafVfx = CreateVfx("Folhas ao Vento VFX", leafMaterial, Vector3.zero);
        var lm = leafVfx.main;
        lm.loop = true;
        lm.simulationSpace = ParticleSystemSimulationSpace.World;
        lm.startLifetime = new ParticleSystem.MinMaxCurve(4.5f, 7.5f);
        lm.startSpeed = new ParticleSystem.MinMaxCurve(0.4f, 1.1f);
        lm.startSize = new ParticleSystem.MinMaxCurve(.06f, .12f);
        lm.startRotation = new ParticleSystem.MinMaxCurve(0f, Mathf.PI * 2f);
        var spin = leafVfx.rotationOverLifetime;
        spin.enabled = true;
        spin.z = 1.3f;
        lm.gravityModifier = 0.04f;
        lm.maxParticles = 90;
        var lem = leafVfx.emission;
        lem.rateOverTime = 11f;
        var lsh = leafVfx.shape;
        lsh.shapeType = ParticleSystemShapeType.Box;
        lsh.scale = new Vector3(34f, 10f, 34f);
    }

    public bool SampleWater(Vector3 playerPos, out float submergeDepth, out float surfaceY)
    {
        for (int i = 0; i < waterZones.Count; i++)
        {
            WaterZoneData z = waterZones[i];
            if (z.Contains(playerPos) && playerPos.y <= z.y + 0.18f && playerPos.y >= z.y - z.depth - 0.8f)
            {
                surfaceY = z.y;
                submergeDepth = Mathf.Clamp(z.y - playerPos.y + 0.18f, 0.08f, z.depth);
                return true;
            }
        }
        submergeDepth = 0f;
        surfaceY = 0f;
        return false;
    }

    public void TriggerWaterSplash(Vector3 worldPos, bool bigSplash)
    {
        if (splashVfx == null) return;
        splashVfx.transform.position = worldPos + Vector3.up * 0.08f;
        splashVfx.Emit(bigSplash ? 26 : 7);
    }

    public void SyncCameraAtmosphere(Vector3 camPos)
    {
        UpdateGrass(camPos);
        if (skyDome != null) skyDome.transform.position = camPos;
        if (rainVfx != null) rainVfx.transform.position = camPos + Vector3.up * 16f;
        if (leafVfx != null) leafVfx.transform.position = camPos + Vector3.up * 4.5f;
    }

    private void BuildIndexedGeometry(MapData map)
    {
        int rawVertCount = map.positions.Length / 3;
        var rawVerts = new Vector3[rawVertCount];
        for (int i = 0; i < rawVertCount; i++)
            rawVerts[i] = new Vector3(map.positions[i * 3], map.positions[i * 3 + 1], map.positions[i * 3 + 2]);

        var visible = new List<Vector3>(rawVertCount + 4096);
        var colors = new List<Color32>(rawVertCount + 4096);
        var submeshes = new List<int>[mapMaterials.Length];
        for (int i = 0; i < submeshes.Length; i++) submeshes[i] = new List<int>();

        var splitMap = new Dictionary<long, int>(rawVertCount + 4096);
        int triCount = map.visTiles.Length;
        for (int t = 0; t < triCount; t++)
        {
            int tile = map.visTiles[t];
            if (tile < 0 || tile >= map.tiles.Length) continue;
            int surf = map.tileSurfaces != null && tile < map.tileSurfaces.Length
                ? Mathf.Clamp(map.tileSurfaces[tile], 0, mapMaterials.Length - 1) : 0;
            Color32 shade = UnpackColor(map.tileColors != null && tile < map.tileColors.Length ? map.tileColors[tile] : 0xD8D8D8);
            List<int> sub = submeshes[surf];
            int baseIdx = t * 3;
            for (int corner = 0; corner < 3; corner++)
            {
                int orig = map.visIndices[baseIdx + corner];
                long key = ((long)orig << 16) | (uint)(tile & 0xFFFF);
                if (!splitMap.TryGetValue(key, out int mapped))
                {
                    mapped = visible.Count;
                    splitMap.Add(key, mapped);
                    visible.Add(rawVerts[orig]);
                    colors.Add(shade);
                }
                sub.Add(mapped);
            }
        }

        visibleMesh = new Mesh { indexFormat = visible.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        visibleMesh.SetVertices(visible);
        visibleMesh.subMeshCount = submeshes.Length;
        for (int i = 0; i < submeshes.Length; i++) visibleMesh.SetTriangles(submeshes[i], i, false);
        visibleMesh.SetColors(colors);
        visibleMesh.RecalculateNormals();
        visibleMesh.RecalculateBounds();
        level.AddComponent<MeshFilter>().sharedMesh = visibleMesh;
        level.AddComponent<MeshRenderer>().sharedMaterials = mapMaterials;

        collisionMesh = new Mesh { indexFormat = rawVertCount > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        collisionMesh.SetVertices(rawVerts);
        collisionMesh.SetTriangles(map.colIndices != null && map.colIndices.Length > 0 ? map.colIndices : map.visIndices, 0);
        collisionMesh.RecalculateBounds();
        level.AddComponent<MeshCollider>().sharedMesh = collisionMesh;
        Physics.SyncTransforms();
    }

    private void BuildBrushGeometry(MapData map, bool escort)
    {
        var visible = new List<Vector3>(map.vertices.Length / 3);
        var collision = new List<Vector3>(map.vertices.Length / 3);
        var colors = new List<Color32>(map.vertices.Length / 3);
        var submeshes = new List<int>[mapMaterials.Length];
        for (int i = 0; i < submeshes.Length; i++) submeshes[i] = new List<int>();
        for (int i = 0; i < map.colors.Length; i++)
        {
            int index = map.colors[i];
            int first = i * 9;
            Vector3 a = ReadVertex(map.vertices, first);
            Vector3 b = ReadVertex(map.vertices, first + 3);
            Vector3 c = ReadVertex(map.vertices, first + 6);
            collision.Add(a);
            collision.Add(b);
            collision.Add(c);
            if (index < 0) continue;

            string name = map.tiles[index];
            Vector3 normal = Vector3.Cross(b - a, c - a).normalized;
            Surface surface = ClassifySurface(name, normal);
            Color32 shade = SurfaceTint(name, surface, escort);

            List<int> triangles = submeshes[(int)surface];
            int start = visible.Count;
            triangles.Add(start);
            triangles.Add(start + 1);
            triangles.Add(start + 2);
            visible.Add(a);
            visible.Add(b);
            visible.Add(c);
            for (int corner = 0; corner < 3; corner++)
                colors.Add(shade);
        }
        visibleMesh = new Mesh { indexFormat = visible.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        visibleMesh.SetVertices(visible);
        visibleMesh.subMeshCount = submeshes.Length;
        for (int i = 0; i < submeshes.Length; i++) visibleMesh.SetTriangles(submeshes[i], i, false);
        visibleMesh.SetColors(colors);
        visibleMesh.RecalculateNormals();
        visibleMesh.RecalculateBounds();
        level.AddComponent<MeshFilter>().sharedMesh = visibleMesh;
        level.AddComponent<MeshRenderer>().sharedMaterials = mapMaterials;
        collisionMesh = CreateMesh(collision);
        level.AddComponent<MeshCollider>().sharedMesh = collisionMesh;
        Physics.SyncTransforms();
    }

    private static Color32 UnpackColor(int rgb)
    {
        return new Color32((byte)((rgb >> 16) & 255), (byte)((rgb >> 8) & 255), (byte)(rgb & 255), 255);
    }

    private static Mesh CreateMesh(List<Vector3> vertices)
    {
        var mesh = new Mesh { indexFormat = vertices.Count > 65535 ? IndexFormat.UInt32 : IndexFormat.UInt16 };
        mesh.SetVertices(vertices);
        var indices = new int[vertices.Count];
        for (int i = 0; i < indices.Length; i++) indices[i] = i;
        mesh.SetTriangles(indices, 0);
        return mesh;
    }

    private static Vector3 ReadVertex(float[] vertices, int offset)
    {
        return new Vector3(vertices[offset], vertices[offset + 1], vertices[offset + 2]);
    }

    private static Surface ClassifySurface(string name, Vector3 normal)
    {
        if (name.Contains("water/")) return Surface.Water;
        if (name.StartsWith("glass/")) return Surface.Glass;
        if (name.StartsWith("wood/")) return Surface.Wood;
        if (name.StartsWith("brick/")) return Surface.Bricks;
        if (name.StartsWith("tile/") || name.EndsWith("/graygrid")) return Surface.Tiles;
        if (name.StartsWith("metal/") || name.Contains("trim") || name.StartsWith("signs/")) return Surface.Metal;
        if (name.StartsWith("nature/") || name.Contains("grass")) return Surface.Terrain;
        if (name.Contains("floor") || (normal.y > 0.65f && !name.Contains("wall"))) return Surface.Floor;
        return Surface.Wall;
    }

    private static Color32 SurfaceTint(string name, Surface surface, bool escort)
    {
        if (surface == Surface.Water) return new Color32(74, 128, 137, 255);
        if (surface == Surface.Glass) return new Color32(137, 180, 201, 255);
        if (name.Contains("blue") || name.EndsWith("blu")) return new Color32(149, 193, 233, 255);
        if (name.Contains("red")) return new Color32(237, 161, 142, 255);
        if (name.Contains("hazard")) return new Color32(243, 204, 101, 255);
        if (name.Contains("grass")) return new Color32(168, 187, 141, 255);
        if (surface == Surface.Metal) return new Color32(218, 231, 239, 255);
        return escort ? new Color32(255, 240, 221, 255) : new Color32(225, 235, 245, 255);
    }

    private LineRenderer CreateLine(string name, Material material, float width)
    {
        var line = new GameObject(name).AddComponent<LineRenderer>();
        line.transform.SetParent(level.transform, false);
        line.sharedMaterial = material;
        line.startWidth = line.endWidth = width;
        line.shadowCastingMode = ShadowCastingMode.Off;
        line.receiveShadows = false;
        return line;
    }

    private static void UpdateGroundRing(LineRenderer line, Vector3 center, float radius)
    {
        if (line == null) return;
        int count = line.positionCount;
        for (int i = 0; i < count; i++)
        {
            float radians = i * Mathf.PI * 2f / count;
            Vector3 point = center + new Vector3(Mathf.Cos(radians) * radius, 0f, Mathf.Sin(radians) * radius);
            if (Physics.Raycast(point + Vector3.up * 6f, Vector3.down, out RaycastHit hit, 12f, ~4))
                point.y = hit.point.y;
            line.SetPosition(i, point + Vector3.up * 0.11f);
        }
    }

    private static GameObject Block(string name, Transform root, Material material, Vector3 position, Vector3 size, bool solid = false)
    {
        GameObject block = GameObject.CreatePrimitive(PrimitiveType.Cube);
        block.name = name;
        block.transform.SetParent(root, false);
        block.transform.localPosition = position;
        block.transform.localScale = size;
        block.GetComponent<Renderer>().sharedMaterial = material;
        Collider collider = block.GetComponent<Collider>();
        if (!solid && collider != null) collider.enabled = false;
        return block;
    }

    private void BuildPayload()
    {
        cart = new GameObject("Carga");
        cart.transform.SetParent(level.transform, false);
        BoxCollider volume = cart.AddComponent<BoxCollider>();
        volume.center = Vector3.up * 1.275f;
        volume.size = new Vector3(2.8f, 2.55f, 4.8f);
        Block("Chassi", cart.transform, trackMaterial, new Vector3(0f, 0.34f, 0f), new Vector3(2.8f, 0.68f, 4.7f));
        Block("Carregamento", cart.transform, neutralMaterial, new Vector3(0f, 1.38f, 0f), new Vector3(2.55f, 1.38f, 4.15f));
        Block("Travessa", cart.transform, blueMaterial, new Vector3(0f, 2.25f, 0f), new Vector3(2.75f, 0.38f, 2.85f));
        Block("Núcleo", cart.transform, mintMaterial, new Vector3(0f, 2.52f, 0f), new Vector3(1.1f, 0.14f, 1.85f));
        Block("Farol", cart.transform, mintMaterial, new Vector3(0f, 0.92f, 2.34f), new Vector3(2.15f, 0.22f, 0.14f));
        Block("Lanterna", cart.transform, redMaterial, new Vector3(0f, 0.92f, -2.34f), new Vector3(2.15f, 0.22f, 0.14f));
        for (int end = -1; end <= 1; end += 2)
            Block("Para-choque", cart.transform, trackMaterial, new Vector3(0f, 0.52f, 2.29f * end), new Vector3(2.86f, 0.26f, 0.22f));
    }

    private void BuildCheckpoints(Vector3[] route, float[] checkpoints)
    {
        float[] fracs = checkpoints != null && checkpoints.Length >= 3 ? checkpoints : new[] { 1f / 3f, 2f / 3f, 1f };
        var dists = new float[route.Length];
        for (int i = 1; i < route.Length; i++)
            dists[i] = dists[i - 1] + Vector3.Distance(route[i - 1], route[i]);
        float total = dists[dists.Length - 1];
        if (total < 1f) return;

        for (int c = 0; c < 3; c++)
        {
            float targetDist = total * Mathf.Clamp01(fracs[c]);
            SampleRoute(route, dists, targetDist, out Vector3 pos, out Vector3 forward);
            forward.y = 0f;
            if (forward.sqrMagnitude < 0.001f) forward = Vector3.forward;
            forward.Normalize();

            var gate = new GameObject($"Checkpoint {c + 1}");
            gate.transform.SetParent(level.transform, false);
            gate.transform.SetPositionAndRotation(pos, Quaternion.LookRotation(forward, Vector3.up));

            Material accent = c == 2 ? abilityMaterial : neutralMaterial;
            var parts = new List<Renderer>(4);
            parts.Add(Block("Faixa", gate.transform, accent, new Vector3(0f, 0.09f, 0f), new Vector3(6.6f, 0.06f, 0.36f)).GetComponent<Renderer>());
            parts.Add(Block("Pilar E", gate.transform, accent, new Vector3(-3.55f, 2.2f, 0f), new Vector3(0.28f, 4.4f, 0.28f)).GetComponent<Renderer>());
            parts.Add(Block("Pilar D", gate.transform, accent, new Vector3(3.55f, 2.2f, 0f), new Vector3(0.28f, 4.4f, 0.28f)).GetComponent<Renderer>());
            parts.Add(Block("Pórtico", gate.transform, accent, new Vector3(0f, 4.4f, 0f), new Vector3(7.38f, 0.24f, 0.24f)).GetComponent<Renderer>());
            checkpointGates.Add(new CheckpointVisual { Renderers = parts.ToArray(), Captured = false });
        }
    }

    private void BuildZonePosts(Vector3 center, float radius)
    {
        for (int i = 0; i < 4; i++)
        {
            float rad = (i * 90f + 45f) * Mathf.Deg2Rad;
            Vector3 p = center + new Vector3(Mathf.Cos(rad) * radius, 0f, Mathf.Sin(rad) * radius);
            if (Physics.Raycast(p + Vector3.up * 6f, Vector3.down, out RaycastHit hit, 12f, ~4))
                p.y = hit.point.y;
            GameObject post = Block($"Marco Zona {i + 1}", level.transform, neutralMaterial, p + Vector3.up * 1.4f, new Vector3(0.18f, 2.8f, 0.18f));
            zonePosts.Add(post.GetComponent<Renderer>());
        }
    }

    private static void SampleRoute(Vector3[] route, float[] dists, float d, out Vector3 pos, out Vector3 forward)
    {
        for (int i = 1; i < route.Length; i++)
        {
            if (d <= dists[i] || i == route.Length - 1)
            {
                float seg = Mathf.Max(0.0001f, dists[i] - dists[i - 1]);
                float t = Mathf.Clamp01((d - dists[i - 1]) / seg);
                pos = Vector3.Lerp(route[i - 1], route[i], t);
                forward = (route[i] - route[i - 1]).normalized;
                return;
            }
        }
        pos = route[0];
        forward = Vector3.forward;
    }

    public void Receive(SandboxObjective objective, SandboxAbilityObject[] received)
    {
        if (cart != null && objective != null)
        {
            cartTarget = objective.position;
            if (objective.forward.sqrMagnitude > 0.001f) cartRotation = Quaternion.LookRotation(objective.forward, Vector3.up);
            if (payloadRing != null)
            {
                payloadRing.sharedMaterial = objective.objectiveState == "avancando" ? blueMaterial
                    : objective.objectiveState == "contestado" ? redMaterial
                    : objective.objectiveState == "recuando" ? abilityMaterial
                    : neutralMaterial;
            }
            for (int i = 0; i < checkpointGates.Count; i++)
            {
                bool cap = objective.checkpoints > i;
                if (cap != checkpointGates[i].Captured)
                {
                    checkpointGates[i].Captured = cap;
                    Material mat = cap ? mintMaterial : (i == 2 ? abilityMaterial : neutralMaterial);
                    foreach (Renderer r in checkpointGates[i].Renderers) r.sharedMaterial = mat;
                }
            }
        }
        if (zone != null && objective != null)
        {
            Material mat = objective.contested ? abilityMaterial
                : objective.owner == 0 ? blueMaterial
                : objective.owner == 1 ? redMaterial
                : neutralMaterial;
            zone.sharedMaterial = mat;
            for (int i = 0; i < zonePosts.Count; i++) zonePosts[i].sharedMaterial = mat;
        }

        missing.Clear();
        foreach (string id in effects.Keys) missing.Add(id);
        if (received != null)
        {
            foreach (SandboxAbilityObject snapshot in received)
            {
                missing.Remove(snapshot.id);
                if (!effects.TryGetValue(snapshot.id, out Effect effect) || effect.Type != snapshot.type)
                {
                    if (effect != null) Object.Destroy(effect.Body);
                    var body = new GameObject(snapshot.type);
                    body.transform.SetParent(parent, false);
                    body.transform.position = snapshot.Position;
                    effect = new Effect { Body = body, Type = snapshot.type };
                    effects[snapshot.id] = effect;
                    if (snapshot.type == "blast")
                    {
                        Block("Onda de impacto", body.transform, abilityMaterial, Vector3.zero,
                            new Vector3(snapshot.size * 2, 0.08f, snapshot.size * 2));
                    }
                    else if (snapshot.type == "car")
                    {
                        Material team = snapshot.team == 0 ? blueMaterial : redMaterial;
                        Block("Chassi", body.transform, trackMaterial, Vector3.zero, new Vector3(0.75f, 0.22f, 1.25f));
                        Block("Carroceria", body.transform, team, new Vector3(0f, 0.19f, 0f), new Vector3(0.69f, 0.24f, 0.72f));
                    }
                    else
                        Block("Lata", body.transform, neutralMaterial, Vector3.zero, new Vector3(0.13f, 0.22f, 0.13f));
                }
                effect.Target = snapshot.Position;
                effect.Yaw = snapshot.yaw;
            }
        }
        foreach (string id in missing)
        {
            Object.Destroy(effects[id].Body);
            effects.Remove(id);
        }
    }

    public bool TryGetEffect(string id, out Transform effect)
    {
        if (!string.IsNullOrEmpty(id) && effects.TryGetValue(id, out Effect value))
        {
            effect = value.Body.transform;
            return true;
        }
        effect = null;
        return false;
    }

    public bool TryGetPayloadCarry(Vector3 playerPosition, float playerRadius, out Vector3 displacement)
    {
        displacement = Vector3.zero;
        if (cart == null) return false;
        Vector3 local = cart.transform.InverseTransformPoint(playerPosition);
        if (Mathf.Abs(local.x) <= 1.55f && Mathf.Abs(local.z) <= 2.55f && local.y >= 2.15f && local.y <= 3.05f)
        {
            if (cartFrameDelta.sqrMagnitude > 1e-8f)
            {
                displacement = cartFrameDelta;
                return true;
            }
            return false;
        }
        float halfX = 1.4f + playerRadius + 0.06f;
        float halfZ = 2.4f + playerRadius + 0.06f;
        if (Mathf.Abs(local.x) < halfX && Mathf.Abs(local.z) < halfZ && local.y > -0.25f && local.y < 2.45f)
        {
            float penX = halfX - Mathf.Abs(local.x);
            float penZ = halfZ - Mathf.Abs(local.z);
            Vector3 localPush = penX < penZ
                ? new Vector3(local.x >= 0f ? penX : -penX, 0f, 0f)
                : new Vector3(0f, 0f, local.z >= 0f ? penZ : -penZ);
            Vector3 worldPush = cart.transform.TransformVector(localPush);
            worldPush.y = 0f;
            displacement = worldPush;
            return true;
        }
        return false;
    }

    public void Tick(float frame)
    {
        Swim();
        float blend = 1f - Mathf.Exp(-19f * frame);
        if (cart != null)
        {
            lastCartPosition = cart.transform.position;
            if (Vector3.Distance(cart.transform.position, cartTarget) > 5f) cart.transform.position = cartTarget;
            else cart.transform.position = Vector3.Lerp(cart.transform.position, cartTarget, blend);
            cart.transform.rotation = Quaternion.Slerp(cart.transform.rotation, cartRotation, blend);
            cartFrameDelta = cart.transform.position - lastCartPosition;
            if (cartFrameDelta.sqrMagnitude > 25f) cartFrameDelta = Vector3.zero;

            payloadRingRefresh -= frame;
            if (payloadRing != null && (cartFrameDelta.sqrMagnitude > 0.0004f || payloadRingRefresh <= 0f))
            {
                payloadRingRefresh = 0.12f;
                UpdateGroundRing(payloadRing, cart.transform.position, 6f);
            }
        }
        foreach (Effect effect in effects.Values)
        {
            effect.Body.transform.position = Vector3.Lerp(effect.Body.transform.position, effect.Target, blend);
            effect.Body.transform.rotation = Quaternion.Euler(0f, effect.Yaw, 0f);
        }
    }

    private void Clear()
    {
        if (level != null)
        {
            level.SetActive(false);
            Object.Destroy(level);
        }
        if (visibleMesh != null) Object.Destroy(visibleMesh);
        if (collisionMesh != null) Object.Destroy(collisionMesh);
        foreach (var patch in grassCells.Values) Object.Destroy(patch.filter.sharedMesh);
        foreach (var patch in spareGrass) Object.Destroy(patch.sharedMesh);
        grassCells.Clear();
        spareGrass.Clear();
        grassRoots.Clear();
        lastGrassCenter = Vector2.positiveInfinity;
        foreach (var mesh in koiMeshes) Object.Destroy(mesh);
        koiMeshes.Clear();
        koi.Clear();
        if (foliageMesh != null) Object.Destroy(foliageMesh);
        foreach (Effect effect in effects.Values) Object.Destroy(effect.Body);
        effects.Clear();
        checkpointGates.Clear();
        zonePosts.Clear();
        waterZones.Clear();
        level = cart = skyDome = null;
        zone = payloadRing = null;
        fountainVfx = splashVfx = rainVfx = leafVfx = null;
        cartFrameDelta = Vector3.zero;
    }

    public void Dispose()
    {
        Clear();
        foreach (Material material in mapMaterials) Object.Destroy(material);
        if (skyMaterial != null) Object.Destroy(skyMaterial);
        if (grassMaterial != null) Object.Destroy(grassMaterial);
        if (foliageMaterial != null) Object.Destroy(foliageMaterial);
        if (towerMaterial != null) Object.Destroy(towerMaterial);
        Object.Destroy(blueMaterial);
        Object.Destroy(redMaterial);
        Object.Destroy(neutralMaterial);
        Object.Destroy(abilityMaterial);
        Object.Destroy(trackMaterial);
        Object.Destroy(mintMaterial);
        Object.Destroy(splashMaterial);
        Object.Destroy(rainMaterial);
        Object.Destroy(leafMaterial);
    }
}
