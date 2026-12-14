"""Grading scanned paper exams.  See plans/scanned_exam_grading.md.

The pipeline, one module per step:

- ``pagemap``  -- which template page belongs to which question (Stage 2).
- ``align``    -- match a scan's pages to the template's, allowing added paper.
- ``strip``    -- the cover stripper: anonymous PDFs and the private roster map.
- ``split``    -- the LLM exam parser: one set of pages per question.
- ``grade``    -- the LLM exam grader, and its review page.
- ``feedback`` -- a grade rendered as a Gradescope results.json card.
- ``release``  -- join grades to the roster and write signed feedback submissions.

Everything here needs PyMuPDF and NumPy (``pip install llmgrader[exams]``).
No step before ``release`` reads a student's identity, and only ``grade``
calls a model.
"""
