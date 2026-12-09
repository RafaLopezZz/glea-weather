import { bootstrapApplication } from '@angular/platform-browser';
import { App } from './app/app';
import { CONFIG, DATA, HttpData, MockData, StaticData } from './app/data/adapters';
import { parseConfig } from './app/data/config';

async function start() {
  const response = await fetch('config.json', { cache: 'no-store' });
  if (!response.ok) throw new Error('Configuration unavailable');
  const settings = parseConfig(await response.json());
  const data = settings.mode === 'static' ? new StaticData(settings.dataBaseUrl) :
    settings.mode === 'http' ? new HttpData(settings.apiBaseUrl) : new MockData();
  await bootstrapApplication(App, { providers: [
    { provide: CONFIG, useValue: settings },
    { provide: DATA, useValue: data },
  ] });
}

start().catch(() => {
  const root = document.querySelector('gw-app');
  if (root) {
    root.setAttribute('role', 'alert');
    root.textContent = 'No se pudo iniciar el visor. Comprueba config.json y recarga la página.';
  }
});
