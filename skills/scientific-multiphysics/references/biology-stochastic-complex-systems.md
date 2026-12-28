# Biology, Biomechanics, Electrophysiology & Complex Systems

Load for soft biological tissues, growth/morphogenesis, reaction-diffusion, cardiac/neural electrophysiology, GRNs, low-copy stochastic kinetics (CME/SSA/SDE), epidemiology, ecology, or ABMs. Focus strictly on subtle biological/stochastic traps, regime splits, and quantitative V&V.

## 1. Soft-Tissue, Growth & Cellular Biomechanics

- **Constitutive & Fiber Compression Trap**: Soft tissues are nearly incompressible ($J\approx 1$), fiber-anisotropic, strain-stiffening, viscoelastic, and poroelastic -- linear elasticity fails past $2\text{--}5\%$ strain. Use **Fung**, **HGO** with **tension-only collagen switch** ($\max(I_4-1,0)$ -- buckled fibers MUST NOT resist compression!), **Ogden** (brain/fat), **Mow biphasic** (cartilage), and **Hill active stress** ($\sigma_{\text{act}}=a(t)f_L(\lambda)f_V(\dot{\lambda})$).
- **In-Vivo Prestress Trap**: CT/MRI meshes are imaged under physiological blood/tissue pressure -- never assume zero stress in vivo! Recover zero-stress geometry via **inverse prestressing** (backward displacement) + arterial residual opening-angle calibration.
- **Incompatible Growth**: Multiplicative $\mathbf{F}=\mathbf{F}_e\mathbf{F}_g$ ($\det\mathbf{F}_g\ne 1$) drives residual stresses and morphogenetic folding (cortical sulci, gut villi).
- **Multicellular & Chemotaxis Traps**: Epithelial **Vertex Models** need clean **T1 neighbor swaps** and post-flip energy audits. 2D classical **Keller-Segel** blows up in finite time when total mass $M>8\pi D/\chi$ -> add **volume-filling saturation** $u(1-u/u_{\max})$ and **positivity-preserving Scharfetter-Gummel / upwind FVM** fluxes (isomorphic to electrochemical PNP!).

## 2. Reaction-Diffusion & Morphogenesis

- **Fisher-KPP**: Compact ICs approach minimal wave speed $c_{\min}=2\sqrt{Dr}$ (algebraic tails travel faster); coarse grids or oversized explicit $\Delta t$ distort $c$ or spawn negative densities that explode via $u(1-u)<0$.
- **Turing Instability (Schnakenberg, Gierer-Meinhardt, Gray-Scott)**: Requires homogeneous stability ($\mathrm{tr}\,\mathbf{J}<0,\det\mathbf{J}>0$) destabilized by $D_v/D_u\gg 1$ ($D_v f_u+D_u g_v>2\sqrt{D_u D_v\det\mathbf{J}}$) AND domain $L$ supporting discrete unstable modes $k_-<n\pi/L<k_+$. Stiff $D_v\gg D_u$ kills explicit Euler -> **IMEX-BDF/ARK** or **ETD-RK4** (verify positivity!).

## 3. Excitable Media & Cardiac / Neural Electrophysiology

- **Single-Cell Stiff Gating**: Hodgkin-Huxley ($\tau_m\sim 0.1\text{ ms}$, $dV/dt\sim 200\text{--}500\text{ V/s}$) and cardiac models (**O'Hara-Rudy / Ten Tusscher**, 15--40+ states with stiff $\text{Ca}^{2+}$ CICR dyad) shatter explicit RK4. Integrate HH gates with **Rush-Larsen** exponential scheme + implicit **BDF/Radau** for stiff Markov/$\text{Ca}^{2+}$ states.
- **Tissue Propagation & $CV$ Trap**: **Monodomain** requires equal intra/extracellular anisotropy ratios; defibrillation, virtual electrodes, and torso ECG need **Bidomain**. Depolarization front width is $\delta_{\text{front}}\approx 0.5\text{--}1\text{ mm}$: meshes $\Delta x>0.25\text{ mm}$ cause severe **conduction velocity ($CV$) slowing** or false **conduction block**! Use **Strang splitting** and verify $CV$ across $\Delta x\in\{0.5,0.25,0.1\}\text{ mm}$ (Niederer benchmark). For cardiac electromechanics, load `multiphysics-coupling-inverse-uq.md`.

## 4. Gene Regulatory Networks & Low-Copy Stochasticity

- **QSSA Failure Trap**: Standard Michaelis-Menten QSSA requires $[E]_T\ll [S]_0+K_M$, which breaks in vivo whenever $[E]_T\sim [S]_0$ -> use **Total QSSA (tQSSA)** or full mass-action kinetics!
- **Copy-Number Regime Split ($N_{\text{copy}}$)**:
  - **$N\lesssim 100$** (TFs, mRNA bursts, promoter switching, extinction): Deterministic ODEs fail qualitatively -> exact **Gillespie Direct / Next Reaction SSA** (zero $\Delta t$ error) or **Extrande** (time-varying propensities).
  - **$10^2\lesssim N\lesssim 10^4$**: **Adaptive Tau-Leaping** with **critical-reaction SSA fallback** (forbids negative counts) or **Chemical Langevin (CLE) / Fokker-Planck PDE**.
  - **Itô vs Stratonovich Trap**: Multiplicative noise $\sigma(X)\,dW$ differs by spurious drift $\frac{1}{2}\sigma(X)\sigma'(X)$ between conventions (can flip bistability!). Declare calculus convention explicitly; use **Milstein / SRK** (**Diffrax `VirtualBrownianTree` + `ShARK`/`SPaRK`**) for strong order $1.0$ (not Euler-Maruyama, strong order $0.5$).

## 5. Epidemiology, Ecology & Complex Networks / ABMs

- **Compartmental Traps**: Compute multi-group $R_0=\rho(\mathbf{F}\mathbf{V}^{-1})$ via **Next-Generation Matrix**. **Exponential Dwell-Time Trap**: A single ODE compartment forces memoryless exponential recovery ($\text{CV}=1$) -> use **$k$-stage Erlang chains** ($\text{CV}=1/\sqrt{k}$) or renewal equations for realistic peaked incubation/infectious periods.
- **Ecology**: Classic Lotka-Volterra is **structurally unstable** (neutral center destroyed by numerical drift) -> **Rosenzweig-MacArthur** (Holling II/III) + Hopf bifurcation audit.
- **Networks & ABMs**: Degree heterogeneity scales threshold via $\langle k^2\rangle/\langle k\rangle$. **Ban synchronous global ABM updates** (spurious 2-cycles) -> random asynchronous or event-driven Gillespie updates. **Never conclude from 1 seed**: run Monte Carlo ensembles ($N_{\text{runs}}\ge 30\text{--}500$) with bootstrap or Sokal $\tau_{\text{int}}$ CIs (`vv_audit.py` `stochastic`).

## 6. 2026 Solver Stack & Exact Degenerate V&V Benchmarks

| Domain | 2025-2026 Stack | Analytical / Literature V&V Gate |
| :--- | :--- | :--- |
| Soft Tissue / Growth | `dolfinx 0.12`, FEBio, Warp 1.x / Newton | Uniaxial/biaxial Neo-Hookean & HGO; $J=1$; zero compressed fiber stress |
| Reaction-Diffusion | `dolfinx 0.12`, Dedalus, JAX/Diffrax (IMEX) | Fisher-KPP $c=2\sqrt{Dr}$; Turing $\lambda(k)$; positivity $u,v\ge 0$ |
| Electrophysiology | openCARP, `dolfinx 0.12`, Chaste, NEURON | HH threshold/refractory; Niederer 3D slab $CV$ ($\pm 2\%$) |
| Stochastic / GRN / SDE | Diffrax (SDE), Catalyst.jl, GillesPy2, Tellurium | Birth-death CME exact Poisson $P(n)$; KS/moment parity; $\sum P=1$ |
| Epidemiology / ABM | Diffrax, Mesa, Agents.jl, EMOD | Kermack-McKendrick $R_\infty=1-S_0 e^{-R_0 R_\infty}$; $S+E+I+R=N$ |
