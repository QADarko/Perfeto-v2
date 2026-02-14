import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useTheme } from '../../theme/ThemeProvider';
import { useAuth } from '../../context/AuthContext';
import { Button } from '../ui/Button';

interface AppHeaderProps {
  environment: string;
}

export const AppHeader: React.FC<AppHeaderProps> = ({ environment }) => {
  const navigate = useNavigate();
  const { theme, toggleTheme } = useTheme();
  const { logout } = useAuth();
  const [logoError, setLogoError] = useState(false);

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  return (
    <header className="app-header">
      <div className="app-header__left">
        <div className="app-logo">
          {!logoError ? (
            <img
              src="/assets/logo.png"
              alt="Perfeto"
              onError={() => setLogoError(true)}
            />
          ) : (
            <span className="app-logo--fallback">Perfeto</span>
          )}
        </div>
        <div className="app-header__title">
          <div className="app-header__title-main">Perfeto</div>
          <div className="app-header__title-sub">
            4-in-1 API · Load · Security · Performance Testing
          </div>
        </div>
      </div>

      <div className="app-header__right">
        <span className="badge-pill badge-pill--env">{environment}</span>
        <Button
          variant="ghost"
          type="button"
          aria-label="Toggle theme"
          onClick={toggleTheme}
        >
          {theme === 'dark' ? 'Dark' : 'Light'}
        </Button>
        <Button variant="ghost" type="button" onClick={handleLogout}>
          Sign out
        </Button>
        <div className="user-avatar" />
      </div>
    </header>
  );
};

