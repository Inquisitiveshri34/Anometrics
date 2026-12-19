import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, UrlTree, provideRouter, type RouterStateSnapshot } from '@angular/router';
import { type Observable, firstValueFrom } from 'rxjs';
import { authGuard } from './auth-guard';
import { AuthSession } from './auth-session';

const USER = { id: 'u1', email: 'meera@example.com', is_admin: false };

describe('authGuard', () => {
  let controller: HttpTestingController;
  let session: AuthSession;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    controller = TestBed.inject(HttpTestingController);
    session = TestBed.inject(AuthSession);
  });

  afterEach(() => controller.verify());

  const run = (url: string) =>
    TestBed.runInInjectionContext(() => authGuard({} as never, { url } as RouterStateSnapshot)) as
      Observable<boolean | UrlTree> | boolean;

  it('lets a signed-in user through without calling the API', () => {
    session.accessToken.set('token');
    expect(run('/overview')).toBe(true);
    controller.expectNone('/api/v1/auth/refresh');
  });

  it('signs in silently with the refresh cookie on a first load', async () => {
    const result = firstValueFrom(run('/overview') as Observable<boolean>);
    const req = controller.expectOne('/api/v1/auth/refresh');
    expect(req.request.headers.get('X-Requested-With')).toBe('anometrics');
    req.flush({ access_token: 'fresh', token_type: 'Bearer', expires_in: 900, user: USER });
    expect(await result).toBe(true);
    expect(session.accessToken()).toBe('fresh');
    expect(session.user()?.email).toBe('meera@example.com');
  });

  it('redirects to /login with the wanted URL as `next` when there is no session', async () => {
    const result = firstValueFrom(run('/alerts?severity=critical') as Observable<UrlTree>);
    controller
      .expectOne('/api/v1/auth/refresh')
      .flush({ code: 'UNAUTHENTICATED' }, { status: 401, statusText: 'Unauthorized' });
    const tree = await result;
    expect(tree).toBeInstanceOf(UrlTree);
    expect(TestBed.inject(Router).serializeUrl(tree)).toBe(
      '/login?next=%2Falerts%3Fseverity%3Dcritical',
    );
  });

  it('still opens the shell when the server is unreachable or failing (not proof of sign-out)', async () => {
    const network = firstValueFrom(run('/overview') as Observable<boolean>);
    controller.expectOne('/api/v1/auth/refresh').error(new ProgressEvent('error'));
    expect(await network).toBe(true);

    const failing = firstValueFrom(run('/overview') as Observable<boolean>);
    controller
      .expectOne('/api/v1/auth/refresh')
      .flush('Bad Gateway', { status: 502, statusText: 'Bad Gateway' });
    expect(await failing).toBe(true);
  });

  it('redirects on 403 as well', async () => {
    const result = firstValueFrom(run('/overview') as Observable<UrlTree>);
    controller
      .expectOne('/api/v1/auth/refresh')
      .flush({ code: 'CSRF_CHECK_FAILED' }, { status: 403, statusText: 'Forbidden' });
    expect(await result).toBeInstanceOf(UrlTree);
  });
});
