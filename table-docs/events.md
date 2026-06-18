## Table Documentation — `events`

**Schema:** `vod.events` (base table). **Business name:** رویدادهای تعامل کاربران (user interaction events / clickstream).

One row per user interaction. This is the platform's behavioral funnel data: **visit → click → add_to_basket → payment**, in that exact order. 23,868,400 rows.

**Critical facts (verified 2026-06-11 — get these wrong and funnel analysis silently lies):**
- `event_type` values are EXACTLY: `'visit'` (8,873,597) → `'click'` (8,072,689) → `'add_to_basket'` (5,461,606) → `'payment'` (1,460,508). Lowercase, with underscore.
- **Tracking exists ONLY from `2026-05-12` to today.** Payments data starts 2026-01-01. When combining events with `payments`, restrict BOTH sides to the shared window (`create_date >= DATE '2026-05-12'`) or conversion rates are meaningless.
- **ALL `visit` rows have `film_id = -1`** (a sentinel: visits are platform-level page entries, not tied to a film). An inner `JOIN film` silently drops every visit row. Per-film funnels therefore START AT `click`.
- **`payment` events = payment ATTEMPTS, not successes** (1,460,508 events vs 1,457,856 rows in `payments` for the same window — 99.8% match). For successful purchases, count `payments WHERE payment_status = 'SUCCESS'` in the same window.

### Semantic Classification

**Fact table** (event grain). Dimensions: user (`user_id`), film (`film_id`, -1 = none), time (`create_date`), event type.

### Properties

| Column | Business Name | Description | Physical Type | Logical Type |
|--------|---------------|-------------|---------------|--------------|
| `id` | شناسه رویداد | Unique event id | integer | Identifier (PK) |
| `user_id` | شناسه کاربر | The interacting user | uuid | Foreign Key → `"user".user_id` |
| `create_date` | زمان رویداد | Event timestamp (from 2026-05-12 only) | timestamp | Attribute (time) |
| `event_type` | نوع رویداد | `visit` \| `click` \| `add_to_basket` \| `payment` | varchar | Attribute (funnel stage) |
| `film_id` | شناسه فیلم | Film the event refers to; **`-1` for all `visit` rows** | integer | FK → `film.film_id` (when ≠ -1) |

### Relationships

- `user_id` → `"user".user_id`
- `film_id` → `film.film_id` — **only valid for click / add_to_basket / payment rows** (visit rows hold -1 and match nothing).

### Canonical funnel queries

```sql
-- Platform-wide full funnel (all 4 stages + successful purchase as stage 5)
SELECT stage, n FROM (
  SELECT 1 AS ord, 'visit' AS stage, COUNT(*) AS n FROM events WHERE event_type = 'visit'
  UNION ALL SELECT 2, 'click', COUNT(*) FROM events WHERE event_type = 'click'
  UNION ALL SELECT 3, 'add_to_basket', COUNT(*) FROM events WHERE event_type = 'add_to_basket'
  UNION ALL SELECT 4, 'payment attempt', COUNT(*) FROM events WHERE event_type = 'payment'
  UNION ALL SELECT 5, 'successful purchase', COUNT(*) FROM payments
    WHERE payment_status = 'SUCCESS' AND create_date >= DATE '2026-05-12'
) t ORDER BY ord;

-- Per-film funnel (starts at click; visits have no film). Same-window purchases.
SELECT f.title,
       COUNT(*) FILTER (WHERE e.event_type = 'click') AS clicks,
       COUNT(*) FILTER (WHERE e.event_type = 'add_to_basket') AS baskets,
       COUNT(*) FILTER (WHERE e.event_type = 'payment') AS payment_attempts
FROM events e JOIN film f ON e.film_id = f.film_id
GROUP BY f.title ORDER BY clicks DESC LIMIT 30;
```

### Data Quirks

- Stage counts can exceed unique users (a user may click many films); for user-level funnels use `COUNT(DISTINCT user_id)` per stage.
- `visit` has no film context by design — never report "views per film"; the honest per-film top-of-funnel metric is **clicks**.
- Platform-wide click→basket ≈ 67.7%, basket→payment-attempt ≈ 26.7%, attempt→success ≈ 83% (the ~16.9% payment failure rate).
