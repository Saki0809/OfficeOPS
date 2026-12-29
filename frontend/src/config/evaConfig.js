/**
 * EVA-OfficeOps v1 Sarvam Managed Voice Agent — Non-Secret Frontend Config.
 *
 * SECURITY RULE:
 *   - NEVER place a Sarvam API key in this file, in VITE_* variables, or in localStorage.
 *   - Authentication must be injected server-side via a backend proxy endpoint
 *     (see https://docs.sarvam.ai/voice-agents/deploy/sdks/web).
 *   - Configure `VITE_EVA_PROXY_BASE_URL` with your backend proxy route
 *     (e.g. "/api/sarvam" or "http://localhost:8000/api/sarvam") once ready.
 */

import { InteractionType } from '@sarvam/voice-agents-sdk/browser';

export const EVA_PUBLIC_CONFIG = {
  org_id: '01a2b7dd-c85e-790e-b227-d376004341e3',
  workspace_id: '01a2b7dd-c864-7227-b38d-127bd23ec788',
  app_id: 'Eva-officeo-613feb66-b5e3',
  interaction_type: InteractionType.CALL,
  input_sample_rate: 16000,
  output_sample_rate: 16000,
  user_identifier_type: 'custom',
  connect_timeout_seconds: 10,
};

/**
 * Optional public URL pointing to the secure server-side Sarvam auth/proxy route.
 * Empty string means secure backend authentication is NOT configured yet.
 */
const _rawProxy = (import.meta.env.VITE_EVA_PROXY_BASE_URL || '').trim();
export const EVA_PROXY_BASE_URL = _rawProxy ? (_rawProxy.endsWith('/') ? _rawProxy : `${_rawProxy}/`) : '';

export const isEvaAuthConfigured = Boolean(EVA_PROXY_BASE_URL);

export const EVA_SUPPORTED_LANGUAGES = ['English', 'Telugu', 'Hindi'];

export const EVA_EXAMPLE_REQUESTS = [
  'My Docker builds are making my laptop really slow.',
  'I need a replacement charger.',
  'Check my support ticket status.',
  'Is a spare laptop available?',
  'Help me with employee onboarding.',
];

/**
 * Build non-sensitive employee context variables passed to EVA at session start.
 *
 * NOTE: Client-provided employee identifiers are conversational context hints ONLY
 * and must NEVER be treated as proof of identity or authorization.
 */
export function buildEvaAgentVariables(user, employeeMeta) {
  const employeeId = employeeMeta?.employee_code || user?.employee_id || 'demo_101';
  const employeeName = user?.full_name || 'Demo Employee';
  const department = user?.department_name || 'Engineering';
  const officeLocation = employeeMeta?.location || 'Block A';

  return {
    user_identifier: `employee_${String(employeeId).replace(/[^a-zA-Z0-9_-]/g, '_')}`,
    agent_variables: {
      employee_id: String(employeeId),
      employee_name: String(employeeName),
      department: String(department),
      company_name: 'OfficeOps',
      office_location: String(officeLocation),
    },
  };
}
