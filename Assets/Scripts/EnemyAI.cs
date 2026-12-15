// The Drs/Assets/Scripts/EnemyAI.cs
using UnityEngine;

public class EnemyAI : MonoBehaviour
{
    [Header("Enemy Settings")]
    public float attackRange = 2.0f;
    public float moveSpeed = 3.0f;
    public float damage = 5.0f;
    
    [Header("AI Settings")]
    public float detectionRadius = 5.0f;
    public float attackCooldown = 0.5f;
    
    private float lastAttackTime = 0f;
    private bool isAttacking = false;
    
    void Update()
    {
        // Check for player
        if (Vector3.Distance(transform.position, Camera.main.transform.position) < 10.0f)
        {
            Attack();
        }
    }
    
    private void Attack()
    {
        if (Time.time >= lastAttackTime && lastAttackTime + attackCooldown <= Time.time)
        {
            lastAttackTime = Time.time;
            DealDamage(Camera.main.transform.position);
        }
    }
    
    private void DealDamage(Vector3 targetPosition)
    {
        // Find and damage nearest player
        Collider[] hits = Physics.OverlapSphere(transform.position, 2.0f);
        foreach (Collider hitCollider in hits)
        {
            if (hitCollider.CompareTag("Player"))
            {
                GameManager.Instance.TakeDamage(damage);
            }
        }
    }
}
