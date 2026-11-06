"use client";

import { useEffect, useMemo, useState } from "react";

import { pageRows } from "./applyPrefs";
import { DEFAULT_TABLE_PAGE_SIZE, type TablePageSize } from "./types";

/** Client-side page slice for any list/table that already holds its rows. */
export function usePagedList<T>(
  rows: readonly T[],
  pageSize: TablePageSize = DEFAULT_TABLE_PAGE_SIZE,
) {
  const [pageIndex, setPageIndex] = useState(0);

  useEffect(() => {
    setPageIndex(0);
  }, [pageSize, rows.length]);

  const paging = useMemo(
    () => pageRows(rows, pageIndex, pageSize),
    [pageIndex, pageSize, rows],
  );

  useEffect(() => {
    if (paging.pageIndex !== pageIndex) setPageIndex(paging.pageIndex);
  }, [pageIndex, paging.pageIndex]);

  return {
    pageRows: paging.pageRows,
    pageIndex: paging.pageIndex,
    pageCount: paging.pageCount,
    pageSize,
    setPageIndex,
    total: rows.length,
  };
}
