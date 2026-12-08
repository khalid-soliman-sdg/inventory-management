# Vue component audit checklist

What to look for, how to tell a real problem from a false alarm, and the fix this codebase expects. Sections: Performance, Reuse, Size and structure, Project conventions.

## Performance

**Unstable `v-for` keys** (`:key="index"`, `:key="i"`, `:key="idx"`)
- Why: Vue reuses DOM by key. With index keys, inserting, removing, sorting or filtering the list makes Vue patch the wrong rows, which costs extra DOM work and can leave stale state in inputs or child components. CLAUDE.md lists this as a known issue.
- Real problem when: the list is filtered, sorted, paginated, reloaded or edited. That covers almost every data table here, because the global filters reload data.
- Fix: key on a stable unique field such as `sku`, `id`, `order_number`, `month` or `quarter`. If no single field is unique, combine fields (`` `${order.id}-${item.sku}` ``). Check the data or API model to confirm the field really is unique; a duplicated key is worse than an index key.

**Work re-run on every render**
- Template expressions run again on every re-render of the component. A function called from the template (`{{ formatX(v) }}`, `:style="barHeight(m)"`) inside a `v-for` runs once per row per render.
- Real problem when: the function does real work (sorting, filtering, reduce over a list, date parsing in a big table), has side effects, or logs. `console.log` inside a template-called function floods the console and slows every render. Cheap pure formatting of one value is usually fine; don't "fix" it.
- Fix: move derived data into a `computed` (cached until its inputs change). For per-row derived values, build a computed array of display-ready rows once, rather than calling helpers per cell. Delete debug `console.log`/`console.debug`; keep `console.error` in catch blocks, which this codebase uses for failed API calls.

**Filtering or sorting in the template**
- `v-for="x in items.filter(...)"` or `.sort(...)` in the template re-runs on every render, and `.sort()` also mutates the source array.
- Fix: a `computed` that returns the filtered or sorted copy (`[...items].sort(...)`).

**`v-if` on the same element as `v-for`**
- In Vue 3, `v-if` takes priority and cannot see the loop variable. This is either a bug or wasted work.
- Fix: filter in a computed, or move `v-if` to a wrapping `<template>`.

**Watchers doing a computed's job**
- A `watch` that only sets another ref from reactive inputs is a hand-rolled computed: more code, and the two can get out of sync. `deep: true` on large objects walks the whole object on every change.
- Fix: replace with a `computed`. Keep watchers for side effects only (API calls, timers, resetting UI state).

**Large static or non-reactive data in `ref`/`reactive`**
- Constant lookup tables declared inside `setup` or wrapped in `ref` are rebuilt or proxied for no reason.
- Fix: hoist true constants to module scope outside the component.

## Reuse

**The same helper defined in several components** (the scanner's `duplicates` list)
- Read every copy. Copies with the same name often differ slightly: different date formats, locale handling, or null checks. Merging copies that differ changes behavior.
- Fix when identical or trivially equivalent: one shared function in `src/utils/` (plain functions) or `src/composables/` (anything using refs, i18n or other composables), imported everywhere. When copies differ, either keep the differences explicit through a parameter or leave them alone and list them under "Not changed".
- A local function that re-implements an existing shared helper (for example a local `formatCurrency` when `src/utils/currency.js` exists) should use the shared one. It also needs to respect the selected currency, since the shared helper handles JPY.

**Repeated markup or behavior**
- Several components with the same overlay, header, close button or escape-key handling (the `*Modal.vue` components), or the same stat card or table shell, are candidates for a shared child component with slots.
- This is a significant change: delegate to `vue-expert`, and do it only when the copies really match. Visual output must not change, so compare the scoped CSS of each copy too.

**Logic repeated across views**
- The same fetch, loading and error pattern, or the same filter-to-query mapping, can become a composable. Do this only when at least two places would use it now, not for possible later use.

## Size and structure

- The scanner reports line counts. A large file is not a problem on its own. It becomes one when unrelated features are tangled together, for example a 1,000+ line view holding several independent panels with their own state.
- Fix: extract a self-contained panel into a child component with clear props and emits (delegate to `vue-expert`). Don't split purely to hit a line count.

## Project conventions

- Shared helpers already in the repo: `formatCurrency`, `formatCurrencyWithDecimals` and `convertAmount` in `src/utils/currency.js`, and `useAuth`, `useFilters` and `useI18n` in `src/composables/`. The scanner lists them so you don't miss new ones.
- Text goes through `t('...')` from `useI18n`, with keys in both `locales/en.js` and `locales/ja.js`. Never hard-code display strings when moving markup.
- Money is shown through the currency helpers with `currentCurrency` from `useI18n`, so Japanese mode shows yen.
- Components use both the Options-style `setup()` that returns bindings and `<script setup>`. Keep whichever style a file already uses.
- Design: slate palette and no emojis in the UI. Moving markup must keep its scoped styles.
- Edits to `.vue` files beyond trivial ones go through the `vue-expert` agent (CLAUDE.md).
