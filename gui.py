"""Optional Tkinter desktop interface for LocalReel Toolkit."""
from __future__ import annotations
import queue
import subprocess
import sys
import threading
from pathlib import Path

try:
    import tkinter as tk
    from tkinter import filedialog, ttk, messagebox
except ImportError:
    raise SystemExit("Tkinter is optional. Install Python with Tk support, or use localreel.py.")


class LocalReelWindow:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("LocalReel Toolkit — offline video maker")
        self.root.geometry("850x700")
        self.root.minsize(720, 600)
        self.sources: list[str] = []
        self.events: queue.Queue = queue.Queue()
        self.running = False
        self.vars = {k: tk.StringVar(value=v) for k, v in {
            "resolution": "1080", "photo-seconds": "2.5", "video-seconds": "5",
            "bpm": "", "beats": "4", "layout": "pair-landscape",
            "fit": "contain", "background": "F2E8D8", "transition": "cut",
            "output": str(Path.home() / "reel.mp4"), "audio": "", "cover": "",
            "outro": "", "overlay": ""
        }.items()}
        outer = ttk.Frame(root, padding=14); outer.pack(fill="both", expand=True)
        ttk.Label(outer, text="LocalReel Toolkit", font=("TkDefaultFont", 19, "bold")).pack(anchor="w")
        ttk.Label(outer, text="Create vertical videos with local media — no uploads, no account.").pack(anchor="w")
        row = ttk.Frame(outer); row.pack(fill="both", expand=True, pady=(10, 6))
        self.listbox = tk.Listbox(row, height=6, exportselection=False)
        self.listbox.pack(side="left", fill="both", expand=True)
        controls = ttk.Frame(row); controls.pack(side="right", padx=(5, 0), anchor="n")
        for label, command in [("Add files…", self.choose_files), ("Add folder…", self.choose_folder),
                               ("Move up", lambda: self.move(-1)), ("Move down", lambda: self.move(1)),
                               ("Remove", self.remove)]:
            ttk.Button(controls, text=label, command=command).pack(fill="x", pady=2)
        settings = ttk.LabelFrame(outer, text="Video settings", padding=8)
        settings.pack(fill="x", pady=4)
        fields = [
            ("Resolution", "resolution", ["720", "1080"]),
            ("Photo seconds", "photo-seconds", None),
            ("Max video seconds", "video-seconds", None),
            ("Manual BPM (optional)", "bpm", None),
            ("Beats per photo", "beats", None),
            ("Landscape pairing", "layout", ["pair-landscape", "single"]),
            ("Fit", "fit", ["contain", "fill"]),
            ("Background hex", "background", None),
            ("Transition", "transition", ["cut", "fade"]),
        ]
        for i, (label, name, choices) in enumerate(fields):
            r, col = divmod(i, 3)
            box = ttk.Frame(settings); box.grid(row=r, column=col, sticky="ew", padx=4, pady=3)
            settings.columnconfigure(col, weight=1)
            ttk.Label(box, text=label).pack(anchor="w")
            if choices:
                ttk.Combobox(box, values=choices, state="readonly", textvariable=self.vars[name],
                             width=14).pack(fill="x")
            else:
                ttk.Entry(box, textvariable=self.vars[name], width=14).pack(fill="x")
        for label, key in [("Music / audio (optional)", "audio"), ("Cover (optional)", "cover"),
                           ("Outro (optional)", "outro"), ("PNG overlay (optional)", "overlay"),
                           ("Output MP4", "output")]:
            line = ttk.Frame(outer); line.pack(fill="x", pady=2)
            ttk.Label(line, text=label, width=23).pack(side="left")
            ttk.Entry(line, textvariable=self.vars[key]).pack(side="left", fill="x", expand=True)
            ttk.Button(line, text="Browse…", command=lambda k=key: self.browse(k)).pack(side="right")
        actions = ttk.Frame(outer); actions.pack(fill="x", pady=5)
        self.preview = ttk.Button(actions, text="Preview plan", command=lambda: self.start(True))
        self.preview.pack(side="left")
        self.render = ttk.Button(actions, text="Render MP4", command=lambda: self.start(False))
        self.render.pack(side="right")
        self.log = tk.Text(outer, height=6, wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)
        self.root.after(80, self.poll)

    def refresh(self):
        self.listbox.delete(0, tk.END)
        for p in self.sources:
            self.listbox.insert(tk.END, p)

    def add(self, paths):
        if self.running: return
        self.sources.extend(p for p in paths if p and p not in self.sources)
        self.refresh()

    def choose_files(self):
        self.add(filedialog.askopenfilenames(filetypes=[("Media", "*.jpg *.jpeg *.png *.webp *.mp4 *.mov *.mkv *.webm"), ("All files", "*.*")]))

    def choose_folder(self):
        self.add([filedialog.askdirectory()])

    def move(self, delta):
        if self.running or not self.listbox.curselection(): return
        i = self.listbox.curselection()[0]; j = i + delta
        if 0 <= j < len(self.sources):
            self.sources[i], self.sources[j] = self.sources[j], self.sources[i]
            self.refresh(); self.listbox.selection_set(j)

    def remove(self):
        if self.running or not self.listbox.curselection(): return
        self.sources.pop(self.listbox.curselection()[0]); self.refresh()

    def browse(self, key):
        if self.running: return
        path = (filedialog.asksaveasfilename(defaultextension=".mp4", filetypes=[("MP4", "*.mp4")])
                if key == "output" else filedialog.askopenfilename())
        if path:
            self.vars[key].set(path)

    def append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert(tk.END, text + "\n")
        self.log.see(tk.END)
        self.log.configure(state="disabled")

    def start(self, dry_run):
        if self.running: return
        if not self.sources:
            messagebox.showinfo("LocalReel", "Add at least one source file or folder.")
            return
        output = self.vars["output"].get()
        if not output.strip():
            messagebox.showinfo("LocalReel", "Choose an output MP4.")
            return
        cmd = [sys.executable, "-u", str(Path(__file__).with_name("localreel.py"))]
        for key, variable in self.vars.items():
            val = variable.get().strip()
            if val:
                cmd += ["--" + key, val]
        if dry_run:
            cmd.append("--dry-run")
        elif Path(output).expanduser().exists():
            if not messagebox.askyesno("Replace output?", "The output already exists. Replace it?"):
                return
            cmd.append("--overwrite")
        cmd += ["--"] + self.sources[:]
        self.running = True; self.preview.state(["disabled"]); self.render.state(["disabled"])
        self.append_log("Planning…" if dry_run else "Rendering…")
        threading.Thread(target=self.worker, args=(cmd,), daemon=True).start()

    def worker(self, cmd):
        try:
            with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, errors="replace", bufsize=1) as p:
                for line in p.stdout:
                    self.events.put(("line", line.rstrip()))
                self.events.put(("done", p.wait()))
        except Exception as exc:
            self.events.put(("line", str(exc)))
            self.events.put(("done", 1))

    def poll(self):
        while True:
            try: kind, value = self.events.get_nowait()
            except queue.Empty: break
            if kind == "line": self.append_log(value)
            else:
                self.running = False; self.preview.state(["!disabled"]); self.render.state(["!disabled"])
                self.append_log("Completed." if value == 0 else "Stopped; see the error above.")
        self.root.after(80, self.poll)


if __name__ == "__main__":
    root = tk.Tk(); LocalReelWindow(root); root.mainloop()
