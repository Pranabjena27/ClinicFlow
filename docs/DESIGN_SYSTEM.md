# Design System Specification
## ClinicFlow — Healthcare SaaS Design System

**Document Version:** 1.0.0  
**Design Philosophy:** Modern Healthcare SaaS — High Readability, Spacious, Accessible & Dignified  
**Target Viewports:** Mobile (390px), Tablet (820px, 1024px), Desktop (1440px, 1920px), TV Display (1080p/4K)  
**Supported Languages:** English, Hindi (हिन्दी), Odia (ଓଡ଼ିଆ)  
**Date:** November 2026  

---

## 1. Visual Identity & Design Principles

ClinicFlow’s visual language is tailored specifically for high-stress ambulatory healthcare environments where speed, accuracy, and clarity are non-negotiable.

### Core Principles
1. **Never Overcrowd (Breathing Room):** Healthcare dashboards often fail due to information saturation. ClinicFlow prioritizes generous padding (16px to 32px), clean card boundaries, and clear visual hierarchy.
2. **Clinical Trust with Human Warmth:** Deep clinical sapphire blues represent authority and security, tempered by soft coastal teals and fresh emerald accents that reduce cognitive stress for clinical operators and waiting patients.
3. **Typography First:** High x-height sans-serif typography ensuring effortless legibility across 10-foot TV viewing distances and handheld mobile screens.
4. **Universal Accessibility (WCAG 2.1 AA+):** Every color combination satisfies a minimum contrast ratio of 4.5:1 for normal text and 3:1 for large graphical elements.
5. **Fluid Trilingual Support:** Form layouts, cards, and labels accommodate the 25–40% longer string expansion of Hindi and Odia without truncation or visual clipping.

---

## 2. Color Palette & Token Architecture

```
+-----------------------------------------------------------------------------------------+
|                               CLINICFLOW SEMANTIC PALETTE                                |
+-----------------------------------------------------------------------------------------+
|  Primary (Clinical Sapphire)      Secondary (Coastal Teal)      Neutral (Medical Snow)  |
|  #1E40AF (Blue 800)               #0D9488 (Teal 600)            #F8FAFC (Slate 50)      |
|  #2563EB (Blue 600 - Main)        #14B8A6 (Teal 500)            #F1F5F9 (Slate 100)     |
|  #3B82F6 (Blue 500)               #0F766E (Teal 700)            #E2E8F0 (Slate 200)     |
+-----------------------------------------------------------------------------------------+
|  Success (Vitals Normal)         Warning (Wait Time High)      Destructive / Emergency |
|  #059669 (Emerald 600)            #D97706 (Amber 600)           #DC2626 (Red 600)       |
|  #10B981 (Emerald 500)            #F59E0B (Amber 500)           #EF4444 (Red 500)       |
|  #ECFDF5 (Emerald 50)             #FFFBEB (Amber 50)            #FEF2F2 (Red 50)        |
+-----------------------------------------------------------------------------------------+
```

### 2.1 Semantic Token Specifications
| Token Name | Hex Code | Tailwind Class | Intended Usage |
|---|---|---|---|
| `color-primary-main` | `#2563EB` | `bg-blue-600` / `text-blue-600` | Primary brand actions, key call-to-actions, active links |
| `color-primary-hover` | `#1D4ED8` | `hover:bg-blue-700` | Interactive hover states on primary controls |
| `color-primary-light` | `#EFF6FF` | `bg-blue-50` | Active navigation backgrounds, selected list rows |
| `color-teal-accent` | `#0D9488` | `bg-teal-600` / `text-teal-600` | Clinical triage, nurse workflows, appointment confirmations |
| `color-teal-light` | `#F0FDFA` | `bg-teal-50` | Vitals cards, confirmed token badges |
| `color-surface-base` | `#FFFFFF` | `bg-white` | Modal dialogs, dashboard cards, patient table rows |
| `color-surface-subtle`| `#F8FAFC` | `bg-slate-50` | Primary application canvas background, table headers |
| `color-surface-hover` | `#F1F5F9` | `bg-slate-100` | Table row hover, unselected tab hover |
| `color-border-subtle` | `#E2E8F0` | `border-slate-200` | Card borders, table dividers, input borders |
| `color-border-focus` | `#3B82F6` | `focus:border-blue-500` | Active form input rings (`focus:ring-2 focus:ring-blue-100`) |
| `color-text-primary` | `#0F172A` | `text-slate-900` | High-emphasis clinical text, diagnoses, patient names |
| `color-text-secondary`| `#475569`| `text-slate-600` | Secondary descriptions, timestamps, table column headers |
| `color-text-muted` | `#94A3B8` | `text-slate-400` | Form placeholders, inactive icons, disabled states |
| `color-status-waiting`| `#D97706` | `text-amber-700 bg-amber-50` | Queue `WAITING` status badge |
| `color-status-called` | `#2563EB` | `text-blue-700 bg-blue-50` | Queue `CALLED` state with active pulse |
| `color-status-consult`| `#7C3AED` | `text-purple-700 bg-purple-50`| Queue `IN_CONSULTATION` state |
| `color-status-done` | `#059669` | `text-emerald-700 bg-emerald-50`| Queue `COMPLETED` state |
| `color-status-urgent` | `#DC2626` | `text-red-700 bg-red-50` | Emergency priority bump, critical allergy alerts |

---

## 3. Typography System

### 3.1 Font Families
- **Primary Latin & Clinical:** `Inter`, `-apple-system`, `BlinkMacSystemFont`, `Segoe UI`, `sans-serif`
- **Hindi (Devanagari):** `Noto Sans Devanagari`, `Inter`, `sans-serif`
- **Odia (Kalinga / Utkal):** `Noto Sans Odia`, `Inter`, `sans-serif`
- **Monospace (Token & UHID IDs):** `JetBrains Mono`, `SFMono-Regular`, `Menlo`, `monospace`

### 3.2 Scale & Hierarchy
| Style | Size | Line Height | Weight | Usage |
|---|---|---|---|---|
| **Display TV** | `48px` / `3rem` | `1.15` | Bold (700) | Waiting Room TV current token number |
| **Heading 1** | `28px` / `1.75rem` | `1.25` | SemiBold (600) | Page titles (Reception Desk, Doctor Console) |
| **Heading 2** | `20px` / `1.25rem` | `1.35` | SemiBold (600) | Card headers, section dividers, modal titles |
| **Heading 3** | `16px` / `1.0rem` | `1.4` | Medium (500) | Patient names in lists, vitals group labels |
| **Body Large** | `15px` / `0.938rem`| `1.5` | Regular (400) | Prescription instructions, consultation notes |
| **Body Default**| `14px` / `0.875rem`| `1.5` | Regular (400) | Table data cells, input values, body text |
| **Caption** | `12px` / `0.75rem` | `1.4` | Medium (500) | Timestamps, status badges, input help text |
| **Micro** | `11px` / `0.688rem`| `1.3` | SemiBold (600) | UHID badge, token prefixes (`CRD`, `GEN`) |

---

## 4. Spacing, Radii & Shadow System

### 4.1 Spacing Scale (8pt Grid)
- `4px` (`p-1`): Inner badge padding, micro-gaps.
- `8px` (`p-2`): Button vertical padding, icon-text spacing.
- `12px` (`p-3`): Input field internal padding, dropdown item padding.
- `16px` (`p-4`): Default card padding, compact table cell padding.
- `24px` (`p-6`): Standard dashboard card padding, modal content padding.
- `32px` (`p-8`): Page canvas container padding, TV display margins.

### 4.2 Border Radii
- `rounded-md` (`6px`): Status badges, small action buttons, tag chips.
- `rounded-lg` (`8px`): Form inputs, standard buttons, select dropdowns.
- `rounded-xl` (`12px`): Dashboard metric cards, table containers.
- `rounded-2xl` (`16px`): Modal dialogs, waiting room TV cards, slide-over drawers.

### 4.3 Elevation Shadows (Soft Clinical Ambiance)
- **Subtle (`shadow-sm`):** `0 1px 2px 0 rgb(0 0 0 / 0.05)` — Form inputs, table rows.
- **Card (`shadow`):** `0 1px 3px 0 rgb(0 0 0 / 0.07), 0 1px 2px -1px rgb(0 0 0 / 0.07)` — Content cards.
- **Floating (`shadow-lg`):** `0 10px 15px -3px rgb(0 0 0 / 0.08), 0 4px 6px -4px rgb(0 0 0 / 0.04)` — Modals, popovers.
- **Active Token Glow:** `0 0 20px 2px rgba(37, 99, 235, 0.15)` — Active TV token spotlight.

---

## 5. Core Component Specifications

### 5.1 Buttons
- **Primary:** `bg-blue-600 hover:bg-blue-700 text-white font-medium rounded-lg px-4 py-2.5 shadow-sm transition-all focus:ring-2 focus:ring-blue-400 focus:ring-offset-2`
- **Secondary (Teal / Triage):** `bg-teal-600 hover:bg-teal-700 text-white font-medium rounded-lg px-4 py-2.5 shadow-sm transition-all`
- **Outline / Neutral:** `bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 font-medium rounded-lg px-4 py-2.5 transition-all`
- **Destructive / Urgent:** `bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 font-medium rounded-lg px-4 py-2.5 transition-all`
- **Sizes:** Small (`px-3 py-1.5 text-xs`), Medium (`px-4 py-2.5 text-sm`), Large (`px-6 py-3 text-base` for TV or kiosk).

### 5.2 Input Fields
- Container with floating or persistent clear labels, optional leading icon (e.g. search, phone, user).
- Border: `border border-slate-200 focus:border-blue-500 focus:ring-4 focus:ring-blue-100 bg-white rounded-lg text-sm text-slate-900 transition-all`.
- Error state: `border-red-400 focus:border-red-500 focus:ring-red-100 text-red-900` accompanied by an inline alert icon and specific corrective microcopy.

### 5.3 Metric & Dashboard Cards
- White surface (`bg-white`), subtle 1px border (`border-slate-200`), rounded corners (`rounded-xl`), generous interior spacing (`p-6`).
- Header with metric name in uppercase muted typography (`text-xs font-semibold text-slate-500 tracking-wider`).
- Prominent metric figure (`text-2xl font-bold text-slate-900`), trend badge (e.g., `+12% vs yesterday`), and contextual icon.

### 5.4 Tables & Patient Lists
- Clean sticky header with neutral background (`bg-slate-50 text-slate-500 font-semibold text-xs uppercase tracking-wider py-3.5 px-4`).
- Generous row height (min 56px) for comfortable touch targets and scanning.
- Subtle divider lines (`divide-y divide-slate-100`) and soft row hover effect (`hover:bg-slate-50/80 transition-colors`).
- Empty state: Custom illustration, clear headline ("No patients currently in queue"), and immediate primary action button.

### 5.5 Status Badges
- Pill-shaped (`rounded-full px-2.5 py-0.5 text-xs font-semibold inline-flex items-center gap-1.5`).
- Includes a 6px status circle dot.
- Active states feature a gentle continuous CSS ping animation for high-urgency notifications (`CALLED`, `EMERGENCY`).

---

## 6. Accessibility & Trilingual Accommodations

1. **Color Contrast:** All text meets or exceeds WCAG 2.1 AA ratios (e.g. `#1E40AF` on `#EFF6FF` achieves 8.4:1).
2. **Keyboard Focus Ring:** Dual-layer focus indicator (`focus:outline-none focus:ring-2 focus:ring-blue-600 focus:ring-offset-2`).
3. **Odia Font Layout Padding:** Odia vowel markers (ମାତ୍ରା) and bottom conjunct subscripts (e.g., ଷ୍ଟ, କ୍ଷ) require 15% extra vertical line height (`leading-relaxed` or `leading-loose`) to prevent baseline clipping.
4. **Touch Targets:** Minimum interactive surface of `44px x 44px` on mobile and tablet touchscreens.

