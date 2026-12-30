# Exact scalar Schur–Volterra audit

For x' = a x + b y + u_x and y' = c x + d y + u_y, with constant
forcing and specified initial states, elimination gives

    x'(t) = a x(t) + integral_0^t bc exp(d(t-s)) x(s) ds
            + u_x + b exp(dt) y(0) + b u_y integral_0^t exp(d(t-s)) ds.

The implementation compares ordinary rational Taylor coefficients of the
full two-state system with those of this reduced equation. Kernel, initial
and forcing coefficients are returned separately. It does not discard hidden
initial state or hidden forcing. The expression remains valid at d=0.

This is an exact finite-order algebraic check for a specified linear system,
not a numerical certificate for arbitrary times, a nonlinear reduction, or
evidence of a uniquely identified neural mechanism. No data are loaded.
The hidden coordinate and intervention target are supplied, not discovered.
Governance remains HOLD / CONDITIONAL, scientific_pass=false,
asankhata_firewall_intact=true, DIAGNOSTIC_FLOAT_ONLY.
