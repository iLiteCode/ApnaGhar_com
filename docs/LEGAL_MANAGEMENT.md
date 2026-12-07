# Legal Management

## Using it

1. Open **Admin > Legal Management > Legal Overview**.
2. Open a policy. Fill in every item listed under *Information needed from the administrator*, set the effective date and **Save Draft**.
3. **Submit for Review**. After a qualified lawyer has reviewed that exact text, an administrator with `legal.publish` chooses **Record Legal Approval** and names the reviewer. Any later edit cancels the approval.
4. **Publish**. A permanent version is recorded and the website shows it on the next page load.
5. FAQ items start inactive; **Activate** only reviewed answers.
6. Staff accounts have no legal access until a Super Admin assigns permissions in **Legal Settings**.

Marathi and Hindi are separate documents. Creating one copies the English text as a private draft that must be translated and reviewed; nothing is machine translated. Until a translation is published the website shows English and says so.

## Technical

| Item | Detail |
|---|---|
| Backend | `RealEstateApp_Api/legal_center.py`, `legal_sanitize.py`, `legal_drafts.py`, `management/commands/legal_setup.py` |
| Admin API (POST, staff token) | `/cust_api/admin_legal/` me, dashboard, list, detail, create, save, preview, review, publish, unpublish, archive, unarchive, versions, version, restore, acceptances, audit, settings, settings/save, permissions/save, faq/{list,save,status,delete,reorder} |
| Public API | `GET /cust_api/legal/documents`, `legal/document?type=|slug=&language=`, `legal/faqs`, `legal/signup-requirements`; `POST legal/pending`, `legal/accept` |
| Original routes | `get-term-conditions`, `get-privacy-policy`, `get-about-us`, `get-faqs`: same shape, published content, always HTTP 200. `api/add_term`, `add_privacy`, `add_about`, `add_faq`: closed (401 without a staff token, 410 with one) |
| Collections | `legal_documents`, `legal_document_versions`, `legal_acceptances`, `legal_audit_logs`, `legal_settings`, `faq_items`. Original `term_conditions`, `privacy_policy`, `faqs`, `about_us` are only read |
| Permissions | `legal.view, create, edit, publish, archive, restore, view_acceptance, manage_settings` |
| Set-up | `python manage.py legal_setup --settings=docker_settings --backup-dir <folder>` (idempotent; `--dry-run` available) |
| Tests | `tests/legal/e2e_legal_api.py`, `tests/legal/e2e_legal_ui.py`: isolated database only |

## Known limitations

* The customer website has no server-side login session (APIs identify a customer by `user_id`). Acceptance recorded **at sign up** happens inside the OTP-verified registration flow. A **re-acceptance** by an existing user is only as strong as that `user_id`.
* Older mobile app builds that do not send `legal_acceptance` cannot complete sign up once Terms or the Privacy Policy are published, unless enforcement is switched off in Legal Settings.
* Account deletion in the platform is a soft delete; there is no automated erasure or retention job.
* PDF download is the browser's *Print / Save as PDF*.

## Items for legal review (checked 3 December 2026)

This list is an aid for a qualified reviewer. It is **not** a statement that the platform complies with any law. Confirm each point against the official gazette text.

| Area | What to confirm | Source consulted |
|---|---|---|
| Digital Personal Data Protection Act 2023 and Rules 2025 | Rules notified 13 November 2025 in phases. Consent Manager provisions from 13 November 2026; most substantive duties (notice, security, breach reporting, retention, rights) from 13 May 2027. No amendment to these dates was found. Prepare notice, consent withdrawal, erasure, breach and children's data processes before May 2027 | [timeline](https://suhasbhairav.com/india/regulation/dpdp-rules-2025-commencement-timeline), [rules guide](https://dpdp-compliance.in/dpdp-rules) (secondary sources) |
| IT Act 2000 and Intermediary Rules 2021 (as amended 2026) | Whether ApnaGhar's intermediary duties apply; 2026 amendment reportedly in force from 20 February 2026 with a shorter general grievance resolution period (reported as 7 days) and shorter takedown periods. Sources differed on some timings | [Khaitan & Co](https://www.khaitanco.com/thought-leadership/MeitY-notifies-the-IT-Amendment-Rules-2026), [Mondaq](https://www.mondaq.com/india/it-and-internet/1749112/the-2026-it-amendment-rules-a-new-era-of-informatics-accountability) |
| Consumer Protection Act 2019 and E-Commerce Rules 2020 | Applicability to paid plans; grievance officer, acknowledgement (reported 48 hours) and redress (reported one month); refund and cancellation disclosures; later amendments | [Rules text](https://taxguru.in/wp-content/uploads/2020/07/Consumer-Protection-E-Commerce-Rules-2020.pdf) |
| IT (Reasonable Security Practices) Rules 2011 | Whether they still apply during the DPDP transition | not researched |
| RERA 2016 and state rules (for example MahaRERA) | Advertising of registrable projects, registration number display, and whether ApnaGhar's activity requires real estate agent registration | not researched |
| Payments | Razorpay merchant terms and RBI requirements for refund handling and published policies | not researched |
