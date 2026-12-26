// 一人一院 / 岗位特异化知识库（双前缀 person-journey/person-journey）
import { get } from '../http';

export const personJourney = {
  // 列出有诊断 / 申诉 / 改进数据的人员
  list: (params?: {
    position_code?: string;
    business_line?: string;
    keyword?: string;
    page?: number;
    size?: number;
  }) =>
    get<{
      items: Array<{
        id: string;
        person_code: string;
        name: string;
        position_type: string | null;
        business_line: string | null;
        case_count: number;
        appeal_count: number;
        plan_count: number;
        knowledge_count: number;
        latest_period: string | null;
      }>;
      total: number;
      page: number;
      size: number;
      position_breakdown: Array<{ position_type: string; person_count: number }>;
    }>('/person_journey/person-journey/list', { params }),
  // 个人纵向时间线
  journey: (personId: string) =>
    get<{
      person: {
        id: string;
        person_code: string;
        name: string;
        position_type: string | null;
        business_line: string | null;
        status: string;
        joined_at: string | null;
      };
      summary: {
        total_periods: number;
        total_cases: number;
        total_appeals: number;
        total_plans: number;
        total_knowledge: number;
        approved_appeals: number;
        rejected_appeals: number;
        knowledge_published: number;
        knowledge_candidate: number;
      };
      timeline: Array<{
        period: string;
        case_count: number;
        max_color: string | null;
        appealed: number;
        plan_count: number;
        knowledge_count: number;
        cases: Array<{
          case_id: string;
          status: string;
          system_color: string | null;
          manual_color: string | null;
        }>;
      }>;
      appeals: Array<Record<string, unknown>>;
      plans: Array<Record<string, unknown>>;
      knowledge: Array<Record<string, unknown>>;
      peers: Array<{
        id: string;
        person_code: string;
        name: string;
        case_count: number;
        plan_count: number;
        latest_period: string | null;
      }>;
      distillation: {
        key_actions: string[];
        frequent_appeals: Array<{ status: string; count: number }>;
        frequent_colors: Array<{ color: string; count: number }>;
        knowledge_titles: Array<string | undefined>;
      };
    }>(`/person_journey/person-journey/journey/${personId}`),
  // 岗位矩阵
  positionMatrix: (params?: { business_line?: string }) =>
    get<{
      rows: Array<{
        position_type: string;
        business_line: string;
        person_count: number;
        case_count: number;
        appeal_count: number;
        plan_count: number;
        plan_done: number;
        knowledge_count: number;
        knowledge_published: number;
        appeal_rate: number;
        plan_done_rate: number;
        knowledge_publish_rate: number;
      }>;
      total: number;
      business_line: string | null;
    }>('/person_journey/person-journey/position-matrix', { params }),
};
