# FollowUpFinder: Grounded Decoupled Extraction in a Compact Multilingual Small Language Model

**Authors:** Aditya Kumar*, Vaibhav Kumar Rai  
**Affiliation:** Galgotias University, India  
**Corresponding Author (*):** adityakashyap6893@gmail.com  
**Repository:** https://github.com/UdaanSetu/followupfinder (pre-submission archival tag target: `v1.0-paper`; not currently published)

---

## Abstract

Small-business notes mix English, Hinglish, and Devanagari. PARSE adds `+10.16 s` cloud critique latency; the local 0.6B critique adds `+54.67 s` with `0/6 recovered`. FollowUpFinder pairs Qwen3-0.6B (`seed=42`; `2,293,760` LoRA parameters, `0.3052%`) with an $O(|x|)$ provenance gate, derived UTC, and UI review. In `1,400` GPU runs (`900` inputs), R3 hits **`100.00%`** in-distribution 7-slot match on `test_round3` (`24.75%` 10-slot exact match [10-EM]; `83.19%` on `119` test records without injected target-span labels, evaluated with contaminated R3 weights), blocking `378` unsupported spans (`268` leaked). On preliminary `N = 18` CPU, R3 beats R2 (12/18 vs. 5/18 7-slot, $p=0.0156$) and differs non-significantly from 2-Shot ($p=0.1250$). Across retrospective `151` English `test.jsonl`, R3 beats 2-Shot at `47.68%` vs. `2.65%` 10-EM ($p=7.16 \times 10^{-18}$) at `21.67 s` vs. `32.60 s`. On prospective frozen `N = 24`, R3 hits `50.0%` 7-slot vs. `12.5%` Zero-Shot ($p=0.0039$) and `37.5%` 2-Shot ($p=0.4531$, non-significant); no false amount emissions were observed among the `n=8` ground-truth amount records, while 10-EM remains `2/24` (`8.3%`).

---

## 1. Introduction

Notes mix English nouns with Hindi syntax across Latin and Devanagari scripts (e.g., *"Sunrise Interiors ke Anjali ke office renovation ka call bhej diya hai Rs. 120,000 message karna hai 2 days later."*). Intake needs strict JSON, abstention, exact amounts, and local runtime avoiding API fees (traded for self-hosted overhead). Prompting fails nested schemas [4, 5]; cloud retries [1] exceed CPU budgets. **FollowUpFinder** adapts merged `Qwen3-0.6B` [3] LoRA [2] weights (user-only SFT; `prompt.py` keeps `SYSTEM_PROMPT` for baselines), runs `< 0.1 ms` guards (`parse_model_output`, `ground_result`), derives UTC (`resolve_date_expression`), and confirms edits.

**Contributions:** (1) 10-slot pipeline with decoy-filtered span/amount guards and UTC metadata; (2) 1,400-GPU / 119 test records without injected target-span labels / retrospective 151-English / prospective frozen-`N=24` audits (7-slot EM, micro-F1, McNemar, 320-leak reconciliation); (3) determinism, 5,579 checks, 47 tests, and pinned/151-note CPU baselines (rules, uncached/KV-cached 2-shot, critique).

---

## 2. Related Work

Generative information extraction frames slot filling as text-to-JSON synthesis [6], degrading under nested constraints [4, 5]. Recent work uses schema RL [7] (ACL 2025), *ThinkJSON* [8], or PARSE's ARCHITECT [1]; FollowUpFinder compiles one ontology into `2.29M` LoRA parameters. For runtime safety, MARCO [9] and PARSE's SCOPE (`92%` retry-1 drop at `2.30–25.58 s` cloud latency) [1] iterate LLM critiques, whereas AgentSpec (ICSE 2026) [10] enforces millisecond programmatic DSL rules. FollowUpFinder pairs LoRA with Python provenance/polarity guards plus UI confirmation. Non-comparable English benchmarks (SGD [11], SWDE [12], dialogue/HTML) and token/sequence code-mixed suites (GLUECoS [13], LinCE [14]) differ from tri-script Indian 10-slot JSON extraction [2, 3].

---

## 3. Methodology, Leakage Audit, and Guardrails

### 3.1 Ontology, Model Config, Software Stack, and Hardened Guards
Given $x \in \Sigma^*$, the SLM predicts `10` slots (`contact.name`, `organization`, `event.description`, plus seven behavioral slots: `event.type` [16 labels], `status` [5 states], `amount`, `currency`, `followup.required`, `action`, `date_expression`). Downstream checks enforce Eq. (1) span provenance, Eq. (2) numeric candidate membership over `Cands_num(x) = { v * mu(u) | (v, u) in Num(x \ D_decoy) }`, Eq. (3) polarity consistency (`~required => action=null, date=null`), and derived UTC `t_utc = T(date_expression, t_ref)` as **backend-derived metadata** (not an 11th slot). Eqs. (1)–(2) verify **provenance**, not semantic choice among in-text spans or multiple in-text figures. `ground_result()` removes unsupported spans by construction (`UG=0` post-grounding), so utility is reported through observed false rejections (`FR`), false acceptances (`FA`), and 10-EM changes.

We test one base model and seed: `Qwen/Qwen3-0.6B` [3] (`751.6M` params, BF16 `1.503 GB`, `transformers 4.51.0`) with rank-8 LoRA ($\alpha=16$, dropout `0.05`) on `{q_proj, k_proj, v_proj, o_proj}` (`2,293,760` trainable LoRA parameters; `0.3052%`, `9.20 MB`), trained via `adamw_torch` (LR `2e-4`, seq `512`, `batch=1, epoch=1`, `bf16=True`, `seed=42`, `enable_thinking=False`): Smoke (`100`, `0.0370`), Full R1 (`4,000`, `0.00010/0.00033`), R2 (`3,200`, `0.00216/0.00208`), R3 (`5,200`, `0.00874/0.01281`). Training scripts target CUDA BF16 GPUs (`PEFT 0.20.0`; RTX 5070 in `train_lora.py`; unarchived GPU stdout logs limit hardware replay). Merging to FP32 (`3.01 GB`) and CPU runs used Docker `aditya1961/followupfinder-ai:5` (`PyTorch 2.15.0+cpu`, `Transformers 5.26.0`, `PEFT 0.22.0`); `47` pytest tests ran locally (`Python 3.14.4`). Training excluded test splits; `grounding.py` decoy rules evolved after Smoke/R1 errors (making Smoke/R1 amounts and `test.jsonl` post-hoc dev checks; `N = 18` notes stayed untouched). The `#300` organization fix also removed raw name leakage in `round2_test.jsonl#300`: R3 emitted `Sanjay` for input text naming only `HomeEase Services`, and grounding stripped that ungrounded name.

### 3.2 Dataset Manifests, Leakage Audit, and Annotation Protocol
Manifest split counts have `0` overlap and `0` PII (MongoDB `$jsonSchema`: 5 collections/15 indexes): Smoke (`100` train / `500` R1 test), Full R1 (`4,000/500/500`, `test.jsonl` row `456` leaks `"repair estimate"` on Devanagari text), Round 2 (`3,200/400/400`), Round 3 Train (`4,000` `train_round3` + `1,200` `hard_round3_v2` = `5,200` `train_round3_combined`, training only), Round 3 Eval (`400` `val_round3` / `400` `test_round3`), `18` author-authored fictional notes (`human_verified_eval.jsonl`), and re-screened `12`-record synthetic CPU subset (`docs/research/N12_CPU_Record_Audit.md`). Both co-authors independently verified all `180` fields of `N = 18` blind to model outputs under strict-substring rules.

The post-freeze `N = 24` holdout contains `8` records per script (`English`, `Hinglish`, and `Devanagari/Mix`). Its `0/15,018` result means no exact, case-folded, whitespace-normalized input matched a predeclared pool of `15,018` prior items; the pool inventory should be archived with the dataset for replay. The holdout annotations were authored by the system creators and do not document a second independent or blinded annotation pass, unlike the `N = 18` protocol.

Audit resolves/mitigates four defects (`8/8` Smoke and `18/18` R1 blocked amounts reflect retroactive dev-audit checks):

| Defect | Fix / Mitigation | Measured Outcome |
| --- | --- | --- |
| R1 template over-opt. (`81.60%` date Acc) | Fix: Retrain on diverse R2/R3 corpora (`epoch=1`) | `N=18` `date_expression` F1 `70.00 -> 80.00` (`n=10`); R3 status `100%` |
| R3 leak (`3,052/320`) & `0.75` org | Mitigation: Eq. (1) gate (R3 weights unchanged); ev. P | `378` blocked (`268` leaked GT); `106/106` evidenced orgs |
| `set` `HASHSEED` drift | Fix: Tuple `EVENT_TYPES`; plural/org rules | `58/500` deterministic R1 EM (seeds `1–3`) |
| LLM amounts (`8` Smoke, `18` R1) | Fix: Eq. (2) decoy-filtered `Num(x \ D_decoy)` | Dev-audit `FA = 0`; `18/18` R1 & `8/8` Smoke stopped; `5,579` checks |

Together, these lock Full R1 EM at `58/500` (`11.60%`) across `PYTHONHASHSEED in {1,2,3}` on saved outputs, block `8/8` Smoke and `18/18` Full R1 bad amounts (`amount` F1 `78.31% -> 87.25%`, `100%` P), and pass all `5,579` GT amounts across `13` manifests (`4,858` train [`3,267` unique], `366` val, `355` test; **0 regressions**) plus `9` decoy unit tests (`test_grounding.py`)—distinct from extraction accuracy.

---

## 4. Experimental Setup

Track 1 audits `1,400` saved GPU outputs over `900` inputs (`test.jsonl` `500` + non-comparable in-distribution `test_round3` `400` + `119` test records without injected target-span labels), reporting 95% Wilson CIs, McNemar `(b, c, p)`, **per-record simultaneous seven-slot exact match**, micro-F1, and the 4-cell gate matrix. Track 2 is a **separate CPU experiment** (not extra Track 1 inputs) on **Intel Core i5-7200U** (`4` threads, Docker `aditya1961/followupfinder-ai:5`, merged FP32, `max_new_tokens=160`, greedy, `ground_result`), testing Zero-Shot (`SYSTEM_PROMPT`), 2-Shot (`SYSTEM_PROMPT` + `2` examples), LoRA R2/R3, 1-round critique (`n = 6`), and `< 0.3 ms` rules on `N = 18` human notes (exploratory McNemar tests), a **re-screened `0`-overlap / `0`-leak `N = 12` synthetic subset** (`4 x 3` strata: R2-Eng `#60, #14, #179`; R2-Hinglish `#300, #101, #66` with `#300` replacing English `#110`; R1-DevMix `test#114, #457, #105`; R3-HeldOut `test_round3#316, #54, #16`; `N12_CPU_Record_Audit.md`), and a post-freeze `N = 24` holdout. Track 2 adds pinned-core (`--cpuset-cpus=0-3`, FP32) experiments: (a) `4` interleaved `N = 6` sessions (`1` uncached R2/R3/2-Shot + `3` independent `492`-token KV-prefix-cached repeats), and (b) across the **`151` English subset of existing `500`-record `test.jsonl`**, batched (`bs=16`; unbatched parity verified **`30/30`** = `24` `bs=16` [12 R2 + 12 R3] + `4` `bs=4` quartiles + `2` bilingual probes across `26` unique `test.jsonl` records [`#216, #401` checked twice]) LoRA R2/R3 vs. fully **unbatched (`bs=1`) KV-cached 2-Shot**.

---

## 5. Results and Analysis

### 5.1 Saved GPU Audit, Reconciliations, and Org Precision
At `35.9–37.6 µs` parse and `21.8–61.7 µs` grounding medians, `ground_result()` ensures `UG -> 0` by construction with `FA = 0` amounts, tripling Full R1 10-EM (`3.80% -> 11.60%`, `b = 39, c = 0`, $p = 3.64 \times 10^{-12}$, `FR = 1`). Full R1 trails Smoke across scripts (Eng `43.71% -> 20.53%`, Hing `29.19% -> 11.35%`, DevMix `32.93% -> 3.66%`). `CR + FR` reconciles with `UG` identically: Smoke `76 + 5 = 81 = 78 + 3` (`5` Eq. (3) date nulls); Full R1 `185 + 3 = 188 = 187 + 1` (`2` Eq. (3) date nulls + `1` whitespace trim, which is normalization rather than Eq. (3)).

On in-distribution `test_round3` (zero English), Round 3 hits **`100.00%` per-record simultaneous seven-slot exact match** (`400/400`: `109` Hinglish, `291` Dev/Mix) and `100.00%` behavioral slot F1, while the grounding gate blocked `378` unsupported emissions (`FR = 268` matching leaked GT targets [`61 + 204 + 3`] + `CR = 110` [`52 + 58`]; `268 + 52 = 320` leaks reconciled). On the **`119` leak-free `test_round3` records** (all GT spans verbatim in input), R3 keeps `119/119` 7-slot EM and grounding lifts 10-EM `47.90% -> 83.19%` (`57 -> 99/119` [75.5, 88.8], `b = 42, c = 0`, $p = 4.55 \times 10^{-13}$, `42 -> 0` UG), with all `20/20` remaining misses being coin-flipped `null` GT organizations (`106/138 = 76.8%` overall vs. `106/106` evidenced precision).

### 5.2 Live CPU Benchmarks (`N = 18`, Clean `N = 12`, `151` English, and Frozen `N = 24`)
On preliminary `N = 18` CPU runs, LoRA R3 attains `18/18` JSON, **`12/18` (`66.7%` [43.8, 83.7]) seven-slot match** (`6/6` Dev/Mix; `100.0%` F1 on five of the seven behavioral slots, noting `n = 6` amount support), and blocks `13/13` unsupported spans (`CR = 13`: `9` orgs, `4` names); Zero-Shot gets `0.0%` F1 on `contact.name` and `organization`, and `19.35%` on `event.description`. In **exploratory** McNemar tests, R3 beats R2 on 7-slot (`b = 7, c = 0, p = 0.0156`) while dipping non-significantly on 10-EM (`1/18` vs. `4/18`, `b = 0, c = 3, p = 0.2500`): all `21/21` `FA` cells in R3's `D_gate = 69` matrix (`TA = 35, CR = 13, FR = 0`) are verbatim substrings satisfying Eq. (1) missing exact bounds (`12` truncated descriptions dropping F1 `70.59% -> 33.33%`; `4` split Devanagari names; `3` orgs; `2` clipped times). On CPU baselines, `< 0.3 ms` rules score `5/18` 7-slot and fail 10-EM (`0/18`; `9/500` `test.jsonl`, `91/400` 7-slot `test_round3`, `44/400` `round2_test`); 2-Shot Base beats Zero-Shot on 7-slot (`8/18` vs. `2/18`, `b = 6, c = 0, p = 0.0312`; `3/18` EM, `0` UG) at `41.95 s` median (`52.32 s` p95), whereas R3 vs. 2-Shot shows **no significant accuracy difference** (`p = 0.1250` 7-slot; `1/18` vs. `3/18` 10-EM, `p = 0.6250`; `0 -> 0` vs. `13 -> 0` UG, where `0/18` bounds rate `< ~18%`); and a 1-round 0.6B zero-shot critique (`n = 6`) adds `+54.67 s` median (`28.61–144.83 s` over `41.01 s` pass-1) with **`0/6` recovery**.

On mobile `i5-7200U` (`400–3100 MHz` scaling), absolute pinned medians vary up to `56%` across sessions (R3 `18.15–28.38 s`, `2.75–4.56 tok/s`; R2 `21.82–25.66 s` vs. `19.75 s` unpinned outlier), yet **within-session ratios** hold tightly: across `3` KV-cached `N = 6` repeats (`S2–S4`, `n = 18` pairs), R3 runs **`1.52x` faster** than 2-Shot Cached (IQR `1.48–1.67`, mean `1.54x`, range `1.07–1.78x`; session medians `1.58x` [`18.15` vs. `28.74 s`], `1.53x` [`27.11` vs. `41.45 s`], `1.50x` [`24.16` vs. `36.29 s`]; R2 `25.54 / 21.82 s`) and **`1.70x` faster** uncached (`S1`: `28.38` vs. `49.14 s`; mean `1.75x`, range `1.32–2.34x`; `6.63 s` prefill + `26` extra out toks [`108` vs. `82`] + larger-KV decode). Pinned `18.15–28.38 s` medians (`N=18` out toks/tok-s: ZS `94/2.62`, R2 `74.5/3.95`, R3 `78/2.91`; warm-up `44.63/22.99/22.95 s`) motivate *asynchronous* ingestion.

On clean `#300`-updated `N = 12` strata (R2-Eng / R2-Hinglish / R1-DevMix / R3-HeldOut, `n = 3` each), Zero-Shot hits `0/0/0/0` (`0/12`, `36.14 s` med), R2 `3/2/0/0` (`5/12`, `22.91 s`), and R3 **`6/12` grounded 10-EM** (`2/12` raw -> `6/12` grd, `0/0/3/3`) and **`7/12` 7-slot** (`1/0/3/3`, `23.47 s` med, standalone `#300` `29.75 s`), with recomputed `13 -> 0` UG (`14` before `#300` replaced `#110`; `N12_CPU_Record_Audit.md`). Across all **`151` English notes of `test.jsonl`** (`0` 4-gram skeleton overlaps `> 0.5` vs. R3 training `train_round3_combined`, `max_cov = 0.18`; **`30/30` batch parity**: `24` `bs=16` + `4` `bs=4` + `2` probes across `26` unique `test.jsonl` records): **unbatched (`bs=1`) KV-cached 2-Shot** (`492`-tok prefix) achieves **`4/151` (`2.65%` [1.0, 6.6]) 10-EM** (`3 -> 4` raw->grd), **`45/151` (`29.80%` [23.1, 37.5]) 7-slot**, and **`14/151` (`9.27%`, `14` spans) raw UG** at `32.60 s` median (IQR `30.73–34.78 s`, p95 `37.77 s`, `3.06 tok/s`, `98` out toks med); **LoRA R2** achieves **`32/151` (`21.19%`) 10-EM** (`9 -> 32`, `b = 23, c = 0`, $p = 2.38 \times 10^{-7}$), **`46/151` (`30.46%`) 7-slot**, and **`10/151` (`6.62%`, `11` spans) UG**, beating 2-Shot EM (`b = 31, c = 3`, $p = 7.66 \times 10^{-7}$; 7-slot `p = 1.00`); and **LoRA R3** dominates both with **`96/151` (`63.58%`) 7-slot** and **`72/151` (`47.68%`) 10-EM** (`9 -> 72`, `b = 63, c = 0`, $p = 2.17 \times 10^{-19}$ via `161 -> 0` UG; vs. 2-Shot EM `b = 71, c = 3`, $p = 7.16 \times 10^{-18}$ and 7-slot `b = 61, c = 10`, $p = 4.64 \times 10^{-10}$; vs. R2 $p = 2.40 \times 10^{-6}$ / $p = 3.50 \times 10^{-8}$). Longer Hinglish+English training (`5,200` vs. `3,200` steps) explains R3's EM lead, while omitting pure English aligns with **`81.46%` (`123/151`) raw UG records** vs. `6.62%` R2 (`b = 113, c = 0`, $p = 1.93 \times 10^{-34}$) and `9.27%` 2-Shot (`b = 109, c = 0`, $p = 3.08 \times 10^{-33}$), plus `R3` scoring `0/6` EM on `N = 12` R2-template records.

On the **prospective frozen-guard `N = 24` holdout** (`human_verified_holdout_v2.jsonl`, guards frozen before CPU scoring), R3 scored `24/24` valid JSON and **`12/24` (`50.0%`, Wilson [31.4, 68.6]) seven-slot exact match** across `3` English, `4` Hinglish, and `5` Devanagari/Mix records. It beat Zero-Shot (`3/24`, `12.5%`, $b = 9$, $p = 0.0039`, `31.65 s`) and outperformed R2 (`6/24`, `25.0%`, $p = 0.0703`, `19.70 s`) and Rules (`6/24`, `25.0%`, $p = 0.0703`). R3 led 2-Shot (`9/24`, `37.5%`) at `21.52 s` versus `32.31 s`; the speedup is `1.50x` (32.31/21.52), and the accuracy comparison is not significant ($p = 0.4531$). Grounding removes unsupported spans by construction, so `UG` is `0` post-grounding. Across the $n=8$ records with ground-truth amounts, R3 had no false amount emissions after grounding. R3 remained `2/24` (`8.3%`) on 10-slot exact match (2-Shot likewise `2/24`, $p = 1.0$; other baselines `0/24`), with remaining misses driven by description clipping, Hindi surnames, and shorthand amounts (`75k`, `1.5 lakh`, `35 hazar`).

| Method | Seven-slot | 10-EM | JSON validity | False amount emissions (raw -> post-grounding) | Median latency | McNemar vs R3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Zero-Shot | 3/24 (12.5%) | 0/24 | -- | 1 raw; post not logged | 31.65 s | p = 0.0039 |
| Rules | 6/24 (25.0%) | 0/24 | -- | 2 raw; post not logged | 153.7 us | p = 0.0703 |
| LoRA R2 | 6/24 (25.0%) | 0/24 | -- | not logged | 19.70 s | p = 0.0703 |
| 2-Shot | 9/24 (37.5%) | 2/24 | -- | 1 raw; post not logged | 32.31 s | p = 0.4531 |
| **LoRA R3** | **12/24 (50.0%)** | **2/24** | **24/24** | **3 -> 0** | **21.52 s** | -- |

R3's 7-slot Wilson 95% CI is [31.4, 68.6]. The paired p-values compare 7-slot accuracy against R3. False amount emissions are not all available post-grounding.

### 5.3 Calendar Pattern Coverage, Tests, and PARSE Trade-Off
`resolve_date_expression()` (`14.6–34.5 µs`) gives corpus pattern coverage of **`10/10`** date-bearing human notes (`8` dateless), `90.82%` `round2_test`, `78.65%` `hard_round3_v2` (R3 train), `51.04%` `test.jsonl`, and `47.42%` `test_round3` (nulling unknowns rather than evaluating calendar accuracy). Five `test_date_resolver.py` suites test IST/UTC, EST, `"tonight"`, Devanagari dates, and fallbacks (`15/09`, `2026-02-30`). Docker images (`1.88 GB` / `293 MB` / `351 MB`) pass **`47/47`** tests; non-matched-hardware trade-offs compare PARSE [1] vs. FollowUpFinder.

---

## 6. Limitations, Availability, and Conclusion

**Limitations & Ethics:** Runs test one model (`Qwen3-0.6B`) and seed (`42`), lack GPU stdout logs, rely on preliminary `N = 18` fictional notes (`n = 6` amounts, wide CIs, exploratory tests) and a post-freeze `N = 24` holdout without customer data, verify `30/30` batch checks across `26` unique English records plus `2` bilingual probes (`2`-Shot ran `100%` unbatched), and evaluate R3 weights still trained on `3,052` leaked spans (Eq. (1) mitigates inference leakage without retraining). Round 4 targets clean tri-script replay, Hindi-weekday/`"baje"` rules, INT4/ONNX speedup (`< 3 s`), and multi-annotator corpora. All corpora contain zero real customer PII, and code, generators, `grounding.py`, `date_resolver.py`, `human_verified_eval.jsonl`, `human_verified_holdout_v2.jsonl`, and `N12_CPU_Record_Audit.md` are at https://github.com/UdaanSetu/followupfinder. `v1.0-paper` is the pre-submission archival tag to create, not a currently published release. The post-audit frozen `grounding.py` digest prefix is `77c61dab`; full SHA-256 is `77c61dab0f66652f2be7feb69165d3f03a89c0774d374f3a64e862ad3678f92d`. The holdout full SHA-256 is `7ad81bcfdaf0286e93ded22bbbb85eb86502fbdf3ac1891984e9c0b9cfce895c`.

**Conclusion:** A `0.3052%` LoRA adapter on `Qwen3-0.6B`, coupled with decoy-filtered provenance checks, TZ-aware UTC normalization, and UI review, delivers consistent within-session CPU speedups over 2-shot prompting (`1.52x` KV-cached across `3` repeats; `1.73x` uncached) while dominating unbatched KV-cached 2-Shot across `151` English `test.jsonl` notes (`47.68%` vs. `2.65%` 10-EM, $p = 7.16 \times 10^{-18}$; `63.58%` vs. `29.80%` 7-slot, $p = 4.64 \times 10^{-10}$) and improving the post-freeze prospective `N = 24` 7-slot result to `50.0%` versus `12.5%` Zero-Shot ($p = 0.0039$). R3's `1.50x` advantage over 2-Shot on the holdout uses `21.52 s` versus `32.31 s`; the 7-slot accuracy advantage is not significant ($p = 0.4531$). Among the `n=8` ground-truth amount records, no false amount emissions were observed for R3 after grounding. Locally, a 0.6B zero-shot critique recovered `0/6` at `+54.67 s` median (frontier PARSE loops untested on CPU). Unsupported spans are removed by construction; empirical utility is reported through FR, FA, and exact-match outcomes across the evaluated sets.

---

## References
[1] A. Shrimal et al., *"PARSE: LLM Driven Schema Optimization for Reliable Entity Extraction,"* EMNLP Industry, 2025, pp. 2749–2763, doi: 10.18653/v1/2025.emnlp-industry.184.  
[2] E. J. Hu et al., *"LoRA: Low-Rank Adaptation of Large Language Models,"* ICLR, 2022, arXiv:2106.09685.  
[3] A. Yang et al., *"Qwen3 Technical Report,"* arXiv:2505.09388, 2025.  
[4] R. Han, C. Yang, T. Peng, P. Tiwari, X. Wan, L. Liu, and B. Wang, *"An Empirical Study on Information Extraction Using Large Language Models,"* arXiv:2305.14450, 2023.  
[5] S. Deng, Y. Ma, N. Zhang, Y. Cao, and B. Hooi, *"Information Extraction in Low-Resource Scenarios: Survey and Perspective,"* IEEE ICKG, 2024, pp. 33–49, doi: 10.1109/ICKG63256.2024.00013.  
[6] Z. Zhang et al., *"A Survey of Generative Information Extraction,"* COLING, 2025, pp. 4840–4870.  
[7] Y. Lu et al., *"Learning to Generate Structured Output with Schema Reinforcement Learning,"* ACL, 2025, pp. 4905–4918.  
[8] B. Agarwal, I. Joshi, and V. Rojkova, *"Think Inside the JSON: Reinforcement Strategy for Strict LLM Schema Adherence,"* arXiv:2502.14905, 2025.  
[9] A. Shrimal et al., *"MARCO: Multi-Agent Real-Time Chat Orchestration,"* EMNLP Industry, 2024, pp. 1381–1392.  
[10] H. Wang, C. M. Poskitt, and J. Sun, *"AgentSpec: Customizable Runtime Enforcement for Safe and Reliable LLM Agents,"* IEEE/ACM ICSE, 2026, pp. 2938–2950, doi: 10.1145/3744916.3764546.  
[11] A. Rastogi et al., *"Towards Scalable Multi-Domain Conversational Agents: The Schema-Guided Dialogue Dataset,"* AAAI, 2020, pp. 8689–8696.  
[12] Q. Hao et al., *"From One Tree to a Forest: A Unified Solution for Structured Web Data Extraction,"* ACM SIGIR, 2011, pp. 775–784.  
[13] S. Khanuja, S. Dandapat, A. Srinivasan, S. Sitaram, and M. Choudhury, *"GLUECoS: An Evaluation Benchmark for Code-Switched NLP,"* ACL, 2020, pp. 3575–3585, doi: 10.18653/v1/2020.acl-main.329.  
[14] G. Aguilar, S. Kar, and T. Solorio, *"LinCE: A Centralized Benchmark for Linguistic Code-Switching Evaluation,"* LREC, 2020, pp. 1803–1813.
