#!/usr/bin/env python3
"""
School Data Consolidator - Standalone GUI Application (Aesthetic Version)

Modern, clean, professional UI using CustomTkinter.

This is a self-contained desktop application for teachers.

Run:
    python school_data_app.py

Or use the built .exe in dist/ for a true no-Python double-click app.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
import pandas as pd
import numpy as np
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

# Import shared core logic
from core import (
    REPORTS_DIR,
)
from data_loader import (
    generate_synthetic_assessments,
    load_data,
    normalize_to_schema,
)
from metrics import student_current_performance, grade_distribution, calculate_pass_rate
from flags import flag_at_risk
from dashboard import get_student_trend, get_teacher_comparison

# Appearance - clean professional look for education
ctk.set_appearance_mode("light")  # or "dark"
ctk.set_default_color_theme("blue")  # nice blue education theme

REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# Color palette for cards (subtle, professional)
CARD_COLORS = {
    "students": {"bg": "#E8F4FD", "accent": "#1E88E5"},
    "assessments": {"bg": "#FFF8E1", "accent": "#FFA000"},
    "avgscore": {"bg": "#E8F5E9", "accent": "#43A047"},
    "passrate": {"bg": "#E3F2FD", "accent": "#1976D2"},
    "atrisk": {"bg": "#FFEBEE", "accent": "#E53935"},
    "subjects": {"bg": "#F3E5F5", "accent": "#7B1FA2"},
}

class SchoolDataApp:
    def __init__(self, root):
        self.root = root
        self.root.title("School Data Consolidator")
        self.root.geometry("1200x780")
        self.root.minsize(1000, 650)

        # State
        self.current_df = None
        self.current_metrics = None
        self.current_thresholds = {}

        # Configure grid weights for responsiveness
        self.root.grid_rowconfigure(1, weight=1)
        self.root.grid_columnconfigure(0, weight=1)

        self._create_widgets()
        self._load_initial_demo()

    def _create_widgets(self):
        # ============ HEADER ============
        header = ctk.CTkFrame(self.root, height=70, corner_radius=0, fg_color=("#1E3A5F", "#1E3A5F"))
        header.grid(row=0, column=0, sticky="ew")
        header.grid_propagate(False)

        ctk.CTkLabel(
            header,
            text="🎓  School Data Consolidator",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color="white"
        ).pack(side="left", padx=30, pady=15)

        ctk.CTkLabel(
            header,
            text="Teacher Data Analysis Tool",
            font=ctk.CTkFont(size=14),
            text_color="#A0C4E8"
        ).pack(side="left", padx=10, pady=15)

        # ============ MAIN CONTAINER ============
        main_container = ctk.CTkFrame(self.root, fg_color="transparent")
        main_container.grid(row=1, column=0, sticky="nsew", padx=15, pady=10)
        main_container.grid_rowconfigure(1, weight=1)
        main_container.grid_columnconfigure(1, weight=1)

        # ============ SIDEBAR (Controls) ============
        sidebar = ctk.CTkFrame(main_container, width=260, corner_radius=12, fg_color=("#F8FAFC", "#F1F5F9"))
        sidebar.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(0, 12), pady=0)
        sidebar.grid_propagate(False)

        # Sidebar title
        ctk.CTkLabel(
            sidebar, 
            text="CONTROLS", 
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#64748B"
        ).pack(padx=20, pady=(20, 8), anchor="w")

        # Load buttons - nice rounded cards
        btn_frame = ctk.CTkFrame(sidebar, fg_color="transparent")
        btn_frame.pack(padx=15, pady=5, fill="x")

        self.demo_btn = ctk.CTkButton(
            btn_frame, text="📊  Load Demo Data", 
            command=self.load_demo,
            height=42, corner_radius=10,
            font=ctk.CTkFont(size=14, weight="bold")
        )
        self.demo_btn.pack(pady=4, fill="x")

        self.load_btn = ctk.CTkButton(
            btn_frame, text="📁  Load Your Data (CSV/Excel)", 
            command=self.load_file,
            height=42, corner_radius=10,
            font=ctk.CTkFont(size=14),
            fg_color=("#334155", "#475569")
        )
        self.load_btn.pack(pady=4, fill="x")

        # Analyze button - prominent
        self.analyze_btn = ctk.CTkButton(
            btn_frame, text="🔍  ANALYZE", 
            command=self.run_analysis,
            height=52, corner_radius=12,
            font=ctk.CTkFont(size=16, weight="bold"),
            fg_color=("#0EA5E9", "#0284C8"),
            hover_color=("#0284C8", "#0369A1")
        )
        self.analyze_btn.pack(pady=(15, 8), fill="x")

        # ============ THRESHOLDS SECTION ============
        thresh_label = ctk.CTkLabel(
            sidebar, 
            text="ADJUSTABLE THRESHOLDS", 
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#64748B"
        )
        thresh_label.pack(padx=20, pady=(15, 8), anchor="w")

        thresh_card = ctk.CTkFrame(sidebar, corner_radius=10, fg_color="white")
        thresh_card.pack(padx=15, pady=5, fill="x")

        self.passing_var = ctk.StringVar(value="60")
        self.at_risk_grade_var = ctk.StringVar(value="65")
        self.at_risk_attend_var = ctk.StringVar(value="85")
        self.chronic_var = ctk.StringVar(value="0.10")

        # Threshold rows
        self._add_threshold_row(thresh_card, "Passing Grade (%)", self.passing_var)
        self._add_threshold_row(thresh_card, "At-Risk if Grade Below", self.at_risk_grade_var)
        self._add_threshold_row(thresh_card, "At-Risk if Attendance Below", self.at_risk_attend_var)
        self._add_threshold_row(thresh_card, "Chronic Absenteeism %", self.chronic_var)

        # Info text
        ctk.CTkLabel(
            sidebar,
            text="Changes take effect when you click Analyze.",
            font=ctk.CTkFont(size=10),
            text_color="#94A3B8",
            wraplength=220
        ).pack(padx=15, pady=(15, 10), anchor="w")

        # ============ FILTERS SECTION (new for grade/subject) ============
        filter_label = ctk.CTkLabel(
            sidebar, 
            text="FILTERS", 
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#64748B"
        )
        filter_label.pack(padx=20, pady=(10, 5), anchor="w")

        filter_card = ctk.CTkFrame(sidebar, corner_radius=10, fg_color="white")
        filter_card.pack(padx=15, pady=5, fill="x")

        self.filter_grade_var = ctk.StringVar(value="All")
        self.filter_subject_var = ctk.StringVar(value="All")

        ctk.CTkLabel(filter_card, text="Grade Level:", font=ctk.CTkFont(size=11)).pack(anchor="w", padx=8, pady=(5,0))
        self.grade_combo = ctk.CTkComboBox(filter_card, values=["All"], variable=self.filter_grade_var, width=200, height=28)
        self.grade_combo.pack(padx=8, pady=2, fill="x")

        ctk.CTkLabel(filter_card, text="Subject:", font=ctk.CTkFont(size=11)).pack(anchor="w", padx=8, pady=(5,0))
        self.subject_combo = ctk.CTkComboBox(filter_card, values=["All"], variable=self.filter_subject_var, width=200, height=28)
        self.subject_combo.pack(padx=8, pady=2, fill="x")

        ctk.CTkButton(filter_card, text="Apply Filters", command=self.apply_filters, height=30, corner_radius=8).pack(padx=8, pady=8, fill="x")

        # ============ MAIN DASHBOARD AREA ============
        # KPIs Section
        kpi_header = ctk.CTkLabel(
            main_container, 
            text="KEY METRICS", 
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#475569"
        )
        kpi_header.grid(row=0, column=1, sticky="w", padx=5, pady=(0, 6))

        kpi_container = ctk.CTkFrame(main_container, fg_color="transparent")
        kpi_container.grid(row=1, column=1, sticky="nsew", pady=(0, 8))
        kpi_container.grid_rowconfigure((0, 1), weight=1)
        kpi_container.grid_columnconfigure((0, 1, 2), weight=1)

        self.kpi_labels = {}
        kpi_info = [
            ("students", "Students", "👥"),
            ("assessments", "Assessments", "📝"),
            ("avgscore", "Avg Score", "📊"),
            ("passrate", "Pass Rate", "✅"),
            ("atrisk", "At-Risk", "🚨"),
            ("subjects", "Subjects", "📚"),
        ]

        for idx, (key, label, icon) in enumerate(kpi_info):
            row = idx // 3
            col = idx % 3

            colors = CARD_COLORS[key]
            card = ctk.CTkFrame(
                kpi_container, 
                corner_radius=14,
                fg_color=colors["bg"],
                border_width=1,
                border_color="#E2E8F0"
            )
            card.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")
            card.grid_rowconfigure(1, weight=1)

            # Icon + label (small description)
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=12, pady=(8, 0))
            ctk.CTkLabel(top, text=f"{icon}  {label}", font=ctk.CTkFont(size=10, weight="bold"), 
                        text_color="#475569").pack(side="left")

            # Big value - much more prominent
            val_label = ctk.CTkLabel(
                card, 
                text="—", 
                font=ctk.CTkFont(size=36, weight="bold"),
                text_color=colors["accent"]
            )
            val_label.pack(pady=(4, 8), padx=12, expand=True)

            self.kpi_labels[key] = val_label

        # Tables Section
        tables_header = ctk.CTkLabel(
            main_container, 
            text="DETAILED BREAKDOWNS", 
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#475569"
        )
        tables_header.grid(row=2, column=1, sticky="w", padx=5, pady=(6, 4))

        # Use CTkTabview for clean modern tabs
        tabview = ctk.CTkTabview(main_container, corner_radius=12, fg_color="white", 
                                segmented_button_fg_color=("#E2E8F0", "#CBD5E1"),
                                segmented_button_selected_color=("#1E88E5", "#1565C0"),
                                segmented_button_selected_hover_color=("#1565C0", "#0D47A1"))
        tabview.grid(row=3, column=1, sticky="nsew", pady=(0, 4))

        # ============ STUDENT DRILL-DOWN (simple for now) ============
        drill_header = ctk.CTkLabel(
            main_container, 
            text="STUDENT DRILL-DOWN (select student ID below to see trend)", 
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#475569"
        )
        drill_header.grid(row=4, column=1, sticky="w", padx=5, pady=(8, 2))

        drill_frame = ctk.CTkFrame(main_container, corner_radius=10, fg_color="white")
        drill_frame.grid(row=5, column=1, sticky="ew", pady=(0, 4))

        self.drill_student_var = ctk.StringVar(value="")
        ctk.CTkLabel(drill_frame, text="Student:").pack(side="left", padx=8)
        self.drill_combo = ctk.CTkComboBox(drill_frame, values=[""], variable=self.drill_student_var, width=160, height=28)
        self.drill_combo.pack(side="left", padx=4)

        ctk.CTkButton(drill_frame, text="Show Trend", command=self.show_student_trend, width=100).pack(side="left", padx=8)

        self.drill_text = ctk.CTkTextbox(drill_frame, height=80, wrap="word")
        self.drill_text.pack(fill="x", padx=8, pady=6)
        tabview.add("📊  By Grade Level")
        tabview.add("🚨  At-Risk Students")
        tabview.add("📈  Grade Distribution")

        # Grade table - now subject-aware from assessment data
        grade_frame = tabview.tab("📊  By Grade Level")
        self.grade_tree = self._create_styled_treeview(
            grade_frame, 
            columns=("grade", "subject", "mean_score", "n"),
            headings=["Grade", "Subject", "Mean Score", "Assessments"]
        )
        self.grade_tree.pack(fill="both", expand=True, padx=8, pady=8)

        # Risk table - uses flags with reasons
        risk_frame = tabview.tab("🚨  At-Risk Students")
        self.risk_tree = self._create_styled_treeview(
            risk_frame,
            columns=("id", "grade", "latest_avg", "reasons"),
            headings=["Student ID", "Grade", "Latest Avg", "Flags / Reasons"]
        )
        self.risk_tree.pack(fill="both", expand=True, padx=8, pady=8)

        # Distribution tab - embedded matplotlib for aesthetic grade dist
        dist_frame = tabview.tab("📈  Grade Distribution")
        self.dist_canvas_frame = ctk.CTkFrame(dist_frame)
        self.dist_canvas_frame.pack(fill="both", expand=True, padx=8, pady=8)

        # Placeholder label until analysis
        self.dist_label = ctk.CTkLabel(self.dist_canvas_frame, text="Run Analyze to see grade distribution (score % bands)")
        self.dist_label.pack(pady=20)

        # ============ BOTTOM ACTION BAR ============
        action_bar = ctk.CTkFrame(main_container, height=55, corner_radius=12, fg_color=("#F1F5F9", "#E2E8F0"))
        action_bar.grid(row=6, column=1, sticky="ew", pady=(8, 0))
        action_bar.grid_propagate(False)

        ctk.CTkButton(
            action_bar, 
            text="📥  Generate Excel Report", 
            command=self.generate_report,
            height=36, width=200,
            corner_radius=8,
            font=ctk.CTkFont(size=13, weight="bold")
        ).pack(side="left", padx=12, pady=10)

        ctk.CTkButton(
            action_bar, 
            text="Clear View", 
            command=self.clear_results,
            height=36,
            fg_color="transparent",
            border_color="#94A3B8",
            text_color="#475569",
            border_width=1
        ).pack(side="left", padx=6)

        self.status_label = ctk.CTkLabel(
            action_bar, 
            text="Ready — Demo data loaded automatically",
            font=ctk.CTkFont(size=11),
            text_color="#64748B"
        )
        self.status_label.pack(side="right", padx=15)

    def _add_threshold_row(self, parent, label_text, var):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=3)

        ctk.CTkLabel(row, text=label_text, font=ctk.CTkFont(size=11)).pack(side="left", padx=(0, 8))
        entry = ctk.CTkEntry(row, textvariable=var, width=70, height=28, corner_radius=6)
        entry.pack(side="right")

    def _create_styled_treeview(self, parent, columns, headings):
        """Create a clean looking ttk.Treeview inside a frame."""
        frame = ctk.CTkFrame(parent, fg_color="white")
        frame.pack(fill="both", expand=True)

        tree = ttk.Treeview(frame, columns=columns, show="headings", height=14)

        # Style the treeview to look modern
        style = ttk.Style()
        style.configure("Treeview", 
                       font=("Segoe UI", 10), 
                       rowheight=28,
                       background="#FFFFFF",
                       fieldbackground="#FFFFFF")
        style.configure("Treeview.Heading", 
                       font=("Segoe UI", 10, "bold"), 
                       background="#F1F5F9", 
                       foreground="#334155")
        style.map("Treeview", background=[("selected", "#BFDBFE")])

        for col, head in zip(columns, headings):
            tree.heading(col, text=head)
            tree.column(col, anchor="center", width=95)

        # Add scrollbar
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)

        return tree

    # ============== DATA & ANALYSIS METHODS (same logic as before) ==============

    def _load_initial_demo(self):
        try:
            self.current_df = generate_synthetic_assessments()
            self.status_label.configure(text="Demo assessment data loaded (new schema). Adjust thresholds above and click Analyze.")
            self._update_filter_combos()
            self.run_analysis()
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load demo data: {e}")

    def load_demo(self):
        self.current_df = generate_synthetic_assessments()
        self.status_label.configure(text="Demo assessment data loaded.")
        self._update_filter_combos()
        self.run_analysis()

    def load_file(self):
        filetypes = [("CSV files", "*.csv"), ("Excel files", "*.xlsx *.xls"), ("All files", "*.*")]
        path = filedialog.askopenfilename(title="Select student data file", filetypes=filetypes)
        if not path:
            return
        try:
            self.current_df = load_data(path)
            self.status_label.configure(text=f"Loaded {len(self.current_df)} assessment records from {Path(path).name}")
            self._update_filter_combos()
            self.run_analysis()
        except Exception as e:
            messagebox.showerror("Load Error", f"Could not load file:\n{e}")

    def _get_thresholds(self):
        try:
            return {
                "passing": int(self.passing_var.get()),
                "chronic_thresh": float(self.chronic_var.get()),
                "at_risk_grade": int(self.at_risk_grade_var.get()),
                "at_risk_attend": int(self.at_risk_attend_var.get()),
            }
        except ValueError:
            messagebox.showerror("Invalid Thresholds", "Please enter valid numbers (e.g. 60, 0.10).")
            return None

    def run_analysis(self):
        if self.current_df is None or len(self.current_df) == 0:
            messagebox.showwarning("No Data", "Please load data first.")
            return

        thresholds = self._get_thresholds()
        if thresholds is None:
            return

        try:
            self.current_thresholds = thresholds
            assess_df = self.current_df

            # Apply filters
            if self.filter_grade_var.get() != "All":
                try:
                    g = int(self.filter_grade_var.get())
                    assess_df = assess_df[assess_df["grade_level"] == g]
                except:
                    pass
            if self.filter_subject_var.get() != "All":
                assess_df = assess_df[assess_df["subject"] == self.filter_subject_var.get()]

            # === New data layer powered analysis ===
            perf = student_current_performance(assess_df)
            pass_rate = calculate_pass_rate(assess_df, thresholds["passing"])
            at_risk = flag_at_risk(assess_df, low_threshold=thresholds["at_risk_grade"])

            # Real metrics from assessment data
            n_students = perf['student_id'].nunique() if not perf.empty else 0
            total_assessments = len(assess_df)
            avg_score = float(perf['current_avg'].mean()) if not perf.empty else 0.0
            pass_rate = calculate_pass_rate(assess_df, thresholds["passing"])
            at_risk_n = len(at_risk)
            n_subjects = assess_df["subject"].nunique() if not assess_df.empty else 0

            self.kpi_labels["students"].configure(text=str(n_students))
            self.kpi_labels["assessments"].configure(text=str(total_assessments))
            self.kpi_labels["avgscore"].configure(text=f"{avg_score:.1f}")
            self.kpi_labels["passrate"].configure(text=f"{pass_rate:.1f}%")
            self.kpi_labels["atrisk"].configure(text=str(at_risk_n))
            self.kpi_labels["subjects"].configure(text=str(n_subjects))

            # Subject/grade breakdown (new schema)
            self.grade_tree.delete(*self.grade_tree.get_children())
            subj_summary = (assess_df.groupby(['grade_level', 'subject'], as_index=False)
                            .agg(mean_score=('score', 'mean'), n=('student_id', 'count')))
            for _, row in subj_summary.iterrows():
                self.grade_tree.insert("", "end", values=(
                    int(row["grade_level"]),
                    str(row["subject"]),
                    f"{row['mean_score']:.1f}",
                    int(row["n"])
                ))

            # At-risk with reasons from flags
            self.risk_tree.delete(*self.risk_tree.get_children())
            for _, r in at_risk.head(100).iterrows():
                reason = str(r.get("reasons", "—"))
                if len(reason) > 45:
                    reason = reason[:42] + "..."
                vals = [
                    str(r.get("student_id", "")),
                    str(r.get("grade_level", "")),
                    f"{float(r.get('latest_avg', 0)):.1f}",
                    reason
                ]
                self.risk_tree.insert("", "end", values=vals)

            self.status_label.configure(text="Analysis complete using assessment data layer.")

            # Update distribution
            self._update_distribution_plot(assess_df)

        except Exception as e:
            messagebox.showerror("Analysis Error", str(e))

    def generate_report(self):
        if self.current_df is None:
            messagebox.showwarning("No Data", "Run analysis first.")
            return
        try:
            # Simple export of the normalized assessment data + basic summary
            report_path = REPORTS_DIR / "assessment_report.xlsx"
            with pd.ExcelWriter(report_path, engine="openpyxl") as writer:
                self.current_df.to_excel(writer, sheet_name="Assessments", index=False)
                
                # Add a summary sheet using new metrics
                perf = student_current_performance(self.current_df)
                perf.to_excel(writer, sheet_name="Student_Summary", index=False)
                
                at_risk = flag_at_risk(self.current_df)
                at_risk.to_excel(writer, sheet_name="At_Risk", index=False)
            
            messagebox.showinfo(
                "Report Generated", 
                f"Excel report saved to:\n{report_path}\n\nContains: raw assessments + student summary + at-risk flags."
            )
            self.status_label.configure(text=f"Report saved: {report_path.name}")
        except Exception as e:
            messagebox.showerror("Export Error", str(e))

    def clear_results(self):
        for key in self.kpi_labels:
            self.kpi_labels[key].configure(text="—")
        self.grade_tree.delete(*self.grade_tree.get_children())
        self.risk_tree.delete(*self.risk_tree.get_children())
        self.status_label.configure(text="View cleared.")

    def _update_filter_combos(self):
        """Populate grade and subject combos from current data."""
        if self.current_df is None or self.current_df.empty:
            return
        grades = ["All"] + sorted([str(g) for g in self.current_df["grade_level"].unique()])
        subjects = ["All"] + sorted([str(s) for s in self.current_df["subject"].unique()])

        self.grade_combo.configure(values=grades)
        self.subject_combo.configure(values=subjects)

        self.filter_grade_var.set("All")
        self.filter_subject_var.set("All")

        # Update drill down student list
        students = [""] + sorted([str(s) for s in self.current_df["student_id"].unique()])
        self.drill_combo.configure(values=students)
        self.drill_student_var.set("")

    def apply_filters(self):
        """Re-run analysis with current filters applied."""
        self.run_analysis()

    def _update_distribution_plot(self, assess_df: pd.DataFrame):
        """Draw a nice grade distribution histogram using score percentages."""
        for widget in self.dist_canvas_frame.winfo_children():
            widget.destroy()

        if assess_df is None or assess_df.empty:
            ctk.CTkLabel(self.dist_canvas_frame, text="No data for distribution").pack()
            return

        df = assess_df.copy()
        df["pct"] = (df["score"] / df["max_score"] * 100).clip(0, 100)

        fig = Figure(figsize=(6, 4), dpi=100)
        ax = fig.add_subplot(111)
        ax.hist(df["pct"], bins=10, range=(0, 100), color="#1E88E5", edgecolor="white", alpha=0.85)
        ax.set_xlabel("Score %")
        ax.set_ylabel("Number of Assessments")
        ax.set_title("School-wide Grade Distribution")
        ax.axvline(65, color="red", linestyle="--", label="Passing (65%)")
        ax.legend()

        canvas = FigureCanvasTkAgg(fig, master=self.dist_canvas_frame)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)

    def show_student_trend(self):
        """Drill-down using dashboard module: shows individual trend over time."""
        sid = self.drill_student_var.get().strip()
        if not sid or self.current_df is None:
            self.drill_text.delete("1.0", "end")
            self.drill_text.insert("1.0", "Enter a valid Student ID and run analysis first.")
            return

        trend = get_student_trend(self.current_df, sid)
        if trend.empty:
            self.drill_text.delete("1.0", "end")
            self.drill_text.insert("1.0", f"No data for student {sid}")
            return

        lines = [f"Trend for {sid}:"]
        for _, row in trend.iterrows():
            lines.append(f"  {str(row['date'])[:10]} | {row['subject']} - {row['assessment_name']}: {row['score']}/{row['max_score']} ({row['score_pct']}%)")

        self.drill_text.delete("1.0", "end")
        self.drill_text.insert("1.0", "\n".join(lines))


def main():
    root = ctk.CTk()
    app = SchoolDataApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
