// The Drs/Assets/Scenes/GameOver.cs
using UnityEngine;

public class GameOver : MonoBehaviour
{
    [Header("Game Over Settings")]
    public float gameOverTime = 5.0f;
    public float respawnTime = 2.0f;

    [SerializeField] private MainMenu mainMenu;
    
    private void Start()
    {
        // Show game over screen
        Debug.Log("Game Over");
    }
    
    public void RestartGame()
    {
        GameManager.Instance.RestartGame();
        if (mainMenu != null)
        {
            mainMenu.gameObject.SetActive(true);
        }
    }
}
