# MN — Okta → Terraform Discovery (Python)

A Python port of `../discover.sh` with **full `okta/okta` (~> 4.0) provider
coverage**, including the tenant's **custom Okta user-profile attributes**
(both the schema definitions and per-user values).

The tool is **read-only** against Okta. It never creates, updates, or deletes
any Okta resource — it only issues `GET` requests and writes local `.tf` files.

## Requirements

- Python 3.9+ (standard library only — no `pip install` needed).
- An Okta SSWS API token owned by a Super Admin or Read-Only Admin.

## Usage

```bash
# From this MN/ directory:
export OKTA_ORG_NAME=dev-12345          # the REAL org subdomain, not sso.jestin.moe
export OKTA_API_TOKEN=00abc...
export OKTA_BASE_URL=okta.com           # or oktapreview.com for sandbox orgs
export INCLUDE_USERS=true               # optional — see note below

python3 discover.py                     # writes .tf files into ./generated/
```

Or pass flags instead of env vars:

```bash
python3 discover.py --org dev-12345 --token 00abc... --include-users --out generated
```

> **Important:** `sso.jestin.moe` is the custom OIDC end-user domain. The
> management API needs the underlying org subdomain (Admin Console → Settings →
> Account → Okta Domain), e.g. `demo-jestinmoe`.

After it runs:

```bash
cd generated
terraform init
terraform plan -generate-config-out=generated_resources.tf   # fills attribute gaps
terraform apply                                               # executes imports
terraform plan                                                # goal: No changes.
```

## Files

| File | Purpose |
|---|---|
| `discover.py` | Entrypoint + one discoverer per Okta resource family. |
| `okta_client.py` | Read-only API client: SSWS auth, pagination, 429 backoff. |
| `hcl.py` | Slug generation, HCL string/list/bool emitters, import blocks. |
| `generated/` | Output — `*.tf` per family, `imports.tf`, `import_report.md`. |

## Custom user profile attributes

This is the main addition over the bash script. Custom attributes are captured
two ways:

1. **Schema** — every custom property on the default user type becomes an
   `okta_user_schema_property` (base properties become
   `okta_user_base_schema_property`). Group custom attributes become
   `okta_group_schema_property`.
2. **Values** — with `--include-users`, each user's custom attribute values are
   emitted into `okta_user.custom_profile_attributes` via `jsonencode({...})`,
   while standard base fields (department, title, manager, etc.) map to the
   provider's top-level `okta_user` attributes.

## Coverage

Everything the bash script covered, **plus**: user schema (custom + base),
user types, group schema, group rules, app group assignments, additional app
sign-on modes (basic auth, secure password store), device assurance policies,
IdP `APPLE` social type, security notification emails. See the module docstring
in `discover.py` for the exhaustive resource list.

### Not auto-generated (noted inline in output)

Secrets that Okta will not return over the API (client secrets, signing keys,
CAPTCHA secret keys, cert private keys) are stubbed as `REPLACE_ME`. Large
fan-out resources — per-brand × per-template × per-language
`okta_email_customization`, `okta_email_sender`, `okta_admin_role_targets`,
`okta_user_factor_question` — and Identity Governance/OIG, identity sources,
agent pools, and API service integrations are out of scope. Run
`terraform plan -generate-config-out` to reconcile any attribute gaps.
