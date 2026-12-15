// The Drs/Assets/Scenes/MainMenu.cs
using UnityEngine;
using UnityEngine.UI;

public class MainMenu : MonoBehaviour
{
    [Header("UI References")]
    public Text titleText;
    public Text subtitleText;
    public Button startButton;
    public Button settingsButton;
    
    private void Start()
    {
        // Show menu
        titleText.text = "The Drs Game";
        subtitleText.text = "A Combat RPG Experience";
        startButton.interactable = true;
        settingsButton.interactable = false;
    }
    
    public void OnStartButtonClick()
    {
        GameManager.Instance.StartGame();
        gameObject.SetActive(false);
    }
    
    public void OnSettingsButtonClick()
    {
        settingsButton.interactable = true;
        // Open settings menu (implementation depends on your needs)
    }
}
