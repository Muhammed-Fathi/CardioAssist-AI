# IBEE-R2 exact source transfer — manifest

**Transfer method:** each path was read directly from the pinned source commit
with `git cat-file -p <commit>:<path>` and written byte-for-byte. Arena 1's
branch was **not** merged; no cherry-pick, no three-way merge, no subtree join.

**Verification:** every transferred path was re-hashed with
`git hash-object <path>` and compared to the source commit's blob identity. All
matched exactly (see `test_ibee_r2_transfer.py`).

| field | value |
| --- | --- |
| source commit | `7cc7e50782b8ea90198fa4d765d3bdf761ac51f8` |
| source tree | `c527c910ef64824adecd03dcccf5bb180bb80cff` |
| transferred paths | 10 |

## Per-path blob identity

| path | blob | bytes |
| --- | --- | --- |
| `docs/term1/explanation_engine/IBEE_R2_D4_HANDOFF.md` | `7eb5eaef687b200fde2d3b1373139a3bfeec4d27` | 7442 |
| `docs/term1/explanation_engine/INTEGRATION_HANDOFF.md` | `1f00eff79ff76b5d9d23a1a062f2fd57a79e63cf` | 14355 |
| `term1_explanations/README.md` | `a3f2b960591c1edf35737b784d23205c8c70afe6` | 5743 |
| `term1_explanations/__init__.py` | `9a467c5eb9a36a16cc9e4b69d2bcaac2c603b36f` | 2492 |
| `term1_explanations/message_catalog.json` | `1ba0ec5f26b418d2f8c021e135e3ed67495bedf3` | 22191 |
| `term1_explanations/messages.py` | `97b0c34e786a7b86c10c6f9c7672707cce3d762d` | 2552 |
| `term1_explanations/patient_b.py` | `a43f2b94a9afbb5f246f6a17617f1f9ab08e006e` | 21822 |
| `term1_explanations/provenance.py` | `f3bd54ab1bc7b9878255720c67245f2047ddcd91` | 20215 |
| `term1_explanations/schema/patient_b.schema.json` | `9447080f62bf78027be709119fb86fdf72cf7b68` | 10308 |
| `tests/term1_explanations/test_patient_b_r2.py` | `62c8b24da8e41a5d3e93ce84f6165adfcf6445e1` | 14377 |

## Paths deliberately NOT transferred

`term1_explanations/engine.py` and `term1_explanations/constants.py` are
unchanged by R2 (verified: `git diff 6ca8f60e 7cc7e507` touches neither), and the
local copies are already byte-identical to the R2 source:

```
engine.py     local = 46d13e1b93d9805ba00d3a5d2c207a29ca3755ed
              R2    = 46d13e1b93d9805ba00d3a5d2c207a29ca3755ed
constants.py  local = e90169b6dbb515c65975624823586095789f8f61
              R2    = e90169b6dbb515c65975624823586095789f8f61
```

They are recorded here so the transfer is auditable as *complete*, not merely
*the diff of one branch*: R2's renderer depends on them and their identity is
asserted, not assumed.
