import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { AuthSession, withRefreshLock } from './auth-session';

const USER = { id: 'u1', email: 'meera@example.com', is_admin: false };
const LOGIN = { access_token: 'fresh', token_type: 'Bearer', expires_in: 900, user: USER };

/** A LockManager that runs one callback at a time, as the browser's does across tabs. */
class SerialLocks {
  requests = 0;
  private tail = Promise.resolve();

  request<T>(_name: string, run: () => Promise<T>): Promise<T> {
    this.requests += 1;
    const result = this.tail.then(run, run);
    this.tail = result.then(
      () => undefined,
      () => undefined,
    );
    return result;
  }
}

describe('withRefreshLock', () => {
  it('runs one refresh at a time across tabs', async () => {
    const locks = new SerialLocks();
    const order: string[] = [];
    let release!: () => void;
    const gate = new Promise<void>((resolve) => (release = resolve));
    const first = withRefreshLock(async () => {
      order.push('first:start');
      await gate;
      order.push('first:end');
      return 'one';
    }, locks);
    const second = withRefreshLock(async () => {
      order.push('second:start');
      return 'two';
    }, locks);

    await Promise.resolve();
    expect(order).toEqual(['first:start']);
    release();
    await expect(first).resolves.toBe('one');
    await expect(second).resolves.toBe('two');
    expect(order).toEqual(['first:start', 'first:end', 'second:start']);
    expect(locks.requests).toBe(2);
  });

  it('runs directly when the browser has no Web Locks', async () => {
    await expect(withRefreshLock(async () => 'ok', undefined)).resolves.toBe('ok');
  });
});

describe('AuthSession.refresh', () => {
  let controller: HttpTestingController;
  let session: AuthSession;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    controller = TestBed.inject(HttpTestingController);
    session = TestBed.inject(AuthSession);
  });

  afterEach(() => controller.verify());

  it('shares one request between overlapping calls in a tab', async () => {
    const first = firstValueFrom(session.refresh());
    const second = firstValueFrom(session.refresh());
    controller.expectOne('/api/v1/auth/refresh').flush(LOGIN);
    await expect(first).resolves.toBe('fresh');
    await expect(second).resolves.toBe('fresh');
    controller.expectNone('/api/v1/auth/refresh');
  });
});
