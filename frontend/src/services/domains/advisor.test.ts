import { describe, it, expect, vi, beforeEach } from 'vitest';
import { advisor } from './advisor';
import { post, get } from '../http';

// 契约测试：验证 advisor 域（v2 AI 顾问 5 Skill）的请求契约在按域拆分后保持不变。
vi.mock('../http', () => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  patch: vi.fn(),
  del: vi.fn(),
}));

const mockPost = vi.mocked(post);
const mockGet = vi.mocked(get);

describe('services/domains/advisor', () => {
  beforeEach(() => {
    mockPost.mockReset();
    mockGet.mockReset();
  });

  it('metric 发送 AdvisorRequest 到 POST /advisor/metric', async () => {
    const payload = { intent: 'metric', user_input: '新增一个达标率指标' };
    mockPost.mockResolvedValue({ draft: 'x' });
    await advisor.metric(payload);
    expect(mockPost).toHaveBeenCalledWith('/advisor/metric', payload);
  });

  it('rule 发送 AdvisorRequest 到 POST /advisor/rule', async () => {
    const payload = { intent: 'rule', user_input: '写一条招待费阈值规则' };
    mockPost.mockResolvedValue({ draft: 'y' });
    await advisor.rule(payload);
    expect(mockPost).toHaveBeenCalledWith('/advisor/rule', payload);
  });

  it('strategy 发送 AdvisorRequest 到 POST /advisor/strategy', async () => {
    const payload = { intent: 'strategy', user_input: '生成整改策略' };
    mockPost.mockResolvedValue({ draft: 'z' });
    await advisor.strategy(payload);
    expect(mockPost).toHaveBeenCalledWith('/advisor/strategy', payload);
  });

  it('reportNarrate 发送 AdvisorRequest 到 POST /advisor/report-narrate', async () => {
    const payload = { intent: 'report', user_input: '', run_id: 'r1' };
    mockPost.mockResolvedValue({ draft: 't' });
    await advisor.reportNarrate(payload);
    expect(mockPost).toHaveBeenCalledWith('/advisor/report-narrate', payload);
  });

  it('caseExplain 发送 AdvisorRequest 到 POST /advisor/case-explain', async () => {
    const payload = { intent: 'case', user_input: '', case_id: 'c1' };
    mockPost.mockResolvedValue({ draft: 'u' });
    await advisor.caseExplain(payload);
    expect(mockPost).toHaveBeenCalledWith('/advisor/case-explain', payload);
  });

  it('listSkills 使用 GET /advisor/skills', async () => {
    mockGet.mockResolvedValue({ skills: {}, count: 5 });
    await advisor.listSkills();
    expect(mockGet).toHaveBeenCalledWith('/advisor/skills');
  });
});
