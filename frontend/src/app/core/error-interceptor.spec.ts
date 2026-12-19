import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { errorInterceptor } from './error-interceptor';
import { ToastService } from './toast-service';

describe('errorInterceptor', () => {
  let http: HttpClient;
  let controller: HttpTestingController;
  let toasts: ToastService;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(withInterceptors([errorInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    controller = TestBed.inject(HttpTestingController);
    toasts = TestBed.inject(ToastService);
  });

  function fail(body: string | object, status = 500): void {
    let caught = false;
    http.get('/x').subscribe({ error: () => (caught = true) });
    controller.expectOne('/x').flush(body, { status, statusText: 'Error' });
    expect(caught).toBe(true);
  }

  it('shows the problem detail', () => {
    fail({ title: 'Server error', detail: 'Something broke.' });
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something broke.']);
  });

  it('falls back to the title', () => {
    fail({ title: 'Server error' });
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Server error']);
  });

  it('falls back to a generic message', () => {
    fail('not json');
    fail({ detail: '  ' });
    expect(toasts.toasts().map((t) => t.message)).toEqual([
      'Something went wrong.',
      'Something went wrong.',
    ]);
  });

  it('does not toast successful responses', () => {
    http.get('/x').subscribe();
    controller.expectOne('/x').flush({});
    expect(toasts.toasts()).toEqual([]);
  });
});
