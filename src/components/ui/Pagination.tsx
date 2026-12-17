import React from 'react';
import { Button } from './Button';

interface PaginationProps {
  /** Zero-based page. */
  page: number;
  pageSize: number;
  total: number;
  onChange: (page: number) => void;
  label: string;
}

/** Previous/next controls; renders nothing when everything fits on one page. */
export const Pagination: React.FC<PaginationProps> = ({ page, pageSize, total, onChange, label }) => {
  const pages = Math.ceil(total / pageSize);
  if (pages <= 1) return null;
  return (
    <nav className="pagination" aria-label={label}>
      <span>
        {page * pageSize + 1}–{Math.min(total, (page + 1) * pageSize)} of {total}
      </span>
      <span className="pagination__buttons">
        <Button type="button" variant="outline" size="small" disabled={page === 0} onClick={() => onChange(page - 1)}>
          Previous
        </Button>
        <span>
          Page {page + 1} of {pages}
        </span>
        <Button type="button" variant="outline" size="small" disabled={page >= pages - 1} onClick={() => onChange(page + 1)}>
          Next
        </Button>
      </span>
    </nav>
  );
};
