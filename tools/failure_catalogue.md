# Failure catalogue

The current part contracts, 4G overrides and 5H controls govern use. These are safe summaries for engineering, never automatic notification authority. A wait, a withheld result and a fault have different consequences. Tell a user about impact through P2. P12 handles actionable failures, including failure of an alert. Delivery is a separate operation. No named route is enabled by its presence here.

DR-032 reserves both code cases for v2. DR-033 governs new passwords. The suspended access rule follows 4G. P4 under 5H requires a converter failure to reach P12 immediately. The gateway preserves the recorded host exception under DR-026 only within its scope. Reconcile any uncertain effect before retry and check current permission on every replay.

| Code | Part | Meaning | User impact | Owner alert | Remedy |
| --- | --- | --- | --- | --- | --- |
| `access.allowance_used` | 2, 11 | A chargeable action has no available allowance | Explain the limit and how to request more | No | Keep work and unsent input. Recheck before Continue. Permit separately funded duties. |
| `access.code_refused` | 2 | v2 only. A code is wrong, expired or exhausted | In v2 only, explain that the code failed | Only if it repeats | Never issue, recover or confirm by code in v1 |
| `access.codes_limit` | 2 | v2 only. Requests for codes reached a limit | In v2 only, explain when another request is possible | When the system-wide daily limit is reached | Never issue, recover or confirm by code in v1 |
| `access.joining_full` | 2 | Daily account capacity is exhausted | Joining is paused | Yes | Preserve existing access and recheck capacity before joining |
| `access.keeping_failed` | 2 | Scheduled account maintenance failed | Explain any impact on access | Yes | Reconcile the missed job before repeating work |
| `access.not_signed_in` | 2 | No current authorised session | Sign in to continue | No | Mask private state and obtain fresh authority |
| `access.not_yours` | Any | Reference absent or outside current scope | This item is unavailable | For another account or denied owner access, otherwise on recurrence | Withhold existence and content. Check the current account. |
| `access.other_site` | 2 | Origin or request proof is invalid | Reopen NM and retry | Only if it repeats | Refuse without effect and renew origin proof |
| `access.password_weak` | 2 | New password fails the accepted password rules | Explain the permitted length without echoing input | No | Ask for another password without changing an existing one |
| `access.signin_failed` | 2 | Sign-in proof was not accepted | Sign-in did not finish. Try again. | Only if it repeats | Apply limits and allow fresh proof without identifying accounts |
| `access.suspended` | 2, 11 | The requested action is restricted by suspension | Explain restricted access and support | No | Allow only currently permitted restricted actions |
| `access.terms_changed` | 2 | Current agreement is missing for this action | Show the differences and available choices | No | Block new reliance and preserve permitted existing rights |
| `access.too_many_tries` | 2 | An attempt limit applies | Wait before trying again | Only if it repeats | Enforce both identity and origin limits |
| `agent.code_error` | 7 | Model work failed in NM code | Work has paused | Yes | Keep confirmed work and investigate before resuming |
| `export.failed` | 4 | The required export failed | The requested file is unavailable | Yes | Keep the authorised source and regenerate after remedy |
| `export.pdf_failed` | 4 | PDF conversion or verification failed | Offer checked Word when allowed | Yes | Withhold the PDF and reconcile temporary files |
| `export.template_not_used` | 4 | The requested template could not be honoured | Identify the departure before release | No | Obtain a permitted alternative or hold the export |
| `gateway.connection_opened` | 11 | Service certificate indicates interception outside the temporary DR-026 exception | Sending paused to protect the matter | Yes; use independent health if mail is affected | Send nothing. Restore verified trust before Continue. |
| `gateway.instructions_not_approved` | 11 | Instructions lack matching approval | Work is held for approval | Yes | Block release and verify the exact version |
| `gateway.key_missing` | 11 | The requested service has no usable credential | The service is unavailable | Yes | Keep work and restore the approved route |
| `gateway.mail_failed` | 11 | Notification delivery failed | Show the unsent state where relevant | Yes; independent health only, never mail | Escalate without another recursive mail attempt |
| `gateway.not_allowed` | 11 | Destination, material or purpose is outside authority | The transfer is blocked | Yes | Prevent dispatch and check the applicable approval |
| `gateway.page_not_allowed` | 11 | A web destination or page is outside authority | The page is unavailable | No | Do not request it. Use a permitted source. |
| `gateway.provider_refused` | 11 | An approved service declined work | Explain what could not be completed | Only if it repeats | Classify effect and wait for remedy |
| `gateway.provider_temporary` | 11 | A provider is temporarily unavailable | Show the waiting stage and reason | No | P6 may retry known pre-effect failure within bounds |
| `handover.refused` | Any | Card, version, authority or request does not fit | Explain a safe remedy if work is affected | Only if it repeats | Reject before effect. Refresh authority or repair the contract. |
| `health.check_failed` | 12 | A required health result is missing or failed | Show affected availability | Yes | Escalate independently and check recovery |
| `library.index_unusable` | 10 | A required search index cannot be used | Identify the search limitation | Yes | Hold dependent conclusions and restore the verified index |
| `library.unavailable` | 10 | A source collection is inaccessible | Explain missing coverage | Yes | Preserve sound results and retry only eligible reads |
| `model.output_did_not_fit` | 7 | The model response still fails its contract after correction | Explain any hold | No | Withhold the candidate and recheck affected work |
| `paper.damaged` | 9 | A file cannot be read intact | Identify the affected document | No | Ask for an intact copy |
| `paper.kind_not_read` | 9 | The file format is unsupported | Explain supported alternatives | No | Do not infer content. Request a supported copy. |
| `paper.language_not_read` | 9 | The language cannot be read reliably | Identify the affected material | No | Seek a usable source and keep the limitation visible |
| `paper.locked` | 9 | A protected document cannot be opened | Request an accessible copy | No | Do not bypass protection |
| `paper.unreadable_now` | 9 | Reading could not finish now | Show the gap and affected location | No | Resume from the last verified receipt after recovery |
| `records.balance_differs` | 12 | Accounting evidence conflicts | Explain a disputed amount when affected | Yes | Hold reconciliation and avoid automatic adjustment |
| `records.keeping_failed` | 12 | Required records maintenance did not finish | Explain any affected operation | Yes | Keep expiry enforced and reconcile missing work |
| `records.unwritable` | 12 | Primary evidence could not be recorded | Explain a hold only when work is affected | Yes | Flush protected fallback. Reconcile in order. If both fail, stop risky work. |
| `step.ended_without_record` | 12 | A due completion is missing | Show the affected operation as unconfirmed | Yes | Check the original identity before resumption |
| `store.archive_failed` | 5 | Archiving could not complete | Report affected availability | Yes | Keep the current protected copy and verify recovery |
| `store.backup_failed` | 5 | A required backup is missing or unusable, or its deletion-list transfer failed | Explain any impact on protection | Yes | Escalate and verify the restored position |
| `store.busy` | 5 | Bounded local contention retries are exhausted | Work is waiting for storage | No | Preserve identity and check for prior commit |
| `store.clear_failed` | 5 | Required clearance could not be verified | Explain the unresolved restriction | Yes | Keep access fenced and verify clearance |
| `store.delete_failed` | 5 | Deletion is incomplete | Show outstanding deletion | Yes | Keep access frozen and resume the recorded operation |
| `store.file_damaged` | 5 | Stored data failed integrity verification | The affected item is unavailable | Yes | Isolate and recover only under current authority |
| `store.file_missing` | 5 | A required database file is missing | The item is unavailable | Yes | Refuse empty replacement. Verify the protected position before recovery. |
| `store.key_missing` | 5 | The required local key is unavailable | The protected operation is unavailable | Yes | Hold access and verify authorised recovery |
| `store.version_mismatch` | 5 | Saved work has no compatible conversion | The affected operation is paused | No | Hold incompatible work and recheck the step before retry |
| `store.version_unknown` | 5 | A persisted format lacks a known mapping | The affected operation is paused | Yes | Hold until a verified migration is available |
| `store.write_failed` | 5 | A storage write lacks confirmation | No change has been confirmed | Yes | Reconcile the same identity before any retry |
| `turn.safety_stop` | 6 | A turn reached a mandatory stopping condition | Explain the pause and available actions | No | Preserve work and recheck permission and limits |
| `turn.step_repeats` | 6 | Work repeats without useful progress | Explain why work has paused | Yes | Hold the turn and resolve the repeated step |
| `unclassified` | Any | An unexpected fault lacks a more specific code | Explain affected work without internal details | Yes | Record safe diagnostics and investigate |
| `upload.malware` | 9 | The safety scan rejected an upload | File refused by the safety check | No | Block further processing and ask for a safe source |
| `upload.too_large` | 2 | An upload exceeds the accepted limit | Show the applicable limit | No | Refuse before processing and request a smaller file |
| `upload.unchecked` | 9 | The required safety scan is unavailable | Explain the safety hold | Yes | Keep the file unavailable until clearance |
| `web.not_asked` | 10 | The current request does not authorise web access | Explain that web access needs a current request | No | Make no web request |
