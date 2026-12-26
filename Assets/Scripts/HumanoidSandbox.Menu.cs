using UnityEngine;
using System.Runtime.InteropServices;

public sealed partial class HumanoidSandbox
{
    bool showingMenu, leaving;
    float previewYaw = -22;
    GameObject backdrop;
    Material city;

#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")] private static extern int DrsMenuActive();
    [DllImport("__Internal")] private static extern void DrsMenuEvent(string value);
#else
    private static int DrsMenuActive() => 0;
    private static void DrsMenuEvent(string value) { }
#endif

    private void OpenMenu()
    {
        showingMenu = true;
        name = "TheDrsMenu";
#if UNITY_WEBGL && !UNITY_EDITOR
        WebGLInput.captureAllKeyboardInput = false;
#endif
        trainingFloor.SetActive(false);
        Shader.SetGlobalFloat("_DrsShowcase",1);
        followCamera.fieldOfView = 35;
        followCamera.transform.SetPositionAndRotation(new Vector3(0,1.08f,2.7f),Quaternion.Euler(0,180,0));
        backdrop = GameObject.CreatePrimitive(PrimitiveType.Quad);
        backdrop.transform.SetParent(followCamera.transform,false);
        backdrop.transform.localPosition = Vector3.forward*5;
        Destroy(backdrop.GetComponent<Collider>());
        city = new Material(Resources.Load<Shader>("TheDrs/Maps/MenuBackdrop"));
        city.mainTexture = Resources.Load<Texture2D>("TheDrs/Maps/MenuCity");
        backdrop.GetComponent<Renderer>().sharedMaterial = city;
        weaponView.SetActiveWeapon(9);
        DrsMenuEvent("ready");
    }

    // Called by the same-origin WebGL loader. Never run the PvP loop in the preview.
    public void PreviewHero(int index)
    {
        if (showingMenu && index>=0 && index<CharacterNames.Length) SelectCharacter(index);
    }

    public void PreviewGun(int index)
    {
        if (showingMenu && index>0 && index<SandboxWeaponCatalog.Count) weaponView.SetActiveWeapon(index);
    }

    public void TurnHero(float degrees)
    {
        if (showingMenu) previewYaw = Mathf.Repeat(degrees,360);
    }

    public void GameVolume(float percent) => AudioListener.volume = Mathf.Clamp01(percent/100f);

    private void PreviewFrame(float dt)
    {
        characterRoot.rotation = Quaternion.Euler(0,previewYaw,0);
        var pose = new SandboxAnimState { Stance = weaponView.ActiveSpec.stance, Grounded = true };
        animGraph.Evaluate(pose,dt);
        retargeter.Apply(dt,0,.2f,true);
        FinishPose(null,pose,true,Vector2.zero,dt);
    }

    public void LaunchMatch(string route)
    {
        if (!showingMenu) return;
        var parts = route.Split(':');
        if ((parts.Length!=2 && parts.Length!=4) || (parts[0]!="treino" && parts[0]!="controle" && parts[0]!="escolta")
            || (parts[1]!="alpha" && parts[1]!="padrao")) return;
        showingMenu = false;
#if UNITY_WEBGL && !UNITY_EDITOR
        WebGLInput.captureAllKeyboardInput = true;
#endif
        Shader.SetGlobalFloat("_DrsShowcase",0);
        backdrop.SetActive(false);
        Destroy(backdrop);
        Destroy(city);
        trainingFloor.SetActive(true);
        characterRoot.rotation = Quaternion.identity;
        followCamera.fieldOfView = 58;
        PlaceCamera(1f);
        combat = gameObject.AddComponent<SandboxCombat>();
        combat.Initialize(this,parts[0],parts[1],weaponView.ActiveWeaponIndex,
            parts.Length==4 ? parts[2] : null, parts.Length==4 ? parts[3] : null);
        DrsMenuEvent("started");
    }

    private System.Collections.IEnumerator ReturnToMenu()
    {
        leaving = true;
        yield return combat.Disconnect();
        DrsMenuEvent("return");
    }
}
