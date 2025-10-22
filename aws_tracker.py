"""
aws_tracker.py
Interactive AWS study tracker + reminder (Tkinter + SQLite).
- Run: python aws_tracker.py
- Data saved in tracker.db
"""
import sqlite3
import threading
import time
from datetime import datetime, date
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
import os
import sys

# Try to import plyer for system notifications (optional)
try:
    from plyer import notification
    _HAS_PLYER = True
except Exception:
    _HAS_PLYER = False

DB_PATH = "tracker.db"
DEFAULT_REMINDER_HOUR = 7
DEFAULT_REMINDER_MIN = 0

# -------------------------
# Database helper functions
# -------------------------
def init_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    cur = conn.cursor()
    # modules table: id, name, created_at
    cur.execute("""
        CREATE TABLE IF NOT EXISTS modules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            created_at TEXT NOT NULL
        )
    """)
    # progress table: id, module_id, date, note, created_at
    cur.execute("""
        CREATE TABLE IF NOT EXISTS progress (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            module_id INTEGER NOT NULL,
            day TEXT NOT NULL,
            note TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(module_id) REFERENCES modules(id)
        )
    """)
    # settings table for reminder time
    cur.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_module(name):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO modules (name, created_at) VALUES (?, ?)",
                    (name.strip(), datetime.utcnow().isoformat()))
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return False, "Module already exists."
    conn.close()
    return True, "Module added."

def list_modules():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, name FROM modules ORDER BY id")
    rows = cur.fetchall()
    conn.close()
    return rows

def log_progress(module_id, day=None, note=""):
    if day is None:
        day = date.today().isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT INTO progress (module_id, day, note, created_at) VALUES (?, ?, ?, ?)",
                (module_id, day, note, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()

def get_progress_for_module(module_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT day, note, created_at FROM progress WHERE module_id = ? ORDER BY day DESC", (module_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def get_last_progress_day(module_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT day FROM progress WHERE module_id = ? ORDER BY day DESC LIMIT 1", (module_id,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else None

def save_setting(key, value):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, str(value)))
    conn.commit()
    conn.close()

def load_setting(key, default=None):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT value FROM settings WHERE key = ?", (key,))
    row = cur.fetchone()
    conn.close()
    return row[0] if row else default

# -------------------------
# Notification & scheduler
# -------------------------
class ReminderThread(threading.Thread):
    """Background thread that checks time and fires daily reminder once per day."""
    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self._stop = threading.Event()

    def stop(self):
        self._stop.set()

    def run(self):
        # loop and check every 30 seconds
        last_sent_date = None
        while not self._stop.is_set():
            try:
                h = int(load_setting("reminder_hour", DEFAULT_REMINDER_HOUR))
                m = int(load_setting("reminder_min", DEFAULT_REMINDER_MIN))
            except Exception:
                h, m = DEFAULT_REMINDER_HOUR, DEFAULT_REMINDER_MIN
            now = datetime.now()
            # if current time matches and not yet sent for today
            if now.hour == h and now.minute == m:
                today_str = date.today().isoformat()
                if last_sent_date != today_str:
                    self.notify_user()
                    last_sent_date = today_str
            time.sleep(30)

    def notify_user(self):
        title = "AWS Study Reminder"
        body = "Time to revise your AWS module. Open the Tracker and mark today's progress."
        if _HAS_PLYER:
            try:
                notification.notify(title=title, message=body, timeout=8)
                return
            except Exception:
                pass
        # fallback: use Tk popup via app reference (run on mainloop using event)
        try:
            self.app.root.after(0, lambda: messagebox.showinfo(title, body))
        except Exception:
            print("[Reminder] " + body)

# -------------------------
# GUI App
# -------------------------
class TrackerApp:
    def __init__(self, root):
        self.root = root
        root.title("AWS Study Tracker ✦ Viola Ngige")
        root.geometry("800x520")
        # frame layout
        self.mainframe = ttk.Frame(root, padding="12 12 12 12")
        self.mainframe.pack(fill=tk.BOTH, expand=True)

        # Modules list
        left_frame = ttk.Frame(self.mainframe)
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0,10))

        ttk.Label(left_frame, text="Study Modules", font=("Segoe UI", 11, "bold")).pack(anchor=tk.W)
        self.module_listbox = tk.Listbox(left_frame, width=40, height=20)
        self.module_listbox.pack(pady=6)
        self.module_listbox.bind("<<ListboxSelect>>", self.on_select_module)

        btn_frame = ttk.Frame(left_frame)
        btn_frame.pack(fill=tk.X, pady=(6,0))
        ttk.Button(btn_frame, text="Add Module", command=self.add_module_dialog).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Remove Module", command=self.remove_module).pack(side=tk.LEFT, padx=4)
        ttk.Button(btn_frame, text="Mark Studied", command=self.mark_studied).pack(side=tk.LEFT, padx=4)

        # Right side: details & settings
        right_frame = ttk.Frame(self.mainframe)
        right_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        ttk.Label(right_frame, text="Module Details", font=("Segoe UI", 11, "bold")).pack(anchor=tk.W)
        self.details_text = tk.Text(right_frame, height=10, wrap=tk.WORD)
        self.details_text.pack(fill=tk.X, pady=6)

        # Progress list
        ttk.Label(right_frame, text="Progress History", font=("Segoe UI", 11, "bold")).pack(anchor=tk.W, pady=(8,0))
        self.progress_tree = ttk.Treeview(right_frame, columns=("date", "note"), show="headings", height=8)
        self.progress_tree.heading("date", text="Date")
        self.progress_tree.heading("note", text="Note")
        self.progress_tree.column("date", width=100)
        self.progress_tree.column("note", width=500)
        self.progress_tree.pack(fill=tk.BOTH, pady=6)

        # Reminder settings
        reminder_frame = ttk.Frame(right_frame)
        reminder_frame.pack(fill=tk.X, pady=(10,0))
        ttk.Label(reminder_frame, text="Daily Reminder Time (24h HH:MM):").pack(side=tk.LEFT, padx=(0,8))
        self.reminder_var = tk.StringVar()
        h = load_setting("reminder_hour", DEFAULT_REMINDER_HOUR)
        m = load_setting("reminder_min", DEFAULT_REMINDER_MIN)
        self.reminder_var.set(f"{int(h):02d}:{int(m):02d}")
        self.reminder_entry = ttk.Entry(reminder_frame, width=8, textvariable=self.reminder_var)
        self.reminder_entry.pack(side=tk.LEFT)
        ttk.Button(reminder_frame, text="Save", command=self.save_reminder_time).pack(side=tk.LEFT, padx=6)

        # Quick add sample modules
        sample_frame = ttk.Frame(left_frame)
        sample_frame.pack(fill=tk.X, pady=(10,0))
        ttk.Button(sample_frame, text="Add AWS Samples", command=self.add_sample_modules).pack(fill=tk.X)

        # status bar
        self.status_var = tk.StringVar()
        self.status_var.set("Ready")
        status = ttk.Label(root, textvariable=self.status_var, relief=tk.SUNKEN, anchor=tk.W)
        status.pack(side=tk.BOTTOM, fill=tk.X)

        # load modules
        self.load_modules_into_list()

        # Start reminder thread
        self.reminder_thread = ReminderThread(self)
        self.reminder_thread.start()

    def set_status(self, text):
        self.status_var.set(text)

    def add_sample_modules(self):
        samples = [
            "AWS: IAM - Users, Roles, Policies",
            "AWS: EC2 - Instances & Security Groups",
            "AWS: S3 - Buckets & Policies",
            "AWS: CloudWatch - Logs & Alarms",
            "AWS: RDS - Databases & Connections",
            "AWS: VPC - Subnets & Routing",
        ]
        for s in samples:
            add_module(s)
        self.load_modules_into_list()
        self.set_status("Sample modules added.")

    def load_modules_into_list(self):
        self.module_listbox.delete(0, tk.END)
        rows = list_modules()
        for r in rows:
            self.module_listbox.insert(tk.END, f"{r[0]}: {r[1]}")
        self.set_status(f"{len(rows)} modules loaded.")

    def on_select_module(self, event):
        sel = self.module_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        text = self.module_listbox.get(idx)
        module_id = int(text.split(":")[0])
        # show details and progress
        self.details_text.delete("1.0", tk.END)
        last = get_last_progress_day(module_id)
        if last:
            self.details_text.insert(tk.END, f"Last studied: {last}\n")
        else:
            self.details_text.insert(tk.END, "No study record yet.\n")
        self.details_text.insert(tk.END, "\nNotes:\n")
        rows = get_progress_for_module(module_id)
        self.progress_tree.delete(*self.progress_tree.get_children())
        for day, note, created in rows:
            self.progress_tree.insert("", tk.END, values=(day, note or ""))

    def add_module_dialog(self):
        name = simpledialog.askstring("Add Module", "Enter module name (e.g., 'AWS: EC2 - Instances')", parent=self.root)
        if not name:
            return
        ok, msg = add_module(name)
        if not ok:
            messagebox.showwarning("Add Module", msg)
        self.load_modules_into_list()

    def remove_module(self):
        sel = self.module_listbox.curselection()
        if not sel:
            messagebox.showwarning("Remove Module", "Select a module first.")
            return
        idx = sel[0]
        text = self.module_listbox.get(idx)
        module_id = int(text.split(":")[0])
        confirm = messagebox.askyesno("Remove Module", "Are you sure you want to remove this module? (This will not delete progress log)")
        if confirm:
            conn = sqlite3.connect(DB_PATH)
            cur = conn.cursor()
            cur.execute("DELETE FROM modules WHERE id = ?", (module_id,))
            conn.commit()
            conn.close()
            self.load_modules_into_list()
            self.set_status("Module removed.")

    def mark_studied(self):
        sel = self.module_listbox.curselection()
        if not sel:
            messagebox.showwarning("Mark Studied", "Select a module first.")
            return
        idx = sel[0]
        text = self.module_listbox.get(idx)
        module_id = int(text.split(":")[0])
        note = simpledialog.askstring("Progress Note", "Optional: add a short note for today's study (or leave blank):", parent=self.root)
        log_progress(module_id, day=date.today().isoformat(), note=note or "")
        self.on_select_module(None)
        self.set_status("Progress recorded for today.")

    def save_reminder_time(self):
        val = self.reminder_var.get().strip()
        if ":" not in val:
            messagebox.showerror("Invalid time", "Please use HH:MM 24-hour format.")
            return
        h_str, m_str = val.split(":", 1)
        try:
            h = int(h_str); m = int(m_str)
            if not (0 <= h < 24 and 0 <= m < 60):
                raise ValueError
        except ValueError:
            messagebox.showerror("Invalid time", "Please use valid 24-hour time.")
            return
        save_setting("reminder_hour", str(h))
        save_setting("reminder_min", str(m))
        self.set_status(f"Reminder time saved: {h:02d}:{m:02d}")

    def close(self):
        # stop thread
        try:
            self.reminder_thread.stop()
        except Exception:
            pass
        self.root.destroy()

# -------------------------
# Run App
# -------------------------
def main():
    init_db()
    root = tk.Tk()
    app = TrackerApp(root)
    # handle close gracefully
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()

if __name__ == "__main__":
    main()
