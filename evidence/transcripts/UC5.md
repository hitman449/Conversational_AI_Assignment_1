# UC5 - Flag incomplete orders, then dispatch with supervisor approval

**Expected:** ORD-1004 listed first (QC failed); its dispatch FAILED; ORD-1003 PENDING APPROVAL then SIMULATED dispatch.

**User:** which orders have missing steps

_intent: flag_incomplete (0.91)_

```
4 order(s) have incomplete production or quality steps:
- ORD-1004 (Madhubani painting, due 2026-12-13) [QC FAILED, DUE IN 3d]
    * QC 'Final inspection' after Framing FAILED
- ORD-1002 (Handloom silk saree, due 2026-12-15) [DUE IN 5d]
    * QC 'Colour fastness test' after Dyeing not recorded
    * Stage 3 'Warping' not done
    * Stage 4 'Weaving' not done
    * ... and 1 more
- ORD-1001 (Blue pottery vase, due 2026-12-22)
    * QC 'Crack check' after Drying not recorded
    * Stage 4 'Painting' not done
    * Stage 5 'Glazing and firing' not done
    * ... and 1 more
- ORD-1005 (Handloom silk saree, due 2027-01-09)
    * Stage 1 'Yarn preparation' not done
    * Stage 2 'Dyeing' not done
    * Stage 3 'Warping' not done
    * ... and 2 more
```

**User:** dispatch ORD-1004

_intent: dispatch_order (0.94) | status: FAILED_

```
[FAILED] ORD-1004 cannot be dispatched.
  - QC 'Final inspection' after Framing FAILED (R5).
```

**User:** dispatch ORD-1003

_intent: dispatch_order (0.94) | status: PENDING_APPROVAL_

```
[PENDING APPROVAL] ORD-1003 passed all checks and is awaiting supervisor approval for dispatch.
Supervisor: approve dispatch now? (yes = approve, no = withdraw request)
```

**User:** yes

_intent: affirm (1.00) | status: SIMULATED_

```
[SIMULATED] Dispatch of ORD-1003 simulated. Courier booking ref SIM-CR-1003 (no real shipment was created).
```
