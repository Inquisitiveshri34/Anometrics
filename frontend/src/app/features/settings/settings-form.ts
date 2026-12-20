import type { Settings, SettingsRequest } from '../../core/api/api-client';

/** The form keeps numbers as the text typed, so "9" or an empty box is never silently changed. */
export interface SettingsForm {
  method: 'zscore' | 'mad';
  numbers: Record<NumberPath, string>;
  inApp: boolean;
  email: boolean;
  emailMinSeverity: 'info' | 'warning' | 'critical';
  recipients: string;
}

export type NumberPath =
  | 'window_days'
  | 'threshold'
  | 'min_history_days'
  | 'lookback_days'
  | 'conversion_lag_days'
  | 'min_volume.impressions_for_ctr'
  | 'min_volume.clicks_for_cpc'
  | 'min_volume.clicks_for_cvr'
  | 'min_volume.conversions'
  | 'min_volume.cost'
  | 'zero_conversion.min_baseline'
  | 'zero_conversion.min_click_share';

export type FieldErrors = Record<string, string>;

export interface NumberRule {
  min: number;
  max?: number;
  integer: boolean;
  message: string;
}

export const THRESHOLD_MESSAGE = 'Threshold must be between 2.0 and 5.0';
export const HISTORY_MESSAGE = 'Minimum history cannot be longer than the window';
export const MAX_RECIPIENTS = 10;

/** The same ranges the API enforces (api-design §6.7). */
export const RULES: Record<NumberPath, NumberRule> = {
  window_days: {
    min: 7,
    max: 56,
    integer: true,
    message: 'Window must be a whole number of days between 7 and 56',
  },
  threshold: { min: 2, max: 5, integer: false, message: THRESHOLD_MESSAGE },
  min_history_days: {
    min: 5,
    max: 56,
    integer: true,
    message: 'Minimum history must be a whole number of days between 5 and 56',
  },
  lookback_days: {
    min: 1,
    max: 14,
    integer: true,
    message: 'Look-back must be a whole number of days between 1 and 14',
  },
  conversion_lag_days: {
    min: 0,
    max: 7,
    integer: true,
    message: 'Conversion lag must be a whole number of days between 0 and 7',
  },
  'min_volume.impressions_for_ctr': {
    min: 0,
    integer: true,
    message: 'Enter a whole number, 0 or more',
  },
  'min_volume.clicks_for_cpc': {
    min: 0,
    integer: true,
    message: 'Enter a whole number, 0 or more',
  },
  'min_volume.clicks_for_cvr': {
    min: 0,
    integer: true,
    message: 'Enter a whole number, 0 or more',
  },
  'min_volume.conversions': { min: 0, integer: false, message: 'Enter a number, 0 or more' },
  'min_volume.cost': { min: 0, integer: false, message: 'Enter an amount, 0 or more' },
  'zero_conversion.min_baseline': { min: 0, integer: false, message: 'Enter a number, 0 or more' },
  'zero_conversion.min_click_share': {
    min: 0,
    max: 1,
    integer: false,
    message: 'Enter a share between 0 and 1',
  },
};

const NUMBER_PATHS = Object.keys(RULES) as NumberPath[];
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export function toForm(s: Settings): SettingsForm {
  return {
    method: s.method === 'mad' ? 'mad' : 'zscore',
    numbers: {
      window_days: String(s.window_days),
      threshold: String(s.threshold),
      min_history_days: String(s.min_history_days),
      lookback_days: String(s.lookback_days),
      conversion_lag_days: String(s.conversion_lag_days),
      'min_volume.impressions_for_ctr': String(s.min_volume.impressions_for_ctr),
      'min_volume.clicks_for_cpc': String(s.min_volume.clicks_for_cpc),
      'min_volume.clicks_for_cvr': String(s.min_volume.clicks_for_cvr),
      'min_volume.conversions': String(s.min_volume.conversions),
      'min_volume.cost': String(s.min_volume.cost),
      'zero_conversion.min_baseline': String(s.zero_conversion.min_baseline),
      'zero_conversion.min_click_share': String(s.zero_conversion.min_click_share),
    },
    inApp: s.channels.in_app,
    email: s.channels.email,
    emailMinSeverity: s.channels.email_min_severity,
    recipients: s.channels.email_recipients.join(', '),
  };
}

/**
 * True when email alerts are on but no address is listed: nobody will get email. It is a warning,
 * not an error: the settings can still be saved this way.
 */
export function hasNoEmailRecipients(form: SettingsForm): boolean {
  return form.email && parseRecipients(form.recipients).length === 0;
}

export function parseRecipients(text: string): string[] {
  return text
    .split(/[,;\n]/)
    .map((item) => item.trim())
    .filter((item) => item !== '');
}

function parse(text: string): number {
  return text.trim() === '' ? NaN : Number(text);
}

/** Field path → message; empty when the form can be sent. Mirrors the server's checks. */
export function validate(form: SettingsForm): FieldErrors {
  const errors: FieldErrors = {};
  for (const path of NUMBER_PATHS) {
    const rule = RULES[path];
    const value = parse(form.numbers[path]);
    const bad =
      Number.isNaN(value) ||
      value < rule.min ||
      (rule.max !== undefined && value > rule.max) ||
      (rule.integer && !Number.isInteger(value));
    if (bad) errors[path] = rule.message;
  }
  const window = parse(form.numbers.window_days);
  const history = parse(form.numbers.min_history_days);
  if (!errors['min_history_days'] && !Number.isNaN(window) && history > window) {
    errors['min_history_days'] = HISTORY_MESSAGE;
  }
  const recipients = parseRecipients(form.recipients);
  const invalid = recipients.find((item) => !EMAIL.test(item));
  if (recipients.length > MAX_RECIPIENTS) {
    errors['channels.email_recipients'] = `Use at most ${MAX_RECIPIENTS} recipients`;
  } else if (invalid) {
    errors['channels.email_recipients'] = `${invalid} is not a valid email address`;
  }
  return errors;
}

/** Builds the PUT body; call only when `validate` found nothing. */
export function toRequest(form: SettingsForm): SettingsRequest {
  const n = (path: NumberPath): number => Number(form.numbers[path]);
  return {
    method: form.method,
    window_days: n('window_days'),
    threshold: n('threshold'),
    min_history_days: n('min_history_days'),
    lookback_days: n('lookback_days'),
    conversion_lag_days: n('conversion_lag_days'),
    min_volume: {
      impressions_for_ctr: n('min_volume.impressions_for_ctr'),
      clicks_for_cpc: n('min_volume.clicks_for_cpc'),
      clicks_for_cvr: n('min_volume.clicks_for_cvr'),
      conversions: n('min_volume.conversions'),
      cost: n('min_volume.cost'),
    },
    zero_conversion: {
      min_baseline: n('zero_conversion.min_baseline'),
      min_click_share: n('zero_conversion.min_click_share'),
    },
    channels: {
      in_app: form.inApp,
      email: form.email,
      email_min_severity: form.emailMinSeverity,
      email_recipients: parseRecipients(form.recipients),
    },
  };
}

/**
 * Maps the API's `errors[]` (problem details) onto form fields. A path under a list, such as
 * `channels.email_recipients.2`, is shown on the list's field.
 */
export function serverErrors(body: unknown): FieldErrors {
  const list = (body as { errors?: { field?: unknown; message?: unknown }[] | null } | null)
    ?.errors;
  const result: FieldErrors = {};
  for (const item of list ?? []) {
    if (typeof item.field !== 'string' || typeof item.message !== 'string') continue;
    const path = item.field.replace(/\.\d+$/, '');
    result[path] ??= item.message;
  }
  return result;
}
