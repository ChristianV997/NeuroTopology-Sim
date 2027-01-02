# 214 · Matrix multiplication exponent ≤ 9/4

[Pinned source](https://github.com/openai/math/blob/a2bbc6fd79ca59f967fa6599169d1e688ca75185/preprints/Matrix-Multiplication-Nine-Fourths-October-2-2026/build/paper.tex). This is a selective proof-path audit, not an independent proof certification.

The manuscript asserts that for each epsilon>0, complex n-by-n matrix multiplication takes O_epsilon(n^(9/4+epsilon)) scalar arithmetic operations. Equivalently its exponent omega is at most 9/4. This is an asymptotic arithmetic model, not a bit-complexity, numerical-stability or practical-runtime guarantee.

## Proof route

Represent multiplication by T_n=sum x_ij y_jk z_ki. The proof uses a detecting-character existence lemma for the tensor restriction semiring, interpolation, finite separation of shared tensor legs, and polynomial multiplication profiles. The symmetric geometric-mean profile P(a,b) has P(1,b)=b, P(a,b)<=(a+b-1)^(1/t), nonincreasing increments in each argument and P(a,3h+a-1)>=3P(a,h). The nontrivial separation and character existence arguments are essential; a finite profile check cannot establish them.

The diagonal-growth lemma sets D_a=P(a,a), H_a=2D_a/(3a-1). Concavity and tripling imply H_a >= (1+1/(3(a-1))) H_(a-1). Thus H_a^3 >= product_(m=1)^(a-1)(1+1/m)=a, giving D_a >= a^(4/3). Comparing with (2a-1)^(1/t) forces t<=3/4. Every character then has value on T_n at most n^(9/4). The detecting-character lemma gives n^nu <= n^(9/4)+1, where nu=inf_m log_m rank(T_m). Taking logs and n to infinity bounds nu, not the exact finite-n rank. Fixed small-block rank decomposition, recursive block multiplication and padding produce the arithmetic algorithm with epsilon slack. The detecting character may depend on n.

## Formalization and transfer

No matching comparator target was located in the pinned challenge-name search; no Lean build or full formal audit was performed. The tensor-spectrum existence and separation claims remain substantive proof dependencies. No finite-size practical speedup follows.

For a declared dense NTS computation of AB, let the chosen u-by-u bilinear decomposition have rank r and coefficient arrays U,V,W. Verify T_u = sum_l U_l tensor V_l tensor W_l coefficientwise before using S(N)<=r S(N/u)+C_(u,r)(N/u)^2 for N a power of u. The identity is conditional on a verified decomposition and exact arithmetic; it gives no guarantee that a usable decomposition or speedup is available for NTS. Compare measured cost and numerical error separately. No neural interpretation follows.
