# Clinical evidence scope — draft contract

Four registers follow the existing mental-health bridge translation map. Research
and non-diagnostic wellness are descriptive scopes. Clinician-support and
medical-device registers are candidates only. Selecting a register grants no
permission for deployment, diagnosis, treatment or device use.

The offline validator checks completeness and fixed governance fields. A valid
draft is not an ethics review, clinical approval, evidence grade or regulatory
authorization. Review the substantive adequacy of consent, stopping,
escalation, adverse-event and privacy plans separately. No participant data
are needed. HOLD / CONDITIONAL, scientific_pass=false,
asankhata_firewall_intact=true and DIAGNOSTIC_FLOAT_ONLY remain in force.

## Evidence boundaries

Bowen et al. (2014), https://doi.org/10.1001/jamapsychiatry.2013.4546
randomized aftercare packages after initial substance-use treatment. Follow-up
self-report and limited biological verification do not establish a
moment-level mechanism or universal transfer.

Garland et al. (2022), https://doi.org/10.1001/jamainternmed.2022.0033
compared MORE with supportive psychotherapy in adults with chronic pain and
opioid misuse receiving long-term opioid therapy. The misuse index combines
report, interview and urine screening; follow-up attrition limits interpretation.
Neither trial isolates a contemplative mechanism or establishes safety for all
populations. Adverse-event ascertainment and eligibility must be checked in
the original methods before extrapolation.

## Use

Construct a ScopeDraft with an explicit Register, ProtocolDraft and SafetyDraft;
call validate. Empty errors mean the required declarations are present only.
Safety declarations must explicitly retain usual support, permit withdrawal
without penalty and require human review. These are declarations, not verified
implementation or approval. All free-text content requires independent human review. No participant-level
inference, intervention, clinical recommendation or attainment claim is supported.
