# Supplementary Record-Level Audit: Clean N=12 Synthetic CPU Benchmark

This audit documents all 12 records in the re-screened CPU benchmark (Track 2 execution experiment, Intel Core i5-7200U, Docker `aditya1961/followupfinder-ai:5`, `max_new_tokens=160`, hardened `ground_result()`).

## 1. Replaced Contaminated & Mislabelled Records (Prior Benchmarks)

Record-ID auditing of earlier CPU benchmarks uncovered two defects that were both corrected:
1. The 3 `hard_round3_v2` records overlapped `train_round3_combined.jsonl` (Round 3 training):
   - `hard_round3_v2.jsonl#864` (line 865) -> overlapped `train_round3_combined.jsonl` line `4865`
   - `hard_round3_v2.jsonl#65` (line 66) -> overlapped `train_round3_combined.jsonl` line `4066`
   - `hard_round3_v2.jsonl#61` (line 62) -> overlapped `train_round3_combined.jsonl` line `4062`
2. One Round 2 Hinglish slot (`round2_test.jsonl#110`, `"Please remind Gupta Traders about the project proposal next week."`) contained English prose despite originating from `round2_test.jsonl`'s Hinglish provenance slice. It was replaced deterministically (`random.Random(42)` from `222` word-boundary-verified Hinglish records in `round2_test.jsonl`) by true Hinglish record `round2_test.jsonl#300` (line `301`), changing LoRA R3 ungrounded-span suppression on `N=12` from `14 -> 0` to `13 -> 0` while preserving `6/12` grounded 10-EM and `7/12` behavioral 7-slot accuracy.

## 2. Clean Replacement Records & Zero-Leakage Verification (N=12)

All 12 active records are drawn from existing held-out synthetic test splits (`6` from `round2_test.jsonl`, `3` from `test.jsonl`, `3` from `test_round3.jsonl`). This is a separate CPU execution experiment re-screening synthetic test records—**not** 12 new external examples added to Track 1's 900 unique inputs (`test.jsonl` + `test_round3.jsonl`). Every record—including replacements `round2_test.jsonl#300` and `test_round3.jsonl#316`, `#54`, and `#16`—was individually audited to verify (a) 0 train/validation overlap across Smoke/R1/R2/R3 and `human_verified_eval.jsonl`, (b) 0 generator-injected ground-truth spans (all `contact.name`, `contact.organization`, and `event.description` strings occur verbatim in input), and (c) 0 coin-flipped omitted organizations.

| # | Stratum (`n=3` each) | Record ID (0-based) | Line | Train/Val Overlap | Injected GT Spans | Coin-Flip Omitted Org | ZS (10-EM / 7-Beh) | R2 (10-EM / 7-Beh) | R3 (Raw->Grd 10-EM / 7-Beh) |
| ---: | --- | --- | ---: | ---: | ---: | ---: | :---: | :---: | :---: |
| 1 | Round 2 English (n=3) | `round2_test.jsonl#60` | 61 | 0 | 0 | 0 | 0/0 | 1/1 | 0->0 / 1 |
| 2 | Round 2 English (n=3) | `round2_test.jsonl#14` | 15 | 0 | 0 | 0 | 0/0 | 1/1 | 0->0 / 0 |
| 3 | Round 2 English (n=3) | `round2_test.jsonl#179` | 180 | 0 | 0 | 0 | 0/0 | 1/1 | 0->0 / 0 |
| 4 | Round 2 Hinglish (n=3; #300 replaces #110) | `round2_test.jsonl#300` | 301 | 0 | 0 | 0 | 0/0 | 1/1 | 0->0 / 0 |
| 5 | Round 2 Hinglish (n=3; #300 replaces #110) | `round2_test.jsonl#101` | 102 | 0 | 0 | 0 | 0/0 | 1/1 | 0->0 / 0 |
| 6 | Round 2 Hinglish (n=3; #300 replaces #110) | `round2_test.jsonl#66` | 67 | 0 | 0 | 0 | 0/0 | 0/0 | 0->0 / 0 |
| 7 | Round 1 Dev./Mixed (n=3) | `test.jsonl#114` | 115 | 0 | 0 | 0 | 0/0 | 0/0 | 1->1 / 1 |
| 8 | Round 1 Dev./Mixed (n=3) | `test.jsonl#457` | 458 | 0 | 0 | 0 | 0/0 | 0/0 | 0->1 / 1 |
| 9 | Round 1 Dev./Mixed (n=3) | `test.jsonl#105` | 106 | 0 | 0 | 0 | 0/0 | 0/0 | 0->1 / 1 |
| 10 | Held-Out Round 3 (n=3; replaces hard_round3_v2) | `test_round3.jsonl#316` | 317 | 0 | 0 | 0 | 0/0 | 0/0 | 0->1 / 1 |
| 11 | Held-Out Round 3 (n=3; replaces hard_round3_v2) | `test_round3.jsonl#54` | 55 | 0 | 0 | 0 | 0/0 | 0/0 | 0->1 / 1 |
| 12 | Held-Out Round 3 (n=3; replaces hard_round3_v2) | `test_round3.jsonl#16` | 17 | 0 | 0 | 0 | 0/0 | 0/0 | 1->1 / 1 |

## 3. Exact Verification of Replacement Records (`round2_test.jsonl#300`, `test_round3.jsonl#316`, `#54`, `#16`)

- **`round2_test.jsonl#300` (line 301):**
  - Input: `HomeEase Services ke invoice payment ko Friday ko ko yaad dilana hai.`
  - Expected: `contact={'name': None, 'organization': 'HomeEase Services'}`, `event={'type': 'payment', 'description': 'invoice payment', 'amount': None, 'currency': None, 'status': 'pending'}`, `followup={'required': True, 'action': None, 'date_expression': 'Friday ko'}`
  - CPU Results: Zero-Shot `0/0` (`38.99 s`), LoRA R2 `1/1` (`36.31 s`), LoRA R3 `raw={'contact': {'name': 'Sanjay', 'organization': 'HomeEase Services'}, 'event': {'type': 'payment', 'description': 'invoice payment', 'status': 'planned'}, 'followup': {'required': True, 'action': 'email', 'date_expression': 'Friday'}}` -> `ground_result()` strips ungrounded `'Sanjay' -> None` (`1` UG removed; `0->0 / 0`; warm sequence `17.84 s`, standalone repeat `29.75 s`).
  - Audit: `train_val_overlap=0`, `injected_gt_spans=0` (`HomeEase Services` and `invoice payment` occur verbatim in input), `coin_flip_omitted_org=0`.

- **`test_round3.jsonl#316` (line 317):**
  - Input: `Sonia ke liye policy renewal ka कोटेशन कैंसल कर दिया है Rs. 120,000`
  - Expected: `contact={'name': 'Sonia', 'organization': None}`, `event={'type': 'quotation', 'description': 'policy renewal', 'amount': 120000, 'currency': 'INR', 'status': 'cancelled'}`, `followup={'required': False, 'action': None, 'date_expression': None}`
  - Audit: `train_val_overlap=0`, `injected_gt_spans=0` (every free-text GT span occurs verbatim in input), `coin_flip_omitted_org=0`.
- **`test_round3.jsonl#54` (line 55):**
  - Input: `Amit ke liye washing machine repair ka कॉल cancel kar diya hai`
  - Expected: `contact={'name': 'Amit', 'organization': None}`, `event={'type': 'call', 'description': 'washing machine repair', 'amount': None, 'currency': None, 'status': 'cancelled'}`, `followup={'required': False, 'action': None, 'date_expression': None}`
  - Audit: `train_val_overlap=0`, `injected_gt_spans=0` (every free-text GT span occurs verbatim in input), `coin_flip_omitted_org=0`.
- **`test_round3.jsonl#16` (line 17):**
  - Input: `Vertex Motors ke Rohit ke wiring maintenance ka proposal bhejna hai`
  - Expected: `contact={'name': 'Rohit', 'organization': 'Vertex Motors'}`, `event={'type': 'proposal', 'description': 'wiring maintenance', 'amount': None, 'currency': None, 'status': 'planned'}`, `followup={'required': False, 'action': None, 'date_expression': None}`
  - Audit: `train_val_overlap=0`, `injected_gt_spans=0` (every free-text GT span occurs verbatim in input), `coin_flip_omitted_org=0`.

## 4. Pinned-Core Interleaved `N=6`, Session Repeats (`S1–S4`), `119` Clean `test_round3`, & `151`-English Generalization Summary

To isolate CPU frequency/scheduling confounds, verify batch-vs-unbatched determinism, and compare LoRA directly against unbatched KV-cached 2-shot prompting on English notes:

- **Interleaved Pinned-Core `N=6` Benchmark (`--cpuset-cpus=0-3`, FP32, `i5-7200U`):**
  - `S1` Uncached rotated `(R2, R3, 2shot)`:
    - `LoRA R2`: `45.0` input toks med, `77.5` out toks med, **`25.66 s`** median (`26.91 s` mean, IQR `23.95–27.01 s`, range `23.28–35.88 s`), **`2.80 tok/s`** med (`2/6` 10-EM, `2/6` 7-slot).
    - `LoRA R3`: `45.0` input toks med, `82.0` out toks med, **`28.38 s`** median (`29.67 s` mean, IQR `24.96–34.46 s`, range `23.58–38.25 s`), **`2.75 tok/s`** med (`1/6` 10-EM, `5/6` 7-slot).
    - `2-Shot Base`: `534.0` input toks med, `108.0` out toks med, **`49.14 s`** median (`50.09 s` mean, IQR `46.00–51.76 s`, range `45.99–58.48 s`), **`2.12 tok/s`** med (`1/6` 10-EM, `4/6` 7-slot).
    - Uncached per-item ratio (`2Shot/R3`, `n=6`): **`1.70x` median** (`1.75x` mean, range `1.32–2.34x`; session median ratio `1.73x`). On `eng-1`, prefill takes `1.011 s` (`47` tok R3) vs. `7.644 s` (`536` tok 2-Shot) vs. `0.931 s` (`44` suffix tok after `492`-tok LCP cache; prefix build `7.456 s`; bit-exact greedy parity).
  - Independent `492`-Token KV-Prefix-Cached Session Repeats (`S2`, `S3`, `S4`; rotated `(r2, r3, 2shot_cached)`):
    - **`S2`** (`v16_cached_and_parity.json`): `R3 = 18.15 s` [IQR `15.76–19.07`, range `15.47–38.30`, `4.56 tok/s`] vs. `2-Shot Cached = 28.74 s` [IQR `28.03–29.15`, range `26.05–40.88`, `3.73 tok/s`]; session ratio `1.58x`.
    - **`S3`** (`pinned_repeat_s3.json`): `R2 = 25.54 s` [IQR `21.03–26.18`, range `19.19–29.07`, `3.06 tok/s`, `2/6` EM, `2/6` 7-slot], `R3 = 27.11 s` [IQR `23.79–28.88`, range `22.11–34.41`, `3.08 tok/s`, `1/6` EM, `5/6` 7-slot], `2-Shot Cached = 41.45 s` [IQR `39.50–48.20`, range `31.51–51.09`, `2.55 tok/s`, `1/6` EM, `4/6` 7-slot]; session ratio **`1.53x`**.
    - **`S4`** (`pinned_repeat_s4.json`): `R2 = 21.82 s` [IQR `19.91–23.20`, range `17.25–25.90`, `3.52 tok/s`, `2/6` EM, `2/6` 7-slot], `R3 = 24.16 s` [IQR `21.47–25.22`, range `20.67–27.18`, `3.41 tok/s`, `1/6` EM, `5/6` 7-slot], `2-Shot Cached = 36.29 s` [IQR `34.43–40.59`, range `31.09–40.91`, `2.97 tok/s`, `1/6` EM, `4/6` 7-slot]; session ratio **`1.50x`**.
    - **Pooled `S2–S4` per-item ratio (`2Shot_Cached / R3`, `n = 18` pairs):** **`1.52x` median** (`mean 1.54x`, IQR `1.48–1.67`, range `1.07–1.78x`), proving R3's speedup persists across sessions even as absolute medians drift up to `56%` (`18.15–28.38 s`) under mobile thermal/frequency scaling (`400–3100 MHz`).
- **`151`-English `test.jsonl` Subset: Template Leakage Check, `30/30` Batch Parity, & Full Unbatched `2-Shot Cached` Comparison:**
  - **Template near-duplicate check (`train_round3_combined`, `5,200` rows vs. `151` English `test.jsonl`):** `0/151` records had normalized 4-gram skeleton overlap `> 0.5` (`max_cov = 0.18`).
  - **Batch parity (`bs=1` unbatched vs. left-padded batches):** **`30/30` runs exact string & eval match (`100%`)** = **`24`** `bs=16` chunk runs (`12` LoRA R3 + `12` LoRA R2 in `parity_n24_english.json`) + **`4`** `bs=4` quartile checks on R3 (`#216, #395, #161, #401` in `v16_cached_and_parity.json`; `#216` and `#401` checked under both `bs=4` and `bs=16`) + **`2`** `bs=2` bilingual probes (`verify_batch_and_adapter_swap.py`), covering **26 unique `test.jsonl` English records + 2 bilingual probes (28 unique inputs, 30 total runs)**.
  - **`2-Shot Cached` (fully unbatched `bs=1`, `492`-tok KV prefix, `n = 151`):** `151/151` JSON, `3/151` (`1.99%`) raw -> **`4/151` (`2.65%` [1.0, 6.6]) grounded 10-EM**, **`45/151` (`29.80%` [23.1, 37.5]) 7-slot**, and **`14/151` (`9.27%`, `14` spans) raw UG** (`0` post-grounding) at **`32.60 s` median** (IQR `30.73–34.78 s`, p95 `37.77 s`, `3.06 tok/s`, `98` out toks med).
  - **`LoRA R2` (`bs=16`, `733.48 s` total):** `151/151` JSON, `9/151` (`5.96%`) raw -> **`32/151` (`21.19%`) grounded 10-EM** (`b = 23, c = 0, p = 2.38e-7`), **`46/151` (`30.46%`) 7-slot**, and **`10/151` (`6.62%`, `11` spans) raw UG**; beats 2-Shot on 10-EM (`b = 31, c = 3, p = 7.66e-7`; 7-slot `p = 1.00`).
  - **`LoRA R3` (`bs=16`, `780.93 s` total):** `151/151` JSON, `9/151` (`5.96%`) raw -> **`72/151` (`47.68%`) grounded 10-EM** (`b = 63, c = 0, p = 2.17e-19`, `161 -> 0` UG), **`96/151` (`63.58%`) 7-slot**; dominates 2-Shot on 10-EM (`b = 71, c = 3, p = 7.16e-18`), 7-slot (`b = 61, c = 10, p = 4.64e-10`), and beats R2 (`p = 2.40e-6` EM, `p = 3.50e-8` 7-slot). Record-level raw UG (`123/151`, `81.46%`) dramatically exceeds R2 (`10/151`, `6.62%`; `b = 113, c = 0, p = 1.93e-34`) and 2-Shot (`14/151`, `9.27%`; `b = 109, c = 0, p = 3.08e-33`).
- **`119` Leak-Free Subset of `test_round3` (`400` total = `119` clean + `281` leaky):**
  - On the `119` records where every GT free-text span appears verbatim in the input, R3 hits `119/119` (`100.00%`) 7-slot match and grounding lifts 10-EM **`47.90% -> 83.19%`** (`57 -> 99/119` [75.5, 88.8], `b = 42, c = 0, p = 4.55e-13`, `42 -> 0` UG); all `20/20` remaining misses are verbatim organizations where GT was coin-flipped `null`. On the `281` leaky records, grounding drops raw 10-EM `76.87% -> 0.00%` (`216 -> 0/281`) by blocking `336` ungrounded spans while keeping `281/281` 7-slot match.
