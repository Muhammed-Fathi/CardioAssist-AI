# Graduation discussion — likely examiner questions

Answers are intentionally concise, undergraduate-readable and evidence-bounded. “Reported” means an existing historical aggregate, not a newly rerun result. No answer implies clinical readiness.

1. **What is the exact research question?**
   Whether prespecified feature panels discriminate source-defined current angiographic CAD status within each historical referred dataset under internal resampling. This is not prediction of future heart attack or population screening risk.

2. **Why are there only 303 Cleveland observations?**
   That is the historical Cleveland source cohort size used by the prior authorized internal experiment. It was not chosen because a calculation proved it adequate; the project's sample-size review says adequacy is not established.

3. **Why use five features?**
   The D-047 panel was restricted to five source-defined resting fields and excluded fields likely to encode the angiographic reference or have timing concerns. This lowers input complexity but does not establish true pre-angiography measurement for every record.

4. **Five fields sounds like five parameters—is it?**
   No. Reference coding expands chest-pain type and resting ECG categories. The five Cleveland fields imply eight LR slope coefficients, excluding the intercept.

5. **Why logistic regression instead of a neural network?**
   With only 303 records, a regularized LR is a reasonable transparent low-complexity candidate; a constrained forest was also compared. The registered selection rule favors LR when within 0.01 of the best inner AUROC. There is no neural network result to cite, and complexity alone does not establish better prediction.

6. **Was LR selected because it looked best after seeing test data?**
   The registered rule selects using inner CV and prefers LR if within 0.01 of the best family. Reported selection was 19/20 Cleveland and 20/20 UCI-412 outer folds. That frequency partly follows directly from the parsimony rule; it is not evidence of universal superiority.

7. **What is the primary Cleveland result?**
   The existing D-047 review reports the inner-selected procedure AUROC 0.8271, with repeat-to-repeat population SD 0.0097. It is historical internal exploratory evidence, not an independently rerun result or clinical accuracy claim.

8. **What does ±0.0097 mean?**
   It is descriptive variability across four repeated-CV runs on the same 303 participants. It is not a standard error, confidence interval, or variability across four independent cohorts.

9. **Can we compare Cleveland AUROC 0.8271 to UCI-412 0.9107?**
   No head-to-head ranking is justified. The sources differ in cohort composition, panel, target wording and unresolved measurement semantics. Neither source was an external test of the other.

10. **What does the UCI-412 study add?**
    It demonstrates a source-specific 16-field nested-CV exercise on a distinct historical cohort using the same disciplined modeling pattern. It is not replication, pooled evidence, or validation of Cleveland; its pretest timing remains unverified for all 16 fields.

11. **Why not merge all available heart-disease data?**
    Some sources overlap (UCI-411 shares the UCI-412 participants), while endpoints, field definitions, time points and populations differ. Pooling without proven identity independence and harmonization can leak labels and create misleading estimates.

12. **Is UCI-411 another 303-person external validation set?**
    No. UCI describes it as an extension, and the project's source audit records the same 303 participants; it also adds angiography-related artery fields. It is unsuitable as an independent cohort for this claim.

13. **Are the five Cleveland variables definitely measured before angiography?**
    Not for every record. They are a plausible resting panel, but the historical dataset does not certify per-record timing. That limits any claim about real-world pretest use.

14. **What is wrong with UCI-412 feature timing?**
    The owner material does not provide a per-field collection timestamp or full codebook. The source audit records 0/16 owner-verified pre-angiography fields and unresolved units/semantics for BP, PR and symptom indicators.

15. **What does the model's outcome represent?**
    Historical current CAD presence as defined by angiography in each source. Cleveland's label description uses >50% wording; UCI-412 uses ≥50%. This is not future event risk or a validated severity measure.

16. **Did preprocessing leak test data?**
    The committed procedure puts imputation, encoding and scaling in fold-contained pipelines. Inner model selection uses outer-training data only; the outer held-out fold is scored once. Code and tests support the implementation claim, while historical outputs retain their documented provenance status.

17. **How was calibration handled?**
    The pipeline includes a cross-fitted logistic calibration route using inner out-of-fold predictions inside outer training, then applies it to the outer test fold. Calibration diagnostics are descriptive and do not establish useful real-world probability estimates.

18. **Why no ROC curve in the presentation?**
    AUC alone does not define the curve. Admissible point-level predictions are not available in the public evidence package, so drawing a curve from AUC would invent data. We report the aggregate metrics instead.

19. **What do SHAP and LIME explain?**
    They describe how a particular fitted model maps inputs to its output under a chosen background or perturbation setup. They do not identify biological causes or prove a feature caused a patient's disease.

20. **How do you check SHAP?**
    The implementation declares the target score scale and checks additivity: baseline plus contributions should reconstruct the model output within tolerance. It also groups encoded terms back to raw features. That is a software/model-faithfulness check, not a clinical validity test.

21. **How do you check LIME?**
    It queries the model over perturbed local examples and measures surrogate fidelity; the implementation separately checks stability across seeds. A stable explanation can still be inaccurate, so either weak fidelity or stability can make the result abstain.

22. **What is the difference between a synthetic demonstration and a medical result?**
    A synthetic demonstration uses fabricated rows to test code flow, schemas and safeguards. It can show that software behaves as designed; it cannot show that a model works for real patients.

23. **Did AI-9.1 show laboratory features make the model worse?**
    No. Its negative AUROC difference (−0.0344) arose in fabricated data with invented labs and missingness. It shows the paired analysis machinery can report a negative result; it says nothing about real labs.

24. **Did AI-10.1 validate the model on Hungary?**
    No. Both development and “site” cohorts were fabricated. It rehearsed a frozen one-shot evaluation path; real Hungary eligibility, independence, semantics, target and precision are still unresolved.

25. **Can synthetic data increase effective independent sample size?**
    No. Generated rows do not add independent people or new population information. Synthetic augmentation might be tested for utility, but must be fold-local and checked for fidelity, invalid combinations, duplicates and leakage.

26. **What does the Riley 382 number mean?**
    Under a chosen 95% half-width of 0.05 and the historical Cleveland proportion 139/303, one outcome-proportion precision criterion gives 382; a separate approximate MAPE criterion gives 459 at p=8. Both are conditional planning quantities, not universal minimums or proof that n=382/459 is sufficient for every model or claim.

27. **Is the current model externally validated?**
    No. There is no completed eligible real external evaluation. A locked Hungary assessment is a possible future question only after identity, target, timing, data rights, precision and human approval gates.

28. **Is this system clinically validated or safe to diagnose?**
    No. These are historical exploratory CAD-presence benchmarks and synthetic engineering evidence. There is no clinical validation, diagnosis claim, treatment advice, future-event risk or clinical-readiness conclusion.

29. **How does this research connect to the prototype?**
    It informs a source/version-aware model contract and provides evidence for an intended educational demonstration. The broader React and Flutter clients call FastAPI; backend authorization/provenance gates are meant to control isolated OCR and AI workers. Research experiments do not automatically become serving models.

30. **What happens when a doctor reviews the output?**
    Doctor review should be recorded as a separate human action; it must not alter or overwrite the historical model output. This is an integration principle, not a claim that the prototype is clinically approved.

31. **Why use reporting frameworks if the model is not validated?**
    TRIPOD+AI helps disclose what a model study did and did not report; PROBAST+AI helps structure bias/applicability assessment. Neither is an approval stamp, and the existing project crosswalk has incomplete items.

32. **What is the most important next scientific step?**
    First resolve the highest-impact source and external-readiness questions—not add model complexity. A conditional, untouched external test is only appropriate if independent reviewers establish compatible data and separately authorize a frozen assessment. Otherwise record a no-go.

33. **Does the M3a report establish that its UCI-412 run was authorized?**
   No. The synthesis records maintainer-reported aggregates from a historical run, but current `AGENTS.md` and `docs/DECISIONS.md` keep D-048 proposed/not authorized. This package preserves the evidence status and flags the discrepancy; an owner must reconcile it before making an authorization claim.

34. **What has not been run in this checkpoint?**
   No real or synthetic experiment was rerun, no model was trained, no raw data or bundle was accessed, and no external evaluation or synthetic augmentation experiment was performed. This package is static documentation only.
