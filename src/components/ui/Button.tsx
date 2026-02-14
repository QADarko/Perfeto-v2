import React from 'react';

type Variant = 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  loading?: boolean;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  loading,
  children,
  className,
  disabled,
  ...rest
}) => {
  const classes = ['btn'];
  if (variant === 'primary') classes.push('btn--primary');
  if (variant === 'secondary') classes.push('btn--secondary');
  if (variant === 'outline') classes.push('btn--outline');
  if (variant === 'danger') classes.push('btn--danger');
  if (variant === 'ghost') classes.push('btn--ghost');
  if (className) classes.push(className);

  const isDisabled = disabled || loading;

  return (
    <button
      {...rest}
      disabled={isDisabled}
      className={classes.join(' ')}
    >
      {loading && <span className="btn__spinner" />}
      {children}
    </button>
  );
};

