interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = "正在加载…" }: LoadingStateProps) {
  return (
    <div className="state-card">
      <div className="spinner" />
      <span>{label}</span>
    </div>
  );
}

interface ErrorStateProps {
  message: string;
  onRetry?: () => void;
}

export function ErrorState({ message, onRetry }: ErrorStateProps) {
  return (
    <div className="state-card state-error">
      <div>
        <strong>加载失败</strong>
        <p>{message}</p>
      </div>
      {onRetry ? (
        <button className="button button-secondary" onClick={onRetry}>
          重试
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
