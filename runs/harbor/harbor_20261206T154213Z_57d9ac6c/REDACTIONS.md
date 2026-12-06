# Redactions

Absolute paths in Harbor's own job records (config.json, lock.json, result.json,
trial logs) and in tool output were rewritten after the run so the committed evidence does
not carry the author's home directory:

| Original | Replaced with |
| --- | --- |
| the VeriForge checkout path | `<repo>` |
| the user's home directory | `<home>` |

91 files were rewritten. No other content was changed; rewards, test counts, outcomes and
timings are byte-for-byte as Harbor and the verifier wrote them.
