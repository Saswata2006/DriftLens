import { z } from "zod";

export const overallMonitoringStatusSchema = z.enum([
  "invalid_input",
  "critical",
  "action_required",
  "warning",
  "limited_visibility",
  "insufficient_data",
  "healthy",
]);
export type OverallMonitoringStatus = z.infer<typeof overallMonitoringStatusSchema>;

export const alertSeveritySchema = z.enum(["info", "warning", "high", "critical"]);
export type AlertSeverity = z.infer<typeof alertSeveritySchema>;

export const alertTypeSchema = z.enum([
  "data_quality",
  "input_drift",
  "model_output_drift",
  "model_performance",
  "calibration",
  "slice_performance",
  "monitoring_availability",
]);
export type AlertType = z.infer<typeof alertTypeSchema>;

export const driftStatusSchema = z.enum([
  "stable",
  "moderate_drift",
  "significant_drift",
  "insufficient_data",
  "unavailable",
]);
export type DriftStatus = z.infer<typeof driftStatusSchema>;

export const driftSeveritySchema = z.enum(["none", "low", "moderate", "high", "unknown"]);
export type DriftSeverity = z.infer<typeof driftSeveritySchema>;

export const sliceSupportStatusSchema = z.enum([
  "supported",
  "insufficient_reference_support",
  "insufficient_current_support",
  "insufficient_ground_truth",
  "insufficient_class_support",
  "invalid_input",
]);
export type SliceSupportStatus = z.infer<typeof sliceSupportStatusSchema>;

export const sliceRankingCriterionSchema = z.enum([
  "lowest_accuracy",
  "lowest_f1",
  "largest_accuracy_drop",
  "largest_f1_drop",
  "largest_overall_accuracy_gap",
  "largest_complement_accuracy_gap",
  "highest_hc_error_rate",
  "highest_error_contribution",
]);
export type SliceRankingCriterion = z.infer<typeof sliceRankingCriterionSchema>;

export const healthResponseSchema = z.object({
  status: z.string(),
});
export type HealthResponse = z.infer<typeof healthResponseSchema>;

export const readinessResponseSchema = z.object({
  status: z.string(),
});
export type ReadinessResponse = z.infer<typeof readinessResponseSchema>;

export const operationalMetricsSchema = z.object({
  active_monitoring_runs: z.number().int().nonnegative(),
  max_concurrent_runs: z.number().int().positive(),
  database_ready: z.boolean(),
});
export type OperationalMetrics = z.infer<typeof operationalMetricsSchema>;

export const apiErrorEnvelopeSchema = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    details: z.unknown().optional(),
  }),
});
export type ApiErrorEnvelope = z.infer<typeof apiErrorEnvelopeSchema>;

export const dataContractSchema = z.object({
  task_type: z.literal("binary_classification").default("binary_classification"),
  monitoring_mode: z.enum(["features_only", "features_and_predictions", "full"]),
  record_id_column: z.string().nullable().optional(),
  numerical_features: z.array(z.string()),
  categorical_features: z.array(z.string()),
  probability_column: z.string().nullable().optional(),
  prediction_column: z.string().nullable().optional(),
  ground_truth_column: z.string().nullable().optional(),
  timestamp_column: z.string().nullable().optional(),
  positive_label: z.union([z.number(), z.string()]).default(1),
  negative_label: z.union([z.number(), z.string()]).default(0),
});
export type DataContract = z.infer<typeof dataContractSchema>;

export const modelCreateRequestSchema = z.object({
  model_id: z.string().min(1).max(64).optional(),
  name: z.string().min(1).max(128),
  description: z.string().max(1024).nullable().optional(),
  task_type: z.literal("binary_classification").default("binary_classification"),
  metadata: z.record(z.string(), z.unknown()).default({}),
});
export type ModelCreateRequest = z.infer<typeof modelCreateRequestSchema>;

export const modelResponseSchema = z.object({
  model_id: z.string(),
  name: z.string(),
  description: z.string().nullable(),
  task_type: z.string(),
  created_at: z.string(),
  metadata: z.record(z.string(), z.unknown()),
});
export type ModelResponse = z.infer<typeof modelResponseSchema>;

export const modelListResponseSchema = z.object({
  items: z.array(modelResponseSchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
});
export type ModelListResponse = z.infer<typeof modelListResponseSchema>;

export const modelVersionCreateRequestSchema = z.object({
  version_id: z.string().min(1).max(64).optional(),
  version: z.string().min(1).max(64),
  data_contract: dataContractSchema,
  metadata: z.record(z.string(), z.unknown()).default({}),
});
export type ModelVersionCreateRequest = z.infer<typeof modelVersionCreateRequestSchema>;

export const modelVersionResponseSchema = z.object({
  version_id: z.string(),
  model_id: z.string(),
  version: z.string(),
  data_contract: dataContractSchema,
  created_at: z.string(),
  metadata: z.record(z.string(), z.unknown()),
});
export type ModelVersionResponse = z.infer<typeof modelVersionResponseSchema>;

export const modelDetailResponseSchema = modelResponseSchema.extend({
  versions: z.array(modelVersionResponseSchema).default([]),
});
export type ModelDetailResponse = z.infer<typeof modelDetailResponseSchema>;

export const monitoringRunSummarySchema = z.object({
  run_id: z.string(),
  model_id: z.string(),
  version_id: z.string(),
  created_at: z.string(),
  execution_status: z.string(),
  overall_status: overallMonitoringStatusSchema,
  reference_row_count: z.number().int(),
  current_row_count: z.number().int(),
  reference_fingerprint: z.string(),
  current_fingerprint: z.string(),
  schema_version: z.string(),
  duration_ms: z.number(),
  error_message: z.string().nullable().optional(),
});
export type MonitoringRunSummary = z.infer<typeof monitoringRunSummarySchema>;

export const monitoringRunListResponseSchema = z.object({
  items: z.array(monitoringRunSummarySchema),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
});
export type MonitoringRunListResponse = z.infer<typeof monitoringRunListResponseSchema>;

export const featureDriftResultSchema = z.object({
  feature_name: z.string(),
  feature_type: z.enum(["numerical", "categorical"]),
  reference_count: z.number().int(),
  current_count: z.number().int(),
  reference_missing_count: z.number().int(),
  current_missing_count: z.number().int(),
  reference_excluded_count: z.number().int(),
  current_excluded_count: z.number().int(),
  metrics: z.record(z.string(), z.unknown()).default({}),
  primary_test_name: z.string().nullable().optional(),
  raw_p_value: z.number().nullable().optional(),
  adjusted_p_value: z.number().nullable().optional(),
  raw_statistically_significant: z.boolean().nullable().optional(),
  is_statistically_significant: z.boolean().nullable().optional(),
  is_practically_significant: z.boolean().default(false),
  status: driftStatusSchema,
  severity: driftSeveritySchema,
  drift_detected: z.boolean(),
  reasons: z.array(z.string()).default([]),
  warnings: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
});
export type FeatureDriftResult = z.infer<typeof featureDriftResultSchema>;

export const datasetDriftReportSchema = z.object({
  total_features: z.number().int(),
  evaluated_features: z.number().int(),
  drifted_features: z.number().int(),
  stable_features: z.number().int().optional(),
  moderate_drift_count: z.number().int().optional(),
  significant_drift_count: z.number().int().optional(),
  insufficient_data_count: z.number().int().optional(),
  unavailable_features: z.number().int().optional(),
  drift_share: z.number(),
  evaluation_coverage: z.number(),
  dataset_status: driftStatusSchema.or(z.string()),
  reference_quality_valid: z.boolean().optional(),
  current_quality_valid: z.boolean().optional(),
  quality_blocking_errors: z.array(z.string()).default([]),
  quality_warnings: z.array(z.string()).default([]),
  feature_results: z.array(featureDriftResultSchema).default([]),
  config: z.record(z.string(), z.unknown()).optional(),
});
export type DatasetDriftReport = z.infer<typeof datasetDriftReportSchema>;

export const outputDistributionSummarySchema = z.object({
  count: z.number().int(),
  missing_count: z.number().int(),
  mean: z.number().nullable().optional(),
  std: z.number().nullable().optional(),
  min: z.number().nullable().optional(),
  q10: z.number().nullable().optional(),
  q25: z.number().nullable().optional(),
  median: z.number().nullable().optional(),
  q75: z.number().nullable().optional(),
  q90: z.number().nullable().optional(),
  max: z.number().nullable().optional(),
  high_confidence_frequency: z.number().nullable().optional(),
  low_confidence_frequency: z.number().nullable().optional(),
});
export type OutputDistributionSummary = z.infer<typeof outputDistributionSummarySchema>;

export const predictionDriftResultSchema = z.object({
  status: z.string(),
  reference_count: z.number().int().default(0),
  current_count: z.number().int().default(0),
  reference_positive_rate: z.number().nullable().optional(),
  current_positive_rate: z.number().nullable().optional(),
  positive_rate_diff: z.number().nullable().optional(),
  psi: z.number().nullable().optional(),
  jensen_shannon_distance: z.number().nullable().optional(),
  chi2_statistic: z.number().nullable().optional(),
  raw_p_value: z.number().nullable().optional(),
  adjusted_p_value: z.number().nullable().optional(),
  drift_detected: z.boolean().default(false),
  warnings: z.array(z.string()).default([]),
});
export type PredictionDriftResult = z.infer<typeof predictionDriftResultSchema>;

export const continuousOutputDriftResultSchema = z.object({
  output_name: z.enum(["probability", "confidence"]),
  status: z.string(),
  reference_count: z.number().int().default(0),
  current_count: z.number().int().default(0),
  ks_statistic: z.number().nullable().optional(),
  raw_p_value: z.number().nullable().optional(),
  adjusted_p_value: z.number().nullable().optional(),
  psi: z.number().nullable().optional(),
  wasserstein_distance: z.number().nullable().optional(),
  jensen_shannon_distance: z.number().nullable().optional(),
  drift_detected: z.boolean().default(false),
  reference_summary: outputDistributionSummarySchema.nullable().optional(),
  current_summary: outputDistributionSummarySchema.nullable().optional(),
  warnings: z.array(z.string()).default([]),
});
export type ContinuousOutputDriftResult = z.infer<typeof continuousOutputDriftResultSchema>;

export const confusionMatrixResultSchema = z.object({
  labels: z.array(z.union([z.number(), z.string()])),
  eligible_count: z.number().int(),
  tn: z.number().int(),
  fp: z.number().int(),
  fn: z.number().int(),
  tp: z.number().int(),
  raw_matrix: z.array(z.array(z.number().int())),
  normalized_matrix: z.array(z.array(z.number().nullable())),
});
export type ConfusionMatrixResult = z.infer<typeof confusionMatrixResultSchema>;

export const metricComparisonSchema = z.object({
  metric_name: z.string(),
  reference_value: z.number().nullable().optional(),
  current_value: z.number().nullable().optional(),
  absolute_change: z.number().nullable().optional(),
  relative_change: z.number().nullable().optional(),
  expected_direction: z.enum(["higher_is_better", "lower_is_better"]),
  degradation_status: z.enum(["improved", "stable", "degraded", "unavailable"]),
  tolerance: z.number(),
  limitations: z.array(z.string()).default([]),
});
export type MetricComparison = z.infer<typeof metricComparisonSchema>;

export const performanceComparisonSummarySchema = z.object({
  status: z.string(),
  reference_eligible_count: z.number().int().optional(),
  current_eligible_count: z.number().int().optional(),
  reference_coverage_pct: z.number().optional(),
  current_coverage_pct: z.number().optional(),
  comparability_warnings: z.array(z.string()).default([]),
  comparisons: z.array(metricComparisonSchema).default([]),
});
export type PerformanceComparisonSummary = z.infer<typeof performanceComparisonSummarySchema>;

export const performanceMetricsSchema = z.object({
  status: z.string(),
  total_count: z.number().int(),
  eligible_count: z.number().int(),
  label_coverage_pct: z.number(),
  accuracy: z.number().nullable().optional(),
  balanced_accuracy: z.number().nullable().optional(),
  precision: z.number().nullable().optional(),
  recall: z.number().nullable().optional(),
  specificity: z.number().nullable().optional(),
  f1_score: z.number().nullable().optional(),
  mcc: z.number().nullable().optional(),
  roc_auc: z.number().nullable().optional(),
  average_precision: z.number().nullable().optional(),
  brier_score: z.number().nullable().optional(),
  log_loss: z.number().nullable().optional(),
  unavailable_reasons: z.record(z.string(), z.string()).default({}),
  warnings: z.array(z.string()).default([]),
});
export type PerformanceMetricsResult = z.infer<typeof performanceMetricsSchema>;

export const calibrationBinSchema = z.object({
  bin_index: z.number().int(),
  lower_bound: z.number(),
  upper_bound: z.number(),
  count: z.number().int(),
  mean_predicted_probability: z.number().nullable().optional(),
  observed_positive_frequency: z.number().nullable().optional(),
  absolute_gap: z.number().nullable().optional(),
});
export type CalibrationBin = z.infer<typeof calibrationBinSchema>;

export const calibrationResultSchema = z.object({
  status: z.string(),
  eligible_count: z.number().int(),
  num_bins: z.number().int(),
  brier_score: z.number().nullable().optional(),
  log_loss: z.number().nullable().optional(),
  ece: z.number().nullable().optional(),
  mce: z.number().nullable().optional(),
  mean_predicted_probability: z.number().nullable().optional(),
  observed_positive_frequency: z.number().nullable().optional(),
  bins: z.array(calibrationBinSchema).default([]),
  warnings: z.array(z.string()).default([]),
});
export type CalibrationResult = z.infer<typeof calibrationResultSchema>;

export const failureRecordSchema = z.object({
  record_id: z.string().nullable().optional(),
  row_index: z.number().int(),
  predicted_label: z.union([z.number(), z.string()]),
  actual_label: z.union([z.number(), z.string()]),
  probability: z.number(),
  confidence: z.number(),
  error_type: z.enum(["false_positive", "false_negative"]),
});
export type FailureRecord = z.infer<typeof failureRecordSchema>;

export const silentFailureSummarySchema = z.object({
  status: z.string(),
  confidence_threshold: z.number(),
  total_records: z.number().int(),
  labeled_eligible_records: z.number().int(),
  high_confidence_labeled_records: z.number().int(),
  high_confidence_incorrect_count: z.number().int(),
  overall_error_rate: z.number().nullable().optional(),
  high_confidence_error_rate: z.number().nullable().optional(),
  high_confidence_coverage: z.number().nullable().optional(),
  silent_failure_rate: z.number().nullable().optional(),
  false_positive_count: z.number().int().default(0),
  false_negative_count: z.number().int().default(0),
  top_failures: z.array(failureRecordSchema).default([]),
  failure_records_truncated: z.boolean().default(false),
  omitted_failure_record_count: z.number().int().default(0),
  warnings: z.array(z.string()).default([]),
});
export type SilentFailureSummary = z.infer<typeof silentFailureSummarySchema>;

export const sliceConditionSchema = z.object({
  feature_name: z.string(),
  operator: z.enum(["eq", "interval", "is_missing"]),
  value: z.union([z.string(), z.number(), z.boolean()]).nullable().optional(),
  lower_bound: z.number().nullable().optional(),
  upper_bound: z.number().nullable().optional(),
  include_lower: z.boolean().default(true),
  include_upper: z.boolean().default(false),
  lower_open: z.boolean().default(false),
  upper_open: z.boolean().default(false),
});
export type SliceCondition = z.infer<typeof sliceConditionSchema>;

export const sliceDefinitionSchema = z.object({
  slice_id: z.string(),
  name: z.string(),
  feature_names: z.array(z.string()),
  conditions: z.array(sliceConditionSchema),
  origin: z.enum(["automatic", "user_defined"]).default("automatic"),
  boundary_semantics: z.string().default(""),
  description: z.string().nullable().optional(),
});
export type SliceDefinition = z.infer<typeof sliceDefinitionSchema>;

export const wilsonIntervalSchema = z.object({
  estimate: z.number(),
  lower: z.number(),
  upper: z.number(),
  n: z.number().int(),
  confidence_level: z.number(),
});
export type WilsonInterval = z.infer<typeof wilsonIntervalSchema>;

export const slicePopulationShiftSchema = z.object({
  reference_share: z.number(),
  current_share: z.number(),
  share_diff_pp: z.number(),
  relative_change: z.number().nullable().optional(),
  is_new_segment: z.boolean().default(false),
  is_disappeared_segment: z.boolean().default(false),
});
export type SlicePopulationShift = z.infer<typeof slicePopulationShiftSchema>;

export const withinSliceDriftSummarySchema = z.object({
  dataset_status: z.string(),
  evaluated_features: z.number().int(),
  drifted_features: z.number().int(),
  drifted_feature_names: z.array(z.string()).default([]),
});
export type WithinSliceDriftSummary = z.infer<typeof withinSliceDriftSummarySchema>;

export const sliceEvaluationResultSchema = z.object({
  slice_def: sliceDefinitionSchema,
  support_status: sliceSupportStatusSchema,
  reference_total_records: z.number().int(),
  current_total_records: z.number().int(),
  reference_labeled_records: z.number().int(),
  current_labeled_records: z.number().int(),
  current_labeled_population_share: z.number().nullable().optional(),
  reference_label_coverage_pct: z.number(),
  current_label_coverage_pct: z.number(),
  population_shift: slicePopulationShiftSchema,
  reference_actual_positive_rate: z.number().nullable().optional(),
  current_actual_positive_rate: z.number().nullable().optional(),
  reference_predicted_positive_rate: z.number().nullable().optional(),
  current_predicted_positive_rate: z.number().nullable().optional(),
  reference_performance: performanceMetricsSchema.nullable().optional(),
  current_performance: performanceMetricsSchema.nullable().optional(),
  reference_confusion_matrix: confusionMatrixResultSchema.nullable().optional(),
  current_confusion_matrix: confusionMatrixResultSchema.nullable().optional(),
  reference_calibration: calibrationResultSchema.nullable().optional(),
  current_calibration: calibrationResultSchema.nullable().optional(),
  current_silent_failures: silentFailureSummarySchema.nullable().optional(),
  performance_comparison: performanceComparisonSummarySchema.nullable().optional(),
  overall_accuracy_gap: z.number().nullable().optional(),
  reference_overall_accuracy_gap: z.number().nullable().optional(),
  complement_accuracy_gap: z.number().nullable().optional(),
  overall_f1_gap: z.number().nullable().optional(),
  complement_f1_gap: z.number().nullable().optional(),
  wilson_accuracy: wilsonIntervalSchema.nullable().optional(),
  wilson_error_rate: wilsonIntervalSchema.nullable().optional(),
  error_contribution_share: z.number().nullable().optional(),
  within_slice_drift_summary: withinSliceDriftSummarySchema.nullable().optional(),
  warnings: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
});
export type SliceEvaluationResult = z.infer<typeof sliceEvaluationResultSchema>;

export const rankedSliceSchema = z.object({
  rank: z.number().int(),
  slice_id: z.string(),
  slice_name: z.string(),
  criterion: sliceRankingCriterionSchema,
  score: z.number(),
  reason: z.string(),
  evaluation: sliceEvaluationResultSchema,
});
export type RankedSlice = z.infer<typeof rankedSliceSchema>;

export const skippedSliceInfoSchema = z.object({
  feature_name: z.string(),
  reason: z.string(),
});
export type SkippedSliceInfo = z.infer<typeof skippedSliceInfoSchema>;

export const sliceAnalysisReportSchema = z.object({
  validation_passed: z.boolean(),
  total_discovered_slices: z.number().int().optional(),
  evaluated_slices_count: z.number().int(),
  supported_slices_count: z.number().int(),
  insufficient_support_count: z.number().int(),
  ranking_criterion: sliceRankingCriterionSchema.optional(),
  ranked_slices: z.array(rankedSliceSchema).default([]),
  all_evaluations: z.array(sliceEvaluationResultSchema).default([]),
  skipped_slices: z.array(skippedSliceInfoSchema).default([]),
  warnings: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
  config: z.record(z.string(), z.unknown()).optional(),
});
export type SliceAnalysisReport = z.infer<typeof sliceAnalysisReportSchema>;

export const alertSchema = z.object({
  alert_id: z.string(),
  alert_type: alertTypeSchema,
  severity: alertSeveritySchema,
  affected_entity: z.string(),
  metric_name: z.string(),
  observed_value: z.union([z.number(), z.string()]).nullable().optional(),
  reference_value: z.union([z.number(), z.string()]).nullable().optional(),
  threshold: z.union([z.number(), z.string()]).nullable().optional(),
  evidence_summary: z.string(),
  sample_support: z.number().int().nullable().optional(),
  warnings: z.array(z.string()).default([]),
  recommended_action: z.string(),
});
export type Alert = z.infer<typeof alertSchema>;

export const recommendationSchema = z.object({
  recommendation_id: z.string(),
  category: z.string(),
  priority: alertSeveritySchema,
  title: z.string(),
  rationale: z.string(),
  supporting_evidence: z.array(z.string()).default([]),
  limitations: z.array(z.string()).default([]),
  next_steps: z.array(z.string()).default([]),
  metadata: z.record(z.string(), z.unknown()).default({}),
});
export type Recommendation = z.infer<typeof recommendationSchema>;

export const unifiedReportSchema = z.looseObject({
  schema_version: z.string(),
  overall_status: overallMonitoringStatusSchema,
  status_reasons: z.array(z.string()).default([]),
  analytical_availability: z.record(z.string(), z.string()).default({}),
  data_contract: dataContractSchema.optional(),
  reference_quality: z.record(z.string(), z.unknown()).optional(),
  current_quality: z.record(z.string(), z.unknown()).optional(),
  input_drift: datasetDriftReportSchema.nullable().optional(),
  model_monitoring: z.object({
    validation_passed: z.boolean(),
    blocking_errors: z.array(z.string()).default([]),
    quality_warnings: z.array(z.string()).default([]),
    reference_label_coverage_pct: z.number().nullable().optional(),
    current_label_coverage_pct: z.number().nullable().optional(),
    capability: z.object({
      mode: z.string(),
      can_monitor_features: z.boolean(),
      can_monitor_predictions: z.boolean(),
      can_monitor_probabilities: z.boolean().optional(),
      can_monitor_confidence: z.boolean().optional(),
      reference_labeled: z.boolean(),
      current_labeled: z.boolean(),
      can_evaluate_reference_performance: z.boolean(),
      can_evaluate_current_performance: z.boolean(),
      can_compare_performance: z.boolean(),
      notes: z.array(z.string()).default([]),
    }),
    prediction_drift: predictionDriftResultSchema.nullable().optional(),
    probability_drift: continuousOutputDriftResultSchema.nullable().optional(),
    confidence_drift: continuousOutputDriftResultSchema.nullable().optional(),
    reference_performance: performanceMetricsSchema.nullable().optional(),
    current_performance: performanceMetricsSchema.nullable().optional(),
    reference_confusion_matrix: confusionMatrixResultSchema.nullable().optional(),
    current_confusion_matrix: confusionMatrixResultSchema.nullable().optional(),
    reference_calibration: calibrationResultSchema.nullable().optional(),
    current_calibration: calibrationResultSchema.nullable().optional(),
    reference_silent_failures: silentFailureSummarySchema.nullable().optional(),
    current_silent_failures: silentFailureSummarySchema.nullable().optional(),
    performance_comparison: performanceComparisonSummarySchema.nullable().optional(),
    metric_availability: z.record(z.string(), z.string()).optional(),
    limitations: z.array(z.string()).default([]),
    config: z.record(z.string(), z.unknown()).optional(),
  }),
  slice_analysis: sliceAnalysisReportSchema.nullable().optional(),
  alert_summary: z.object({
    policy_version: z.string().optional(),
    total_alerts: z.number().int(),
    counts_by_severity: z.record(z.string(), z.number().int()),
    slice_alerts_truncated: z.boolean().default(false),
    total_slice_alerts_before_cap: z.number().int().default(0),
    alerts: z.array(alertSchema).default([]),
  }),
  recommendations: z.array(recommendationSchema).default([]),
  limitations: z.array(z.string()).default([]),
  drift_config: z.record(z.string(), z.unknown()).optional(),
  monitoring_config: z.record(z.string(), z.unknown()).optional(),
  slice_config: z.record(z.string(), z.unknown()).optional(),
  alert_config: z.record(z.string(), z.unknown()).optional(),
  runtime_metadata: z.record(z.string(), z.unknown()).optional(),
});
export type UnifiedReport = z.infer<typeof unifiedReportSchema>;

export const monitoringRunDetailSchema = monitoringRunSummarySchema.extend({
  data_contract: z.record(z.string(), z.unknown()),
  configs: z.record(z.string(), z.unknown()),
  report: unifiedReportSchema,
});
export type MonitoringRunDetail = z.infer<typeof monitoringRunDetailSchema>;

export const demoScenarioSchema = z.object({
  name: z.string(),
  description: z.string(),
  row_count: z.number().int(),
  is_synthetic: z.boolean().default(true),
});
export type DemoScenarioInfo = z.infer<typeof demoScenarioSchema>;

export const demoScenariosResponseSchema = z.object({
  scenarios: z.array(demoScenarioSchema),
});
export type DemoScenariosResponse = z.infer<typeof demoScenariosResponseSchema>;

export const demoRunRequestSchema = z.object({
  scenario_name: z.string().min(1),
  model_id: z.string().nullable().optional(),
  version_id: z.string().nullable().optional(),
});
export type DemoRunRequest = z.infer<typeof demoRunRequestSchema>;

export const historyPointSchema = z.object({
  run_id: z.string(),
  model_id: z.string(),
  version_id: z.string(),
  version: z.string().nullable().optional(),
  execution_timestamp: z.string(),
  execution_status: z.string(),
  overall_status: overallMonitoringStatusSchema,
  reference_row_count: z.number().int(),
  current_row_count: z.number().int(),
  reference_fingerprint: z.string(),
  current_fingerprint: z.string(),
  evaluated_features: z.number().int().nullable().optional(),
  drifted_features: z.number().int().nullable().optional(),
  drift_share: z.number().nullable().optional(),
  reference_label_coverage_pct: z.number().nullable().optional(),
  current_label_coverage_pct: z.number().nullable().optional(),
  accuracy: z.number().nullable().optional(),
  f1_score: z.number().nullable().optional(),
  roc_auc: z.number().nullable().optional(),
  brier_score: z.number().nullable().optional(),
  log_loss: z.number().nullable().optional(),
  ece: z.number().nullable().optional(),
  mce: z.number().nullable().optional(),
  high_confidence_error_rate: z.number().nullable().optional(),
  high_confidence_incorrect_count: z.number().int().nullable().optional(),
  alert_info_count: z.number().int(),
  alert_warning_count: z.number().int(),
  alert_high_count: z.number().int(),
  alert_critical_count: z.number().int(),
  total_alerts: z.number().int(),
});
export type HistoryPoint = z.infer<typeof historyPointSchema>;

export const modelHistoryResponseSchema = z.object({
  model_id: z.string(),
  version_id: z.string().nullable().optional(),
  total: z.number().int(),
  limit: z.number().int(),
  offset: z.number().int(),
  comparability_warnings: z.array(z.string()).default([]),
  points: z.array(historyPointSchema).default([]),
});
export type ModelHistoryResponse = z.infer<typeof modelHistoryResponseSchema>;
