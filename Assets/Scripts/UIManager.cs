// The Drs/Assets/Scripts/UIManager.cs
using UnityEngine;
using UnityEngine.UI;

public class UIManager : MonoBehaviour
{
    [Header("UI References")]
    public Text healthText;
    public Text scoreText;
    public Text livesText;
    public Button restartButton;
    
    private void Start()
    {
        // Initialize UI if references exist
        if (healthText != null) healthText.text = "Health: 100";
        if (scoreText != null) scoreText.text = "Score: 0";
        if (livesText != null) livesText.text = "Lives: 3";
    }
    
    public void UpdateHealth(int currentHealth)
    {
        healthText.text = $"Health: {currentHealth}%";
    }
    
    public void UpdateScore(int newScore)
    {
        scoreText.text = $"Score: {newScore}";
    }
    
    public void UpdateLives(int livesLeft)
    {
        livesText.text = $"Lives: {livesLeft}";
    }
    
    public void ShowRestartButton()
    {
        restartButton.enabled = true;
    }
    
    public void HideRestartButton()
    {
        restartButton.enabled = false;
    }
}
