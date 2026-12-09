import { AppConfig } from './models';

const isRecord = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === 'object' && !Array.isArray(value);
const text = (value: unknown): value is string => typeof value === 'string' && !!value.trim();
const DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/;

function https(value: unknown) {
  try {
    return text(value) && new URL(value).protocol === 'https:';
  } catch {
    return false;
  }
}

/** Validates public/config.json; an invalid configuration fails visibly instead of falling back to mock data. */
export function parseConfig(input: unknown): AppConfig {
  if (isRecord(input)) {
    const { mode } = input;
    if ((mode === 'mock' || mode === 'http') && text(input['apiBaseUrl'])) {
      return { mode, apiBaseUrl: input['apiBaseUrl'] };
    }
    const snapshot = input['snapshot'];
    if (mode === 'static' && text(input['dataBaseUrl']) && isRecord(snapshot) &&
      text(snapshot['generatedAt']) && DATE_TIME.test(snapshot['generatedAt']) &&
      !Number.isNaN(Date.parse(snapshot['generatedAt'])) && text(snapshot['runId']) && https(snapshot['runUrl'])) {
      return {
        mode, dataBaseUrl: input['dataBaseUrl'],
        snapshot: { generatedAt: snapshot['generatedAt'], runId: snapshot['runId'], runUrl: snapshot['runUrl'] as string },
      };
    }
  }
  throw new Error('Invalid configuration');
}
