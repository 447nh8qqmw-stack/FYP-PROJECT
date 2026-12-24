# PSM project: SISTEM PERSAMAAN PSM BERDASARKAN TAJUK, KATEGORI, DAN ABSTRAK MENGGUNAKAN KAEDAH TF-IDF dan SENTENCEBERT

This package covers the first stage only: the SQLite database (`psm.db`) and the OCR tool you will use to collect real historical PSM abstracts. There is no web interface, no TF-IDF and no Sentence-BERT yet. The OCR tool is a separate data collection aid and has no place in the final system.

## What is in the folder

```
PSM_Project/
  README.md                  this file
  requirements.txt           packages for the database and OCR tool
  requirements-nlp.txt       packages for later (TF-IDF, SBERT); do not install yet
  Run_OCR_Tool.bat           double-click launcher for the OCR tool
  data/
    psm.db                   the six-table database (4 categories, no admin, no records)
    backups/                 database backups go here
    exports/                 CSV exports go here
  psm_database/              the shared database code (no OCR in here)
    schema.sql               the six CREATE TABLE statements, indexes and triggers
    config.py                paths, the four categories
    connection.py            opens the database with foreign keys ON, creates it safely
    security.py              password hashing
    accounts.py              admin and student accounts (XOR rule)
    records.py               add, search, edit, delete, duplicate check, CSV, data for NLP
    integrity.py             checks the database against the ERD
    backup.py                verified backups and restore
  ocr_tool/                  the standalone OCR tool (kept apart from the database code)
    app.py                   Streamlit interface
    ocr_engine.py            Tesseract, image preprocessing, PDF reading
    text_utils.py            tidy-up of OCR text, ABSTRAK/ABSTRACT splitting
  scripts/
    init_db.py               create or check psm.db (never deletes anything)
    create_admin.py          create the administrator with a hidden password prompt
    check_db.py              verify schema and integrity
    backup_db.py             make a backup now
    restore_backup.py        restore from a backup (asks for confirmation)
    export_csv.py            export the dataset to CSV
    load_dataset_example.py  shows how TF-IDF and SBERT will read the data later
  tests/                     70 automated tests
  .vscode/                   interpreter and run settings for VS Code
```

## Part 1: one-time setup on Windows

### 1.1 Install the programs

1. Python 3.10 or newer from python.org. On the first installer screen, tick "Add python.exe to PATH".
2. Visual Studio Code, plus the "Python" extension (Extensions icon on the left, search "Python", install the one by Microsoft).
3. Tesseract OCR for Windows (the build from UB Mannheim, linked on the Tesseract GitHub wiki). During the installer, open "Additional language data" and tick **Malay**. English is included already.
4. DB Browser for SQLite, only for looking inside the database.

If you forgot to tick Malay: download `msa.traineddata` from the `tessdata` repository of tesseract-ocr on GitHub and copy it to `C:\Program Files\Tesseract-OCR\tessdata\`. Windows will ask for administrator permission.

To check, open a new Command Prompt and run:

```
"C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
```

The list must include `eng` and `msa`. You do not need to add Tesseract to PATH; the tool looks in the default install folder. If you installed it somewhere else, paste the full path to `tesseract.exe` in the sidebar of the tool (Tesseract OCR section).

### 1.2 Put the project in a good place

Copy the `PSM_Project` folder to something like `C:\FYP\PSM_Project`. Avoid folders that OneDrive syncs (Desktop, Documents in many setups). Sync clients can lock or half-upload an SQLite file while it is being written.

### 1.3 Open it in VS Code

File > Open Folder > choose `PSM_Project`. Click "Yes, I trust the authors" if asked.

### 1.4 Create the virtual environment and install packages

Open the terminal inside VS Code with Terminal > New Terminal (or Ctrl+`). It opens in the project folder. Run these one at a time:

```
py -m venv .venv
.venv\Scripts\Activate.ps1
```

If PowerShell says scripts are disabled, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, answer Y, and repeat the activate line. Another way out is to switch the terminal to Command Prompt (the dropdown next to the + button) and use `.venv\Scripts\activate.bat`.

When it works, the prompt starts with `(.venv)`. If VS Code pops up "We noticed a new environment", click Yes. Otherwise press Ctrl+Shift+P, type "Python: Select Interpreter" and pick the one inside `.venv`.

Then install:

```
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 1.5 Check the database

The included `data/psm.db` already has the six tables and the four categories. Run:

```
python scripts/check_db.py
```

You should see 4 rows in KATEGORI, 0 in the others, then "Schema check: OK" and "Integrity check: OK".

If you ever need a brand new file, rename the old one in File Explorer (never delete it) and run `python scripts/init_db.py`. That script only creates what is missing and cannot overwrite your data.

### 1.6 Create the administrator

Every record in REKOD_PSM must belong to a Pentadbir, so you need one account before you can save anything. Run this in the VS Code terminal (not with the "Run Python File" button, because the password prompt needs a real terminal):

```
python scripts/create_admin.py
```

It asks for your name, e-mail, staff number and a password (at least 10 characters). Nothing is shown while you type the password, which is normal. Only a salted hash is stored. Administrator accounts can be created only by this script, not by the OCR tool and not by a student registration.

### 1.7 Run the tests

```
python -m unittest discover -s tests -v
```

They use temporary databases and never touch `data/psm.db`. Run them once on your laptop; the result should be `OK`. If some tests say "skipped", read the reason next to them (for example, Tesseract not found).

## Part 2: using the OCR tool

Start it with:

```
streamlit run ocr_tool/app.py
```

or double-click `Run_OCR_Tool.bat`. The browser opens at http://localhost:8501. If Streamlit asks for an e-mail address in the terminal the first time, just press Enter. Stop the tool with Ctrl+C in the terminal.

### Adding a record

1. Photograph or scan the abstract pages. Keep the page flat, well lit, without shadows, and fill the frame with the page. Use the original photo, not a screenshot or a chat-app copy, because compression hurts OCR.
2. On page "1. Add record (OCR)", upload the pictures or the PDF. For a long PDF, type the pages you want in "PDF pages to read" (for example `12-14`).
3. Pick the language (Malay + English is the default), then click Run OCR.
4. For each page, check the text, fix mistakes, and say what the page is. "Auto" works when the page has an ABSTRAK or ABSTRACT heading, or when the language is clear. Otherwise choose Malay or English yourself.
5. Click "Copy selected text into the form below".
6. In Step 2, type the title exactly as printed, choose the category, enter the year if it is shown, and read both abstracts against the printed report.
7. Tick the verification box and click "Save verified record".

If the OCR is poor, try these in order: rotate the picture, change the layout mode to 6, tick Sharpen, tick Black and white. You can also skip OCR for any field and type it by hand.

The tool blocks exact duplicate titles and identical abstracts. A very similar title only gives a warning that you must confirm. Records with only one abstract need an extra tick, so you do not save half a record by accident.

### Other pages

- "2. Browse, search and edit": search the title and both abstracts, filter by category or year, open a record and edit it. There is no delete button on purpose.
- "3. Export CSV and backup": makes a CSV (UTF-8 with BOM so Excel shows Malay text properly) and a verified backup. A daily automatic backup is also made when you open the tool and the database has records.
- "4. Database check": runs the same checks as `check_db.py`.

The sidebar shows progress towards 10 records per category.

### Looking at the data in DB Browser

Open DB Browser for SQLite, then File > Open Database > `data\psm.db`. Browsing is fine while the tool is running. Avoid editing cells there while the tool is open, and do not leave unsaved changes in DB Browser.

### Backup and restore

```
python scripts/backup_db.py
python scripts/restore_backup.py
python scripts/restore_backup.py data\backups\psm_manual_20261208_101500.db
```

The second command lists backups. The third restores one after you type RESTORE, and first saves a safety copy of the current database. Close the OCR tool before restoring. Also copy the `data` folder to a USB drive or cloud storage from time to time: a backup in the same folder does not protect you if the laptop fails.

## Part 3: how the later stages use the same database

Every later part imports `psm_database` instead of opening the file in its own way. That keeps the foreign key setting, the duplicate rules and the password hashing identical everywhere.

```python
import sys; sys.path.append("..")        # only needed inside a notebooks/ folder
from psm_database import db_session, records

with db_session(readonly=True) as conn:
    archive = records.fetch_archive(conn)   # list of dicts: tajuk, kategori, tahun, abstrak_bm, abstrak_bi
```

- TF-IDF reads `tajuk` (the TAJUK table). Sentence-BERT reads `abstrak_bm` and `abstrak_bi`.
- `scripts/load_dataset_example.py` shows the pattern (install `requirements-nlp.txt` first, scikit-learn only for this example).
- IDs are never reused (AUTOINCREMENT), so a cache of embeddings keyed by `id_rekod_psm` cannot silently attach to a different record after a deletion. When a record is edited or deleted, rebuild its cache entry.
- Nothing from a student check is ever written: there is no table for it.
- The final web application should call `accounts.create_student_account` for registration (the role is fixed to Pelajar and cannot be passed in) and `accounts.verify_login` for login.

## Part 4: what I decided, so you can check it against your ERD

The tables, columns, primary keys, foreign keys, unique keys and cardinalities follow your document. I added only these things:

1. NOT NULL on the columns that must always have a value, and CHECK rules: PERANAN is `Pelajar` or `Pentadbir`; TAHUN is empty or between 1900 and 2100; text fields cannot be blank.
2. EMEL is compared without regard to upper/lower case.
3. `INTEGER PRIMARY KEY AUTOINCREMENT` on every ID. SQLite then creates an internal `sqlite_sequence` table. It is not one of your six tables, and the checker ignores it.
4. The three foreign keys of REKOD_PSM use RESTRICT, so deleting an administrator, category or title cannot silently delete records. Profile rows (PELAJAR, PENTADBIR) are removed together with their account, but an administrator who owns records cannot be deleted.
5. Triggers: a PELAJAR profile only on a Pelajar account, a PENTADBIR profile only on a Pentadbir account, never both (the XOR rule); the PERANAN of an existing account cannot be changed (no promotion to administrator); deleting a REKOD_PSM also removes its TAJUK row so the 1 to 1 relationship stays intact.
6. SQLite cannot demand "at least one profile" for each account, or "at least one record" for each title, at the moment a row is inserted. The code creates account plus profile, and title plus record, inside one transaction, and `check_db.py` reports any exception.
7. Duplicate protection is done in the code, not with a UNIQUE rule on TAJUK, because your ERD does not list one.
8. TAHUN and both abstracts may be empty in the database, because your document says the year is "if available" and some reports may lack one abstract. The OCR tool asks for both abstracts by default.

Please confirm or change two things:

- The four category descriptions (`DESKRIPSI_KATEGORI`) are my own short wording because your document gives only the names. Edit them in `psm_database/config.py` before first use or later in DB Browser, to match JSK's definitions.
- The year range 1900 to 2100.

## Part 5: test status

I ran everything below on Linux (Python 3.12, SQLite 3.45, Tesseract 5.3, Streamlit 1.68, PyMuPDF 2.2). All 70 automated tests passed. I could not run anything on Windows.

Tested:

- Creating the database from scratch, running init twice without data loss, schema checked against the ERD (columns, primary keys, foreign keys, unique keys), exactly six tables, four categories, no forbidden student or result tables, an old five-table file is rejected.
- Inserting: TAJUK and REKOD_PSM written together, rolled back on failure, invalid administrator or category rejected, one record per title, year validation.
- Retrieval: joins, search across title and both abstracts, category and year filters, Unicode and multi-line text, counts per category.
- Editing: title and fields updated across both tables, rollback on a bad foreign key, own title allowed, another record's title blocked.
- Foreign key integrity: enforcement is on for every connection, RESTRICT on administrator, category and title, cascade of profiles, XOR triggers, role change blocked, integrity checker.
- Accounts: hashing, login, duplicate e-mail, matric and staff numbers, weak passwords refused, student registration can never create an administrator.
- CSV export (commas, quotes, line breaks, Malay characters, empty year), backups (verified, never overwritten, once a day), restore from a backup, corrupted backup refused, read-only connection.
- OCR on generated pictures in English and Malay, sideways and EXIF-rotated photos, scanned and digital PDFs, page ranges, big-PDF guard, password-protected PDF, bad files.
- The Streamlit app, driven headlessly: loading, saving with the verification rules, form reset, duplicate and near-duplicate handling, copying OCR text into the form, search, editing, CSV and backup buttons, database check page, refusal of a wrong database. The server also started and answered its health check.
- `init_db.py`, `create_admin.py` (hidden password prompt through a pseudo-terminal), `check_db.py`, `backup_db.py`, `export_csv.py` and `restore_backup.py`.
- A TF-IDF fit on titles read through `records.fetch_archive`.

Still needs testing on your laptop:

- Everything above on Windows, especially the installation steps, the virtual environment, `Run_OCR_Tool.bat` and the VS Code launch settings.
- OCR quality on real photographs of your physical PSM reports. My pictures were clean computer-generated text. Real pages with shadows, curved binding and small print will need tuning of the options. Accuracy of the Malay language data on real pages is untested.
- The Malay language pack from the Windows installer (I tested with the Debian package).
- The browser file upload button with real photographs and PDFs. The headless test cannot upload files, so that widget was only checked through the OCR functions it calls.
- Large phone photos: speed and memory on your machine.
- Opening the CSV in your version of Excel.
- DB Browser for SQLite opening the file.
- Sentence-BERT: not tested at all, since it is out of scope for this stage.

## Troubleshooting

| Message or symptom | What to do |
| --- | --- |
| "Tesseract not found" in the sidebar | Install it, or paste the full path of `tesseract.exe` in the sidebar, then click Re-check Tesseract. |
| "Missing Tesseract language pack: msa" | Add `msa.traineddata` as described in 1.1. |
| "This database file does NOT match the six-table ERD" | You are pointing at an old file. Rename it and run `python scripts/init_db.py`. |
| Saving is disabled | The caption above the Save button lists what is missing. |
| `database is locked` | Close DB Browser (or write or revert its changes) and try again. |
| `streamlit` is not recognised | The virtual environment is not active. Run `.venv\Scripts\Activate.ps1` again. |
| PDF has many pages | Fill "PDF pages to read", for example `10-12`. |
