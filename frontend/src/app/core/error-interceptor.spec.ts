import { HttpClient, HttpContext, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ERROR_IS_HANDLED, NOT_FOUND_IS_HANDLED, errorInterceptor } from './error-interceptor';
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

  it('shows the generic message for a non-JSON body', () => {
    fail('<html>Bad Gateway</html>', 502);
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something went wrong.']);
  });

  it('shows the generic message for an empty body', () => {
    fail('', 503);
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something went wrong.']);
  });

  it('shows the generic message when detail is blank and there is no title', () => {
    fail({ detail: '  ' });
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something went wrong.']);
  });

  it('shows the generic message for a JSON body that is not an object', () => {
    fail('null');
    fail('42', 500);
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something went wrong.']);
  });

  it('shows the generic message for a network failure (status 0)', () => {
    http.get('/x').subscribe({ error: () => undefined });
    controller.expectOne('/x').error(new ProgressEvent('error'));
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Something went wrong.']);
  });

  it('parses a problem+json body delivered as text', () => {
    fail('{"detail":"Readable detail."}', 500);
    expect(toasts.toasts().map((t) => t.message)).toEqual(['Readable detail.']);
  });

  it('does not toast successful responses', () => {
    http.get('/x').subscribe();
    controller.expectOne('/x').flush({});
    expect(toasts.toasts()).toEqual([]);
  });

  describe('requests whose page handles 404 itself', () => {
    const context = () => new HttpContext().set(NOT_FOUND_IS_HANDLED, true);

    it('does not toast a 404', () => {
      http.get('/x', { context: context() }).subscribe({ error: () => undefined });
      controller.expectOne('/x').flush({ title: 'Not found' }, { status: 404, statusText: 'x' });
      expect(toasts.toasts()).toEqual([]);
    });

    it('still toasts other errors', () => {
      http.get('/x', { context: context() }).subscribe({ error: () => undefined });
      controller.expectOne('/x').flush({ title: 'Boom' }, { status: 500, statusText: 'x' });
      expect(toasts.toasts().map((t) => t.message)).toEqual(['Boom']);
    });

    it('still toasts a 404 on ordinary requests', () => {
      http.get('/x').subscribe({ error: () => undefined });
      controller.expectOne('/x').flush({ title: 'Not found' }, { status: 404, statusText: 'x' });
      expect(toasts.toasts().map((t) => t.message)).toEqual(['Not found']);
    });
  });

  describe('requests whose caller shows its own error', () => {
    const context = () => new HttpContext().set(ERROR_IS_HANDLED, true);

    it.each([404, 409, 422, 500, 503])('does not toast a %i', (status) => {
      http.put('/x', {}, { context: context() }).subscribe({ error: () => undefined });
      controller.expectOne('/x').flush({ title: 'Boom' }, { status, statusText: 'x' });
      expect(toasts.toasts()).toEqual([]);
    });

    it('keeps the generic toast on requests without the flag', () => {
      http.put('/x', {}).subscribe({ error: () => undefined });
      controller.expectOne('/x').flush({ title: 'Boom' }, { status: 500, statusText: 'x' });
      expect(toasts.toasts().map((t) => t.message)).toEqual(['Boom']);
    });
  });
});
