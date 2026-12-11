# UC3 - Create a new order through slot filling and confirmation

**Expected:** Asks craft, quantity, due date one at a time; confirms; creates ORD-1006 SUCCESS; ORD-1006 becomes active.

**User:** I want to create an order

_intent: create_order (0.90)_

```
Which craft is the order for? Options: Blue pottery vase, Dhokra brass figurine, Handloom silk saree, Madhubani painting.
```

**User:** dhokra

_intent: unclear (0.18)_

```
How many pieces?
```

**User:** 8

_intent: log_material (0.76)_

```
What is the due date? (e.g. 20 Dec, 2026-12-20, or 'in 10 days')
```

**User:** 15 jan

_intent: create_order (0.40)_

```
Please confirm the new order: 8 x Dhokra brass figurine, due 2027-01-15, customer WALK-IN. Create it? (yes/no)
```

**User:** yes

_intent: affirm (1.00) | status: SUCCESS_

```
[SUCCESS] Created ORD-1006.
First stage: 'Clay core'. I'll use ORD-1006 for follow-up questions.
```
