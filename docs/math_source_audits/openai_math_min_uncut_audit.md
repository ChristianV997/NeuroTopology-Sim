# OpenAI Math 205: Min-UnCut audit

Snapshot: `a2bbc6fd79ca59f967fa6599169d1e688ca75185`. Primary: [paper](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Constant-factor-hardness-of-Min-UnCut-September-23-2026/paper.pdf), Theorem 1.1, §§2–7. The repository labels the accompanying scope under [lean/docs/102.md](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/docs/102.md), not a standalone theorem numbered 205.

## Statement and conditional consequence

For a finite simple undirected unweighted graph, let `u_G(s)` count edges with equal endpoint bits and `U(G) = min_s u_G(s)`. This is exactly the minimum number of edges to delete to obtain a bipartite graph. Neither side of the cut must be nonempty or balanced.

Theorem 1.1: for every **fixed integer** `K ≥ 2` there is a deterministic polynomial-time many-one map `φ ↦ (G,k)` from 3SAT, with an explicit graph of the above type and binary integer `k ≥ 1`, such that

```
SAT(φ)  ⇒ U(G) ≤ k
¬SAT(φ) ⇒ U(G) > K k.
```

Runtime, output length and bit work are polynomial in input length for each fixed K; constants may depend on K. This is a promise-gap reduction, not a proof of P ≠ NP. For any fixed real `C > 1`, choose a fixed integer `K ≥ max(2,C)`. If a deterministic polynomial-time feasible-cut C-approximation A exists, then

```
SAT(φ) ⇔ u_G(A(G)) ≤ K k,
```

since in YES, `u_G(A(G)) ≤ C U(G) ≤ Ck ≤ Kk`, and in NO every cut costs `> Kk`. Thus `P ≠ NP ⇒ no such deterministic C-approximation`. This is the conditional non-tractability implication, not an unconditional separation. For a randomized algorithm that achieves the factor with at least fixed positive probability on each input, validate its cut and threshold it; NO is never accepted, YES is accepted with at least that probability. Independent constant repetition gives RP, hence `NP ⊆ RP` (and `RP ⊆ NP`). This does not by itself imply `P = NP`. The theorem gives no input-dependent factor or uniform polynomial bound in K, nor a bound on practical constants.

The source does not name an “NTS equation.” If NTS denotes the conditional gap-to-hardness step, the displayed equivalence and its hypotheses are the precise version; the NO-to-soundness inequality is `¬SAT(φ) ⇒ U(G) > Kk`, not `U(G) ≥ Kk` or a ratio requiring division by the optimum.

## Proof dependency chain

* §2, Theorems 2.2–2.3: Håstad's parity gap supplies a nonempty explicit uniform list of three-variable F₂ equations: YES at least `1−ξ`, NO at most `3/4`, for any fixed rational `ξ>0`. The paper rounds explicit rational weights to polynomially many copies, controlling total variation uniformly over assignments. The equation-versus-variable game has value ≤ `11/12` in NO; ordinary parallel repetition gives ≤ `c^r`, effective `c<1` for answer sizes at most 8 and 2. These are unconditional starting results, not Unique Games assumptions. The paper cites Håstad, *Some optimal inapproximability results*, Thm 5.4, and [Holenstein, Parallel Repetition](https://tocbeta.cs.uchicago.edu/articles/v005a008/v005a008.pdf), Thm 2.5. The latter is an ordinary two-player repetition result; it does not alone establish the hinted game bound.
* §§3–4, Theorem 3.2: alphabet-uniform inner decoding. For rational `J≥1` the effective test parameters and positive `p,τ` are fixed before alphabet size. Under the three failure budgets `ε_j ≤ J b_j`, a random background, row and Gaussian smoothing yield, with probability ≥ p, an odd one-row Fourier coefficient of magnitude ≥ τ. Odd characters correspond to evaluation at labels (Lemma 2.1). The proof uses Hermite smoothing, degree bounds, localization and box Cauchy–Schwarz; square factors are independent only after fixing the appropriate background. It is not a claim that an arbitrary folded proof is itself an evaluation proof.
* §5, Lemmas 5.2–5.3: with q shared affine hints, value ≤ `(1−2^(−q)(1−c))^t₀`. Coordinates where all hint coefficients vanish retain independent ordinary games. For fixed actual U, d jointly pulled-back random affine forms have TV distance from independent uniform forms ≤ `½ sqrt((2^(4 d t₀)−1)t₀²/t)`. Hints and questions are canonical functions/tuples, not sample-occurrence IDs. Fresh slots and the hidden-position convention matter even for repeated variable names. This bound is joint, not conditional uniformity after fixing arbitrary hints.
* §6, Proposition 6.1: define `Cost(f)=Σ_{j=1}^4 Pr[test j fails]/b_j`. For fixed integer `J≥20`, effective choices give YES `min_f Cost(f) ≤ 4`, NO `∀f, Cost(f)>J`. The fourth test compares both sides on the same pulled-back Gaussian query. Low cost gives close smoothed row functions; joint TV for `q+3` forms controls diffuse coefficients via the fourth-moment identity (2.1). Short odd-frequency lists then yield a game strategy with fixed positive success, contradicting hinted soundness. Choice order is inner constants, hint/repetition parameters, then sufficiently small positive source completeness error. No efficient decoder or optimization oracle is required by the reduction.
* §7, Lemma 7.1: approximate the **joint** sign-table law by an effective rational law, preserving all proof costs within `1/2` (strictly). TV controls bounded failure indicators simultaneously, without a union bound over proofs. Grid truncation, rational mass approximation and exact sign comparisons avoid real-number advice. Set `J=10K`. YES finite minimum `<9/2`; NO every finite cost `>10K−1/2`.
* §7, Lemma 7.2: canonical folded variables turn comparisons into signed equality/inequality demands (7.9–7.10). Clear denominators with positive integer `D₀=C_K M₀^t₀`, where `M₀` is source list length. The sum of numerical multiplicities is `O_K(M₀^t₀)`, not merely a polynomial bit length. Each unit equality gets a length-4 path and each inequality a length-3 path, with private internal vertices. Coincident endpoints give a 4-cycle or triangle. With endpoint signs fixed the minimum uncut cost is exactly 0 if satisfied, 1 otherwise. Thus (7.11) `U(G)=D₀ min_f Cost_finite(f)` with no additive baseline. Fresh internals ensure simplicity. Output `k=5D₀`: YES `U(G)<(9/2)D₀<k`, NO `U(G)>(10K−1/2)D₀>Kk` for K≥2. All enumerations are finite constants or polynomial for fixed K. These exact-cost and numerical-size steps are essential to transfer multiplicative hardness to unweighted graphs.

§7.5 additionally gives a cost-preserving reduction to minimum 2CNF clause-occurrence deletion: each edge uv gives `(x_u∨x_v)` and `(¬x_u∨¬x_v)`. Equal endpoint bits falsify exactly one clause; unequal bits falsify neither. This is a separate corollary, not the main formal statement.

## Formalization scope and verification limits

[Comparator statement](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/MinUncut.lean) states `OAI.MinUncut.main : Nonempty Reduction`. [Model](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Computability/MinUncut/Model.lean) defines `Output` with finite Boolean adjacency, symmetry, looplessness and positive threshold; `uncut` counts only `u<v`, and `opt` is the minimum over Boolean cuts. `Reduction` contains a single `reduce : ℕ → Formula → Output`, a TM2 computation, finite alphabets, per-K polynomial time and size bounds on the specified bit encodings, and `yes`/`no` fields exactly as above. `Formula` is a list of triples of signed natural-number literals; satisfiability quantifies over assignments. Graph bits use the full adjacency table and encoded threshold. The formal theorem is the existence of that structured reduction, not an explicit formal statement of approximation algorithms, P vs NP, RP, or the 2CNF corollary. The integer K is a machine input, but the polynomial bounds depend on K.

[Main.lean](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Computability/MinUncut/Main.lean) constructs `Uniform.reduction` using a sequential TM2 machine, `full_outputs`, `outputSize_bound`, and `output_yes`/`output_no`; `main` packages it. [SelectedGraphEndpoint](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Computability/MinUncut/Graphs/SelectedGraphEndpoint.lean) connects the selected parameters, source reduction, generated graph and completeness/soundness lemmas. The comparator file itself contains `sorry` as a challenge placeholder; it is not the proof file. The scope document groups multiple papers under 102; its other results do not follow from this one.

This is a pinned source and statement audit, not an independent full proof certification. The PDF and the cited Lean statement, model, endpoint and main were read; dependency imports were inspected selectively, not every transitive proof or every external PCP argument. The Holenstein theorem statement was checked against the original; Håstad's paper was located but its full verifier-to-equations construction was not independently rederived. No Lean build, axiom audit, comparator run, or end-to-end reduction execution was performed. Do not infer kernel verification or absence of axioms from the presence of a proof file. A stronger certification would require the pinned toolchain/dependencies, a successful build and axiom/comparator checks, plus checking the intended interpretation against the formal encodings.

## Conditional NTS diagnostic

For a declared binary partition of an explicit NTS graph, define
`U_NTS(s | G) = sum_{uv in E} 1[s_u = s_v]`. With all binary assignments
feasible and each undirected edge counted once, this is exactly Min-UnCut.
For a feasible proposed assignment it is an upper bound on the optimum,
not an optimality certificate. Restricted partitions or weighted edges
change the optimization problem; the hardness theorem does not automatically
transfer. A separate gap-preserving polynomial reduction would be required.
This graph objective has no established neural or clinical interpretation.
