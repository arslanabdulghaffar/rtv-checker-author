<!-- D31_DRAFT_START -->
> **DRAFT — NOT READY FOR AUTHOR INVITATION.** The twenty measured example logs have not arrived. This repository currently contains the reviewed instructions, specifications and empty interface scaffold only. Arslan must complete and rehash the handoff before inviting the checker author. No example trajectories or expected answers have been invented.
<!-- D31_DRAFT_END -->

# Independent driving-checker author package

Implement one independent checker for each duty in `duties/`, using only its written specification and the documented drive-log fields. Each checker takes one log and returns `PASS` or `FAIL` plus a named statistic with units. Record ambiguities and assumptions for Arslan before deciding them. Do not train models or tune a checker to infer how an example was produced.

## Independence

- Work only from this repository. Never inspect or request the study's expert code, checker code, reference implementation, model outputs outside these examples, other author package or internal repository.
- AI tools are allowed only as helpers on this repository's text. Do not give them unrelated study materials, use a previous study conversation, search for existing implementations or request an answer key. Log their use in AI_USE.md and personally verify the work.
- Questions go to **Arslan only**. Do not coordinate interpretations with another author. Keep the repository private; Arslan handles invitations.
- The twenty example logs have no outcome labels or source-policy identities. They demonstrate data format, not the correct answer or every duty. Do not infer expected results from filenames or use them as a hidden grading target.

## Deadline

The invitation date is day 0. Submit **21 calendar days after the invitation date, by 23:59 KST (Asia/Seoul)**. Send Arslan a short progress check-in on **day 10**. One **7-day extension** is available on request to Arslan; it is not automatic.

<!-- AUTHOR_SCHEDULE_START -->
Invitation date: **not yet supplied by Arslan**. Exact check-in and due dates are pending the invitation. No calendar date is inferred from package creation.
<!-- AUTHOR_SCHEDULE_END -->

Arslan: once the invitation is sent, run `python set_invitation.py --invitation-date YYYY-MM-DD --freeze`, review the exact dates above, and commit the updated handoff. Record the date in KST. After approving the one extension, use the same invitation date and `--extension-approval "Arslan YYYY-MM-DD: approved" --freeze`.

## Files and interface

- `duties/*.json`: meanings, statistic windows and required decisions; these are specifications, not checker implementations.
- `DRIVE_LOG_FORMAT.md` and `drive_log.schema.json`: input contract. Unknown measurements are null, never fabricated zeros.
- `examples/*.json`: exactly twenty anonymized, measured development logs. Examples cover the two duties available in the admitted development cohort; other duties require implementation from the specs and author-created tests.
- `checkers.py`: seven empty functions. They intentionally raise `NotImplementedError`; there is no reference implementation.
- `runner.py`: validates input and output **format only**. It contains no expected labels, behavioral predicates, statistic calculations or correctness oracle.

Use Python 3.10 or newer; no third-party packages are required. Before editing, verify the handoff with `python verify_package.py`. Run `python runner.py` for input-format checks and `python -m unittest discover -s tests` for contract tests. Once you implement the functions, `python runner.py --run-checkers` checks result shapes; passing it says nothing about scientific correctness.

## Deliver

Commit your independent functions, your own behavioral tests, a description of the algorithms/windows/units, unresolved questions, and AI_USE.md. Do not add labels supplied by the study team. Do not change the specifications or input contract silently. Preserve the original handoff hashes; only Arslan creates a reviewed replacement handoff.
