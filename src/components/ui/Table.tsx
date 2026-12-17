import React from 'react';

export const Table: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return (
    <div className="table-wrap">
      <table className="table">{children}</table>
    </div>
  );
};

