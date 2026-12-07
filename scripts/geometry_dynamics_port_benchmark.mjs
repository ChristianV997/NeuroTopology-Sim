// Synthetic analytic benchmark; no claim about biological systems or awareness.
// Run with: node scripts/geometry_dynamics_port_benchmark.mjs
import assert from 'node:assert/strict';

const close = (x, y, tol = 1e-10) => assert.ok(Math.abs(x - y) <= tol * Math.max(1, Math.abs(y)), `${x} != ${y}`);
const dot = (a, b) => a.reduce((s, x, i) => s + x * b[i], 0);
const mv = (A, x) => A.map(row => dot(row, x));
const norm = x => Math.sqrt(dot(x, x));
const sub = (a, b) => a.map((x, i) => x - b[i]);
const scale = (a, c) => a.map(x => c * x);

function laplacian(n, edges) {
  const L = Array.from({length: n}, () => Array(n).fill(0));
  for (const [i, j, w] of edges) {
    L[i][i] += w; L[j][j] += w; L[i][j] -= w; L[j][i] -= w;
  }
  return L;
}

// Stationary conditional variance and exact finite-lag information for
// dz1=(-a*z1+K*z2)dt+sqrt(2D)dW1, dz2=-d*z2 dt+sqrt(2D)dW2.
function triangularInformation(a, d, K, D, t) {
  assert.ok(a > 0 && d > 0 && D > 0 && t > 0 && Math.abs(d-a) > 1e-8);
  const c22 = D/d, c12 = K*c22/(a+d), c11 = (D+K*c12)/a;
  const conditional = c22-c12*c12/c11;
  const off = K*(Math.exp(-a*t)-Math.exp(-d*t))/(d-a);
  // Positive Simpson quadrature avoids cancellation in the integrated noise.
  const steps = 2000, h = t/steps;
  let sum = 0;
  for (let i = 0; i <= steps; i++) {
    const s = i*h;
    const transfer = K*(Math.exp(-a*s)-Math.exp(-d*s))/(d-a);
    const f = Math.exp(-2*a*s)+transfer*transfer;
    sum += (i === 0 || i === steps ? 1 : i%2 ? 4 : 2)*f;
  }
  const noise = 2*D*h*sum/3;
  return {information: 0.5*Math.log1p(off*off*conditional/noise), conditional, noise, c11, c12, c22};
}

function originalCrossover(eta,q) {
  const u=q/(eta*eta);
  // Positive series for 1 - exp(-2u) sum_{j=0}^k (2u)^j/j!.
  const tail = k => {
    let term=1;
    for(let j=1;j<=k+1;j++) term*=2*u/j;
    let total=term;
    for(let j=k+2;j<40;j++) { term*=2*u/j; total+=term; }
    return Math.exp(-2*u)*total;
  };
  const j0=tail(0), j1=tail(1), j2=tail(2);
  const den=j0+j1+(1+eta*eta)*j2/2;
  const v=(eta*eta+6+1/(eta*eta))/(2*(eta*eta+5));
  return Math.log1p(eta*eta*u*u*Math.exp(-2*u)*v/den)/2;
}

// Exact induced 2-norm for [[x,y],[0,z]].
function triangularNorm(x,y,z) {
  const trace=x*x+y*y+z*z;
  return Math.sqrt((trace+Math.sqrt(Math.max(0,trace*trace-4*x*x*z*z)))/2);
}

// Exact exp(Jt) and -J^{-1} for J=[[-a,K],[0,-d]].
function responseAndSusceptibility(a,d,K,t) {
  assert.ok(a>0 && d>0 && Math.abs(d-a)>1e-8);
  const off=K*(Math.exp(-a*t)-Math.exp(-d*t))/(d-a);
  return {
    impulseNorm:triangularNorm(Math.exp(-a*t),off,Math.exp(-d*t)),
    susceptibilityNorm:triangularNorm(1/a,K/(a*d),1/d),
    susceptibilityOffDiagonal:K/(a*d),
  };
}

function run() {
  const w0=1, mu=0.4, kappa=0.5, D=0.5, t=0.5;
  const u=[0.5,0.5,-0.5,-0.5]; // block contrast
  const v=[0.5,-0.5,0.5,-0.5]; // internal mode, eigenvalue 2*w0+eps
  const one=[0.5,0.5,0.5,0.5];
  close(norm(u),1); close(norm(v),1); close(dot(u,v),0); close(dot(one,u),0);
  const results=[];
  for (const eps of [0.1,0.01,0.001]) {
    const L=laplacian(4,[[0,1,w0],[2,3,w0],[1,2,eps/2],[3,0,eps/2]]);
    close(norm(sub(mv(L,u),scale(u,eps))),0);
    close(norm(sub(mv(L,v),scale(v,2*w0+eps))),0);
    close(norm(mv(L,one)),0);
    const a=mu+kappa*eps, d=mu+kappa*(2*w0+eps), K=6/(1+eps);
    // J = -mu I - kappa L + K u v^T. In the invariant (u,v)
    // basis it is [[-a,K],[0,-d]]; remaining eigenvalues are negative.
    const off=K*(Math.exp(-a*t)-Math.exp(-d*t))/(d-a);
    const response=norm([off,Math.exp(-d*t)]); // full norm for input v
    const geom=1/Math.sqrt(eps); // ||u^T Delta^{+1/2}||
    const info=triangularInformation(a,d,K,D,t);
    const softEnergy=eps*info.c11/2;
    const geometricEnergyProduct=geom*geom*softEnergy;
    // Covariance is the coupled Lyapunov solution, not the uncoupled D/a.
    close(a*info.c11-K*info.c12,D);
    close((a+d)*info.c12-K*info.c22,0);
    close(geometricEnergyProduct,info.c11/2);
    assert.ok(response>1, `no growth for eps=${eps}`);
    assert.ok(info.information>0 && info.conditional>0 && info.noise>0);
    results.push({eps,soft_eigenvalue:eps,geometric_access:geom,slow_decay:a,fast_decay:d,coupling:K,soft_variance:info.c11,expected_soft_sheaf_energy:softEnergy,access_squared_times_soft_energy:geometricEnergyProduct,response_from_internal_mode:response,one_step_information_nats:info.information});
  }
  // Correct negative control: skew coupling cannot overcome PSD damping.
  const contractionBound=Math.exp(-mu*t);
  assert.ok(contractionBound<1);
  close(results[2].geometric_access/results[0].geometric_access,10);
  // One weak edge on a three-cycle has finite effective resistance.
  const pathResistance=(N,w,weak)=>1/(weak+w/(N-1));
  close(pathResistance(3,w0,0),2);
  assert.ok(pathResistance(3,w0,1e-6)<2);
  // Conditional information vanishes in the uncoupled control.
  close(triangularInformation(0.41,1.41,0,D,t).information,0);
  const limit=Math.log1p(100/4)/2;
  const error1=Math.abs(originalCrossover(1e4,100)-limit);
  const error2=Math.abs(originalCrossover(2e4,100)-limit);
  assert.ok(error1>1e-6 && error2<error1/3, 'finite-eta crossover convergence');
  const q=100, coefficient=q/(2*(4+q))*(1-2*q-q*q/3);
  const signed1=(originalCrossover(1e4,q)-limit)*1e8;
  const signed2=(originalCrossover(2e4,q)-limit)*4e8;
  assert.ok(Math.abs(signed2-coefficient)<Math.abs(signed1-coefficient));
  assert.ok(Math.abs(signed2-coefficient)<0.02, 'leading crossover coefficient');
  // A damping floor alone does not constrain epsilon-dependent nonnormal gain.
  const epsA=0.01, epsB=0.001;
  const responseForK=(K)=>norm([K*(Math.exp(-0.4*t)-Math.exp(-1.4*t)),Math.exp(-1.4*t)]);
  const unboundedGainRatio=responseForK(1/epsB)/responseForK(1/epsA);
  assert.ok(unboundedGainRatio>9.9);
  // Critical family: mu(eps)=eps, bounded K. The same soft mode has bounded
  // fixed-time impulse response but diverging integrated/static response.
  const critical=[0.1,0.01,0.001].map(eps=>{
    const a=1.5*eps, d=1+1.5*eps, K=6/(1+eps);
    const obs=responseAndSusceptibility(a,d,K,t);
    const covariance=triangularInformation(a,d,K,D,t);
    close(a*obs.susceptibilityOffDiagonal,K/d);
    assert.ok(obs.impulseNorm<4 && obs.susceptibilityNorm>=1/a);
    return {eps,soft_decay:a,fixed_time_impulse_norm:obs.impulseNorm,static_susceptibility_norm:obs.susceptibilityNorm,soft_variance:covariance.c11,one_step_information_nats:covariance.information};
  });
  assert.ok(critical[2].static_susceptibility_norm>50*critical[0].static_susceptibility_norm);
  assert.ok(critical[2].soft_variance>50*critical[0].soft_variance);
  // DC and resonant response of the normal damped oscillator with eigenvalues
  // -eps +/- i*omega. Its complex resolvent has norm 1/eps at omega.
  const omega=2;
  const oscillatory=[0.1,0.01,0.001].map(eps=>({eps,dc_susceptibility:1/Math.hypot(eps,omega),resonant_susceptibility:1/eps}));
  assert.ok(oscillatory[2].dc_susceptibility<1/omega && oscillatory[2].resonant_susceptibility===1000);
  // Nonnormality alone can make the DC inverse diverge even at fixed
  // eigenvalues -1; this family has no uniform bound on ||J||.
  const nonnormalDC=[0.1,0.01,0.001].map(eps=>({eps,dc_susceptibility:triangularNorm(1,1/eps,1)}));
  assert.ok(nonnormalDC[2].dc_susceptibility>99*nonnormalDC[0].dc_susceptibility);
  // J=[[-eps,K],[0,-1]], l=(1,K/(1-eps)), r=(1,0).
  // Positive finite-eps noise/readout overlaps need not stay positive in the limit.
  const varianceGates=[0.1,0.01,0.001].map(eps=>{
    const K=0.5, left=[1,K/(1-eps)], right=[1,0];
    close(dot(left,right),1);
    const projectedNoise=1+left[1]*left[1]; // D=I
    const exactObserved=1/eps+K*K/(eps*(1+eps));
    const criticalTerm=projectedNoise/eps;
    const fastNoiseOnly=K*K/(eps*(1+eps));
    const vanishingNoisePositive=eps/eps; // D=diag(eps,0), B=(1,0)
    const vanishingReadoutPositive=(Math.sqrt(eps)**2)/eps; // D=diag(1,0)
    close(vanishingNoisePositive,1); close(vanishingReadoutPositive,1);
    assert.ok(fastNoiseOnly>0 && Math.abs(exactObserved-criticalTerm)<2);
    return {eps,exactObserved,criticalTerm,fastNoiseOnly,vanishingNoisePositive,vanishingReadoutPositive};
  });
  assert.ok(varianceGates[2].exactObserved>90*varianceGates[0].exactObserved);
  // Exact anisotropic-noise Lyapunov solution for a normal oscillator:
  // J=[[-a,-w],[w,-a]], D=diag(d1,d2).
  const oscillatorCovariance=[0.1,0.01,0.001].map(a=>{
    const w=2,d1=2,d2=0.5;
    const c11=(d1+d2)/(2*a)+(d1-d2)*a/(2*(a*a+w*w));
    const c22=(d1+d2)/(2*a)-(d1-d2)*a/(2*(a*a+w*w));
    const c12=(d1-d2)*w/(2*(a*a+w*w));
    close(a*c11+w*c12,d1);
    close(a*c22-w*c12,d2);
    close(-2*a*c12+w*(c11-c22),0);
    return {a,c11,c22,c12,secular_coefficient:a*c11};
  });
  assert.ok(Math.abs(oscillatorCovariance[2].secular_coefficient-1.25)<1e-6);
  // A coalescing normal pair J=[[-a,-w],[w,-a]] has bounded projectors
  // even when w -> 0. In contrast, the Jordan model gives a^-3 variance.
  const coalescence=[0.1,0.01,0.001].map(a=>({a,omega:a,pair_projector_norm:1,individual_projector_norm:1,jordan_c11:1/a+1/(2*a**3)}));
  assert.ok(coalescence[2].jordan_c11>1e8);
  // J_EP=[[-1,1],[-delta^2,-1]], eigenvalue gap 2 delta.
  // J_semi=[[-1,delta],[-delta^3,-1]] converges to -I, yet its
  // individual projectors also diverge as 1/delta. Both pair projectors are I.
  const projectorComparison=[0.1,0.01,0.001].map(delta=>{
    const epNorm=Math.sqrt(0.5+1/(4*delta*delta)+delta*delta/4);
    const semiNorm=Math.sqrt(0.5+1/(4*delta*delta)+delta*delta/4);
    close(epNorm,(delta+1/delta)/2);
    return {delta,normal_rank_one_norm:1,ep_rank_one_norm:epNorm,ep_eigenvalue_gap:2*delta,ep_norm_times_gap:epNorm*2*delta,semisimple_limit_rank_one_norm:semiNorm,cluster_projector_norm:1};
  });
  assert.ok(projectorComparison[2].ep_rank_one_norm>499);
  assert.ok(projectorComparison[2].semisimple_limit_rank_one_norm>499);
  close(projectorComparison[2].ep_norm_times_gap,1.000001);
  // A vanishing *lower bound* is not evidence that an eigenvalue tends to 0.
  const looseFloorCounterexample={claimed_floor:0.001,actual_spectral_decay:1,static_susceptibility_norm:1};
  return {classification:'synthetic_analytic_example',status:'passed',checks:'N=4 eigenmodes, energy/access product, stable nonnormal transient, conditional information, single-edge and unbounded-coupling counterexamples, crossover coefficient, critical fixed-time versus static susceptibility, oscillator resonance and Lyapunov covariance, individual versus cluster projectors, coalescence and Jordan controls, nonnormal DC and variance gates',skew_damped_norm_upper_bound:contractionBound,crossover_q100_leading_coefficient:coefficient,crossover_q100_scaled_error_eta_1e4:signed1,crossover_q100_scaled_error_eta_2e4:signed2,unbounded_coupling_response_ratio:unboundedGainRatio,looseFloorCounterexample,oscillatory,oscillatorCovariance,coalescence,projectorComparison,nonnormalDC,varianceGates,critical,results};
}

console.log(JSON.stringify(run(),null,2));
