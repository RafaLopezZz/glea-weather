import { bootstrapApplication } from '@angular/platform-browser';
import { App } from './app/app';
import { CONFIG, DATA, HttpData, MockData } from './app/data/adapters';
import { AppConfig } from './app/data/models';

async function start() {
  const response = await fetch('config.json', { cache: 'no-store' });
  if (!response.ok) throw new Error('Configuration unavailable');
  const config: unknown = await response.json();
  if (!config || typeof config !== 'object' || !('mode' in config) ||
    (config.mode !== 'mock' && config.mode !== 'http') || !('apiBaseUrl' in config) ||
    typeof config.apiBaseUrl !== 'string' || !config.apiBaseUrl.trim()) {
    throw new Error('Invalid configuration');
  }
  const settings: AppConfig = { mode: config.mode, apiBaseUrl: config.apiBaseUrl };
  await bootstrapApplication(App, { providers: [
    { provide: CONFIG, useValue: settings },
    { provide: DATA, useValue: settings.mode === 'http' ? new HttpData(settings.apiBaseUrl) : new MockData() },
  ] });
}

start().catch(() => {
  const root = document.querySelector('gw-app');
  if (root) {
    root.setAttribute('role', 'alert');
    root.textContent = 'No se pudo iniciar el visor. Comprueba config.json y recarga la página.';
  }
});
