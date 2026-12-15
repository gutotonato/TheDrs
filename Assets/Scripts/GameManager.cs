// The Drs/Assets/Scripts/GameManager.cs
using UnityEngine;

public class GameManager : MonoBehaviour
{
    public static GameManager Instance;
    
    [Header("Game State")]
    public bool isPlaying = false;
    public int score = 0;
    public int lives = 3;
    
    private void Awake()
    {
        Instance = this;
    }
    
    public void StartGame()
    {
        isPlaying = true;
        score = 0;
        lives = 3;
        Debug.Log("Game Started");
    }
    
    public void RestartGame()
    {
        isPlaying = true;
        score = 0;
        lives = 3;
        Debug.Log("Game Restarted");
    }
    
    public void TakeDamage(float damage)
    {
        lives--;
        Debug.Log($"Damage taken. Lives: {lives}");
    }
    
    public void AddScore(int points)
    {
        score += points;
        Debug.Log($"Score updated. Total: {score}");
    }
}
