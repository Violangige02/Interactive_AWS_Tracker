# AWS Study Tracker & Reminder

**Interactive tracker** to help Viola Ngige (and anyone) revise AWS modules daily.

## Features
- Add custom study modules (IAM, EC2, S3, etc.)
- Mark a module as studied and add notes for each day
- View progress history per module
- Set a daily reminder time (system notification or popup)
- Data persists to `tracker.db` (SQLite)

## How to run
1. (Optional) Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # mac/linux
   venv\Scripts\activate     # windows
