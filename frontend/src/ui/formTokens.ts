/** Mantine `Stack` gap for forms, modal bodies, and dense tool pages */
export const FORM_STACK_GAP = "sm" as const;

/** `Flex` / `Group` spacing for control rows (inputs + actions) */
export const FORM_ROW_GAP = "sm" as const;

/** Tighter on narrow viewports (stacked fields feel roomier per gap unit). */
export const FORM_STACK_GAP_MOBILE = { base: "0.375rem", sm: "sm" } as const;

/** Tighter between fields when `Flex` is `direction="column"` on mobile. */
export const FORM_ROW_GAP_MOBILE = { base: "0.25rem", sm: "sm" } as const;

/** Git provider + submit row (Import / Add Repos). */
export const FORM_TOOLBAR_FLEX_PROPS = {
  direction: { base: "column" as const, sm: "row" as const },
  align: { sm: "flex-end" as const },
  gap: FORM_ROW_GAP_MOBILE,
  wrap: "wrap" as const,
};

/** Select in the toolbar row: grows on desktop, full width on mobile. */
export const FORM_PROVIDER_SELECT_LAYOUT = {
  w: { base: "100%", sm: 220 } as const,
  style: { flex: "1 1 12rem", minWidth: 0 } as const,
};

/** Primary action in the toolbar: never shrink so the label stays readable. */
export const FORM_SUBMIT_BUTTON_LAYOUT = {
  w: { base: "100%", sm: "auto" } as const,
  style: { flexShrink: 0 } as const,
  styles: { label: { whiteSpace: "nowrap" as const } },
};
