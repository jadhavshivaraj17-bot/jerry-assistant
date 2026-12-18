# Weekly report job pack

A job pack is a local file named `jobs-pack.json`. It is imported into Jerry's data directory. Do not commit a filled pack, sample reports, or owner files to this repository.

`version` must be `1`. `jobs` is a non-empty list. Each job object requires:

| Field | Type | Rule |
| --- | --- | --- |
| `name` | string | Short label. No financial wording. |
| `instruction` | string | What to prepare, in the owner's words. |
| `template_sections` | list of strings | Headings, in order. |
| `inputs` | list of strings | Each one of `xlsx`, `xer`, `csv`, `pdf`, `docx`, `image`. |
| `outputs` | object | `format` is `docx`, `xlsx`, or `pdf`. `naming` is a pattern such as `{name}-v{version}`. |
| `schedule` | string | For example `weekly friday`. |
| `update_procedure` | string | How a later week should use the previous run. |
| `corrections` | list of strings | Style notes already learned. May be empty. |
| `review_rules` | list of strings | What the owner wants checked. May be empty. |
| `sample_files` | list of strings | Paths relative to the JSON file, usually under `samples/`. May be empty. |

A zip may hold `jobs-pack.json` and a `samples/` folder. Import copies that zip into the local data directory and rejects a path that escapes it. Jerry saves the report on disk and does not email it.
