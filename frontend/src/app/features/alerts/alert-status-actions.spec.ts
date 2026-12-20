import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { type AlertDetail } from '../../core/api/api-client';
import { errorInterceptor } from '../../core/error-interceptor';
import { ToastService } from '../../core/toast-service';
import { AlertStatusActions, allowedStatuses } from './alert-status-actions';

@Component({
  imports: [AlertStatusActions],
  template: `<app-alert-status-actions
    alertId="a1"
    [status]="status()"
    (changed)="result.set($event)"
  />`,
})
class Host {
  readonly status = signal('open');
  readonly result = signal<AlertDetail | null>(null);
}

describe('AlertStatusActions', () => {
  function setup(status = 'open') {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    const fixture = TestBed.createComponent(Host);
    fixture.componentInstance.status.set(status);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const byId = (id: string) => root.querySelector<HTMLElement>(`[data-testid="${id}"]`);
    return { fixture, root, byId, http: TestBed.inject(HttpTestingController) };
  }

  it('lists the allowed statuses for each current status', () => {
    expect(allowedStatuses('open')).toEqual(['acknowledged', 'dismissed', 'false_positive']);
    expect(allowedStatuses('acknowledged')).toEqual(['dismissed', 'false_positive']);
    expect(allowedStatuses('dismissed')).toEqual([]);
    expect(allowedStatuses('false_positive')).toEqual([]);
    expect(allowedStatuses('retracted')).toEqual([]);
  });

  it('shows every action for an open alert', () => {
    const { byId } = setup('open');
    expect(byId('status-acknowledge')).not.toBeNull();
    expect(byId('status-dismiss')).not.toBeNull();
    expect(byId('status-false-positive')).not.toBeNull();
  });

  it('hides acknowledge once the alert is acknowledged', () => {
    const { byId } = setup('acknowledged');
    expect(byId('status-acknowledge')).toBeNull();
    expect(byId('status-dismiss')).not.toBeNull();
  });

  it('shows no action for a closed alert', () => {
    const { root } = setup('dismissed');
    expect(root.querySelectorAll('button').length).toBe(0);
  });

  it('moves keyboard focus to the note field when the dialog opens', () => {
    const { fixture, root, byId } = setup('open');
    document.body.appendChild(root);
    byId('status-acknowledge')?.click();
    fixture.detectChanges();
    expect(document.activeElement).toBe(byId('status-note'));
    root.remove();
  });

  it('sends the status and note when confirmed, then reports the updated alert', () => {
    const { fixture, byId, http } = setup('open');
    byId('status-acknowledge')?.click();
    fixture.detectChanges();
    const note = byId('status-note') as HTMLTextAreaElement;
    note.value = 'Budget fixed';
    note.dispatchEvent(new Event('input'));
    byId('status-confirm')?.click();

    const req = http.expectOne('/api/v1/alerts/a1');
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ status: 'acknowledged', note: 'Budget fixed' });
    req.flush({ id: 'a1', status: 'acknowledged' });
    fixture.detectChanges();

    expect(fixture.componentInstance.result()?.status).toBe('acknowledged');
    expect(byId('status-note')).toBeNull();
    http.verify();
  });

  it('sends no note when the field is left empty', () => {
    const { fixture, byId, http } = setup('open');
    byId('status-dismiss')?.click();
    fixture.detectChanges();
    byId('status-confirm')?.click();
    const req = http.expectOne('/api/v1/alerts/a1');
    expect(req.request.body).toEqual({ status: 'dismissed', note: null });
    req.flush({ id: 'a1', status: 'dismissed' });
  });

  it('cancel closes the dialog without calling the API', () => {
    const { fixture, byId, http } = setup('open');
    byId('status-acknowledge')?.click();
    fixture.detectChanges();
    byId('status-cancel')?.click();
    fixture.detectChanges();
    expect(byId('status-note')).toBeNull();
    http.verify();
  });
});

describe('AlertStatusActions failures (with the error interceptor)', () => {
  function failWith(status: number, body: object) {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([errorInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    const fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const root = fixture.nativeElement as HTMLElement;
    const byId = (id: string) => root.querySelector<HTMLElement>(`[data-testid="${id}"]`);
    byId('status-acknowledge')?.click();
    fixture.detectChanges();
    byId('status-confirm')?.click();
    TestBed.inject(HttpTestingController)
      .expectOne('/api/v1/alerts/a1')
      .flush(body, { status, statusText: 'x' });
    return TestBed.inject(ToastService)
      .toasts()
      .map((t) => t.message);
  }

  it('shows the server detail of a 409 as the one toast', () => {
    expect(
      failWith(409, {
        code: 'INVALID_STATUS_TRANSITION',
        title: 'That status change is not allowed',
        detail: 'An acknowledged alert cannot be acknowledged again.',
      }),
    ).toEqual(['An acknowledged alert cannot be acknowledged again.']);
  });

  it('shows its own message for a 500, even when the body has a detail', () => {
    expect(failWith(500, { detail: 'Traceback (most recent call last)' })).toEqual([
      'Could not change the alert status. Try again.',
    ]);
  });

  it('shows its own message when a client error has no detail', () => {
    expect(failWith(409, { title: 'Conflict' })).toEqual([
      'Could not change the alert status. Try again.',
    ]);
  });
});
