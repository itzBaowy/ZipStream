"""ZipStream Portable: user-entered ZIP URL and destination, no saved credentials."""
import argparse
import json
import os
from pathlib import Path
import queue
import shutil
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import remotezip_core as core

VERSION = '1.1.0'


def closest_existing(path):
    path = Path(path).resolve()
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def readable_error(exc):
    if isinstance(exc, core.urllib.error.HTTPError):
        if exc.code in (401, 403, 410):
            return f'The link expired or access was denied (HTTP {exc.code}). Generate a fresh direct link on this PC and try again.'
        return f'The server returned HTTP {exc.code}: {exc.reason}'
    if isinstance(exc, (core.zipfile.BadZipFile, KeyError)):
        return 'This link does not return a valid ZIP. Copy the direct file URL from your download manager or file host.'
    return str(exc)


class Application:
    def __init__(self, root):
        self.root = root
        self.root.title(f'ZipStream Portable {VERSION} — Download and extract directly')
        self.root.geometry('900x650')
        self.root.minsize(800, 620)
        self.root.option_add('*Font', ('Segoe UI', 10))
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        self.latest = {}
        self.url = tk.StringVar()
        self.destination = tk.StringVar()
        self.message = tk.StringVar(value='Paste a direct ZIP URL and choose a destination to get started.')
        self.details = tk.StringVar(value='ZipStream checks the extracted size and keeps a 5 GiB free-space reserve.')
        self.total_text = tk.StringVar(value='0% • 0 / 0 GiB')
        self.speed_text = tk.StringVar(value='Current: —     Average: —     Remaining: —')
        self.file_text = tk.StringVar(value='No active task.')
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text='ZipStream', font=('Segoe UI', 22, 'bold')).grid(row=0, column=0, sticky='w')
        ttk.Label(frame, text='Download and extract ZIP files straight to your drive', foreground='#465366').grid(row=1, column=0, sticky='w', pady=(2, 16))
        ttk.Label(frame, text='Direct ZIP download URL (HTTP/HTTPS)').grid(row=2, column=0, sticky='w')
        self.url_entry = ttk.Entry(frame, textvariable=self.url)
        self.url_entry.grid(row=3, column=0, sticky='ew', pady=(5, 4))
        ttk.Label(frame, text='Use a link generated on this PC. Supports ZIP Store, Deflate and Zstandard.', foreground='#596579').grid(row=4, column=0, sticky='w')
        ttk.Label(frame, text='Destination folder').grid(row=5, column=0, sticky='w', pady=(14, 4))
        folder = ttk.Frame(frame)
        folder.grid(row=6, column=0, sticky='ew')
        folder.columnconfigure(0, weight=1)
        self.destination_entry = ttk.Entry(folder, textvariable=self.destination)
        self.destination_entry.grid(row=0, column=0, sticky='ew', padx=(0, 8))
        self.browse_button = ttk.Button(folder, text='Browse…', command=self.browse)
        self.browse_button.grid(row=0, column=1)
        bar = ttk.Frame(frame)
        bar.grid(row=7, column=0, sticky='w', pady=(16, 12))
        self.check_button = ttk.Button(bar, text='Check link', command=lambda: self.begin(True))
        self.check_button.pack(side='left')
        self.start_button = ttk.Button(bar, text='Start / Resume', command=lambda: self.begin(False))
        self.start_button.pack(side='left', padx=8)
        self.stop_button = ttk.Button(bar, text='Stop and keep files', command=self.cancel, state='disabled')
        self.stop_button.pack(side='left')
        ttk.Button(bar, text='Help / Get a link', command=self.help).pack(side='left', padx=8)
        ttk.Separator(frame).grid(row=8, column=0, sticky='ew', pady=(0, 12))
        ttk.Label(frame, textvariable=self.message, wraplength=820).grid(row=9, column=0, sticky='w')
        ttk.Label(frame, textvariable=self.details, wraplength=820, foreground='#596579').grid(row=10, column=0, sticky='w', pady=(5, 10))
        self.total_progress = ttk.Progressbar(frame, maximum=100)
        self.total_progress.grid(row=11, column=0, sticky='ew', pady=(4, 6))
        ttk.Label(frame, textvariable=self.total_text).grid(row=12, column=0, sticky='w')
        ttk.Label(frame, textvariable=self.speed_text).grid(row=13, column=0, sticky='w', pady=(5, 10))
        self.file_progress = ttk.Progressbar(frame, maximum=100)
        self.file_progress.grid(row=14, column=0, sticky='ew', pady=(0, 6))
        ttk.Label(frame, textvariable=self.file_text, wraplength=820).grid(row=15, column=0, sticky='w')
        ttk.Label(frame, text='No full ZIP saved • CRC verification • Keep partial files when stopped', foreground='#465366').grid(row=16, column=0, sticky='w', pady=(18, 0))
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.root.after(150, self.poll)

    def browse(self):
        value = filedialog.askdirectory(parent=self.root, title='Choose a destination folder')
        if value: self.destination.set(value)

    def help(self):
        window = tk.Toplevel(self.root)
        window.title('ZipStream help')
        window.geometry('780x540')
        window.minsize(640, 440)
        window.transient(self.root)
        tabs = ttk.Notebook(window)
        tabs.pack(fill='both', expand=True, padx=16, pady=16)
        from link_help import USAGE, DIRECT_LINKS
        for title, content in [('Using ZipStream', USAGE), ('Get a direct ZIP link', DIRECT_LINKS)]:
            page = ttk.Frame(tabs, padding=12)
            tabs.add(page, text=title)
            scrollbar = ttk.Scrollbar(page, orient='vertical')
            scrollbar.pack(side='right', fill='y')
            text = tk.Text(page, wrap='word', font=('Segoe UI', 10), padx=8, pady=8,
                           relief='flat', yscrollcommand=scrollbar.set)
            text.pack(fill='both', expand=True)
            scrollbar.configure(command=text.yview)
            text.insert('1.0', content)
            text.configure(state='disabled')
        return window

    def set_busy(self, busy):
        self.busy = busy
        for item in (self.url_entry, self.destination_entry, self.browse_button, self.check_button, self.start_button):
            item.configure(state='disabled' if busy else 'normal')
        self.stop_button.configure(state='normal' if busy else 'disabled')

    def begin(self, preview):
        if self.busy: return
        url, destination = self.url.get().strip(), self.destination.get().strip().strip('"')
        try:
            core.validate_url(url)
            if not destination: raise ValueError('Enter or choose a destination folder.')
            if not Path(destination).is_absolute(): raise ValueError('Use an absolute path, for example D:\\Games.')
            if Path(destination).exists() and not Path(destination).is_dir(): raise ValueError('The destination must be a folder.')
            shutil.disk_usage(closest_existing(destination))
        except Exception as exc:
            messagebox.showerror('Check your settings', readable_error(exc), parent=self.root)
            return
        self.stop.clear()
        self.latest = {}
        self.total_progress['value'] = 0
        self.file_progress['value'] = 0
        self.set_busy(True)
        self.message.set('Checking link…' if preview else 'Preparing…')

        def emit(**data):
            self.latest.update(data)
            self.events.put(dict(self.latest))

        def worker():
            try:
                if preview:
                    entries = core.inspect_zip(url)
                    unsupported = {e.compress_type for e in entries} - {0, 8, 93}
                    if unsupported or any(e.flag_bits & 1 for e in entries):
                        raise ValueError('This ZIP is encrypted or uses an unsupported method. Supported: Store, Deflate and Zstandard.')
                    for e in entries: core.safe_target(Path(destination).resolve(), e.filename)
                    total = sum(e.file_size for e in entries)
                    free = shutil.disk_usage(closest_existing(destination)).free
                    extra = 'Enough space for a new download.' if free >= total + core.RESERVE else 'Not enough space for a new download; Resume accounts for existing files.'
                    emit(state='preview', message='Valid ZIP link.',
                         details=f'{len(entries)} entries • Extracted: {total / 2**30:.2f} GiB • Free: {free / 2**30:.2f} GiB • {extra}')
                else:
                    core.extract(url, destination, emit, self.stop)
            except core.Cancelled:
                emit(state='stopped', message='Stopped. Completed files and partial downloads have been kept.')
            except Exception as exc:
                emit(state='error', message=readable_error(exc))
            finally:
                self.events.put({'state': 'idle'})
        threading.Thread(target=worker, daemon=True).start()

    def cancel(self):
        self.stop.set()
        self.message.set('Stopping after the current network operation; keeping downloaded files…')
        self.stop_button.configure(state='disabled')

    def close(self):
        if self.busy:
            self.cancel()
        else:
            self.root.destroy()

    def poll(self):
        try:
            while True:
                data = self.events.get_nowait()
                state = data['state']
                if state == 'idle':
                    self.set_busy(False)
                    continue
                message = data.get('message', '')
                if state == 'complete':
                    message = 'Complete. All files passed CRC verification.'
                self.message.set(message)
                if 'details' in data: self.details.set(data['details'])
                elif state == 'recovering': self.details.set('Replaying and checking the saved partial file. Overall progress may stay unchanged during recovery.')
                elif state == 'checking': self.details.set('Checking data and CRC for existing files.')
                elif state == 'downloading': self.details.set('Downloading and extracting directly into your destination folder.')
                elif state == 'error': self.details.set('You can replace the URL and resume into the same folder. Completed files are preserved.')
                total, done = data.get('total', 0), data.get('done', 0)
                if total:
                    percent = min(100, 100 * done / total)
                    self.total_progress['value'] = percent
                    self.total_text.set(f'{percent:.1f}% • {done / 2**30:.2f} / {total / 2**30:.2f} GiB')
                speed, average, eta = data.get('speed_current', 0), data.get('speed', 0), data.get('eta')
                remaining = f'{int(eta // 3600)} h {int(eta % 3600 // 60)} min' if eta else '—'
                self.speed_text.set(f'Current: {speed / 2**20:.1f} MiB/s     Average: {average / 2**20:.1f} MiB/s     Remaining: {remaining}')
                size, written = data.get('file_total', 0), data.get('file_done', 0)
                self.file_progress['value'] = min(100, 100 * written / size) if size else 0
                self.file_text.set(f'Current file: {written / 2**30:.2f} / {size / 2**30:.2f} GiB')
                if state == 'complete':
                    self.speed_text.set('Complete • No download is running.')
                    self.details.set(f'Folder: {self.destination.get()}')
        except queue.Empty:
            pass
        self.root.after(150, self.poll)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--ui-smoke', action='store_true')
    parser.add_argument('--report')
    args = parser.parse_args()
    if args.self_test:
        from selftest import run
        result = run(Path(args.report).parent if args.report else None)
        if args.report: Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        return
    root = tk.Tk()
    if args.ui_smoke: root.withdraw()
    app = Application(root)
    if args.ui_smoke:
        help_window = app.help()
        help_window.withdraw()
        root.update_idletasks()
        from link_help import USAGE, DIRECT_LINKS
        result = {'title': root.title(), 'url_blank': app.url.get() == '', 'destination_editable': str(app.destination_entry.cget('state')) == 'normal', 'url_editable': str(app.url_entry.cget('state')) == 'normal', 'help_english': 'Start / Resume' in USAGE, 'direct_link_guide': all(term in DIRECT_LINKS for term in ('IDM', 'CHROME OR EDGE', 'Copy URL', 'Preserve log')), 'version': VERSION}
        if not all(result[k] for k in ('url_blank', 'destination_editable', 'url_editable', 'help_english', 'direct_link_guide')): raise AssertionError(result)
        if args.report: Path(args.report).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        root.destroy()
        return
    root.mainloop()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if '--report' in sys.argv:
            report = Path(sys.argv[sys.argv.index('--report') + 1])
            report.write_text(json.dumps({'ok': False, 'error': str(exc), 'traceback': traceback.format_exc()}, ensure_ascii=False, indent=2), encoding='utf-8')
        else:
            messagebox.showerror('ZipStream — Startup error', readable_error(exc))
        raise SystemExit(1)
