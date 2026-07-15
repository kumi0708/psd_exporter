#!/usr/bin/env python3
"""GUI application for PSD Exporter."""

import io
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk


# ── stdout/stderr → Text widget ──────────────────────────────────────────────

class _TextRedirector(io.TextIOBase):
    _TAG = {
        'warning': '#ffd700',
        'error':   '#f44747',
        'success': '#4ec9b0',
    }

    def __init__(self, widget: tk.Text):
        self._w = widget
        for name, color in self._TAG.items():
            widget.tag_configure(name, foreground=color)

    def write(self, s: str) -> int:
        self._w.after(0, self._append, s)
        return len(s)

    def _append(self, s: str):
        lower = s.lower()
        if 'error' in lower:
            tag = 'error'
        elif 'warning' in lower or 'skipping' in lower:
            tag = 'warning'
        elif 'exported' in lower or 'done' in lower:
            tag = 'success'
        else:
            tag = None
        self._w.configure(state='normal')
        self._w.insert(tk.END, s, tag)
        self._w.see(tk.END)
        self._w.configure(state='disabled')

    def flush(self):
        pass


# ── Main window ───────────────────────────────────────────────────────────────

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('PSD Exporter')
        self.minsize(600, 560)
        self.resizable(True, True)
        self._build()

    # ── layout ────────────────────────────────────────────────────────────────

    def _build(self):
        root = ttk.Frame(self, padding=18)
        root.pack(fill='both', expand=True)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(9, weight=1)   # log row expands

        # ---- PSD file ----
        ttk.Label(root, text='PSD ファイル').grid(row=0, column=0, columnspan=2, sticky='w')
        self.psd_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.psd_var).grid(
            row=1, column=0, sticky='ew', pady=(2, 10), padx=(0, 6))
        ttk.Button(root, text='参照…', command=self._browse_psd).grid(row=1, column=1, pady=(2, 10))

        # ---- Output dir ----
        ttk.Label(root, text='出力先フォルダ').grid(row=2, column=0, columnspan=2, sticky='w')
        self.out_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.out_var).grid(
            row=3, column=0, sticky='ew', pady=(2, 10), padx=(0, 6))
        ttk.Button(root, text='参照…', command=self._browse_out).grid(row=3, column=1, pady=(2, 10))

        # ---- Screen name ----
        ttk.Label(root, text='画面名').grid(row=4, column=0, columnspan=2, sticky='w')
        self.name_var = tk.StringVar()
        ttk.Entry(root, textvariable=self.name_var).grid(
            row=5, column=0, columnspan=2, sticky='ew', pady=(2, 10))

        # ---- Options ----
        sep = ttk.Separator(root, orient='horizontal')
        sep.grid(row=6, column=0, columnspan=2, sticky='ew', pady=(0, 8))

        opt_frame = ttk.Frame(root)
        opt_frame.grid(row=7, column=0, columnspan=2, sticky='w', pady=(0, 12))

        self.overwrite_var = tk.BooleanVar()
        self.hidden_var    = tk.BooleanVar()
        self.flatten_var   = tk.BooleanVar()
        ttk.Checkbutton(opt_frame, text='既存フォルダを上書き',
                        variable=self.overwrite_var).grid(row=0, column=0, sticky='w', padx=(0, 20))
        ttk.Checkbutton(opt_frame, text='非表示レイヤーも出力',
                        variable=self.hidden_var).grid(row=0, column=1, sticky='w', padx=(0, 20))
        ttk.Checkbutton(opt_frame, text='グループを結合して出力',
                        variable=self.flatten_var).grid(row=0, column=2, sticky='w')

        # ---- Export button ----
        btn_row = ttk.Frame(root)
        btn_row.grid(row=8, column=0, columnspan=2, pady=(0, 10))
        self.btn = tk.Button(
            btn_row, text='Export', command=self._run,
            width=16, bg='#3a7bd5', fg='white',
            font=('', 10, 'bold'), relief='flat',
            activebackground='#2a5fa5', activeforeground='white',
            cursor='hand2', padx=8, pady=6,
        )
        self.btn.pack()

        # ---- Log area ----
        ttk.Label(root, text='ログ').grid(row=9, column=0, columnspan=2, sticky='w')
        self.log = scrolledtext.ScrolledText(
            root, height=10, state='disabled',
            font=('Consolas', 9),
            bg='#1e1e1e', fg='#d4d4d4', insertbackground='white',
        )
        self.log.grid(row=10, column=0, columnspan=2, sticky='nsew', pady=(2, 0))
        root.rowconfigure(10, weight=1)

        # ---- Status bar ----
        self.status_var = tk.StringVar(value='待機中')
        ttk.Label(self, textvariable=self.status_var, relief='sunken',
                  anchor='w', padding=(6, 2)).pack(fill='x', side='bottom')

    # ── file dialogs ──────────────────────────────────────────────────────────

    def _browse_psd(self):
        path = filedialog.askopenfilename(
            title='PSDファイルを選択',
            filetypes=[('Photoshop', '*.psd *.psb'), ('All files', '*.*')],
        )
        if path:
            self.psd_var.set(path)
            if not self.name_var.get():
                self.name_var.set(Path(path).stem)

    def _browse_out(self):
        path = filedialog.askdirectory(title='出力先フォルダを選択')
        if path:
            self.out_var.set(path)

    # ── export ────────────────────────────────────────────────────────────────

    def _run(self):
        psd  = self.psd_var.get().strip()
        out  = self.out_var.get().strip()
        name = self.name_var.get().strip()

        if not psd:
            messagebox.showerror('入力エラー', 'PSDファイルを選択してください。')
            return
        if not name:
            messagebox.showerror('入力エラー', '画面名を入力してください。')
            return
        if not Path(psd).is_file():
            messagebox.showerror('ファイルエラー', f'PSDファイルが見つかりません:\n{psd}')
            return

        # 出力先が空なら PSD と同じ場所に PSD ファイル名のフォルダを作る
        if not out:
            out = str(Path(psd).parent)
            self.out_var.set(out)

        out_path = Path(out) / name
        if out_path.exists() and not self.overwrite_var.get():
            messagebox.showerror(
                '上書きエラー',
                f'出力先フォルダが既に存在します:\n{out_path}\n\n'
                '「既存フォルダを上書き」をONにしてください。',
            )
            return

        self._clear_log()
        self.btn.configure(state='disabled', text='処理中…')
        self.status_var.set('エクスポート中…')

        threading.Thread(
            target=self._worker,
            args=(psd, out, name),
            daemon=True,
        ).start()

    def _worker(self, psd: str, out: str, name: str):
        old_out, old_err = sys.stdout, sys.stderr
        redir = _TextRedirector(self.log)
        sys.stdout = sys.stderr = redir
        ok = False
        try:
            from psd_exporter import export_psd
            export_psd(
                psd_path=Path(psd),
                out_path=Path(out) / name,
                screen_name=name,
                include_hidden=self.hidden_var.get(),
                flatten_groups=self.flatten_var.get(),
            )
            ok = True
        except Exception as e:
            print(f'\nError: {e}')
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            self.after(0, self._done, ok, str(Path(out) / name))

    def _done(self, success: bool, out_path: str):
        self.btn.configure(state='normal', text='Export')
        if success:
            self.status_var.set(f'完了 → {out_path}')
            self._open_folder_btn(out_path)
        else:
            self.status_var.set('エラーが発生しました')

    def _open_folder_btn(self, path: str):
        """Append a clickable 'open folder' link to the log."""
        self.log.configure(state='normal')
        self.log.insert(tk.END, '\n')
        link = tk.Label(
            self.log, text=f'  📂  出力フォルダを開く  →  {path}',
            fg='#569cd6', bg='#1e1e1e',
            font=('Consolas', 9, 'underline'), cursor='hand2',
        )
        link.bind('<Button-1>', lambda _: subprocess.Popen(['explorer', path]))
        self.log.window_create(tk.END, window=link)
        self.log.insert(tk.END, '\n')
        self.log.see(tk.END)
        self.log.configure(state='disabled')

    # ── helpers ───────────────────────────────────────────────────────────────

    def _clear_log(self):
        self.log.configure(state='normal')
        self.log.delete('1.0', tk.END)
        self.log.configure(state='disabled')


# ── entry point ───────────────────────────────────────────────────────────────

if __name__ == '__main__':
    app = App()
    app.mainloop()
