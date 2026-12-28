# 2D Visual Art, Illustration, UI Assets & Stylized/Anime 3D NPR Reference

Load this pack when creating or auditing 2D art (concept art, illustration, key art, game UI/icons, sprites/pixel art, SVG/vector graphics, Live2D/Spine layered rigs) OR 3D stylized/anime non-photorealistic rendering (NPR / Cel-shading).

## 1. Universal 2D Art & Visual Design Laws (Value -> Silhouette -> Color -> Detail)
Never render details onto a weak composition. Build and verify in strict order:
1. **Silhouette & Value Readability First (Grayscale Check)**:
   - Convert work-in-progress to grayscale: the main subject MUST read unmistakably from its silhouette and **3-value grouping** (Light / Midtone / Shadow) at thumbnail size (`150 px` wide).
   - Separate foreground, midground, and background by **atmospheric perspective** (contrast compresses and hues shift subtly toward sky/ambient color with distance).
2. **Color Harmony & Temperature Contrast**:
   - Follow **60-30-10** dominance (60% restful neutral/ambient, 30% supporting secondary, 10% focal accent)—avoid competing 100%-saturated rainbow clutter.
   - Pair opposing light/shadow temperatures (**Warm Key -> Cool Shadow** or **Cool Key -> Warm Bounce**); NEVER shade by simply dragging brightness straight toward black/muddy gray! Shift shadow hue slightly toward cool blue/violet (or warm crimson/orange at skin SSS terminator).
3. **Edge Control & Line-Weight Hierarchy**:
   - Mix **Hard Edges** (focal points, cast shadows on contact, outer silhouettes), **Soft Edges** (turning cylindrical forms, distant atmosphere), and **Lost Edges** (shadow merging softly into shadow) to guide the viewer's eye.
   - For lineart: heavier weight on outer contours, overlap intersections, and shadow undersides; lighter/broken lines on lit planes and interior fabric/hair details; tint lineart dark-harmonized (deep sepia/indigo/burgundy) rather than harsh `#000000` unless graphic-novel ink style demands pure black.

## 2. Production Hygiene by 2D Asset Type
- **Game UI / Icons / Vector (SVG/PNG)**:
  - Align strokes and bounds cleanly to pixel grid (avoid blurry half-pixel anti-aliasing); verify legibility at smallest target runtime size (`16×16` / `32×32` / `64×64` px) and high-DPI (`@2x`/`@3x`); enforce WCAG contrast (`>= 4.5:1` for text, `>= 3:1` for interactive controls) and safe margins for 9-slice scaling.
- **2D Animation / Spine / Live2D Layered Art**:
  - Separate non-destructive layers with clean overpainted joint overlap (upper arm, forearm, hand, front/back hair locks, eyelids, sclera, iris, mouth shapes) so bones/meshes deform without white seam gaps.
- **Pixel Art**:
  - Strict consistent pixel resolution (zero mixels / mixed pixel sizes); eliminate jagged line staircases ("jaggies"), avoid excessive dithering noise, use selective outline shading ("sel-out") and hue-shifted palettes.
- **Export & Color Profile Discipline**:
  - Screen/game/web deliverables: `sRGB` color profile, clean premultiplied vs straight alpha (zero white/black halo fringing on transparent edges!). Print deliverables: `300 DPI`, bleed margin (`3–5 mm`), `CMYK` gamut check.

## 3. 3D Stylized & Anime / NPR Rendering Protocol (Blender / UE5 / Unity / Three.js)
Real-world anime games (Genshin / Honkai / Guilty Gear) break standard PBR intentionally—follow proven NPR techniques instead of slapping a raw Toon BSDF on a realistic mesh:
1. **Custom Face Normals / SDF Face Shadow Maps (Critical!)**:
   - Raw 3D face geometry casts ugly polygon shadows across the nose bridge and cheeks under side lighting. Either transfer smooth spherical/ellipsoidal normals onto the face mesh (Blender `Data Transfer` modifier) or author a **2D Signed Distance Field (SDF) Face Shadow Threshold Map** driven by `dot(light_xy, face_forward_xy)` for crisp, clean anime cheek/nose shadows at every light angle.
2. **Cel-Shading Ramp & Terminator Tint**:
   - Evaluate `NdotL` through a 2–3 band stepped ramp (softened `0.02–0.06` at skin/cloth terminators), blending a **hue-shifted shadow tint** (warm peach/rose terminator on skin -> cool lavender/indigo core shadow) rather than multiplying by gray.
3. **Clean Outlines (Inverted Hull / Screen-Space)**:
   - Use Backface-Culled Inverted Hull extruded along **smoothed averaged normals** (stored in vertex color/tangent to stop split hard edges from detaching!), modulated by vertex-color thickness mask (`0.0` on nostrils/lips/inner eyelids, `0.5–1.0` on outer silhouette) and distance-clamped width so outlines don't bloat when zoomed out.
4. **Stylized Hair & Eyes**:
   - **Hair Angel-Ring**: Anisotropic Kajiya-Kay / tangent-shifted dual specular band following hair UV `V` flow, masked by a crisp stylized ribbon texture.
   - **Eyes**: Slight recessed cornea/iris parallax or flat painted highlight layers decoupled from ugly cast shadows (`cast_shadow = False` on lashes/bangs over eyes or selective shadow mask) so anime eyes stay luminous.
5. **Stylized Texture Craft**: Paint subtle top-to-bottom ambient-occlusion gradient, soft form lighting, and clean value grouping directly into albedo; keep specular/roughness simplified so geometry never fights the stylized silhouette.
