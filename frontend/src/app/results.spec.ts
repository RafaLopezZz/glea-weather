import { TestBed } from '@angular/core/testing';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ResultsPanel } from './results';
import { DATA } from './data/adapters';
import { FigureIndex, ViewerData } from './data/models';
import demo from '../../../docs/viewer/demo.json';
import notesFile from '../../public/figure-notes.json';

type Figures = Pick<ViewerData, 'figureIndex' | 'figureUrl'>;
const index = () => structuredClone(demo.figures.index) as FigureIndex;
const figures = (overrides: Partial<Figures> = {}): Figures => ({
  figureIndex: async () => index(),
  figureUrl: file => `https://data.example/figures/${file}`,
  ...overrides,
});
const notes = (body: unknown, status = 200) => vi.stubGlobal('fetch', vi.fn(async (url: string) => {
  expect(url).toBe('figure-notes.json');
  return Response.json(body, { status });
}));

async function render(data: Figures) {
  TestBed.configureTestingModule({ providers: [{ provide: DATA, useValue: data }] });
  const fixture = TestBed.createComponent(ResultsPanel);
  fixture.detectChanges();
  // ngOnInit starts the only load; wait for it to settle.
  await vi.waitFor(() => expect(fixture.componentInstance.state()).not.toBe('loading'));
  fixture.detectChanges();
  return { fixture, panel: fixture.componentInstance, root: fixture.nativeElement as HTMLElement };
}
const text = (root: HTMLElement, selector: string) =>
  [...root.querySelectorAll(selector)].map(element => element.textContent?.trim());

afterEach(() => vi.unstubAllGlobals());

describe('figure notes file', () => {
  it('has one empty note per figure, F1 to F7', () => {
    expect(notesFile).toEqual({ F1: '', F2: '', F3: '', F4: '', F5: '', F6: '', F7: '' });
  });
});

describe('results panel', () => {
  it('shows only the SVG, in index order, with a hidden title heading and «title · subtitle» as alt text', async () => {
    notes(notesFile);
    const shuffled = index();
    shuffled.figures.reverse();
    const { root } = await render(figures({ figureIndex: async () => shuffled }));
    expect(text(root, '.figure-card h2')).toEqual(['Figura simulada 1', 'Figura simulada 2', 'Figura simulada 3']);
    expect([...root.querySelectorAll('.figure-card h2')].every(heading => heading.classList.contains('sr-only'))).toBe(true);
    // The SVG already carries its title, subtitle and caption, so none is repeated as visible text.
    expect(root.querySelectorAll('.figure-subtitle, figcaption')).toHaveLength(0);
    expect(root.querySelector('.figure-card')?.textContent).not.toContain('Figura del modo de demostración');
    const images = [...root.querySelectorAll<HTMLImageElement>('.figure-card img')];
    expect(images.map(image => image.getAttribute('src'))).toEqual(
      ['F1.svg', 'F2.svg', 'F3.svg'].map(file => `https://data.example/figures/${file}`));
    expect(images.map(image => image.alt)).toEqual([1, 2, 3].map(n =>
      `Figura simulada ${n} · Datos de demostración · No corresponden al experimento`));
  });

  it('shows nothing for empty notes and only the notes that have text', async () => {
    notes(notesFile);
    let rendered = await render(figures());
    expect(rendered.root.querySelectorAll('.figure-note')).toHaveLength(0);
    TestBed.resetTestingModule();
    notes({ ...notesFile, F2: 'Texto de prueba.', F3: '   ' });
    rendered = await render(figures());
    expect(text(rendered.root, '.figure-note')).toEqual(['Texto de prueba.']);
    expect(rendered.root.querySelectorAll('.figure-card')[1].querySelector('.figure-note')).not.toBeNull();
  });

  it.each([
    ['a missing notes file', () => notes({}, 404)],
    ['notes that are not text', () => notes({ F1: 3, F2: ['x'] })],
    ['a failed request', () => vi.stubGlobal('fetch', async () => { throw new Error('offline'); })],
  ])('still shows every figure with %s', async (_, stub) => {
    stub();
    const { root } = await render(figures());
    expect(root.querySelectorAll('.figure-card img')).toHaveLength(3);
    expect(root.querySelectorAll('.figure-note')).toHaveLength(0);
  });

  it('replaces only the figure that fails to load with a warning', async () => {
    notes(notesFile);
    const { fixture, root } = await render(figures());
    root.querySelectorAll('.figure-card img')[1].dispatchEvent(new Event('error'));
    fixture.detectChanges();
    const cards = root.querySelectorAll('.figure-card');
    expect(cards[1].querySelector('img')).toBeNull();
    expect(cards[1].querySelector('[role="status"]')?.textContent).toContain('No se pudo cargar la figura');
    expect(cards[1].querySelector('h2')?.textContent).toBe('Figura simulada 2');
    expect(cards[0].querySelector('img')).not.toBeNull();
    expect(cards[2].querySelector('img')).not.toBeNull();
  });

  it('shows a warning for a figure whose file name cannot be requested', async () => {
    notes(notesFile);
    const { root } = await render(figures({
      figureUrl: file => { if (file === 'F3.svg') throw new Error('No static file'); return file; },
    }));
    expect(root.querySelectorAll('.figure-card')[2].textContent).toContain('No se pudo cargar la figura');
    expect(root.querySelectorAll('.figure-card img')).toHaveLength(2);
  });

  it('reports an index that cannot be read, without fallback, and recovers on retry', async () => {
    notes(notesFile);
    const figureIndex = vi.fn<Figures['figureIndex']>().mockRejectedValueOnce(new Error('HTTP 503'))
      .mockImplementation(async () => index());
    const { fixture, root, panel } = await render(figures({ figureIndex }));
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('No se pudieron cargar las figuras');
    expect(root.querySelectorAll('.figure-card')).toHaveLength(0);
    await panel.load();
    fixture.detectChanges();
    expect(root.querySelectorAll('.figure-card')).toHaveLength(3);
  });
});
