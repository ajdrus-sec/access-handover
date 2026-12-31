# Who loses access when a shift changes?

Elin moved from packing to quality control. She can still edit label templates. Removing her from the packing group seems like the obvious fix. It leaves a second route through the relief team.

**[Read the generated review](REVIEW.md)** · [Inspect the case](transfer.json) · [Check the Windows and Linux runs](https://github.com/ajdrus-sec/access-handover/actions)

## CHG-014 · Four accounts, two proposed changes

```mermaid
flowchart LR
    E[Elin] -->|remove| P[packing]
    E -->|remove| R[relief]
    E --> Q[quality]
    O[Omar] --> P
    K[Kim] --> R
    L[Liv] --> Q
    P --> T[line-team]
    T --> G[label-editors]
    R --> G
    G --> W[labels.edit]
    Q --> I[inspection]
    I --> S[samples.record]
    classDef keep fill:#daf4e6,color:#123d32,stroke:#27815b
    classDef focus fill:#ffedc5,color:#4d3512,stroke:#b78524
    class Q,I,S keep
    class E,W focus
```

Arrows lead from a member to a parent group, then to a permission. The diagram leaves out the shared handover permission for clarity. The tests include it.

| Proposed action | Elin | Omar and Kim | Decision |
| --- | --- | --- | --- |
| Remove both links into label-editors | Loses label editing | Both lose required access | Reject |
| Remove Elin from packing and relief | Keeps sample entry and handover reading | No change | Submit for approval |

The tool compares every listed account against its approved rights. The proposed change never touches a live directory.

## Run the review

Download the repository and open a terminal in the extracted folder. The Python part needs Python 3.10+ and uses the standard library only.

```sh
python review.py transfer.json
python review.py transfer.json --check shared
python review.py transfer.json --check transfer
python -m unittest -v
```

The shared proposal deliberately exits with **1** because differences remain. The transfer returns **0** for a complete match. Invalid input or an unknown proposal returns **2**. Add `--json` to see the before and after paths for each account.

In PowerShell 7.3+ with Python on PATH, rehearse the change and its rollback:

```powershell
./Test-Transfer.ps1 -Proposal transfer
```

The script applies the edits to a temporary model, asks the Python reviewer to inspect the result, then tests the inverse edits. It deletes the temporary file when finished. Rolling back also restores Elin's unwanted permission. Keep the ticket open if that happens.

## Try to break the fix

In a copy of [transfer.json](transfer.json), remove the pair `["elin", "relief"]` from the transfer proposal, keeping the JSON valid. Run the check again. The permission is unchanged even though the membership list has changed. Inspect the remaining route in the JSON report.

## What the result means

- [review.py](review.py) runs a breadth-first search for each direct membership. It keeps one shortest explanation per membership and permission. Two paths that converge on the same parent stay visible when they start in different direct groups.
- [test_review.py](test_review.py) compares the search with an independent calculation on 250 repeatable synthetic graphs. It also checks cycles, duplicate fields, stale input, report consistency and effects on colleagues.
- [Test-Transfer.ps1](Test-Transfer.ps1) checks that the original reported paths return after rollback. Two proposals always start from the same input.

This is an offline, Active Directory-style training case. Group names are case-sensitive IDs. The input describes explicit allow grants only. It omits Windows deny rules, nested resource ACL inheritance, token refresh, primary groups and cross-domain behavior. A match depends on complete input and an accurate approval list. Confirm both with the resource owner before using this reasoning in a real ticket.

## Överlämning till nästa skift

> Elin har kvar etikettbehörigheten via både packning och inhoppsteamet. Ändrar vi de gemensamma grupperna påverkas även Omar och Kim. Be resursägaren bekräfta att Elin har avslutat båda uppdragen. Kontrollera efter godkänd ändring att hon kan registrera prover och läsa skiftloggen, att etikettredigering är spärrad och att kollegorna kan fortsätta arbeta.
