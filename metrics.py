"""
metrics.py — Core calculations on the normalized assessment schema.

All functions expect a dataframe in the canonical schema from data_loader.
"""

import pandas as pd
import numpy as np
from typing import Dict, Any

def student_current_performance(df: pd.DataFrame) -> pd.DataFrame:
    """Latest or average performance per student (for dashboard cards)."""
    if df.empty:
        return pd.DataFrame()
    
    # Use most recent per student+subject as current
    latest = (df.sort_values('date')
                .groupby(['student_id', 'subject'], as_index=False)
                .tail(1))
    
    perf = latest.groupby(['student_id', 'name', 'grade_level']).agg(
        current_avg=('score', 'mean'),
        n_assessments=('assessment_name', 'count')
    ).reset_index()
    
    perf['proficiency'] = pd.cut(
        perf['current_avg'],
        bins=[0, 65, 75, 85, 101],
        labels=['Below Basic', 'Basic', 'Proficient', 'Advanced']
    )
    return perf

def calculate_pass_rate(df: pd.DataFrame, passing: float = 65) -> float:
    """% of assessments that are passing."""
    if df.empty:
        return 0.0
    passed = (df['score'] / df['max_score'] * 100 >= passing).mean()
    return round(passed * 100, 1)

def grade_distribution(df: pd.DataFrame) -> pd.DataFrame:
    """Histogram ready data for school-wide distribution."""
    if df.empty:
        return pd.DataFrame(columns=['band', 'count'])
    
    df = df.copy()
    df['pct'] = (df['score'] / df['max_score'] * 100).clip(0, 100)
    
    bands = pd.cut(df['pct'], bins=[0,50,65,75,85,95,101], 
                   labels=['0-49','50-64','65-74','75-84','85-94','95+'])
    return bands.value_counts().sort_index().reset_index(name='count')

def subject_teacher_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate by subject and teacher."""
    if df.empty:
        return pd.DataFrame()
    
    return (df.groupby(['subject', 'teacher', 'grade_level'])
              .agg(mean_score=('score', 'mean'),
                   n=('student_id', 'count'))
              .reset_index()
              .round(1))

def growth_delta(df: pd.DataFrame, min_assessments: int = 2) -> pd.DataFrame:
    """Simple growth: first vs last assessment per student."""
    if df.empty:
        return pd.DataFrame()
    
    ordered = df.sort_values(['student_id', 'date'])
    first_last = (ordered.groupby('student_id')
                  .agg(first=('score', 'first'),
                       last=('score', 'last'),
                       n=('score', 'count'))
                  .reset_index())
    first_last = first_last[first_last['n'] >= min_assessments]
    first_last['growth'] = first_last['last'] - first_last['first']
    return first_last
