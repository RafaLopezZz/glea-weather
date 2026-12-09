import { TestBed } from '@angular/core/testing';
import { describe, expect, it } from 'vitest';
import { PredictionsPanel } from './predictions';
import { validate } from './data/validation';
import { Predictions } from './data/models';
import fixture from '../../../docs/viewer/demo.json';
import { monthLabel, temperature } from './format';

const demo = () => structuredClone(validate('Predictions', fixture.predictions[0]));

/** Consecutive days from `from`, with M0, M1 and M2 predictions. */
function series(days: number, from = '2024-01-01'): Predictions {
  const start = Date.parse(`${from}T00:00:00Z`);
  const points = Array.from({ length: days }, (_, i) => ({
    targetDate: new Date(start + i * 86_400_000).toISOString().slice(0, 10),
    observedC: 10 + (i % 7),
    predictions: [
      { model: 'M0' as const, predictedC: 9 }, { model: 'M1' as const, predictedC: 10 },
      { model: 'M2' as const, predictedC: 11 },
    ],
  }));
  return { context: demo().context, period: { from: points[0].targetDate, to: points.at(-1)!.targetDate }, points };
}

function render(data: Predictions) {
  const component = TestBed.createComponent(PredictionsPanel);
  component.componentRef.setInput('data', data);
  component.detectChanges();
  return { component, panel: component.componentInstance, root: component.nativeElement as HTMLElement };
}

describe('prediction window', () => {
  it('shows the last 90 days by default and switches to 30, 365 and the whole partition', () => {
    const { panel } = render(series(731));
    expect(panel.points()).toHaveLength(90);
    expect(panel.points()[0].targetDate).toBe('2025-10-03');
    expect(panel.points().at(-1)?.targetDate).toBe('2025-12-31');
    panel.setWindow(30);
    expect(panel.points()).toHaveLength(30);
    expect(panel.points().at(-1)?.targetDate).toBe('2025-12-31');
    panel.setWindow(365);
    expect(panel.points()).toHaveLength(365);
    panel.setWindow('all');
    expect(panel.points()).toHaveLength(731);
  });

  it('shows a partition shorter than the window in full', () => {
    const { panel } = render(demo());
    expect(panel.points()).toHaveLength(14);
    panel.setWindow(30);
    expect(panel.points()).toHaveLength(14);
  });

  it('moves the window with the minimap keys and stops at both ends', () => {
    const { panel } = render(series(731));
    panel.minimapKey(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
    expect(panel.points().at(-1)?.targetDate).toBe('2025-12-24');
    panel.minimapKey(new KeyboardEvent('keydown', { key: 'PageUp' }));
    expect(panel.points().at(-1)?.targetDate).toBe('2025-09-25');
    panel.minimapKey(new KeyboardEvent('keydown', { key: 'Home' }));
    expect(panel.points()[0].targetDate).toBe('2024-01-01');
    expect(panel.points()).toHaveLength(90);
    panel.minimapKey(new KeyboardEvent('keydown', { key: 'ArrowLeft' }));
    expect(panel.points()[0].targetDate).toBe('2024-01-01');
    panel.minimapKey(new KeyboardEvent('keydown', { key: 'End' }));
    expect(panel.points().at(-1)?.targetDate).toBe('2025-12-31');
  });

  it('centres the window on a minimap position', () => {
    const { panel } = render(series(731));
    panel.centreAt(panel.miniX('2024-06-15'));
    const dates = panel.points().map(point => point.targetDate);
    expect(dates).toContain('2024-06-15');
    expect(dates).toHaveLength(90);
    expect(Math.abs(dates.indexOf('2024-06-15') - 45)).toBeLessThanOrEqual(1);
  });
});

describe('prediction axis and marks', () => {
  it('places Y ticks every 5 °C around the visible values', () => {
    const { panel } = render(series(30));
    expect(panel.ticks()).toEqual([5, 10, 15, 20]);
    const data = series(3);
    data.points[0].observedC = -3.2;
    data.points[1].observedC = 0;
    expect(render(data).panel.ticks()).toEqual([-5, 0, 5, 10, 15]);
  });

  it('labels the X axis by month as «ene 24» and thins labels on long windows', () => {
    expect(monthLabel('2024-01-01')).toBe('ene 24');
    expect(monthLabel('2025-12-01')).toBe('dic 25');
    const { panel } = render(series(731));
    expect(panel.monthTicks().map(tick => tick.date)).toEqual(['2025-11-01', '2025-12-01']);
    expect(panel.monthTicks().every(tick => tick.label)).toBe(true);
    panel.setWindow('all');
    const ticks = panel.monthTicks();
    expect(ticks).toHaveLength(24);
    expect(ticks[0]).toMatchObject({ date: '2024-01-01', label: 'ene 24' });
    const labelled = ticks.filter(tick => tick.label);
    expect(labelled.length).toBeLessThan(24);
    for (let i = 1; i < labelled.length; i++) expect(labelled[i].x - labelled[i - 1].x).toBeGreaterThanOrEqual(80);
  });

  it('draws lines without markers and marks only the selected day', () => {
    const { panel, component, root } = render(series(120));
    expect(root.querySelectorAll('.chart .observed-dot')).toHaveLength(1);
    expect(root.querySelectorAll('.chart .prediction-dot')).toHaveLength(2);
    panel.select('2024-04-10');
    component.detectChanges();
    expect(root.querySelectorAll('.chart .observed-dot')).toHaveLength(1);
    expect(root.querySelector('.chart .selected-day')?.getAttribute('x1')).toBe(String(panel.x('2024-04-10')));
  });

  it('shows one model at a time with M0 always as the reference', () => {
    const { panel, component, root } = render(series(30));
    expect(panel.visibleModels()).toEqual(['M0', 'M1']);
    panel.chooseModel('M2');
    component.detectChanges();
    expect(panel.visibleModels()).toEqual(['M0', 'M2']);
    expect([...root.querySelectorAll('.chart path.plot')].map(path => path.getAttribute('class')))
      .toEqual(['plot observed', 'plot M0', 'plot M2']);
    expect(root.querySelectorAll('thead th')).toHaveLength(7);
  });

  it('keeps zero values, breaks lines at missing values and still draws an isolated day', () => {
    const data = demo();
    data.points[0].observedC = 0;
    data.points[0].predictions[1].predictedC = 0;
    data.points[1].observedC = null;
    data.points[3].observedC = null;
    const { panel } = render(data);
    expect(panel.value(data.points[0], 'M1')).toBe(0);
    expect(panel.error(data.points[0], 'M1')).toBe(0);
    expect(panel.error(data.points[1], 'M1')).toBeNull();
    const observed = panel.path('observed');
    expect(observed.match(/M/g)).toHaveLength(3);
    expect(observed).toContain(`M${panel.x(data.points[0].targetDate)},${panel.y(0)}`);
    expect(observed).toContain(`M${panel.x(data.points[2].targetDate)},${panel.y(6)} h0.01`);
    expect(temperature(0)).toBe('0,00 °C');
    expect(temperature(null)).toBe('No disponible');
  });

  it('breaks a line across a date with no row instead of joining it', () => {
    const data = series(5);
    data.points.splice(2, 1);
    const { panel } = render(data);
    expect(panel.path('M1').match(/M/g)).toHaveLength(2);
  });

  it('handles a single day without invalid geometry', () => {
    const { panel } = render(series(1));
    expect(panel.path('M1')).not.toMatch(/NaN|Infinity/);
    expect(panel.monthTicks().map(tick => tick.date)).toEqual(['2024-01-01']);
  });
});

describe('prediction table and selection', () => {
  it('shows the day as «d mmm aaaa» with its horizon and the D−2 data cut-off, in the panel and the table', () => {
    const { root } = render(series(40));
    const detail = root.querySelector('.day-detail')!;
    expect(detail.querySelector('h2')?.textContent).toBe('9 feb 2024');
    expect(detail.textContent).toContain('Horizonte +1 día · datos hasta el 7 feb 2024');
    expect([...root.querySelectorAll('tbody .date-button')].map(button => button.textContent)).toContain('9 feb 2024');
    expect(root.querySelector('tbody .date-button')?.textContent).toBe('31 ene 2024');
  });

  it('pages the whole partition in 30 rows, starting at the page of the selected day', () => {
    const { panel, component, root } = render(series(100));
    expect(panel.pageCount()).toBe(4);
    expect(panel.currentPage()).toBe(3);
    expect(panel.rows()).toHaveLength(10);
    panel.goToPage(0);
    component.detectChanges();
    expect(panel.rows()).toHaveLength(30);
    expect(root.querySelectorAll('tbody tr')).toHaveLength(30);
    expect(panel.rows()[0].targetDate).toBe('2024-01-01');
    panel.goToPage(9);
    expect(panel.currentPage()).toBe(3);
  });

  it('selects the nearest day from a chart position and opens its table page', () => {
    const { panel } = render(series(731));
    panel.selectAt(panel.x('2025-11-20') + 1);
    expect(panel.detail()?.targetDate).toBe('2025-11-20');
    const index = panel.data().points.findIndex(point => point.targetDate === '2025-11-20');
    expect(panel.currentPage()).toBe(Math.floor(index / 30));
    expect(panel.rows().some(row => row.targetDate === '2025-11-20')).toBe(true);
  });

  it('moves the window to a day selected in the table outside it', () => {
    const { panel } = render(series(731));
    panel.select('2024-02-10');
    const dates = panel.points().map(point => point.targetDate);
    expect(dates).toContain('2024-02-10');
    expect(dates).toHaveLength(90);
  });

  it('jumps to a date, or to the next available day, and ignores dates outside the partition', () => {
    const data = series(60);
    data.points.splice(9, 1);
    const { panel } = render(data);
    panel.jumpTo('2024-01-05');
    expect(panel.detail()?.targetDate).toBe('2024-01-05');
    expect(panel.currentPage()).toBe(0);
    panel.jumpTo('2024-01-10');
    expect(panel.detail()?.targetDate).toBe('2024-01-11');
    panel.jumpTo('2023-12-31');
    expect(panel.detail()?.targetDate).toBe('2024-01-11');
    expect(panel.jumpError()).toBe(true);
  });

  it('reports availability only for the visible models', () => {
    const data = validate('Predictions', fixture.predictions.find(p => p.context.variable === 'tmax'));
    const { panel } = render(structuredClone(data));
    panel.chooseModel('M2');
    expect(panel.status(data.points[0])).toBe('Predicción no disponible');
    panel.chooseModel('M1');
    expect(panel.status(data.points[0])).toBe('Completo');
  });
});
