import React from 'react';

interface CardProps {
  children: React.ReactNode;
  className?: string;
  style?: React.CSSProperties;
}

export const Card: React.FC<CardProps> = ({ children, className, style }) => {
  const classes = ['card'];
  if (className) classes.push(className);
  return (
    <div className={classes.join(' ')} style={style}>
      {children}
    </div>
  );
};

