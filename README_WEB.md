# PSM web system (version 17)

`app.py` is the final web system. It uses the same `data\psm.db` as the standalone OCR tool and reuses the existing `psm_database` code. Version 7 adds one table, PENSYARAH, and the role 'Pensyarah' (supervisor review, 23 Dec 2026). An existing database is upgraded once with `python scripts\migrate_add_pensyarah.py` (backup first, no record deleted).

**Scope change (version 5):** OCR is now also available inside the web system, on the Pentadbir's Tambah Rekod PSM page (as in the PSM1 administrator flowchart: "Import CSV / Muat naik PDF / Gambar"). Update the use case diagram, DFD and system hierarchy to include it. The standalone OCR tool still works and is unchanged.

| Role | Pages |
|---|---|
| Not logged in | Utama, Log Masuk (email, matric number or staff number), Daftar (type decided by email: @alfateh.upnm.edu.my = Pelajar, @upnm.edu.my = Pensyarah), Lupa Kata Laluan |
| Pelajar | Halaman Utama (with the archive list: title + short abstract), Semakan Persamaan (form), Hasil Analisis Persamaan, Log Keluar |
| Pensyarah | Arkib PSM: one page with Cari Tajuk (a record is listed only if its title or abstract has one of the typed words (TF-IDF) or a word from the same group in `psm_similarity\sinonim.py`, e.g. tempahan = reservasi; ordered by a percentage from the title (60%) and abstract (40%); each card shows the matched words and the abstract sentence), Kategori and Tahun filters, full abstracts; Log Keluar |
| Pentadbir | Halaman Utama, Pengurusan Arkib PSM (search, filter, view, edit, delete, CSV export), Tambah Rekod PSM (form, OCR from PDF/image, CSV import), Semakan Persamaan, Log Keluar |

Only Malay abstracts (ABSTRAK_BM) are used in this phase.

## How the similarity check works (PSM1 flowchart, four text pairs)

The student (or admin) fills five fields: Tajuk, Kategori, Objektif, Skop, Konsep. For every historical record with a Malay abstract, four pairs are compared:

| Pair | TF-IDF (same words) | Sentence-BERT (same meaning) |
|---|---|---|
| Tajuk cadangan ↔ Tajuk rekod | fitted on all historical titles | ✓ |
| Objektif ↔ Abstrak BM | fitted on all historical abstracts | ✓ |
| Skop ↔ Abstrak BM | " | ✓ |
| Konsep ↔ Abstrak BM | " | ✓ |

```
Each pair:        S_pair      = 0.4 × TF-IDF + 0.6 × Sentence-BERT     (method weights)
Content:          S_kandungan = (S_objektif + S_skop + S_konsep) / 3
Overall:          S_akhir     = 0.4 × S_tajuk + 0.6 × S_kandungan       (field weights)
```

All scores are cosine similarities limited to 0–1. All categories are compared; if two records have the same overall score, the one in the selected category comes first. Up to five records are shown.

Sentence-BERT is `paraphrase-multilingual-MiniLM-L12-v2` (pretrained, not trained). Because it works across Malay and English, title pairs such as "aliran optik" / "optical flow" and "reservasi" / "tempahan" get credit even though TF-IDF sees different words. Long abstracts are split into chunks of at most 80 words, so nothing is cut off.

**What users see**
- Pelajar: the overall percentage, and the sentence of the old abstract closest in meaning to their whole content (objektif, skop and konsep together), plus the full abstract.
- Pentadbir: the same, plus "Butiran skor" with TF-IDF, Sentence-BERT and hybrid scores for all four pairs (for testing and evaluation).

The proposal and the results stay only in the browser session. They are never saved to the database or to files, and Log Keluar clears them.

When a record is added, edited or deleted (in the web system or the OCR tool), the next check notices it automatically: both TF-IDF models are re-fitted, and only new or edited titles and abstracts are embedded again. The embedding cache is in `model_cache\` and holds historical titles and abstracts only.

## New and changed files

```
app.py                         (changed)
Run_Web_System.bat
README_WEB.md                  (this file)
assets\README.txt
web_ui\                        (services, session, components, styles,
                                authentication, pages changed;
                                similarity.py and archive.py new)
psm_similarity\                (new) __init__.py, config.py, text.py, engine.py
scripts\check_similarity.py    (new) test SBERT from the terminal
tests\test_web_services.py     (changed)
tests\test_web_app.py          (changed)
tests\test_similarity_engine.py (new)
```

The ZIP contains no `.db` file and none of the original project files, so it cannot overwrite your dataset or the OCR tool.

## Step 1: back up your database

Open `PSM_Project` in VS Code, open a terminal (Terminal > New Terminal) and activate the environment:

```
.venv\Scripts\Activate.ps1
python scripts\backup_db.py
```

## Step 2: copy the files

1. Right-click `PSM_Web_Update_v17.zip` > Extract All, to a temporary folder.
2. Copy everything inside it into `PSM_Project`.
3. Windows will ask about the files from the earlier versions. Choose **Replace the files in the destination**.
4. The old embedding cache in `model_cache` is detected as outdated and rebuilt automatically; you do not need to delete it.

If you had already copied your own `psm_similarity` folder (from PSM_NLP_17) into `PSM_Project`, rename it first (for example to `psm_similarity_old`) so it is not replaced.

## Step 3: install the NLP packages (once)

```
pip install -r requirements-nlp.txt
```

This installs scikit-learn, NumPy and sentence-transformers (which brings PyTorch, a large download). Wait until it finishes.

## Step 4: download and test Sentence-BERT (once)

```
python scripts\check_similarity.py
```

The first run downloads the model (about 470 MB, needs internet). It prints the top 5 for an example proposal, then compares some title pairs with TF-IDF and Sentence-BERT, including the "aliran optik" / "optical flow" titles in your archive and "reservasi" / "tempahan". You can try your own title:

```
python scripts\check_similarity.py "Sistem Pemantauan Parkir Pintar"
```

If this works, the web system will work too.

## Step 5: run the web system

Double-click `Run_Web_System.bat`, or in the terminal:

```
streamlit run app.py --theme.base=light
```

Open `http://localhost:8501`. Stop with Ctrl+C.

## Step 6: what to try

1. **Daftar** a student account. After registering, the matric number is already filled in on the Log Masuk page.
2. **Log Masuk** with the matric number or the email.
3. **Semakan Persamaan**: fill the five fields and click Semak Persamaan. The first check takes longer because the model is loaded.
4. On **Hasil Analisis Persamaan**: open Lihat Abstrak Penuh, then try Ubah Cadangan (your input is kept) and Semakan Baharu (input cleared).
5. **Log Keluar**, then log in as the administrator: try Pengurusan Arkib PSM (search "parkir", filter by category, Lihat, Sunting, Padam) and Tambah Rekod PSM.

## Tambah Rekod PSM: three ways

Choose at the top of the page:

1. **Isi Borang**: type or paste the title, category, year and Malay abstract.
2. **Muat Naik PDF / Gambar (OCR)**: upload photos or a PDF of the abstract page, click Ekstrak Teks, correct the Malay text, then click Masukkan ke Borang. The text goes into the form; complete the title, category and year and click Simpan Rekod. Nothing is saved without this review. Uploaded files and OCR text are kept in memory only.
3. **Import CSV**: download the template, fill it in Excel (columns TAJUK, KATEGORI, TAHUN, ABSTRAK_BM, optional ABSTRAK_BI), save as "CSV UTF-8", upload. Every row is checked first (empty fields, category name, year, abstract length, duplicates in the archive and in the file, near-identical titles). Only rows marked "Sedia diimport" are saved (plus "Amaran" rows if you tick the box), after a verified backup `psm_sebelum_import_<date>.db`.

OCR needs Tesseract with the Malay language on the computer running the web system (the same install as the standalone OCR tool). If the Malay pack (`msa`) is missing, the page says so. To check: `"C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs` must list `msa` and `eng`.

## Forgotten password

**Students:** on Log Masuk, click "Lupa kata laluan?". Enter the matric number, email and full name exactly as registered, then a new password. The same error is shown whichever detail is wrong, so the page does not reveal which accounts exist. Limitation to mention in the thesis: without an email server, anyone who knows all three details of a student could reset that student's password.

**Administrator (or any account)**, from the VS Code terminal:

```
python scripts\reset_password.py
```

Type the e-mail or matric number, confirm, then type the new password twice (nothing is shown while typing).

## Dataset protection

- Before the first add or edit each day, an automatic backup goes to `data\backups\psm_auto_<date>.db`.
- Before **every** deletion, a verified backup `psm_sebelum_padam_<date>.db` is made. If the backup fails, nothing is deleted.
- Deleting needs a tick in a confirmation box.
- Duplicate titles and duplicate Malay abstracts are blocked. Near-identical titles need an extra tick.
- English abstracts already in a record are kept unchanged when the record is edited.

## Input checks on the form

Every field is required. The title needs at least 3 words, and Objektif, Skop and Konsep at least 5 words each. Text that clearly looks random ("asdfgh qwerty", "aaaaaa", the same word repeated, mostly numbers) is rejected. These checks catch obvious cases only; they cannot detect every meaningless text.

## Tests

```
python -m unittest tests.test_web_services tests.test_similarity_engine tests.test_record_import tests.test_web_app -v
```

To also run one interface test with the real Sentence-BERT model:

```
$env:PSM_TEST_SBERT="1"; python -m unittest tests.test_web_app -v
```

All tests use temporary databases.

## Settings (for evaluation, not visible to users)

`psm_similarity\config.py`: method weights `weight_tfidf` / `weight_sbert` (0.40 / 0.60), field weights `weight_title` / `weight_content` (0.40 / 0.60), `top_k` (5), `same_category_only` (False), `use_english_abstract` (False), `chunk_max_words` (80). Pensyarah Cari Tajuk: `search_weight_tfidf` / `search_weight_sbert` (0.30 / 0.70), `search_weight_title` / `search_weight_abstract` (0.60 / 0.40), synonym groups in `psm_similarity\sinonim.py` (check with `python scripts\check_title_search.py "sistem tempahan"`), `search_generic_ratio` 0.40. All weights and limits are provisional until evaluated.

## Problems

| Message | What to do |
|---|---|
| "Pakej sentence-transformers belum dipasang" | Step 3. |
| "Model Sentence-BERT ... tidak dapat dimuatkan" | Check the internet connection for the first download, then run Step 4 again. |
| "Fail pangkalan data tidak dijumpai" | `data\psm.db` is missing; run `python scripts\check_db.py`. |
| Page looks dark | Use `Run_Web_System.bat` or add `--theme.base=light`. |
| Logo not showing | Name it exactly `assets\logo.png`. |
