tools/build.py regenerates every SVG in ../assets (hero, projects header, process, toolbox, pills, cover frames).

Run:  BK_INPUTS=/path/to/inputs python tools/build.py
Needs: python 3, fonttools, uharfbuzz, pillow.

The inputs folder (not stored here, about 0.5 MB) must contain:
  pj500.ttf, pj600.ttf   Plus Jakarta Sans static instances at wght 500 and 600.
                         Source: github.com/google/fonts/ofl/plusjakartasans, "PlusJakartaSans[wght].ttf",
                         instanced with fontTools.varLib.instancer.instantiateVariableFont(font, {"wght": 500|600}).
  cav600.ttf             Caveat at wght 600, same method, from github.com/google/fonts/ofl/caveat.
  figma.svg nextdotjs.svg typescript.svg react.svg webgl.svg sanity.svg vercel.svg claude.svg
                         Simple Icons v13: https://cdn.jsdelivr.net/npm/simple-icons@13/icons/<slug>.svg
  bk-mark.png            BK mark (white, transparent), from the elemental-reveal or portfolio repo (assets/brand/bk-mark.png).
Also needs assets/covers/cover-<name>.jpg (the project og:images, already in the repo) for the card frames.
Text in the SVGs is converted to paths, so fonts are only needed to regenerate.
