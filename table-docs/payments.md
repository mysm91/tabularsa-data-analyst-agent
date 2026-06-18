## Table Documentation — `payments`

**Schema:** `vod.payments` (base table). **Business name:** تراکنش‌های پرداخت کاربران (user payment transactions).

This is the canonical, complete record of every payment **attempt** on the Tabularsa platform — both successful and failed. It is the single source of truth for payment-success analysis and revenue. Each row is one purchase attempt of one film by one user.

> ⚠️ Naming trap: there are two objects. **`payments`** (plural, base table) holds ALL attempts and has a `payment_status` column. **`payment`** (singular, a VIEW) holds ONLY the successful rows and has NO `payment_status` column. For any question about failure rate, revenue accuracy, or total attempts, use `payments`. See "Data Quirks" below.

**Critical literal values — `payment_status` is exactly `'SUCCESS'` or `'FAILED'`, UPPERCASE.** No other values exist; do not guess lowercase or other spellings. The canonical failure-rate query is:

```sql
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE payment_status = 'FAILED') / COUNT(*), 2) AS failure_pct
FROM payments;   -- returns ≈ 16.88
```

### Semantic Classification

**Fact table.** Grain = one payment attempt (`payment_id`). Measures: `price`, `discount_percentage`, `voucher_value`. Dimensions referenced: user, film, time (`create_date`).

### Properties

| Column | Business Name | Description | Physical Type | Logical Type |
|--------|---------------|-------------|---------------|--------------|
| `payment_id` | شناسه پرداخت | Unique id of the payment attempt | integer | Identifier (PK) |
| `user_id` | شناسه کاربر | The user who attempted the payment | uuid | Foreign Key → `"user".user_id` |
| `film_id` | شناسه فیلم | The film being purchased | integer | Foreign Key → `film.film_id` |
| `create_date` | تاریخ تراکنش | Timestamp the attempt was created | timestamp | Attribute (time dimension) |
| `price` | مبلغ پایه | Base list price of the film. Constant **45** across all rows | numeric | Measure |
| `discount_percentage` | درصد تخفیف | Discount as a **fraction** (0.20 means 20%, not 20) | numeric | Measure |
| `voucher_value` | مبلغ ووچر | Absolute voucher amount applied (currency units, not a fraction) | numeric | Measure |
| `payment_status` | وضعیت پرداخت | Outcome of the attempt: `SUCCESS` or `FAILED` | varchar | Attribute (status) |

### Relationships

- `user_id` → `"user".user_id` (the purchasing user; `"user"` is a reserved word, quote it)
- `film_id` → `film.film_id` (the purchased film)
- `payment` (view) is the `payment_status = 'SUCCESS'` subset of this table, projected without the `payment_status` column.

### Statistics

_Point-in-time counts as of **2026-06-15** (refreshed from live `vod.payments`). The table is live and growing — re-query for current totals; the failure-rate, price-constant, and unit facts below are structurally stable._

- **Total attempts (rows):** 3,226,244
- **Successful (`payment_status = 'SUCCESS'`):** 2,681,317
- **Failed (`payment_status = 'FAILED'`):** 544,927
- **Failure rate:** **16.89%** of all attempts fail (نرخ پرداخت ناموفق ۱۶.۸۹٪). Success rate ≈ 83.11%. The rate is ~constant over the platform's life (it was 16.88% back at 2.98M attempts) — treat it as a fixed structural decline rate.
- **Date range of `create_date`:** 2026-01-01 → 2026-06-15 (platform launched Jan 2026). The **latest day is provisional**: payments settle with a ~1-day lag, so the most recent calendar day undercounts until it firms up.
- **Price:** always exactly 45 — a single distinct value, re-confirmed 2026-06-15. Per the platform, 1 unit ≈ 1,000 toman, so 45 ≈ 45,000 toman per film — treat the toman interpretation as unconfirmed.
- **Discount applied on:** 352,261 rows (`discount_percentage > 0`); max observed 0.20. (Unchanged from the prior reading despite +249K new attempts → no new discounted purchases since early June; the 2026-05-21 `film_discount` promos appear to have lapsed.)
- **Voucher applied on:** 47,059 rows (`voucher_value > 0`); max observed 15 (still growing — vouchers, live since 2026-05-30, are an active promo).

### Data Quirks

- **`payment` view = successful payments only.** Verified by a LEFT JOIN on `payment_id`: every row of the view exists in `payments` (0 orphans), and exactly 502,656 `payments` rows (the FAILED ones) are absent from the view. So a "how many payments failed?" question answered against the `payment` view will wrongly return **zero** — the view structurally cannot see failures. Always answer such questions from `payments`.
- **`discount_percentage` is a fraction, not percentage points.** Multiply price by `(1 - discount_percentage)`, do not divide by 100.
- **`voucher_value` is an absolute amount**, subtracted after discount — different unit from `discount_percentage`.
- **Net revenue (interpretation, confirm with course staff):** for a SUCCESS row, `net = price * (1 - discount_percentage) - voucher_value`. Failed attempts contribute no revenue. Revenue analysis should filter `payment_status = 'SUCCESS'` (or equivalently use the `payment` view).
- `price` being a hard constant (45) suggests it is a platform-wide list price, not a per-film price; per-film pricing lives in `film_price`.

### Common Queries

```sql
-- Overall payment failure rate
SELECT ROUND(100.0 * COUNT(*) FILTER (WHERE payment_status = 'FAILED') / COUNT(*), 2) AS failure_pct
FROM payments;

-- Failure rate by month (is it stable over the platform's life?)
SELECT date_trunc('month', create_date) AS month,
       ROUND(100.0 * COUNT(*) FILTER (WHERE payment_status = 'FAILED') / COUNT(*), 2) AS failure_pct
FROM payments GROUP BY 1 ORDER BY 1;

-- Net revenue from successful payments
SELECT SUM(price * (1 - discount_percentage) - voucher_value) AS net_revenue
FROM payments WHERE payment_status = 'SUCCESS';
```
