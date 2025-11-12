import { useState, useEffect } from "react";

type Props = {
  error: Error | unknown | null;
  className?: string;
  hideAfterMs?: number;
};

export default function AutoHideError({
  error,
  className = "text-sm text-red-500 mb-4",
  hideAfterMs = 5000,
}: Props) {
  const [isVisible, setIsVisible] = useState(false);

  useEffect(() => {
    if (error) {
      setIsVisible(true);

      const timer = setTimeout(() => {
        setIsVisible(false);
      }, hideAfterMs);

      return () => clearTimeout(timer);
    } else {
      setIsVisible(false);
    }
  }, [error, hideAfterMs]);

  if (!error || !isVisible) {
    return null;
  }

  const errorMessage = error instanceof Error ? error.message : String(error);

  return <div className={className}>{errorMessage}</div>;
}
