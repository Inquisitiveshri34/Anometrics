import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { errorInterceptor } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { MuteDialog } from './mute-dialog';

@Component({
  imports: [MuteDialog],
  template: `<app-mute-dialog
    campaignId="c1"
    [mutedUntil]="until()"
    [muteId]="muteId()"
    (changed)="changes.set(changes() + 1)"
  />`,
})
class Host {
  readonly until = signal<string | null>(null);
  readonly muteId = signal<string | null>(null);
  readonly changes = signal(0);
}

describe('MuteDialog', () => {
  function setup(until: string | null = null, muteId: string | null = null) {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const fixture = TestBed.createComponent(Host);
    fixture.componentInstance.until.set(until);
    fixture.componentInstance.muteId.set(muteId);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const byId = (id: string) => root.querySelector<HTMLElement>(`[data-testid="${id}"]`);
    return { fixture, byId, http: TestBed.inject(HttpTestingController) };
  }

  it('offers the four durations', () => {
    const { fixture, byId } = setup();
    byId('mute-button')?.click();
    fixture.detectChanges();
    const options = Array.from(byId('mute-days')?.querySelectorAll('option') ?? []);
    expect(options.map((o) => o.value)).toEqual(['1', '3', '7', '14']);
  });

  it('mutes for the chosen days and then shows the label with an end button', () => {
    const { fixture, byId, http } = setup();
    byId('mute-button')?.click();
    fixture.detectChanges();
    const days = byId('mute-days') as HTMLSelectElement;
    days.value = '3';
    days.dispatchEvent(new Event('change'));
    const reason = byId('mute-reason') as HTMLInputElement;
    reason.value = 'Sale launch';
    reason.dispatchEvent(new Event('input'));
    byId('mute-confirm')?.click();

    const req = http.expectOne('/api/v1/campaigns/c1/mutes');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ days: 3, reason: 'Sale launch' });
    req.flush({
      id: 'm1',
      campaign_id: 'c1',
      starts_at: '2026-01-26T10:00:00Z',
      ends_at: '2026-01-29T10:00:00Z',
      reason: 'Sale launch',
    });
    fixture.detectChanges();

    expect(byId('muted-label')?.textContent).toContain('Muted until 29 Jan 2026');
    expect(byId('mute-end')).not.toBeNull();
    expect(byId('mute-button')?.textContent).toContain('Change mute');
    expect(fixture.componentInstance.changes()).toBe(1);
  });

  it('shows the label from an existing mute and ends it', () => {
    const { fixture, byId, http } = setup('2026-01-29T10:00:00Z', 'm9');
    expect(byId('muted-label')?.textContent).toContain('Muted until');
    byId('mute-end')?.click();
    const req = http.expectOne('/api/v1/campaigns/c1/mutes/m9');
    expect(req.request.method).toBe('DELETE');
    req.flush(null, { status: 204, statusText: 'No Content' });
    fixture.detectChanges();
    expect(byId('muted-label')).toBeNull();
    expect(byId('mute-button')?.textContent).toContain('Mute this campaign');
  });
});

describe('MuteDialog failures (with the error interceptor)', () => {
  function setup(until: string | null = null, muteId: string | null = null) {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([errorInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    const fixture = TestBed.createComponent(Host);
    fixture.componentInstance.until.set(until);
    fixture.componentInstance.muteId.set(muteId);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const byId = (id: string) => root.querySelector<HTMLElement>(`[data-testid="${id}"]`);
    return { fixture, byId, http: TestBed.inject(HttpTestingController) };
  }

  it('shows one toast when muting fails', () => {
    const { fixture, byId, http } = setup();
    byId('mute-button')?.click();
    fixture.detectChanges();
    byId('mute-confirm')?.click();
    http
      .expectOne('/api/v1/campaigns/c1/mutes')
      .flush({ title: 'Server error' }, { status: 500, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Could not mute the campaign. Try again.']);
  });

  it('shows one toast when ending a mute fails', () => {
    const { byId, http } = setup('2026-01-29T10:00:00Z', 'm9');
    byId('mute-end')?.click();
    http
      .expectOne('/api/v1/campaigns/c1/mutes/m9')
      .flush({ title: 'Server error' }, { status: 500, statusText: 'x' });
    expect(
      TestBed.inject(ToastService)
        .toasts()
        .map((t) => t.message),
    ).toEqual(['Could not end the mute. Try again.']);
  });
});
