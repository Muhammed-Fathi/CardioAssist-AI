"""CardioAssist AI — Term 1 bilingual dashboard (UI01–UI04 + UI-R1 preparation).

A standalone Streamlit *demonstration* client for the Term 1 patient and doctor
experience. It is deliberately inert:

* it never executes a model, an LLM, an OCR engine or a translation service;
* it contains exactly one transport boundary
  (:mod:`term1_dashboard.transport`): the default ``demo`` transport reads the
  pinned fixtures, and the ``http`` transport is *prepared but inert* -- it
  refuses every operation until a base URL is configured and the backend
  contract for it is served;
* it renders pinned, byte-identical IBEE fixtures (see
  :mod:`term1_dashboard.ibee.fixtures` and ``data/ibee/SOURCES.json``);
* the patient role is rendered from the IBEE patient projection, which is
  ``PATIENT_DISPLAY_UNAUTHORIZED`` / ``STATUS_ONLY``;
* the richer patient explanation screen is the **proposed Patient B design
  study** (:mod:`term1_dashboard.views.patient_b_study`): pinned IBEE-R1
  proposed schema + its two fabricated examples, in the separate reviewer area
  behind a gate, never reachable from a patient or doctor session.

Everything scientific is *displayed*, never recomputed. The only arithmetic
this package performs is (a) relative-magnitude checks used to confirm the
payload it was given is the one the pinned contract describes, and (b) chart
geometry that does not change a value.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "1.1.0"
