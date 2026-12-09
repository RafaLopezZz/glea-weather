import { Component, computed, input, signal } from '@angular/core';
import { Model, Prediction, Predictions } from './data/models';
import { longDate, monthLabel, temperature } from './format';

export type ChartWindow = 30 | 90 | 365 | 'all';
type ShownModel = 'M1' | 'M2';

const DAY_MS = 86_400_000;
const PAGE_SIZE = 30;
const PLOT = { left: 56, right: 766, top: 32, bottom: 234 };
const MINIMAP = { left: 8, right: 792, top: 6, bottom: 42 };
// Minimum distance between two month labels, in viewBox units; mobile text is 20 units high.
const LABEL_GAP = 80;
const Y_STEP = 5;
const day = (date: string) => Date.parse(`${date}T00:00:00Z`) / DAY_MS;
const isoDate = (value: number) => new Date(value * DAY_MS).toISOString().slice(0, 10);
const clamp = (value: number, min: number, max: number) => Math.min(max, Math.max(min, value));

@Component({ selector: 'gw-predictions', templateUrl: './predictions.html' })
export class PredictionsPanel {
  readonly data = input.required<Predictions>();
  readonly windows: ChartWindow[] = [30, 90, 365, 'all'];
  readonly windowSize = signal<ChartWindow>(90);
  readonly model = signal<ShownModel>('M1');
  readonly selected = signal('');
  readonly jumpError = signal(false);
  readonly temperature = temperature;
  readonly longDate = longDate;
  readonly plot = PLOT;
  readonly minimap = MINIMAP;
  private readonly end = signal<number | null>(null);
  private readonly page = signal<number | null>(null);

  readonly visibleModels = computed<Model[]>(() => ['M0', this.model()]);
  private readonly first = computed(() => day(this.data().points[0]?.targetDate ?? this.data().period.from));
  private readonly last = computed(() => day(this.data().points.at(-1)?.targetDate ?? this.data().period.to));
  private readonly span = computed(() => {
    const total = this.last() - this.first() + 1;
    const size = this.windowSize();
    return size === 'all' ? total : Math.min(size, total);
  });
  /** First and last day numbers of the visible window. */
  readonly bounds = computed(() => {
    const end = clamp(this.end() ?? this.last(), this.first() + this.span() - 1, this.last());
    return { start: end - this.span() + 1, end };
  });
  readonly points = computed(() => {
    const { start, end } = this.bounds();
    return this.data().points.filter(point => day(point.targetDate) >= start && day(point.targetDate) <= end);
  });
  readonly detail = computed(() =>
    this.data().points.find(point => point.targetDate === this.selected()) ?? this.points().at(-1));
  /** The selected day, only while it is inside the window. */
  readonly marked = computed(() => {
    const point = this.detail();
    const { start, end } = this.bounds();
    return point && day(point.targetDate) >= start && day(point.targetDate) <= end ? point : undefined;
  });
  readonly range = computed(() => {
    const values = this.points().flatMap(point => [point.observedC, ...this.visibleModels().map(m => this.value(point, m))])
      .filter((value): value is number => value !== null);
    if (!values.length) return { min: 0, max: 15 };
    // At least 1 °C of margin, rounded outwards to the 5 °C grid.
    const min = Math.floor((Math.min(...values) - 1) / Y_STEP) * Y_STEP;
    return { min, max: Math.max(Math.ceil((Math.max(...values) + 1) / Y_STEP) * Y_STEP, min + Y_STEP) };
  });
  readonly ticks = computed(() =>
    Array.from({ length: (this.range().max - this.range().min) / Y_STEP + 1 }, (_, i) => this.range().min + i * Y_STEP));
  /** One tick per month start in the window; long windows label every n-th month. */
  readonly monthTicks = computed(() => {
    const { start, end } = this.bounds();
    const monthWidth = 30.4 * (PLOT.right - PLOT.left) / Math.max(end - start, 1);
    const every = Math.max(1, Math.ceil(LABEL_GAP / monthWidth));
    const ticks: { date: string; x: number; label: string }[] = [];
    const cursor = new Date(isoDate(start) + 'T00:00:00Z');
    if (cursor.getUTCDate() !== 1) cursor.setUTCMonth(cursor.getUTCMonth() + 1, 1);
    for (; day(cursor.toISOString().slice(0, 10)) <= end; cursor.setUTCMonth(cursor.getUTCMonth() + 1)) {
      const date = cursor.toISOString().slice(0, 10);
      const index = cursor.getUTCFullYear() * 12 + cursor.getUTCMonth();
      ticks.push({ date, x: this.x(date), label: index % every === 0 ? monthLabel(date) : '' });
    }
    return ticks;
  });
  readonly availableObservations = computed(() => this.points().filter(p => p.observedC !== null).length);
  readonly pageCount = computed(() => Math.max(1, Math.ceil(this.data().points.length / PAGE_SIZE)));
  readonly currentPage = computed(() => {
    const index = this.data().points.indexOf(this.detail()!);
    return clamp(this.page() ?? Math.floor(Math.max(index, 0) / PAGE_SIZE), 0, this.pageCount() - 1);
  });
  readonly rows = computed(() =>
    this.data().points.slice(this.currentPage() * PAGE_SIZE, (this.currentPage() + 1) * PAGE_SIZE));
  readonly minimapPath = computed(() => {
    const values = this.data().points.flatMap(point => point.observedC === null ? [] : [point.observedC]);
    const min = Math.min(...values);
    const height = Math.max(Math.max(...values) - min, 1);
    return this.segments(this.data().points, point => point.observedC, point => this.miniX(point.targetDate),
      value => MINIMAP.bottom - (value - min) * (MINIMAP.bottom - MINIMAP.top) / height);
  });
  readonly brush = computed(() => {
    const { start, end } = this.bounds();
    const x = this.miniX(isoDate(start));
    return { x, width: Math.max(this.miniX(isoDate(end)) - x, 2) };
  });
  readonly windowLabel = computed(() =>
    `${longDate(isoDate(this.bounds().start))} – ${longDate(isoDate(this.bounds().end))}`);

  setWindow(size: ChartWindow) {
    this.windowSize.set(size);
  }
  chooseModel(model: string) {
    if (model === 'M1' || model === 'M2') this.model.set(model);
  }
  /** Last day of input data for a target date: D−2 in the frozen experiment. */
  cutoff(date: string) { return isoDate(day(date) - 2); }
  value(point: Prediction, model: Model) { return point.predictions.find(p => p.model === model)?.predictedC ?? null; }
  error(point: Prediction, model: Model) {
    const predicted = this.value(point, model);
    return predicted === null || point.observedC === null ? null : Math.abs(predicted - point.observedC);
  }
  status(point: Prediction) {
    if (point.observedC === null) return 'Sin observación';
    return this.visibleModels().some(model => this.value(point, model) === null) ? 'Predicción no disponible' : 'Completo';
  }
  x(date: string) {
    return PLOT.left + (day(date) - this.bounds().start) * (PLOT.right - PLOT.left) / Math.max(this.span() - 1, 1);
  }
  y(value: number) {
    return PLOT.bottom - (value - this.range().min) * (PLOT.bottom - PLOT.top) / (this.range().max - this.range().min);
  }
  miniX(date: string) {
    return MINIMAP.left + (day(date) - this.first()) * (MINIMAP.right - MINIMAP.left) / Math.max(this.last() - this.first(), 1);
  }
  path(model: Model | 'observed') {
    return this.segments(this.points(), point => model === 'observed' ? point.observedC : this.value(point, model),
      point => this.x(point.targetDate), value => this.y(value));
  }

  /** Selects a day of the partition, opens its table page and brings it into the window. */
  select(date: string) {
    const index = this.data().points.findIndex(point => point.targetDate === date);
    if (index < 0) return;
    this.selected.set(date);
    this.page.set(Math.floor(index / PAGE_SIZE));
    const { start, end } = this.bounds();
    if (day(date) < start || day(date) > end) this.end.set(day(date) + Math.floor(this.span() / 2));
  }
  /** Selects the visible day nearest to a horizontal chart position. */
  selectAt(x: number) {
    let nearest: Prediction | undefined;
    for (const point of this.points()) {
      if (!nearest || Math.abs(this.x(point.targetDate) - x) < Math.abs(this.x(nearest.targetDate) - x)) nearest = point;
    }
    if (nearest) this.select(nearest.targetDate);
  }
  /** Selects the date, or the next day with a row; dates outside the partition are rejected. */
  jumpTo(date: string) {
    const target = /^\d{4}-\d{2}-\d{2}$/.test(date) ? this.data().points.find(point => point.targetDate >= date) : undefined;
    this.jumpError.set(!target || date < this.data().points[0].targetDate);
    if (target && !this.jumpError()) this.select(target.targetDate);
  }
  goToPage(page: number) {
    this.page.set(clamp(page, 0, this.pageCount() - 1));
  }
  /** Moves the window so that it is centred on a minimap position. */
  centreAt(x: number) {
    const position = this.first() + (x - MINIMAP.left) * (this.last() - this.first()) / (MINIMAP.right - MINIMAP.left);
    this.end.set(Math.round(position) + Math.floor(this.span() / 2));
  }
  minimapKey(event: KeyboardEvent) {
    const end = this.bounds().end;
    const moves: Record<string, number> = {
      ArrowLeft: end - 7, ArrowRight: end + 7, PageUp: end - this.span(), PageDown: end + this.span(),
      Home: this.first() + this.span() - 1, End: this.last(),
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    this.end.set(moves[event.key]);
  }
  chartPointer(event: MouseEvent) {
    const x = this.svgX(event);
    if (x !== null) this.selectAt(x);
  }
  minimapPointer(event: PointerEvent) {
    if (event.type === 'pointerdown' && event.currentTarget instanceof Element) {
      event.currentTarget.setPointerCapture?.(event.pointerId);
    } else if (!event.buttons) {
      return;
    }
    const x = this.svgX(event);
    if (x !== null) this.centreAt(x);
  }
  field(event: Event) {
    if (event.target instanceof HTMLInputElement) this.jumpTo(event.target.value);
  }

  private svgX(event: MouseEvent) {
    const svg = event.currentTarget instanceof Element ? event.currentTarget.closest('svg') : null;
    const matrix = svg?.getScreenCTM();
    return matrix ? new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()).x : null;
  }
  /** SVG path that breaks at missing values and at dates with no row; a lone day becomes a dot. */
  private segments(points: Prediction[], value: (point: Prediction) => number | null,
    x: (point: Prediction) => number, y: (value: number) => number) {
    const parts: string[][] = [];
    let previous: number | null = null;
    for (const point of points) {
      const current = value(point);
      if (current === null) { previous = null; continue; }
      const date = day(point.targetDate);
      const coordinates = `${x(point)},${y(current)}`;
      if (previous !== null && date - previous === 1) parts.at(-1)!.push(coordinates);
      else parts.push([coordinates]);
      previous = date;
    }
    return parts.map(part => part.length === 1 ? `M${part[0]} h0.01` : `M${part.join(' L')}`).join(' ');
  }
}
