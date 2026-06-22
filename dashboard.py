"""
dashboard.py — Aggregate views for the School Data Consolidator (per spec)

This module provides reusable view functions for:
- School-wide grade distribution
- At-risk student list (filterable)
- Teacher/class comparison
- Student drill-down (individual trend)

These can be used by the GUI (school_data_app.py), CLI, or future web dashboard.

All functions take a normalized assessment DataFrame (from data_loader).
"""

import pandas as pd
from typing import Optional, Dict, Any

def get_grade_distribution(assess_df: pd.DataFrame) -> pd.DataFrame:
    """Returns binned grade distribution for school-wide view."""
    if assess_df.empty:
        return pd.DataFrame(columns=["band", "count", "pct"])
    df = assess_df.copy()
    df["pct"] = (df["score"] / df["max_score"] * 100).clip(0, 100)
    bins = [0, 50, 65, 75, 85, 95, 101]
    labels = ["0-49 (Below Basic)", "50-64 (Basic)", "65-74", "75-84", "85-94", "95-100 (Advanced)"]
    df["band"] = pd.cut(df["pct"], bins=bins, labels=labels, include_lowest=True)
    dist = df["band"].value_counts().reindex(labels, fill_value=0).reset_index()
    dist.columns = ["band", "count"]
    total = dist["count"].sum()
    dist["pct"] = (dist["count"] / total * 100).round(1) if total > 0 else 0
    return dist

def get_at_risk_list(assess_df: pd.DataFrame, grade: Optional[str] = None, subject: Optional[str] = None) -> pd.DataFrame:
    """Filterable at-risk list."""
    from flags import flag_at_risk
    filtered = assess_df.copy()
    if grade and grade != "All":
        try:
            filtered = filtered[filtered["grade_level"] == int(grade)]
        except:
            pass
    if subject and subject != "All":
        filtered = filtered[filtered["subject"] == subject]
    return flag_at_risk(filtered)

def get_teacher_comparison(assess_df: pd.DataFrame) -> pd.DataFrame:
    """Teacher/subject averages. Caution: sensitive for admin use."""
    if assess_df.empty:
        return pd.DataFrame()
    summary = (assess_df.groupby(["teacher", "subject", "grade_level"], as_index=False)
               .agg(mean_score=("score", "mean"),
                    num_assessments=("assessment_name", "count"),
                    num_students=("student_id", "nunique"))
               .round(1))
    return summary.sort_values(["mean_score"], ascending=False)

def get_student_trend(assess_df: pd.DataFrame, student_id: str) -> pd.DataFrame:
    """Individual student trend over time."""
    student = assess_df[assess_df["student_id"] == student_id].sort_values("date")
    if student.empty:
        return pd.DataFrame()
    student = student[["date", "term", "subject", "assessment_name", "score", "max_score"]].copy()
    student["score_pct"] = (student["score"] / student["max_score"] * 100).round(1)
    return student

def get_school_summary(assess_df: pd.DataFrame) -> Dict[str, Any]:
    """High level aggregates."""
    if assess_df.empty:
        return {}
    return {
        "total_assessments": len(assess_df),
        "unique_students": assess_df["student_id"].nunique(),
        "unique_subjects": assess_df["subject"].nunique(),
        "avg_score": round(assess_df["score"].mean(), 1),
        "pass_rate_65": round((assess_df["score"] / assess_df["max_score"] * 100 >= 65).mean() * 100, 1)
    }
