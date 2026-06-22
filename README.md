# Grade-Data-Analyzer

A standalone desktop application for teachers (especially NYC DOE) to consolidate and analyze school assessment data.

**Grade-Data-Analyzer** - Robust data normalization and analytics for grades and assessments.

Built with a strong focus on the **data layer** — it normalizes exports from common sources (STARS/ATS, Google Classroom, Schoology, teacher Excel gradebooks) into a clean, consistent schema.

## Target Schema

One row = one student assessment:

```
student_id, name, grade_level, subject, teacher, term,
assessment_name, score, max_score, date
```

This enables accurate proficiency, growth over time, trends, and filtering.

## Features

- Load demo data or real CSV/Excel files
- Automatic normalization from multiple source formats
- Adjustable thresholds (passing %, at-risk cutoffs)
- Key metrics dashboard (students, assessments, avg score, pass rate, at-risk, subjects)
- Subject/grade breakdowns
- Filterable at-risk list with reasons (low performance + declining trends)
- Grade distribution visualization
- Student drill-down for individual trends over time
- Generate Excel reports (saves locally, no auto-open)

## Quick Start

### Run the Standalone .exe (Windows, no Python required)

Double-click:

```
dist/SchoolDataConsolidator.exe
```

### Run from source

```powershell
cd school_data_consolidator
pip install -r requirements.txt
python school_data_app.py
```

The app starts with realistic synthetic assessment data.

## Loading Your Data

1. Export CSVs or Excel from your systems (PowerSchool, Infinite Campus, Google Classroom, teacher spreadsheets, etc.).
2. Either:
   - Put files in `data/raw/`, or
   - Click "Load Your Data (CSV/Excel)" in the app

The loader handles both long-format (one row per assessment) and wide-format (one row per student with many assessment columns).

## Project Structure

```
school_data_consolidator/
├── school_data_app.py      # Main CustomTkinter GUI
├── data_loader.py          # Core: load + normalize to standard schema
├── metrics.py              # Calculations (avg, pass rate, distribution, growth)
├── flags.py                # At-risk detection (low + declining)
├── dashboard.py            # Reusable view functions
├── core.py                 # Legacy helpers
├── school_data_analyzer.py # Optional CLI version
├── data/
│   └── raw/                # Drop your exports or samples here
├── requirements.txt
└── README.md
```

## Building the Standalone .exe

```powershell
pip install pyinstaller
pyinstaller --onefile --windowed --name "SchoolDataConsolidator" --add-data "core.py;." school_data_app.py
```

The exe will be in `dist/`.

## Notes

- All processing is local. No data leaves your computer.
- Reports are saved to the `reports/` folder (gitignored).
- The project prioritizes a solid data normalization layer so you can combine data from different teachers/sources.

## License

MIT (or add your preferred license when publishing).

---

Built for teachers who need to actually work with messy real-world exports. Feedback and contributions welcome!
