import { Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { DATA } from './data/adapters';
import { Figure } from './data/models';

const FIGURE_ID = /^F[1-9][0-9]*$/;

/** Texts written by [A] in public/figure-notes.json; a missing, invalid or blank note shows nothing. */
async function loadNotes(signal: AbortSignal): Promise<Record<string, string>> {
  try {
    const response = await fetch('figure-notes.json', { signal, cache: 'no-store' });
    const body: unknown = response.ok ? await response.json() : null;
    if (!body || typeof body !== 'object' || Array.isArray(body)) return {};
    return Object.fromEntries(Object.entries(body).filter((entry): entry is [string, string] =>
      FIGURE_ID.test(entry[0]) && typeof entry[1] === 'string' && !!entry[1].trim()));
  } catch {
    return {};
  }
}

@Component({ selector: 'gw-results', templateUrl: './results.html', styleUrl: './results.css' })
export class ResultsPanel implements OnInit, OnDestroy {
  private readonly data = inject(DATA);
  private controller?: AbortController;
  readonly state = signal<'loading' | 'ready' | 'error'>('loading');
  private readonly index = signal<Figure[]>([]);
  readonly notes = signal<Record<string, string>>({});
  readonly failed = signal<ReadonlySet<string>>(new Set());
  readonly figures = computed(() => [...this.index()].sort((a, b) => a.order - b.order).map(figure => ({
    ...figure, src: this.source(figure.files.svg), note: this.notes()[figure.id] ?? '',
  })));

  ngOnInit() { void this.load(); }
  ngOnDestroy() { this.controller?.abort(); }

  async load() {
    this.controller?.abort();
    const controller = this.controller = new AbortController();
    this.state.set('loading');
    this.failed.set(new Set());
    try {
      const [index, notes] = await Promise.all([this.data.figureIndex(controller.signal), loadNotes(controller.signal)]);
      if (controller.signal.aborted) return;
      this.index.set(index.figures);
      this.notes.set(notes);
      this.state.set('ready');
    } catch {
      if (!controller.signal.aborted) this.state.set('error');
    }
  }

  markFailed(id: string) {
    this.failed.update(failed => new Set([...failed, id]));
  }

  private source(file: string) {
    try {
      return this.data.figureUrl(file);
    } catch {
      return null;
    }
  }
}
