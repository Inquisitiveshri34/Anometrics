import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { authInterceptor } from './auth-interceptor';
import { AuthSession } from './auth-session';

const USER = { id: 'u1', email: 'meera@example.com', is_admin: false };
const EXPIRED = { title: 'Token expired', status: 401, code: 'TOKEN_EXPIRED' };
const UNAUTH = { title: 'Please sign in', status: 401, code: 'UNAUTHENTICATED' };
const login = (token: string) => ({
  access_token: token,
  token_type: 'Bearer',
  expires_in: 900,
  user: USER,
});

describe('authInterceptor', () => {
  let http: HttpClient;
  let controller: HttpTestingController;
  let session: AuthSession;
  let router: Router;
  let navigate: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpClient);
    controller = TestBed.inject(HttpTestingController);
    session = TestBed.inject(AuthSession);
    router = TestBed.inject(Router);
    navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    session.accessToken.set('old');
    session.user.set(USER);
  });

  afterEach(() => controller.verify());

  it('adds the bearer token to API calls', () => {
    http.get('/api/v1/accounts').subscribe();
    const req = controller.expectOne('/api/v1/accounts');
    expect(req.request.headers.get('Authorization')).toBe('Bearer old');
    req.flush({});
  });

  it('does not add the token to the auth endpoints or to other URLs', () => {
    http.post('/api/v1/auth/login', {}).subscribe();
    expect(controller.expectOne('/api/v1/auth/login').request.headers.has('Authorization')).toBe(
      false,
    );
    http.get('/assets/x.json').subscribe();
    expect(controller.expectOne('/assets/x.json').request.headers.has('Authorization')).toBe(false);
  });

  it('refreshes once on TOKEN_EXPIRED and retries the call with the new token', () => {
    let result: unknown;
    http.get('/api/v1/accounts').subscribe((value) => (result = value));
    controller
      .expectOne('/api/v1/accounts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });

    const refresh = controller.expectOne('/api/v1/auth/refresh');
    expect(refresh.request.headers.get('X-Requested-With')).toBe('anometrics');
    refresh.flush(login('new'));

    const retry = controller.expectOne('/api/v1/accounts');
    expect(retry.request.headers.get('Authorization')).toBe('Bearer new');
    retry.flush({ ok: true });
    expect(result).toEqual({ ok: true });
    expect(session.accessToken()).toBe('new');
  });

  it('retries exactly once: a second TOKEN_EXPIRED goes to the login page', () => {
    let failed = false;
    http.get('/api/v1/accounts').subscribe({ error: () => (failed = true) });
    controller
      .expectOne('/api/v1/accounts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });
    controller.expectOne('/api/v1/auth/refresh').flush(login('new'));
    controller
      .expectOne('/api/v1/accounts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });

    controller.expectNone('/api/v1/auth/refresh'); // no second refresh, no second retry
    controller.expectNone('/api/v1/accounts');
    expect(failed).toBe(true);
    expect(navigate).toHaveBeenCalledWith(['/login'], { queryParams: { next: router.url } });
    expect(session.isSignedIn()).toBe(false);
  });

  it('goes to the login page when the refresh fails', () => {
    let failed = false;
    http.get('/api/v1/accounts').subscribe({ error: () => (failed = true) });
    controller
      .expectOne('/api/v1/accounts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });
    controller
      .expectOne('/api/v1/auth/refresh')
      .flush(UNAUTH, { status: 401, statusText: 'Unauthorized' });
    expect(failed).toBe(true);
    expect(navigate).toHaveBeenCalledOnce();
    expect(session.isSignedIn()).toBe(false);
  });

  it('shares one refresh between calls that expire together', () => {
    http.get('/api/v1/accounts').subscribe();
    http.get('/api/v1/alerts').subscribe();
    controller
      .expectOne('/api/v1/accounts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });
    controller
      .expectOne('/api/v1/alerts')
      .flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });
    controller.expectOne('/api/v1/auth/refresh').flush(login('new'));
    controller.expectOne('/api/v1/accounts').flush({});
    controller.expectOne('/api/v1/alerts').flush({});
  });

  it('retries with the newer token, without refreshing, if another call already refreshed', () => {
    http.get('/api/v1/accounts').subscribe();
    const first = controller.expectOne('/api/v1/accounts');
    session.accessToken.set('newer'); // refreshed by a parallel call while this one was in flight
    first.flush(EXPIRED, { status: 401, statusText: 'Unauthorized' });
    controller.expectNone('/api/v1/auth/refresh');
    const retry = controller.expectOne('/api/v1/accounts');
    expect(retry.request.headers.get('Authorization')).toBe('Bearer newer');
    retry.flush({});
  });

  it('sends other 401s straight to the login page without refreshing', () => {
    http.get('/api/v1/accounts').subscribe({ error: () => undefined });
    controller
      .expectOne('/api/v1/accounts')
      .flush(UNAUTH, { status: 401, statusText: 'Unauthorized' });
    controller.expectNone('/api/v1/auth/refresh');
    expect(navigate).toHaveBeenCalledOnce();
  });

  it('passes other errors through untouched', () => {
    let status = 0;
    http.get('/api/v1/accounts').subscribe({ error: (e) => (status = e.status) });
    controller.expectOne('/api/v1/accounts').flush({}, { status: 404, statusText: 'Not Found' });
    expect(status).toBe(404);
    expect(navigate).not.toHaveBeenCalled();
    expect(session.isSignedIn()).toBe(true);
  });
});

describe('authInterceptor and scope errors', () => {
  it('never signs the user out or redirects for a 404 or 403 on a resource', () => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    const http = TestBed.inject(HttpClient);
    const controller = TestBed.inject(HttpTestingController);
    const session = TestBed.inject(AuthSession);
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate').mockResolvedValue(true);
    session.accessToken.set('tok');
    session.user.set(USER);

    for (const status of [404, 403]) {
      let seen = 0;
      http.get('/api/v1/alerts/other-users-alert').subscribe({ error: (e) => (seen = e.status) });
      controller
        .expectOne('/api/v1/alerts/other-users-alert')
        .flush({ code: 'NOT_FOUND' }, { status, statusText: 'x' });
      expect(seen).toBe(status);
    }
    controller.expectNone('/api/v1/auth/refresh');
    expect(navigate).not.toHaveBeenCalled();
    expect(session.isSignedIn()).toBe(true);
    controller.verify();
  });
});
