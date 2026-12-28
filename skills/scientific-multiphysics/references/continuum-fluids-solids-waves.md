# Continuum Mechanics, CFD, GFD, Fracture & Wave Propagation

Load for CFD/turbulence, compressible shocks, ocean/atmosphere GFD, multiphase flows, finite-strain hyperelasticity/plasticity, phase-field fracture, cloth tearing, or acoustic/elastic/seismic waves. Zero textbook derivations: strictly regime gates, fatal traps, structure-preserving discretizations, and exact V&V limits.

## 1. Pre-Code Regime & Smallest-Scale Audit

| Group | Formula | Regime Boundary & Smallest Resolved Scale |
| :--- | :--- | :--- |
| Knudsen $Kn$ | $\lambda_{\text{mfp}}/L$ | $<0.01$: NS; $0.01\text{--}0.1$: slip BCs; $>0.1$: DSMC / Boltzmann |
| Mach $Ma$ | $U/c_s$ | $<0.3$: incompressible/low-Mach; $0.3\text{--}0.8$: compressible; $>0.8$: conservative shocks |
| Reynolds $Re$ | $\rho UL/\mu$ | Kolmogorov $\eta=(\nu^3/\varepsilon)^{1/4}$; wall unit $y^+=u_\tau y/\nu$ |
| Rossby / Burger $Ro,Bu$ | $U/(fL),(L_d/L)^2$ | $Ro\ll 1$: geostrophic; $Ro\sim O(1)$: ageostrophic fronts; $L_d=NH/f$ |
| Froude $Fr$ | $U/\sqrt{gH}$ | $<1$: subcritical waves; $>1$: supercritical / hydraulic jump |
| Weber / Capillary $We,Ca$ | $\rho U^2L/\sigma,\mu U/\sigma$ | Low-$Ca$ flows suffer parasitic currents; $\ell_c=\sqrt{\sigma/(\rho g)}$ |
| Weissenberg / Deborah | $\lambda\dot{\gamma},\lambda/T$ | $Wi\gtrsim 1$: viscoelastic memory & High-Weissenberg Number Problem (HWNP) |

## 2. Fluid Mechanics, Turbulence & Compressible Shocks

- **Incompressible NS Traps**:
  - **Checkerboarding**: Collocated FVM mandates **Rhie-Chow interpolation** (SIMPLE/PISO/PIMPLE); structured FD prefers **MAC staggered grids**.
  - **FEM LBB Violation**: Never run unstabilized equal-order $P_1/P_1$. Use **Taylor-Hood ($P_2/P_1$)**, **MINI**, pointwise div-free **Scott-Vogelius**, or **PSPG/SUPG**.
  - **Projection Splitting**: Non-incremental Chorin adds $O(\Delta t)$ boundary-layer error -> use **rotational incremental pressure-correction** ($O(\Delta t^2)$) or monolithic saddle-point Newton.
- **Turbulence Fidelity Traps**:
  - **DNS**: Resolve $\Delta x\lesssim 2\eta$ ($N\sim Re_L^{9/4}$) via dealiased spectral (**2/3 or 3/2 rule**) or high-order DG/SEM. Never mistake numerical dissipation for Kolmogorov cascade.
  - **LES**: Resolve $\ge 80\%$ TKE; use **WALE** ($\nu_t\propto y^3$) or **Dynamic Smagorinsky** (plain Smagorinsky fails near walls). WRLES requires $\Delta y^+\lesssim 1,\Delta x^+\lesssim 40,\Delta z^+\lesssim 20$; coarser grids need **WMLES**.
  - **RANS**: **$k\text{-}\omega$ SST** (separation/adverse $\nabla p$) or Spalart-Allmaras (attached aero). Never claim vortex shedding from steady RANS -> URANS/DDES/LES.
- **Viscoelastic HWNP Trap**: At $Wi\gtrsim 1$ (Oldroyd-B/FENE-P), direct $\mathbf{C}$ loses SPD and explodes -> evolve **log-conformation $\boldsymbol{\Psi}=\ln\mathbf{C}$** ($\mathbf{C}=e^{\boldsymbol{\Psi}}\succ 0$) + DEVSS stabilization.
- **Compressible Shocks & Entropy Stability**: Solve strictly in **conservative form** $(\rho,\rho\mathbf{u},\rho E)$ for exact Rankine-Hugoniot speeds. Use **Tadmor entropy-conservative/entropy-stable (EC/ES) fluxes** (Chandrashekar/Ismail-Roe) or **HLLC/AUSM+/Roe+entropy fix** + **WENO5/TENO** + **SSP-RK3** + **Zhang-Shu positivity scaling** (never silent clipping!).

## 3. Geophysical Fluid Dynamics & Multiphase Interfaces

- **Hydrostatic Trap**: $\partial_z p=-\rho g$ needs $H/L\ll 1$ and $N^2/\omega^2\gg 1$; switch to non-hydrostatic Boussinesq/anelastic for deep convection or steep bathymetry.
- **GFD Grid & Balance**: **Arakawa C-grid** for $\Delta x<L_d$ (faithful gravity-wave dispersion); **well-balanced hydrostatic reconstruction** (Audusse) so SWE "lake at rest" ($\eta=h+b=\text{const},\mathbf{u}=\mathbf{0}$) holds to $10^{-14}$; **Arakawa 9-point Jacobian** for potential vorticity $q=(\zeta+f)/h$; **Gent-McWilliams** eddies if $\Delta x>L_d$; resolve Ekman layer $\delta_E=\sqrt{2\nu_t/|f|}$.
- **Multiphase Traps**: **VOF (PLIC)** conserves volume but needs **Height-Function curvature** + **balanced-force CSF** to kill low-$Ca$ parasitic currents; pair Level Set with VOF (**CLSVOF**) to stop mass loss; for **Cahn-Hilliard / Allen-Cahn**, verify $M\propto\epsilon^2$ sharp-interface convergence and discrete $d\mathcal{F}/dt\le 0$ via **convex splitting / SAV**.

## 4. Finite-Strain Solids, Plasticity, Fracture & Cloth Tearing

- **Polyconvex Hyperelasticity**: $\mathbf{F}=\mathbf{I}+\nabla_{\mathbf{X}}\mathbf{u},J=\det\mathbf{F}>0$. **Ban St. Venant-Kirchhoff in compression** (inverts/buckles past ~30%). Use **Neo-Hookean, Mooney-Rivlin, Ogden**, or **HGO** with singular $J\to 0^+$ barrier ($-\mu\ln J$).
- **Plasticity**: $J_2$/Drucker-Prager/Cam-Clay via **implicit radial return mapping** + **algorithmic consistent tangent $\mathbb{C}_{\text{alg}}$** (continuum tangent breaks quadratic Newton convergence!).
- **Locking & Elastodynamics**: Near-incompressibility ($\nu\to 0.5$) triggers $P_1/Q_1$ **volumetric locking** -> mixed $u\text{-}p$, **$F$-bar/$B$-bar**, or $P_2/Q_2$. Thin shells suffer shear/membrane locking -> **MITC / Kirchhoff-Love IGA**. Average-accel Newmark rings on impact and blows up in nonlinear finite strain -> use **Generalized-$\alpha$** ($\rho_\infty\in[0.5,0.8]$) or **Simo-Tarnow energy-momentum conserving** integration.
- **Phase-Field Fracture (AT1/AT2) & Cloth Tearing**:
  - Mandatory three guards: (1) **tension-compression split** (Miehe spectral or Amor vol-dev) so pure compression never cracks; (2) **irreversibility** ($\dot{d}\ge 0$) via history field $\mathcal{H}$; (3) **mesh $h\le\ell_0/2$** along crack (else toughness inflates as $G_c^{\text{eff}}=G_c(1+h/(2\ell_0))$).
  - **Cloth Tearing**: Separate warp/weft stretch, shear, and hinge bending; drive tears by mesh-independent $G_c$ (never singular $O(h^{-1/2})$ nodal stress!).

## 5. Acoustics, Elastodynamics & Seismic Waves

- **Dispersion & Pollution Trap**: Time-domain waves need $N_{\text{ppw}}=\lambda/h\ge 10\text{--}15$ for 2nd-order FD/FEM ($4\text{--}5$ for SEM $p=4\text{--}8$). Frequency-domain Helmholtz suffers **$O(k^3 h^2)$ phase pollution**, requiring $k^{3/2}h\lesssim\text{const}$ unless using high-$p$ FEM/DG.
- **Absorbing Boundaries**: Standard split PML blows up on grazing/evanescent/anisotropic elastic waves -> use **CFS-PML**. Model $Q$-factor attenuation via causal **Generalized Zener** memory variables.

## 6. 2026 Solver Stack & Exact Degenerate V&V Benchmarks

| Class | 2025-2026 Stack | Exact / Literature V&V Gate |
| :--- | :--- | :--- |
| Incompressible CFD | OpenFOAM, Nek5000/NekRS, `dolfinx 0.12`, JAX-CFD | Poiseuille/Couette; Ghia cavity ($Re=100,1000$); 3D Taylor-Green |
| Compressible Shocks | FVM/DG (C++/Warp 1.x/Taichi), SU2, PyFR | 1D Sod exact Riemann; Shu-Osher; Sedov blast |
| Ocean / Atm GFD | Oceananigans.jl, MITgcm, Veros, Firedrake | Lake-at-rest ($\|\mathbf{u}\|_\infty<10^{-14}$); Stommel gyre; Rossby dispersion |
| Solids/Fracture/MPM | `dolfinx 0.12` (SNES), Warp 1.x/**Newton** (MPM/VBD), MuJoCo Warp 4.2 | Cook's membrane; SENT/SENB fracture load-disp & $G_c$ convergence |
| Acoustics / Seismic | SPECFEM3D / Salvus, `dolfinx 0.12` (complex), Devito | Lamb Rayleigh wave; Garvin pulse; PML reflection $<-60\text{ dB}$ |
