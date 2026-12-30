---
name: "NeuroTopology-Sim"
description: "High-precision scientific command center for real-time brain signal topology, autonomous literature agents, and conceptual isomorphism mapping."
---

## Overview

NeuroTopology-Sim is a scientific research command center built for neurotechnology researchers, computational topologists, and awareness-science investigators. The interface pairs clinical, instrument-grade clarity with a unified dark-mode SCIENCER-D operations aesthetic: deep neutral tonal surface steps replace heavy borders, indigo-periwinkle primary marks active simulation and topological invariants, and signal-amber highlights phase transitions, agent discoveries, and high-correlation isomorphisms.

## Colors

The palette anchors on a deep neutral dark canvas (`#11131B`) with indigo-periwinkle (`#B7C4FF`) for primary scientific controls and signal-amber (`#FFB77D`) for topological anomalies, phase-space alerts, and active autonomous agent hypotheses. Semantic status colors (`success`, `warning`, `error`) are reserved strictly for stream health, validation states, and p-value thresholds.

- **Primary:** Indigo `#B7C4FF` (dark) / `#0037B0` (light) — primary actions, active navigation, Betti-1 persistence curves.
- **Secondary:** Signal Amber `#FFB77D` (dark) / `#904D00` (light) — phase-space anomalies, Betti-2 voids, and agent-discovered isomorphisms.
- **Tertiary:** Terracotta `#FFB59C` (dark) / `#7F2500` (light) — secondary dataset overlay in split-compare mode.
- **Surfaces:** Tonal hierarchy from `#0C0E16` (`surface-container-lowest`) through `#1A1B23` (`surface-container-low`), `#1E1F27` (`surface-container`), and `#282932` (`surface-container-high`) eliminates visual noise from hairline grids.

```yaml
colors:
  accent: "#D97707"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#14532D"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  warning-container: "#FEF3C7"
  on-warning-container: "#78350F"
  light:
    primary: "#0037B0"
    on-primary: "#FFFFFF"
    primary-container: "#1D4ED8"
    on-primary-container: "#FFFFFF"
    secondary: "#904D00"
    on-secondary: "#FFFFFF"
    secondary-container: "#FFDCC3"
    on-secondary-container: "#4D2600"
    tertiary: "#7F2500"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFDBCF"
    on-tertiary-container: "#390C00"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FAF8FF"
    on-background: "#1A1B23"
    surface: "#FAF8FF"
    surface-dim: "#D9D9E5"
    surface-bright: "#FAF8FF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F3F2FE"
    surface-container: "#EDEDF9"
    surface-container-high: "#E8E7F3"
    surface-container-highest: "#E2E1ED"
    on-surface: "#1A1B23"
    surface-variant: "#E0E1F4"
    on-surface-variant: "#434655"
    outline: "#747686"
    outline-variant: "#C4C5D7"
    inverse-surface: "#2E3039"
    inverse-on-surface: "#F0F0FB"
    inverse-primary: "#B7C4FF"
  dark:
    primary: "#B7C4FF"
    on-primary: "#002682"
    primary-container: "#1D4ED8"
    on-primary-container: "#CAD3FF"
    secondary: "#FFB77D"
    on-secondary: "#4D2600"
    secondary-container: "#D97707"
    on-secondary-container: "#3C1C00"
    tertiary: "#FFB59C"
    on-tertiary: "#5C1900"
    tertiary-container: "#A73400"
    on-tertiary-container: "#FFC9B7"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#11131B"
    on-background: "#E2E1ED"
    surface: "#11131B"
    surface-dim: "#11131B"
    surface-bright: "#373942"
    surface-container-lowest: "#0C0E16"
    surface-container-low: "#1A1B23"
    surface-container: "#1E1F27"
    surface-container-high: "#282932"
    surface-container-highest: "#33343D"
    on-surface: "#E2E1ED"
    surface-variant: "#434655"
    on-surface-variant: "#C4C5D7"
    outline: "#8E90A0"
    outline-variant: "#434655"
    inverse-surface: "#E2E1ED"
    inverse-on-surface: "#2E3039"
    inverse-primary: "#2151DA"
```

## Typography

A three-role technical pairing: **Space Grotesk** for display and section headlines, **Geist** for dense UI copy and hypothesis summaries, and **Geist Mono** for EEG channel IDs, sampling rates, Betti numbers, p-values, and dataset hashes. All numeric readouts use `tabular-nums` for vertical alignment during live playback.

```yaml
typography:
  display-lg:
    fontFamily: "Space Grotesk"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 42px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Space Grotesk"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Space Grotesk"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.4px
  headline-md:
    fontFamily: "Space Grotesk"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: -0.25px
  title-md:
    fontFamily: "Geist"
    fontSize: 15px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-md:
    fontFamily: "Geist"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Geist"
    fontSize: 12px
    fontWeight: 400
    lineHeight: 16px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Geist"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.1px
  label-sm:
    fontFamily: "Geist"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.3px
  mono-md:
    fontFamily: "Geist Mono"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Geist Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 14px
    letterSpacing: 0.2px
```

## Layout & Spacing

Desktop-first fluid command center (`1280px`+) organized on a strict 4px/8px grid. Top-to-bottom three-band instrument architecture: a compact command header with adaptive density toggle (`Compact` / `Comfortable`), a live telemetry ribbon, and a primary dual-pane or tri-pane analytical workspace. On narrower viewports (`<1024px`), multi-column analytical panes stack cleanly into single-column cards.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 24px
  section: 32px
  page-margin: 20px
```

## Elevation & Depth

Hierarchy is established through **tonal surface layering** rather than visible borders or heavy drop shadows. The base canvas sits on `surface` (`#FAF8FF`), primary analytical panels sit on `surface-container-lowest` (`#FFFFFF`) or `surface-container-low` (`#F3F2FE`), and nested telemetry cells sit on `surface-container` (`#EDEDF9`). Interactive popovers and pinned inspector drawers use subtle `outline-variant` ghost edges only where needed to separate overlapping planes.

## Shapes

Soft-technical `12px` (`md`) outer containers paired with `8px` (`DEFAULT`) inner telemetry cards and `9999px` (`full`) status pills. No harsh 0px brutalist corners and no exaggerated pill-shaped data panels.

```yaml
rounded:
  sm: 4px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Instrument-crisp feedback: state toggles, density switches, and channel filters respond in `100ms`, while inspector drawers and hypothesis detail panels enter in `220ms` with a decelerating curve. Continuous signal waveforms and persistence diagram scrubbing are driven by user playback controls rather than decorative looping animations.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 220ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 150ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of voice:** Precise, empirical, and concise. Write like a computational neuroscience lab notebook: state metrics, topological invariants (`β₀`, `β₁`, `β₂`), dataset IDs, and confidence intervals directly without marketing fluff.
- **Capitalisation:** Sentence case for all panel titles, navigation items, and action buttons; uppercase monospace only for short EEG channel codes (`FP1-F7`, `CZ-PZ`) and band tags (`GAMMA`, `THETA`).
- **Button and action labels:** Specific verb-object phrases (`Run Topology Pass`, `Inject Perturbation`, `Scout ArXiv Digest`, `Compare Dataset`).
- **Numbers & units:** Always use `tabular-nums` with explicit SI/neuroscience units (`Hz`, `µV`, `ms`, `bits/s`, `dB`).

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Tabs** → `@components/tabs.html` — `tabs-horizontal`, `tabs-with-icon`
