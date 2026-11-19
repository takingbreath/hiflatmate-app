---
title: "Spec: rent-split calculator"
status: draft
updated: 2026-11-20
---

Internal spec for a rent-split calculator on hiflatmate.com. Not for readers. It pairs with the guide `split-rent-shared-flat.md`, and its worked example (section 9) uses the same numbers as that guide, so a test can check both.

## 1. Goal

A flatmate enters the flat's rent, deposit and bills and describes the rooms. The page shows each person's monthly rent, deposit share and monthly bills under the chosen method, plus a text summary to paste into WhatsApp.

Constraints:

- No login. No account. No payment.
- No data stored on our servers. All maths runs in the browser. No inputs in the URL query string by default (see 7.3 for an optional share link).
- Mobile-first: one column at 360 px width, large tap targets, numeric keyboard (`inputmode="numeric"`) for money and area fields.
- Works without third-party scripts. Page weight small enough to load fast on a phone.

## 2. Inputs

### 2.1 Flat

| Field | Type | Required | Default | Rule |
|---|---|---|---|---|
| Total monthly rent (₹) | integer | yes | none | 1,000 to 10,00,000 |
| Maintenance (₹/month) | integer | no | 0 | 0 to 1,00,000 |
| Maintenance included in rent | toggle | no | on | if on, maintenance field hidden |
| Maintenance split | choice | no | "same as rent" | "same as rent" or "equal per person" |
| Deposit (₹) | integer | no | 0 | 0 to 1,00,00,000 |
| Common area weight (%) | integer | no | 50 | 0 to 100; used by "by area" only (see 3.2) |

### 2.2 Bills (monthly, all optional)

Each bill row: name, amount (₹), split rule.

| Default rows | Default split rule |
|---|---|
| Electricity | equal per person, with optional fixed extra per AC room (₹, default 0) |
| Wi-Fi | equal per person |
| Maid | equal per person |
| Cook | only among people marked "eats" (default: everyone) |
| Gas | equal per person |

Users can add custom rows (max 10 rows). Split rules available: equal per person, equal per room, same as rent shares, selected people only.

### 2.3 Rooms (1 to 8)

| Field | Type | Default |
|---|---|---|
| Room name | text, max 20 chars | "Room A", "Room B", ... |
| Size (sq ft) | integer, optional | empty |
| Attached bath | toggle | off |
| Private balcony | toggle | off |
| AC | toggle | off |
| Parking (used only by this room) | toggle | off |
| People in room | 1 or 2 (max 4) | 1 |
| Person name(s) | text, optional | "Person 1", ... |
| Monthly income per person (₹) | integer, optional | only shown for the income method or for a couple split |
| Eats cook's meals | toggle per person | on |

## 3. Methods

All methods first compute a **room share** of rent, then split each room share among the people in it (section 4).

### 3.1 Equal

Two options:

- **Per room** (default): weight of each room = 1.
- **Per person**: weight of each room = number of people in it.

### 3.2 By area

Needs size for every room. With common area weight `c` (0 to 1) and `n` rooms:

`weight(room) = c / n + (1 − c) × size(room) / total_size`

`c = 0` is pure area; `c = 1` is an equal split per room.

### 3.3 By features (weighted)

`points(room) = base + Σ feature points`. Defaults, editable on the page:

| Feature | Default points |
|---|---|
| Base | 100 |
| Attached bath | 15 |
| Private balcony | 10 |
| AC | 5 |
| Parking | 5 |
| Each extra person in the room beyond 1 | 0 (user may raise it) |

Weight = points. Show the defaults with a note: "Suggested weights, not market rates. Change them until everyone agrees."

### 3.4 By income

Weight of each **person** = their income. Room share = sum of its people's shares. Show a note: "Usually fair only for couples or family who share a budget." Require income for every person; else show an error.

### 3.5 Couple split inside a room (any method)

For a room with 2 or more people, a toggle: "Split this room equally" (default) or "Split this room by income". Income split needs income for each person in that room.

## 4. Calculations and rounding

1. **Room rent shares**: `total_rent × weight / Σ weights`.
2. **Person rent shares**: room share split equally among its people, or by income (3.5).
3. **Deposit**: split in the same proportions as person rent shares.
4. **Maintenance** (if not included): by its split rule.
5. **Bills**: each bill by its rule. AC extra for electricity: each AC room pays the fixed extra (split among its people); the rest of the bill is split by the bill's rule.
6. **Rounding**: every split rounds to whole rupees with the largest-remainder method: floor each raw share, then give the leftover rupees one at a time to the shares with the largest fractional part. Ties go to the earlier room (then earlier person). The rounded shares must always add up exactly to the input total.
7. Show raw shares only in a "show working" panel.

## 5. Outputs

- Per person: monthly rent, deposit share, monthly bills (line by line), and monthly total (rent + maintenance share + bills).
- Per room: room rent share and points or weight used.
- A check line: "Shares add up to ₹[total]" for rent, deposit and each bill.
- A "show working" panel with the formula and the numbers for the chosen method.
- **Shareable text summary** (copy button, and a WhatsApp share intent with the text only), for example:

```
Rent split for our flat (by features)
Rent ₹60,000 | Deposit ₹1,80,000
Room A (Person 1): rent ₹22,609, deposit ₹67,826
Room B (Person 2): rent ₹20,000, deposit ₹60,000
Room C (Person 3): rent ₹17,391, deposit ₹52,174
Bills per person: Electricity A ₹1,600, B ₹1,000, C ₹1,000; Wi-Fi ₹350 each; Maid A ₹1,334, B ₹1,333, C ₹1,333
Made with the HiFlatmate rent split calculator. General information, not legal or financial advice.
```

Money in Indian format (₹1,80,000).

## 6. Validation

- Rent required and > 0. Show the error next to the field, not in a pop-up.
- At least 1 room. "By area" needs a size > 0 for every room; otherwise say which room is missing a size.
- Sizes: 20 to 1,000 sq ft per room; warn (do not block) if a room is outside 60 to 400 sq ft.
- Common area weight 0 to 100.
- Feature points: 0 to 500 each; base > 0.
- Income: needed for every person in the income method and in rooms using income split; must be > 0.
- People per room: 1 to 4.
- Bill amounts: 0 to 1,00,000. A bill with "selected people only" needs at least one person selected.
- Integers only for money; strip commas and ₹ when pasted.
- Recompute on every change; no submit button.

## 7. Edge cases

1. **Rounding**: shares always sum exactly to the total (section 4.6). Test with totals not divisible by the number of people (e.g. maid ₹4,000 over 3 people → ₹1,334, ₹1,333, ₹1,333).
2. **Couples sharing a room**: under "equal per room" a couple's room pays one share; under "equal per person" it pays two. Make the difference visible with a one-line note when any room has 2+ people.
3. **Common area weight**: at 0% the smallest room can pay very little; show a soft warning if any room's share is below 50% of an equal share.
4. **One room**: all methods give the whole rent to that room; hide method choice.
5. **All rooms identical**: every method gives an equal split; say so.
6. **Zero deposit or no bills**: hide those output lines.
7. **Very large numbers**: use integer rupees internally to avoid floating-point drift; compute raw shares in floating point only for the remainder ordering.
8. **Optional share link** (phase 2): if built, encode inputs in the URL fragment (`#...`), never the query string, so nothing reaches our server logs. Names are left out of the link.

## 8. Privacy and analytics

- No inputs sent to any server. No cookies set by the calculator.
- If page analytics exist, log only "calculator used" and the method name. Never log amounts, names or incomes.

## 9. Test example (expected numbers)

Input:

- Rent ₹60,000, maintenance included. Deposit ₹1,80,000.
- Room A: 180 sq ft, attached bath, balcony, AC, 1 person.
- Room B: 140 sq ft, attached bath, 1 person.
- Room C: 120 sq ft, common bath, 1 person.
- Bills: electricity ₹3,600 with AC extra ₹600; Wi-Fi ₹1,050; maid ₹4,000.

Expected room rents:

| Method | A | B | C |
|---|---|---|---|
| Equal per room | 20,000 | 20,000 | 20,000 |
| By area, common weight 0% | 24,545 | 19,091 | 16,364 |
| By area, common weight 50% | 22,273 | 19,545 | 18,182 |
| By features (defaults: 130, 115, 100 points) | 22,609 | 20,000 | 17,391 |

Expected deposit (by features): A 67,826, B 60,000, C 52,174.

Expected bills per person: electricity A 1,600, B 1,000, C 1,000; Wi-Fi 350 each; maid A 1,334, B 1,333, C 1,333.

Couple test: Room A has 2 people with incomes ₹1,50,000 and ₹1,00,000 and "split this room by income", method by features. Expected: A total 22,609 split 13,565 and 9,044.

Income method test: three people with incomes ₹1,00,000, ₹60,000 and ₹40,000, rent ₹60,000. Expected: 30,000, 18,000, 12,000.

Every row above must sum exactly to its input total.
