import { useEffect, useRef } from "react";
import { ArrowLeft, CircleHelp, LoaderCircle, X } from "lucide-react";

export function PageHeading({ section, title, description, action }) {
  return (
    <div className="page-heading">
      <div>
        <span className="eyebrow">{section}</span>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}
export function Notice({ error }) {
  return (
    error && (
      <div className="error-message" role="alert">
        <CircleHelp size={16} />
        {error}
      </div>
    )
  );
}
export function Loading() {
  return (
    <div className="loading" role="status">
      <LoaderCircle size={18} className="spin" />
      Chargement…
    </div>
  );
}
export function Empty({ children }) {
  return (
    <div className="empty-state">
      <p>{children}</p>
    </div>
  );
}
export function BackButton({ onClick, children = "Retour" }) {
  return (
    <button className="back-button" onClick={onClick}>
      <ArrowLeft size={15} />
      {children}
    </button>
  );
}
export function Tabs({ items, value, onChange, label }) {
  return (
    <div className="view-tabs" role="tablist" aria-label={label}>
      {items.map(([id, title]) => (
        <button
          key={id}
          role="tab"
          aria-selected={value === id}
          className={value === id ? "selected" : ""}
          onClick={() => onChange(id)}
        >
          {title}
        </button>
      ))}
    </div>
  );
}
export function Drawer({ title, eyebrow, onClose, children }) {
  const dialog = useRef(null);
  const close = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    close.current?.focus();
    const oldOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    function keydown(event) {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab") {
        const elements = [
          ...dialog.current.querySelectorAll(
            'button, a, input, select, summary, [tabindex="0"]',
          ),
        ].filter((el) => !el.disabled);
        const first = elements[0],
          last = elements.at(-1);
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        }
        if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    }
    window.addEventListener("keydown", keydown);
    return () => {
      document.body.style.overflow = oldOverflow;
      window.removeEventListener("keydown", keydown);
      previous?.focus();
    };
  }, [onClose]);
  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <section
        ref={dialog}
        className="detail-drawer"
        role="dialog"
        aria-modal="true"
        aria-labelledby="drawer-title"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="drawer-heading">
          <div>
            <span className="eyebrow small">{eyebrow}</span>
            <h2 id="drawer-title">{title}</h2>
          </div>
          <button
            ref={close}
            className="icon-button"
            onClick={onClose}
            aria-label="Fermer le détail"
          >
            <X size={19} />
          </button>
        </div>
        {children}
      </section>
    </div>
  );
}
