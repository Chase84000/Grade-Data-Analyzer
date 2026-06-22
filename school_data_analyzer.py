#!/usr/bin/env python3
"""
School Data Consolidator - Pure Python Program (CLI)

This is a standalone Python program for consolidating and analyzing school data.

Run it with:
    python school_data_analyzer.py

Or with options:
    python school_data_analyzer.py --help
    python school_data_analyzer.py --synthetic
    python school_data_analyzer.py --data path/to/your.csv --passing 65

Features:
- Loads real data from CSV/Excel or uses built-in realistic demo data
- Computes the most important teacher/school metrics
- Identifies at-risk students
- Generates professional Excel report + charts
- Beautiful terminal output using Rich
- Fully configurable thresholds via command line
- On Windows: automatically opens the Excel report when done
- Privacy-friendly (prefers student_id, can de-identify)

No web server, no Streamlit. Just pure Python.

Dependencies: pandas, matplotlib, seaborn, openpyxl, rich, numpy
"""

import argparse
import os
import sys
from pathlib import Path
from datetime import datetime

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

# Import shared core logic
from core import (
    generate_synthetic_data,
    load_real_data,
    standardize_uploaded_df,   # still works if we pass a df
    compute_metrics,
    get_at_risk_students,
    export_excel_report,
    PASSING_THRESHOLD as DEFAULT_PASSING,
    CHRONIC_ABSENT_THRESHOLD as DEFAULT_CHRONIC,
    AT_RISK_GRADE as DEFAULT_AT_RISK_GRADE,
    AT_RISK_ATTEND as DEFAULT_AT_RISK_ATTEND,
    REPORTS_DIR,
    DATA_DIR,
)

console = Console()

# =============================================================================
# VISUALIZATIONS (kept for report generation)
# =============================================================================

def create_visualizations(df: pd.DataFrame, metrics: dict, thresholds: dict):
    """Generate key charts and save them."""
    sns.set_theme(style="whitegrid")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")

    passing = thresholds["passing"]
    chronic_thresh = thresholds["chronic_thresh"]
    at_risk_grade = thresholds["at_risk_grade"]
    at_risk_attend = thresholds["at_risk_attend"]

    # 1. Grade distribution
    fig, ax = plt.subplots(figsize=(8, 5))
    sns.histplot(df["avg_grade"], bins=15, kde=True, ax=ax, color="#2E86AB")
    ax.axvline(metrics["avg_grade"], color="red", linestyle="--", label=f"Mean: {metrics['avg_grade']:.1f}")
    ax.axvline(passing, color="orange", linestyle=":", label=f"Passing ({passing})")
    ax.set_title("Distribution of Student Average Grades")
    ax.set_xlabel("Average Grade (%)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / f"grade_distribution_{timestamp}.png", dpi=150)
    plt.close(fig)

    # 2. Attendance vs Grade scatter
    fig, ax = plt.subplots(figsize=(8, 5))
    sns.scatterplot(data=df, x="attendance_pct", y="avg_grade", hue="grade_level",
                    ax=ax, alpha=0.7, palette="viridis")
    ax.set_title("Attendance % vs Average Grade (color = grade level)")
    ax.set_xlabel("Attendance %")
    ax.set_ylabel("Average Grade %")
    fig.tight_layout()
    fig.savefig(REPORTS_DIR / f"attendance_vs_grade_{timestamp}.png", dpi=150)
    plt.close(fig)

    # 3. Average grade by grade level
    by_grade = metrics.get("by_grade")
    if by_grade is not None and not by_grade.empty:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        by_grade.set_index("grade_level")["avg_grade"].plot(kind="bar", ax=ax, color="#1B998B")
        ax.set_title("Average Grade by Grade Level")
        ax.set_ylabel("Average Grade (%)")
        ax.set_xlabel("Grade Level")
        ax.axhline(metrics["avg_grade"], color="red", linestyle="--", label="Overall mean")
        ax.legend()
        plt.xticks(rotation=0)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"grade_by_level_{timestamp}.png", dpi=150)
        plt.close(fig)

    # 4. Chronic absenteeism by grade
    chronic = df[df.get("is_chronic", False)] if "is_chronic" in df.columns else pd.DataFrame()
    if len(chronic) > 0:
        fig, ax = plt.subplots(figsize=(6, 4))
        chronic_counts = chronic["grade_level"].value_counts().sort_index()
        chronic_counts.plot(kind="bar", ax=ax, color="#E63946")
        ax.set_title(f"Chronically Absent Students by Grade (n={len(chronic)})")
        ax.set_ylabel("Count")
        plt.xticks(rotation=0)
        fig.tight_layout()
        fig.savefig(REPORTS_DIR / f"chronic_by_grade_{timestamp}.png", dpi=150)
        plt.close(fig)

    console.print(f"[green]Charts saved to[/green] {REPORTS_DIR}")


# =============================================================================
# RICH TERMINAL OUTPUT
# =============================================================================

def print_rich_header():
    console.print(Panel.fit(
        "[bold cyan]🎓 SCHOOL DATA CONSOLIDATOR[/bold cyan]\n[dim]Pure Python Program for Teachers & Schools[/dim]",
        box=box.DOUBLE,
        style="cyan"
    ))

def print_rich_summary(df: pd.DataFrame, metrics: dict, thresholds: dict):
    """Beautiful terminal summary using Rich tables."""

    passing = thresholds["passing"]
    at_risk_grade = thresholds["at_risk_grade"]
    at_risk_attend = thresholds["at_risk_attend"]

    # Main metrics table
    table = Table(title="Key Metrics", box=box.ROUNDED, show_header=True, header_style="bold magenta")
    table.add_column("Metric", style="cyan", no_wrap=True)
    table.add_column("Value", style="bold white")
    table.add_column("Notes", style="dim")

    table.add_row("Students Analyzed", str(len(df)), "")
    table.add_row("Average Attendance", f"{metrics['avg_attendance']:.1f}%", "")
    table.add_row("Chronic Absenteeism", 
                  f"{metrics['chronic_absent_rate']:.1f}% ({int(metrics['chronic_absent_count'])} students)", 
                  "≥10% absences")
    table.add_row("Average Grade", f"{metrics['avg_grade']:.1f}%", "")
    table.add_row("Pass Rate", f"{metrics['pass_rate']:.1f}%", f"≥ {passing}%")
    table.add_row("Students Below Passing", str(int(metrics['failing_count'])), "")
    table.add_row("At-Risk Students", 
                  f"{int(metrics['at_risk_count'])} ({metrics['at_risk_pct']:.1f}%)", 
                  f"Grade < {at_risk_grade}% AND Attendance < {at_risk_attend}%")
    table.add_row("Attendance ↔ Grade Corr.", 
                  f"{metrics.get('attendance_grade_corr', 'N/A')}", 
                  "Higher = stronger link")

    console.print(table)

    # By Grade Level table
    if "by_grade" in metrics and not metrics["by_grade"].empty:
        grade_table = Table(title="By Grade Level", box=box.SIMPLE, header_style="bold green")
        grade_table.add_column("Grade", justify="center")
        grade_table.add_column("Avg Grade", justify="right")
        grade_table.add_column("Avg Attendance", justify="right")
        grade_table.add_column("N", justify="right")

        for _, row in metrics["by_grade"].iterrows():
            grade_table.add_row(
                str(int(row["grade_level"])),
                f"{row['avg_grade']:.1f}%",
                f"{row['avg_att']:.1f}%",
                str(int(row["n"]))
            )
        console.print(grade_table)

    # At-risk students
    at_risk = get_at_risk_students(df)
    if not at_risk.empty:
        console.print(Panel(f"[bold red]🚨 {len(at_risk)} At-Risk Students (showing top 8)[/bold red]", 
                           style="red"))
        risk_table = Table(box=box.SIMPLE, header_style="bold red")
        for col in at_risk.columns:
            risk_table.add_column(col)
        for _, r in at_risk.head(8).iterrows():
            risk_table.add_row(*[str(x) for x in r.values])
        console.print(risk_table)
    else:
        console.print("[green]No students currently flagged as at-risk.[/green]")

def print_generated_files(report_path: Path):
    console.print("\n[bold]Generated Files:[/bold]")
    files_table = Table(box=box.MINIMAL)
    files_table.add_column("File", style="green")
    for f in sorted(REPORTS_DIR.glob("*")):
        if f.is_file():
            files_table.add_row(str(f.relative_to(REPORTS_DIR)))
    console.print(files_table)
    console.print(f"\n[bold cyan]Excel Report:[/bold cyan] {report_path}")

def open_on_windows(path: Path):
    """On Windows, try to open the file or folder automatically."""
    if sys.platform.startswith("win"):
        try:
            os.startfile(str(path))
            console.print(f"[green]Opened {path}[/green]")
        except Exception as e:
            console.print(f"[yellow]Could not auto-open: {e}[/yellow]")
            console.print(f"Please open manually: {path}")

# =============================================================================
# MAIN PROGRAM
# =============================================================================

def parse_args():
    parser = argparse.ArgumentParser(
        description="School Data Consolidator - Python program for teachers to analyze student data.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python school_data_analyzer.py
  python school_data_analyzer.py --synthetic
  python school_data_analyzer.py --data data/raw/my_export.csv
  python school_data_analyzer.py --passing 70 --at-risk-grade 60 --at-risk-attend 80 --open
        """
    )
    parser.add_argument("--synthetic", action="store_true",
                        help="Force use of synthetic demo data (ignore data/raw/)")
    parser.add_argument("--data", type=str, default=None,
                        help="Path to a specific CSV or XLSX file, or folder containing data files")
    parser.add_argument("--passing", type=int, default=DEFAULT_PASSING,
                        help=f"Passing grade threshold (default: {DEFAULT_PASSING})")
    parser.add_argument("--chronic", type=float, default=DEFAULT_CHRONIC,
                        help=f"Chronic absenteeism cutoff as fraction (default: {DEFAULT_CHRONIC})")
    parser.add_argument("--at-risk-grade", type=int, default=DEFAULT_AT_RISK_GRADE,
                        help=f"At-risk if grade below this (default: {DEFAULT_AT_RISK_GRADE})")
    parser.add_argument("--at-risk-attend", type=int, default=DEFAULT_AT_RISK_ATTEND,
                        help=f"At-risk if attendance below this (default: {DEFAULT_AT_RISK_ATTEND})")
    parser.add_argument("--no-plots", action="store_true",
                        help="Skip generating chart images")
    parser.add_argument("--open", action="store_true",
                        help="Automatically open the Excel report when finished (Windows)")
    parser.add_argument("--deidentify", action="store_true", default=True,
                        help="Also save a de-identified copy (default: on)")
    return parser.parse_args()

def load_data(args):
    if args.synthetic:
        console.print("[yellow]Using synthetic demo data (forced).[/yellow]")
        return generate_synthetic_data()

    if args.data:
        data_path = Path(args.data)
        if data_path.is_file():
            console.print(f"[cyan]Loading data from file:[/cyan] {data_path}")
            if data_path.suffix.lower() in (".xlsx", ".xls"):
                raw_df = pd.read_excel(data_path)
            else:
                raw_df = pd.read_csv(data_path)
            return standardize_uploaded_df(raw_df)
        elif data_path.is_dir():
            console.print(f"[cyan]Loading from folder:[/cyan] {data_path}")
            df = load_real_data(data_dir=data_path)
            if df is not None:
                return df
            else:
                console.print("[yellow]No usable files found in that folder. Falling back to synthetic.[/yellow]")
        else:
            console.print(f"[red]Path not found:[/red] {data_path}. Using synthetic.")

    # Default behavior: look in data/raw/
    df = load_real_data()
    if df is None:
        console.print("[yellow]No data files found in data/raw/. Using realistic synthetic demo data.[/yellow]")
        return generate_synthetic_data()
    else:
        console.print(f"[green]Loaded {len(df)} records from data/raw/[/green]")
        return df

def main():
    args = parse_args()

    print_rich_header()

    thresholds = {
        "passing": args.passing,
        "chronic_thresh": args.chronic,
        "at_risk_grade": args.at_risk_grade,
        "at_risk_attend": args.at_risk_attend,
    }

    df = load_data(args)
    if df is None or len(df) == 0:
        console.print("[red]No data available. Exiting.[/red]")
        sys.exit(1)

    df = df.drop_duplicates(subset=["student_id"])

    # Compute metrics with user thresholds
    metrics = compute_metrics(
        df,
        passing=args.passing,
        chronic_thresh=args.chronic,
        at_risk_grade=args.at_risk_grade,
        at_risk_attend=args.at_risk_attend,
    )

    # Enrich the df with flags for viz and at-risk
    enriched = metrics["_enriched_df"]

    # Nice output
    print_rich_summary(enriched, metrics, thresholds)

    # Generate artifacts
    if not args.no_plots:
        create_visualizations(enriched, metrics, thresholds)

    report_path = export_excel_report(enriched, metrics)
    print_generated_files(report_path)

    # De-identify copy
    if args.deidentify:
        anon = enriched.copy()
        if "student_id" in anon.columns:
            anon["student_id"] = anon["student_id"].apply(lambda x: str(hash(str(x)))[:10])
        anon_path = REPORTS_DIR / "student_data_deidentified.csv"
        anon.to_csv(anon_path, index=False)
        console.print(f"[dim]De-identified copy: {anon_path}[/dim]")

    console.print(Panel(
        "Analysis complete. Use the Excel report for further work or sharing with your team.",
        style="green"
    ))

    # Auto-open on Windows if requested or always offer
    if args.open:
        open_on_windows(report_path)
    else:
        # Always try to be helpful on Windows
        if sys.platform.startswith("win"):
            console.print("\n[bold]Tip:[/bold] Re-run with [cyan]--open[/cyan] to automatically open the Excel file.")

    # Final message
    console.print("\n[bold]To run again with your data:[/bold]")
    console.print("  1. Put your CSV/Excel files in the [cyan]data/raw/[/cyan] folder, or")
    console.print("  2. Run with: [cyan]python school_data_analyzer.py --data yourfile.csv[/cyan]")
    console.print("  3. Adjust thresholds: [cyan]--passing 70 --at-risk-grade 60[/cyan]")

if __name__ == "__main__":
    main()
