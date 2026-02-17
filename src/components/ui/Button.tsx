import React from 'react';

type Variant = 'primary' | 'secondary' | 'outline' | 'danger' | 'ghost';
type Size = 'small' | 'medium' | 'large';

interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
}

export const Button: React.FC<ButtonProps> = ({
  variant = 'primary',
  size = 'medium',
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
  if (size === 'large') classes.push('btn--large');
  if (size === 'small') classes.push('btn--small');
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

