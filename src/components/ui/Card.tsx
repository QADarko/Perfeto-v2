import React from 'react';

interface CardProps {
  children: React.ReactNode;
  className?: string;
}

export const Card: React.FC<CardProps> = ({ children, className }) => {
  const classes = ['card'];
  if (className) classes.push(className);
  return <div className={classes.join(' ')}>{children}</div>;
};

