"""Графики, подписи к ним и отчеты."""
from .comparison import make_comparison
from .criteria import criteria, differences
from .kinematics import kinematics
from .overview import overview
from .plots import plot_bao, plot_hubble, plot_kinematics, plot_supernovae, plot_triangle, plot_triangles
from .report import make_report

__all__ = ["criteria", "differences", "kinematics", "make_comparison", "make_report", "overview", "plot_bao",
           "plot_hubble", "plot_kinematics", "plot_supernovae", "plot_triangle", "plot_triangles"]
