# Footwear TechPack Generator - Write-Up

**Candidate:** Saketh Sreeram  
**Date:** 24 May 2026  
**Capabilities covered:** multi-view rendering, geometry measurements, color extraction, technical drawings, and LLM manufacturing notes

## Short Story

I started this project thinking the main challenge would be generating a TechPack from a footwear GLB. After a few runs, I realized the harder problem was deciding what the system could honestly claim from a 3D model. A GLB gives useful signals like shape, texture, UVs, and material hints, but it does not directly give factory-ready specs.

I first built a rough end-to-end pipeline: load the GLB, estimate dimensions, extract colors, generate PDFs, and pass the structured data into an LLM for manufacturing notes. It worked as a first draft, but the output exposed the real issues. Some measurements were too raw, the renders were missing, and the LLM could sound confident even when the source data did not support it. From there, my work became a loop: generate the PDF, find what felt weak or unbelievable, then fix the data or logic behind that page.

The LLM part also changed as I tested. I initially tried to keep everything free using Groq, but token-limit issues started blocking the manufacturing spec generation once the prompts became more detailed. I am now moving to OpenRouter and testing `deepseek/deepseek-v4-flash` after purchasing $5 in credit, which came to $5.85 with taxes.

This was also my first time working this deeply with 3D models and GLB files, and I genuinely enjoyed it. I did not do it only as a job task; the problem itself was interesting, and I liked that the assessment was a real product-style challenge instead of just common interview questions.

## Main Challenges

- Avoiding overclaiming was the biggest challenge. The model can give shape and texture information, but not true factory details like adhesive type, thread size, stitch construction, outsole compound, or final Pantone standard.
- Measurement trust was difficult. Raw bounding boxes were too sensitive to outlier vertices, so I moved to percentile bounds, confidence labels, sanity checks, and manual verification notes.
- Rendering needed to be practical. I used Playwright and `<model-viewer>` because it was lightweight, but it still depends on headless Chromium and viewer loading.
- Color extraction was only approximate. Texture shadows, UV quality, a small Pantone set, and single-material assumptions can affect the result.
- The LLM was useful but risky. It can write convincing manufacturing language, so I tightened the prompts to use "manual verification required" instead of inventing missing details.
- Token limits became a real blocker. I tried to keep the project free with Groq, but the larger grounded prompts pushed me toward OpenRouter with `deepseek/deepseek-v4-flash`.

## Assumptions

- The input GLB is clean and represents a conventional athletic shoe.
- The longest model axis represents shoe length.
- The user provides the correct reference length for scaling.
- UV texture sampling is good enough for approximate color extraction.
- One main texture/material source is enough for the current sample.
- The factory reader treats the generated TechPack as a first draft, not a final production spec.
- Physical verification is still required for materials, bonding, stitching, compounds, and final colors.

## What I Would Improve

- Improve component segmentation beyond spatial heuristics so unusual footwear shapes are handled better.
- Add full multi-mesh and multi-material support for more accurate BOM and color extraction.
- Expand the Pantone dataset instead of using a small reference set.
- Bundle `model-viewer` locally and add screenshot validation for the render stage.
- Test the pipeline on multiple GLBs and document where it works, where it fails, and where manual review is required.
- Improve the LLM flow with OpenRouter so larger grounded prompts can run without token-limit issues.

The core lesson was that generating a TechPack is not just about automation. It is about being clear on the boundary between extracted fact, reasonable inference, and manual verification.
