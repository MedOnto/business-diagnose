import { beforeEach, describe, expect, it, vi } from 'vitest';
import { get, post } from '../http';
import { runs } from './runs';

vi.mock('../http', () => ({ get: vi.fn(), post: vi.fn() }));

beforeEach(() => {
  vi.resetAllMocks();
});

describe('diagnostic run requests', () => {
  it('submits the idempotency key and keeps the returned run ID', async () => {
    const request = { project_version_id: 'version-1', period: '2026-05', idempotency_key: 'submit-1' };
    const submission = { run_id: 'run-1', status: 'COMPLETED' };
    vi.mocked(post).mockResolvedValue(submission);

    await expect(runs.create(request)).resolves.toEqual(submission);
    expect(post).toHaveBeenCalledWith('/runs/diagnostic-runs', request);
  });

  it('returns the completed retry and reads its details by the new ID', async () => {
    vi.mocked(post).mockResolvedValue({ run_id: 'retry-1', status: 'COMPLETED' });
    vi.mocked(get).mockResolvedValue({ id: 'retry-1', status: 'COMPLETED', progress: 100 });

    const retry = await runs.retry('failed-1');
    await expect(runs.get(retry.run_id)).resolves.toMatchObject({ id: 'retry-1', progress: 100 });
    expect(post).toHaveBeenCalledWith('/runs/diagnostic-runs/failed-1:retry');
    expect(get).toHaveBeenCalledWith('/runs/diagnostic-runs/retry-1');
  });

  it('preserves a deterministic diagnosis failure for the run list', async () => {
    const failure = { run_id: 'run-2', status: 'FAILED' };
    vi.mocked(post).mockResolvedValue(failure);

    await expect(runs.create({
      project_version_id: 'version-2', period: '2026-05', idempotency_key: 'submit-2',
    })).resolves.toEqual(failure);
  });
});
