"""CardioAssist AI — Term 1 bilingual dashboard (UI01–UI04 preparation).

A standalone Streamlit *demonstration* client for the Term 1 patient and doctor
experience. It is deliberately inert:

* it never calls a backend, a model, an LLM, an OCR engine or a translation
  service;
* it renders pinned, byte-identical IBEE fixtures (see
  :mod:`term1_dashboard.ibee.fixtures` and ``data/ibee/SOURCES.json``);
* the patient role is rendered from the IBEE patient projection, which is
  ``PATIENT_DISPLAY_UNAUTHORIZED`` / ``STATUS_ONLY``;
* the richer patient explanation screen is a **design-only preview** living in
  its own module (:mod:`term1_dashboard.views.design_preview`) and reading its
  own fabricated data, not the doctor payload.

Everything scientific is *displayed*, never recomputed. The only arithmetic
this package performs is (a) relative-magnitude checks used to confirm the
payload it was given is the one the pinned contract describes, and (b) chart
geometry that does not change a value.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "1.0.0"
