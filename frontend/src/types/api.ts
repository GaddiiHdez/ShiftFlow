export type BranchRole = 'admin' | 'manager' | 'reader';

export interface AuthorizedBranch {
  branch_id: string;
  organization_id: string;
  name: string;
  timezone: string;
  locale: string;
  role: BranchRole;
}

export interface AuthUser {
  id: string;
  email: string;
  display_name: string;
  csrf_token: string;
  session_token?: string | null;
  is_superadmin?: boolean;
  organization_id?: string | null;
  organization_name?: string | null;
  organization_subtitle?: string | null;
  organization_brand_color?: string;
  branches: AuthorizedBranch[];
}

export interface OrganizationInfo {
  id: string;
  name: string;
  subtitle: string | null;
  brand_color: string;
}

export interface BranchItem {
  id: string;
  organization_id: string;
  name: string;
  timezone: string;
  locale: string;
  active: boolean;
  role: BranchRole | null;
}

export interface AdminUserMembership {
  id: string;
  branch_id: string | null;
  branch_name: string | null;
  role: BranchRole;
}

export interface AdminUser {
  id: string;
  email: string;
  display_name: string;
  active: boolean;
  is_superadmin: boolean;
  memberships: AdminUserMembership[];
}

export interface Area {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  active: boolean;
}

export interface Position {
  id: string;
  branch_id: string;
  area_id: string;
  code: string;
  name: string;
  active: boolean;
}

export interface Skill {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  active: boolean;
}

export interface Contract {
  id: string;
  contract_type: 'TC' | 'TP';
  weekly_minutes: number;
  workdays: number;
  rest_days: number;
  active: boolean;
}

export interface Employee {
  id: string;
  branch_id: string;
  employee_code: string;
  display_name: string;
  position_id: string;
  position_name: string;
  primary_area_id: string;
  primary_area_code: string;
  primary_area_name: string;
  active: boolean;
  contract: Contract | null;
  skill_ids: string[];
  skill_codes: string[];
  eligible_area_ids: string[];
  allowed_weekdays: number[];
}

export interface EmployeeListResponse {
  items: Employee[];
  total: number;
  limit: number;
  offset: number;
}

export interface BreakSegment {
  start_minute: number;
  end_minute: number;
  paid: boolean;
  counts_for_coverage: boolean;
}

export type ShiftClassification = 'day' | 'mixed' | 'night';

export interface ShiftTemplate {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  start_minute: number;
  end_minute: number;
  break_segments: BreakSegment[];
  approved: boolean;
  active: boolean;
  valid_from: string | null;
  valid_to: string | null;
  gross_minutes: number;
  unpaid_break_minutes: number;
  computed_minutes: number;
  day_minutes: number;
  night_minutes: number;
  classification: ShiftClassification;
  max_allowed_minutes: number;
  is_valid_for_policy: boolean;
  policy_errors: string[];
}

export interface BranchPolicy {
  id: string;
  branch_id: string;
  version: number;
  effective_from: string;
  config: {
    day_start: number;
    night_start: number;
    night_threshold_minutes: number;
    limits: {
      day: number;
      mixed: number;
      night: number;
    };
    minimum_rest_between_minutes: number;
    review_required?: boolean;
    strict_shift_mix_enabled?: boolean;
  };
  review_required: boolean;
}

export interface CoverageRequirement {
  id: string;
  branch_id: string;
  area_id: string;
  weekday: number | null;
  specific_date: string | null;
  start_minute: number;
  end_minute: number;
  minimum: number;
  desired: number;
}

export interface AbsenceRecord {
  id: string;
  branch_id: string;
  employee_id: string;
  date_from: string;
  date_to: string;
  kind: string;
  approved: boolean;
  target_adjustment_minutes: number;
  justified_minutes: number;
  restricted_note?: string | null;
}

export interface ConstraintRule {
  id: string;
  branch_id: string;
  rule_type: string;
  scope: string;
  parameters: Record<string, unknown>;
  priority: 'hard' | 'soft';
  weight: number;
  valid_from: string | null;
  valid_to: string | null;
  enabled: boolean;
  version: number;
}

export interface TaskDefinition {
  id: string;
  branch_id: string;
  code: string;
  name: string;
  area_id: string;
  skill_id: string | null;
  exclusive: boolean;
  duration_minutes: number;
  required_count: number;
  window_start: number;
  window_end: number;
  required_shift_start: number | null;
  rotation_priority: string;
  active: boolean;
}

export interface TaskAssignmentItem {
  id: string;
  task_id: string;
  start_minute: number;
  end_minute: number;
}

export type AssignmentStatus =
  | 'WORK'
  | 'REST'
  | 'APPROVED_ABSENCE'
  | 'SPECIAL_LEAVE'
  | 'LEAVE'
  | 'NOT_SCHEDULED';

export interface ScheduleAssignmentItem {
  id: string;
  employee_id: string;
  work_date: string;
  shift_template_id: string | null;
  effective_area_id: string | null;
  start_minute: number | null;
  end_minute: number | null;
  breaks: BreakSegment[];
  status: AssignmentStatus;
  locked: boolean;
  task_assignments: TaskAssignmentItem[];
}

export interface Schedule {
  id: string;
  branch_id: string;
  week_start: string;
  version: number;
  status: 'draft' | 'published' | 'superseded';
  parent_id: string | null;
  snapshot_hash: string;
  revision: number;
  published_at: string | null;
  assignments: ScheduleAssignmentItem[];
}

export interface DiagnosticItem {
  code: string;
  severity: 'error' | 'warning';
  rule_id: string | null;
  employee_ids: string[];
  area_id: string | null;
  date: string | null;
  interval: string | null;
  message: string;
  suggestions: string[];
}

export interface ValidationResponse {
  valid: boolean;
  errors: DiagnosticItem[];
  warnings: DiagnosticItem[];
  metrics: {
    error_count: number;
    warning_count: number;
    employees: Record<
      string,
      {
        contract_minutes: number;
        effective_target_minutes: number;
        worked_minutes: number;
        diff_minutes: number;
        worked_days: number;
      }
    >;
    coverage_segments: Array<{
      date: string;
      area_id: string;
      start_minute: number;
      end_minute: number;
      minimum: number;
      desired: number;
      present: number;
    }>;
  };
  revision: number;
}

export interface GenerationJob {
  id: string;
  branch_id: string;
  schedule_id: string;
  mode: 'full' | 'partial';
  expected_revision: number;
  time_limit_seconds: number;
  status:
    | 'pending'
    | 'running'
    | 'completed'
    | 'failed'
    | 'cancelled'
    | 'candidate_unapplied';
  cancel_requested: boolean;
  diagnostics: DiagnosticItem[];
  solver_metrics: Record<string, unknown>;
  result_payload: Record<string, unknown> | null;
  started_at: string | null;
  finished_at: string | null;
}
