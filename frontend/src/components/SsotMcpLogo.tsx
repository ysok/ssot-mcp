import type { CSSProperties } from "react";

/** Brand mark — `public/ssot-mcp-logo.png` (served from site root). */

export function SsotMcpLogo(props: { className?: string; style?: CSSProperties }) {
  const { className, style } = props;
  return (
    <img
      className={className}
      style={style}
      src={`${import.meta.env.BASE_URL}ssot-mcp-logo.png`}
      alt=""
      width={112}
      height={112}
      decoding="async"
      draggable={false}
    />
  );
}
