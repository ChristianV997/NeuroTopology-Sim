# Pinned Vertex Cover hardness audit

Scope: OpenAI/math, “The Factor-Two Hardness Threshold for Vertex Cover,”
commit `a2bbc6fd79ca59f967fa6599169d1e688ca75185` (the requested manuscript
204). The title/path, not a numeric index in the repository, identifies the
paper. Only this revision's paper sources and associated Lean material were
consulted. No full Lean build or comparator run was performed.

## Claim and exact scope

The explicit cover-gap theorem states: for each **fixed integer** $m\ge4$,
a deterministic polynomial-time reduction from 3SAT outputs an explicitly
listed finite simple undirected unweighted graph $G$, with $n=|V(G)|$ and
minimum cover size $\tau(G)$, such that

\[
\text{SAT}\Rightarrow \tau(G)<(1/2+1/m)n,\qquad
\text{UNSAT}\Rightarrow \tau(G)>(1-1/m)n.
\]

These are strict inequalities on the reduction's two cases, not a claim about
arbitrary graphs or an efficient algorithm for computing the optimum.
For fixed $1\le\alpha<2$, choose a fixed $m\ge4$ with
\[
\alpha<R_m=\frac{1-1/m}{1/2+1/m}=2-\frac6{m+2}.
\]
An algorithm returning an actual cover of size at most $\alpha\tau(G)$
then distinguishes the cases by comparing its output size to $(1-1/m)n$,
using the integer comparison $m|C|$ versus $(m-1)n$. The real $\alpha$
is not an input to this reduction. A maximal matching's endpoints give the
factor-two upper bound. Polynomial time is for each fixed parameter, not
uniformly efficient in the desired gap.

## Proof mechanism and checks

The sole external hardness input is perfect-completeness Label Cover:
for every fixed rational $\sigma\in(0,1)$, a deterministic polynomial
reduction gives value one on SAT and at most $\sigma$ on UNSAT, with fixed
nonempty alphabets. Constraints are explicit occurrences with total
left-to-right projections; multiplicities matter. The paper cites PCP and
parallel repetition and specifies a formulation in source.tex. This audit
uses that theorem as an input, not an independent verification of its cited
proofs. No regularity or expansion is assumed.

* For $d$ positions, independently sample an occurrence on every pair.
  Each position sees only its own endpoint questions, not occurrence IDs,
  maps or opposite endpoints. A query includes the position type. Valid local
  labels satisfy all constraints internal to its distinct-variable scope.
  A compatible selection agrees on overlaps **and** satisfies every
  constraint internal to the union of its scopes, including cross-scope
  constraints. It selects at most one label per query.
* The norm is the maximum absolute coordinate sum over compatible
  selections. Singletons and heredity give definiteness and permit local
  evaluation. A vertex is an indexed seed tuple and midpoint-grid weight
  tuple (duplicates of the resulting vector remain distinct vertices).
  Its vector is $S_v=\sum_j z(i_j,s_j)$; distinct vertices are adjacent
  iff $\|S_v+S_w\|_*\le2t$. At most $2d$ query blocks occur in an
  edge test; enumerate at most $(1+r)^{2d}$ selections, checking all
  constraints in the selected union. With $p=2d+1$, $t=\sqrt d/(4m)$
  rational and $d$ an even square, the test for norm $\zeta/p$ is
  $2m\zeta\le p\sqrt d$. The output has
  $n=M^{\binom d2}p^{rd}$, $r=q^{d-1}$, $q=\max(|\Sigma_U|,|\Sigma_V|)$.
  This is polynomial in explicit source length for fixed parameters and
  alphabets, albeit with enormous constants and degree.
* Completeness: a global satisfying assignment supplies one compatible
  selection. Keep vertices for which its chosen weight sum exceeds $t$.
  The midpoint-grid tail estimate gives probability greater than
  $1/2-1/m$; any two kept vertices have sum norm greater than $2t$.
  Thus their complement is the claimed small cover.
* Soundness: low-norm vertices form a clique. A large independent set
  therefore yields a fixed nonempty set $A_*$ of high-norm vectors
  with $\|x+y\|_*>2t$ for every $x,y\in A_*$, including $x=y$.
  The odd 1-Lipschitz function
  \[
  F(z)=\tfrac12(\operatorname{dist}_*(z,-A_*)-
  \operatorname{dist}_*(z,A_*))
  \]
  exceeds $t$ on $A_*$. Rounding continuous cube weights changes $F$
  by at most $d/p<t/2$. Thus for $f=F(\sum_j z(i_j,s_j))$,
  $E_s f(c,s)=0$ for every seed tuple and $E f^2\ge\nu d$,
  where $b_0=1/(2m)$, $a=1/(4m)$ and $\nu=b_0a^2/4$.
  The oscillations are at most 2 for one weight block, 4 for one seed,
  and 2 for an entire incident star resampled while preserving all
  opposite-endpoint questions.
* The restriction lemma decomposes over independent weights and **seeds**,
  not independent endpoint questions. Its star projection bounds the
  information lost beyond a designated position's own question; opposite
  endpoint projections on the same seed need not commute. If
  $16h+32h^2\le\nu d/2$, some fixed batch $J$, $|J|=h$, and
  frozen data preserve
  \[
  \sum_{j\in J} E_{u_j}\operatorname{Var}_{s_j}H_j(u_j,s_j)
  \ge \nu h/4.
  \]
  Here $H_j$ averages other unfrozen variables given only the own
  questions and weights; the remaining draws retain their product law.
* A measurable full-gradient rule lies in the symmetric convex hull of
  signed compatible incidence vectors, with block $\ell^1$-norm at most
  one. The own conditional gradients have total squared energy at least
  $\beta h$, $\beta=\nu/8$, by the cube variance bound. The derivative
  identity is almost everywhere; the hull bound is pointwise. Threshold
  own entries at $\beta/2$ to get lists of size at most $\ell=2/\beta$.
  Conditional Jensen transfers retained mass to the full gradient; its hull
  bound gives $E Z\ge\beta h/2=2$, where $Z$ is the maximum number of lists
  hit by one compatible selection.
* For each pair, fix all other seeds and weights without recomputing the
  list maps. For each rank pair, the two lists define a global labeling:
  the left label depends only on the left variable, the right only on the
  right variable, with default symbols for absent ranks. If the lists can
  be hit compatibly, this labeling satisfies the sampled occurrence.
  Source soundness and a union bound give $\Pr(E_{jk})\le\ell^2\sigma$.
  Hence $E Z\le1+\binom h2\ell^2\sigma<3/2$ for
  $\sigma=1/(h^2\ell^2)$, contradicting the lower bound under the same
  restricted law. No efficiency of the decoder is needed.

The paper chooses $d=2^{38}m^{10}$, $h=2^{12}m^3$,
$\ell=2^{11}m^3$, $\sigma=1/(2^{46}m^{12})$ before obtaining
the alphabets. These satisfy the restriction budget and $\beta h/2=2$.
The mechanism depends critically on hiding occurrence identity from the
local lists and retaining cross-scope constraints in compatibility.

## Formal target and verification boundary

The pinned `lean/ComparatorChallenges/VertexCover.json` names solution
module `OAI.Computability.VertexCover.Main` and targets
`OAI.VertexCover.explicit_cover_gap` and
`OAI.VertexCover.every_fixed_factor_below_two`. Its permitted axioms are
`propext`, `Quot.sound`, `Classical.choice`; `enable_nanoda` is false.
The comparator challenge is a specification, not evidence of a successful
verification run. The repository-wide formalization metadata says review
`unchecked`; this is not a paper-specific independent review.

The challenge and `Basic.lean` define `ExplicitGraph` (ordered distinct
edges), `coverNumber`, binary `ThreeSAT`, `GapReduction`,
`Approximation` and `ThreeSATDecision`. The gap structure requires a
polynomial-time TM2 computation on explicit graph bits, finite machine
alphabet, and the two strict bounds. The approximation structure requires
a polynomial-time computation, valid duplicate-free covering output and
the quality inequality. The final theorem is conditional on such an
algorithm, returning `Nonempty ThreeSATDecision`, not a proof of
P ≠ NP. The challenge file uses `sorry` as placeholders; the solution
`Main.lean` supplies proof terms via `Machine.MainReduction.reduction`,
`exists_separating_integer` and `decisionOfGap`. Selected adjacent
modules inspected include `Reduction/ReductionSound.lean`,
`Reduction/PrivateProjectionSurvival.lean`,
`Reduction/DecodingUpperThreeHalves.lean`, and
`Machines/GraphOutput.lean`. The Lean development also constructs the
source hardness reduction through PCP/table iteration and repetition
(`binaryReduction`, `binaryReduction_complete`,
`binaryReduction_sound`) rather than simply assuming the paper's
source theorem. Its finite computational implementation is not a
line-by-line certification of the paper's continuous presentation.
No full dependency/axiom traversal, build, comparator, or independent
formal proof validation was run; selected source inspection does not
establish absence of transitive placeholders or successful elaboration.

## Conditional NTS and non-transfer

Here NTS denotes the audit's **non-transfer / no-algorithm statement**,
not a named theorem or symbol in the manuscript. Write $D$ for existence
of a polynomial-time decision procedure for the encoded 3SAT language and
$A_\alpha$ for existence of a polynomial-time cover algorithm meeting
the stated factor on every explicit graph. The precise implication and
its conditional no-transfer form are

\[
 A_\alpha\Rightarrow D,\qquad
 \boxed{\operatorname{NTS}(\alpha\mid\neg D):
 \neg D\Rightarrow\neg A_\alpha},
 \qquad 1\le\alpha<2.
\]

Equivalently, under the usual 3SAT NP-completeness identification and
$P\ne NP$, no such algorithm exists. This is a worst-case,
deterministic polynomial-time implication, not an unconditional
separation, average-case lower bound, or lower bound for every graph
family. The formal target is the forward implication for explicit
encodings; the contrapositive is logical. There is no automatic transfer
to a different optimization problem, distribution, physical system or
ScienceR-Dsim model. Such a transfer would require its own
polynomial-time, gap-preserving reduction and approximation/encoding
correspondence. Neither an analogy nor this theorem supplies one.

## Evidence

All links are pinned to the requested commit:

* [Paper PDF](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/The-Factor-Two-Hardness-Threshold-for-Vertex-Cover-September-23-2026/paper.pdf)
* [Primary source sections](https://github.com/openai/math/tree/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/The-Factor-Two-Hardness-Threshold-for-Vertex-Cover-September-23-2026/build/sections):
  introduction, source, graph, analysis, restriction, lists, decoding, conclusion.
* [Comparator configuration](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/VertexCover.json),
  [challenge](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/ComparatorChallenges/VertexCover.lean),
  [solution entry](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/lean/OAI/Computability/VertexCover/Main.lean).

Assessment: the manuscript gives the explicit reduction and its conditional
hardness argument; the formal target matches the stated gap and algorithmic
consequence on source inspection. This is a bounded source audit, not an
independent certification of the full proof or of a Lean build.
