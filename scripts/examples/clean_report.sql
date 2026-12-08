-- Monthly orders report, rewritten (sample, schema is illustrative)
SELECT o.id, o.total, o.created_at
FROM orders AS o
JOIN customers AS c ON c.id = o.customer_id
WHERE o.created_at >= DATE '2026-01-01'
  AND o.created_at < DATE '2027-01-01'
  AND c.email_domain = 'example.com'
  AND NOT EXISTS (SELECT 1 FROM blocked_status b WHERE b.status = o.status)
  AND o.total > 105
ORDER BY o.created_at DESC
LIMIT 100;
