# Best Practice Analyzer rules

`BPARules.json` is Microsoft's Best Practice Analyzer rule set, copied unchanged from
https://github.com/microsoft/Analysis-Services/blob/50e8ce5028dd7046e73974ec69cb79af225e41b0/BestPracticeRules/BPARules.json
(commit `50e8ce5028dd7046e73974ec69cb79af225e41b0`, MIT licence).

The **Validate report** workflow runs Tabular Editor 2 with this copy instead of
downloading `master`, so a change in Microsoft's rules can't break CI without
a commit here. To update, download the new file, replace this copy and update
the commit above.
