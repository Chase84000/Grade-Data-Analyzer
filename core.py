"""
core.py - Shared logic for School Data Consolidator

Contains:
- Configuration (thresholds)
- Synthetic data generator
- Real data loader (folder-based)
- Metrics computation
- At-risk helper
- Excel report exporter

Both the CLI analyzer and the Streamlit dashboard import from here.
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime

# =============================================================================
# CONFIGURATION (shared)
# =============================================================================
PASSING_THRESHOLD = 60
CHRONIC_ABSENT_THRESHOLD = 0.10
AT_RISK_GRADE = 65
AT_RISK_ATTEND = 85

BASE_DIR = Path(__file__).parent
REPORTS_DIR = BASE_DIR / "reports"
DATA_DIR = BASE_DIR / "data" / "raw"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)


# =============================================================================
# DATA GENERATION + LOADING
# =============================================================================

def generate_synthetic_data(n_students: int = 120, seed: int = 42) -> pd.DataFrame:
    """Create realistic synthetic student data for demo and testing."""
    np.random.seed(seed)

    grades = [6, 7, 8, 9, 10, 11, 12]
    genders = ["F", "M", "Other"]
    ethnicities = ["White", "Black", "Hispanic", "Asian", "Other"]

    data = []
    for i in range(n_students):
        sid = f"S{10000 + i}"
        grade = np.random.choice(grades)
        gender = np.random.choice(genders, p=[0.48, 0.48, 0.04])
        eth = np.random.choice(ethnicities, p=[0.45, 0.20, 0.25, 0.07, 0.03])

        base_attend = np.random.normal(92, 8)
        attendance_pct = max(55, min(100, base_attend))
        total_days = 180
        days_absent = int(round(total_days * (100 - attendance_pct) / 100))
        days_present = total_days - days_absent

        base_grade = 75 + (attendance_pct - 85) * 0.6 + np.random.normal(0, 12)
        avg_grade = max(35, min(100, base_grade))

        incidents = np.random.poisson(0.4)

        data.append({
            "student_id": sid,
            "grade_level": grade,
            "gender": gender,
            "ethnicity": eth,
            "attendance_pct": round(attendance_pct, 1),
            "days_present": days_present,
            "total_days": total_days,
            "avg_grade": round(avg_grade, 1),
            "incidents": incidents,
            "subject": np.random.choice(["Math", "ELA", "Science", "Social Studies"]),
        })

    df = pd.DataFrame(data)

    # Seed some realistic at-risk students
    at_risk_idx = df.sample(min(12, len(df))).index
    df.loc[at_risk_idx, "attendance_pct"] = df.loc[at_risk_idx, "attendance_pct"].apply(lambda x: max(60, x - 18))
    df.loc[at_risk_idx, "avg_grade"] = df.loc[at_risk_idx, "avg_grade"].apply(lambda x: max(40, x - 20))

    return df


def load_real_data(data_dir: Path | None = None) -> pd.DataFrame | None:
    """Load CSVs/XLSX from data/raw/ (or provided dir) and consolidate."""
    if data_dir is None:
        data_dir = DATA_DIR

    csv_files = list(data_dir.glob("*.csv")) + list(data_dir.glob("*.xlsx"))

    if not csv_files:
        return None

    dfs = []
    for f in csv_files:
        if f.suffix == ".csv":
            dfs.append(pd.read_csv(f))
        else:
            dfs.append(pd.read_excel(f))

    if len(dfs) == 1:
        df = dfs[0]
    else:
        df = dfs[0]
        for other in dfs[1:]:
            if "student_id" in df.columns and "student_id" in other.columns:
                df = df.merge(other, on="student_id", how="outer", suffixes=("", "_dup"))

    # Standardize
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    col_map = {
        "studentid": "student_id", "id": "student_id",
        "grade": "grade_level", "gradelevel": "grade_level",
        "attendance": "attendance_pct", "percent_attendance": "attendance_pct",
        "averagegrade": "avg_grade", "grade_avg": "avg_grade", "score": "avg_grade",
    }
    df = df.rename(columns=col_map)

    if "student_id" not in df.columns:
        df["student_id"] = [f"S{i:05d}" for i in range(len(df))]

    # Defaults
    if "attendance_pct" not in df.columns:
        if "days_present" in df.columns and "total_days" in df.columns:
            df["attendance_pct"] = (df["days_present"] / df["total_days"] * 100).round(1)
        else:
            df["attendance_pct"] = 92.0

    for col, default in [
        ("avg_grade", 75.0),
        ("grade_level", 8),
        ("gender", "Unknown"),
        ("ethnicity", "Unknown"),
        ("incidents", 0),
        ("subject", "All"),
    ]:
        if col not in df.columns:
            df[col] = default

    df["attendance_pct"] = pd.to_numeric(df["attendance_pct"], errors="coerce").fillna(90)
    df["avg_grade"] = pd.to_numeric(df["avg_grade"], errors="coerce").fillna(75)
    df["grade_level"] = pd.to_numeric(df["grade_level"], errors="coerce").fillna(8).astype(int)

    return df


def standardize_uploaded_df(df: pd.DataFrame) -> pd.DataFrame:
    """Standardize a user-uploaded DataFrame (used by dashboard)."""
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    col_map = {
        "studentid": "student_id", "id": "student_id",
        "grade": "grade_level", "gradelevel": "grade_level",
        "attendance": "attendance_pct", "percent_attendance": "attendance_pct",
        "averagegrade": "avg_grade", "grade_avg": "avg_grade", "score": "avg_grade",
    }
    df = df.rename(columns=col_map)

    if "student_id" not in df.columns:
        df["student_id"] = [f"S{i:05d}" for i in range(len(df))]

    if "attendance_pct" not in df.columns:
        if "days_present" in df.columns and "total_days" in df.columns:
            df["attendance_pct"] = (df["days_present"] / df["total_days"] * 100).round(1)
        else:
            df["attendance_pct"] = 92.0

    for col, default in [
        ("avg_grade", 75.0), ("grade_level", 8),
        ("gender", "Unknown"), ("ethnicity", "Unknown"),
        ("incidents", 0), ("subject", "All"),
    ]:
        if col not in df.columns:
            df[col] = default

    df["attendance_pct"] = pd.to_numeric(df["attendance_pct"], errors="coerce").fillna(90.0)
    df["avg_grade"] = pd.to_numeric(df["avg_grade"], errors="coerce").fillna(75.0)
    df["grade_level"] = pd.to_numeric(df["grade_level"], errors="coerce").fillna(8).astype(int)

    return df


# =============================================================================
# METRICS + HELPERS
# =============================================================================

def compute_metrics(df: pd.DataFrame, 
                    passing: int = PASSING_THRESHOLD,
                    chronic_thresh: float = CHRONIC_ABSENT_THRESHOLD,
                    at_risk_grade: int = AT_RISK_GRADE,
                    at_risk_attend: int = AT_RISK_ATTEND) -> dict:
    """Compute all core education metrics. Thresholds are customizable."""
    metrics = {}
    df = df.copy()

    # Attendance
    metrics["avg_attendance"] = float(df["attendance_pct"].mean())
    chronic_cutoff = 100 - (chronic_thresh * 100)
    df["is_chronic"] = df["attendance_pct"] < chronic_cutoff
    metrics["chronic_absent_rate"] = float(df["is_chronic"].mean() * 100)
    metrics["chronic_absent_count"] = int(df["is_chronic"].sum())

    # Academic
    metrics["avg_grade"] = float(df["avg_grade"].mean())
    metrics["pass_rate"] = float((df["avg_grade"] >= passing).mean() * 100)
    metrics["failing_count"] = int((df["avg_grade"] < passing).sum())

    # At-risk (uses the provided thresholds)
    df["at_risk"] = (df["avg_grade"] < at_risk_grade) & (df["attendance_pct"] < at_risk_attend)
    metrics["at_risk_count"] = int(df["at_risk"].sum())
    metrics["at_risk_pct"] = float(df["at_risk"].mean() * 100)

    # Behavior
    if "incidents" in df.columns:
        metrics["avg_incidents"] = float(df["incidents"].mean())
        metrics["students_with_incidents"] = int((df["incidents"] > 0).sum())

    # Correlation
    if len(df) > 5:
        corr = df["attendance_pct"].corr(df["avg_grade"])
        metrics["attendance_grade_corr"] = round(float(corr), 3) if not np.isnan(corr) else 0.0
    else:
        metrics["attendance_grade_corr"] = 0.0

    # Group breakdowns
    metrics["by_grade"] = (
        df.groupby("grade_level")
        .agg(avg_grade=("avg_grade", "mean"), avg_att=("attendance_pct", "mean"), n=("student_id", "count"))
        .round(1)
        .reset_index()
    )

    if "ethnicity" in df.columns and df["ethnicity"].nunique() > 1:
        metrics["by_ethnicity"] = (
            df.groupby("ethnicity")
            .agg(avg_grade=("avg_grade", "mean"), avg_att=("attendance_pct", "mean"), n=("student_id", "count"))
            .round(1)
            .reset_index()
        )

    if "gender" in df.columns:
        metrics["by_gender"] = (
            df.groupby("gender")
            .agg(avg_grade=("avg_grade", "mean"), avg_att=("attendance_pct", "mean"), n=("student_id", "count"))
            .round(1)
            .reset_index()
        )

    metrics["_enriched_df"] = df
    return metrics


def get_at_risk_students(df: pd.DataFrame) -> pd.DataFrame:
    """Return filtered at-risk students table."""
    if "at_risk" not in df.columns:
        return pd.DataFrame()
    at_risk = df[df["at_risk"]].copy()
    cols = ["student_id", "grade_level", "avg_grade", "attendance_pct"]
    for extra in ["ethnicity", "gender", "incidents", "subject"]:
        if extra in at_risk.columns:
            cols.append(extra)
    return at_risk[cols].sort_values(["avg_grade", "attendance_pct"])


def filter_dataframe(df: pd.DataFrame, 
                     grades: list | None = None,
                     ethnicities: list | None = None,
                     genders: list | None = None,
                     only_at_risk: bool = False) -> pd.DataFrame:
    """Apply UI filters to the dataframe."""
    filtered = df.copy()
    if grades and len(grades) > 0:
        filtered = filtered[filtered["grade_level"].isin(grades)]
    if ethnicities and len(ethnicities) > 0 and "ethnicity" in filtered.columns:
        filtered = filtered[filtered["ethnicity"].isin(ethnicities)]
    if genders and len(genders) > 0 and "gender" in filtered.columns:
        filtered = filtered[filtered["gender"].isin(genders)]
    if only_at_risk and "at_risk" in filtered.columns:
        filtered = filtered[filtered["at_risk"]]
    return filtered


# =============================================================================
# REPORTING (shared)
# =============================================================================

def export_excel_report(df: pd.DataFrame, metrics: dict, filename_prefix: str = "school_report") -> Path:
    """Export multi-sheet Excel report. Returns the saved path."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    out_path = REPORTS_DIR / f"{filename_prefix}_{timestamp}.xlsx"

    with pd.ExcelWriter(out_path, engine="openpyxl") as writer:
        summary = pd.DataFrame([
            {"Metric": "Average Attendance %", "Value": round(metrics["avg_attendance"], 1)},
            {"Metric": "Chronic Absenteeism Rate %", "Value": round(metrics["chronic_absent_rate"], 1)},
            {"Metric": "Chronically Absent Students", "Value": int(metrics["chronic_absent_count"])},
            {"Metric": "Overall Average Grade %", "Value": round(metrics["avg_grade"], 1)},
            {"Metric": "Pass Rate %", "Value": round(metrics["pass_rate"], 1)},
            {"Metric": "Students Below Passing", "Value": int(metrics["failing_count"])},
            {"Metric": "At-Risk Students (low grade + low attend)", "Value": int(metrics["at_risk_count"])},
            {"Metric": "At-Risk %", "Value": round(metrics["at_risk_pct"], 1)},
            {"Metric": "Attendance-Grade Correlation", "Value": metrics.get("attendance_grade_corr", "N/A")},
        ])
        summary.to_excel(writer, sheet_name="Summary", index=False)

        df.to_excel(writer, sheet_name="Student_Data", index=False)

        at_risk = get_at_risk_students(df)
        if not at_risk.empty:
            at_risk.to_excel(writer, sheet_name="At_Risk_Students", index=False)

        if "by_grade" in metrics:
            metrics["by_grade"].to_excel(writer, sheet_name="By_Grade_Level", index=False)
        if "by_ethnicity" in metrics:
            metrics["by_ethnicity"].to_excel(writer, sheet_name="By_Ethnicity", index=False)
        if "by_gender" in metrics:
            metrics["by_gender"].to_excel(writer, sheet_name="By_Gender", index=False)

    return out_path
