using UnityEngine;
using System.Runtime.InteropServices;

// Numeric order is the wire format shared with Server/Menu/options.js.
internal enum DrsKey { Forward, Back, Left, Right, Jump, Duck, Sprint, Walk, Fire, Aim, Reload, Swap,
    Melee, Store, Mode, Next, Previous, E, F, Q, Shoulder, Arsenal, Weather, One, Two, Three, Stats, DuckToggle }

[System.Serializable]
internal class DrsPreferences
{
    public float fov=58, shake=100, effects=100, shots=100, hud=100, opacity=100, distance=950;
    public int textures=0, shadows=24, fps=60, idle=30, background=15, aa=0;
    public bool mirror=true, bloom=true, ao=true, anisotropic=true, damage=true, hit=true, hurt=true,
        bars=true, tips=true, abilities=true, objectives=true, autoReload=true;
    public bool flashes, autoSwap, toggleAim, toggleSprint, toggleDuck;
    public float lifeX=0,lifeY=0,ammoX=100,ammoY=100,skillX=0,skillY=100;
    public bool kill=true;
    public string moveHint, fireHint;
    public string ally="#56efbf", enemy="#ef4545";
    public static DrsPreferences Current = new DrsPreferences();
}

public sealed partial class HumanoidSandbox
{
    internal static DrsPreferences Pref => DrsPreferences.Current;
    internal bool CustomInput {get; private set;}
    int pressed, held, frameRead=-1;
    bool settingsOpen;
    internal bool SettingsOpen => settingsOpen;
    internal Color AllyColor, EnemyColor;
#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")] static extern int DrsKeys(int index);
    [DllImport("__Internal")] static extern float DrsLook(int axis,int hero,int gun,int aim,int ability);
    [DllImport("__Internal")] static extern void DrsHud(int hero,int gun,int aim,float speed,float spread,int visible);
#endif
    public void Configure(string json)
    {
        var p = new DrsPreferences();
        JsonUtility.FromJsonOverwrite(json,p);
        DrsPreferences.Current=p;
        CustomInput=true;
        ColorUtility.TryParseHtmlString(p.ally,out AllyColor);
        ColorUtility.TryParseHtmlString(p.enemy,out EnemyColor);
        QualitySettings.globalTextureMipmapLimit = Mathf.Clamp(p.textures,0,3);
        QualitySettings.anisotropicFiltering = p.anisotropic ? AnisotropicFiltering.ForceEnable : AnisotropicFiltering.Disable;
        if(QualitySettings.antiAliasing!=p.aa) QualitySettings.antiAliasing=p.aa;
        followCamera.allowMSAA=p.aa>0;
        followCamera.farClipPlane=Mathf.Clamp(p.distance,150,950);
        UpdateLimit();
    }
    void UpdateLimit()
    {
        int fps=!Application.isFocused ? Pref.background : showingMenu || settingsOpen ? Pref.idle : Pref.fps;
        if(Application.targetFrameRate!=fps) Application.targetFrameRate=fps;
    }
    public void Editing(int value)
    {
        settingsOpen=value!=0;
#if UNITY_WEBGL && !UNITY_EDITOR
        WebGLInput.captureAllKeyboardInput=!settingsOpen && !showingMenu;
#endif
        if(settingsOpen) Cursor.lockState=CursorLockMode.None;
        pressed=held=0;
    }
    void ReadControls()
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        if(!CustomInput || frameRead==Time.frameCount) return;
        frameRead=Time.frameCount;
        pressed=DrsKeys(0);
        held=DrsKeys(1);
#endif
    }
    internal bool Key(DrsKey key,bool fallback,bool down=true)
    {
        if(!CustomInput)return fallback;
        ReadControls();
        return !settingsOpen && ((down ? pressed : held)&(1<<(int)key))!=0;
    }
    float MoveAxis(bool horizontal)
    {
        if(!CustomInput)return Input.GetAxisRaw(horizontal?"Horizontal":"Vertical");
        return (Key(horizontal?DrsKey.Right:DrsKey.Forward,false,false)?1:0)
            -(Key(horizontal?DrsKey.Left:DrsKey.Back,false,false)?1:0);
    }
    Vector2 LookInput(float sensitivity)
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        if(CustomInput && combat!=null){
            int gun=combat.ActiveWeaponIndex, aim=combat.IsAiming?1:0, ability=combat.BlocksWeapons?1:0;
            return new Vector2(DrsLook(0,selected,gun,aim,ability),DrsLook(1,selected,gun,aim,ability));
        }
#endif
        return new Vector2(Input.GetAxisRaw("Mouse X")*2.75f,Input.GetAxisRaw("Mouse Y")*2.45f)*sensitivity;
    }
    void UpdateOverlay()
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        if(!CustomInput || remote)return;
        UpdateLimit();
        if(!showingMenu && combat!=null)
            DrsHud(selected,combat.ActiveWeaponIndex,combat.IsAiming?1:0,velocity.magnitude,
                combat.ShotSpread,!settingsOpen && !combat.IsDead && !combat.IsArsenalOpen &&
                Cursor.lockState==CursorLockMode.Locked?1:0);
#endif
    }
}
