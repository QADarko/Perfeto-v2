import React, { useState } from 'react';
import { Link } from 'react-router-dom';

const LOGO_SRC = '/assets/perfeto_logo.png';

type AppLogoVariant = 'header' | 'auth';

interface AppLogoProps {
  variant?: AppLogoVariant;
  /** When set, logo is wrapped in a Link to this path (e.g. /dashboard) */
  to?: string;
  className?: string;
}

export const AppLogo: React.FC<AppLogoProps> = ({
  variant = 'header',
  to,
  className = '',
}) => {
  const [error, setError] = useState(false);
  const classes = ['app-logo', `app-logo--${variant}`].filter(Boolean).join(' ');
  const combinedClassName = className ? `${classes} ${className}` : classes;

  const content = (
    <>
      {!error ? (
        <img
          src={LOGO_SRC}
          alt="Perfeto"
          onError={() => setError(true)}
        />
      ) : (
        <span className="app-logo--fallback">Perfeto</span>
      )}
    </>
  );

  if (to) {
    return (
      <Link to={to} className={combinedClassName} aria-label="Perfeto – go to Dashboard">
        {content}
      </Link>
    );
  }

  return <div className={combinedClassName}>{content}</div>;
};
