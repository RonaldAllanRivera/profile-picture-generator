import os
import sys
import threading
from pathlib import Path
from typing import List

import replicate
from dotenv import load_dotenv
from PIL import Image, ImageTk
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from datetime import date

# Reuse logic from the CLI module
from generate_headshot import (
    DEFAULT_NEGATIVE_PROMPT,
    DEFAULT_POSITIVE_PROMPT,
    ensure_api_token,
    get_latest_version_id,
    resolve_version_id,
    prepare_image_inputs,
    run_prediction,
    download_images,
)


class HeadshotApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Profile Picture Generator (Replicate + PhotoMaker)")
        self.root.geometry("860x720")

        self.input_path: Path | None = None
        self.ref_paths: list[Path] = []
        self.input_thumb = None
        self.result_thumbs: List[ImageTk.PhotoImage] = []

        self._build_ui()

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # Top: file chooser and preview
        top = ttk.Frame(main)
        top.pack(fill=tk.X, pady=(0, 10))

        self.select_btn = ttk.Button(top, text="Select Photo…", command=self.on_select_file)
        self.select_btn.pack(side=tk.LEFT)

        self.input_preview = ttk.Label(top, text="No image selected", width=40)
        self.input_preview.pack(side=tk.LEFT, padx=12)

        self.add_refs_btn = ttk.Button(top, text="Add Ref Photos…", command=self.on_add_reference_files)
        self.add_refs_btn.pack(side=tk.LEFT)
        self.ref_count_var = tk.StringVar(value="Refs: 0")
        ttk.Label(top, textvariable=self.ref_count_var).pack(side=tk.LEFT, padx=8)

        # Settings
        form = ttk.LabelFrame(main, text="Generation Settings")
        form.pack(fill=tk.X, pady=5)

        # Prompt
        ttk.Label(form, text="Prompt").grid(row=0, column=0, sticky=tk.W, padx=6, pady=6)
        self.prompt_var = tk.StringVar(value=f"man img, {DEFAULT_POSITIVE_PROMPT}")
        ttk.Entry(form, textvariable=self.prompt_var, width=90).grid(row=0, column=1, columnspan=3, sticky=tk.EW, padx=6, pady=6)

        ttk.Label(form, text="Negative").grid(row=1, column=0, sticky=tk.W, padx=6, pady=6)
        self.neg_prompt_var = tk.StringVar(value=DEFAULT_NEGATIVE_PROMPT)
        ttk.Entry(form, textvariable=self.neg_prompt_var, width=90).grid(row=1, column=1, columnspan=3, sticky=tk.EW, padx=6, pady=6)

        ttk.Label(form, text="# Outputs").grid(row=2, column=0, sticky=tk.W, padx=6, pady=6)
        self.num_outputs_var = tk.IntVar(value=4)
        ttk.Spinbox(form, from_=1, to=8, textvariable=self.num_outputs_var, width=6).grid(row=2, column=1, sticky=tk.W)

        ttk.Label(form, text="Steps").grid(row=2, column=2, sticky=tk.E, padx=(12, 6))
        self.steps_var = tk.IntVar(value=30)
        ttk.Spinbox(form, from_=10, to=60, textvariable=self.steps_var, width=6).grid(row=2, column=3, sticky=tk.W)

        ttk.Label(form, text="Guidance").grid(row=3, column=2, sticky=tk.E, padx=(12, 6))
        self.guidance_var = tk.DoubleVar(value=5.5)
        ttk.Spinbox(form, from_=1.0, to=12.0, increment=0.5, textvariable=self.guidance_var, width=6).grid(row=3, column=3, sticky=tk.W)

        ttk.Label(form, text="Output Dir").grid(row=3, column=0, sticky=tk.W, padx=6, pady=6)
        default_today = f"{date.today().isoformat()}-profile-picture"
        default_root = Path("E:/Sites") if os.name == "nt" else Path.home() / "Sites"
        default_out = default_root / default_today
        self.out_dir_var = tk.StringVar(value=str(default_out))
        ttk.Entry(form, textvariable=self.out_dir_var, width=40).grid(row=3, column=1, sticky=tk.W, padx=6)
        ttk.Button(form, text="Choose…", command=self.on_choose_out_dir).grid(row=3, column=2, sticky=tk.W)

        # Identity/style strength controls (optional; mapped if supported by the model)
        ttk.Label(form, text="ID Strength (0-1)").grid(row=4, column=0, sticky=tk.W, padx=6, pady=6)
        self.id_strength_var = tk.DoubleVar(value=0.85)
        ttk.Spinbox(form, from_=0.0, to=1.0, increment=0.05, textvariable=self.id_strength_var, width=6).grid(row=4, column=1, sticky=tk.W)

        ttk.Label(form, text="Style Strength").grid(row=4, column=2, sticky=tk.E, padx=(12, 6))
        self.style_strength_var = tk.DoubleVar(value=35.0)
        ttk.Spinbox(form, from_=0.0, to=60.0, increment=1.0, textvariable=self.style_strength_var, width=6).grid(row=4, column=3, sticky=tk.W)

        for i in range(4):
            form.columnconfigure(i, weight=1)

        # Buttons
        btns = ttk.Frame(main)
        btns.pack(fill=tk.X, pady=8)
        self.generate_btn = ttk.Button(btns, text="Generate", command=self.on_generate)
        self.generate_btn.pack(side=tk.LEFT)
        self.open_btn = ttk.Button(btns, text="Open Output Folder", command=self.on_open_folder)
        self.open_btn.pack(side=tk.LEFT, padx=8)

        # Status & progress
        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(btns, textvariable=self.status_var).pack(side=tk.LEFT, padx=12)
        self.progress = ttk.Progressbar(btns, mode="indeterminate", length=160)
        self.progress.pack(side=tk.LEFT)

        # Results area
        results_frame = ttk.LabelFrame(main, text="Results")
        results_frame.pack(fill=tk.BOTH, expand=True)

        self.results_canvas = tk.Canvas(results_frame)
        self.results_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.scrollbar = ttk.Scrollbar(results_frame, orient=tk.VERTICAL, command=self.results_canvas.yview)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.results_canvas.configure(yscrollcommand=self.scrollbar.set)

        self.results_inner = ttk.Frame(self.results_canvas)
        self.results_canvas.create_window((0, 0), window=self.results_inner, anchor="nw")
        self.results_inner.bind(
            "<Configure>", lambda e: self.results_canvas.configure(scrollregion=self.results_canvas.bbox("all"))
        )

        # Log box
        log_frame = ttk.LabelFrame(main, text="Log")
        log_frame.pack(fill=tk.BOTH, expand=False, pady=(8, 0))
        self.log_text = tk.Text(log_frame, height=8)
        self.log_text.pack(fill=tk.BOTH, expand=True)

    # ---------------------------
    # UI actions
    # ---------------------------
    def log(self, msg: str) -> None:
        self.log_text.insert(tk.END, msg + "\n")
        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def on_select_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Choose a face photo",
            filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.webp"), ("All files", "*.*")],
        )
        if not path:
            return
        self.input_path = Path(path)
        self._show_input_preview(self.input_path)
        self.log(f"Selected: {self.input_path}")

    def _show_input_preview(self, path: Path) -> None:
        try:
            img = Image.open(path)
            img.thumbnail((220, 220))
            self.input_thumb = ImageTk.PhotoImage(img)
            self.input_preview.configure(image=self.input_thumb, text="")
        except Exception as e:
            self.input_preview.configure(text=f"Preview failed: {e}")

    def on_open_folder(self) -> None:
        out_dir = Path(self.out_dir_var.get())
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(out_dir)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                os.system(f"open '{out_dir}'")
            else:
                os.system(f"xdg-open '{out_dir}'")
        except Exception as e:
            messagebox.showerror("Open Folder", str(e))

    def on_choose_out_dir(self) -> None:
        initial = Path(self.out_dir_var.get())
        initial_dir = str(initial.parent if initial.exists() else initial.parent)
        chosen = filedialog.askdirectory(title="Choose output directory", initialdir=initial_dir)
        if chosen:
            self.out_dir_var.set(chosen)

    def on_add_reference_files(self) -> None:
        paths = filedialog.askopenfilenames(
            title="Add additional reference photos (optional)",
            filetypes=[("Image files", "*.png;*.jpg;*.jpeg;*.webp"), ("All files", "*.*")],
        )
        if not paths:
            return
        self.ref_paths.extend([Path(p) for p in paths])
        self.ref_count_var.set(f"Refs: {len(self.ref_paths)}")
        self.log(f"Added {len(paths)} reference photo(s)")

    def on_generate(self) -> None:
        if not self.input_path or not self.input_path.exists():
            messagebox.showwarning("Missing input", "Please select a photo first.")
            return
        # Disable UI during work
        self.generate_btn.config(state=tk.DISABLED)
        self.status_var.set("Generating…")
        self.progress.start(12)
        threading.Thread(target=self._do_generate, daemon=True).start()

    def _do_generate(self) -> None:
        try:
            load_dotenv()
            token = ensure_api_token()
            client = replicate.Client(api_token=token)
            version_id = resolve_version_id(client, explicit_version=None)

            self.log("Preparing image…")
            refs = [self.input_path] + self.ref_paths if self.ref_paths else [self.input_path]
            image_refs = prepare_image_inputs(client, refs, token)

            self.log("Generating… this may take ~10–40s")
            urls = run_prediction(
                client=client,
                version_id=version_id,
                image_refs=image_refs,
                prompt=self.prompt_var.get(),
                negative_prompt=self.neg_prompt_var.get(),
                num_outputs=int(self.num_outputs_var.get()),
                steps=int(self.steps_var.get()),
                guidance=float(self.guidance_var.get()),
                token=token,
                identity_strength=float(self.id_strength_var.get()),
                style_strength=float(self.style_strength_var.get()),
            )

            self.log("Downloading results…")
            out_dir = Path(self.out_dir_var.get())
            paths = download_images(urls, out_dir)
            self._display_results(paths)
            self.log("Done.")
        except Exception as e:
            messagebox.showerror("Generation failed", str(e))
            self.log(f"ERROR: {e}")
        finally:
            # Switch back to UI thread to stop progress and re-enable button
            self.root.after(0, lambda: self.progress.stop())
            self.root.after(0, lambda: self.generate_btn.config(state=tk.NORMAL))
            self.root.after(0, lambda: self.status_var.set("Done."))

    def _display_results(self, paths: List[Path]) -> None:
        # Clear previous thumbs
        for child in self.results_inner.winfo_children():
            child.destroy()
        self.result_thumbs.clear()

        # Show thumbnails in a grid
        max_cols = 3
        for i, p in enumerate(paths):
            try:
                img = Image.open(p)
                img.thumbnail((320, 320))
                tk_img = ImageTk.PhotoImage(img)
                self.result_thumbs.append(tk_img)

                frame = ttk.Frame(self.results_inner, padding=6)
                frame.grid(row=i // max_cols, column=i % max_cols, padx=6, pady=6)
                ttk.Label(frame, image=tk_img).pack()
                ttk.Label(frame, text=str(p.name)).pack()
            except Exception as e:
                self.log(f"Preview failed for {p}: {e}")


def main() -> None:
    root = tk.Tk()
    # Use themed widgets
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    app = HeadshotApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
