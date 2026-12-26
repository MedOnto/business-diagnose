// 业务验收页通俗说明卡
// 用于在每个验收页顶部展示"给谁看 / 什么时候看 / 看完做什么决定"，
// 让业务用户一眼明白这页是干什么的。

import { Calendar, Eye, Lightbulb, Users } from 'lucide-react';

interface ExplainerCardProps {
  /** page.*.explain.* 的 i18n key 前缀，传 string 时如 key 缺失自动回退到默认说明 */
  pageKey:
    | 'pilot_readiness'
    | 'three_layer_coverage'
    | 'pdca_monitor'
    | 'knowledge_hub'
    | 'rollout_assessment'
    | 'cross_tenant'
    | 'appeals'
    | 'plans'
    | 'one_one_one'
    | 'workflows'
    | 'data_quality'
    | 'cases'
    | 'audit'
    | 'domain_governance'
    | 'causal_analysis';
  /** 可选：相关里程碑之间的下一步跳转描述 */
  nextStep?: { label: string; path: string };
}

export function ExplainerCard({ nextStep }: ExplainerCardProps) {
  // 缺失时回退到通用说明
  const who = '所有相关业务/治理角色';
  const when = '需要快速了解本页用途时';
  const decide = '判断下一步是否继续操作或跳转';

  return (
    <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <Item
          icon={<Users className="h-4 w-4" />}
          label="给谁看"
          value={who}
        />
        <Item
          icon={<Calendar className="h-4 w-4" />}
          label="什么时候看"
          value={when}
        />
        <Item
          icon={<Lightbulb className="h-4 w-4" />}
          label="看完做什么决定"
          value={decide}
        />
      </div>
      {nextStep && (
        <div className="mt-3 pt-3 border-t border-blue-200/60 text-xs text-slate-600 flex items-center gap-2">
          <Eye className="h-3.5 w-3.5 text-blue-500" />
          <span>下一步：</span>
          <a
            href={nextStep.path}
            className="text-blue-600 hover:underline font-medium"
          >
            {nextStep.label}
          </a>
        </div>
      )}
    </div>
  );
}

function Item({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-start gap-2">
      <div className="text-blue-600 mt-0.5 shrink-0">{icon}</div>
      <div className="min-w-0">
        <div className="text-2xs text-slate-500 uppercase tracking-wide">
          {label}
        </div>
        <div className="text-sm text-slate-800 mt-0.5">{value}</div>
      </div>
    </div>
  );
}
