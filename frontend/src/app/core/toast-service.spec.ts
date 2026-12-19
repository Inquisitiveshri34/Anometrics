import { TestBed } from '@angular/core/testing';
import { TOAST_LIFETIME_MS, ToastService } from './toast-service';

describe('ToastService', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('auto-dismisses after ten seconds', () => {
    const toasts = TestBed.inject(ToastService);
    toasts.show('hello');
    expect(toasts.toasts()).toHaveLength(1);
    vi.advanceTimersByTime(TOAST_LIFETIME_MS - 1);
    expect(toasts.toasts()).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(toasts.toasts()).toHaveLength(0);
  });

  it('keeps a toast for at least eight seconds', () => {
    expect(TOAST_LIFETIME_MS).toBeGreaterThanOrEqual(8000);
  });

  it('does not stack identical messages', () => {
    const toasts = TestBed.inject(ToastService);
    toasts.show('same');
    toasts.show('same');
    expect(toasts.toasts()).toHaveLength(1);
  });

  it('dismisses one toast by id', () => {
    const toasts = TestBed.inject(ToastService);
    toasts.show('a');
    toasts.show('b');
    toasts.dismiss(toasts.toasts()[0].id);
    expect(toasts.toasts().map((t) => t.message)).toEqual(['b']);
  });
});

describe('ToastService kinds', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('shows errors as `error` and confirmations as `success`', () => {
    const toasts = TestBed.inject(ToastService);
    toasts.show('Something failed');
    toasts.success('Saved');
    expect(toasts.toasts().map((t) => t.kind)).toEqual(['error', 'success']);
  });

  it('does not merge an error and a success with the same words', () => {
    const toasts = TestBed.inject(ToastService);
    toasts.show('Done');
    toasts.success('Done');
    expect(toasts.toasts()).toHaveLength(2);
  });
});
