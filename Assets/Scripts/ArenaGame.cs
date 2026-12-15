using System.Collections.Generic;
using UnityEngine;

[RequireComponent(typeof(GameManager))]
public sealed class ArenaGame : MonoBehaviour
{
    private const int Width = 1200;
    private const int Height = 800;
    private const int FinalWave = 5;
    private const float DashCooldown = 0.85f;
    private static readonly Vector2 Center = new Vector2(600f, 400f);
    private static readonly Rect Field = new Rect(88f, 122f, 1024f, 558f);
    private static readonly Rect PauseButton = new Rect(997f, 42f, 146f, 35f);
    private static readonly Color Ink = new Color32(15, 12, 20, 255);
    private static readonly Color Ivory = new Color32(248, 232, 205, 255);
    private static readonly Color Gold = new Color32(247, 175, 97, 255);
    private static readonly Color Teal = new Color32(109, 226, 195, 255);
    private static readonly Color Red = new Color32(241, 103, 83, 255);

    private sealed class Enemy
    {
        public Vector2 Position;
        public float Health;
        public float MaxHealth;
        public float Speed;
        public float Radius;
        public float Damage;
        public float Windup;
        public float Recovery;
        public float Flash;
        public Color Color;
    }

    private readonly List<Enemy> enemies = new List<Enemy>();
    private GameManager game;
    private Texture2D arena;
    private Texture2D disk;
    private Texture2D ring;
    private GUIStyle label;
    private GUIStyle button;
    private Vector2 player;
    private Vector2 facing = Vector2.down;
    private Vector2 strikeDirection;
    private Vector2 dashDirection;
    private float health;
    private float attackCooldown;
    private float slash;
    private float dash;
    private float dashCooldown;
    private float protection;
    private float intermission;
    private float announcement;
    private int wave;
    private bool won;
    private bool paused;

    private void Awake()
    {
        game = GetComponent<GameManager>();
        Camera camera = gameObject.AddComponent<Camera>();
        camera.clearFlags = CameraClearFlags.SolidColor;
        camera.backgroundColor = Ink;
        camera.cullingMask = 0;
        arena = Resources.Load<Texture2D>("TheDrs/Arena");
        disk = MakeCircle(false);
        ring = MakeCircle(true);
        player = Center;
    }

    private void OnDestroy()
    {
        Destroy(disk);
        Destroy(ring);
    }

    private void OnApplicationFocus(bool focused)
    {
        if (!focused && game != null && game.isPlaying)
        {
            paused = true;
        }
    }

    private void Begin()
    {
        if (wave == 0) game.StartGame();
        else game.RestartGame();
        enemies.Clear();
        player = Center;
        facing = Vector2.down;
        health = 100f;
        wave = 0;
        won = false;
        paused = false;
        attackCooldown = slash = dash = dashCooldown = protection = intermission = 0f;
        NextWave();
    }

    private void NextWave()
    {
        wave++;
        health = Mathf.Min(100f, health + 35f);
        announcement = 1.65f;
        int count = wave == FinalWave ? 5 : wave + 2;
        for (int i = 0; i < count; i++)
        {
            float angle = (i + wave * 0.37f) * Mathf.PI * 2f / count;
            bool boss = wave == FinalWave && i == 0;
            bool swift = !boss && wave > 1 && i % 3 == 1;
            float hp = boss ? 250f : swift ? 39f + wave * 3f : 45f + wave * 7f;
            enemies.Add(new Enemy
            {
                Position = Center + new Vector2(Mathf.Cos(angle) * 445f, Mathf.Sin(angle) * 240f),
                Health = hp,
                MaxHealth = hp,
                Speed = boss ? 105f : swift ? 180f + wave * 8f : 98f + wave * 10f,
                Radius = boss ? 34f : swift ? 15f : 20f,
                Damage = boss ? 46f : swift ? 16f : 23f,
                Color = boss ? Gold : swift ? new Color32(209, 135, 239, 255) : Red,
                Recovery = 0.45f,
            });
        }
    }

    private void Update()
    {
        if (!game.isPlaying)
        {
            if (Input.GetKeyDown(KeyCode.Return)) Begin();
            return;
        }

        if (Input.GetKeyDown(KeyCode.P)) paused = !paused;
        if (paused) return;

        float dt = Mathf.Min(Time.deltaTime, 0.045f);
        protection -= dt;
        attackCooldown -= dt;
        dashCooldown -= dt;
        dash -= dt;
        slash -= dt;
        announcement -= dt;
        UpdatePlayer(dt);

        foreach (Enemy enemy in enemies)
        {
            UpdateEnemy(enemy, dt);
            if (!game.isPlaying) return;
        }

        if (enemies.Count != 0) return;
        if (wave == FinalWave)
        {
            game.isPlaying = false;
            won = true;
        }
        else
        {
            intermission += dt;
            if (intermission >= 2.2f)
            {
                intermission = 0f;
                NextWave();
            }
        }
    }

    private void UpdatePlayer(float dt)
    {
        Vector2 movement = new Vector2(
            Axis(KeyCode.D, KeyCode.RightArrow, KeyCode.A, KeyCode.LeftArrow),
            Axis(KeyCode.S, KeyCode.DownArrow, KeyCode.W, KeyCode.UpArrow)).normalized;
        if (movement != Vector2.zero) facing = movement;

        if (dashCooldown <= 0f && (Input.GetKeyDown(KeyCode.LeftShift) || Input.GetKeyDown(KeyCode.RightShift)))
        {
            dashDirection = facing;
            dash = 0.16f;
            dashCooldown = DashCooldown;
        }
        player += dash > 0f ? dashDirection * (750f * dt) : movement * (275f * dt);
        player.x = Mathf.Clamp(player.x, Field.xMin, Field.xMax);
        player.y = Mathf.Clamp(player.y, Field.yMin, Field.yMax);

        bool mouseAttack = Input.GetMouseButtonDown(0) && !PauseButton.Contains(Pointer());
        if (attackCooldown > 0f || (!mouseAttack && !Input.GetKey(KeyCode.Space))) return;
        strikeDirection = mouseAttack ? (Pointer() - player).normalized : facing;
        if (strikeDirection == Vector2.zero) strikeDirection = facing;
        slash = 0.21f;
        attackCooldown = 0.36f;
        for (int i = enemies.Count - 1; i >= 0; i--)
        {
            Enemy enemy = enemies[i];
            Vector2 offset = enemy.Position - player;
            float range = 102f + enemy.Radius;
            if (offset.sqrMagnitude > range * range) continue;
            if (offset.sqrMagnitude > 28f * 28f && Vector2.Dot(strikeDirection, offset.normalized) < 0.27f) continue;

            enemy.Health -= 32f + wave * 5f;
            enemy.Flash = 0.12f;
            enemy.Position += offset.normalized * 16f;
            if (enemy.Health <= 0f)
            {
                game.AddScore(enemy.Radius > 30f ? 500 : 100);
                enemies.RemoveAt(i);
            }
        }
    }

    private void UpdateEnemy(Enemy enemy, float dt)
    {
        enemy.Flash -= dt;
        enemy.Recovery -= dt;
        Vector2 offset = player - enemy.Position;
        float distance = offset.magnitude;
        float reach = enemy.Radius + 32f;

        if (enemy.Windup > 0f)
        {
            enemy.Windup -= dt;
            if (enemy.Windup <= 0f)
            {
                enemy.Recovery = 0.62f;
                if (distance <= reach + 12f && dash <= 0f && protection <= 0f)
                {
                    TakeHit(enemy.Damage);
                }
            }
            return;
        }

        if (distance <= reach)
        {
            if (enemy.Recovery <= 0f) enemy.Windup = enemy.Radius > 30f ? 0.55f : 0.37f;
            return;
        }

        Vector2 separation = Vector2.zero;
        foreach (Enemy other in enemies)
        {
            if (other == enemy) continue;
            Vector2 away = enemy.Position - other.Position;
            float spacing = enemy.Radius + other.Radius;
            if (away.sqrMagnitude < spacing * spacing) separation += away.normalized;
        }
        enemy.Position += (offset.normalized + separation * 0.52f).normalized * (enemy.Speed * dt);
    }

    private void TakeHit(float damage)
    {
        health = Mathf.Max(0f, health - damage);
        protection = 0.55f;
        if (health > 0f) return;

        game.TakeDamage(damage);
        if (game.lives <= 0)
        {
            game.isPlaying = false;
            return;
        }
        health = 100f;
        player = Center;
        protection = 1.7f;
    }

    private static int Axis(KeyCode positive, KeyCode alternatePositive, KeyCode negative, KeyCode alternateNegative)
    {
        return (Input.GetKey(positive) || Input.GetKey(alternatePositive) ? 1 : 0)
            - (Input.GetKey(negative) || Input.GetKey(alternateNegative) ? 1 : 0);
    }

    private static float ViewScale => Mathf.Min((float)Screen.width / Width, (float)Screen.height / Height);
    private static Vector2 ViewOffset => new Vector2((Screen.width - Width * ViewScale) * 0.5f,
        (Screen.height - Height * ViewScale) * 0.5f);

    private static Vector2 Pointer()
    {
        return (new Vector2(Input.mousePosition.x, Screen.height - Input.mousePosition.y) - ViewOffset) / ViewScale;
    }

    private void OnGUI()
    {
        if (label == null)
        {
            label = new GUIStyle(GUI.skin.label) { clipping = TextClipping.Clip };
            button = new GUIStyle(GUI.skin.label)
            {
                fontSize = 19,
                fontStyle = FontStyle.Bold,
                alignment = TextAnchor.MiddleCenter,
                normal = { textColor = Ink },
                hover = { textColor = Ink },
                active = { textColor = Ink },
            };
        }

        Rect viewport = new Rect(0f, 0f, Width, Height);
        Paint(new Rect(0f, 0f, Screen.width, Screen.height), Ink);
        Matrix4x4 old = GUI.matrix;
        GUI.matrix = Matrix4x4.TRS(ViewOffset, Quaternion.identity, new Vector3(ViewScale, ViewScale, 1f));
        if (arena != null) GUI.DrawTexture(viewport, arena, ScaleMode.StretchToFill);
        if (wave > 0)
        {
            foreach (Enemy enemy in enemies) DrawEnemy(enemy);
            DrawPlayer();
            DrawHud();
            if (game.isPlaying && !paused && (announcement > 0f || enemies.Count == 0))
            {
                string banner = enemies.Count == 0 ? "Onda vencida  •  Vida recuperada na próxima"
                    : wave == FinalWave ? "O Guardião despertou" : "Onda " + wave;
                Paint(new Rect(343f, 111f, 514f, 42f), new Color(0.06f, 0.04f, 0.08f, 0.9f));
                Text(new Rect(343f, 111f, 514f, 42f), banner, 18, Gold, TextAnchor.MiddleCenter, true);
            }
        }

        if (!game.isPlaying || paused) DrawOverlay(viewport);
        GUI.matrix = old;
    }

    private void DrawHud()
    {
        Paint(new Rect(35f, 28f, 1130f, 64f), new Color(0.06f, 0.045f, 0.08f, 0.94f));
        Paint(new Rect(35f, 91f, 1130f, 1f), new Color(0.80f, 0.50f, 0.28f, 0.55f));
        Text(new Rect(56f, 33f, 222f, 26f), "VIDA   " + Mathf.CeilToInt(health) + " / 100", 15, Ivory, bold: true);
        Paint(new Rect(58f, 65f, 204f, 8f), new Color32(59, 34, 43, 255));
        Paint(new Rect(58f, 65f, 204f * health / 100f, 8f), Red);
        Text(new Rect(302f, 32f, 150f, 55f), "VIDAS   " + game.lives, 18, Ivory, bold: true);
        Text(new Rect(465f, 32f, 270f, 55f), "ONDA   " + wave + " / " + FinalWave, 21, Gold, TextAnchor.MiddleCenter, true);
        Text(new Rect(750f, 32f, 200f, 55f), "PONTOS   " + game.score, 18, Ivory, bold: true);
        if (game.isPlaying && !paused && ActionButton(PauseButton, "Pausar  ·  P")) paused = true;

        Paint(new Rect(35f, 722f, 1130f, 49f), new Color(0.06f, 0.045f, 0.08f, 0.94f));
        Text(new Rect(55f, 723f, 645f, 47f), "WASD / Setas   Mover     ·     Clique / Espaço   Atacar     ·     Shift   Esquivar", 17, Ivory);
        Text(new Rect(859f, 722f, 248f, 28f), "ESQUIVA", 13, Teal, bold: true);
        Paint(new Rect(862f, 752f, 280f, 5f), new Color32(30, 62, 60, 255));
        Paint(new Rect(862f, 752f, 280f * Mathf.Clamp01(1f - dashCooldown / DashCooldown), 5f), Teal);
    }

    private void DrawOverlay(Rect viewport)
    {
        Paint(viewport, new Color(0.035f, 0.02f, 0.05f, 0.73f));
        Rect card = new Rect(316f, 215f, 568f, 370f);
        Paint(card, new Color32(22, 15, 26, 247));
        Paint(new Rect(card.x, card.y, card.width, 2f), Gold);
        string heading = wave == 0 ? "The Drs" : paused ? "Pausa" : won ? "Arena conquistada" : "Fim da jornada";
        string detail = wave == 0 ? "Sobreviva a cinco ondas e derrote o Guardião."
            : paused ? "Sua partida está em pausa."
            : game.score + " pontos  •  Onda " + wave + " de " + FinalWave;
        Text(new Rect(336f, 250f, 528f, 32f), "ARENA DAS BRASAS", 16, Gold, TextAnchor.MiddleCenter, true);
        Text(new Rect(333f, 290f, 534f, 80f), heading, 53, Ivory, TextAnchor.MiddleCenter, true);
        Text(new Rect(330f, 378f, 540f, 34f), detail, 19, Ivory, TextAnchor.MiddleCenter);
        string action = wave == 0 ? "Entrar na arena" : paused ? "Continuar" : "Jogar de novo";
        if (ActionButton(new Rect(462f, 440f, 276f, 52f), action))
        {
            if (paused) paused = false;
            else Begin();
        }
        if (wave == 0)
        {
            Text(new Rect(331f, 515f, 538f, 40f), "WASD / Setas  ·  Clique / Espaço  ·  Shift", 15, Ivory, TextAnchor.MiddleCenter);
        }
    }

    private void DrawEnemy(Enemy enemy)
    {
        Vector2 point = enemy.Position;
        float radius = enemy.Radius;
        Color color = enemy.Flash > 0f ? Color.white : enemy.Color;
        if (enemy.Windup > 0f)
        {
            Circle(ring, point, (radius + 33f) * 2f, new Color(1f, 0.39f, 0.21f, 0.76f));
        }
        Circle(disk, point + new Vector2(3f, 9f), radius * 2.25f, new Color(0f, 0f, 0f, 0.48f));
        Circle(disk, point, radius * 2f, color);
        Circle(disk, point, radius * 1.7f, Ink);
        Circle(disk, point + Vector2.down * 2f, radius * 1.32f, Color.Lerp(Ink, color, 0.37f));
        Vector2 look = (player - point).normalized;
        Vector2 side = new Vector2(-look.y, look.x);
        Circle(disk, point + look * radius * 0.38f + side * radius * 0.24f, radius * 0.23f, color);
        Circle(disk, point + look * radius * 0.38f - side * radius * 0.24f, radius * 0.23f, color);
        float barWidth = radius * 1.9f;
        Paint(new Rect(point.x - barWidth / 2f, point.y - radius - 11f, barWidth, 4f), Ink);
        Paint(new Rect(point.x - barWidth / 2f, point.y - radius - 11f, barWidth * enemy.Health / enemy.MaxHealth, 4f), color);
    }

    private void DrawPlayer()
    {
        if (dash > 0f)
        {
            for (int i = 1; i <= 4; i++)
            {
                Circle(disk, player - dashDirection * i * 12f, 40f - i * 5f,
                    new Color(0.42f, 0.9f, 0.76f, 0.28f - i * 0.04f));
            }
        }
        Circle(disk, player + new Vector2(4f, 8f), 57f, new Color(0f, 0f, 0f, 0.52f));
        Circle(ring, player, 59f, protection > 0f ? Gold : Teal);
        Circle(disk, player, 45f, Teal);
        Circle(disk, player, 40f, Ink);
        Circle(disk, player, 31f, new Color32(48, 111, 103, 255));
        Circle(disk, player + facing * 8f, 15f, Ivory);
        Line(player + facing * 22f, player + facing * 41f, 5f, Teal);

        if (slash <= 0f) return;
        float direction = Mathf.Atan2(strikeDirection.y, strikeDirection.x);
        float progress = 1f - slash / 0.21f;
        int segments = Mathf.Clamp(Mathf.CeilToInt(progress * 22f), 2, 18);
        for (int i = 0; i < segments; i++)
        {
            float angle = direction - 1.26f + 2.52f * i / 18f;
            float next = angle + 2.52f / 18f;
            Vector2 start = player + new Vector2(Mathf.Cos(angle), Mathf.Sin(angle)) * 94f;
            Vector2 end = player + new Vector2(Mathf.Cos(next), Mathf.Sin(next)) * 94f;
            Line(start, end, 8f, new Color(0.55f, 1f, 0.84f, 1f - progress * 0.85f));
        }
    }

    private bool ActionButton(Rect rect, string copy)
    {
        Paint(rect, rect.Contains(Event.current.mousePosition) ? Ivory : Gold);
        return GUI.Button(rect, copy, button);
    }

    private void Text(Rect rect, string copy, int size, Color color,
        TextAnchor alignment = TextAnchor.MiddleLeft, bool bold = false)
    {
        label.fontSize = size;
        label.alignment = alignment;
        label.fontStyle = bold ? FontStyle.Bold : FontStyle.Normal;
        label.normal.textColor = color;
        GUI.Label(rect, copy, label);
    }

    private static void Paint(Rect rect, Color color) => Blit(rect, Texture2D.whiteTexture, color);

    private static void Circle(Texture2D texture, Vector2 center, float diameter, Color color)
    {
        float radius = diameter * 0.5f;
        Blit(new Rect(center.x - radius, center.y - radius, diameter, diameter), texture, color);
    }

    private static void Line(Vector2 start, Vector2 end, float width, Color color)
    {
        Matrix4x4 old = GUI.matrix;
        Vector2 direction = end - start;
        float angle = Mathf.Atan2(direction.y, direction.x) * Mathf.Rad2Deg;
        GUI.matrix = old * Matrix4x4.TRS(new Vector3(start.x, start.y, 0f),
            Quaternion.Euler(0f, 0f, angle), Vector3.one);
        Paint(new Rect(0f, -width * 0.5f, direction.magnitude + 1f, width), color);
        GUI.matrix = old;
    }

    private static void Blit(Rect rect, Texture2D texture, Color color)
    {
        Color old = GUI.color;
        GUI.color = color;
        GUI.DrawTexture(rect, texture);
        GUI.color = old;
    }

    private static Texture2D MakeCircle(bool hollow)
    {
        const int size = 64;
        var texture = new Texture2D(size, size, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp };
        var pixels = new Color32[size * size];
        for (int y = 0; y < size; y++)
        {
            for (int x = 0; x < size; x++)
            {
                float distance = new Vector2(x + 0.5f - size / 2f, y + 0.5f - size / 2f).magnitude;
                float alpha = Mathf.Clamp01(31.5f - distance);
                if (hollow) alpha *= Mathf.Clamp01(distance - 28f);
                pixels[y * size + x] = new Color32(255, 255, 255, (byte)(alpha * 255f));
            }
        }
        texture.SetPixels32(pixels);
        texture.Apply(false, true);
        return texture;
    }
}
