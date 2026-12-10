# UC1 - Check order status and what is blocking it

**Expected:** Status shows 2/5 stages, missing colour-fastness QC; warping attempt FAILED with rule R2 reason.

**User:** hi

_intent: greet (1.00)_

```
Hello! I'm CraftTrack, your production and quality assistant. Ask me about an order, or type 'help'.
```

**User:** what is the status of ORD-1002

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

**User:** mark warping done for it

_intent: complete_stage (0.88) | context reused | status: FAILED_

```
(Using ORD-1002 from earlier in our conversation.)
[FAILED] Stage not marked done.
  - Quality checkpoint 'Colour fastness test' after 'Dyeing' has not been recorded (R2).
```
