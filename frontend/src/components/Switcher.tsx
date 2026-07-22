import { useEffect, useLayoutEffect, useRef, useState } from "react";

interface SwitcherOption<T extends string> {
  value: T;
  label: string;
}

interface SwitcherProps<T extends string> {
  options: SwitcherOption<T>[];
  value: T;
  onChange: (value: T) => void;
}

export function Switcher<T extends string>({ options, value, onChange }: SwitcherProps<T>) {
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});
  const [indicator, setIndicator] = useState({ left: 0, width: 0 });

  function measure() {
    const el = tabRefs.current[value];
    if (el) setIndicator({ left: el.offsetLeft, width: el.offsetWidth });
  }

  useLayoutEffect(measure, [value, options]);

  useEffect(() => {
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="switcher" role="tablist">
      <div
        className="switcher-indicator"
        style={{ transform: `translateX(${indicator.left}px)`, width: indicator.width }}
      />
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          role="tab"
          aria-selected={value === opt.value}
          ref={(el) => {
            tabRefs.current[opt.value] = el;
          }}
          className={`switcher-tab ${value === opt.value ? "active" : ""}`}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
