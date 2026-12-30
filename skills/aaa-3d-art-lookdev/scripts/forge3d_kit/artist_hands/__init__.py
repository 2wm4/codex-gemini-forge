"""
artist_hands — Semantic Human-Artist Modeling, Sculpting, Grooming & Mihoyo/Kuro Lookdev Kit
for Blender 5.3+ (100% compatible with both --background checkpoint CLI and live blender_blender MCP).

Zero closed-source 3D APIs. Zero hardcoded coordinate-math cloth lofts.
Every freeform garment & hair asset is constructed via real studio artist workflows:
  1. landmarks.py     : Canonical studio basemesh + A-pose + 24-point BVH LandmarkDB + Ref Silhouette Extractor
  2. garment_craft.py : Surface Mask-Extract (bisect + fair + shrinkwrap + solidify) & 2D Sewing Pattern + Cloth Solver
  3. sculpt_deform.py : Geodesic-isolated 3D Sculpt Brush Kernels (Grab/Crease/Inflate/Taubin/HPolish) + Lattice FFD + Trim Bind
  4. hair_groom.py    : 3-Tier Curve-Profile Stylized Hair Grooming (Crescent/Diamond/Flat-W/Wisp) + 3-Strand Braids
  5. lookdev_npr.py   : True 16-bit Face SDF Shadow Map + 4-Ch LightMap Baker + 2D Multi-Row Ramp + Head-Local Angel Ring + GN_AnimeOutline
  6. diagnostics.py   : Standardized 2x2 Clay / Silhouette-Diff / Wireframe / 360-Sun-Angle Contact Sheet Harness
  7. audit.py         : 6-Invariant Anti-Formula-Regression & Frame-Hash Verification Auditor
"""

__version__ = "1.0.0"
