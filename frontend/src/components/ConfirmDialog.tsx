import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

interface ConfirmRequest {
  message: string;
  confirmLabel: string;
}

interface ConfirmContextValue {
  confirm: (message: string, confirmLabel?: string) => Promise<boolean>;
}

const ConfirmContext = createContext<ConfirmContextValue | null>(null);

export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [request, setRequest] = useState<ConfirmRequest | null>(null);
  const resolver = useRef<((value: boolean) => void) | null>(null);

  const confirm = useCallback((message: string, confirmLabel = "Delete") => {
    setRequest({ message, confirmLabel });
    return new Promise<boolean>((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  function respond(value: boolean) {
    setRequest(null);
    resolver.current?.(value);
    resolver.current = null;
  }

  return (
    <ConfirmContext.Provider value={{ confirm }}>
      {children}
      {request && (
        <div className="modal-backdrop" onClick={() => respond(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <p>{request.message}</p>
            <div className="modal-actions">
              <button className="btn btn-secondary" onClick={() => respond(false)}>
                Cancel
              </button>
              <button className="btn btn-danger" onClick={() => respond(true)}>
                {request.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </ConfirmContext.Provider>
  );
}

export function useConfirm() {
  const ctx = useContext(ConfirmContext);
  if (!ctx) throw new Error("useConfirm must be used within ConfirmProvider");
  return ctx.confirm;
}
