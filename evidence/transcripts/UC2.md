# UC2 - Record a quality check and advance production (multi-turn context)

**Expected:** QC recorded SUCCESS, Warping marked SUCCESS, ORD-1002 reused in all turns without being repeated.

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

**User:** colour fastness test passed

_intent: record_qc (0.84) | context reused | status: SUCCESS_

```
(Using ORD-1002 from earlier in our conversation.)
[SUCCESS] Recorded PASS for 'Colour fastness test' on ORD-1002.
Next stage: 'Warping' (2/5 done).
```

**User:** mark the next stage done

_intent: complete_stage (0.96) | context reused | status: SUCCESS_

```
(Using ORD-1002 from earlier in our conversation.)
[SUCCESS] Marked 'Warping' done for ORD-1002.
Next stage: 'Weaving' (3/5 done).
```

**User:** what's left on that order

_intent: order_status (0.83) | context reused_

```
(Using ORD-1002 from earlier in our conversation.)
ORD-1002 | Handloom silk saree x 2 | customer CUST-07
Due 2026-12-15 (5 days left) | status: in_production | 3/5 stages done
  [x] 1. Yarn preparation
  [x] 2. Dyeing  | QC 'Colour fastness test': pass
  [x] 3. Warping
  [ ] 4. Weaving  | QC 'Weave density and defect check': after stage  <- next
  [ ] 5. Finishing  | QC 'Final inspection': after stage
Materials used: silk yarn 3.5
Outstanding: Stage 4 'Weaving' not done; Stage 5 'Finishing' not done
```
