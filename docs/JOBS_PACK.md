# Weekly report job pack

A job pack is a local file named `jobs-pack.json`. It is imported into Jerry's data directory. Do not commit a filled pack, sample reports, or owner files to this repository.

`version` must be `1`. `jobs` is a non-empty list. Each job object requires:

| Field | Type | Rule |
| --- | --- | --- |
| `name` | string | Short label. No financial wording. |
| `instruction` | string or list of strings | What to prepare, in the owner's words. |
| `template_sections` | list of strings or `{title}` objects | Headings, in order. |
| `inputs` | list of format strings, `{name, format}` objects, or a phrase | Known types are kept from text such as `pdf + rar/zip of editable pptx`. |
| `outputs` | object | `format` may be `pptx (editable deck)` and is mapped to `pptx`, `xlsx`, `docx`, or `pdf`. `naming` is a string or a list. |
| `schedule` | string or `{cycle, due_day}` | For example `weekly friday`, or `{ "cycle": "weekly", "due_day": "monday" }`. The deck data date uses that weekday. |
| `update_procedure` | string or list of strings | How a later week should use the previous run. A PowerPoint job copies last week's deck. |
| `corrections` | list of strings | Rules such as `progress never reduced from last week`. May be empty. |
| `review_rules` | list of strings | What the owner wants checked before the file is saved. May be empty. |
| `sample_files` | list of strings | Paths relative to the JSON file, usually under `samples/`. A comments file is not used as headings. |

A zip may hold `jobs-pack.json` and a `samples/` folder. Import copies that zip into the local data directory and rejects a path that escapes it. Jerry saves the report on disk and does not email it.
