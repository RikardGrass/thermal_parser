"""
Thermal Parser GUI (tkinter + matplotlib).

Thin wrapper around the unchanged `thermal_parser` package:
  Thermal.parse()        -> preview
  _process_single_file() -> conversion (same as CLI / Thermal.process)

Run: start_gui.bat
"""

import glob
import multiprocessing as mp
import os
import queue
import sys
import threading
import traceback
from functools import partial

# Make the project importable even without installation
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import numpy as np  # noqa: E402

from thermal_parser.thermal import Thermal, _process_single_file  # noqa: E402

APP_TITLE = "Thermal Parser"
JPEG_PATTERNS = ("*.jpg", "*.jpeg", "*.JPG", "*.JPEG")
DTYPES = {"float32": np.float32, "int16": np.int16}


# --------------------------------------------------------------------------- #
# Processing (no GUI code, runs in a background thread)
# --------------------------------------------------------------------------- #
def collect_files(input_path):
    """JPEGs to process (same patterns as Thermal.process)."""
    if os.path.isfile(input_path):
        return [input_path]
    files = set()
    for pattern in JPEG_PATTERNS:
        files.update(glob.glob(os.path.join(input_path, pattern)))
    return sorted(files)


def default_output_dir(input_path):
    """Same default output folder as Thermal.process()."""
    if os.path.isfile(input_path):
        return os.path.dirname(input_path)
    return input_path.rstrip("\\/") + "_processed"


def run_batch(input_path, output_dir, output_format, dtype_name, num_workers, move_exif, events, stop_flag):
    """Process a file/folder; report progress via the `events` queue."""
    try:
        input_path = os.path.abspath(input_path)
        files = collect_files(input_path)
        if not files:
            events.put(("log", f"No JPEG files found in: {input_path}"))
            events.put(("done", 0, 0))
            return

        output_dir = output_dir or default_output_dir(input_path)
        os.makedirs(output_dir, exist_ok=True)

        thermal = Thermal(dtype=DTYPES[dtype_name])  # fails early if the SDK cannot be loaded
        events.put(("log", f"{len(files)} file(s) -> {output_dir}"))
        events.put(("start", len(files)))

        worker = partial(
            _process_single_file,
            output_dir=output_dir,
            output_format=output_format,
            move_exif=move_exif,
            thermal_dtype=DTYPES[dtype_name],
            exiftool_path=thermal._filepath_exiftool,
        )

        ok = 0
        if num_workers > 1 and len(files) > 1:
            with mp.Pool(num_workers) as pool:
                for i, (src, result) in enumerate(zip(files, pool.imap(worker, files)), 1):
                    ok += _report(events, i, src, result)
                    if stop_flag.is_set():
                        pool.terminate()
                        break
        else:
            for i, src in enumerate(files, 1):
                if stop_flag.is_set():
                    break
                ok += _report(events, i, src, worker(src))

        if stop_flag.is_set():
            events.put(("log", "Cancelled."))
        events.put(("done", ok, len(files)))
    except Exception as exc:  # noqa: BLE001
        events.put(("error", f"{exc}\n\n{traceback.format_exc()}"))


def _report(events, index, src, result):
    if result:
        events.put(("file_ok", index, src, result))
        return 1
    events.put(("file_fail", index, src))
    return 0


# --------------------------------------------------------------------------- #
# GUI
# --------------------------------------------------------------------------- #
def main():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    import matplotlib

    matplotlib.use("TkAgg")
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
    from matplotlib.figure import Figure

    class App(tk.Tk):
        def __init__(self):
            super().__init__()
            self.title(APP_TITLE)
            self.geometry("1200x760")
            self.minsize(950, 600)

            self.events = queue.Queue()
            self.stop_flag = threading.Event()
            self.worker_thread = None
            self.preview_data = None
            self.preview_thermal = None
            self.result_map = {}  # list entry -> source file

            self.var_input = tk.StringVar()
            self.var_output = tk.StringVar()
            self.var_format = tk.StringVar(value="tiff")
            self.var_dtype = tk.StringVar(value="float32")
            self.var_workers = tk.IntVar(value=max(1, min(4, (os.cpu_count() or 2) - 1)))
            self.var_exif = tk.BooleanVar(value=True)
            self.var_cmap = tk.StringVar(value="inferno")
            self.var_status = tk.StringVar(value="Ready.")

            self._build_ui()
            self.after(100, self._poll_events)

        # ---------- Layout ----------
        def _build_ui(self):
            pad = {"padx": 6, "pady": 4}
            paned = ttk.PanedWindow(self, orient=tk.HORIZONTAL)
            paned.pack(fill=tk.BOTH, expand=True)

            left = ttk.Frame(paned, padding=8)
            right = ttk.Frame(paned, padding=8)
            paned.add(left, weight=0)
            paned.add(right, weight=1)

            # Input
            box_in = ttk.LabelFrame(left, text="1. Input")
            box_in.pack(fill=tk.X, **pad)
            ttk.Entry(box_in, textvariable=self.var_input, width=48).grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
            ttk.Button(box_in, text="Select file ...", command=self._pick_file).grid(row=1, column=0, sticky="ew", **pad)
            ttk.Button(box_in, text="Select folder ...", command=self._pick_folder).grid(row=1, column=1, sticky="ew", **pad)
            box_in.columnconfigure((0, 1), weight=1)

            # Output
            box_out = ttk.LabelFrame(left, text="2. Output")
            box_out.pack(fill=tk.X, **pad)
            ttk.Entry(box_out, textvariable=self.var_output, width=48).grid(row=0, column=0, columnspan=2, sticky="ew", **pad)
            ttk.Button(box_out, text="Output folder ...", command=self._pick_output).grid(row=1, column=0, sticky="ew", **pad)
            ttk.Label(box_out, text="(empty = default)", foreground="gray").grid(row=1, column=1, sticky="w", **pad)

            ttk.Label(box_out, text="Format:").grid(row=2, column=0, sticky="w", **pad)
            fmt = ttk.Frame(box_out)
            fmt.grid(row=2, column=1, sticky="w")
            ttk.Radiobutton(fmt, text="TIFF", value="tiff", variable=self.var_format).pack(side=tk.LEFT)
            ttk.Radiobutton(fmt, text="NumPy (.npy)", value="npy", variable=self.var_format).pack(side=tk.LEFT, padx=8)

            ttk.Label(box_out, text="Data type:").grid(row=3, column=0, sticky="w", **pad)
            ttk.Combobox(box_out, textvariable=self.var_dtype, values=list(DTYPES), state="readonly", width=10).grid(
                row=3, column=1, sticky="w", **pad)

            ttk.Label(box_out, text="Workers:").grid(row=4, column=0, sticky="w", **pad)
            ttk.Spinbox(box_out, from_=1, to=max(1, os.cpu_count() or 1), textvariable=self.var_workers, width=6).grid(
                row=4, column=1, sticky="w", **pad)

            ttk.Checkbutton(box_out, text="Copy EXIF metadata", variable=self.var_exif).grid(
                row=5, column=0, columnspan=2, sticky="w", **pad)
            box_out.columnconfigure(1, weight=1)

            # Run
            box_run = ttk.LabelFrame(left, text="3. Process")
            box_run.pack(fill=tk.X, **pad)
            self.btn_start = ttk.Button(box_run, text="Start", command=self._start)
            self.btn_start.grid(row=0, column=0, sticky="ew", **pad)
            self.btn_stop = ttk.Button(box_run, text="Cancel", command=self._stop, state=tk.DISABLED)
            self.btn_stop.grid(row=0, column=1, sticky="ew", **pad)
            self.progress = ttk.Progressbar(box_run, mode="determinate")
            self.progress.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
            box_run.columnconfigure((0, 1), weight=1)

            # File list + log
            box_res = ttk.LabelFrame(left, text="Files (click = preview)")
            box_res.pack(fill=tk.BOTH, expand=True, **pad)
            self.listbox = tk.Listbox(box_res, height=8, activestyle="none")
            self.listbox.pack(fill=tk.BOTH, expand=True, side=tk.LEFT)
            sb = ttk.Scrollbar(box_res, command=self.listbox.yview)
            sb.pack(side=tk.RIGHT, fill=tk.Y)
            self.listbox.configure(yscrollcommand=sb.set)
            self.listbox.bind("<<ListboxSelect>>", self._on_select)

            box_log = ttk.LabelFrame(left, text="Log")
            box_log.pack(fill=tk.BOTH, expand=False, **pad)
            self.log = tk.Text(box_log, height=7, wrap="word", state=tk.DISABLED)
            self.log.pack(fill=tk.BOTH, expand=True)

            ttk.Label(left, textvariable=self.var_status, foreground="gray").pack(anchor="w", **pad)

            # Preview (right side)
            top = ttk.Frame(right)
            top.pack(fill=tk.X)
            ttk.Label(top, text="Colormap:").pack(side=tk.LEFT)
            cb = ttk.Combobox(top, textvariable=self.var_cmap, state="readonly", width=12,
                              values=["inferno", "magma", "plasma", "viridis", "jet", "gray"])
            cb.pack(side=tk.LEFT, padx=6)
            cb.bind("<<ComboboxSelected>>", lambda _e: self._draw_preview())
            self.lbl_stats = ttk.Label(top, text="")
            self.lbl_stats.pack(side=tk.LEFT, padx=12)
            self.lbl_pixel = ttk.Label(top, text="", font=("TkDefaultFont", 10, "bold"))
            self.lbl_pixel.pack(side=tk.RIGHT)

            self.fig = Figure(figsize=(7, 5), dpi=100)
            self.ax = self.fig.add_subplot(111)
            self.ax.set_axis_off()
            self.ax.text(0.5, 0.5, "Select a file to preview", ha="center", va="center",
                         transform=self.ax.transAxes, color="gray")
            self.cbar = None
            self.canvas = FigureCanvasTkAgg(self.fig, master=right)
            self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
            NavigationToolbar2Tk(self.canvas, right).update()
            self.canvas.mpl_connect("motion_notify_event", self._on_hover)

        # ---------- File selection ----------
        def _pick_file(self):
            path = filedialog.askopenfilename(
                title="Select thermal image",
                filetypes=[("JPEG", "*.jpg *.jpeg *.JPG *.JPEG"), ("All files", "*.*")])
            if path:
                self.var_input.set(os.path.normpath(path))
                self._fill_list([path])
                self._preview(path)

        def _pick_folder(self):
            path = filedialog.askdirectory(title="Select folder with thermal images")
            if path:
                self.var_input.set(os.path.normpath(path))
                files = collect_files(path)
                self._fill_list(files)
                self._log(f"{len(files)} JPEG file(s) found.")
                if files:
                    self._preview(files[0])

        def _pick_output(self):
            path = filedialog.askdirectory(title="Select output folder")
            if path:
                self.var_output.set(os.path.normpath(path))

        def _fill_list(self, files):
            self.listbox.delete(0, tk.END)
            self.result_map.clear()
            for f in files:
                name = os.path.basename(f)
                self.listbox.insert(tk.END, name)
                self.result_map[name] = f

        # ---------- Processing ----------
        def _start(self):
            inp = self.var_input.get().strip()
            if not inp or not os.path.exists(inp):
                messagebox.showwarning(APP_TITLE, "Please select a file or folder first.")
                return
            try:
                workers = max(1, int(self.var_workers.get()))
            except (tk.TclError, ValueError):
                workers = 1
            self.stop_flag.clear()
            self.btn_start.configure(state=tk.DISABLED)
            self.btn_stop.configure(state=tk.NORMAL)
            self.progress.configure(value=0)
            self._status("Processing ...")
            self.worker_thread = threading.Thread(
                target=run_batch, daemon=True,
                args=(inp, self.var_output.get().strip() or None, self.var_format.get(), self.var_dtype.get(),
                      workers, self.var_exif.get(), self.events, self.stop_flag))
            self.worker_thread.start()

        def _stop(self):
            self.stop_flag.set()
            self._status("Cancelling ...")

        def _poll_events(self):
            try:
                while True:
                    ev = self.events.get_nowait()
                    kind = ev[0]
                    if kind == "log":
                        self._log(ev[1])
                    elif kind == "start":
                        self.progress.configure(maximum=ev[1], value=0)
                    elif kind == "file_ok":
                        self.progress.configure(value=ev[1])
                        self._log(f"OK   {os.path.basename(ev[2])} -> {os.path.basename(ev[3])}")
                    elif kind == "file_fail":
                        self.progress.configure(value=ev[1])
                        self._log(f"FAIL {os.path.basename(ev[2])}")
                    elif kind == "done":
                        self._finish(f"Done: {ev[1]} of {ev[2]} file(s) OK.")
                    elif kind == "error":
                        self._finish("Error - see log.")
                        self._log(ev[1])
                        messagebox.showerror(APP_TITLE, ev[1].split("\n")[0])
            except queue.Empty:
                pass
            self.after(100, self._poll_events)

        def _finish(self, msg):
            self.btn_start.configure(state=tk.NORMAL)
            self.btn_stop.configure(state=tk.DISABLED)
            self._status(msg)
            self._log(msg)

        # ---------- Preview ----------
        def _on_select(self, _event):
            sel = self.listbox.curselection()
            if sel:
                self._preview(self.result_map[self.listbox.get(sel[0])])

        def _preview(self, path):
            self._status(f"Loading preview: {os.path.basename(path)} ...")
            self.update_idletasks()
            try:
                if self.preview_thermal is None:
                    self.preview_thermal = Thermal(dtype=np.float32)
                self.preview_data = self.preview_thermal.parse(os.path.abspath(path))
                self.preview_name = os.path.basename(path)
                self._draw_preview()
                self._status("Ready.")
            except Exception as exc:  # noqa: BLE001
                self.preview_data = None
                self._log(f"Preview failed ({os.path.basename(path)}): {exc}")
                self._status("Preview failed.")

        def _draw_preview(self):
            if self.preview_data is None:
                return
            d = self.preview_data
            self.fig.clf()
            self.ax = self.fig.add_subplot(111)
            im = self.ax.imshow(d, cmap=self.var_cmap.get())
            self.ax.set_title(self.preview_name, fontsize=10)
            self.ax.set_xticks([])
            self.ax.set_yticks([])
            self.cbar = self.fig.colorbar(im, ax=self.ax, fraction=0.046, pad=0.04)
            self.cbar.set_label("Temperature [°C]")
            self.fig.tight_layout()
            self.canvas.draw_idle()
            self.lbl_stats.configure(
                text=f"{d.shape[1]}×{d.shape[0]} px   min {np.nanmin(d):.1f} °C   "
                     f"max {np.nanmax(d):.1f} °C   mean {np.nanmean(d):.1f} °C")

        def _on_hover(self, event):
            if self.preview_data is None or event.inaxes is not self.ax or event.xdata is None:
                self.lbl_pixel.configure(text="")
                return
            x, y = int(round(event.xdata)), int(round(event.ydata))
            h, w = self.preview_data.shape
            if 0 <= x < w and 0 <= y < h:
                self.lbl_pixel.configure(text=f"x={x}  y={y}:  {self.preview_data[y, x]:.2f} °C")

        # ---------- Helpers ----------
        def _log(self, msg):
            self.log.configure(state=tk.NORMAL)
            self.log.insert(tk.END, msg + "\n")
            self.log.see(tk.END)
            self.log.configure(state=tk.DISABLED)

        def _status(self, msg):
            self.var_status.set(msg)

    App().mainloop()


if __name__ == "__main__":
    mp.freeze_support()  # required for multiprocessing on Windows
    try:
        main()
    except Exception:  # noqa: BLE001
        # pythonw has no console -> write errors to a file
        log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gui_error.log")
        with open(log_path, "w", encoding="utf-8") as fh:
            fh.write(traceback.format_exc())
        raise
