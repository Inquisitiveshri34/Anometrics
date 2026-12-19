import { TestBed } from '@angular/core/testing';
import { ToastService } from '../../../core/toast-service';
import { ToastHost } from './toast-host';

describe('ToastHost', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('announces errors as alerts and confirmations as status, with a success style', () => {
    const fixture = TestBed.createComponent(ToastHost);
    const toasts = TestBed.inject(ToastService);
    toasts.show('Could not save');
    toasts.success('Settings saved');
    fixture.detectChanges();
    const items = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll<HTMLElement>('[data-testid="toast"]'),
    );
    expect(items.map((el) => el.getAttribute('role'))).toEqual(['alert', 'status']);
    expect(items.map((el) => el.classList.contains('success'))).toEqual([false, true]);
  });
});
