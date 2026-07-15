# License secret references

ITOps Desk does not store actual license keys or license secrets in the MVP.

Actual secrets are stored in a KeePass/KeePassXC `.kdbx` database on the protected NAS share
`OSLK`.
ITOps Desk stores only metadata that helps an authorized administrator find the corresponding
KeePassXC entry.

## Target architecture

```text
NAS protected share: OSLK
└── ITOpsDesk-Licenses.kdbx
    └── Software
        ├── Microsoft
        ├── Adobe
        ├── JetBrains
        ├── Antivirus
        └── Network

Administrator workstation
└── KeePassXC opens the .kdbx file from the protected NAS share

ITOps Desk
└── stores provider/reference metadata only; no secret value and no NAS credentials
```

## DevOps setup checklist

1. Create the protected NAS shared folder `OSLK` for license secrets.
2. Restrict access to the dedicated admin group `OSLK-admin`.
3. Disable guest access, public links and broad inherited access.
4. Enable NAS shared-folder encryption when available.
5. Enable snapshots or versioning for the protected share using the approved retention policy
   below.
6. Configure encrypted NAS backups using the approved retention policy below and document the
   restore process.
7. Create `ITOpsDesk-Licenses.kdbx` in the protected share.
8. Install KeePassXC on authorized administrator workstations.
9. Confirm that at least two authorized administrators can open the database.
10. Store the emergency master passphrase in a sealed envelope in the manager's physical safe.
    Access is controlled by `OSLK-admin` through the approved offline break-glass procedure.

## NAS requirements

- NAS may be Synology, QNAP or equivalent internal storage.
- The protected share name is `OSLK`.
- Access must be limited to the internal network or VPN.
- Use named users or directory-backed groups; do not use shared NAS accounts.
- Access must be granted only to `OSLK-admin` and explicitly approved service accounts, if any.
- The `.kdbx` file must not be stored in the ITOps Desk repository, media directory, container
  volume or ordinary application backup.
- Backups of the `.kdbx` file must be encrypted and protected with the same care as the active
  file.
- Restore tests must include opening a restored `.kdbx` copy with KeePassXC.

## Approved snapshot and backup policy

Use the following retention policy for `OSLK/ITOpsDesk-Licenses.kdbx`:

Snapshots on the NAS share:

- hourly snapshots retained for 48 hours;
- daily snapshots retained for 30 days;
- weekly snapshots retained for 12 weeks;
- monthly snapshots retained for 12 months.

Encrypted backups:

- daily backups retained for 30 days;
- weekly backups retained for 12 weeks;
- monthly backups retained for 12 months.

Operational rules:

- Create a manual snapshot after each substantial KeePassXC database change.
- Do not rely only on snapshots stored on the same NAS.
- Test restore of the `.kdbx` backup before production launch and at least quarterly.
- A restore test must include opening the restored copy in KeePassXC.

## KeePassXC workstation requirements

- Authorized administrators open the NAS-hosted `.kdbx` with KeePassXC.
- Configure auto-lock when the workstation is locked or idle.
- Configure clipboard clearing after a short interval.
- Do not enable browser integration for this database unless a later security review approves it.
- Do not export the database to CSV, XML, HTML or other plaintext formats.
- Do not copy the `.kdbx` to personal devices or unmanaged storage.

## Master key policy

For the MVP, use a strong master passphrase for `ITOpsDesk-Licenses.kdbx`.

Do not bind the database to a single Windows account or single workstation, because losing or
decommissioning that workstation could block access to license secrets.

The `OSLK-admin` group is responsible for maintaining emergency access to the master passphrase
through an approved offline break-glass process. The emergency passphrase must not be stored in
ITOps Desk, the repository, NAS plaintext files or ordinary ticket/asset attachments.

Approved break-glass location:

- sealed envelope in the manager's physical safe;
- access permitted only through the `OSLK-admin` emergency procedure;
- every opening must record date, actor, reason and follow-up rotation decision.

If a key file is introduced later:

- do not store the key file in the same NAS folder as the `.kdbx`;
- back it up separately through an approved secure process;
- document recovery steps before using it in production.

## KeePassXC entry structure

Recommended group layout:

```text
Software
├── Vendor
│   └── Product / Edition / License identifier
└── Vendor
    └── Product / Edition / License identifier
```

Recommended entry fields:

- Title: product, edition and license identifier.
- Username: vendor account or owner when relevant.
- Password: actual license key or activation secret.
- URL: vendor portal or contract portal when relevant.
- Notes: contract context without duplicating unrelated secrets.
- Custom fields: contract reference, supplier, entitlement quantity, support end date.

## ITOps Desk reference fields

`LicenseSecretReference` should store:

- `provider`: `PASSWORD_MANAGER`.
- `provider_name`: `KeePassXC`.
- `external_identifier`: NAS share, database name, group path and entry title.
- `masked_value`: a masked display value such as `*****-*****-*****-12345`.
- `responsible_unit`: organizational unit that owns the reference.
- `owner_contact`: person or team responsible for keeping the external entry valid.
- `last_verified_at`: last successful verification timestamp.
- `verified_by`: user who verified the reference.
- `verification_status`: `UNVERIFIED`, `VERIFIED`, `BROKEN` or `ROTATION_REQUIRED`.
- `notes`: operational notes without actual secrets.

Example:

```text
provider = PASSWORD_MANAGER
provider_name = KeePassXC
external_identifier = NAS://OSLK/ITOpsDesk-Licenses.kdbx / Software / Microsoft / Windows Server 2022 / Volume License
masked_value = *****-*****-*****-12345
```

## Application rules

- ITOps Desk must not mount the NAS share for this workflow.
- ITOps Desk must not receive NAS credentials.
- ITOps Desk must not read, parse, cache or export the `.kdbx` file.
- ITOps Desk stores references and masked values only.
- Creating, updating, verifying, opening or deleting a reference must create an audit event.
- Ordinary reports and exports must exclude actual secrets and show only masked reference metadata.

## Operational risks

- The external reference can drift if the KeePassXC entry is renamed, moved or deleted.
- Concurrent editing can create conflicts if multiple administrators edit the `.kdbx` at the same
  time.
- Losing the master passphrase can make the `.kdbx` unrecoverable.
- NAS backup compromise exposes the encrypted `.kdbx`; the master passphrase must remain separate.

## Review cadence

- Verify references at least quarterly.
- Test restore of the `.kdbx` backup before production launch and then on an agreed schedule.
- Review membership of `OSLK-admin` after staff changes and at least quarterly.
