---
name: sci-figure-kit
description: Render, compose, adjust and verify Nature-size publication figures (89/183 mm RGB LZW TIFF, sRGB ICC, Arial Bold 12/10/14 pt) from raw IR/XRD/TPC/PL data or reusable PSC/PD templates (xy_plot, dual_y, mapping_2d, mapping_3d). 中文：繪製、組合並驗證 Nature 尺寸論文圖表。
---

# sci-figure-kit

> **Token-saving & workflow rule for agents:**
> - **GUI App Dashboard (Flow A):** When the user wants an interactive window (no command copy-paste), launch `python make_dashboard.py --input FILE` (opens a standalone desktop-app window with single-plot + multi-panel `(a)(b)(c)(d)` composite tabs, 37 palettes, `sphere` markers, one-click submit, and live right-panel progress tracking). If they already specify options in chat, run `make_template.py` directly.
> - Use the CLI commands below directly. Do **not** read `plot_figures.py`, `paper_style.py`, `USAGE.md`, or `docs/FIGURE_STYLE_SPEC.md` unless modifying core styling or debugging a failure. Never alter/smooth/fit raw input data.

## 1. Reusable Templates (`make_template.py`) — Recommended for new data

Accepts `.csv` / `.txt` / `.xlsx` (no 6-file manifest needed). Outputs Nature-compliant TIFF + `.evidence.json` sidecar.

- **Templates (`--template`):**
  - `xy_plot` (`--mode line|scatter|line_marker|errorbar`, `--marker-style auto|circle|sphere`, `--markevery N`, `--yerr-cols`, `--hline`/`--vline`)
  - `dual_y` (left + right Y axes)
  - `mapping_2d` (`--format auto|matrix|xyz`, `--origin lower|upper`)
  - `mapping_3d` (`--style3d surface|waterfall`, `--view elev,azim`)
  - `box_plot` (one box per group: median, IQR, 1.5 IQR whiskers + raw points; wide table = one column per group, or long table with `--group-col G --ycols V`; `--show-mean`, `--hide-points`)
  - `bar_plot` (first column = categories, other columns = series -> grouped bars, `--yerr-cols`, `--stacked`; or `--bar-stat mean_sd|mean_sem` = bar of each replicate column + error bar + raw points)
  - Line chart over text categories: `xy_plot` auto-detects a text X column (or `--category-x`) -> equal spacing, names as ticks; labels never shrink (flat -> 2 lines -> wrapped -> vertical)
- **PSC / PD Presets (`--preset`):**
  `jv`, `iv_dark_light`, `it_on_off`, `light_intensity`, `stability`, `eqe_jsc`, `pd_resp_dstar`, `uvvis_pl`, `pce_box`, `pce_bar`

```sh
python make_template.py --inspect data.csv
python make_template.py --preset jv --input jv.csv --out out/jv.tiff
python make_template.py --template xy_plot --mode line_marker --input data.csv --out out/fig.tiff --colors "#2166AC,#B35806" --legend-labels "Control,Target" --xlim 0,1.2 --ylim -2,26
python make_template.py --preset eqe_jsc --input eqe.csv --out out/eqe.tiff --xlim 300,850 --ylim 0,100 --y2lim 0,26
python make_template.py --template mapping_2d --input map.csv --out out/map.tiff --cbar-label "PLQY (%)" --clim 0,25 --cmap viridis
python make_template.py --template mapping_3d --style3d waterfall --input spectra.csv --out out/wf.tiff --ylabel "Time (s)"
python make_template.py --preset pce_box --input pce.csv --out out/pce_box.tiff --show-mean
python make_template.py --template box_plot --group-col Group --ycols "PCE (%)" --input pce_long.csv --out out/box.tiff
python make_template.py --preset pce_bar --input pce.csv --out out/pce_bar.tiff
python make_template.py --template bar_plot --input scan.csv --ycols Forward,Reverse --yerr-cols "Forward SD,Reverse SD" --out out/bar.tiff
python make_template.py --template xy_plot --mode line_marker --input additive.csv --out out/line.tiff
python make_template.py --spec figures_spec.json --out out_dir
```

### Fixed vs Flexible Options
- **Fixed (spec):** Canvas `89 mm` (or `183 mm` `--double-column`), `>=600 dpi` RGB LZW TIFF + sRGB ICC, `Arial Bold` (`12 pt` axis/cbar labels, `10 pt` ticks/legends, `14 pt` composite `(a)(b)`), strokes (`1.5 pt` data, `1.25 pt` spines, `1.0 pt` ticks), 4 spines visible (no top/right ticks).
- **Flexible (user-controllable):**
  - **Colors:** `--colors "#hex1,#hex2"`, `--palette NAME` (`python palettes.py` lists 37 palettes), `--cmap NAME`, `--sample-colors FILE`
  - **Ranges & Scales:** `--xlim min,max`, `--ylim min,max`, `--y2lim min,max`, `--clim min,max`, `--xscale/yscale/y2scale linear|log`, `--invert-x`, `--invert-y`
  - **Names, Labels & Layout:** `--out path/name.tiff`, `--xlabel`, `--ylabel`, `--y2label`, `--zlabel`, `--cbar-label`, `--legend-labels "A,B"`, `--show-legend`, `--xcol`, `--ycols`, `--y2cols`, `--sheet`, `--height-mm`, `--dpi`

## 2. Interactive Dashboard (`make_dashboard.py`) — Visual GUI & Live Preview

Launches a local web dashboard (`127.0.0.1`) or exports a standalone HTML file with auto-detected columns/ranges, all 37 palettes, PSC/PD presets, live CLI command generator, `spec.json` export, and one-click `POST /render` 600-dpi TIFF + PNG preview.

```sh
python make_dashboard.py --input demo/template_data/jv.csv
python make_dashboard.py --no-open --port 8765 --out-dir out/
python make_dashboard.py --input eqe.csv --out-html out/dashboard_eqe.html
```

## 3. House Figures (`make_figures.py` & `figmenu.py`)

```sh
python make_figures.py --data DATA --manifest MAN.json --out OUT [--double-column] [--only 01_IR,05_PL_image] [--palette NAME] [--no-config]
python figmenu.py --data DATA --manifest MAN.json [--config-dir DIR]
```

## 4. Multi-Panel Composites & QA (`make_composite.py`, `verify_figures.py`)

```sh
python make_composite.py --data DATA --manifest MAN.json --out fig.tiff --panels 01_IR a.tiff b.png --double-column --layout auto [--span a=row] [--shared-legend] [--artwork-scale native]
python text_fit.py --out OUT
python verify_figures.py --out OUT
python demo/test_templates.py
bash demo/run_demo.sh
```
