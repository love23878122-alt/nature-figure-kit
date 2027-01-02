"""Standalone desktop-app-style plotting dashboard for sci-figure-kit.

Launches a local GUI window (Edge --app mode on Windows, fallback to browser)
with live right-panel progress tracking and one-click "送出並出圖" rendering.

Usage:
    python make_dashboard.py [--input DATA_FILE] [--out-dir OUT] [--port 8765] [--no-open]
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import make_template as mt  # noqa: E402
import palettes  # noqa: E402
import paper_style as ps  # noqa: E402
import sample_colors as sc  # noqa: E402
import verify_core as vc  # noqa: E402

UI_HTML_PATH = HERE / "dashboard_ui.html"
COLORMAPS = ["viridis", "plasma", "inferno", "magma", "cividis", "RdBu_r", "coolwarm", "Spectral_r", "turbo"]

_RENDER_LOCK = threading.Lock()
_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}


def _load_all_palettes() -> list[dict[str, Any]]:
    return [{"id": pid, "hex": palettes.get_palette(pid)} for pid in palettes.list_palettes()]


def inspect_file(path: Path, sheet: str | int = 0) -> dict[str, Any]:
    """Inspect .csv/.txt/.xlsx and return columns, min/max ranges, grid info, and suggestions."""
    info = mt.inspect_input(path, sheet=sheet)
    info["path"] = str(path.resolve())
    info["ext"] = path.suffix.lower()
    sheets = ["Sheet1"]
    if path.suffix.lower() in (".xlsx", ".xls"):
        try:
            import pandas as pd
            xl = pd.ExcelFile(path)
            sheets = [str(s) for s in xl.sheet_names]
        except Exception:
            pass
    info["sheets"] = sheets
    info["active_sheet"] = sheet
    return info


def build_init_data(input_path: Path | None, sheet: str | int = 0) -> dict[str, Any]:
    file_info = inspect_file(input_path, sheet=sheet) if input_path and input_path.exists() else None
    return {
        "version": 2,
        "file": file_info,
        "presets": mt.PRESETS,
        "palettes": _load_all_palettes(),
        "colormaps": COLORMAPS,
        "default_colors": list(mt.DEFAULT_SPEC_COLORS),
        "spec_locked": {
            "single_column_mm": ps.SINGLE_COLUMN_MM,
            "double_column_mm": ps.DOUBLE_COLUMN_MM,
            "dpi": 600,
            "font": "Arial Bold",
            "label_pt": ps.AXIS_LABEL_PT,
            "tick_legend_pt": ps.TICK_PT,
            "data_lw_pt": ps.DATA_LINE_PT,
            "spine_lw_pt": ps.SPINE_PT,
        },
    }


def _update_job(job_id: str, step: int, pct: int, message: str, **extra: Any) -> None:
    ts = dt.datetime.now().strftime("%H:%M:%S")
    with _JOBS_LOCK:
        job = _JOBS[job_id]
        job["step"] = step
        job["pct"] = pct
        job["message"] = message
        job["logs"].append(f"[{ts}] {message}")
        job.update(extra)


def _run_render_job(job_id: str, payload: dict[str, Any], out_dir: Path, font: ps.FontInfo) -> None:
    try:
        _update_job(job_id, 1, 15, "步驟 1/5：讀取並驗證原始數據...")
        input_str = payload.get("input")
        if not input_str:
            raise ValueError("請先選擇或匯入數據檔")
        input_path = Path(input_str)
        if not input_path.exists():
            raise FileNotFoundError(f"找不到數據檔：{input_path}")

        out_name = (payload.get("out") or f"{input_path.stem}.tiff").strip()
        out_tiff = Path(out_name) if Path(out_name).is_absolute() else (out_dir / out_name)
        if out_tiff.suffix.lower() not in (".tif", ".tiff"):
            out_tiff = out_tiff.with_suffix(".tiff")
        out_tiff.parent.mkdir(parents=True, exist_ok=True)

        cfg: dict[str, Any] = {"input": str(input_path)}
        for k in ("template", "preset", "mode", "marker_style", "style3d", "format", "sheet",
                  "xcol", "ycols", "y2cols", "yerr_cols", "xlabel", "ylabel", "y2label",
                  "zlabel", "cbar_label", "xscale", "yscale", "y2scale", "cmap", "origin",
                  "colors", "legend_labels", "bar_stat", "group_col"):
            v = payload.get(k)
            if v not in (None, "", []):
                cfg[k] = v
        for k in ("xlim", "ylim", "y2lim", "clim", "view"):
            v = payload.get(k)
            if v not in (None, "", []):
                cfg[k] = v
        for k in ("hline", "vline", "height_mm", "marker_size"):
            v = payload.get(k)
            if v not in (None, ""):
                cfg[k] = float(v)
        if payload.get("markevery") not in (None, "", 0, "0"):
            cfg["markevery"] = int(payload["markevery"])
        for k in ("invert_x", "invert_y", "show_legend", "stacked", "hide_points", "show_mean", "category_x"):
            if payload.get(k):
                cfg[k] = True

        palette_name = payload.get("palette") or None
        if palette_name:
            palette_name = palettes.validate_name(palette_name)

        default_sc = HERE / "figure_configs" / "sample_colors.json"
        sample_map = sc.load_map(default_sc) if default_sc.exists() else None

        width_mm = ps.DOUBLE_COLUMN_MM if payload.get("double_column") else ps.SINGLE_COLUMN_MM
        dpi = max(600, int(payload.get("dpi") or 600))

        _update_job(job_id, 2, 40, "步驟 2/5：套用 Nature 規範字型、線寬與配色...")
        time.sleep(0.08)

        _update_job(job_id, 3, 65, f"步驟 3/5：正在繪製 {dpi} dpi RGB LZW TIFF...")
        with _RENDER_LOCK:
            record = mt.render_one(cfg, out_tiff, font, width_mm, dpi, ps.DEFAULT_CLEARANCE_MM,
                                   palette_name, sample_map)

        _update_job(job_id, 4, 85, "步驟 4/5：執行 QA 規範檢查（字型 / 線寬 / 不重疊）...")
        qa_problems: list[str] = []
        if record.get("kind") != "3d":
            fs = vc.font_and_strokes(record, out_tiff.stem)
            qa_problems = fs.get("problems", [])

        with Image.open(out_tiff) as im:
            w_px, h_px = im.size
            prev = im.convert("RGB").resize((max(1, round(w_px / 3)), max(1, round(h_px / 3))), Image.LANCZOS)
            buf = io.BytesIO()
            prev.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        qa_msg = "QA 0 問題" if not qa_problems else f"QA 提醒: {'; '.join(qa_problems)}"
        _update_job(
            job_id, 5, 100, f"步驟 5/5：出圖完成！({w_px}x{h_px} px @ {record['dpi']:g} dpi，{qa_msg})",
            status="done",
            ok=True,
            tiff_path=str(out_tiff),
            canvas_mm=record.get("canvas_mm"),
            dpi=record.get("dpi"),
            width_px=w_px,
            height_px=h_px,
            qa_problems=qa_problems,
            preview_data_url=f"data:image/png;base64,{b64}",
        )
    except Exception as exc:
        _update_job(job_id, 0, 100, f"出圖失敗：{exc}", status="error", ok=False, error=str(exc))


def _pad_panels_uniform(panels: list[str], work_dir: Path) -> list[str]:
    """Pad raster panels (TIFF/PNG) with pure white to a uniform aspect ratio without stretching."""
    work_dir.mkdir(parents=True, exist_ok=True)
    infos = []
    max_aspect = 0.0
    for p in panels:
        base = Path(p.split("#", 1)[0])
        if base.suffix.lower() in (".tif", ".tiff", ".png"):
            with Image.open(base) as im:
                w, h = im.size
                dpi = im.info.get("dpi", (600, 600))
                aspect = h / max(1, w)
                max_aspect = max(max_aspect, aspect)
                infos.append((base, w, h, dpi, True))
        else:
            infos.append((base, 0, 0, (600, 600), False))

    out_panels: list[str] = []
    for idx, (base, w, h, dpi, is_raster) in enumerate(infos):
        if not is_raster:
            out_panels.append(str(base))
            continue
        target_h = max(h, round(w * max_aspect))
        if target_h == h:
            out_panels.append(str(base))
            continue
        dst = work_dir / f"uniform_{idx}_{base.name}"
        with Image.open(base) as im:
            rgb = im.convert("RGB")
            canvas = Image.new("RGB", (w, target_h), (255, 255, 255))
            y_off = (target_h - h) // 2
            canvas.paste(rgb, (0, y_off))
            save_kw: dict[str, Any] = {"dpi": dpi}
            if dst.suffix.lower() in (".tif", ".tiff"):
                save_kw["compression"] = "tiff_lzw"
                if im.info.get("icc_profile"):
                    save_kw["icc_profile"] = im.info["icc_profile"]
            canvas.save(dst, **save_kw)
        ev_src = base.with_suffix(".evidence.json")
        if ev_src.exists():
            shutil.copy2(ev_src, dst.with_suffix(".evidence.json"))
        out_panels.append(str(dst))
    return out_panels


def _run_composite_job(job_id: str, payload: dict[str, Any], out_dir: Path) -> None:
    try:
        _update_job(job_id, 1, 15, "步驟 1/5：檢查要排版的圖片面板...")
        panels = [str(p).strip() for p in (payload.get("panels") or []) if str(p).strip()]
        if len(panels) < 2:
            raise ValueError("請至少加入 2 張圖片面板進行排版")
        for p in panels:
            base = p.split("#", 1)[0]
            if not Path(base).exists():
                raise FileNotFoundError(f"找不到圖片檔：{base}")

        if payload.get("uniform_size", True):
            panels = _pad_panels_uniform(panels, out_dir / "_uniform_panels")

        out_name = (payload.get("out") or "composite.tiff").strip()
        out_tiff = Path(out_name) if Path(out_name).is_absolute() else (out_dir / out_name)
        if out_tiff.suffix.lower() not in (".tif", ".tiff"):
            out_tiff = out_tiff.with_suffix(".tiff")
        out_tiff.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            sys.executable, str(HERE / "make_composite.py"),
            "--panels", *panels,
            "--out", str(out_tiff),
            "--layout", payload.get("layout") or "auto",
            "--label-format", payload.get("label_format") or "(a)",
            "--label-pt", str(payload.get("label_pt") or 14),
            "--gap-mm", str(payload.get("gap_mm") or 3),
            "--artwork-scale", payload.get("artwork_scale") or "fit",
            "--no-config",
        ]
        if payload.get("double_column"):
            cmd.append("--double-column")
        if (payload.get("layout") or "auto") == "auto":
            cmd.append("--force")
        if payload.get("cols") not in (None, "", 0, "0"):
            cmd.extend(["--cols", str(int(payload["cols"]))])
        for sp in (payload.get("spans") or []):
            if str(sp).strip():
                cmd.extend(["--span", str(sp).strip()])

        _update_job(job_id, 2, 40, f"步驟 2/5：規劃 {len(panels)} 格版面與 {payload.get('label_format') or '(a)'} 標籤...")
        _update_job(job_id, 3, 65, "步驟 3/5：正在組合排版並渲染 600 dpi RGB LZW TIFF...")
        with _RENDER_LOCK:
            res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            err_detail = (res.stderr or res.stdout or f"exit {res.returncode}").strip()
            raise RuntimeError(err_detail[-600:])

        _update_job(job_id, 4, 85, "步驟 4/5：檢查對齊間距與文字不重疊...")
        with Image.open(out_tiff) as im:
            w_px, h_px = im.size
            dpi_val = float((im.info.get("dpi") or (600, 600))[0])
            scale = min(1.0, 900.0 / max(w_px, h_px))
            prev = im.convert("RGB").resize((max(1, round(w_px * scale)), max(1, round(h_px * scale))), Image.LANCZOS)
            buf = io.BytesIO()
            prev.save(buf, format="PNG")
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        _update_job(
            job_id, 5, 100, f"步驟 5/5：排圖完成！({w_px}x{h_px} px @ {dpi_val:g} dpi，{len(panels)} panels)",
            status="done",
            ok=True,
            tiff_path=str(out_tiff),
            dpi=dpi_val,
            width_px=w_px,
            height_px=h_px,
            preview_data_url=f"data:image/png;base64,{b64}",
        )
    except Exception as exc:
        _update_job(job_id, 0, 100, f"排圖失敗：{exc}", status="error", ok=False, error=str(exc))


def make_handler(default_input: Path | None, default_sheet: str | int,
                 out_dir: Path, upload_dir: Path, font: ps.FontInfo):
    class DashboardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, code: int, obj: dict[str, Any]) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            n = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(n) if n > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/health":
                self._send_json(200, {"ok": True})
                return
            if parsed.path == "/job":
                qs = urllib.parse.parse_qs(parsed.query)
                jid = (qs.get("id") or [""])[0]
                with _JOBS_LOCK:
                    job = _JOBS.get(jid)
                if not job:
                    self._send_json(404, {"ok": False, "error": "job not found"})
                    return
                self._send_json(200, dict(job))
                return
            if parsed.path == "/":
                html = UI_HTML_PATH.read_text(encoding="utf-8")
                init_json = json.dumps(build_init_data(default_input, default_sheet), ensure_ascii=False)
                page = html.replace("/*__INIT_DATA__*/null", init_json, 1).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(page)))
                self.end_headers()
                self.wfile.write(page)
                return
            self.send_error(404)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/inspect":
                try:
                    payload = self._read_json()
                    sheet = payload.get("sheet", 0)
                    if payload.get("content_base64"):
                        upload_dir.mkdir(parents=True, exist_ok=True)
                        fname = Path(payload.get("filename") or "uploaded.csv").name
                        dst = upload_dir / fname
                        dst.write_bytes(base64.b64decode(payload["content_base64"]))
                        p = dst
                    else:
                        p = Path(payload["path"])
                    self._send_json(200, {"ok": True, "file": inspect_file(p, sheet=sheet)})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if parsed.path == "/upload_panel":
                try:
                    payload = self._read_json()
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    fname = Path(payload.get("filename") or "panel.tiff").name
                    dst = upload_dir / fname
                    dst.write_bytes(base64.b64decode(payload["content_base64"]))
                    self._send_json(200, {"ok": True, "path": str(dst.resolve())})
                except Exception as exc:
                    self._send_json(400, {"ok": False, "error": str(exc)})
                return

            if parsed.path == "/render_async":
                payload = self._read_json()
                jid = uuid.uuid4().hex[:10]
                with _JOBS_LOCK:
                    _JOBS[jid] = {
                        "id": jid, "status": "running", "step": 1, "pct": 5,
                        "message": "已收到送出請求，準備開始...", "logs": [],
                    }
                if payload.get("job_type") == "composite":
                    th = threading.Thread(target=_run_composite_job, args=(jid, payload, out_dir), daemon=True)
                else:
                    th = threading.Thread(target=_run_render_job, args=(jid, payload, out_dir, font), daemon=True)
                th.start()
                self._send_json(200, {"ok": True, "job_id": jid})
                return

            self.send_error(404)

    return DashboardHandler


def _launch_app_window(url: str) -> None:
    """Open URL as a standalone desktop-app window (Edge --app) or fallback to browser."""
    if sys.platform == "win32":
        candidates = [
            shutil.which("msedge"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            shutil.which("chrome"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        ]
        for exe in candidates:
            if exe and Path(exe).exists():
                subprocess.Popen([exe, f"--app={url}", "--window-size=1220,840"])
                return
    webbrowser.open(url)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, default=None, help="initial .csv/.txt/.xlsx file")
    ap.add_argument("--sheet", default=0)
    ap.add_argument("--out-dir", type=Path, default=HERE / "out")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--font", default="Arial")
    ap.add_argument("--font-substitute", default=None)
    args = ap.parse_args(argv)

    try:
        font = ps.resolve_font(args.font, args.font_substitute)
    except ps.FontError as exc:
        print(f"FONT RESOLUTION FAILED: {exc}", file=sys.stderr)
        return 3
    ps.apply_style(font)

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    upload_dir = out_dir / "_uploads"

    handler = make_handler(args.input, args.sheet, out_dir, upload_dir, font)
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    except OSError:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = srv.server_address[1]
    url = f"http://127.0.0.1:{port}/"
    print(f"DASHBOARD RUNNING: {url}", flush=True)
    if not args.no_open:
        threading.Timer(0.4, _launch_app_window, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
