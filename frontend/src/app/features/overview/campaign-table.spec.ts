import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { CampaignTable, type CampaignRow, type SortKey } from './campaign-table';

function row(
  name: string,
  cost: number,
  clicks: number,
  conv: number,
  cpa: number | null,
  crit = 0,
): CampaignRow {
  return {
    id: name,
    name,
    status: 'ENABLED',
    cost,
    cost_display: `₹${cost}`,
    clicks,
    conversions: conv,
    cpa,
    cpa_display: cpa === null ? '—' : `₹${cpa}`,
    open_alerts: { critical: crit, warning: 0, info: 0 },
    muted_until: null,
  };
}

const ROWS = [
  row('Beta', 20, 200, 2, 10, 1),
  row('Alpha', 30, 100, 3, null, 0),
  row('Gamma', 10, 300, 1, 5, 3),
];

function setup(rows: CampaignRow[]) {
  TestBed.configureTestingModule({ providers: [provideRouter([])] });
  const fixture = TestBed.createComponent(CampaignTable);
  fixture.componentRef.setInput('campaigns', rows);
  fixture.detectChanges();
  const el = fixture.nativeElement as HTMLElement;
  const names = () =>
    Array.from(el.querySelectorAll('[data-testid="campaign-link"]')).map((a) =>
      a.textContent?.trim(),
    );
  const sort = (key: SortKey) => {
    (el.querySelector(`[data-testid="campaign-sort-${key}"]`) as HTMLButtonElement).click();
    fixture.detectChanges();
  };
  const header = (key: SortKey) =>
    el
      .querySelector(`[data-testid="campaign-sort-${key}"]`)!
      .closest('th')!
      .getAttribute('aria-sort');
  return { el, names, sort, header };
}

describe('CampaignTable', () => {
  const expected: Record<SortKey, [string[], string[]]> = {
    name: [
      ['Alpha', 'Beta', 'Gamma'],
      ['Gamma', 'Beta', 'Alpha'],
    ],
    cost: [
      ['Gamma', 'Beta', 'Alpha'],
      ['Alpha', 'Beta', 'Gamma'],
    ],
    clicks: [
      ['Alpha', 'Beta', 'Gamma'],
      ['Gamma', 'Beta', 'Alpha'],
    ],
    conversions: [
      ['Gamma', 'Beta', 'Alpha'],
      ['Alpha', 'Beta', 'Gamma'],
    ],
    // undefined cost per conversion (Alpha) is always last
    cpa: [
      ['Gamma', 'Beta', 'Alpha'],
      ['Beta', 'Gamma', 'Alpha'],
    ],
    open_alerts: [
      ['Alpha', 'Beta', 'Gamma'],
      ['Gamma', 'Beta', 'Alpha'],
    ],
  };

  for (const key of Object.keys(expected) as SortKey[]) {
    it(`sorts by ${key} both ways`, () => {
      const { names, sort, header } = setup(ROWS);
      expect(header(key)).toBe('none');
      sort(key);
      expect(names()).toEqual(expected[key][0]);
      expect(header(key)).toBe('ascending');
      sort(key);
      expect(names()).toEqual(expected[key][1]);
      expect(header(key)).toBe('descending');
    });
  }

  it('shows an empty state without campaigns', () => {
    const { el } = setup([]);
    expect(el.querySelector('[data-testid="campaign-empty"]')).not.toBeNull();
    expect(el.querySelectorAll('[data-testid="campaign-row"]').length).toBe(0);
  });
});
