import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { AccountContext } from '../../core/account-context';
import { AuthSession } from '../../core/auth/auth-session';
import { LoginPage, safeNext } from './login-page';

const USER = { id: 'u1', email: 'meera@example.com', is_admin: false };

describe('LoginPage', () => {
  let root: HTMLElement;
  let http: HttpTestingController;
  let harness: RouterTestingHarness;

  async function open(url = '/login'): Promise<void> {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'login', component: LoginPage },
          { path: 'overview', children: [] },
          { path: 'alerts', children: [] },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create(url);
    root = harness.routeNativeElement as HTMLElement;
  }

  const byId = <T extends HTMLElement>(id: string): T =>
    root.querySelector(`[data-testid="${id}"]`) as T;

  function type(email: string, password: string): void {
    const emailInput = byId<HTMLInputElement>('login-email');
    const passwordInput = byId<HTMLInputElement>('login-password');
    emailInput.value = email;
    emailInput.dispatchEvent(new Event('input'));
    passwordInput.value = password;
    passwordInput.dispatchEvent(new Event('input'));
  }

  function submit(): void {
    byId('login-submit').click();
    harness.detectChanges();
  }

  it('has labelled email and password fields and a live error region', async () => {
    await open();
    expect(root.querySelector('label[for="login-email"]')?.textContent).toContain('Email');
    expect(root.querySelector('label[for="login-password"]')?.textContent).toContain('Password');
    expect(byId('login-email').getAttribute('autocomplete')).toBe('username');
    expect(byId('login-password').getAttribute('type')).toBe('password');
    expect(byId('login-error').getAttribute('role')).toBe('alert');
  });

  it('asks for both fields without calling the API', async () => {
    await open();
    submit();
    expect(byId('login-error').textContent).toContain('Enter your email and password');
    type('meera@example.com', '');
    submit();
    expect(byId('login-error').textContent).toContain('Enter your email and password');
    http.expectNone('/api/v1/auth/login');
  });

  it('signs in, clears the previous accounts and goes to the overview', async () => {
    await open();
    const reset = vi.spyOn(TestBed.inject(AccountContext), 'reset');
    type(' meera@example.com ', 'secret-password');
    submit();
    const req = http.expectOne('/api/v1/auth/login');
    expect(req.request.body).toEqual({ email: 'meera@example.com', password: 'secret-password' });
    req.flush({ access_token: 'tok', token_type: 'Bearer', expires_in: 900, user: USER });
    await harness.fixture.whenStable();
    expect(TestBed.inject(AuthSession).accessToken()).toBe('tok');
    expect(reset).toHaveBeenCalled();
    expect(TestBed.inject(Router).url).toBe('/overview');
  });

  it('goes back to the page the user wanted (`next`)', async () => {
    await open('/login?next=%2Falerts');
    type('meera@example.com', 'secret-password');
    submit();
    http
      .expectOne('/api/v1/auth/login')
      .flush({ access_token: 'tok', token_type: 'Bearer', expires_in: 900, user: USER });
    await harness.fixture.whenStable();
    expect(TestBed.inject(Router).url).toBe('/alerts');
  });

  it('shows the API problem for a wrong password and stays on the page', async () => {
    await open();
    type('meera@example.com', 'wrong');
    submit();
    http.expectOne('/api/v1/auth/login').flush(
      {
        title: 'Email or password is incorrect',
        detail: 'Check your email and password and try again.',
        code: 'INVALID_CREDENTIALS',
      },
      { status: 401, statusText: 'Unauthorized' },
    );
    harness.detectChanges();
    expect(byId('login-error').textContent).toContain('Email or password is incorrect');
    expect(byId<HTMLButtonElement>('login-submit').disabled).toBe(false);
    expect(TestBed.inject(Router).url).toBe('/login');
  });

  it('explains a lockout', async () => {
    await open();
    type('meera@example.com', 'whatever');
    submit();
    http
      .expectOne('/api/v1/auth/login')
      .flush(
        { title: 'Too many failed attempts', detail: 'Try again in 10 minutes.' },
        { status: 429, statusText: 'Too Many Requests' },
      );
    harness.detectChanges();
    expect(byId('login-error').textContent).toContain('Too many failed attempts');
  });

  it('shows a generic message when the server cannot be reached', async () => {
    await open();
    type('meera@example.com', 'whatever');
    submit();
    http.expectOne('/api/v1/auth/login').error(new ProgressEvent('error'));
    harness.detectChanges();
    expect(byId('login-error').textContent).toContain('could not sign you in');
  });

  it('ignores a second submit while the first is running', async () => {
    await open();
    type('meera@example.com', 'secret-password');
    submit();
    expect(byId<HTMLButtonElement>('login-submit').disabled).toBe(true);
    submit();
    http.expectOne('/api/v1/auth/login'); // exactly one request
  });
});

describe('safeNext', () => {
  it.each([
    ['/alerts?severity=critical', '/alerts?severity=critical'],
    ['/campaigns/abc', '/campaigns/abc'],
    [null, '/overview'],
    ['', '/overview'],
    ['//evil.example', '/overview'],
    ['/\\evil.example', '/overview'],
    ['https://evil.example', '/overview'],
    ['/login', '/overview'],
    ['/login?next=/alerts', '/overview'],
  ])('%s -> %s', (input, expected) => {
    expect(safeNext(input)).toBe(expected);
  });
});
