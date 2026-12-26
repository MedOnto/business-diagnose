// 集团业务诊断 - 信号趋势图组件
// 使用 Recharts 堆叠柱状图展示 4 种灯色的分布趋势
import { memo, useMemo } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export interface SignalChartData {
  period: string;
  green: number;
  yellow: number;
  red: number;
  black: number;
}

export interface SignalChartProps {
  data: SignalChartData[];
  height?: number;
}

// 灯色十六进制值
const COLORS = {
  green: '#10b981',
  yellow: '#f59e0b',
  red: '#ef4444',
  black: '#1e293b',
} as const;

// Tooltip 内容渲染
function ChartTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ name: string; value: number; color: string }>;
  label?: string;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="bg-white border border-slate-200 rounded-md shadow-md px-3 py-2 text-xs">
      <div className="font-medium text-slate-700 mb-1">{label}</div>
      {payload.map((entry) => (
        <div key={entry.name} className="flex items-center gap-2 text-slate-600">
          <span
            className="inline-block h-2 w-2 rounded-full"
            style={{ backgroundColor: entry.color }}
          />
          <span>{entry.name}</span>
          <span className="ml-auto font-medium">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

// 信号趋势堆叠柱状图
export const SignalChart = memo(function SignalChart({
  data,
  height = 300,
}: SignalChartProps) {
  // 灯色图例文本
  const legendLabels = useMemo(
    () => ({
      green: '绿',
      yellow: '黄',
      red: '红',
      black: '黑',
    }),
    []
  );

  // 数据 memo 化，避免父组件重渲染时触发图表重计算
  const memoizedData = useMemo(() => data, [data]);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={memoizedData} margin={{ top: 16, right: 16, bottom: 8, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
        <XAxis
          dataKey="period"
          tick={{ fontSize: 12, fill: '#64748b' }}
          axisLine={{ stroke: '#cbd5e1' }}
          tickLine={false}
        />
        <YAxis
          tick={{ fontSize: 12, fill: '#64748b' }}
          axisLine={false}
          tickLine={false}
          allowDecimals={false}
        />
        <Tooltip content={<ChartTooltip />} cursor={{ fill: 'rgba(148, 163, 184, 0.1)' }} />
        <Legend
          wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
          formatter={(value: unknown) => {
            const key = value as keyof typeof legendLabels;
            return legendLabels[key] ?? String(value);
          }}
        />
        <Bar dataKey="green" name="green" stackId="color" fill={COLORS.green} />
        <Bar dataKey="yellow" name="yellow" stackId="color" fill={COLORS.yellow} />
        <Bar dataKey="red" name="red" stackId="color" fill={COLORS.red} />
        <Bar dataKey="black" name="black" stackId="color" fill={COLORS.black} />
      </BarChart>
    </ResponsiveContainer>
  );
});
