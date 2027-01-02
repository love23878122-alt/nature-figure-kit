# Agent instructions (`sci-figure-kit`)

Read `SKILL.md` first — it has the concise CLI commands and workflow rules. Full spec: `docs/FIGURE_STYLE_SPEC.md`; palette & composite details: `USAGE.md`.

- **Setup:** `pip install -r requirements.txt` (Arial Bold must be installed for Matplotlib).
- **Primary entry points for new data:**
  - `make_template.py` — 6 reusable templates (`xy_plot` incl. category-X line charts, `dual_y`, `mapping_2d`, `mapping_3d`, `box_plot`, `bar_plot`) + 10 PSC/PD presets, `--inspect`, `--marker-style sphere`, `--colors`, `--palette`, `--xlim`/`--ylim`/`--y2lim`/`--clim`, `--legend-labels`.
  - `make_dashboard.py` + `dashboard_ui.html` — standalone `--app` GUI window with 37 palettes, one-click render, and live right-panel progress tracking.
- **Core rules (non-negotiable):**
  - Input data directories are read-only; never smooth, fit, re-normalize, or drop observations.
  - Keep layers separate: `plot_figures.py` (science) / `paper_style.py` + `paper.mplstyle` (style & export) / `figure_config.py` (overrides).
  - Never shrink text (`12 pt` axis/cbar labels, `10 pt` ticks/legends/annotations, `14 pt` composite `(a)` labels). Fix fit issues with margins, canvas height, or tick density.
  - Widths are `89 mm` or `183 mm` (`--double-column`); export RGB LZW TIFF (`>= 600 dpi`, sRGB ICC).
  - Never commit secrets, generated outputs (`demo_out/`, `out*/`), or local `figure_configs/`.
- **Verification:** Run `python demo/test_templates.py` for template changes, and `bash demo/run_demo.sh` (or `text_fit.py` + `verify_figures.py`) for core changes. Report only measured PASS/FAIL results.
