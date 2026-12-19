import { TestBed } from '@angular/core/testing';
import type { Kpis } from '../../../core/api/api-client';
import { KpiCard } from './kpi-card';

type Kpi = Kpis['kpis'][number];

function kpi(overrides: Partial<Kpi>): Kpi {
  return {
    key: 'cost',
    label: 'Spend',
    value: 100,
    value_display: '₹100',
    previous: 50,
    change_abs: 50,
    change_pct: 0.519,
    change_display: '+51.9%',
    direction: 'up',
    is_good: false,
    ...overrides,
  };
}

function render(value: Kpi | null, loading = false): HTMLElement {
  const fixture = TestBed.createComponent(KpiCard);
  fixture.componentRef.setInput('label', 'Spend');
  fixture.componentRef.setInput('kpi', value);
  fixture.componentRef.setInput('loading', loading);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

const text = (el: HTMLElement, id: string) =>
  el.querySelector(`[data-testid="${id}"]`)?.textContent?.trim();

describe('KpiCard', () => {
  it('says "worse" for a bad increase', () => {
    const el = render(kpi({}));
    expect(text(el, 'kpi-value')).toBe('₹100');
    expect(text(el, 'kpi-change')).toBe('Up 51.9% vs previous 7 days (worse)');
  });

  it('says "better" for a good decrease', () => {
    const el = render(kpi({ direction: 'down', change_pct: -0.04, is_good: true }));
    expect(text(el, 'kpi-change')).toBe('Down 4.0% vs previous 7 days (better)');
  });

  it('shows a dash and "No previous data" when undefined', () => {
    const el = render(kpi({ value: null, value_display: '—', change_pct: null }));
    expect(text(el, 'kpi-value')).toBe('—');
    expect(text(el, 'kpi-change')).toBe('No previous data');
  });

  it('shows a skeleton while loading', () => {
    const el = render(null, true);
    expect(el.querySelector('[data-testid="kpi-skeleton"]')).not.toBeNull();
    expect(el.querySelector('[data-testid="kpi-value"]')).toBeNull();
  });
});
