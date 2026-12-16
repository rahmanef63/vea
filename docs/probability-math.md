# Transparent Bayesian Log-Odds & Entropy Reduction Math

[Back to README](../README.md) · [CLI Walkthrough](router-walkthrough.md) · [Caching & Loading](caching-and-loading.md) · [Extending VEA](extending-vea.md) · [Weekly Lifecycle](weekly-lifecycle.md) · [Future MCP](future-mcp.md)

VEA routes skills with transparent, auditable, pure-stdlib probability math. Every intermediate number (`prior`, `p_given_pos`, `p_given_neg`, `likelihood_ratio`, `log_lr`, `log_odds`, `score`, `expected_entropy_reduction_bits`) is emitted directly in the JSON response.

---

## 1. Core Mathematical Model (Independent Multi-Label Log-Odds)

Each skill $s$ in the catalog is scored **independently** as a binary decision $s \in \{0, 1\}$:

1. **Prior log-odds** from catalog prior $p_{0,s} \in (0, 1)$:
   $$\ell_{0,s} = \ln\left(\frac{p_{0,s}}{1 - p_{0,s}}\right)$$

2. **Likelihood ratio & log-LR** for each unique answered evidence question $q = v$ (where $P(q=v \mid s=1) \in (0, 1)$ and $P(q=v \mid s=0) \in (0, 1)$):
   $$\text{LR}_s(q=v) = \frac{P(q=v \mid s=1)}{P(q=v \mid s=0)}, \qquad \Delta\ell_s(q=v) = \ln \text{LR}_s(q=v)$$

3. **Neutral abstention / skip:** Answering `unknown` (or `abstain`) or `skip` sets $\text{LR}_s = 1.0$, so $\Delta\ell_s = 0.0$.

4. **Additive independent update** over deduplicated questions $E_{\text{unique}}$:
   $$\ell_s = \ell_{0,s} + \sum_{(q, v) \in E_{\text{unique}}} \Delta\ell_s(q=v)$$

5. **Independent uncalibrated score** via logistic sigmoid:
   $$p_s = \sigma(\ell_s) = \frac{1}{1 + e^{-\ell_s}}$$

---

## 2. Worked Numerical Example (`memory` Skill)

Using the real production parameters from [`registry/router.json`](../registry/router.json):

- Prior: $p_{0,\text{memory}} = 0.25$
  $$\ell_{0,\text{memory}} = \ln\left(\frac{0.25}{0.75}\right) = \ln\left(\frac{1}{3}\right) \approx -1.098612$$

### Case A — User needs prior context (`needs_prior_context=yes`, `privacy_veto=no`)

- Metadata likelihoods: $P(\text{yes} \mid \text{memory}=1) = 0.92$, $P(\text{yes} \mid \text{memory}=0) = 0.12$
- Likelihood ratio:
  $$\text{LR} = \frac{0.92}{0.12} = 7.666667, \qquad \Delta\ell = \ln(7.666667) \approx +2.036882$$
- Updated log-odds:
  $$\ell = -1.098612 + 2.036882 = +0.938270$$
- Updated score:
  $$p = \frac{1}{1 + e^{-0.938270}} = \frac{23}{32} = 0.718750 \ge 0.55 \implies \text{selected (after } \texttt{privacy\_veto=no}\text{; baseline policy threshold } 0.65\text{)}$$

### Case B — Adding correlated detailed evidence (`memory_action=forget_or_delete`)

- Both `needs_prior_context` and `memory_action` belong to `correlation_group = "memory_intent"`, so correlated-group damping applies ($\gamma = 0.65$ to the smaller-magnitude same-sign term).
- Sorted by descending $|\Delta\ell|$: `memory_action=forget_or_delete` ($\Delta\ell = \ln(0.22/0.02) = +2.397895$, rank $0 \Rightarrow w = 1.0$) then `needs_prior_context=yes` ($\Delta\ell = \ln(0.92/0.12) = +2.036882$, rank $1 \Rightarrow w = 0.65$).
- Updated damped log-odds:
  $$\ell = -1.098612 + 2.397895 + 0.65(2.036882) = +2.623256$$
- Updated score:
  $$p = \frac{1}{1 + e^{-2.623256}} \approx 0.932343$$
- **Hard privacy veto independence:** If `privacy_veto=yes` is supplied, `memory` is marked `vetoed: true`, `selected: false`, and excluded from `selected_ids` even at score `0.932343`!

### Case C — General knowledge question (`needs_prior_context=no`)

- Metadata likelihoods: $P(\text{no} \mid \text{memory}=1) = 0.08$, $P(\text{no} \mid \text{memory}=0) = 0.88$
- Likelihood ratio:
  $$\text{LR} = \frac{0.08}{0.88} = \frac{1}{11} \approx 0.090909, \qquad \Delta\ell = \ln(1/11) \approx -2.397895$$
- Updated log-odds:
  $$\ell = -1.098612 - 2.397895 = -3.496508$$
- Updated score:
  $$p = \frac{1}{1 + e^{3.496508}} = \frac{1}{34} \approx 0.029412 \le 0.20 \implies \texttt{status: "none"}$$

---

## 3. Adaptive Question Selection via Expected Entropy Reduction (EER)

At every step, each binary skill score $p_s$ has Shannon entropy in bits:

$$H(p_s) = -p_s \log_2(p_s) - (1 - p_s)\log_2(1 - p_s)$$

At $p_{0,\text{memory}} = 0.25$:

$$H(0.25) = -0.25\log_2(0.25) - 0.75\log_2(0.75) \approx 0.811278\text{ bits}$$

For candidate question `needs_prior_context`:
- Marginal $P(\text{yes}) = 0.25(0.92) + 0.75(0.12) = 0.32$, posterior $P(s=1 \mid \text{yes}) = \frac{0.23}{0.32} = 0.71875$, $H(0.71875) \approx 0.857148\text{ bits}$.
- Marginal $P(\text{no}) = 0.25(0.08) + 0.75(0.88) = 0.68$, posterior $P(s=1 \mid \text{no}) = \frac{0.02}{0.68} \approx 0.029412$, $H(0.029412) \approx 0.191433\text{ bits}$.
- Expected posterior entropy:
  $$\mathbb{E}[H_{\text{after}}] = 0.32(0.857148) + 0.68(0.191433) \approx 0.404462\text{ bits}$$
- **Expected Entropy Reduction (Information Gain):**
  $$\text{EER}(\texttt{needs\_prior\_context}) = 0.811278 - 0.404462 = 0.406816\text{ bits}$$

VEA ranks eligible unasked evidence questions deterministically by:
1. Tier priority (`simple` before `detailed`, enabling natural simple-to-detailed escalation),
2. Highest net utility $\text{EER}(q) - \text{burden}(q)$,
3. Highest raw $\text{EER}(q)$,
4. Lexicographical `question_id` tie-break.

Questions with $\text{EER}(q) < \texttt{min\_eer\_bits}$ (`0.02` bits) are skipped automatically.

---

## 4. Correlated Evidence Damping, AI Attenuation & Nonpositive Gain Skip

To prevent Naive Bayes overconfidence and noisy AI guesses:

1. **Correlated-group damping (`group_damping = 0.65`):** Within each `(skill_id, correlation_group, sign)` bucket, active terms are sorted deterministically by descending $|\text{raw\_log\_lr} \times \text{source\_weight}|$ (tie-broken by `question_id`), and the $k$-th same-direction cue receives weight $\gamma^k$ ($k=0 \Rightarrow 1.0$, $k=1 \Rightarrow 0.65$, $k=2 \Rightarrow 0.4225$). A single cue per group keeps full weight `1.0`.
2. **AI evidence reliability discount (`ai_evidence_weight = 0.60`):** Unconfirmed `--ai-evidence` terms multiply `raw_log_lr` by `0.60` (confirmed human `--answer` uses `1.00`), while preserving mandatory human confirmation and privacy clearance gates.
3. **Canonical `math.fsum` summation:** Ensures bit-identical log-odds, scores, and `route_fingerprint` across every permutation of CLI answer order.
4. **Nonpositive net information gain skip:** Any candidate question where $\text{EER}(q) - \text{burden}(q) \le 0$ is skipped automatically instead of wasting turns.

The previous `main` (`57d47b8`) undamped formula (`group_damping=1.0`, `ai_evidence_weight=1.0`) remains explicitly accessible via `--scoring-policy baseline`, and full out-of-sample synthetic benchmark comparisons (including a training-only threshold guard and precommitted blind seed) are documented in [Feedback & Calibration](feedback-and-calibration.md#4-frozen-synthetic-out-of-sample-benchmark-results).

---

## 5. Critical Integrity & Honesty Rules

- **No duplicated evidence:** Passing `--answer needs_prior_context=yes` twice ignores the duplicate (`identical_duplicates_ignored: 1`) instead of double-adding $\Delta\ell$. Passing conflicting answers (`yes` and `no`) fails immediately with `RouterValidationError`. A human `--answer` overrides `--ai-evidence` for the same question without double-counting.
- **No fake calibration claims:** Scores come from explicit heuristic/metadata likelihood tables, not a calibrated empirical corpus. Every score object explicitly emits `"calibrated": false` and `"score_note": "uncalibrated_independent_bayesian_odds"`.
- **No cross-skill normalization:** Skills are independent multi-label targets (a single task may need 0, 1, 2, or 3 skills). Scores are never softmaxed or forced to sum to 1 (`"normalized_across_skills": false`).
- **Deterministic stable ties:** Equal scores always sort by ascending `skill_id` (`(-round(score, 12), skill_id)`), independent of input catalog order.
- **Independent hard vetoes:** Safety/privacy vetoes (`privacy_veto=yes` or `confirm_private_intent=no`) are boolean hard gates completely independent of Bayesian log-odds.
