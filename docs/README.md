# Egypt Relief Planning: interactive presentation

Open `presentation.html` in Chrome, Edge or Firefox. Keep the `assets/` folder beside it. The project website is in `index.html`.

## Controls
- → / Space / PageDown: reveal the next step on the slide; when all steps are shown, go to the next slide.
- ← / PageUp: undo the last step, or go back a slide.
- N: presenter notes (Egyptian Arabic). F: fullscreen. Swipe works on touch screens.
- Click tabs on slides 11, 13, 14 and 15 to switch the view.

## What is dynamic
- Step-by-step reveals: the two-stage diagram, objective terms, constraint lists and bullets.
- Bars grow when a slide opens (scenario coverage, warehouse stock, cost breakdown, baseline comparison).
- Results count up to their exact reported values (EGP 1,976.94M, 1,955,246.91 kits, 17.27%, EGP 2,031.47M).
- Cover network: open warehouses pulse and illustrative shipment dots move along links.
- Slide transitions use a soft scale and fade. Reduced-motion settings turn all of this off.

## Data honesty
- Every number comes from the content document and the report tables. Nothing was invented.
- The moving dots on the cover are illustrative. They do not represent the model's shipment allocation (x_wds), which is not in the supplied material.
- The Folium maps are still missing, so map-based slides are schematic and labelled that way.
- Monte Carlo charts are the original JPEGs. They are heuristic stress tests, not a second MILP optimum.

## Libraries
None. The deck is plain HTML, CSS and JavaScript. Google Fonts load when online; system fonts are used otherwise.