import { describe, it, expect, vi, beforeEach } from 'vitest';
import { cases } from './cases';
import { get, post } from '../http';

// 契约测试：验证 api.ts 按域拆分后，cases 域发出的请求 URL / 参数 / 报文
// 与拆分前（原 api.ts 中的 const case / const cases）完全一致，防止回归。
vi.mock('../http', () => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  patch: vi.fn(),
  del: vi.fn(),
}));

const mockGet = vi.mocked(get);
const mockPost = vi.mocked(post);

describe('services/domains/cases', () => {
  beforeEach(() => {
    mockGet.mockReset();
    mockPost.mockReset();
  });

  it('list 使用 GET /cases/cases 并透传 params', async () => {
    const params = { color: 'RED', page: 1 };
    mockGet.mockResolvedValue({ items: [{ id: 'c1' }], total: 1, page: 1, size: 1 });
    const r = await cases.list(params);
    expect(mockGet).toHaveBeenCalledWith('/cases/cases', { params });
    expect(r).toEqual({ items: [{ id: 'c1' }], total: 1, page: 1, size: 1 });
  });

  it('get 拼接 case id 到 URL 路径', async () => {
    mockGet.mockResolvedValue({ id: 'c42' });
    const r = await cases.get('c42');
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/c42');
    expect(r).toEqual({ id: 'c42' });
  });

  it('evidence 命中 /:id/evidence 子路径', async () => {
    mockGet.mockResolvedValue({ id: 'e1' });
    await cases.evidence('c7');
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/c7/evidence');
  });

  it('publish 使用 POST 动作后缀 :publish', async () => {
    mockPost.mockResolvedValue({ id: 'c7', status: 'published' });
    await cases.publish('c7');
    expect(mockPost).toHaveBeenCalledWith('/cases/cases/c7:publish');
  });

  it('createAppeal 发送 payload 到 /:id/appeals', async () => {
    const payload = { reason: '数据有误' };
    mockPost.mockResolvedValue({ id: 'a1' });
    await cases.createAppeal('c7', payload);
    expect(mockPost).toHaveBeenCalledWith('/cases/cases/c7/appeals', payload);
  });

  it('createPlan 发送 payload 到 /:id/improvement-plans', async () => {
    const payload = { case_id: 'c7', smart_goal: '提升达标率' };
    mockPost.mockResolvedValue({ id: 'p1' });
    await cases.createPlan('c7', payload);
    expect(mockPost).toHaveBeenCalledWith('/cases/cases/c7/improvement-plans', payload);
  });

  it('review 使用 POST 动作后缀 :review', async () => {
    const payload = { decision: 'approve' };
    mockPost.mockResolvedValue({ id: 'c7' });
    await cases.review('c7', payload);
    expect(mockPost).toHaveBeenCalledWith('/cases/cases/c7:review', payload);
  });

  it('manualLabel 发送 ManualLabelRequest 到 :manual-label', async () => {
    const payload: import('@/types').ManualLabelRequest = { color: 'GREEN', signal_id: 's1' };
    mockPost.mockResolvedValue({ case_id: 'c7', manual_color: 'GREEN', manual_decided_by: 'bob' });
    await cases.manualLabel('c7', payload);
    expect(mockPost).toHaveBeenCalledWith('/cases/cases/c7:manual-label', payload);
  });

  it('comparison 命中 /:id/comparison', async () => {
    mockGet.mockResolvedValue({ id: 'cmp1' });
    await cases.comparison('c7');
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/c7/comparison');
  });

  it('reportSections 命中 /:id/report-sections', async () => {
    mockGet.mockResolvedValue({ sections: [] });
    await cases.reportSections('c7');
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/c7/report-sections');
  });

  it('crossDomainFindings 使用 GET /cases/cases/cross-domain-findings 并透传 params', async () => {
    const params = { subject_id: 's1', finding_type: 'root_cause' };
    mockGet.mockResolvedValue({ items: [], total: 0 });
    await cases.crossDomainFindings(params);
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/cross-domain-findings', { params });
  });

  it('myCards 使用 GET /cases/cases/my-cards 并透传可选 color', async () => {
    mockGet.mockResolvedValue({ items: [{ id: 'mc1' }], total: 1, page: 1, size: 1 });
    await cases.myCards({ color: 'YELLOW' });
    expect(mockGet).toHaveBeenCalledWith('/cases/cases/my-cards', { params: { color: 'YELLOW' } });
  });

  it('appeals.list 使用 GET /cases/appeals/list 并透传分页参数', async () => {
    mockGet.mockResolvedValue({ items: [], total: 0, page: 1, size: 10, tab: 'pending' });
    await cases.appeals.list({ tab: 'pending', page: 1, size: 10 });
    expect(mockGet).toHaveBeenCalledWith('/cases/appeals/list', {
      params: { tab: 'pending', page: 1, size: 10 },
    });
  });

  it('appeals.detail 命中 /cases/appeals/list/:id', async () => {
    mockGet.mockResolvedValue({ id: 'a1' });
    await cases.appeals.detail('a1');
    expect(mockGet).toHaveBeenCalledWith('/cases/appeals/list/a1');
  });

  it('plans.list 使用 GET /cases/plans/list 并透传 tab', async () => {
    mockGet.mockResolvedValue({ items: [], total: 0, page: 1, size: 10, tab: 'mine' });
    await cases.plans.list({ tab: 'mine', page: 1, size: 10 });
    expect(mockGet).toHaveBeenCalledWith('/cases/plans/list', {
      params: { tab: 'mine', page: 1, size: 10 },
    });
  });

  it('plans.detail 命中 /cases/plans/list/:id', async () => {
    mockGet.mockResolvedValue({ id: 'p1' });
    await cases.plans.detail('p1');
    expect(mockGet).toHaveBeenCalledWith('/cases/plans/list/p1');
  });
});
