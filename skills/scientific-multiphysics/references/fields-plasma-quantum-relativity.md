# Electromagnetism, Optics, Plasma, Quantum & Relativistic Physics

Load for Maxwell/FDTD/FEEC photonics, MHD/PIC plasmas, statistical mechanics/MCMC, TDSE/DFT/open quantum systems, or celestial/relativistic dynamics. Focus strictly on geometric/unitary invariants, fatal traps, and exact V&V limits.

## 1. Maxwell, FDTD, FEEC & Wave Optics

- **FEEC / de Rham Compatibility (Fatal FEM Trap)**: Solving $\nabla\times(\mu^{-1}\nabla\times\mathbf{E})-k_0^2\varepsilon_r\mathbf{E}=\mathbf{0}$ with nodal Lagrange elements breaks discrete $\nabla\cdot(\nabla\times\cdot)=0$, spawning **spurious zero-frequency modes**! Mandate **Nedelec $H(\text{curl})$** elements for $\mathbf{E}/\mathbf{H}$, **Raviart-Thomas $H(\text{div})$** for $\mathbf{B}/\mathbf{D}/\mathbf{J}$, and $L^2$ for $\rho$.
- **FDTD (Yee Lattice)**: Staggered $\mathbf{E}/\mathbf{H}$ + leapfrog preserve discrete $\nabla\cdot\mathbf{B}=0$ and $\nabla\cdot\mathbf{D}=\rho$ to $10^{-15}$. Enforce Courant $S\le 0.98$ and $\Delta x\le\lambda_0/(15\text{--}20\,n_{\max})$ (resolve metallic skin depth $\delta_s$). Use **CFS-PML/CPML** (never 1st-order Mur for grazing/evanescent waves), **TF/SF** sources, **NTFF** far-fields, and causal **ADE** for Drude/Lorentz/Kerr media.
- **Wave Optics & Metasurfaces**: Paraxial BPM fails for $NA\gtrsim 0.5$ or high-$\Delta n$ -> zero-padded ($\ge 2\times$) **Angular Spectrum Method (ASM)** or vectorial Maxwell. In **RCWA**, naive Fourier products fail for **TM polarization** -> enforce **Li's inverse factorization rule** ($[\![\varepsilon^{-1}]\!]^{-1}$)!

## 2. Plasma Physics, MHD & Kinetic PIC

- **Regime Scales**: Debye $\lambda_D=\sqrt{\varepsilon_0 k_B T_e/(n_e e^2)}$, $\omega_{pe}$, Larmor $r_L$, $\beta=2\mu_0 p/B^2$, $Re_m=UL/\eta$, Lundquist $S=v_A L/\eta$, Hall depth $d_i=c/\omega_{pi}$.
- **Ideal, Resistive & Hall MHD**:
  - **$\nabla\cdot\mathbf{B}=0$ Trap**: Violating solenoidal $\mathbf{B}$ injects spurious parallel Lorentz force $\propto(\nabla\cdot\mathbf{B})\mathbf{B}$ and breaks momentum/energy conservation -> **Constrained Transport (CT)** (face $\mathbf{B}$ via edge $\mathbf{E}$ Stokes' theorem, $|\nabla\cdot\mathbf{B}|\sim 10^{-15}$) or **GLM Dedner** cleaning.
  - Use **HLLD** Riemann solver (resolves Alfven + fast/slow magnetosonic waves). At low $\beta\ll 10^{-2}$, subtracting $B^2/(2\mu_0)$ from total energy loses precision -> **dual-energy / entropy-switch** (never silent pressure clamping!). For Hall whistlers ($\omega\propto k^2$), use **RKL2 STS** or implicit Hall stepping.
- **Kinetic PIC Traps**:
  - **Pushers**: **Boris** preserves phase volume ($\omega_{ce}\Delta t\lesssim 0.2$), but for relativistic $\gamma\gg 1$ $\mathbf{E}\times\mathbf{B}$ drift it incurs $O(\gamma^2)$ error -> switch to **Vay** or **Higuera-Cary** pusher!
  - **Charge & Heating**: **Esirkepov / Villasenor-Buneman** deposition preserves discrete Gauss's law. Explicit PIC suffers finite-grid heating if $\Delta x>\lambda_D$ -> use **energy-conserving implicit PIC (ECsim)**.

## 3. Statistical Mechanics, MCMC & Transport

- **Thermodynamic Consistency**: Derive $P,S,\mu,C_v$ from a single free energy ($F$ or $G$) so Maxwell and Gibbs-Duhem hold identically.
- **Sampling & Autocorrelation Traps**: Near 2nd-order critical points, local Metropolis slows as $\tau\sim L^z$ ($z\approx 2$) -> **Wolff / Swendsen-Wang** clusters ($z\approx 0.3$); use **Parallel Tempering** or **Wang-Landau** for 1st-order barriers. **Error-Bar Lie**: Naive $\sigma/\sqrt{N}$ underestimates correlated variance by $2\tau_{\text{int}}$ -> enforce **Sokal $\tau_{\text{int}}$** (`vv_audit.py` `stochastic`).
- **Transport**: Truncate Green-Kubo $\int\langle J(0)J(t)\rangle dt$ at correlation plateau, cross-check via **NEMD**, and apply **Yeh-Hummer $O(L^{-1})$** finite-size correction for periodic diffusion.

## 4. Quantum Mechanics, Electronic Structure & Open Systems

- **Unitary TDSE**: Reject explicit Euler (blows up) and long-time RK4 (norm/phase drift). Use **Split-Step Fourier (Strang)**, **Crank-Nicolson**, or **Chebyshev / Lanczos** + **CAP / ECS** boundaries. Assert $|\|\psi\|^2-1|<10^{-12}$, $\langle\hat{H}\rangle$ conservation, and Ehrenfest theorem.
- **DFT & Non-Adiabatic Traps**: GGA/PBE underestimates band gaps & barriers -> **$r^2$SCAN**, **HSE06/$\omega$B97X-D**, or **GW/BSE**; always add **D3(BJ)/D4** dispersion. Converge plane-wave $E_{\text{cut}}$ and $k$-mesh; apply **Boys-Bernardi counterpoise** for GTO BSSE; audit spin contamination $\langle S^2\rangle$. Born-Oppenheimer fails at conical intersections -> **FSSH (with decoherence)** or **AIMS/MCTDH**.
- **Open Quantum Systems (CPTP Gate)**: Use **GKSL / Lindblad** to enforce **CPTP** ($\mathrm{Tr}\,\rho=1,\rho=\rho^\dagger,\lambda_{\min}(\rho)\ge 0$, audited in `vv_audit.py` `quantum_cptp`). Reject non-secular Redfield when $\lambda_{\min}(\rho)<0$; enforce thermal detailed balance $\gamma(-\omega)/\gamma(+\omega)=e^{-\hbar\omega/k_B T}$; use **HEOM / TEMPO** for non-Markovian baths.

## 5. Celestial Mechanics & Relativistic Dynamics

- **Secular Drift Trap**: Integrating $>10^3$ orbits with RK4/RK45 causes spurious **secular energy/semi-major-axis drift** (caught by `vv_audit.py` `reject_secular_drift`). Use **symplectic** Velocity Verlet, Yoshida 4/6, or **Wisdom-Holman** ($\Delta t\lesssim T_{\min}/20$).
- **Close Encounters**: Naive adaptive $\Delta t$ breaks symplecticity -> switch to **IAS15** (15th-order Gauss-Radau, REBOUND) or **KS regularization** for $e\to 1$. Track $E,\mathbf{L}$, Runge-Lenz, or Jacobi $C_J$.
- **Relativity**: For SR ($v/c\gtrsim 0.05$), evolve $\mathbf{u}=\gamma\mathbf{v}$ with $\gamma=\sqrt{1+|\mathbf{u}|^2/c^2}$. 1PN EIH gives perihelion shift $6\pi GM/[a(1-e^2)c^2]$; 2.5PN adds GW damping. For Schwarzschild/Kerr geodesics, assert $g_{\mu\nu}u^\mu u^\nu=-c^2$ (or $0$) and Killing $(E,L_z,Q)$. Numerical GR requires constraint-damped **BSSN/CCZ4** (naive ADM blows up!).

## 6. 2026 Solver Stack & Exact Degenerate V&V Benchmarks

| Domain | 2025-2026 Stack | Analytical / Literature V&V Gate |
| :--- | :--- | :--- |
| FDTD / EM / Optics | Meep, `dolfinx 0.12` (Nedelec), Tidy3D, TORCWA | Mie series; $TE_{mn}$ cutoff; Poynting flux; $|\nabla\cdot\mathbf{B}|\sim 10^{-15}$ |
| MHD / PIC | Athena++/AthenaK, PLUTO, WarpX, SMILEI | 1D Brio-Wu; 2D Orszag-Tang; two-stream growth rate |
| Stat-Mech / MCMC | Custom JAX/Warp/C++, ALPS, HOOMD-blue | 2D Ising Onsager $T_c$; Sokal $\tau_{\text{int}}$ CI |
| Quantum / Open | PySCF, Quantum ESPRESSO, VASP, QuTiP 5 | 1D HO; free Gaussian $\sigma(t)$; CPTP $\lambda_{\min}(\rho)\ge 0$ |
| Orbital / GR | REBOUND (`WHFast`/`IAS15`), Einstein Toolkit | Kepler (0 secular slope); Mercury 1PN $42.98''$/century |
