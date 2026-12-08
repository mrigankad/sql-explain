-- Monthly orders report (sample, schema is illustrative)
SELECT *
FROM orders o, customers c
WHERE o.customer_id = c.id
  AND YEAR(o.created_at) = 2026
  AND LOWER(c.email) LIKE '%@example.com'
  AND o.status NOT IN (SELECT status FROM blocked_status)
  AND o.total - 5 > 100
ORDER BY o.created_at DESC;
