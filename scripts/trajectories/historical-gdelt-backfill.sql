-- BigQuery Standard SQL. Discovery query; not executed in this research pass.
-- Bind @start_date and @end_date as DATEs, inclusive/exclusive respectively.
-- Dry-run and set maximum_bytes_billed in the client before execution.
-- Table documentation: https://blog.gdeltproject.org/announcing-partitioned-gdelt-bigquery-tables/
-- Deliberately broad: French-location context OR named political actors.
-- Do not restrict to French publishers: international coverage is useful too.
SELECT
  GKGRECORDID AS source_record_id,
  DATE AS gdelt_processing_timestamp,
  SourceCommonName AS source_domain,
  DocumentIdentifier AS article_url,
  REGEXP_EXTRACT(Extras, r'<PAGE_TITLE>(.*?)</PAGE_TITLE>') AS title_html_escaped,
  Persons AS persons,
  Organizations AS organizations,
  Themes AS themes,
  Locations AS locations,
  TranslationInfo AS translation_info
FROM `gdelt-bq.gdeltv2.gkg_partitioned`
WHERE _PARTITIONTIME >= TIMESTAMP(@start_date)
  AND _PARTITIONTIME < TIMESTAMP(@end_date)
  AND SourceCollectionIdentifier = 1
  AND STARTS_WITH(DocumentIdentifier, 'http')
  AND (
    REGEXP_CONTAINS(LOWER(COALESCE(Locations, '')), r'(^|;)\d+#[^#]*#fr#')
    OR REGEXP_CONTAINS(
      LOWER(CONCAT(COALESCE(Persons, ''), ';', COALESCE(Organizations, ''))),
      r'\b(macron|hollande|sarkozy|fillon|m[eé]lenchon|le pen|bayrou|hamon|p[eé]cresse|zemmour|jadot|taubira|bardella|attal|dupont-aignan)\b'
    )
  );
-- Preserve every GKG source record initially, including repeated URLs. Compute
-- URL-level deduplication separately; occurrences can span many URLs and one URL
-- can describe multiple occurrences. Decode title HTML entities after export.
-- Titles are generally unavailable before September 2019; GKG has no full text.
-- GKG processing time must never be treated as event occurrence time.
