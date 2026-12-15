using System.Collections.Generic;
using UnityEngine;

public sealed class StreetRun : MonoBehaviour
{
    private enum GameState { Menu, Running, Paused, Lost, Finished }

    private sealed class Checkpoint
    {
        public Transform Root;
        public int CargoLane;
        public int BarrierLane;
        public int TokenLane;
        public Transform Token;
        public bool Resolved;
    }

    private const float CourseLength = 500f;
    private const float TileLength = 20f;
    private const float LaneWidth = 2.6f;
    private static readonly Vector2 LogicalSize = new Vector2(1200f, 750f);
    private static readonly Color Ink = new Color32(15, 22, 34, 255);
    private static readonly Color Paper = new Color32(241, 247, 255, 255);
    private static readonly Color Teal = new Color32(116, 248, 204, 255);
    private static readonly Color Amber = new Color32(255, 195, 107, 255);
    private static readonly Color Sky = new Color32(38, 51, 71, 255);

    private readonly List<Transform> tiles = new List<Transform>();
    private readonly List<Checkpoint> checkpoints = new List<Checkpoint>();
    private readonly List<Material> materials = new List<Material>();
    private Camera view;
    private Shader streetShader;
    private Material asphalt, brick, pavement, marking, dark, teal, amber, cargo, barrier, streetlight;
    private Mesh cargoMesh, barrierMesh, streetlightMesh;
    private Transform runner, leftArm, rightArm, leftLeg, rightLeg, scarf;
    private GUIStyle title, label, button;
    private GameState state = GameState.Menu;
    private float distance, nextCheckpoint, altitude, riseSpeed, impact;
    private int lane, shields, tokens, rowsSpawned;
    private bool touchControls;

    private void Awake()
    {
        Application.targetFrameRate = 60;
        touchControls = Input.touchSupported;
        streetShader = Load<Shader>("Street");
        cargoMesh = Load<Mesh>("Cargo");
        barrierMesh = Load<Mesh>("Barrier");
        streetlightMesh = Load<Mesh>("Streetlight");
        asphalt = MakeMaterial(Color.white, "Asphalt", new Vector2(2f, 4f));
        brick = MakeMaterial(new Color32(141, 159, 188, 255), "Brick", new Vector2(2f, 3f));
        pavement = MakeMaterial(new Color32(95, 114, 139, 255));
        marking = MakeMaterial(new Color32(165, 189, 205, 255));
        dark = MakeMaterial(new Color32(39, 50, 70, 255));
        teal = MakeMaterial(Teal);
        amber = MakeMaterial(Amber);
        cargo = MakeMaterial(Color.white, "CargoTexture");
        barrier = MakeMaterial(Color.white, "BarrierTexture");
        streetlight = MakeMaterial(Color.white, "StreetlightTexture");

        view = gameObject.AddComponent<Camera>();
        view.clearFlags = CameraClearFlags.SolidColor;
        view.backgroundColor = Sky;
        view.fieldOfView = 53f;
        view.farClipPlane = 125f;
        for (int i = 0; i < 7; i++) tiles.Add(BuildTile(i));
        BuildRunner();
        ResetCourse();
        UpdateCamera(1f);
    }

    private void OnDestroy()
    {
        foreach (Material material in materials) Destroy(material);
    }

    private void OnApplicationFocus(bool focused)
    {
        if (!focused && state == GameState.Running) state = GameState.Paused;
    }

    private static T Load<T>(string name) where T : Object => Resources.Load<T>("TheDrs/Run/" + name);

    private Material MakeMaterial(Color color, string texture = null, Vector2 tiling = default)
    {
        var material = new Material(streetShader) { color = color };
        if (texture != null)
        {
            material.mainTexture = Load<Texture2D>(texture);
            material.mainTextureScale = tiling == default ? Vector2.one : tiling;
        }
        materials.Add(material);
        return material;
    }

    private Transform BuildTile(int variation)
    {
        Transform tile = new GameObject("Quadra " + variation).transform;
        Box(tile, asphalt, new Vector3(0f, -0.15f, 10f), new Vector3(9.8f, 0.27f, TileLength));
        for (int side = -1; side <= 1; side += 2)
        {
            Box(tile, pavement, new Vector3(side * 6f, -0.02f, 10f), new Vector3(2.25f, 0.20f, TileLength));
            Box(tile, amber, new Vector3(side * 4.95f, 0.008f, 10f), new Vector3(0.09f, 0.025f, TileLength));
            for (int dash = 0; dash < 4; dash++)
            {
                Box(tile, marking, new Vector3(side * LaneWidth / 2f, 0.005f, 1.5f + dash * 5f),
                    new Vector3(0.07f, 0.021f, 2.1f));
            }

            float height = 6f + (variation * 5 + side + 9) % 7;
            Box(tile, brick, new Vector3(side * 10.2f, height / 2f, 6f), new Vector3(5.4f, height, 10.4f));
            Box(tile, dark, new Vector3(side * 7.45f, 1.15f, 6.5f), new Vector3(0.11f, 2.3f, 2.7f));
            Box(tile, side > 0 ? amber : teal, new Vector3(side * 7.4f, 3.25f, 6.5f),
                new Vector3(0.12f, 0.19f, 2.9f));
            Box(tile, brick, new Vector3(side * 11.9f, height * 0.58f, 16f), new Vector3(7.1f, height * 1.15f, 8.4f));
            for (int window = 0; window < 3; window++)
            {
                Box(tile, (window + variation) % 3 == 0 ? amber : dark,
                    new Vector3(side * 7.45f, height * 0.63f, 3.6f + window * 2.05f),
                    new Vector3(0.10f, 1.12f, 0.86f));
            }
            Transform lamp = Model(tile, streetlightMesh, streetlight,
                new Vector3(side * 5.5f, 0.08f, 12f), new Vector3(2.15f, 5.2f, 0.62f));
            lamp.localRotation = Quaternion.Euler(0f, side == 1 ? 180f : 0f, 0f);
        }
        return tile;
    }

    private void BuildRunner()
    {
        runner = new GameObject("Corredor").transform;
        Box(runner, teal, new Vector3(0f, 1.22f, 0f), new Vector3(0.69f, 0.73f, 0.39f));
        Box(runner, dark, new Vector3(0f, 1.24f, -0.26f), new Vector3(0.51f, 0.55f, 0.22f));
        Box(runner, amber, new Vector3(0f, 1.29f, -0.38f), new Vector3(0.34f, 0.08f, 0.028f));
        Box(runner, dark, new Vector3(0f, 1.84f, 0.02f), new Vector3(0.49f, 0.44f, 0.43f));
        scarf = Box(runner, amber, new Vector3(0.17f, 1.58f, -0.31f), new Vector3(0.14f, 0.09f, 0.42f));
        leftArm = BuildLimb(-0.45f, 1.49f, 0.55f, teal);
        rightArm = BuildLimb(0.45f, 1.49f, 0.55f, teal);
        leftLeg = BuildLimb(-0.21f, 0.9f, 0.89f, dark);
        rightLeg = BuildLimb(0.21f, 0.9f, 0.89f, dark);
    }

    private Transform BuildLimb(float x, float height, float length, Material color)
    {
        Transform joint = new GameObject("Articulação").transform;
        joint.SetParent(runner, false);
        joint.localPosition = new Vector3(x, height, 0f);
        Box(joint, color, new Vector3(0f, -length / 2f, 0f), new Vector3(0.19f, length, 0.19f));
        Box(joint, amber, new Vector3(0f, -length + 0.05f, 0.05f), new Vector3(0.21f, 0.12f, 0.27f));
        return joint;
    }

    private static Transform Box(Transform parent, Material material, Vector3 position, Vector3 size)
    {
        GameObject obj = GameObject.CreatePrimitive(PrimitiveType.Cube);
        Destroy(obj.GetComponent<Collider>());
        obj.transform.SetParent(parent, false);
        obj.transform.localPosition = position;
        obj.transform.localScale = size;
        obj.GetComponent<Renderer>().sharedMaterial = material;
        return obj.transform;
    }

    private static Transform Model(Transform parent, Mesh mesh, Material material, Vector3 position, Vector3 size)
    {
        if (mesh == null) return Box(parent, material, position + Vector3.up * size.y / 2f, size);
        var obj = new GameObject(mesh.name, typeof(MeshFilter), typeof(MeshRenderer));
        obj.GetComponent<MeshFilter>().sharedMesh = mesh;
        obj.GetComponent<MeshRenderer>().sharedMaterial = material;
        obj.transform.SetParent(parent, false);
        Bounds bounds = mesh.bounds;
        var scale = new Vector3(size.x / bounds.size.x, size.y / bounds.size.y, size.z / bounds.size.z);
        obj.transform.localPosition = position - Vector3.Scale(
            new Vector3(bounds.center.x, bounds.min.y, bounds.center.z), scale);
        obj.transform.localScale = scale;
        return obj.transform;
    }

    private void ResetCourse()
    {
        foreach (Checkpoint checkpoint in checkpoints) Destroy(checkpoint.Root.gameObject);
        checkpoints.Clear();
        for (int i = 0; i < tiles.Count; i++) tiles[i].position = Vector3.forward * ((i - 1) * TileLength);
        lane = 0;
        shields = 3;
        tokens = rowsSpawned = 0;
        distance = altitude = riseSpeed = impact = 0f;
        runner.position = Vector3.zero;
        nextCheckpoint = 25f;
        PopulateRoad();
    }

    private void Begin()
    {
        ResetCourse();
        state = GameState.Running;
    }

    private void PopulateRoad()
    {
        while (nextCheckpoint < CourseLength && nextCheckpoint - distance < 100f)
        {
            int cargoLane = rowsSpawned == 0 ? 0 : Random.Range(-1, 2);
            int tokenLane = cargoLane == -1 ? 1 : -1;
            int barrierLane = rowsSpawned >= 3 && rowsSpawned % 3 != 0 ? -(cargoLane + tokenLane) : 2;
            Transform row = new GameObject("Obstáculos").transform;
            row.position = Vector3.forward * (nextCheckpoint - distance);
            Model(row, cargoMesh, cargo, new Vector3(cargoLane * LaneWidth, 0f, 0f),
                new Vector3(1.68f, 0.77f, 0.86f));
            Box(row, amber, new Vector3(cargoLane * LaneWidth, 0.68f, -0.47f), new Vector3(1.65f, 0.11f, 0.07f));
            if (barrierLane < 2)
            {
                Model(row, barrierMesh, barrier, new Vector3(barrierLane * LaneWidth, 0f, 0f),
                    new Vector3(0.72f, 1.48f, 2.12f)).Rotate(0f, 90f, 0f);
                Box(row, amber, new Vector3(barrierLane * LaneWidth, 1.25f, -0.39f), new Vector3(1.87f, 0.14f, 0.06f));
            }
            Transform token = Box(row, teal, new Vector3(tokenLane * LaneWidth, 0.75f, 0f), Vector3.one * 0.42f);
            checkpoints.Add(new Checkpoint
            {
                Root = row, CargoLane = cargoLane, BarrierLane = barrierLane, TokenLane = tokenLane, Token = token,
            });
            nextCheckpoint += Mathf.Lerp(19f, 15f, nextCheckpoint / CourseLength);
            rowsSpawned++;
        }
    }

    private void Update()
    {
        if (state == GameState.Menu || state == GameState.Lost || state == GameState.Finished)
        {
            if (Pressed(KeyCode.Return, KeyCode.Space)) Begin();
            return;
        }
        if (Input.GetKeyDown(KeyCode.P))
        {
            if (state == GameState.Paused) state = GameState.Running;
            else state = GameState.Paused;
        }
        if (state != GameState.Running) return;

        if (Pressed(KeyCode.A, KeyCode.LeftArrow)) Move(-1);
        if (Pressed(KeyCode.D, KeyCode.RightArrow)) Move(1);
        if (Pressed(KeyCode.W, KeyCode.UpArrow) || Input.GetKeyDown(KeyCode.Space)) Jump();
        float dt = Mathf.Min(Time.deltaTime, 0.05f);
        float advance = Speed * dt;
        distance = Mathf.Min(CourseLength, distance + advance);
        impact = Mathf.Max(0f, impact - dt);
        UpdateRunner(dt);
        UpdateTrack(advance);
        UpdateCamera(1f - Mathf.Exp(-5f * dt));
        if (state == GameState.Running && distance >= CourseLength) state = GameState.Finished;
    }

    private float Speed => Mathf.Lerp(11.5f, 22f, distance / CourseLength);
    private static bool Pressed(KeyCode first, KeyCode second) => Input.GetKeyDown(first) || Input.GetKeyDown(second);
    private void Move(int direction) => lane = Mathf.Clamp(lane + direction, -1, 1);

    private void Jump()
    {
        if (altitude <= 0f && riseSpeed <= 0f) riseSpeed = 8.3f;
    }

    private void UpdateRunner(float dt)
    {
        if (altitude > 0f || riseSpeed > 0f)
        {
            altitude = Mathf.Max(0f, altitude + riseSpeed * dt);
            riseSpeed -= 23f * dt;
            if (altitude == 0f) riseSpeed = 0f;
        }
        float x = Mathf.MoveTowards(runner.position.x, lane * LaneWidth, 13f * dt);
        runner.position = new Vector3(x, altitude, 0f);
        float swing = Mathf.Sin(distance * 1.4f) * (altitude > 0.1f ? 12f : 41f);
        leftLeg.localRotation = Quaternion.Euler(swing, 0f, 0f);
        rightLeg.localRotation = Quaternion.Euler(-swing, 0f, 0f);
        leftArm.localRotation = rightLeg.localRotation;
        rightArm.localRotation = leftLeg.localRotation;
        scarf.localRotation = Quaternion.Euler(12f * Mathf.Sin(distance * 2f), 0f, 0f);
    }

    private void UpdateTrack(float advance)
    {
        foreach (Transform tile in tiles)
        {
            tile.position -= Vector3.forward * advance;
            if (tile.position.z <= -TileLength * 2f) tile.position += Vector3.forward * (TileLength * tiles.Count);
        }
        for (int i = checkpoints.Count - 1; i >= 0; i--)
        {
            Checkpoint checkpoint = checkpoints[i];
            checkpoint.Root.position -= Vector3.forward * advance;
            checkpoint.Token.localRotation = Quaternion.Euler(35f, distance * 12f, 45f);
            float z = checkpoint.Root.position.z;
            if (!checkpoint.Resolved && z < 0.55f)
            {
                checkpoint.Resolved = true;
                float x = runner.position.x;
                if (Mathf.Abs(x - checkpoint.BarrierLane * LaneWidth) < 1.07f ||
                    (altitude < 0.83f && Mathf.Abs(x - checkpoint.CargoLane * LaneWidth) < 1.04f))
                {
                    shields--;
                    impact = 0.45f;
                    if (shields == 0)
                    {
                        state = GameState.Lost;
                        return;
                    }
                }
                if (Mathf.Abs(x - checkpoint.TokenLane * LaneWidth) < 0.96f)
                {
                    tokens++;
                    checkpoint.Token.gameObject.SetActive(false);
                }
            }
            if (z < -11f)
            {
                Destroy(checkpoint.Root.gameObject);
                checkpoints.RemoveAt(i);
            }
        }
        PopulateRoad();
    }

    private void UpdateCamera(float blend)
    {
        Vector3 target = new Vector3(runner.position.x * 0.39f, 4.2f, -7.3f);
        view.transform.position = Vector3.Lerp(view.transform.position, target, blend);
        view.transform.LookAt(new Vector3(runner.position.x * 0.19f, 0.75f, 10f));
    }

    private void OnGUI()
    {
        if (label == null)
        {
            label = new GUIStyle(GUI.skin.label) { alignment = TextAnchor.MiddleLeft };
            title = new GUIStyle(label) { alignment = TextAnchor.MiddleCenter, fontStyle = FontStyle.Bold };
            button = new GUIStyle(title) { fontSize = 20, normal = { textColor = Ink },
                hover = { textColor = Ink }, active = { textColor = Ink } };
        }
        float scale = Mathf.Min(Screen.width / LogicalSize.x, Screen.height / LogicalSize.y);
        Vector2 center = (new Vector2(Screen.width, Screen.height) - LogicalSize * scale) * 0.5f;
        Matrix4x4 original = GUI.matrix;
        GUI.matrix = Matrix4x4.TRS(center, Quaternion.identity, new Vector3(scale, scale, 1f));

        if (state == GameState.Running || state == GameState.Paused)
        {
            DrawHud();
        }
        if (state != GameState.Running) DrawMenu();
        GUI.matrix = original;
    }

    private void DrawHud()
    {
        if (impact > 0f)
        {
            Color flash = new Color(1f, 0.29f, 0.2f, impact * 0.55f);
            Fill(new Rect(0f, 0f, 1200f, 10f), flash);
            Fill(new Rect(0f, 740f, 1200f, 10f), flash);
        }
        Fill(new Rect(32f, 24f, 1136f, 67f), Ink);
        Text(new Rect(53f, 28f, 230f, 50f), "DISTÂNCIA     " + Mathf.FloorToInt(distance) + " / 500 m", 17, Paper);
        Text(new Rect(310f, 28f, 220f, 50f), "PROTEÇÃO     " + shields + " / 3", 17, Amber);
        Text(new Rect(557f, 28f, 230f, 50f), "FICHAS     " + tokens, 17, Teal);
        Fill(new Rect(34f, 88f, 1132f * distance / CourseLength, 3f), Teal);
        if (state != GameState.Running) return;
        if (Action(new Rect(1011f, 39f, 138f, 36f), "Pausa · P")) state = GameState.Paused;
        if (touchControls)
        {
            if (Action(new Rect(40f, 630f, 145f, 80f), "Esquerda")) Move(-1);
            if (Action(new Rect(202f, 630f, 145f, 80f), "Direita")) Move(1);
            if (Action(new Rect(1000f, 630f, 160f, 80f), "Pular")) Jump();
        }
        else
        {
            Fill(new Rect(35f, 689f, 505f, 37f), Ink);
            Text(new Rect(53f, 689f, 471f, 37f), "A/D ou setas   Mudar de faixa     ·     Espaço   Pular", 16, Paper);
        }
    }

    private void DrawMenu()
    {
        Fill(new Rect(0f, 0f, 1200f, 750f), new Color(0.025f, 0.04f, 0.07f, 0.52f));
        Fill(new Rect(288f, 177f, 624f, 395f), Ink);
        Fill(new Rect(288f, 177f, 624f, 3f), Teal);
        bool initial = state == GameState.Menu;
        string heading = initial ? "TheDrs" : state == GameState.Paused ? "Pausa"
            : state == GameState.Finished ? "Rota concluída" : "Fim da corrida";
        string detail = initial ? "Corra 500 metros, desvie das barreiras e recolha fichas."
            : Mathf.FloorToInt(distance) + " m percorridos   ·   " + tokens + " fichas";
        Text(new Rect(310f, 217f, 580f, 33f), "CORRIDA NO DISTRITO", 17, Teal, true);
        Text(new Rect(310f, 248f, 580f, 88f), heading, 59, Paper, true);
        Text(new Rect(310f, 337f, 580f, 39f), detail, 19, Paper, true);
        string action = initial ? "Começar corrida" : state == GameState.Paused ? "Continuar" : "Correr de novo";
        if (Action(new Rect(458f, 409f, 284f, 55f), action))
        {
            if (state == GameState.Paused) state = GameState.Running;
            else Begin();
        }
        if (initial)
            Text(new Rect(310f, 490f, 580f, 32f), "A/D ou setas  ·  Espaço para pular", 16, Paper, true);
    }

    private bool Action(Rect rect, string copy)
    {
        Fill(rect, rect.Contains(Event.current.mousePosition) ? Paper : Teal);
        return GUI.Button(rect, copy, button);
    }

    private void Text(Rect rect, string copy, int size, Color color, bool centered = false)
    {
        GUIStyle style = centered ? title : label;
        style.fontSize = size;
        style.normal.textColor = color;
        GUI.Label(rect, copy, style);
    }

    private static void Fill(Rect rect, Color color)
    {
        Color original = GUI.color;
        GUI.color = color;
        GUI.DrawTexture(rect, Texture2D.whiteTexture);
        GUI.color = original;
    }
}
