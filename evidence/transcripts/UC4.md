# UC4 - Log material usage with compatibility and stock checks

**Expected:** Asks material then amount; 4 spools logged (SUCCESS) with low-stock warning; 3 more rejected (insufficient stock).

**User:** status of ORD-1002

_intent: order_status (0.98)_

```
ORD-1002 | Handloom silk saree x 2 | customer CUST-07
Due 2026-12-15 (5 days left) | status: in_production | 2/5 stages done
  [x] 1. Yarn preparation
  [x] 2. Dyeing  | QC 'Colour fastness test': missing
  [ ] 3. Warping  <- next
  [ ] 4. Weaving  | QC 'Weave density and defect check': after stage
  [ ] 5. Finishing  | QC 'Final inspection': after stage
Materials used: silk yarn 3.5
Outstanding: QC 'Colour fastness test' after Dyeing not recorded; Stage 3 'Warping' not done; Stage 4 'Weaving' not done; Stage 5 'Finishing' not done
```

**User:** log material for this order

_intent: log_material (0.86) | context reused_

```
(Using ORD-1002 from earlier in our conversation.)
Which material was used? Approved for this craft: natural dye, silk yarn, zari thread.
```

**User:** zari thread

_intent: check_stock (0.38) | context reused_

```
(Using ORD-1002 from earlier in our conversation.)
How much zari thread was used (in spool)?
```

**User:** 4

_intent: log_material (0.76) | context reused | status: SUCCESS_

```
(Using ORD-1002 from earlier in our conversation.)
[SUCCESS] Logged 4 spool of zari thread on ORD-1002.
Warning: stock is now 1 spool, at or below reorder level.
```

**User:** used 3 spools of zari thread

_intent: log_material (0.88) | context reused | status: FAILED_

```
(Using ORD-1002 from earlier in our conversation.)
[FAILED] Material usage not logged.
  - Insufficient stock: 1 spool of zari thread available, 3 requested (R4).
```

**User:** how much zari thread is left

_intent: check_stock (0.83)_

```
Stock level:
- zari thread: 1 spool (reorder at 6)  <- LOW, reorder
```
