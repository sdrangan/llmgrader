"""The lab, step by step. Run it in this folder, and don't change it:

    python lab_build.py --list                      # the steps
    python lab_build.py --through points_check      # up to one step
    python lab_build.py                             # all of them
    python lab_build.py --grade grade_points        # have the first question graded. Paid

Follow the instructions, marked YOU in the list, and the lab runs the other steps. You write points.py, density.py and width.py. What a step makes is in results/.
"""
from llmgrader_lab.steps import FunctionStep, GradeStep, InstructionStep, Lab

from checks import KdeChecks
from density import Density
from points import Points
from width import Width

points = Points()
density = Density(points)       # it uses points.Xtr
width = Width(points)
checks = KdeChecks(points, density, width)

lab = Lab()
lab.add(InstructionStep("write_draw", "Complete the TODOs in draw(), in points.py"))
lab.add(FunctionStep("draw", points.draw))
lab.add(FunctionStep("points_check", checks.points_check))
lab.add(InstructionStep("write_plot", "Complete plot(), in points.py. Then look at results/scatter.png"))
lab.add(FunctionStep("plot_points", points.plot, files=["scatter.png"]))
lab.add(GradeStep("grade_points", question="Points"))

lab.add(InstructionStep("write_fit", "Complete kde() and fit(), in density.py"))
lab.add(FunctionStep("fit", density.fit))
lab.add(FunctionStep("density_check", checks.density_check))
lab.add(InstructionStep("write_plot_density", "Complete plot(), in density.py. Then look at results/kde.png"))
lab.add(FunctionStep("plot_density", density.plot, files=["kde.png"]))
lab.add(GradeStep("grade_density", question="Density"))

lab.add(InstructionStep("write_score", "Complete score(), in width.py"))
lab.add(FunctionStep("score", width.score))
lab.add(FunctionStep("width_check", checks.width_check))
lab.add(FunctionStep("plot_width", width.plot, files=["width.png"]))
lab.add(InstructionStep("explain_width", "Look at results/width.png, and explain in README.md what goes wrong at small and large widths"))
lab.add(GradeStep("grade_width", question="Best width"))

if __name__ == "__main__":
    lab.main()
