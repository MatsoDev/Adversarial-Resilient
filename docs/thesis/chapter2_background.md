# Chapter 2 — Background & Related Work

**Owner:** SS-A (Malware) & SS-B (Network) · **Milestone:** M6 Draft (`candidate_exploratory`)

This chapter synthesizes the foundational literature and threat frameworks recorded in [`docs/reading_list.md`](../reading_list.md), [`docs/literature/`](../literature/README.md), and [`docs/sprint6_mappings.md`](../sprint6_mappings.md). Following project citation policy, references use verified titles, authors, and venues without unverified URLs.

---

## 2.1 Static Malware Detection & the EMBER Benchmark

Traditional signature-based antivirus engines fail against polymorphic and newly compiled malware. Machine-learning detectors bridge this gap by classifying static structural attributes extracted without executing the binary. **EMBER** (*Anderson & Roth, 2018 — "EMBER: An Open Dataset for Training Static PE Malware Machine Learning Models"*; summarized in [`docs/literature/anderson_2018_ember.md`](../literature/anderson_2018_ember.md)) established an open benchmark of `1,000,000` Windows Portable Executable (PE) feature records derived from `sha256`-identified binaries. Feature version 2 (`EMBER2018 v2`) maps each PE file into a fixed **`2,381`-dimensional numeric vector** spanning nine groups: byte histogram (`256`), byte-entropy histogram (`256`), printable string statistics (`104`), general file properties (`10`), COFF/optional headers (`62`), hashed section descriptors (`255`), hashed imported APIs (`1,280`), hashed exported symbols (`128`), and data directories (`30`).

Crucially, EMBER2018 provides a monthly `appeared` timestamp enabling **chronological splitting** rather than i.i.d. random splits. Temporal evaluation mirrors deployment reality—models trained on older threats must generalize to newer malware families—and prevents optimistic inflation from near-duplicate campaign waves spanning train and validation.

### Network Intrusion Context (Excluded Secondary Domain)

Although **CIC-IDS-2017** (*Sharafaldin et al., 2018*; see [`docs/literature/sharafaldin_2018_cicids2017.md`](../literature/sharafaldin_2018_cicids2017.md)) was preprocessed in Sprint 2 (`2,830,743` raw flow rows, `77` features), **Engelen et al. (2021)** (*"Troubleshooting an Intrusion Detection Dataset: the CICIDS2017 Case Study"*) documented substantial flow-labeling artifacts, duplicate entries, and invalid numeric fields. Our own Sprint 2 audit confirmed `4,376` `Inf` values, `1,358` `NaN` values, `330,614` `float32` duplicate rows, and `5,228` conflicting-label duplicates ([`sprint2_report.md`](../sprint2_report.md)). Combined with our single-domain M4 scope decision, CIC-IDS-2017 remained archived without trained IDS models or PCAP ingestion endpoints.

## 2.2 Adversarial Evasion Attacks in Feature Space

Given a classifier $f_\theta : \mathbb{R}^d \to \mathbb{R}$ predicting logits for class $y \in \{0, 1\}$, an untargeted evasion attack seeks a perturbation $\delta$ within an admissible set $\mathcal{S}$ that maximizes classification loss $\mathcal{L}(f_\theta(x + \delta), y)$ (or flips the predicted label $\hat{y}(x + \delta) \neq y$) while constraining perturbation magnitude $\|\delta\|_p \le \varepsilon$.

### Fast Gradient Sign Method (FGSM)
Introduced by **Goodfellow, Shlens & Szegedy (2015)** (*"Explaining and Harnessing Adversarial Examples"*), FGSM exploits local linearity of high-dimensional neural networks to take a single step along the sign of the input gradient:

$$x_{\text{adv}} = \Pi_{\mathcal{S}}\!\left(x + \varepsilon \cdot \operatorname{sign}\!\left(\nabla_x \mathcal{L}(f_\theta(x), y)\right)\right)$$

FGSM is fast and diagnostic but may fail to find stronger perturbations inside non-linear decision regions.

### Projected Gradient Descent (PGD)
Formalized by **Madry et al. (2018)** (*"Towards Deep Learning Models Resistant to Adversarial Attacks"*), PGD performs $K$ iterative gradient steps of size $\alpha$, projecting after every iteration back onto the intersection of the $L_\infty$ $\varepsilon$-ball and the constraint domain $\mathcal{S}$:

$$x^{(t+1)} = \Pi_{\mathcal{S} \cap B_\infty(x, \varepsilon)}\!\left(x^{(t)} + \alpha \cdot \operatorname{sign}\!\left(\nabla_{x^{(t)}} \mathcal{L}(f_\theta(x^{(t)}), y)\right)\right)$$

Multi-step PGD serves as the canonical first-order white-box adversary for both attack benchmarking and saddle-point adversarial training.

### Carlini & Wagner ($L_2$) Attack (CW-L2)
Introduced by **Carlini & Wagner (2017)** (*"Towards Evaluating the Robustness of Neural Networks"*), CW-L2 frames adversarial crafting as a direct optimization balancing minimal Euclidean distortion $\|\delta\|_2^2$ against a margin loss $g(x + \delta)$ on logits (rather than cross-entropy probabilities, which can saturate under large logits):

$$\min_{\delta} \; \|\delta\|_2^2 + c \cdot \max\!\left(\max_{i \neq t} Z(x + \delta)_i - Z(x + \delta)_t, -\kappa\right)$$

Because CW-L2 operates directly on logits and optimizes $L_2$ norm, it is both a strong held-out attack family for defenses trained against $L_\infty$ PGD and a decisive test against gradient-masking defenses.

### Malware-Specific Constraints & Cross-Model Transfer
**Grosse et al. (ESORICS 2017)** (*"Adversarial Examples for Malware Detection"*) demonstrated feature-space evasion on Android (DREBIN) binary feature vectors, highlighting that unconstrained continuous perturbations violate domain invariants (e.g., removing required APIs breaks executable functionality). Subsequent work formalized **problem-space** vs. **feature-space** attacks: perturbing static PE scalar summaries does not automatically guarantee coupled structural validity (e.g., byte histograms summing to 1, matching section raw sizes) or preserved runtime execution.

In **black-box transfer** (`AML.T0043.002`), an adversary generates perturbations on a distinct white-box *surrogate* model $f_\phi$ without querying target gradients, then replays $x_{\text{adv}}$ against target $f_\theta$. We also cross-check our primary **IBM Adversarial Robustness Toolbox (ART)** harness against an independent **CleverHans** backend to catch wrapper or scaling bugs.

## 2.3 Defense Paradigms & Known Failure Modes

### Adversarial Training (Min–Max Optimization)
**Madry et al. (2018)** cast robustness as a saddle-point problem:

$$\min_{\theta} \; \mathbb{E}_{(x, y) \sim \mathcal{D}} \left[ \max_{\delta \in \mathcal{S}} \mathcal{L}(f_\theta(x + \delta), y) \right]$$

By solving the inner maximization via PGD during each mini-batch, the model learns smoother decision boundaries resistant to first-order $L_\infty$ attacks. Known trade-offs documented in literature—and reproduced empirically in Chapter 5—include higher compute cost, reduced clean accuracy, and elevated false-positive rates on benign samples, particularly on smaller training subsets.

### Defensive Distillation & Gradient Masking
**Papernot et al. (2016)** (*"Distillation as a Defense to Adversarial Perturbations against Deep Neural Networks"*) proposed training a teacher network at high softmax temperature $T$, producing soft target probabilities to train an identically sized student network, and reverting to $T=1$ at inference. While initial evaluations reported dramatic drops in white-box attack success, **Carlini & Wagner (2017)** proved that defensive distillation primarily induces **obfuscated/vanishing gradients** rather than enlarging the true margin around decision boundaries: logits scale upward, softmax gradients vanish, and logit-space CW-L2 or sign-based PGD easily break the student. Our Sprint 10 experiments explicitly test for this failure mode using median input-gradient L2 norm ratios and raw logit-margin CW-L2 probes.

### Diverse Ensembles & Non-Differentiable Members
Combining heterogeneous model families—for example, an adversarially trained MLP, a 1D-CNN, and a non-differentiable gradient-boosted decision tree (`HistGradientBoostingClassifier`)—reduces shared gradient directions and disrupts single-surrogate transferability. Discrete majority voting also avoids assuming calibrated probabilities across disparate model families, though weak individual members can pull down aggregate clean accuracy when unweighted.

### Input Sanitization & BPDA
Preprocessing defenses apply non-differentiable transformations $S(x)$ before classification—such as percentile clipping, interquartile-range (IQR) fencing, bit-depth/step squeezing, or reconstruction via a denoising autoencoder (DAE). Evaluating such defenses strictly against *non-adaptive* perturbations crafted on the raw classifier dramatically overstates resilience. Under **Backward Pass Differentiable Approximation (BPDA)**, an adaptive adversary evaluates the exact transformation $S(x)$ in the forward pass while substituting a straight-through identity surrogate $\partial S / \partial x \approx I$ during backpropagation, bypassing gradient obstruction introduced by clipping, quantization, or autoencoders.

### Adversarial Example Detection
Rather than forcing a single classifier to correctly label heavily distorted inputs, auxiliary detectors flag statistical anomalies—such as reconstruction residuals $\|x - S(x)\|_2$ or bound-violation counts across preprocessing stages. Crucially, security engineering dictates an **advisory invariant**: *an adversarial alert indicates unusual input structure relative to clean training data; it does not prove malware*. Global residual detectors also face a structural blind spot when an adversary restricts perturbations to a sparse subset of features whose global norm shift vanishes in high dimension ($d = 2,381$).

## 2.4 Security Threat Frameworks

To standardize terminology between ML engineers and security analysts, this project maps all research artifacts against two version-pinned frameworks ([`sprint6_mappings.md`](../sprint6_mappings.md)):

| Framework | Pinned Revision | Primary In-Scope IDs | Explicitly Excluded IDs |
|---|---|---|---|
| **MITRE ATLAS v5.6.0** | `atlas-data` rev `f56c1468` | `AML.T0043` (Craft Adversarial Data), `AML.T0043.000` (White-Box), `AML.T0043.002` (Black-Box Transfer), `AML.T0015` (Evade AI Model — `malware_evasion` subset only), `AML.T0044` (Full AI Model Access assumption), `AML.T0005` (Create Proxy AI Model — contextual only) | `AML.T0043.001` (Query-only black-box HopSkipJump/ZOO — not implemented/run) |
| **OWASP ML Top 10 (2023 Draft)** | `ML01:2023` rev `eb418d2b` | `ML01:2023` (Input Manipulation Attack) | `ML07:2023` (Transfer Learning Attack — replay ≠ fine-tuning transfer) |

## 2.5 Positioning of This Work

| Dimension | Common Pitfall in Student / Benchmark Projects | Approach Taken in This Thesis |
|---|---|---|
| Split hygiene | Random split leaking campaign waves; peeking at test split for tuning | Chronological latest-15% EMBER validation split; **200k official test unopened** |
| Baseline gate | Silently promoting sub-target models to "production" | Hard `93.0000%` freeze gate enforced in code (`FrozenBaseline(..., require_frozen=True)`) |
| Perturbation validity | Unconstrained perturbations claimed as "working malware bypass" | Explicit 4-layer realism gap + SS-reviewed 18-feature scalar policy separated from `linf_box` diagnostic probes |
| Defense evaluation | Replaying old perturbations; omitting FPR or distillation checks | Locked adaptive protocol (`phase2-ember2018-val256-v1`), BPDA-PGD-10, logit CW-L2, full clean/FPR accounting |
| Operational safety | Pickle artifacts, inline dashboard scripts, unvalidated API routes | `weights_only=True`, `allow_pickle=False`, centralized SHA-256 verification, strict CSP, fail-closed `Unavailable` states |
