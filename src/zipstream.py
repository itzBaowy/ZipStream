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

VERSION = '1.0.0'


def closest_existing(path):
    path = Path(path).resolve()
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def readable_error(exc):
    if isinstance(exc, core.urllib.error.HTTPError):
        if exc.code in (401, 403, 410):
            return f'Link hết hạn hoặc máy chủ từ chối (HTTP {exc.code}). Hãy lấy link tải trực tiếp mới trên máy này rồi thử lại.'
        return f'Máy chủ trả lỗi HTTP {exc.code}: {exc.reason}'
    if isinstance(exc, (core.zipfile.BadZipFile, KeyError)):
        return 'Link không trả về file ZIP hợp lệ. Hãy sao chép link file ZIP trực tiếp từ IDM/FDM hoặc máy chủ tải.'
    return str(exc)


class Application:
    def __init__(self, root):
        self.root = root
        self.root.title(f'ZipStream Portable {VERSION} — Tải và giải nén trực tiếp')
        self.root.geometry('900x650')
        self.root.minsize(800, 620)
        self.root.option_add('*Font', ('Segoe UI', 10))
        self.events = queue.Queue()
        self.stop = threading.Event()
        self.busy = False
        self.latest = {}
        self.url = tk.StringVar()
        self.destination = tk.StringVar()
        self.message = tk.StringVar(value='Dán link ZIP trực tiếp và chọn nơi lưu để bắt đầu.')
        self.details = tk.StringVar(value='Công cụ sẽ kiểm tra dung lượng sau giải nén và chừa 5 GiB dự phòng.')
        self.total_text = tk.StringVar(value='0% • 0 / 0 GiB')
        self.speed_text = tk.StringVar(value='Hiện tại: —     Trung bình: —     Còn lại: —')
        self.file_text = tk.StringVar(value='Chưa có tác vụ.')
        frame = ttk.Frame(root, padding=24)
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text='ZipStream', font=('Segoe UI', 22, 'bold')).grid(row=0, column=0, sticky='w')
        ttk.Label(frame, text='Tải và giải nén ZIP trực tiếp vào ổ đĩa', foreground='#465366').grid(row=1, column=0, sticky='w', pady=(2, 16))
        ttk.Label(frame, text='Link tải file ZIP trực tiếp (HTTP/HTTPS)').grid(row=2, column=0, sticky='w')
        self.url_entry = ttk.Entry(frame, textvariable=self.url)
        self.url_entry.grid(row=3, column=0, sticky='ew', pady=(5, 4))
        ttk.Label(frame, text='Mỗi người dùng link tải riêng; link có thể hết hạn. Hỗ trợ ZIP Store, Deflate và Zstandard.', foreground='#596579').grid(row=4, column=0, sticky='w')
        ttk.Label(frame, text='Thư mục lưu game').grid(row=5, column=0, sticky='w', pady=(14, 4))
        folder = ttk.Frame(frame)
        folder.grid(row=6, column=0, sticky='ew')
        folder.columnconfigure(0, weight=1)
        self.destination_entry = ttk.Entry(folder, textvariable=self.destination)
        self.destination_entry.grid(row=0, column=0, sticky='ew', padx=(0, 8))
        self.browse_button = ttk.Button(folder, text='Chọn thư mục…', command=self.browse)
        self.browse_button.grid(row=0, column=1)
        bar = ttk.Frame(frame)
        bar.grid(row=7, column=0, sticky='w', pady=(16, 12))
        self.check_button = ttk.Button(bar, text='Kiểm tra link', command=lambda: self.begin(True))
        self.check_button.pack(side='left')
        self.start_button = ttk.Button(bar, text='Bắt đầu / Tiếp tục', command=lambda: self.begin(False))
        self.start_button.pack(side='left', padx=8)
        self.stop_button = ttk.Button(bar, text='Dừng và giữ file', command=self.cancel, state='disabled')
        self.stop_button.pack(side='left')
        ttk.Button(bar, text='Hướng dẫn', command=self.help).pack(side='left', padx=8)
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
        ttk.Label(frame, text='Không lưu toàn bộ ZIP • Có kiểm tra CRC • Giữ file khi dừng', foreground='#465366').grid(row=16, column=0, sticky='w', pady=(18, 0))
        self.root.protocol('WM_DELETE_WINDOW', self.close)
        self.root.after(150, self.poll)

    def browse(self):
        value = filedialog.askdirectory(parent=self.root, title='Chọn thư mục lưu game')
        if value: self.destination.set(value)

    def help(self):
        messagebox.showinfo('Cách sử dụng',
            '1. Lấy link tải file ZIP trực tiếp trên chính máy này (có thể sao chép từ IDM/FDM).\n'
            '2. Dán link, nhập hoặc chọn thư mục lưu.\n'
            '3. Bấm “Kiểm tra link” để xem dung lượng, rồi “Bắt đầu / Tiếp tục”.\n\n'
            'RAR/7z, ZIP mã hóa và máy chủ không hỗ trợ HTTP Range chưa được hỗ trợ.\n'
            'Khi chạy lại file dở, công cụ phải đọc lại phần đầu từ mạng để khôi phục luồng giải nén. % có thể đứng yên trong bước này.\n'
            'Nếu link hết hạn: lấy link mới tới cùng bản ZIP, giữ nguyên thư mục đích rồi chạy tiếp.\n\n'
            'Công cụ không tự mở hoặc chạy các file tải về.', parent=self.root)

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
            if not destination: raise ValueError('Hãy nhập hoặc chọn thư mục lưu game.')
            if not Path(destination).is_absolute(): raise ValueError('Hãy dùng đường dẫn đầy đủ, ví dụ D:\\Games.')
            if Path(destination).exists() and not Path(destination).is_dir(): raise ValueError('Đường dẫn lưu phải là thư mục.')
            shutil.disk_usage(closest_existing(destination))
        except Exception as exc:
            messagebox.showerror('Kiểm tra thông tin', readable_error(exc), parent=self.root)
            return
        self.stop.clear()
        self.latest = {}
        self.total_progress['value'] = 0
        self.file_progress['value'] = 0
        self.set_busy(True)
        self.message.set('Đang kiểm tra link…' if preview else 'Đang chuẩn bị…')

        def emit(**data):
            self.latest.update(data)
            self.events.put(dict(self.latest))

        def worker():
            try:
                if preview:
                    entries = core.inspect_zip(url)
                    unsupported = {e.compress_type for e in entries} - {0, 8, 93}
                    if unsupported or any(e.flag_bits & 1 for e in entries):
                        raise ValueError('ZIP có mã hóa hoặc kiểu nén chưa hỗ trợ. Hỗ trợ Store, Deflate, Zstandard.')
                    for e in entries: core.safe_target(Path(destination).resolve(), e.filename)
                    total = sum(e.file_size for e in entries)
                    free = shutil.disk_usage(closest_existing(destination)).free
                    extra = 'Đủ chỗ nếu tải mới.' if free >= total + core.RESERVE else 'Chưa đủ chỗ để tải mới; nút Tiếp tục sẽ tính các file đã có.'
                    emit(state='preview', message='Link ZIP hợp lệ.',
                         details=f'{len(entries)} mục • Giải nén: {total / 2**30:.2f} GiB • Trống: {free / 2**30:.2f} GiB • {extra}')
                else:
                    core.extract(url, destination, emit, self.stop)
            except core.Cancelled:
                emit(state='stopped', message='Đã dừng. Các file hoàn tất và file đang dở được giữ lại.')
            except Exception as exc:
                emit(state='error', message=readable_error(exc))
            finally:
                self.events.put({'state': 'idle'})
        threading.Thread(target=worker, daemon=True).start()

    def cancel(self):
        self.stop.set()
        self.message.set('Đang dừng sau khi yêu cầu mạng hiện tại kết thúc; giữ các file đã ghi…')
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
                    message = 'Hoàn tất. Các file đã được kiểm tra CRC.'
                self.message.set(message)
                if 'details' in data: self.details.set(data['details'])
                elif state == 'recovering': self.details.set('Đang đọc lại và đối chiếu phần file dở; % tổng có thể chưa tăng trong bước này.')
                elif state == 'checking': self.details.set('Đang kiểm tra dữ liệu và CRC của các file đã có.')
                elif state == 'downloading': self.details.set('Đang tải và giải nén trực tiếp vào thư mục đã chọn.')
                elif state == 'error': self.details.set('Bạn có thể đổi link và tiếp tục với cùng thư mục. File hoàn tất được giữ nguyên.')
                total, done = data.get('total', 0), data.get('done', 0)
                if total:
                    percent = min(100, 100 * done / total)
                    self.total_progress['value'] = percent
                    self.total_text.set(f'{percent:.1f}% • {done / 2**30:.2f} / {total / 2**30:.2f} GiB')
                speed, average, eta = data.get('speed_current', 0), data.get('speed', 0), data.get('eta')
                remaining = f'{int(eta // 3600)} giờ {int(eta % 3600 // 60)} phút' if eta else '—'
                self.speed_text.set(f'Hiện tại: {speed / 2**20:.1f} MiB/s     Trung bình: {average / 2**20:.1f} MiB/s     Còn lại: {remaining}')
                size, written = data.get('file_total', 0), data.get('file_done', 0)
                self.file_progress['value'] = min(100, 100 * written / size) if size else 0
                self.file_text.set(f'File hiện tại: {written / 2**30:.2f} / {size / 2**30:.2f} GiB')
                if state == 'complete':
                    self.speed_text.set('Hoàn tất • Không có tác vụ tải đang chạy.')
                    self.details.set(f'Thư mục: {self.destination.get()}')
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
        root.update_idletasks()
        result = {'title': root.title(), 'url_blank': app.url.get() == '', 'destination_editable': str(app.destination_entry.cget('state')) == 'normal', 'url_editable': str(app.url_entry.cget('state')) == 'normal', 'version': VERSION}
        if not all(result[k] for k in ('url_blank', 'destination_editable', 'url_editable')): raise AssertionError(result)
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
            messagebox.showerror('ZipStream — Lỗi khởi động', readable_error(exc))
        raise SystemExit(1)
