import { useMemberATranslate } from "../i18n";

interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label }: LoadingStateProps) {
  const t = useMemberATranslate();
  return (
    <div className="state-card">
      <div className="spinner" />
      <span>{label ?? t("Loading…")}</span>
    </div>
  );
}

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  const t = useMemberATranslate();
  return (
    <div className="state-card state-error">
      <div>
        <strong>{t("Failed to load")}</strong>
        <p>{message}</p>
      </div>
      {onRetry ? (
        <button className="button button-secondary" onClick={onRetry}>
          {t("Retry")}
        </button>
      ) : null}
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description: string;
}

export function EmptyState({ title, description }: EmptyStateProps) {
  return (
    <div className="state-card state-empty">
      <div className="empty-icon">∅</div>
      <div>
        <strong>{title}</strong>
        <p>{description}</p>
      </div>
    </div>
  );
}
