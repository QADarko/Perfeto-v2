import React from 'react';

export const Table: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  return <table className="table">{children}</table>;
};

