# CivicPulse – Database and Data Validation Design

**Project:** CivicPulse – Service Analytics Platform  
**Client:** Tarang Broadband Private Limited, Kochi  
**Development Team:** LogicVeda Technologies  
**Document Status:** Draft – Pending Review and Approval

---

## 1. Purpose

This document defines the database design, data validation rules, row disposition process, and audit requirements for CivicPulse.

The purpose is to ensure that monthly broadband support ticket data is ingested consistently, validated transparently, and stored in a structure that supports reliable operational analytics.

## 2. Scope

This design covers:

- Ingestion of 12 monthly ticket CSV files.
- Validation and normalization of ticket records.
- Storage of accepted canonical records in DuckDB.
- Tracking of quarantined and business-excluded records.
- Duplicate ticket identification and source-row traceability.
- Issue category, area, and plan standardization.
- Resolution time, repeat ticket, and SLA analysis.
- Data quality and ingestion audit records.

**Release 1.0 technology stack:**

- Python 3.11+
- DuckDB
- Parquet
- Pandas or Polars
- Pandera or Great Expectations
- Streamlit
- Docker
- GitHub Actions

## 3. Source Data and Data Dictionary

### 3.1 Source Files

The project receives the following source data:

1. Twelve monthly ticket CSV files covering November 2025 to October 2026.
2. One SLA targets CSV file containing issue categories and their corresponding HOME and BUSINESS resolution targets.

The monthly ticket files share a consistent column structure.

### 3.2 Monthly Ticket File Columns

| Source Column | Proposed Data Type | Description |
|---|---|---|
| TICKET_ID | VARCHAR | Identifier assigned to a support ticket |
| CREATED | TIMESTAMP | Original ticket creation timestamp |
| CLOSED | TIMESTAMP | Original ticket closure timestamp |
| ISSUE | VARCHAR | Original issue or complaint category |
| AREA | VARCHAR | Service area associated with the ticket |
| STATE | VARCHAR | Current or final ticket status |
| VIA | VARCHAR | Channel through which the ticket was received |
| CUST_NAME | VARCHAR | Customer name |
| PHONE | VARCHAR | Customer phone number |
| CUST_ID | VARCHAR | Customer identifier used for repeat-ticket matching |
| PLAN | VARCHAR | Customer subscription plan |

The proposed data types represent the intended warehouse types. Source values will be inspected and validated before conversion.

### 3.3 SLA Targets File

The SLA targets file contains the following columns:

| Source Column | Proposed Data Type | Description |
|---|---|---|
| ISSUE | VARCHAR | Issue category to which the SLA applies |
| HOME_HRS | DOUBLE | Resolution target in hours for HOME plans |
| BUSINESS_HRS | DOUBLE | Resolution target in hours for BUSINESS plans |

### 3.4 Data Privacy

- Customer names and phone numbers must not be included in analytical warehouse tables or dashboard outputs.
- Customer IDs may be retained in a controlled field for repeat-ticket matching.
- Customer IDs must not be exposed in dashboard visualizations or management reports.
- Original source files must remain immutable.
- Source-row traceability must use source file and row number, without unnecessarily copying personal information into audit tables.
- Source-row hashes, if generated, must be based on non-PII fields rather than customer names or phone numbers.

### 3.5 Source Timestamp Handling

- November 2025 through September 2026 timestamps are treated as IST.
- October 2026 timestamps are provided in UTC.
- October timestamps must be adjusted by adding 330 minutes to obtain IST.
- Both original and normalized timestamps must be preserved.
- The source timezone and applied adjustment must be recorded for traceability.
- Resolution calculations must use normalized timestamps.
- Warehouse timestamps will represent normalized IST values. The timezone and adjustment metadata will be retained separately.

## 4. Data Processing and Business Rules

### 4.1 General Processing Principles

- Original source files must remain unchanged.
- All source rows must be accounted for during ingestion.
- Every source row must have one traceable final disposition.
- Invalid records must not be silently deleted or corrected.
- Business exclusions must be distinguished from data-quality rejections.
- Normalization must preserve the original source values wherever required for audit purposes.
- Non-blocking data-quality conditions must not automatically prevent a record from being retained.

### 4.2 Issue Category Standardization

Issue descriptions will be normalized by trimming whitespace and converting text to uppercase.

A canonical issue-group mapping will be maintained to consolidate approved variations of the same issue.

Examples of proposed mappings:

| Source Issue | Canonical Issue Group |
|---|---|
| SLOW SPEED | SPEED_WIFI |
| LOW SPEED | SPEED_WIFI |
| SPEED ISSUE | SPEED_WIFI |
| WIFI ISSUE | SPEED_WIFI |
| LINK DOWN | CONNECTIVITY |
| INTERNET DOWN | CONNECTIVITY |
| NO INTERNET | CONNECTIVITY |
| NO CONNECTIVITY | CONNECTIVITY |
| FREQUENT DISCONNECTION | CONNECTIVITY |
| ONT FAULT | CONNECTIVITY |

Mappings must be maintained in a controlled mapping table or configuration.

Unmapped issue descriptions must remain identifiable for review. They must not be silently assigned to an unrelated category.

Unmapped issues will be retained with a data-quality flag and excluded from metrics that require an approved issue-category mapping.

### 4.3 Area Standardization

- Area names will be normalized by trimming whitespace and converting text to uppercase.
- The official area list and area codes supplied by the client will be used as the reference.
- The final area dimension must support official area codes and approved aliases.
- Kakkanad East and KKD must not be merged into Kakkanad without written client confirmation.
- Alwaye must not be merged into Aluva without written client confirmation.
- Missing area values will be represented as UNALLOCATED.
- The system must preserve the original source area for traceability.

The client has indicated that the official operating structure contains 22 areas, while the current source data contains fewer distinct area labels. Final mapping is pending receipt of the official list.

### 4.4 Plan Standardization

Proposed plan mappings:

| Source Plan | Standardized Plan |
|---|---|
| HOME | HOME |
| Home 100 | HOME |
| HOME 300 | HOME |
| BIZ | BUSINESS |
| Business | BUSINESS |
| Missing or blank | PLAN UNKNOWN |

The HOME and BUSINESS mappings are provisional until confirmed by the client.

Records with unknown plans must be retained. They must not be assigned an assumed SLA target or included in HOME/BUSINESS SLA calculations.

### 4.5 Ticket Eligibility and Business Exclusions

The following ticket categories are excluded from the specified operational performance measures:

| Issue Group | Treatment |
|---|---|
| INSTALLATION | Excluded from specified operational performance measures |
| BILLING | Excluded from specified operational performance measures |
| TEST | Excluded from specified operational performance measures |

These records must remain traceable in the source-row audit history. They will receive the BUSINESS_EXCLUDED disposition and will not be loaded into the analytical fact table used for operational measures.

Unmapped issue categories must be reported separately for review rather than silently discarded. They are not automatically treated as business exclusions.

### 4.6 Missing Customer ID

- Tickets with missing customer IDs must remain in the analytical dataset.
- They may contribute to ticket volume, backlog, and valid resolution-time measures.
- They must not be considered eligible for customer-based repeat-ticket matching.
- Missing customer IDs must be reported separately.
- Repeat-ticket rates must clearly identify the eligible population used as their denominator.

### 4.7 Duplicate Ticket ID Handling

The source data contains repeated ticket IDs.

- Repeated ticket IDs must not be silently deleted or overwritten.
- Every original source row must be traceable using its source file and source row number.
- Duplicate groups must be investigated for identical and conflicting records.
- The selected primary record, where one can be identified, must be documented.
- Records that cannot be reliably distinguished must remain flagged for review.
- Duplicate ticket IDs must be distinguished from cross-channel duplicate faults.

A source-row lineage mechanism will record each row's disposition and its relationship to the canonical ticket record.

For repeated ticket IDs:

- One selected source row may be loaded as the canonical record when the approved duplicate-resolution policy identifies it reliably.
- Other copies that are confirmed duplicates will receive the DUPLICATE_SUPPRESSED disposition.
- If conflicting records cannot be safely resolved, the affected records will be quarantined using the approved duplicate reason code.
- No conflicting copy will be silently selected as the canonical record.

### 4.8 Cross-Channel Duplicate Faults

Tickets representing the same customer's same fault, recorded through different channels within one hour, count as one ticket for the relevant operational analysis.

The original source records must remain traceable. The grouping decision must not destroy source-row history.

Cross-channel duplicate faults are distinct from repeated source ticket IDs. They will be tracked using a separate cross-channel grouping identifier.

The exact operational grouping and counting implementation remains subject to client confirmation.

### 4.9 Timestamp and Resolution Rules

- All analysis timestamps must be normalized to IST.
- The resolution clock operates continuously, 24 hours a day and 7 days a week.
- RESOLVED is the event that stops the resolution clock.
- CLOSED must not automatically be treated as the actual resolution event.
- Some tickets may be automatically closed approximately 48 hours after resolution.
- A proposed 48-hour adjustment may be used to estimate resolution time only when the documented system condition is satisfied.
- Estimated resolution timestamps must be distinguishable from actual resolution timestamps.
- The automatic-closure estimation rule remains provisional pending client confirmation.
- Records with closure timestamps earlier than creation timestamps must be set aside using the reason code CLOSED_BEFORE_CREATED. They must not be automatically corrected.
- A non-empty but unparsable closure timestamp will be retained as a data-quality condition when the creation timestamp and other mandatory fields are valid. Its resolution will be treated as unknown until reliable information is available.

### 4.10 Repeat Ticket Definition

A repeat ticket is identified using:

- The same customer ID.
- The same approved canonical repeat group.
- A subsequent ticket created within seven days of the earlier ticket's creation timestamp.

The seven-day window is measured from the earlier ticket's creation time, not its resolution time. The seven-day boundary is inclusive.

Tickets without customer IDs are excluded from repeat-ticket eligibility.

For reporting purposes, repeat_tickets represents the number of subsequent eligible tickets that meet the approved repeat-ticket definition. The first ticket in a repeat sequence is not counted as a repeat ticket.

Repeat-eligible ticket counts represent tickets in the reporting population that have a customer ID and an approved repeat-group mapping. Repeat-ticket rates must use the same reporting population and eligibility rules in both the numerator and denominator.

The first ticket in a repeat sequence is eligible for the denominator but is not counted in the repeat-ticket numerator.

The repeat-counting convention must be reviewed during technical approval.

### 4.11 Seasonal Reporting

June, July, and August 2026 represent a known monsoon-related increase in ticket volume due to cable cuts.

- All source records from this period must be retained.
- The increased volume must not be treated as a data-quality problem.
- The monsoon period should be clearly identified in seasonal and repeat-ticket reporting.

### 4.12 Technician Visit Estimates

The source files do not contain actual technician visit records.

Therefore:

- Actual visit counts must not be inferred directly from repeat-ticket counts.
- Any visit-related figures must be clearly labelled as estimates.
- The client's indicative visit assumptions are approximately 55% for general fault tickets and 85% for repeat tickets.
- Area comparisons must use the overall weighted repeat-ticket rate as the benchmark, not a simple average of area percentages.
- Estimated visit savings must state their assumptions and must not be presented as actual visits saved.

## 5. DuckDB Database Design

### 5.1 Design Principles

The CivicPulse analytical database will use a relational structure with fact and dimension tables.

- Fact tables store ticket-level or aggregated operational data.
- Dimension tables store descriptive information used for analysis.
- Source-row lineage ensures every ingested record can be traced.
- Rejected records and data-quality warnings are tracked separately.
- Customer names and phone numbers are not stored in the analytical warehouse.
- Primary and foreign key relationships are logical design constraints and will be validated by the ingestion process.
- Metric-specific eligibility will be stored or derived separately so that a ticket can be retained even when it is not eligible for a particular metric.

### 5.2 Table Inventory

| Table | Type | Purpose |
|---|---|---|
| fact_tickets | Fact | Stores accepted canonical ticket records |
| ticket_source_rows | Audit | Tracks every original source row and its disposition |
| dim_issue_categories | Dimension | Stores standardized issue categories |
| dim_areas | Dimension | Stores official service areas and approved mappings |
| dim_calendar | Dimension | Stores calendar attributes for time-based analysis |
| sla_targets | Reference | Stores resolution targets by issue category and plan |
| fact_daily_ticket_metrics | Aggregate Fact | Stores daily operational metrics and backlog snapshots |
| ingestion_run_log | Audit | Records ingestion execution and row counts |
| rejected_rows | Audit | Records rows set aside during validation |
| data_quality_flags | Quality | Records non-blocking data-quality conditions |

### 5.3 fact_tickets

**Purpose:** Stores all accepted canonical ticket records, including records with non-blocking data-quality conditions. Eligibility is determined separately for each analytical metric.

| Column | Data Type | Description |
|---|---|---|
| ticket_key | BIGINT | Primary key generated by the warehouse |
| ticket_id | VARCHAR | Original source ticket identifier |
| customer_id | VARCHAR | Customer identifier used for repeat-ticket matching |
| created_at_raw | VARCHAR | Original creation timestamp as received |
| created_at_ist | TIMESTAMP | Creation timestamp normalized to IST |
| closed_at_raw | VARCHAR | Original closure timestamp as received |
| closed_at_ist | TIMESTAMP | Closure timestamp normalized to IST, if valid |
| source_timezone | VARCHAR | Source timezone, such as IST or UTC |
| timestamp_adjustment_minutes | INTEGER | Applied timezone adjustment in minutes |
| resolved_at | TIMESTAMP | Actual or approved estimated resolution timestamp |
| resolved_at_method | VARCHAR | ACTUAL, ESTIMATED, or UNKNOWN |
| is_resolution_estimated | BOOLEAN | Indicates whether resolution time was estimated |
| resolution_estimation_rule | VARCHAR | Rule used when resolution time is estimated |
| issue_raw | VARCHAR | Original issue description |
| category_key | INTEGER | Reference to dim_issue_categories, if mapped |
| area_raw | VARCHAR | Original source area |
| area_key | INTEGER | Reference to dim_areas |
| state_raw | VARCHAR | Original ticket state |
| state_normalized | VARCHAR | Standardized ticket state |
| channel_raw | VARCHAR | Original ticket channel |
| channel_normalized | VARCHAR | Standardized ticket channel |
| plan_raw | VARCHAR | Original source plan |
| plan_normalized | VARCHAR | Standardized plan, including PLAN UNKNOWN |
| is_analysis_eligible | BOOLEAN | Indicates general eligibility for the specified operational performance measures |
| is_repeat_eligible | BOOLEAN | Indicates eligibility for repeat-ticket analysis |
| duplicate_group_id | VARCHAR | Identifier for an investigated repeated ticket-ID group, if applicable |
| cross_channel_group_id | VARCHAR | Identifier for tickets representing the same cross-channel operational fault, if applicable |
| ingestion_run_id | VARCHAR | Ingestion run that selected the canonical record |

**Grain:** One accepted canonical ticket record per selected operational ticket.

Records may carry non-blocking quality flags and may be ineligible for specific metrics. Business-excluded records and unresolved conflicting duplicate records are not loaded into this table.

Metric-specific eligibility, including SLA eligibility, must be evaluated separately rather than inferred solely from is_analysis_eligible.

### 5.4 ticket_source_rows

**Purpose:** Maintains traceability for every original row received from the monthly source files.

| Column | Data Type | Description |
|---|---|---|
| source_row_key | BIGINT | Primary key for the source row |
| ingestion_run_id | VARCHAR | Reference to the ingestion run |
| source_file | VARCHAR | Original CSV filename |
| source_row_number | BIGINT | Row number within the source file |
| ticket_id | VARCHAR | Source ticket identifier, if available |
| source_row_hash | VARCHAR | Hash of selected non-PII source fields used to identify identical row contents |
| disposition | VARCHAR | CANONICAL_LOADED, DUPLICATE_SUPPRESSED, QUARANTINED, or BUSINESS_EXCLUDED |
| ticket_key | BIGINT | Selected canonical ticket key, if applicable |
| duplicate_group_id | VARCHAR | Identifier for a repeated ticket-ID group, if applicable |
| cross_channel_group_id | VARCHAR | Identifier for a cross-channel fault group, if applicable |
| is_primary_record | BOOLEAN | Indicates the selected primary source row, where applicable |
| reason_code | VARCHAR | Reason for suppression, quarantine, or business exclusion, if applicable |
| recorded_at | TIMESTAMP | Time the source-row decision was recorded |

**Grain:** One record for every original source row.

Each source row must receive exactly one final disposition. The table supports row reconciliation and duplicate investigation without copying customer names or phone numbers into the audit trail.

### 5.5 dim_issue_categories

**Purpose:** Stores canonical issue categories and their analytical eligibility.

| Column | Data Type | Description |
|---|---|---|
| category_key | INTEGER | Primary key |
| canonical_issue_group | VARCHAR | Standardized issue group |
| source_issue_aliases | VARCHAR[] | Approved source descriptions mapped to this group |
| repeat_group | VARCHAR | Group used for repeat-ticket matching |
| is_analysis_eligible | BOOLEAN | Indicates eligibility for specified operational measures |
| category_description | VARCHAR | Description of the category |
| mapping_status | VARCHAR | APPROVED or PENDING |

Unmapped issue descriptions must remain identifiable and must not be assigned to an unrelated category.

### 5.6 dim_areas

**Purpose:** Stores the official service-area structure and approved source-area mappings.

| Column | Data Type | Description |
|---|---|---|
| area_key | INTEGER | Primary key |
| area_code | VARCHAR | Official client-provided area code |
| area_name | VARCHAR | Official area name |
| approved_aliases | VARCHAR[] | Approved alternative source labels |
| mapping_status | VARCHAR | APPROVED or PENDING |
| is_unallocated | BOOLEAN | Indicates the Unallocated area |
| effective_from | DATE | Date the mapping becomes effective |
| effective_to | DATE | Date the mapping ceases to be effective, if applicable |

The dimension must support the client's official 22-area structure. Unconfirmed mappings must remain pending.

### 5.7 dim_calendar

**Purpose:** Provides calendar attributes for daily, monthly, and seasonal analysis.

| Column | Data Type | Description |
|---|---|---|
| calendar_date | DATE | Primary key |
| year | INTEGER | Calendar year |
| quarter | INTEGER | Calendar quarter |
| month | INTEGER | Month number |
| month_name | VARCHAR | Month name |
| day | INTEGER | Day of month |
| day_of_week | VARCHAR | Day name |
| is_weekend | BOOLEAN | Indicates a weekend |
| is_monsoon_period | BOOLEAN | Indicates the June–August reporting period |

### 5.8 sla_targets

**Purpose:** Stores the agreed SLA resolution targets by canonical issue category and standardized plan.

| Column | Data Type | Description |
|---|---|---|
| sla_target_key | INTEGER | Primary key |
| category_key | INTEGER | Reference to dim_issue_categories |
| plan_type | VARCHAR | HOME or BUSINESS |
| target_hours | DOUBLE | Resolution target in hours |
| effective_from | DATE | Start date of target validity |
| effective_to | DATE | End date of target validity, if applicable |
| source_file | VARCHAR | Source SLA reference filename |

Records with PLAN UNKNOWN must not be assigned an assumed target.

### 5.9 fact_daily_ticket_metrics

**Purpose:** Stores daily aggregated ticket metrics and end-of-day backlog snapshots for dashboard reporting.

**Grain:** One record per calendar date, area, issue category, and standardized plan.

| Column | Data Type | Description |
|---|---|---|
| metric_date | DATE | Reporting date |
| area_key | INTEGER | Reference to dim_areas |
| category_key | INTEGER | Reference to dim_issue_categories |
| plan_type | VARCHAR | Standardized plan |
| tickets_created | INTEGER | Number of tickets created on the reporting date |
| tickets_resolved | INTEGER | Number of tickets resolved on the reporting date |
| repeat_tickets | INTEGER | Number of subsequent eligible tickets meeting the repeat definition |
| repeat_eligible_tickets | INTEGER | Number of tickets eligible for repeat analysis in the applicable reporting population |
| open_backlog | INTEGER | Number of unresolved tickets at the end of the reporting date |
| sla_eligible_tickets | INTEGER | Tickets eligible for SLA measurement |
| sla_breached_tickets | INTEGER | Eligible tickets that breached the applicable SLA |

The table will be derived from accepted canonical ticket records and approved reference data.

**Aggregation rules:**

- Tickets created are grouped by normalized creation date.
- Tickets resolved are grouped by actual or approved estimated resolution date, as appropriate for the relevant metric.
- Repeat tickets are counted using the approved customer ID, repeat group, and seven-day creation-time window.
- Repeat-eligible ticket counts must represent tickets with a customer ID and an approved repeat-group mapping in the same reporting population used for the repeat-ticket numerator.
- The first ticket in a repeat sequence is included in the eligible denominator but is not counted in the repeat-ticket numerator.
- Backlog is calculated as an end-of-day snapshot, not as a count of tickets created on that day.
- Backlog includes tickets created on or before the reporting date that do not have an actual or approved estimated resolution timestamp on or before the end of that reporting date.
- Tickets with unknown resolution timestamps remain in backlog until reliable resolution information becomes available.
- All date-based calculations use normalized IST timestamps.
- SLA metrics include only tickets meeting the approved SLA eligibility requirements.

The aggregation process must account for dates on which backlog exists even when no new tickets are created.

### 5.10 ingestion_run_log

**Purpose:** Records each ingestion attempt and supports monitoring and reconciliation.

| Column | Data Type | Description |
|---|---|---|
| ingestion_run_id | VARCHAR | Primary key for the ingestion run |
| source_file | VARCHAR | Source filename |
| reporting_month | DATE | Month represented by the source file |
| source_timezone | VARCHAR | Timezone of the source timestamps |
| timestamp_adjustment_minutes | INTEGER | Applied timezone adjustment |
| run_started_at | TIMESTAMP | Ingestion start time |
| run_completed_at | TIMESTAMP | Ingestion completion time |
| rows_read | BIGINT | Total source rows read |
| rows_canonical_loaded | BIGINT | Rows selected and loaded as canonical tickets |
| rows_duplicate_suppressed | BIGINT | Duplicate source copies not loaded as separate tickets |
| rows_quarantined | BIGINT | Rows set aside due to validation failures |
| rows_business_excluded | BIGINT | Rows excluded from specified operational measures |
| run_status | VARCHAR | SUCCESS or FAILED |
| error_message | VARCHAR | Error details, if applicable |

A run must not be marked successful unless all source rows have a recorded disposition and row reconciliation passes.

### 5.11 rejected_rows

**Purpose:** Stores validation failures for investigation and audit.

| Column | Data Type | Description |
|---|---|---|
| rejection_id | BIGINT | Primary key |
| source_row_key | BIGINT | Reference to ticket_source_rows |
| ingestion_run_id | VARCHAR | Reference to ingestion_run_log |
| reason_code | VARCHAR | Validation reason code |
| reason_detail | VARCHAR | Additional explanation |
| rejected_at | TIMESTAMP | Time the rejection was recorded |

The original source row remains available in the immutable source file. The rejection table stores the audit reference and reason rather than unnecessary customer information.

Only rows with the QUARANTINED disposition are recorded as validation rejections.

### 5.12 data_quality_flags

**Purpose:** Records non-blocking data-quality conditions on records that are retained.

| Column | Data Type | Description |
|---|---|---|
| flag_id | BIGINT | Primary key |
| ticket_key | BIGINT | Reference to fact_tickets, if retained |
| source_row_key | BIGINT | Reference to ticket_source_rows |
| flag_code | VARCHAR | Data-quality condition identifier |
| severity | VARCHAR | INFO, WARNING, or REVIEW |
| flag_description | VARCHAR | Explanation of the condition |
| created_at | TIMESTAMP | Time the flag was recorded |

Examples include missing customer ID, unknown plan, unallocated area, unmapped issue, invalid closure timestamp, and estimated or unknown resolution timestamps.

### 5.13 Row Reconciliation

Every source row must have exactly one final disposition.

The ingestion process must satisfy:

**Rows Read = Rows Canonical Loaded + Rows Duplicate Suppressed + Rows Quarantined + Rows Business Excluded**

The source-row lineage table must provide the evidence needed to verify this reconciliation.

Rows with non-blocking data-quality flags remain part of the canonical loaded count.

The ingestion process must verify this equation before marking a run as successful.

## 6. Row Validation and Reason Codes

### 6.1 Validation Outcomes

Every source row must receive exactly one primary disposition:

| Disposition | Description |
|---|---|
| CANONICAL_LOADED | Selected source row accepted and loaded as a canonical ticket record |
| DUPLICATE_SUPPRESSED | Confirmed duplicate source copy not loaded as a separate canonical ticket |
| QUARANTINED | Record set aside because it fails a mandatory data validation check or belongs to an unresolved conflicting duplicate group |
| BUSINESS_EXCLUDED | Valid ticket excluded from the specified operational measures under an approved business rule |

A canonical loaded record may also have one or more non-blocking data-quality flags.

Business-excluded records remain traceable in source-row lineage but are not loaded into the analytical fact table used for operational measures.

The priority of disposition checks must be documented so that a row is not counted in multiple disposition categories.

### 6.2 Quarantine Reason Codes

| Reason Code | Meaning |
|---|---|
| MISSING_TICKET_ID | Ticket identifier is missing or blank. |
| MISSING_OR_INVALID_CREATED_DATE | Creation timestamp is missing or cannot be parsed using approved timestamp formats. |
| MISSING_ISSUE | Issue description is missing or blank. |
| MISSING_STATE | Ticket state is missing or blank. |
| CLOSED_BEFORE_CREATED | The valid closure timestamp is earlier than the creation timestamp. |
| DUPLICATE_TICKET_ID | A repeated ticket ID has been set aside because its canonical record cannot be safely determined under the approved duplicate-resolution policy. |

Duplicate handling must be group-aware. The code DUPLICATE_TICKET_ID must not automatically cause every repeated row to be rejected. The selected primary record and the disposition of other copies must be recorded in source-row lineage.

A non-empty but unparsable closure timestamp is treated as a non-blocking data-quality condition and flagged as INVALID_CLOSED_DATE and RESOLUTION_UNKNOWN, provided the other mandatory validation requirements are satisfied.

### 6.3 Business Exclusion and Duplicate Suppression Reason Codes

**Business exclusion reason codes**

| Reason Code | Meaning |
|---|---|
| TEST_TICKET | Ticket belongs to a test category and is excluded from operational analysis. |
| BILLING_TICKET | Ticket belongs to a billing category and is excluded from the specified operational performance measures. |
| INSTALLATION_TICKET | Ticket belongs to an installation category and is excluded from the specified operational performance measures. |

**Duplicate suppression reason codes**

| Reason Code | Meaning |
|---|---|
| DUPLICATE_COPY_SUPPRESSED | Source row was confirmed as a duplicate copy of the selected canonical record and was not loaded separately. |

Business exclusions must remain traceable and must not be counted as validation failures.

DUPLICATE_COPY_SUPPRESSED applies only to source rows with the DUPLICATE_SUPPRESSED disposition. It must not be used for unresolved conflicting records that are quarantined.

### 6.4 Non-Blocking Data Quality Flags

| Flag Code | Meaning |
|---|---|
| MISSING_CUSTOMER_ID | Customer identifier is unavailable, so customer-based repeat matching cannot be performed. |
| PLAN_UNKNOWN | Plan is missing or cannot be mapped to an approved HOME or BUSINESS plan. |
| AREA_UNALLOCATED | Source area is missing or cannot be assigned to an approved area mapping. |
| UNMAPPED_ISSUE | Source issue description does not have an approved canonical issue mapping. |
| INVALID_CLOSED_DATE | A non-empty closure timestamp cannot be parsed using approved timestamp formats. |
| RESOLUTION_ESTIMATED | Resolution timestamp was estimated rather than obtained from an actual RESOLVED event. |
| DUPLICATE_REVIEW_REQUIRED | Duplicate ticket records require further investigation before a canonical record can be selected. |
| RESOLUTION_UNKNOWN | No reliable actual or approved estimated resolution timestamp is available. |

These flags do not automatically remove a ticket from the analytical warehouse. Their impact depends on the metric being calculated.

### 6.5 Validation Priority

The ingestion process will apply validation in the following conceptual order:

1. Check mandatory ticket identity and creation fields.
2. Check mandatory issue and state fields.
3. Validate creation timestamp formats.
4. Validate any non-empty closure timestamp and record a non-blocking flag if it cannot be parsed.
5. Check for valid closure timestamps earlier than creation timestamps.
6. Investigate repeated ticket IDs and determine their approved disposition.
7. Apply business exclusions for TEST, BILLING, and INSTALLATION categories.
8. Normalize issue, area, and plan values.
9. Apply non-blocking data-quality flags.
10. Load accepted canonical records into the analytical warehouse.

The implementation must ensure that a row receives only one primary disposition, while allowing multiple non-blocking quality flags where appropriate.

### 6.6 Row Accounting

For each ingestion run:

**Rows Read = Rows Canonical Loaded + Rows Duplicate Suppressed + Rows Quarantined + Rows Business Excluded**

The ingestion process must verify this equation before marking a run as successful.

Every row must also be traceable to its source filename and source row number.

### 6.7 Reason Code Governance

- Reason codes must use uppercase snake case.
- Each reason code must have one consistent meaning.
- New codes must be documented before being introduced into the pipeline.
- A change to a validation rule must not silently change the meaning of an existing code.
- Reason codes and their descriptions must be available for audit and reporting.
- Disposition values and reason codes must be maintained separately: a disposition describes the row outcome, while a reason code explains why that outcome was assigned.

## 7. Open Decisions and Client Confirmations

The following items require confirmation or additional information before the relevant processing rules are treated as final.

| No. | Topic | Current Understanding | Pending Action |
|---|---|---|---|
| 1 | Official area mapping | Client has 22 official area teams; current source data contains fewer labels. | Obtain the official area names, codes, and approved aliases. |
| 2 | Area aliases | Kakkanad East and KKD must remain separate from Kakkanad. Alwaye must remain separate from Aluva. | Obtain written confirmation before merging any labels. |
| 3 | Resolution estimation | RESOLVED stops the resolution clock. Some CLOSED timestamps may occur approximately 48 hours later. | Obtain confirmation of the exact automatic-closure rule from the client. |
| 4 | Duplicate ticket IDs | Repeated IDs must be investigated, with source-row lineage and a recorded primary-record decision. | Finalize the selection policy for identical and conflicting copies. |
| 5 | Plan mappings | HOME variants are proposed to map to HOME; BIZ and Business are proposed to map to BUSINESS. | Obtain confirmation from the client. |
| 6 | Issue mappings | Source descriptions require canonical issue groups. | Validate and approve the complete issue mapping with the client. |
| 7 | SLA targets | HOME and BUSINESS targets are available in the SLA targets source file. | Confirm category mappings and effective target definitions. |
| 8 | Cross-channel duplicates | Same customer and same fault within one hour count as one ticket. | Confirm the operational grouping and counting implementation. |
| 9 | Repeat-ticket counting | Subsequent eligible tickets within the seven-day window are proposed to count as repeat tickets. | Confirm the counting convention with the mentor/client. |
| 10 | Invalid closure timestamps | Unparsable closure timestamps are proposed to be retained with resolution marked unknown. | Confirm this treatment with the mentor/client. |
| 11 | Actual resolution timestamp | Source files contain CREATED, CLOSED, and STATE, but no explicitly documented RESOLVED timestamp column. | Confirm whether a separate event timestamp or source is available for identifying the actual resolution time. |

### 7.1 Confirmed Business Rules

The following requirements have been clarified by the client:

- October 2026 timestamps are UTC and require a 5 hours and 30 minutes adjustment to IST.
- November 2025 through September 2026 timestamps are IST.
- June–August 2026 ticket volume increased due to genuine monsoon-related cable cuts.
- Tickets with missing customer IDs remain available for non-customer-based analysis but are ineligible for repeat matching.
- Tickets with unknown plans remain in the dataset and are excluded from HOME/BUSINESS SLA calculations.
- Missing area values are represented as UNALLOCATED.
- TEST, BILLING, and INSTALLATION tickets are excluded from the specified operational performance measures.
- Ticket rows with closure timestamps earlier than creation timestamps must be set aside, not automatically corrected.
- The repeat-ticket window is measured from the earlier ticket's creation timestamp.
- Actual technician visit counts are not available in the source data. Visit-related comparisons must be presented as estimates.

### 7.2 Approval Requirements

The design document is ready for technical review when:

1. All proposed DuckDB tables and their columns are documented.
2. All row-check reason codes have names and descriptions.
3. Business exclusions, duplicate suppression, and non-blocking quality flags are distinguished from quarantined records.
4. Source-row traceability and row reconciliation are defined.
5. Confirmed requirements and pending client decisions are clearly identified.
6. Metric-specific eligibility and aggregation rules are documented.

**Document approval:**

| Field | Status |
|---|---|
| Prepared by | Development Team |
| Technical review | Pending |
| Mentor approval | Pending |
| Client confirmation of open decisions | Pending |
| Final approval date | Pending |

## 8. Additional Technical Design Clarifications

### 8.1 Canonical Ticket Records

The fact_tickets table stores all accepted canonical ticket records, including records with non-blocking data-quality conditions.

A record does not need to be eligible for every analytical metric to be retained in the warehouse.

Metric-specific eligibility must be evaluated separately.

Business-excluded records and unresolved conflicting duplicate records are not loaded into the analytical fact table. Their original source rows remain traceable through ticket_source_rows.

### 8.2 Source-Row Disposition

Every original source row must receive exactly one disposition:

| Disposition | Meaning |
|---|---|
| CANONICAL_LOADED | Selected source row loaded as a canonical ticket |
| DUPLICATE_SUPPRESSED | Confirmed duplicate source copy not loaded as a separate ticket |
| QUARANTINED | Invalid or unresolved conflicting row set aside |
| BUSINESS_EXCLUDED | Valid ticket excluded from specified operational measures |

For reconciliation:

**Rows Read = Canonical Loaded + Duplicate Suppressed + Quarantined + Business Excluded**

Duplicate suppression decisions must be recorded in ticket_source_rows with the reason code DUPLICATE_COPY_SUPPRESSED.

### 8.3 Daily Backlog Calculation

Daily backlog represents tickets that remain unresolved at the end of the reporting date.

A ticket contributes to backlog when:

- Its normalized creation timestamp is on or before the reporting date's end.
- It has no actual or approved estimated resolution timestamp on or before the reporting date's end.

Tickets with unknown resolution timestamps remain in backlog until reliable resolution information becomes available.

The backlog calculation uses the continuous 24/7 resolution clock and normalized IST timestamps.

Backlog is an end-of-day snapshot and must not be interpreted as the number of tickets created on that date.

### 8.4 SLA Eligibility and Overdue Tickets

A ticket is eligible for HOME or BUSINESS SLA measurement only when:

- Its issue category has an approved mapping.
- Its plan is mapped to HOME or BUSINESS.
- An applicable approved SLA target exists.
- It is not excluded from the applicable operational performance measures.

SLA evaluation must distinguish between resolved and unresolved tickets:

- **Resolved tickets:** Use the actual or approved estimated resolution timestamp to determine whether the applicable SLA target was breached.
- **Unresolved tickets:** Evaluate elapsed time from the normalized creation timestamp up to the reporting cutoff. If elapsed time exceeds the applicable SLA target, the ticket must be counted as overdue at that cutoff.
- Tickets with unknown plans, unmapped issue categories, or no applicable approved SLA target must not be assigned an assumed SLA target.
- Estimated resolution timestamps must remain identifiable so that reports can distinguish actual from estimated SLA outcomes.

The reporting cutoff and treatment of estimated resolution timestamps must be applied consistently across SLA calculations.

### 8.5 Repeat-Ticket Eligibility

A ticket is eligible for customer-based repeat analysis only when:

- Customer ID is present.
- Its issue category has an approved repeat-group mapping.
- It is not excluded from the applicable operational analysis.

Repeat matching uses the same customer ID and same approved repeat group, with the seven-day window measured from the earlier ticket's creation timestamp.

The proposed reporting convention counts subsequent eligible tickets as repeat tickets, not the first ticket in a repeat sequence.

The repeat-ticket numerator and denominator must use the same reporting population and eligibility rules. The first ticket in a repeat sequence remains eligible for the denominator but is not counted in the repeat-ticket numerator.

This convention remains subject to technical review and approval.