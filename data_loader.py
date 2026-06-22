"""
data_loader.py — Data Layer for School Data Consolidator

Purpose:
- Ingest CSVs (or Excel) from various NYC DOE/common sources:
  * STARS/ATS exports
  * Google Classroom / Schoology grade exports
  * Teacher Excel gradebooks (wide or long)
- Normalize everything to a single canonical schema for analysis.

Target canonical schema (one row = one student assessment/score):
    student_id, name, grade_level, subject, teacher, term,
    assessment_name, score, max_score, date

This enables:
- Accurate proficiency bands (score / max_score)
- Growth tracking over time (date)
- Subject/teacher/grade aggregation
- Trend detection

Usage:
    from data_loader import load_data, normalize_to_schema, generate_synthetic_assessments

    df = load_data("data/raw/")                    # folder of CSVs
    df = normalize_to_schema(raw_df)               # single dataframe
    df = generate_synthetic_assessments(n=50)      # demo data

The loader is source-agnostic and tries to be forgiving with column names.
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Optional, Union

# =============================================================================
# TARGET SCHEMA
# =============================================================================
TARGET_COLUMNS = [
    "student_id", "name", "grade_level", "subject", "teacher",
    "term", "assessment_name", "score", "max_score", "date"
]

# Common column name aliases (case/space/underscore insensitive after normalization)
COLUMN_ALIASES = {
    # identifiers
    "student_id": ["studentid", "id", "student", "sid", "student_number", "student number"],
    "name": ["studentname", "fullname", "student_name", "name", "student name"],
    "grade_level": ["grade", "gradelevel", "grade_level", "yr", "year"],
    
    # context
    "subject": ["subject", "course", "cls", "class_name", "class"],
    "teacher": ["teacher", "instructor", "staff", "teacher_name", "teacher name"],
    "term": ["term", "quarter", "semester", "period", "marking_period", "mp", "qtr"],
    
    # assessment
    "assessment_name": ["assessment", "assignment", "quiz", "test", "exam", 
                        "task", "assignment_name", "assessment_name", "assignment name"],
    "score": ["score", "points", "grade", "rawscore", "earned", "points_earned"],
    "max_score": ["max_score", "max", "total", "possible", "out_of", "max_points", "max points", "points_possible"],
    
    # date
    "date": ["date", "submitted", "due_date", "graded", "timestamp", "due"],
}

# =============================================================================
# HELPERS
# =============================================================================

def _normalize_colnames(df: pd.DataFrame) -> pd.DataFrame:
    """Lowercase, strip, replace spaces/hyphens with underscore."""
    df = df.copy()
    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.lower()
        .str.replace(r"[\s\-]+", "_", regex=True)
        .str.replace(r"[^\w]", "", regex=True)
    )
    return df

def _find_column(df: pd.DataFrame, target: str) -> Optional[str]:
    """Find the best matching column for a target concept using aliases.
    Uses strict matching to avoid 'score' matching 'max_score' etc.
    """
    if target in df.columns:
        return target
    
    aliases = COLUMN_ALIASES.get(target, [target])
    candidates = []
    for col in df.columns:
        for alias in aliases:
            alias_n = alias.replace('_', '').replace(' ', '')
            col_n = col.replace('_', '').replace(' ', '')
            if alias_n == col_n:
                return col
            # only accept if one is clear substring of reasonable length
            if len(alias_n) >= 4 and alias_n in col_n:
                candidates.append((col, 2))
            elif len(col_n) >= 4 and col_n in alias_n:
                candidates.append((col, 1))
    if candidates:
        # prefer stronger matches
        candidates.sort(key=lambda x: -x[1])
        return candidates[0][0]
    return None

def _parse_date(val) -> Optional[pd.Timestamp]:
    """Robust date parsing."""
    if pd.isna(val):
        return None
    try:
        return pd.to_datetime(val, errors="coerce")
    except Exception:
        return None

def _ensure_types(df: pd.DataFrame) -> pd.DataFrame:
    """Coerce types for the canonical schema."""
    df = df.copy()
    
    # IDs and names as string
    for col in ["student_id", "name", "subject", "teacher", "term", "assessment_name"]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().replace("nan", "Unknown")
    
    # Numeric scores
    for col in ["score", "max_score"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    
    # Grade level as int where possible
    if "grade_level" in df.columns:
        df["grade_level"] = pd.to_numeric(df["grade_level"], errors="coerce").fillna(0).astype(int)
    
    # Date
    if "date" in df.columns:
        df["date"] = df["date"].apply(_parse_date)
    
    return df

def _add_missing_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Add any missing target columns with sensible defaults."""
    df = df.copy()
    for col in TARGET_COLUMNS:
        if col not in df.columns:
            if col in ("score", "max_score"):
                df[col] = np.nan
            elif col == "date":
                df[col] = pd.NaT
            else:
                df[col] = "Unknown"
    return df

# =============================================================================
# NORMALIZATION (the heart of the data layer)
# =============================================================================

def normalize_to_schema(df: pd.DataFrame, source_type: str = "auto") -> pd.DataFrame:
    """
    Convert an arbitrary input dataframe into the canonical assessment schema.
    
    source_type hints:
        - "auto" (default): try to detect
        - "long" : already close to target
        - "wide" : one row per student, many assessment columns (teacher gradebook)
        - "google" : typical Google Classroom/Schoology export
    """
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=TARGET_COLUMNS)
    
    df = _normalize_colnames(df)
    
    # Step 1: Map known columns
    col_map = {}
    for target in TARGET_COLUMNS:
        found = _find_column(df, target)
        if found:
            col_map[found] = target
    
    df = df.rename(columns=col_map)
    
    # Step 2: Handle wide format (common teacher Excel)
    # Detect if there are many numeric columns that look like assessments
    numeric_cols = df.select_dtypes(include=[np.number]).columns.tolist()
    assessment_like = [c for c in numeric_cols if any(x in c for x in ["q", "quiz", "test", "hw", "exam", "unit", "mp"])]
    
    if source_type == "wide" or (len(assessment_like) > 2 and "student_id" in df.columns):
        # Melt wide assessments
        id_vars = [c for c in df.columns if c in TARGET_COLUMNS and c not in ["score", "max_score", "assessment_name", "date"]]
        value_vars = assessment_like if assessment_like else numeric_cols[:6]  # limit
        
        if value_vars:
            melted = df.melt(
                id_vars=id_vars,
                value_vars=value_vars,
                var_name="assessment_name",
                value_name="score"
            )
            df = melted
            # Try to derive max_score (assume 100 or look for companion columns)
            if "max_score" not in df.columns:
                df["max_score"] = 100.0
    
    # Step 3: If still missing critical fields, infer
    if "student_id" not in df.columns:
        df["student_id"] = [f"S{10000 + i}" for i in range(len(df))]
    
    if "name" not in df.columns:
        df["name"] = df.get("student_id", "Student")
    
    if "assessment_name" not in df.columns:
        df["assessment_name"] = "Assessment"
    
    if "score" not in df.columns and "avg_grade" in df.columns:  # legacy support
        df["score"] = df["avg_grade"]
        df["max_score"] = 100.0
    
    if "max_score" not in df.columns or df["max_score"].isna().all():
        # Smart default: if scores look like percentages (0-100), use 100
        if "score" in df and df["score"].max() <= 105:
            df["max_score"] = 100.0
        elif "score" in df:
            df["max_score"] = df["score"].max()
        else:
            df["max_score"] = 100.0
    
    if "subject" not in df.columns:
        # Try to recover 'class' or 'course' columns that didn't map perfectly
        for possible in ["class", "course", "cls"]:
            if possible in df.columns:
                df["subject"] = df[possible]
                # Try to extract grade from something like 'Math 8'
                if df["grade_level"].eq(0).all() or "grade_level" not in df.columns:
                    import re
                    grades = df[possible].astype(str).str.extract(r'(\d+)')[0]
                    if grades.notna().any():
                        df["grade_level"] = pd.to_numeric(grades, errors="coerce").fillna(0).astype(int)
                break
        if "subject" not in df.columns:
            df["subject"] = "General"
    
    if "teacher" not in df.columns:
        df["teacher"] = "Teacher"
    
    if "term" not in df.columns:
        df["term"] = "Current"
    
    if "date" not in df.columns or df["date"].isna().all():
        # Spread dates over last 90 days for demo/realism
        base = pd.Timestamp.now() - pd.Timedelta(days=90)
        df["date"] = [base + pd.Timedelta(days=i % 90) for i in range(len(df))]
    
    # Step 4: Final cleanup
    df = _add_missing_columns(df)
    df = df[TARGET_COLUMNS]  # enforce order
    df = _ensure_types(df)
    
    # Drop rows with no usable score
    df = df.dropna(subset=["score"])
    
    return df

# =============================================================================
# HIGH LEVEL LOADING
# =============================================================================

def load_data(source: Union[str, Path, List[str], pd.DataFrame], 
              source_type: str = "auto") -> pd.DataFrame:
    """
    Main entry point.
    
    source can be:
      - path to a CSV/Excel file
      - path to a folder (will load all .csv + .xlsx)
      - list of paths
      - already a DataFrame (will just normalize)
    """
    if isinstance(source, (str, Path)):
        p = Path(source)
        if p.is_dir():
            files = list(p.glob("*.csv")) + list(p.glob("*.xlsx")) + list(p.glob("*.xls"))
            if not files:
                return pd.DataFrame(columns=TARGET_COLUMNS)
            dfs = []
            for f in files:
                try:
                    if f.suffix.lower().startswith(".xls"):
                        dfs.append(pd.read_excel(f))
                    else:
                        dfs.append(pd.read_csv(f))
                except Exception:
                    continue
            if not dfs:
                return pd.DataFrame(columns=TARGET_COLUMNS)
            raw = pd.concat(dfs, ignore_index=True)
        else:
            if p.suffix.lower().startswith(".xls"):
                raw = pd.read_excel(p)
            else:
                raw = pd.read_csv(p)
    elif isinstance(source, list):
        dfs = []
        for item in source:
            dfs.append(load_data(item))
        raw = pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame()
    elif isinstance(source, pd.DataFrame):
        raw = source
    else:
        raise ValueError(f"Unsupported source type: {type(source)}")
    
    return normalize_to_schema(raw, source_type=source_type)

# =============================================================================
# SYNTHETIC DATA (assessment-level, realistic for demo)
# =============================================================================

def generate_synthetic_assessments(n_students: int = 80, seed: int = 42) -> pd.DataFrame:
    """
    Generate realistic long-format assessment data matching the target schema.
    Simulates a mix of classroom assignments + major assessments over a term.
    """
    np.random.seed(seed)
    
    students = []
    for i in range(n_students):
        sid = f"S{10000 + i}"
        name = f"Student {i+1}"
        grade = np.random.choice([6,7,8,9,10,11,12])
        subject = np.random.choice(["Math", "ELA", "Science", "Social Studies"])
        teacher = f"Ms. {chr(65 + (i % 20))}"
        
        students.append({
            "student_id": sid,
            "name": name,
            "grade_level": grade,
            "subject": subject,
            "teacher": teacher
        })
    
    base = pd.DataFrame(students)
    
    records = []
    terms = ["Q1", "Q2"]
    base_date = pd.Timestamp("2025-09-01")
    
    for _, s in base.iterrows():
        # 6-10 assessments per student/subject
        n_assess = np.random.randint(6, 11)
        for j in range(n_assess):
            term = np.random.choice(terms)
            assess_type = np.random.choice(["Quiz", "Homework", "Test", "Project", "Exit Ticket"], 
                                           p=[0.25, 0.35, 0.2, 0.1, 0.1])
            assess_name = f"{assess_type} {j+1}"
            
            # Score distribution (some students struggle)
            if np.random.rand() < 0.15:  # struggling
                score = np.random.normal(55, 15)
            else:
                score = np.random.normal(82, 12)
            score = max(0, min(100, round(score, 1)))
            
            max_score = 100
            days_offset = np.random.randint(0, 90)
            date = base_date + timedelta(days=days_offset)
            
            records.append({
                "student_id": s.student_id,
                "name": s.name,
                "grade_level": s.grade_level,
                "subject": s.subject,
                "teacher": s.teacher,
                "term": term,
                "assessment_name": assess_name,
                "score": score,
                "max_score": max_score,
                "date": date
            })
    
    df = pd.DataFrame(records)
    df["date"] = pd.to_datetime(df["date"])
    return df.sample(frac=1, random_state=seed).reset_index(drop=True)  # shuffle

# =============================================================================
# CONVENIENCE: Load from the project's data/raw folder
# =============================================================================

def load_project_data() -> pd.DataFrame:
    """Convenience wrapper for the standard project data/raw location."""
    from pathlib import Path
    base = Path(__file__).parent / "data" / "raw"
    return load_data(base) if any(base.iterdir()) else generate_synthetic_assessments()
