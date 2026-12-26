// 集团业务诊断 - 防抖 hook（提案 §4.3）
// 用途：搜索框、筛选条件输入防抖
// 用法：
//   const [keyword, setKeyword] = useState('');
//   const debounced = useDebounce(keyword, 300);
//   useEffect(() => { fetch(debounced); }, [debounced]);
import { useEffect, useState } from 'react';

/**
 * 通用防抖 hook：延迟更新 value 直到 delay ms 内没有新值。
 *
 * @param value 原始值（任意类型）
 * @param delay 防抖时长（ms），传 0 表示不防抖
 * @returns 防抖后的值
 */
export function useDebounce<T>(value: T, delay: number): T {
  const [debounced, setDebounced] = useState<T>(value);

  useEffect(() => {
    if (delay <= 0) {
      setDebounced(value);
      return undefined;
    }
    const id = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(id);
  }, [value, delay]);

  return debounced;
}

export default useDebounce;
