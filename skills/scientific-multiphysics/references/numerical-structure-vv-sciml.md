# Numerical Structure, Solvers, Tiered V&V & 2026 SciML Boundaries

Load whenever choosing discretizations, ODE/PDE/SDE integrators, sparse/nonlinear solvers, running ASME V&V 20 (`scripts/vv_audit.py`), or weighing classical, differentiable, hybrid neural-classical, and pure SciML solvers.

## 1. Nondimensionalization, Dominant Balance & Precision Hygiene

- **Buckingham-$\Pi$ & $O(1)$ Scaling**: Rescale $x=L\hat{x},t=T\hat{t},u=U\hat{u}$ before assembly so states, fluxes, and Jacobian blocks sit near $O(1)$. Solving raw SI units spanning $10^{-34}$ ($\hbar$) to $10^{26}$ blows up $\kappa(\mathbf{A})\gg 10^{12}$ and breaks Newton line searches.
- **Singular Perturbations**: Spot tiny highest-derivative terms ($\epsilon u''+u'=0\implies\delta\sim\epsilon$) before meshing -- cell Péclet $Pe_{\text{cell}}=|a|h/(2D)>1$ causes violent centered oscillations without graded meshes or exponential/upwind stabilization.
- **`float64` Default**: Mandate IEEE-754 **`float64`** for PDE/ODE/SDE integration, linear solves, invariants, and convergence studies. **JAX Trap**: call `jax.config.update("jax_enable_x64", True)` at startup (`float32` noise floor $\sim 1.2\times 10^{-7}$ flattens $O(h^2)/O(h^4)$ curves!). Restrict `float32` to verified real-time inference or iterative refinement (`float32` preconditioner + `float64` residual).

## 2. Cross-Disciplinary Operator Isomorphism Map

| Mathematical Skeleton | Appears Across Disciplines | Structure-Preserving Discretization |
| :--- | :--- | :--- |
| **Drift-Diffusion + Sharp Potential** | Electrochem PNP, Semiconductors, Chemotaxis Keller-Segel, Fokker-Planck | **Scharfetter-Gummel / Chang-Cooper** exponential flux (exact positivity + discrete free-energy decay) |
| **Exact Curl-Div ($\nabla\cdot\nabla\times=0$)** | Maxwell EM, Incompressible NS vorticity, Ideal MHD | **FEEC / de Rham**: Nedelec $H(\text{curl})$, Raviart-Thomas $H(\text{div})$, MAC / Constrained Transport |
| **Gradient Flow ($d\mathcal{F}/dt\le 0$)** | Cahn-Hilliard, Allen-Cahn, Thin Films, Wasserstein Diffusion | **Eyre Convex Splitting / IEQ / SAV** (unconditional discrete energy decay + mass conservation) |
| **Hamiltonian / Unitary / Reversible** | N-Body, MD, Linear Waves, TDSE, Vlasov-PIC | **Symplectic** (Verlet/Yoshida/Wisdom-Holman), **Boris/Vay**, **Strang Split-Step** (0 secular drift) |
| **Hyperbolic Shocks** | Compressible Euler, MHD, SWE, Chromatography | **Conservative FVM** + **EC/ES / HLLC / HLLD** + **WENO5/TENO** + **SSP-RK3** + **Zhang-Shu positivity** |
| **Stiff Multi-Scale Relaxation** | Combustion, Cardiac Ionic, Systems Bio, Rad-Hydro | **L-stable BDF / Radau IIA / Kvaerno5 / IMEX-ARK** + **Rush-Larsen** + exact/sparse Jacobian |

## 3. Time-Integration & Sparse / Nonlinear Solver Traps

- **Crank-Nicolson Stiffness Trap**: A-stable but **NOT L-stable** ($R(-\infty)=-1$) -> rings undamped on rough/stiff ICs! Prepend 2–4 **Rannacher backward-Euler half-steps** or use **L-stable TR-BDF2 / SDIRK / Radau IIA**.
- **Strang Splitting Reduction**: Smoothly $O(\Delta t^2)$, drops to $O(\Delta t)$ under stiff nonlinear sources or time-dependent BCs -> verify $\Delta t$-order or upgrade to **IMEX-ARK / SDC**.
- **Sparse Linear Algebra ($\mathbf{A}\mathbf{x}=\mathbf{b}$)**: $\le 2\times 10^5$ DoFs -> sparse direct (**MUMPS/PARDISO/SuperLU**); large 3D SPD -> **PCG + AMG (BoomerAMG/GAMG)**; saddle-point / coupled non-symmetric (NS/MHD/poroelasticity) -> **FGMRES + PETSc FieldSplit (Schur)** or ILU($k$). Never run unpreconditioned GMRES on stiff PDEs.
- **Nonlinear Systems**: Newton-Raphson + exact/AD Jacobian (`PETSc SNES` in `dolfinx 0.12`, `wp.JetSpace` Hessians in Warp 1.x) + line search/trust region; use **Riks arc-length** or pseudo-transient continuation across snap-through buckling, flame extinction, or fracture jumps.

## 4. Tiered ASME V&V 20 Gate & `scripts/vv_audit.py`

| Tier | Scope | Mandatory Quantitative Checks (`scripts/vv_audit.py`) |
| :--- | :--- | :--- |
| **T1** | Prototype | Dimensional audit + exact degenerate limit + zero `NaN`/`Inf` + `fields` positivity + bounded `invariants` |
| **T2** | Engineering | T1 + MMS `convergence` $O(h^p)$ **or** 3-grid Roache `gci` (no exact solution) + `dissipation`/`matrix_invariants`/`quantum_cptp` |
| **T3** | Publication / Safety | T2 + GCI asymptotic range $\text{AR}_{\text{th}}\approx 1.0$ + `reject_secular_drift` slope audit + UQ / `stochastic` $\tau_{\text{int}}$ CIs |

- **True 3-Grid Roache GCI (No Exact Solution)**: Given $h_3>h_2>h_1$ ($r_{21}=h_2/h_1,r_{32}=h_3/h_2$) and observables $f_3,f_2,f_1$, solve Celik/ASME V&V 20 observed order $p$ (non-uniform $r$ supported in `vv_audit.py`), extrapolate $f_{\text{ext}}=(r_{21}^p f_1-f_2)/(r_{21}^p-1)$, compute $\text{GCI}_{21}=F_s|\varepsilon_{21}|/(|f_1|(r_{21}^p-1))$ ($F_s=1.25$), verify theoretical asymptotic range $\text{AR}_{\text{th}}=\text{GCI}_{32}(p_{\text{th}})/(r_{21}^{p_{\text{th}}}\text{GCI}_{21}(p_{\text{th}}))\approx 1.0$, and reject oscillatory convergence ($\varepsilon_{21}/\varepsilon_{32}<0$).
- **6 Zero-Dependency Engines (`vv_audit.py`)**: `convergence`, `gci`, `invariants` (conservation + OLS secular drift vs symplectic oscillation), `dissipation` ($d\mathcal{F}/dt\le 0$), `matrix_invariants` ($\mathbf{E}\mathbf{n}=\text{const}$) & `quantum_cptp` (pure-stdlib Hermitian Jacobi $\lambda_{\min}\ge 0$), `stochastic` (Sokal $\tau_{\text{int}},N_{\text{eff}}$) + `fields`.

## 5. 2025-2026 Solver Stack & 4-Tier SciML Decision Boundary

- **2025-2026 Baselines**: **NVIDIA Warp 1.10-1.20+** (Apache 2.0, MathDx tiles, diff marching cubes, `wp.JetSpace`), **LF Newton** (Warp + OpenUSD unifying **MuJoCo Warp 4.2**, Kamino, VBD, implicit MPM), **DOLFINx 0.12** (SNES `NonlinearProblem`, mixed-dim, complex, native Windows), **JAX+Diffrax** (`jax_enable_x64=True`, `Kvaerno5`, `RecursiveCheckpointAdjoint`), **Taichi 1.7.4+**, **OpenMM 8.6** (native REMD, ML/MM `PythonForce`), **Cantera 3.2** (Boltzmann plasma, Chung high-P).

| Tier / Paradigm | 2025-2026 Deployment Scope | Failure Modes & Mandatory Guards |
| :--- | :--- | :--- |
| **L1a: Classical** (`dolfinx 0.12`, OpenFOAM, OpenMM 8.6, Cantera 3.2) | **Default** for forward PDEs/shocks/turbulence/stiff kinetics/safety V&V | High cost for $10^3\text{--}10^6$ sequential sweeps |
| **L1b: Differentiable Classical** (Warp/Newton, JAX+Diffrax, MuJoCo Warp/MJX) | **Default** for inverse design, system ID, control, robotics + conservation | Tape VRAM (checkpointing); chaos Lyapunov blow-up (shadowing/EnKF) |
| **L2: Hybrid Neural-Classical (First-Class 2026)** — **NiN**, **ANCHOR**, **Schwarz Neural-FEM**, **Conservative MLIPs** | Accelerated nonlinear solves (Neural-Initialized Newton), online residual-gated rollouts (ANCHOR), localized neural subdomains, ML/MM | **Hard Gate**: final state MUST satisfy classical weak residual / Newton tol / conservative $\mathbf{F}=-\nabla E$ with automatic classical fallback! |
| **L3: Pure PINNs & Neural Operators (FNO/CNO)** | **PINNs**: ONLY sparse noisy inverse assimilation (**never** forward PDEs!). **FNO/CNO**: ONLY $10^3+$ amortized surrogates | PINN spectral bias & stiffness shattering; FNO $k_{\max}$ shock smearing, autoregressive drift, OOD breach -> **live PDE-residual monitor mandatory!** |
