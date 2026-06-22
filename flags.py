"""
flags.py — At-risk and alert detection on assessment data.

Focus on:
- Current low performance
- Declining trend
- Inconsistent performance
"""

import pandas as pd
import numpy as np
from typing import List

def flag_at_risk(df: pd.DataFrame, 
                 low_threshold: float = 65.0,
                 min_assessments: int = 3) -> pd.DataFrame:
    """
    Identify students who are at risk.
    Returns student-level rows with reasons.
    """
    if df.empty:
        return pd.DataFrame(columns=['student_id', 'name', 'grade_level', 'reasons', 'latest_avg'])
    
    # Latest average per student
    recent = (df.sort_values('date')
                .groupby(['student_id', 'name', 'grade_level'], as_index=False)
                .tail(3))  # last 3 assessments
    
    agg = recent.groupby(['student_id', 'name', 'grade_level']).agg(
        latest_avg=('score', 'mean'),
        n=('score', 'count')
    ).reset_index()
    
    low = agg[agg['latest_avg'] < low_threshold].copy()
    low['reasons'] = 'Current performance below ' + str(low_threshold)
    
    # Simple trend: compare first and last of the recent window
    trend = (recent.groupby('student_id')
             .apply(lambda g: g.iloc[0]['score'] - g.iloc[-1]['score'] if len(g) >= 2 else 0)
             .reset_index(name='decline'))
    
    declining = trend[trend['decline'] > 10]  # dropped more than 10 points
    if not declining.empty:
        low = low.merge(declining[['student_id']], on='student_id', how='outer', indicator=True)
        mask = low['_merge'] == 'both'
        low.loc[mask, 'reasons'] = low.loc[mask, 'reasons'].fillna('') + '; Declining trend'
        low = low.drop(columns=['_merge'])
    
    low = low[low['n'] >= min_assessments]
    return low[['student_id', 'name', 'grade_level', 'reasons', 'latest_avg']].dropna(subset=['student_id'])
