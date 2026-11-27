# Optional CI integration
Add these steps to the customer's existing protected pull-request workflow after code checkout and Python setup. Review organization's runner and access policies. Do not enable deployment automatically.

```yaml
- name: DataForge lifecycle integrity
  if: ${{ hashFiles('dataforgeai/registry/state.json') != '' }}
  run: python dataforgeai/toolkit/da.py registry verify
- name: DataForge regression tests
  run: python -m unittest discover -s dataforgeai/tests -v
```
A human/code-owner review must also inspect baseline pointers and approval records in Git diff, reconcile concurrent catalogs, verify real platform tests and approved model evidence. Local reviewer labels are not an authentication mechanism. Protect registry modifications with Git rules and CODEOWNERS. Runtime/environment snapshots may be stored in approved private artifact storage if not allowed in Git. This example does not automatically merge, fetch, approve, promote or deploy.
