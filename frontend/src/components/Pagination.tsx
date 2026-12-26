// 集团业务诊断 - 通用分页组件（提案 §4.2）
// 用途：审计日志 / 知识列表 / 规则列表 等大数据列表分页
// 关键：
//   1) total/pageSize 变化自动重算 totalPages
//   2) onChange(page, pageSize) 上抛
//   3) 受控组件（current 由父组件管理）
//   4) 极简展示：上一页 / 下一页 + 页码 + 跳转 + 每页大小
import { memo, useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

export interface PaginationProps {
  /** 当前页（1-based） */
  current: number;
  /** 总条数 */
  total: number;
  /** 每页条数 */
  pageSize: number;
  /** 页码 / 每页大小变化回调 */
  onChange: (page: number, pageSize: number) => void;
  /** 每页大小可选值；不传则只显示当前 pageSize，不提供切换 */
  pageSizeOptions?: number[];
  /** 紧凑模式（仅 上一页/下一页 + 当前页/总页） */
  compact?: boolean;
}

/** 计算总页数（至少 1） */
function calcTotalPages(total: number, pageSize: number): number {
  if (total <= 0 || pageSize <= 0) return 1;
  return Math.max(1, Math.ceil(total / pageSize));
}

export const Pagination = memo(function Pagination({
  current,
  total,
  pageSize,
  onChange,
  pageSizeOptions,
  compact = false,
}: PaginationProps) {
  const totalPages = calcTotalPages(total, pageSize);
  const hasSizeOptions = !compact && pageSizeOptions && pageSizeOptions.length > 0;

  // 输入跳转页码（受控草稿）
  const [jumpInput, setJumpInput] = useState<string>(String(current));

  // current 变化时同步输入框
  useEffect(() => {
    setJumpInput(String(current));
  }, [current]);

  // 边界处理
  const safePage = Math.min(Math.max(1, current), totalPages);
  const canPrev = safePage > 1;
  const canNext = safePage < totalPages;

  const goPage = (page: number) => {
    const target = Math.min(Math.max(1, page), totalPages);
    if (target !== safePage) onChange(target, pageSize);
  };

  const handleJump = () => {
    const n = Number(jumpInput);
    if (Number.isFinite(n) && n >= 1 && n <= totalPages) {
      goPage(n);
    } else {
      // 回滚
      setJumpInput(String(safePage));
    }
  };

  const handleSizeChange = (newSize: number) => {
    if (newSize === pageSize) return;
    // 保持 current 数据范围：跳转到包含当前第一项的页
    const firstItemIdx = (safePage - 1) * pageSize; // 0-based
    const newPage = Math.floor(firstItemIdx / newSize) + 1;
    onChange(newPage, newSize);
  };

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600">
      {/* 左侧摘要 */}
      <div>
        {`共 ${total} 条 · 第 ${safePage}/${totalPages} 页`}
      </div>

      {/* 右侧操作 */}
      <div className="flex items-center gap-1.5">
        {/* 上一页 */}
        <button
          type="button"
          onClick={() => goPage(safePage - 1)}
          disabled={!canPrev}
          className="inline-flex items-center gap-0.5 px-2 py-1 border border-slate-300 rounded bg-white text-slate-700 hover:bg-slate-50 transition disabled:opacity-40 disabled:cursor-not-allowed"
          aria-label="上一页"
        >
          <ChevronLeft className="h-3.5 w-3.5" />
          上一页
        </button>

        {/* 页码跳转（compact 模式隐藏） */}
        {!compact && (
          <div className="flex items-center gap-1">
            <input
              type="number"
              min={1}
              max={totalPages}
              value={jumpInput}
              onChange={(e) => setJumpInput(e.target.value)}
              onBlur={handleJump}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  handleJump();
                }
              }}
              className="w-12 px-1.5 py-1 border border-slate-300 rounded text-center text-xs focus:outline-none focus:ring-1 focus:ring-blue-500"
              aria-label="跳转到页码"
            />
            <span className="text-slate-500">/ {totalPages}</span>
          </div>
        )}

        {/* 下一页 */}
        <button
          type="button"
          onClick={() => goPage(safePage + 1)}
          disabled={!canNext}
          className="inline-flex items-center gap-0.5 px-2 py-1 border border-slate-300 rounded bg-white text-slate-700 hover:bg-slate-50 transition disabled:opacity-40 disabled:cursor-not-allowed"
          aria-label="下一页"
        >
          下一页
          <ChevronRight className="h-3.5 w-3.5" />
        </button>

        {/* 每页大小 */}
        {hasSizeOptions && (
          <select
            value={pageSize}
            onChange={(e) => handleSizeChange(Number(e.target.value))}
            className="ml-1 px-1.5 py-1 border border-slate-300 rounded bg-white text-xs focus:outline-none focus:ring-1 focus:ring-blue-500"
            aria-label="每页条数"
          >
            {pageSizeOptions!.map((n) => (
              <option key={n} value={n}>
                {n} / 页
              </option>
            ))}
          </select>
        )}
      </div>
    </div>
  );
});

export default Pagination;
